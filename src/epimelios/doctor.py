"""Probe the selected transport without creating a session or claiming work."""

import os
import subprocess
import sys
from pathlib import Path

from . import config, executor


def _owner():
    if not config.is_owner():
        raise ValueError(
            "Set EPIMELIOS_UID to the Herdr owner's UID and run as that user"
        )


def _program(name):
    path = config.executable(name)
    if not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise ValueError(f"{path} is not executable; check EPIMELIOS_{name.upper()}")
    return path


def _workdir():
    path = Path(config.workdir())
    if not path.is_dir() or not os.access(path, os.X_OK):
        raise ValueError(f"Cannot enter {path}; check EPIMELIOS_CWD")
    return path


def run(*, kanban=False):
    mode = config.mode(kanban=kanban)
    print(f"mode: {mode}")
    failed = False

    def check(label, probe):
        nonlocal failed
        try:
            value = probe()
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            print(f"FAIL {label}: {exc}", file=sys.stderr)
            failed = True
        else:
            print(f"ok   {label}" + (f": {value}" if value is not None else ""))

    if kanban:
        from .kanban import check_board
        from .kanban.runner import check_settings

        check("worker settings", check_settings)
        check("herdr board", check_board)
    if mode == "direct":
        check("owner", _owner)
        check("private runtime", config.runtime_dir)
        check("workdir", _workdir)
        check("hc", lambda: _program("hc"))
        check("agy", lambda: _program("agy"))
        label = "hc ls"
    else:
        label = f"bridge at {config.endpoint()}"
    if not failed:
        check(label, lambda: executor.check_ready(mode))
    if failed:
        raise SystemExit(1)
