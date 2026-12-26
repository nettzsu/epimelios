import json
import os
import socket
import subprocess
import sys

from . import core

ENDPOINT = "/run/epimelios.sock"


def serve():
    try:
        if os.getuid() != core.OWNER:
            raise ValueError("owner only")
        data = sys.stdin.buffer.readline(16385)
        if len(data) > 16384 or not data.endswith(b"\n"):
            raise ValueError("invalid request size")
        request = json.loads(data)
        if not isinstance(request, list) or not all(
            isinstance(s, str) for s in request
        ):
            raise ValueError("expected strings")
        with core.session_lock(wait=False):
            print(json.dumps({"result": core.manage(request)}))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error": str(exc)}))


def request(args):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(85)
        s.connect(ENDPOINT)
        s.sendall(json.dumps(args, ensure_ascii=False).encode() + b"\n")
        reply = json.loads(s.makefile("rb").readline())
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["result"]
