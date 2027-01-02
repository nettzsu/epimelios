import re
import secrets

from .. import config

APP = "codex"
BINARY = "codex"
LABEL = "Codex"
FINISH_STATES = ("done",)
NAME = re.compile(r"codex-[0-9a-f]{12}")


def program():
    return [
        config.executable("codex"),
        "--no-daemon",
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "on-request",
    ]


def new_name():
    return "codex-" + secrets.token_hex(6)
