import json
import os
import signal
import socket
import socketserver
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from . import config, core


def _reply(stream):
    try:
        if not config.is_owner():
            raise ValueError("owner only")
        data = stream.readline(16385)
        if len(data) > 16384 or not data.endswith(b"\n"):
            raise ValueError("invalid request size")
        request = json.loads(data)
        if not isinstance(request, list) or not all(
            isinstance(s, str) for s in request
        ):
            raise ValueError("expected strings")
        with core.session_lock(wait=False):
            return {"result": core.manage(request)}
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def serve():
    print(json.dumps(_reply(sys.stdin.buffer)))


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        signal.signal(signal.SIGALRM, _stop)
        os.umask(0o077)
        signal.alarm(80)
        reply = _reply(self.rfile)
        with suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write((json.dumps(reply) + "\n").encode())


class _Server(socketserver.ForkingMixIn, socketserver.UnixStreamServer):
    max_children = 4

    def server_close(self):
        # ForkingMixIn waits for workers, including clients stuck mid-request.
        for pid in self.active_children or ():
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
        super().server_close()


def _stop(signum, frame):
    raise SystemExit(0)


def listen():
    if not config.is_owner():
        raise ValueError("owner only")
    config.runtime_dir()
    path = Path(config.endpoint())
    parent = path.parent.stat()
    if (
        not path.is_absolute()
        or parent.st_uid not in (0, os.getuid())
        or parent.st_mode & 0o022
    ):
        raise ValueError("expected a trusted socket directory")
    with _Server(str(path), _Handler, bind_and_activate=False) as server:
        previous = os.umask(0o077)
        try:
            server.server_bind()
        finally:
            os.umask(previous)
        bound = path.lstat()
        try:
            path.chmod(0o660)
            server.server_activate()
            signal.signal(signal.SIGTERM, _stop)
            signal.signal(signal.SIGINT, _stop)
            server.serve_forever()
        finally:
            if path.exists() and os.path.samestat(bound, path.lstat()):
                path.unlink()


def request(args):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(85)
        s.connect(config.endpoint())
        s.sendall(json.dumps(args, ensure_ascii=False).encode() + b"\n")
        reply = json.loads(s.makefile("rb").readline())
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["result"]
