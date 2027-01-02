import fcntl
import json
import shutil
import subprocess
from contextlib import contextmanager

from . import config
from .adapters import antigravity, codex, opencode

AGENTS = {agent.APP: agent for agent in (antigravity, codex, opencode)}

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


def _enabled(agent, *, direct):
    return direct or config.program_enabled(agent.BINARY)


def _agent(name, *, direct):
    for agent in AGENTS.values():
        if agent.NAME.fullmatch(name) and _enabled(agent, direct=direct):
            return agent
    return None


def _marker(name):
    return config.runtime_dir() / (name + ".manual")


def lookup(name, *, direct=False):
    agent = _agent(name, direct=direct)
    if agent is None:
        raise ValueError("expected a managed session name")
    marker = _marker(name)
    info = json.loads(call("get", "--json", name))
    if (
        info.get("name") != name
        or info.get("argv") != agent.program()
        or info.get("labels", {}).get("owner") != "epimelios"
        or info.get("keep")
    ):
        raise ValueError("not a managed terminal")
    return info, marker, agent


def manage(args, *, direct=False):
    if (
        args == ["start"]
        or (len(args) == 2 and args[0] == "start")
        or (len(args) == 2 and args[0] == "doctor")
    ):
        agent = AGENTS.get(args[1]) if len(args) == 2 else antigravity
        if agent is None:
            raise ValueError("unsupported agent")
        if not _enabled(agent, direct=direct):
            raise ValueError(
                f"{agent.LABEL} is not enabled on this bridge; configure programs.{agent.BINARY}"
            )
        if args[0] == "doctor":
            if not shutil.which(agent.program()[0]):
                raise ValueError(f"Check the owner's {agent.APP} executable")
            call("ls", "--json", "--label", LABEL)
            return ""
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
            if _agent(r.get("name") or "", direct=direct) and "/" not in r["address"]
        )
    if len(args) < 2:
        raise ValueError("missing arguments; see epimelios --help")
    op, name, *rest = args
    if op not in ("read", "status", "stop", "send"):
        raise ValueError("unsupported request")
    info, marker, agent = lookup(name, direct=direct)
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
        return call(*_prompt_args(agent, name, rest[0], info.get("status") or {}))
    raise ValueError("unsupported request")


def handoff(action, name):
    with session_lock(wait=True):
        info, marker, _ = lookup(name, direct=config.mode() == "direct")
        if action == "release":
            marker.unlink(missing_ok=True)
            return
        if info["state"] != "live":
            raise ValueError("session is not live")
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


def _prompt_args(agent, name, text, status):
    if (
        not text.strip()
        or text.lstrip().startswith(("!", "/"))
        or not text.isprintable()
    ):
        raise ValueError("one plain-text prompt required")
    if status.get("app") != agent.APP:
        raise ValueError("agent not ready")
    if status.get("state") != "idle":
        raise ValueError("agent must be idle to receive a prompt")
    return ("send", "--if", "idle", "--", name, text)
