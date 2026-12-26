import os
import shutil
import stat
from pathlib import Path


def endpoint():
    return os.environ.get("EPIMELIOS_SOCKET", "/run/epimelios.sock")


def is_owner():
    uid = os.environ.get("EPIMELIOS_UID")
    if uid is None:
        return False
    try:
        return os.getuid() == int(uid)
    except ValueError:
        raise ValueError("invalid EPIMELIOS_UID") from None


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


def executable(name):
    key = f"EPIMELIOS_{name.upper()}"
    path = os.environ.get(key)
    if path is None:
        path = shutil.which(name)
        if path is None:
            raise ValueError(f"{name} not found on PATH; set {key}")
    if not os.path.isabs(path):
        raise ValueError(f"expected an absolute path for {key}")
    return path


def workdir():
    path = os.environ.get("EPIMELIOS_CWD", "")
    if not os.path.isabs(path):
        raise ValueError("expected an absolute path for EPIMELIOS_CWD")
    return path
