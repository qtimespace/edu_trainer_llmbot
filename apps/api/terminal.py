"""Терминал в браузере: WebSocket ↔ оболочка lobby в песочнице ученика.

Только ученик и только своя песочница (никаких id в адресе); вход — по cookie сессии, Origin — только панель.
Кадры: клиент → бинарные = ввод, текст {"type":"resize","cols","rows"}; сервер → бинарные = вывод.
Оболочка завершилась — закрываем с кодом SHELL_ENDED (панель не переподключается сама); любой другой обрыв панель
переподключает, а сессия tmux в песочнице возвращает ученика туда же. Каждое подключение — в журнале terminal_sessions.
"""
import asyncio
import concurrent.futures
import json
import logging
import threading

from fastapi import APIRouter, WebSocket
from starlette.concurrency import run_in_threadpool

from apps.api.auth import COOKIE, account_from_cookie, role_problem
from apps.api.deps import engine_dep, settings_dep
from apps.api.sandbox import get_backend
from trainer.sandbox.manager import NoSandbox, SandboxManager
from trainer.sandbox.termlog import Recorder, TerminalLog, TerminalSessions

log = logging.getLogger(__name__)
router = APIRouter()
QUEUE_CHUNKS = 64  # вывод копится не больше 64 кусков: `yes` в терминале не съест память API
SHELL_ENDED = 4000


def _resolve(dep):
    """Зависимость с учётом подмен в тестах (у WebSocket-маршрута их разрешаем сами)."""
    from apps.api.main import app
    return app.dependency_overrides.get(dep, dep)


def _clamp(value, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


@router.websocket("/ws/terminal")
async def terminal(ws: WebSocket) -> None:
    settings = _resolve(settings_dep)()
    engine = engine_dep(settings) if _resolve(engine_dep) is engine_dep else _resolve(engine_dep)()
    if ws.headers.get("origin") != settings.public_origin:
        await ws.close(code=4403)
        return
    found = await run_in_threadpool(account_from_cookie, ws.cookies.get(COOKIE, ""), engine)
    if found is None:
        await ws.close(code=4401)
        return
    account = found[0]
    if role_problem(account, "student"):
        await ws.close(code=4403)
        return
    try:
        tty = await run_in_threadpool(SandboxManager(get_backend(settings), engine).tty, account.id)
    except NoSandbox:
        await ws.close(code=4403)
        return
    await ws.accept()
    sessions = TerminalSessions(engine)
    session_id = await run_in_threadpool(sessions.open, account.id)
    ended = {"reason": "server", "code": None, "detail": None}  # не дошли до конца сами — остановили сервер
    # экран для преподавателя: вывод пишем по пути (см. trainer/sandbox/termlog.py)
    recorder = Recorder(TerminalLog(engine), account.id,
                        on_error=lambda e: log.warning("запись терминала %s: %r", account.login, e))
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=QUEUE_CHUNKS)
    stop = threading.Event()

    def put(item: bytes | None) -> bool:
        """В очередь; ждём места порциями по 0.2 с, пока сессия жива. False — сессия закрыта."""
        while not stop.is_set():
            coro = queue.put(item)
            try:
                future = asyncio.run_coroutine_threadsafe(coro, loop)
            except RuntimeError:  # цикл событий уже остановлен
                coro.close()
                return False
            try:
                future.result(timeout=0.2)
                return True
            except concurrent.futures.TimeoutError:
                future.cancel()
        return False

    def pump() -> None:  # вывод оболочки → очередь; полная очередь притормаживает чтение (backpressure)
        try:
            while not stop.is_set():
                data = tty.read(0.1)
                if data is None:
                    break
                recorder.feed(data)  # и пустое чтение: раз в секунду сбрасывает накопленное
                if data and not put(data):
                    return
            put(None)
        except Exception:  # noqa: BLE001 — соединение закрыто, цикл событий остановлен
            pass
        finally:
            recorder.flush()

    threading.Thread(target=pump, daemon=True).start()

    async def to_client() -> None:
        while (data := await queue.get()) is not None:
            await ws.send_bytes(data)
        ended.update(reason="shell")

    async def from_client() -> None:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                ended.update(reason="client", code=msg.get("code"))
                return
            if msg.get("bytes"):
                await run_in_threadpool(tty.write, msg["bytes"])
            elif msg.get("text"):
                try:
                    cmd = json.loads(msg["text"])
                except ValueError:
                    continue
                if not isinstance(cmd, dict):
                    continue
                if cmd.get("type") == "resize":
                    cols, rows = _clamp(cmd.get("cols"), 1, 500, 80), _clamp(cmd.get("rows"), 1, 200, 24)
                    await run_in_threadpool(tty.resize, cols, rows)
                    await run_in_threadpool(recorder.size, cols, rows)
                elif cmd.get("type") == "input":  # текстовый ввод (на случай клиента без бинарных кадров)
                    await run_in_threadpool(tty.write, str(cmd.get("data", "")).encode())

    sender, receiver = asyncio.create_task(to_client()), asyncio.create_task(from_client())
    try:
        done, _ = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if task.exception() is not None and not isinstance(task.exception(), asyncio.CancelledError):
                log.warning("терминал %s: %r", account.login, task.exception())
                ended.update(reason="error", detail=repr(task.exception()))
    finally:
        stop.set()
        for task in (sender, receiver):
            task.cancel()
        # поток с закрытием стартует сразу и не отменяется: обработчик отменяют сразу после отключения
        # (TestClient, остановка сервера) — иначе оболочка в песочнице осталась бы висеть
        def finish() -> None:
            tty.close()
            try:
                sessions.close(session_id, ended["reason"], ended["code"], ended["detail"])
            except Exception:  # noqa: BLE001 — журнал не должен мешать закрытию
                log.warning("журнал терминала %s", account.login, exc_info=True)
        log.info("терминал %s закрыт: %s %s", account.login, ended["reason"], ended["code"] or "")
        await asyncio.shield(loop.run_in_executor(None, finish))
        try:
            await ws.close(code=SHELL_ENDED if ended["reason"] == "shell" else 1000)
        except Exception:  # noqa: BLE001 — уже закрыто клиентом
            pass
