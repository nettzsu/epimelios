import json
import os
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import config, core, server


@dataclass(frozen=True)
class Result:
    session: str
    turn: int
    report: bytes


class ExistingAttempt(FileExistsError):
    """The exchange directory is still in use or awaits recovery."""


def transport(mode):
    if mode == "bridge":
        return _bridge
    if mode != "direct":
        raise ValueError("Expected bridge or direct mode")
    if not config.is_owner(direct=True):
        raise PermissionError("Direct mode requires the configured owner UID")
    return _direct


def check_ready(mode, agent=None):
    """Check transport and hc before a caller claims work."""
    request = transport(mode)
    if agent is not None:
        _read(request, "doctor", agent)
    else:
        _read(request, "ls")


def execute(
    assignment: str,
    *,
    directory: Path,
    agent_uid: int,
    mode: str = "bridge",
    agent: str,
    progress: Callable[[str, str], None] | None = None,
) -> Result:
    """Run one review. The caller owns cleanup after accepting the report."""
    adapter = core.AGENTS[agent]
    if mode == "direct" and os.getuid() != agent_uid:
        raise PermissionError("Direct mode requires the configured owner UID")
    request = transport(mode)
    if not directory.is_absolute():
        raise ValueError("Expected an absolute exchange path")
    try:
        directory.mkdir(mode=0o770)
    except FileExistsError as exc:
        raise ExistingAttempt(directory) from exc
    task = directory / "task.md"
    with task.open("x", encoding="utf-8") as stream:
        stream.write(assignment)
    # Reserve the recovery file before asking the backend to create anything.
    name = None
    try:
        with (directory / "session").open("x", encoding="ascii") as stream:
            name = request("start", agent)
            if not adapter.NAME.fullmatch(name):
                raise ValueError("Invalid session name")
            stream.write(name)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        if name is not None:
            raise RuntimeError(
                f"Cannot persist session; inspect {name} before retrying"
            ) from exc
        raise
    turn = _collect(name, task, progress, request, agent)
    report = read_report(directory, agent_uid)
    request("stop", name)
    if name in _read(request, "ls").splitlines():
        raise RuntimeError("Session still listed")
    return Result(name, turn, report)


def _direct(*args):
    with core.session_lock(wait=False):
        return core.manage(list(args), direct=True)


def _bridge(*args):
    return server.request(list(args))


def _read(request, op, *args):
    for delay in (0.1, 0.2, 0.4, 0.8):
        try:
            return request(op, *args)
        except BlockingIOError:
            time.sleep(delay)
    return request(op, *args)


def _collect(name, task, progress, request, agent):
    adapter = core.AGENTS[agent]
    submitted = False
    baseline = None
    deadline = time.monotonic() + 300
    paused_since = None
    pause_left = 900
    blocked_since = None
    while True:
        info = json.loads(_read(request, "status", name))
        now = time.monotonic()
        if info["state"] != "live":
            raise RuntimeError("Session ended")
        status = info["status"] or {}
        state = "manual" if info["manual"] else status.get("state") or "starting"
        if progress is not None:
            progress(name, state)
        if paused_since is not None:
            elapsed = now - paused_since
            if elapsed >= pause_left:
                raise TimeoutError("manual control exceeded pause budget")
            if info["manual"]:
                time.sleep(2)
                continue
            deadline += elapsed
            pause_left -= elapsed
            paused_since = None
        if now >= deadline:
            raise TimeoutError("No new completed turn")
        if info["manual"]:
            paused_since = now
            blocked_since = None
        elif state == "blocked":
            if blocked_since is None:
                blocked_since = now
            elif now - blocked_since >= 120:
                raise RuntimeError("Agent blocked")
        else:
            blocked_since = None
            if state == "error":
                raise RuntimeError("Agent error")
            if status.get("app") == agent and (
                state == "idle" or state in adapter.FINISH_STATES
            ):
                turn = info.get("turn")
                if type(turn) is not int or turn < 0:
                    raise RuntimeError("Invalid agent turn")
                if not submitted and state == "idle":
                    baseline = turn
                    submitted = True
                    policy = (
                        "Use only read-only file commands for inspection and apply_patch for the report. Do not run project code, access the network, edit the project or use subagents."
                        if agent == "codex"
                        else "Do not execute commands, edit the project or use subagents."
                    )
                    request(
                        "send",
                        name,
                        f"Read {task} for a read-only review. {policy} Write only the finished Markdown report to {task.parent}/result.md.",
                    )
                elif submitted:
                    if turn < baseline or turn > baseline + 1:
                        raise RuntimeError("Ambiguous agent turn; inspect session")
                    if state in adapter.FINISH_STATES and turn == baseline + 1:
                        return turn
        time.sleep(2)


def read_report(folder, uid):
    directory = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(
            "result.md", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
    finally:
        os.close(directory)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_nlink != 1
            or meta.st_uid != uid
            or not 0 < meta.st_size <= 65536
        ):
            raise ValueError("Invalid report file")
        data = stream.read(65537)
        if len(data) != meta.st_size or os.fstat(fd).st_mtime_ns != meta.st_mtime_ns:
            raise ValueError("Report changed during read")
        if not data.decode("utf-8").strip() or b"\0" in data:
            raise ValueError("Invalid report text")
        return data
