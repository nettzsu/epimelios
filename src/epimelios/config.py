import os
import shutil
import stat
import tomllib
from functools import cache
from importlib.util import find_spec
from pathlib import Path

DEFAULT_CONFIG = Path("/etc/epimelios/config.toml")
DEFAULT_SOCKET = "/run/epimelios/bridge.sock"
BRIDGE_DIR = Path(DEFAULT_SOCKET).parent


@cache
def _load(path, *, optional):
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        if optional:
            return {}
        raise
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path}: {exc}") from exc

    programs = data.pop("programs", {})
    if not isinstance(programs, dict):
        raise ValueError(f"{path}: expected a [programs] table")  # noqa: TRY004 - invalid file content
    for key in data.keys() - {"uid", "workdir", "socket", "mode"}:
        raise ValueError(f"{path}: unknown setting {key}")
    for key in programs.keys() - {"hc", "agy", "codex", "opencode"}:
        raise ValueError(f"{path}: unknown program {key}")
    settings = data | programs
    for key, value in settings.items():
        if key == "mode":
            if value not in ("bridge", "direct"):
                raise ValueError(f"{path}: expected bridge or direct mode")
        elif key == "uid":
            if type(value) is not int or value < 0:
                raise ValueError(f"{path}: expected a non-negative integer for uid")
        elif not isinstance(value, str) or not os.path.isabs(value):
            raise ValueError(f"{path}: expected an absolute path for {key}")
    return settings


def _setting(env, key, default=None):
    if env in os.environ:
        return os.environ[env]
    path = Path(os.environ.get("EPIMELIOS_CONFIG", DEFAULT_CONFIG))
    data = _load(path, optional="EPIMELIOS_CONFIG" not in os.environ)
    return data.get(key, default)


def hermes_python():
    explicit = os.environ.get("EPIMELIOS_HERMES_PYTHON")
    if explicit:
        return explicit
    home = Path.home()
    path = home / ".config/epimelios/kanban.toml"
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        pass
    else:
        python = data.get("python")
        if (
            set(data) != {"python"}
            or not isinstance(python, str)
            or not os.path.isabs(python)
        ):
            raise ValueError(f"{path}: expected an absolute path for python")
        return python
    if find_spec("hermes_cli") is not None:
        return None
    # Keep the venv path intact: resolving bin/python would lose its packages.
    for folder in (".hermes/hermes-agent/venv", ".local/share/uv/tools/hermes-agent"):
        python = home / folder / "bin/python"
        if python.is_file() and os.access(python, os.X_OK):
            return str(python)
    return None


def _bridge_configured(kanban):
    if "EPIMELIOS_UID" in os.environ or "EPIMELIOS_SOCKET" in os.environ:
        return True
    if kanban and "HERDR_AGENT_UID" in os.environ:
        return True
    return "EPIMELIOS_CONFIG" in os.environ or _bridge_paths(DEFAULT_CONFIG, BRIDGE_DIR)


@cache
def _bridge_paths(config_file, runtime):
    # Keep a running worker on its original transport across service restarts.
    # An empty file, a broken symlink or an offline socket directory still
    # signals a bridge. Only absence is a reason to default to direct.
    for path in (config_file, runtime):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return True
    return False


def mode(*, kanban=False):
    if kanban and "EPIMELIOS_KANBAN_MODE" in os.environ:
        value = os.environ["EPIMELIOS_KANBAN_MODE"]
    else:
        value = _setting("EPIMELIOS_MODE", "mode")
        if value is None:
            return "bridge" if _bridge_configured(kanban) else "direct"
    if value not in ("bridge", "direct"):
        raise ValueError("Expected bridge or direct mode")
    return value


def endpoint():
    return _setting("EPIMELIOS_SOCKET", "socket", DEFAULT_SOCKET)


def owner_uid(*, direct=False):
    uid = _setting("EPIMELIOS_UID", "uid")
    if uid is None:
        return os.getuid() if direct else None
    if not str(uid).isascii() or not str(uid).isdecimal():
        raise ValueError("invalid EPIMELIOS_UID")
    return int(uid)


def is_owner(*, direct=False):
    return os.getuid() == owner_uid(direct=direct)


def runtime_dir():
    path = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    info = path.stat()
    if (
        not path.is_absolute()
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError(f"expected a private runtime directory: {path}")
    return path


def program_enabled(name):
    return _setting(f"EPIMELIOS_{name.upper()}", name) is not None


def executable(name):
    key = f"EPIMELIOS_{name.upper()}"
    path = _setting(key, name)
    if path is None:
        path = shutil.which(name)
        if path is None:
            raise ValueError(f"{name} not found on PATH; set {key}")
    if not os.path.isabs(path):
        raise ValueError(f"expected an absolute path for {key}")
    return path


def workdir(*, direct=False):
    path = _setting("EPIMELIOS_CWD", "workdir")
    if path is None:
        if direct:
            return os.getcwd()
        raise ValueError("Set EPIMELIOS_CWD to an absolute project path")
    if not os.path.isabs(path):
        raise ValueError("expected an absolute path for EPIMELIOS_CWD")
    return path
