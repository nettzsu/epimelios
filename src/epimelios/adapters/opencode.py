import re
import secrets

from .. import config

APP = "opencode"
BINARY = "opencode"
LABEL = "OpenCode"
FINISH_STATES = ("done", "idle")
NAME = re.compile(r"opencode-[0-9a-f]{12}")


def program():
    return [config.executable("opencode"), "--standalone"]


def new_name():
    return "opencode-" + secrets.token_hex(6)
