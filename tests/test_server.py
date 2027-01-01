import io
import json
import signal
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from epimelios import core, server


def test_non_owner_cannot_serve(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_UID")
    assert server._reply(io.BytesIO(b'["ls"]\n')) == {"error": "owner only"}


@pytest.mark.parametrize(
    "data",
    [
        b'["start", "sh"]\n',
        b'["start", "codex", "--yolo"]\n',
        b'["status", "codex-a1b2c3d4e5f6"]\n',
        b"{}\n",
        b"[1]\n",
        b'["ls"]',
        b" " * 16384 + b"\n",
        b'["take", "agy-a1b2c3d4e5f6"]\n',
        b'["read", "remote/t1"]\n',
    ],
)
def test_invalid_requests_never_reach_hc(data, monkeypatch):
    monkeypatch.setattr(core, "call", lambda *args: pytest.fail("unexpected hc call"))
    assert "error" in server._reply(io.BytesIO(data))


def test_hc_timeout_does_not_echo_arguments(monkeypatch):
    def timeout(*args):
        raise subprocess.TimeoutExpired(["hc", "send", "private prompt"], 70)

    monkeypatch.setattr(core, "call", timeout)
    error = server._reply(io.BytesIO(b'["ls"]\n'))["error"]
    assert "private prompt" not in error
    assert "check status" in error


def test_list_reply(monkeypatch):
    monkeypatch.setattr(core, "call", lambda *args: '{"terminals": []}')
    assert server._reply(io.BytesIO(b'["ls"]\n')) == {"result": ""}


@pytest.fixture
def endpoint(monkeypatch):
    # pytest's nested tmp_path can exceed the Unix socket path limit.
    with TemporaryDirectory() as directory:
        path = Path(directory) / "sock"
        monkeypatch.setenv("EPIMELIOS_SOCKET", str(path))
        yield path


@pytest.fixture
def foreground(endpoint):
    with subprocess.Popen([sys.executable, "-m", "epimelios", "serve"]) as process:
        try:
            deadline = time.monotonic() + 5
            while not endpoint.exists():
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(0.01)
            yield process
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
    assert not endpoint.exists()


def connect(endpoint):
    client = socket.socket(socket.AF_UNIX)
    client.settimeout(3)
    deadline = time.monotonic() + 3
    while True:
        try:
            client.connect(str(endpoint))
            return client
        except ConnectionRefusedError:
            if time.monotonic() >= deadline:
                client.close()
                raise
            time.sleep(0.01)


@pytest.mark.parametrize("partial", [b"", b'{"result": "ok"}'])
def test_interrupted_reply(endpoint, partial):
    with socket.socket(socket.AF_UNIX) as listener, ThreadPoolExecutor() as pool:
        listener.bind(str(endpoint))
        listener.listen()
        listener.settimeout(3)
        response = pool.submit(server.request, ["ls"])
        client, _ = listener.accept()
        with client:
            client.settimeout(3)
            with client.makefile("rb") as stream:
                assert json.loads(stream.readline()) == ["ls"]
            client.sendall(partial)
        with pytest.raises(ValueError, match="incomplete reply.*check status"):
            response.result(timeout=3)


def test_request_alarm_during_stop_returns_error(endpoint, monkeypatch):
    name = "agy-a1b2c3d4e5f6"

    def hc(op, *_):
        if op == "get":
            return json.dumps(
                {
                    "name": name,
                    "argv": core.antigravity.program(),
                    "labels": {"owner": "epimelios"},
                    "state": "live",
                }
            )
        assert op == "kill"
        signal.raise_signal(signal.SIGALRM)

    monkeypatch.setattr(core, "call", hc)
    with (
        server._Server(str(endpoint), server._Handler) as bridge,
        connect(endpoint) as client,
    ):
        client.sendall(json.dumps(["stop", name]).encode() + b"\n")
        bridge.handle_request()
        with client.makefile("rb") as stream:
            reply = stream.readline()
        assert reply.endswith(b"\n")
        assert "timed out; check status" in json.loads(reply)["error"]


def test_foreground_server(endpoint, foreground):
    with connect(endpoint) as stalled:
        stalled.sendall(b"[")
        assert endpoint.stat().st_mode & 0o777 == 0o660
        with connect(endpoint) as client:
            client.sendall(b'["take", "agy-a1b2c3d4e5f6"]\n')
            with client.makefile("rb") as stream:
                assert json.loads(stream.readline()) == {"error": "unsupported request"}
        foreground.terminate()
        assert foreground.wait(timeout=3) == 0


def test_server_rejects_writable_parent(tmp_path, monkeypatch):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    monkeypatch.setenv("EPIMELIOS_SOCKET", str(shared / "bridge.sock"))
    monkeypatch.setattr(server, "_Server", lambda *_: pytest.fail("unexpected bind"))
    with pytest.raises(ValueError, match="socket directory"):
        server.listen()


def test_server_preserves_existing_file(endpoint):
    path = endpoint
    path.write_text("keep")
    with pytest.raises(OSError):
        server.listen()
    assert path.read_text() == "keep"


def test_foreground_requires_owner(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_UID")
    with pytest.raises(ValueError, match="owner only"):
        server.listen()


def test_busy_lock_is_distinct(endpoint, foreground):
    with core.session_lock(wait=True), pytest.raises(BlockingIOError):
        server.request(["status", "agy-123456abcdef"])
