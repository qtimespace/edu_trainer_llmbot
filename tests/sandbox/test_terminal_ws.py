import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from apps.api.main import app
from tests.helpers import PASS, login
from trainer.accounts.store import AccountStore
from trainer.classroom.groups import GroupStore
from trainer.sandbox.backend import FakeBackend

ORIGIN = {"origin": "http://localhost:3000"}


@pytest.fixture
def world(api):
    import apps.api.sandbox as sandbox_api
    fake = FakeBackend()
    sandbox_api.BACKENDS["fake"] = fake
    AccountStore(api).create_account("anna", PASS, role="teacher")
    groups = GroupStore(api)
    groups.create("g", 2)
    account, _ = groups.add_student("kid1", "kid1")
    AccountStore(api).set_password(account.id, PASS)
    return fake


def _kid():
    c = TestClient(app)
    login(c, "kid1")
    return c


def test_ws_echo_roundtrip(world):
    with _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_bytes(b"ls -la\n")
        assert ws.receive_bytes() == b"ls -la\n"
    deadline = time.time() + 2
    while not world.ttys[0].closed and time.time() < deadline:
        time.sleep(0.02)
    assert world.ttys[0].closed  # закрыли вкладку — оболочка закрыта


def test_shell_closed_even_if_handler_is_cancelled_right_after_disconnect(world, monkeypatch):
    """TestClient (и сервер при остановке) отменяет обработчик сразу после отключения: закрытие оболочки
    не должно зависеть от того, успел ли поток стартовать до отмены."""
    import anyio

    import apps.api.terminal as terminal
    real = terminal.run_in_threadpool

    async def slow_start(fn, *args):  # поток стартует с задержкой — отмена успевает прийти раньше
        await anyio.sleep(0.3)
        return await real(fn, *args)

    with _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_bytes(b"x")
        monkeypatch.setattr(terminal, "run_in_threadpool", slow_start)
    deadline = time.time() + 2
    while not world.ttys[0].closed and time.time() < deadline:
        time.sleep(0.02)
    assert world.ttys[0].closed


def test_resize_forwarded(world):
    with _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_text(json.dumps({"type": "resize", "cols": 120, "rows": 40}))
        ws.send_bytes(b"x")
        ws.receive_bytes()
    assert world.ttys[0].size == (120, 40)


def test_bad_resize_is_ignored_and_clamped(world):
    with _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_text(json.dumps({"type": "resize", "cols": "abc", "rows": None}))
        ws.send_text(json.dumps({"type": "resize", "cols": 100000, "rows": -5}))
        ws.send_bytes(b"x")
        assert ws.receive_bytes() == b"x"  # соединение живо
    assert world.ttys[0].size == (500, 1)


def test_must_change_password_blocks_terminal(world, api):
    kid = _kid()
    account = AccountStore(api).by_login("kid1")
    AccountStore(api).set_password(account.id, PASS, must_change=True)
    with pytest.raises(WebSocketDisconnect) as e, kid.websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.receive_bytes()
    assert e.value.code == 4403


@pytest.mark.parametrize("who,headers", [("anon", ORIGIN), ("teacher", ORIGIN), ("kid", {"origin": "https://evil.example"}),
                                         ("kid", {})])
def test_ws_rejects_foreign_or_anonymous(world, who, headers):
    c = TestClient(app)
    if who == "teacher":
        login(c, "anna")
    elif who == "kid":
        login(c, "kid1")
    with pytest.raises(WebSocketDisconnect) as e, c.websocket_connect("/ws/terminal", headers=headers) as ws:
        ws.receive_bytes()
    assert e.value.code in (4401, 4403)
    assert world.ttys == []


def _sessions(api):
    from trainer.sandbox.termlog import TerminalSessions
    kid = AccountStore(api).by_login("kid1")
    deadline = time.time() + 3
    while time.time() < deadline:
        rows = TerminalSessions(api).recent(kid.id)
        if rows and rows[0]["closed_at"] is not None:
            return rows
        time.sleep(0.05)
    return TerminalSessions(api).recent(kid.id)


def test_shell_exit_closes_with_its_own_code_so_the_panel_does_not_reconnect(world, api):
    """Оболочка завершилась (exit на входе, другая вкладка забрала сессию) — код 4000: панель не переподключается
    сама. Обрыв сети такого кода не даёт — по нему панель переподключается."""
    with pytest.raises(WebSocketDisconnect) as e, _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_bytes(b"x")
        ws.receive_bytes()
        world.ttys[0].closed = True
        ws.receive_bytes()
    assert e.value.code == 4000
    assert _sessions(api)[0]["reason"] == "shell"


def test_every_disconnect_is_journaled_with_who_closed_it(world, api):
    """Почему выкинуло — видно потом: кто закрыл соединение и с каким кодом (браузер, оболочка, сервер)."""
    with _kid().websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
        ws.send_bytes(b"x")
        ws.receive_bytes()
        ws.close(code=1001)
    rows = _sessions(api)
    assert len(rows) == 1 and rows[0]["reason"] == "client" and rows[0]["code"] == 1001
    assert rows[0]["opened_at"] <= rows[0]["closed_at"]
