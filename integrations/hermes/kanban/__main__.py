import argparse
import logging
import os
import time
from pathlib import Path

from epimelios import config

from . import AttemptFailed, BackendUnavailable, run_once


def main():
    parser = argparse.ArgumentParser(
        description="Run one ready Antigravity card on the herdr board.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="Keep processing cards serially; poll every five seconds when idle.",
    )
    args = parser.parse_args()
    directory = Path(os.environ.get("HERDR_KANBAN_DIR", ""))
    if (
        not directory.is_absolute()
        or not directory.is_dir()
        or not os.access(directory, os.W_OK | os.X_OK)
    ):
        parser.error("HERDR_KANBAN_DIR must be an absolute writable directory")
    uid = os.environ.get("HERDR_AGENT_UID", "")
    if not uid.isascii() or not uid.isdecimal():
        parser.error("Set HERDR_AGENT_UID to a numeric UID")
    mode = os.environ.get("EPIMELIOS_KANBAN_MODE", "bridge")
    if mode == "direct":
        if not config.is_owner() or os.getuid() != int(uid):
            parser.error("Direct mode requires the configured owner UID")
    elif mode != "bridge":
        parser.error("Expected bridge or direct mode")
    while True:
        try:
            processed = run_once()
        except (BackendUnavailable, AttemptFailed) as exc:
            if not args.watch:
                parser.exit(1, f"{exc}\n")
            logging.getLogger(__name__).warning(
                "%s; waiting before checking the queue", exc
            )
            time.sleep(30)
            continue
        if not args.watch:
            return
        if not processed:
            time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130) from None
