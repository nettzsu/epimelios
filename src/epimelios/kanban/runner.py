import logging
import os
import time
from pathlib import Path

from epimelios import config

from . import AttemptFailed, BackendUnavailable, run_once


def check_settings():
    directory = Path(os.environ.get("HERDR_KANBAN_DIR", ""))
    if (
        not directory.is_absolute()
        or not directory.is_dir()
        or not os.access(directory, os.W_OK | os.X_OK)
    ):
        raise ValueError("HERDR_KANBAN_DIR must be an absolute writable directory")
    uid = os.environ.get("HERDR_AGENT_UID", "")
    if not uid.isascii() or not uid.isdecimal():
        raise ValueError("Set HERDR_AGENT_UID to a numeric UID")
    mode = config.mode(kanban=True)
    if mode == "direct" and (not config.is_owner() or os.getuid() != int(uid)):
        raise ValueError("Direct mode requires the configured owner UID")


def run_worker(watch):
    check_settings()
    while True:
        try:
            processed = run_once()
        except (BackendUnavailable, AttemptFailed) as exc:
            if not watch:
                raise SystemExit(str(exc)) from exc
            logging.getLogger(__name__).warning(
                "%s; waiting before checking the queue", exc
            )
            time.sleep(30)
            continue
        if not watch:
            return
        if not processed:
            time.sleep(5)
