"""Тесты на настоящем Docker (запуск на сервере: pytest -m docker). Нужен образ trainer-sandbox:1."""
import time
import uuid

import pytest

from trainer.sandbox.docker_backend import DockerBackend
from trainer.settings import Settings

pytestmark = pytest.mark.docker


@pytest.fixture
def box():
    backend = DockerBackend(Settings(_env_file=None, sandbox_disk_quota=False))
    name, volume = f"trainer-sbx-test-{uuid.uuid4().hex[:6]}", f"trainer-home-test-{uuid.uuid4().hex[:6]}"
    backend.ensure(name, {"LESSON_PASSWORD": "kot-les-dom"}, volume)
    time.sleep(1)  # sshd стартует
    yield backend, name
    backend.remove(name, volume, wipe=True)


def test_ssh_into_lab_with_lesson_password(box):
    backend, name = box
    r = backend.exec(name, ["bash", "-lc", "sshpass -p kot-les-dom ssh -o StrictHostKeyChecking=no student@lab whoami"],
                     user="lobby", timeout_s=20)
    assert r.exit_code == 0 and "student" in r.output


def test_russian_works_in_terminal_and_over_ssh(box):
    """Кириллица в терминале: локаль UTF-8 и на входе lobby, и после ssh на lab (иначе Backspace режет буквы пополам,
    а ls показывает русские имена восьмеричными кодами)."""
    backend, name = box
    r = backend.exec(name, ["bash", "-lc", "locale charmap; sshpass -p kot-les-dom ssh -o StrictHostKeyChecking=no -o LogLevel=ERROR "
                                           "student@lab 'locale charmap; mkdir -p d && touch d/файл.txt && ls d'"],
                     user="lobby", timeout_s=20)
    assert r.output.split() == ["UTF-8", "UTF-8", "файл.txt"], r.output


def test_lobby_terminal_only_lets_you_ssh_to_the_server(box):
    """До ssh работать нельзя: файл на входе не создать, ssh с ключами (ProxyCommand) не пройдёт, а ssh student@lab —
    пускает; попытки — в истории входа для преподавателя."""
    backend, name = box
    tty = backend.attach_tty(name, "lobby")
    # Enter в браузерном терминале — \r; новый сервер ssh спрашивает про ключ хоста (yes), потом пароль
    for line in (b"mkdir oops\r", b"ssh -o ProxyCommand=touch\\ /home/lobby/px student@lab\r", b"ssh student@lab\r",
                 b"yes\r", b"kot-les-dom\r", b"whoami > /home/student/me.txt\r"):
        tty.write(line)
        time.sleep(1.5)
    tty.close()
    files = backend.exec(name, ["sh", "-c", "ls /home/lobby; cat /home/student/me.txt"], user="root", timeout_s=10).output
    assert "oops" not in files and "px" not in files and "student" in files, files
    history = backend.exec(name, ["cat", "/home/lobby/.bash_history"], user="root", timeout_s=10).output
    assert "mkdir oops" in history and "ssh student@lab" in history


def test_fork_bomb_contained_and_reset_recovers(box):
    """Форк-бомба упирается в pids_limit своей песочницы; «Пересоздать мой сервер» (remove + ensure) её снимает."""
    backend, name = box
    backend.exec(name, ["bash", "-c", "timeout 5 bash -c ':(){ :|:& };:' || true"], user="student", timeout_s=15)
    container = backend._client.containers.get(name)
    assert int(container.stats(stream=False)["pids_stats"].get("current", 0)) <= backend._settings.sandbox_pids
    volume = next(m["Name"] for m in container.attrs["Mounts"] if m["Destination"] == "/home")
    backend.remove(name, volume, wipe=False)
    backend.ensure(name, {"LESSON_PASSWORD": "kot-les-dom"}, volume)
    time.sleep(1)
    assert backend.exec(name, ["echo", "ok"], user="student", timeout_s=10).output.strip() == "ok"


def test_history_written_immediately(box):
    backend, name = box
    tty = backend.attach_tty(name, "student")
    tty.write(b"echo hello-history\n")
    time.sleep(1)
    tty.close()
    r = backend.exec(name, ["cat", "/home/student/.bash_history"], user="student", timeout_s=10)
    assert "echo hello-history" in r.output


def test_no_icc():
    backend = DockerBackend(Settings(_env_file=None, sandbox_disk_quota=False))
    a, b = f"trainer-sbx-icc-a-{uuid.uuid4().hex[:4]}", f"trainer-sbx-icc-b-{uuid.uuid4().hex[:4]}"
    try:
        backend.ensure(a, {"LESSON_PASSWORD": "x-y-z"}, a + "-v")
        backend.ensure(b, {"LESSON_PASSWORD": "x-y-z"}, b + "-v")
        # не `hostname -i`: имя хоста lab указывает на 127.0.0.1 — тест стучался бы в свой же sshd
        ip_b = backend.exec(b, ["sh", "-c", "ip -4 -o addr show eth0 | awk '{print $4}' | cut -d/ -f1"],
                            user="student", timeout_s=10).output.strip()
        assert ip_b.startswith("172.31.250.")
        r = backend.exec(a, ["bash", "-c", f"timeout 3 bash -c '</dev/tcp/{ip_b}/22'"], user="student", timeout_s=10)
        assert r.exit_code != 0
    finally:
        backend.remove(a, a + "-v", wipe=True)
        backend.remove(b, b + "-v", wipe=True)


def test_no_host_access(box):
    """После infra/deploy/sandbox-firewall.sh: шлюз сети (хост) и частные сети недоступны, интернет — доступен."""
    backend, name = box
    gw = backend.exec(name, ["sh", "-c", "ip route | awk '/default/{print $3}'"], user="root",
                      timeout_s=5).output.strip()
    assert gw
    r = backend.exec(name, ["bash", "-c", f"timeout 3 bash -c '</dev/tcp/{gw}/22'"], user="student",
                     timeout_s=10)
    assert r.exit_code != 0
    web = backend.exec(name, ["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "https://github.com"],
                       user="student", timeout_s=15)
    assert web.output.strip().startswith(("2", "3"))


def test_disk_cap_and_tty_session_cleanup():
    """Том места с квотой (как в deploy.sh): запись сверх размера не проходит; закрытый терминал не оставляет процессов."""
    import subprocess
    tag = uuid.uuid4().hex[:6]
    img, mnt, vol = f"/tmp/trainer-test-{tag}.img", f"/tmp/trainer-test-{tag}", f"trainer-home-test-{tag}"
    subprocess.run(["truncate", "-s", "64M", img], check=True)
    subprocess.run(["mkfs.ext4", "-q", "-F", img], check=True)
    subprocess.run(["mkdir", "-p", mnt], check=True)
    subprocess.run(["mount", "-o", "loop,nodev,nosuid", img, mnt], check=True)
    subprocess.run(["docker", "volume", "create", "--driver", "local", "--opt", "type=none", "--opt", f"device={mnt}",
                    "--opt", "o=bind", vol], check=True, capture_output=True)
    backend = DockerBackend(Settings(_env_file=None))
    name = f"trainer-sbx-test-{uuid.uuid4().hex[:6]}"
    try:
        backend.ensure(name, {"LESSON_PASSWORD": "kot-les-dom"}, vol)
        time.sleep(1)
        r = backend.exec(name, ["dd", "if=/dev/zero", "of=/home/student/big", "bs=1M", "count=200"], user="student",
                         timeout_s=20)
        assert r.exit_code != 0 and "space" in r.output
        tty = backend.attach_tty(name, "lobby")  # сессия tmux: её сервер и оболочка входа живут между подключениями
        time.sleep(1)
        tty.close()
        time.sleep(1.5)
        before = backend.exec(name, ["sh", "-c", "ps -e --no-headers | wc -l"], user="root", timeout_s=5).output
        for _ in range(5):
            tty = backend.attach_tty(name, "lobby")
            tty.write(b"sleep 1000 &\n")
            time.sleep(0.3)
            tty.close()
        time.sleep(1.5)
        after = backend.exec(name, ["sh", "-c", "ps -e --no-headers | wc -l"], user="root", timeout_s=5).output
        assert int(after) <= int(before) + 1  # клиенты tmux не копятся
        r = backend.exec(name, ["bash", "-c", "setsid sleep 100 &"], user="student", timeout_s=3)
        assert r.exit_code == 0  # и не висит до таймаута клиента docker
    finally:
        backend.remove(name, vol, wipe=False)
        subprocess.run(["docker", "volume", "rm", "-f", vol], capture_output=True)
        subprocess.run(["umount", mnt])
        subprocess.run(["rm", "-rf", img, mnt])


def test_seat_volumes_mountable():
    """Тома мест из deploy.sh монтируются в контейнер (Docker сам loop не подключает — раньше падал вход ученика)."""
    import docker
    client = docker.from_env()
    seats = [v for v in client.volumes.list() if v.name.startswith("trainer-home-seat")]
    assert seats, "нет томов мест — запустите infra/deploy/deploy.sh"
    for v in seats:
        client.containers.run("trainer-sandbox:1", entrypoint=["df", "/home"], volumes={v.name: {"bind": "/home"}},
                              network_mode="none", remove=True)


def test_ssh_to_lab_works_after_host_key_changed(box):
    """known_hosts lobby лежит в томе /home и переживает пересоздание, а ключ сервера lab меняется с пересборкой
    образа: ssh отказывал «Host key for lab has changed», а шлюз lobby не даёт удалить старую запись."""
    backend, name = box
    stale = ("ssh-keygen -q -t ed25519 -N '' -f /tmp/old && mkdir -p ~/.ssh && "
             "echo \"lab $(cut -d' ' -f1,2 /tmp/old.pub)\" >> ~/.ssh/known_hosts")
    assert backend.exec(name, ["bash", "-c", stale], user="lobby", timeout_s=20).exit_code == 0
    container = backend._client.containers.get(name)
    volume = next(m["Name"] for m in container.attrs["Mounts"] if m["Destination"] == "/home")
    backend.remove(name, volume, wipe=False)  # «Пересоздать сервер»: дом остаётся
    backend.ensure(name, {"LESSON_PASSWORD": "kot-les-dom"}, volume)
    time.sleep(1)
    r = backend.exec(name, ["bash", "-lc", "sshpass -p kot-les-dom ssh -o StrictHostKeyChecking=accept-new student@lab whoami"],
                     user="lobby", timeout_s=20)
    assert r.exit_code == 0 and "student" in r.output, r.output


def _screen(tty, seconds: float) -> bytes:
    out, end = b"", time.time() + seconds
    while time.time() < end:
        out += tty.read(0.1) or b""
    return out


def test_terminal_session_survives_reconnect(box):
    """Обрыв соединения (сеть, перезапуск API) не выкидывает с сервера lab: новое подключение — в ту же сессию."""
    backend, name = box
    tty = backend.attach_tty(name, "lobby")
    for line in (b"ssh student@lab\r", b"yes\r", b"kot-les-dom\r"):
        tty.write(line)
        time.sleep(1.5)
    tty.close()  # вкладку закрыли / связь оборвалась
    time.sleep(1)
    again = backend.attach_tty(name, "lobby")
    again.write(b"whoami > /home/student/again.txt\r")
    time.sleep(1.5)
    again.close()
    r = backend.exec(name, ["cat", "/home/student/again.txt"], user="root", timeout_s=10)
    assert r.output.strip() == "student", r.output


def test_tmux_keys_do_not_escape_the_lobby_gate(box):
    """Ctrl+B : (командная строка tmux) и Ctrl+B c (новое окно) не дают оболочку в обход шлюза входа."""
    backend, name = box
    tty = backend.attach_tty(name, "lobby")
    time.sleep(1)

    def keys(*parts: bytes) -> None:  # по одной, как руками: быстрый поток tmux считает вставкой и сочетания не ловит
        for part in parts:
            tty.write(part)
            time.sleep(0.3)
    keys(b"\x02", b":", b"new-window 'touch /home/lobby/esc1'", b"\r")
    keys(b"\x02", b"c", b"touch /home/lobby/esc2\r")
    screen = _screen(tty, 1.5)
    tty.close()
    files = backend.exec(name, ["ls", "/home/lobby"], user="root", timeout_s=10).output
    assert "esc1" not in files and "esc2" not in files, files
    assert "ssh student@lab" in screen.decode("utf-8", "replace")  # подсказка шлюза — ввод попал в шлюз
