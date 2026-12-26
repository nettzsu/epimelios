import fcntl
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

from .adapters import antigravity as agent

HC = os.environ["TALARIA_HC"]
OWNER = int(os.environ["TALARIA_UID"])
WORKDIR = os.environ["TALARIA_CWD"]
RUNTIME = Path(f"/run/user/{OWNER}")
LABEL = "owner=talaria"

USAGE = """Usage:
  talaria start
  talaria ls
  talaria status <NAME>
  talaria send <NAME> <TEXT>
  talaria read <NAME>
  talaria stop <NAME>
  talaria take <NAME>
  talaria release <NAME>"""


@contextmanager
def session_lock(*, wait):
    with (RUNTIME / "talaria.lock").open("a") as lock:
        flags = fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB
        fcntl.flock(lock, flags)
        yield


def call(*args):
    p = subprocess.run(
        [HC, *args],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=70,
    )
    if p.returncode:
        raise ValueError("hc " + args[0] + " failed; check status before retrying")
    return p.stdout


def valid(name):
    if not agent.NAME.fullmatch(name):
        raise ValueError("expected a managed session name")
    return RUNTIME / (name + ".manual")


def lookup(name):
    marker = valid(name)
    info = json.loads(call("get", "--json", name))
    if (
        info.get("name") != name
        or info.get("argv") != agent.PROGRAM
        or info.get("labels", {}).get("owner") != "talaria"
        or info.get("keep")
    ):
        raise ValueError("not a managed terminal")
    return info, marker


def manage(args):
    if args == ["start"]:
        name = agent.new_name()
        call(
            "run",
            "--bg",
            "--no-parent",
            "--no-notify",
            "--name",
            name,
            "--label",
            LABEL,
            "--cwd",
            WORKDIR,
            "--",
            *agent.PROGRAM,
        )
        return name
    if args == ["ls"]:
        rows = json.loads(call("ls", "--json", "--label", LABEL))["terminals"]
        return "\n".join(
            r["name"]
            for r in rows
            if agent.NAME.fullmatch(r.get("name") or "") and "/" not in r["address"]
        )
    if len(args) < 2:
        raise ValueError(USAGE)
    op, name, *rest = args
    if op not in ("read", "status", "stop", "send"):
        raise ValueError("unsupported request")
    info, marker = lookup(name)
    if op == "status" and not rest:
        return json.dumps(
            {
                "state": info["state"],
                "status": None if marker.exists() else info.get("status"),
                "manual": marker.exists(),
                "turn": info.get("turn"),
            }
        )
    if marker.exists():
        raise ValueError("manual control; owner must release first")
    if op == "read" and not rest:
        return call("read", "--lines", "40", name)
    if op == "stop" and not rest:
        if info["state"] == "live":
            call("kill", name)
        return call("rm", name)
    if op == "send" and len(rest) == 1:
        return call(*agent.prompt_args(name, rest[0], info.get("status") or {}))
    raise ValueError("unsupported request")


def handoff(action, name):
    with session_lock(wait=True):
        _, marker = lookup(name)
        if action == "release":
            marker.unlink(missing_ok=True)
            return
        already_manual = marker.exists()
        if not already_manual:
            marker.touch(exist_ok=False)
    try:
        subprocess.run([HC, "attach", name], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        if not already_manual:
            marker.unlink(missing_ok=True)
        raise ValueError(f"attach failed: {exc}") from exc
