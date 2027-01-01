import re
import secrets

from .. import config

APP = "antigravity"
NAME = re.compile(r"agy-[0-9a-f]{12}")


def program():
    return [config.executable("agy"), "--sandbox"]


def new_name():
    return "agy-" + secrets.token_hex(6)
