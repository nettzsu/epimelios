import re
import secrets

from .. import config

NAME = re.compile(r"agy-[0-9a-f]{12}")


def program():
    return [config.executable("agy"), "--sandbox"]


def new_name():
    return "agy-" + secrets.token_hex(6)


def prompt_args(name, text, status):
    if (
        not text.strip()
        or text.lstrip().startswith(("!", "/"))
        or not text.isprintable()
    ):
        raise ValueError("one plain-text prompt required")
    if status.get("app") != "antigravity":
        raise ValueError("agent not ready")
    if status.get("state") != "idle":
        raise ValueError("agent must be idle to receive a prompt")
    return ("send", "--if", "idle", "--", name, text)
