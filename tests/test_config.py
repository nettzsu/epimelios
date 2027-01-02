import io
import os
from unittest.mock import MagicMock

import pytest

from epimelios import config, core, server


def test_fresh_install(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_UID")
    assert config.mode() == config.mode(kanban=True) == "direct"
    monkeypatch.setenv("EPIMELIOS_KANBAN_MODE", "bridge")
    assert config.mode() == "direct"
    assert config.mode(kanban=True) == "bridge"


@pytest.mark.parametrize("hint", ["file", "directory", "uid", "socket", "broken_link"])
def test_bridge_without_listener(monkeypatch, hint):
    if hint != "uid":
        monkeypatch.delenv("EPIMELIOS_UID")
    if hint == "file":
        config.DEFAULT_CONFIG.touch()
    elif hint == "directory":
        config.BRIDGE_DIR.mkdir()
    elif hint == "socket":
        monkeypatch.setenv("EPIMELIOS_SOCKET", "/missing.sock")
    elif hint == "broken_link":
        config.DEFAULT_CONFIG.symlink_to("absent")
    assert config.mode() == config.mode(kanban=True) == "bridge"


def test_missing_runtime_does_not_change_selected_mode(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_UID")
    config.BRIDGE_DIR.mkdir()
    assert config.mode(kanban=True) == "bridge"
    config.BRIDGE_DIR.rmdir()
    assert config.mode(kanban=True) == "bridge"


def test_worker_uid_selects_bridge(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_UID")
    monkeypatch.setenv("HERDR_AGENT_UID", "1234")
    assert config.mode(kanban=True) == "bridge"


def test_default_socket():
    assert config.endpoint() == "/run/epimelios/bridge.sock"


def test_client_only_needs_socket(tmp_path, monkeypatch):
    for key in ("UID", "CWD", "AGY", "HC"):
        monkeypatch.delenv(f"EPIMELIOS_{key}")
    path = str(tmp_path / "bridge.sock")
    monkeypatch.setenv("EPIMELIOS_SOCKET", path)
    client = MagicMock()
    client.makefile.return_value = io.BytesIO(b'{"result":"ok"}\n')
    monkeypatch.setattr(server.socket, "socket", lambda family: client)
    client.__enter__.return_value = client
    assert server.request(["ls"]) == "ok"
    client.connect.assert_called_once_with(path)


def test_invalid_owner_is_reported(monkeypatch):
    monkeypatch.setenv("EPIMELIOS_UID", "oops")
    with pytest.raises(ValueError, match="EPIMELIOS_UID"):
        server.listen()


def test_runtime_uses_private_xdg_directory(monkeypatch, tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    with core.session_lock(wait=False):
        assert (runtime / "epimelios.lock").exists()


def test_shared_runtime_rejected(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError, match="runtime directory"):
        core._marker("agy-a1b2c3d4e5f6")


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
        core.manage(["start", "antigravity"])


def test_toml_settings(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(f"""uid = {os.getuid()}
workdir = "/srv/projects"
socket = "/run/bridge.sock"

[programs]
hc = "/opt/bin/hc"
agy = "/opt/bin/agy"
""")
    monkeypatch.setenv("EPIMELIOS_CONFIG", str(path))
    for key in ("UID", "CWD", "SOCKET", "HC", "AGY"):
        monkeypatch.delenv(f"EPIMELIOS_{key}", raising=False)
    assert config.is_owner()
    assert config.workdir() == "/srv/projects"
    assert config.endpoint() == "/run/bridge.sock"
    assert config.executable("hc") == "/opt/bin/hc"
    assert config.executable("agy") == "/opt/bin/agy"


@pytest.mark.parametrize(
    "entry",
    [
        "uid = true",
        "uid = 1.5",
        "programs = 1",
        "programs.hc = false",
        "workdir = []",
        "socket = 42",
        "workdr = '/work'",
        "programs.ag = '/bin/agy'",
    ],
)
def test_invalid_config(tmp_path, monkeypatch, entry):
    path = tmp_path / "config.toml"
    path.write_text(entry)
    monkeypatch.setenv("EPIMELIOS_CONFIG", str(path))
    monkeypatch.delenv("EPIMELIOS_SOCKET", raising=False)
    with pytest.raises(ValueError, match="config.toml"):
        config.endpoint()


def test_default_config_and_environment_override(monkeypatch):
    config.DEFAULT_CONFIG.write_text('workdir = "/file"')
    assert config.workdir() == "/work"
    monkeypatch.delenv("EPIMELIOS_CWD")
    assert config.workdir() == "/file"


def test_explicit_config_must_exist(monkeypatch, tmp_path):
    monkeypatch.setenv("EPIMELIOS_CONFIG", str(tmp_path / "absent.toml"))
    monkeypatch.delenv("EPIMELIOS_SOCKET", raising=False)
    with pytest.raises(FileNotFoundError, match="absent.toml"):
        config.endpoint()


def test_mode_precedence(monkeypatch):
    config.DEFAULT_CONFIG.write_text('mode = "direct"')
    assert config.mode() == config.mode(kanban=True) == "direct"
    monkeypatch.setenv("EPIMELIOS_MODE", "bridge")
    assert config.mode() == config.mode(kanban=True) == "bridge"
    monkeypatch.setenv("EPIMELIOS_KANBAN_MODE", "direct")
    assert config.mode() == "bridge"
    assert config.mode(kanban=True) == "direct"


@pytest.mark.parametrize("value", ["auto", "", "Direct"])
def test_invalid_mode(monkeypatch, value):
    monkeypatch.setenv("EPIMELIOS_MODE", value)
    with pytest.raises(ValueError, match="mode"):
        config.mode()


def test_invalid_mode_in_file():
    config.DEFAULT_CONFIG.write_text('mode = "auto"')
    with pytest.raises(ValueError, match="mode"):
        config.mode()
