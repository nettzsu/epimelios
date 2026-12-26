from unittest.mock import MagicMock

import pytest

from epimelios import config, core, server


def test_client_only_needs_socket(tmp_path, monkeypatch):
    for key in ("UID", "CWD", "AGY", "HC"):
        monkeypatch.delenv(f"EPIMELIOS_{key}")
    path = str(tmp_path / "bridge.sock")
    monkeypatch.setenv("EPIMELIOS_SOCKET", path)
    client = MagicMock()
    client.makefile.return_value.readline.return_value = b'{"result":"ok"}'
    monkeypatch.setattr(server.socket, "socket", lambda family: client)
    client.__enter__.return_value = client
    assert server.request(["ls"]) == "ok"
    client.connect.assert_called_once_with(path)


def test_invalid_owner_is_reported(monkeypatch, capsys):
    monkeypatch.setenv("EPIMELIOS_UID", "oops")
    server.serve()
    assert "EPIMELIOS_UID" in capsys.readouterr().out


def test_runtime_uses_private_xdg_directory(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    with core.session_lock(wait=False):
        assert (runtime / "epimelios.lock").exists()


def test_shared_runtime_rejected(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError, match="runtime directory"):
        core.valid("agy-a1b2c3d4e5f6")


@pytest.mark.parametrize("name", ["hc", "agy"])
def test_find_program_on_path(monkeypatch, tmp_path, name):
    monkeypatch.delenv(f"EPIMELIOS_{name.upper()}", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    program = tmp_path / name
    program.touch(mode=0o700)
    assert config.executable(name) == str(program)


def test_start_requires_workdir(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_CWD", raising=False)
    with pytest.raises(ValueError, match="EPIMELIOS_CWD"):
        core.manage(["start"])
