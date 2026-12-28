import fcntl
import json
import subprocess
from contextlib import contextmanager

from . import config
from .adapters import antigravity as agent

LABEL = "owner=epimelios"


@contextmanager
def session_lock(*, wait):
    with (config.runtime_dir() / "epimelios.lock").open("a") as lock:
        flags = fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB
        fcntl.flock(lock, flags)
        yield


def call(*args):
    p = subprocess.run(
        [config.executable("hc"), *args],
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
    return config.runtime_dir() / (name + ".manual")


def lookup(name):
    marker = valid(name)
    info = json.loads(call("get", "--json", name))
    if (
        info.get("name") != name
        or info.get("argv") != agent.program()
        or info.get("labels", {}).get("owner") != "epimelios"
        or info.get("keep")
    ):
        raise ValueError("not a managed terminal")
    return info, marker


def manage(args, *, direct=False):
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
            config.workdir(direct=direct),
            "--",
            *agent.program(),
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
        raise ValueError("missing arguments; see epimelios --help")
    op, name, *rest = args
    if op not in ("read", "status", "stop", "send"):
        raise ValueError("unsupported request")
    info, marker = lookup(name)
    manual = marker.exists()
    if op == "status" and not rest:
        return json.dumps(
            {
                "state": info["state"],
                "status": None if manual else info.get("status"),
                "manual": manual,
                "turn": info.get("turn"),
            }
        )
    if manual:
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
            attach = subprocess.Popen([config.executable("hc"), "attach", name])
        except (OSError, ValueError) as exc:
            if not already_manual:
                marker.unlink(missing_ok=True)
            raise ValueError(f"attach failed: {exc}") from exc

    # Once attach starts, only an explicit release can return control.
    with attach:
        if code := attach.wait():
            raise ValueError(
                f"attach failed (status {code}); control not released automatically"
            )
