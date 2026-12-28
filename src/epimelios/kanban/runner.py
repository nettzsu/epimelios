import logging
import os
import time

from epimelios import config

from . import AttemptFailed, BackendUnavailable, agent_uid, exchange, run_once


def check_settings(*, create=False):
    uid = agent_uid()
    if config.mode(kanban=True) == "direct" and (
        not config.is_owner(direct=True) or os.getuid() != uid
    ):
        raise ValueError("Direct mode requires the configured owner UID")
    exchange(create=create)


def run_worker(watch):
    check_settings(create=True)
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
