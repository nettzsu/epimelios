import fcntl
import json
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path

hc = os.environ["TALARIA_HC"]
owner = int(os.environ["TALARIA_UID"])
workdir = os.environ["TALARIA_CWD"]
program = ["/run/current-system/sw/bin/agy", "--sandbox"]
runtime = Path(f"/run/user/{owner}")
endpoint = "/run/talaria.sock"
label = "owner=talaria"
usage = """Usage:
  talaria start
  talaria ls
  talaria status <NAME>
  talaria send <NAME> <TEXT>
  talaria read <NAME>
  talaria stop <NAME>
  talaria take <NAME>
  talaria release <NAME>"""


def call(*args):
    p = subprocess.run(
        [hc, *args],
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
    if not re.fullmatch(r"agy-[0-9a-f]{12}", name):
        raise ValueError("expected a managed session name")
    return runtime / (name + ".manual")


def lookup(name):
    marker = valid(name)
    info = json.loads(call("get", "--json", name))
    if (
        info.get("name") != name
        or info.get("argv") != program
        or info.get("labels", {}).get("owner") != "talaria"
        or info.get("keep")
    ):
        raise ValueError("not a managed terminal")
    return info, marker


def manage(args):
    if args == ["start"]:
        name = "agy-" + secrets.token_hex(6)
        call(
            "run",
            "--bg",
            "--no-parent",
            "--no-notify",
            "--name",
            name,
            "--label",
            label,
            "--cwd",
            workdir,
            "--",
            *program,
        )
        return name
    if args == ["ls"]:
        rows = json.loads(call("ls", "--json", "--label", label))["terminals"]
        return "\n".join(
            r["name"]
            for r in rows
            if re.fullmatch(r"agy-[0-9a-f]{12}", r.get("name") or "")
            and "/" not in r["address"]
        )
    if len(args) < 2:
        raise ValueError(usage)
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
        text = rest[0]
        if (
            not text.strip()
            or text.lstrip().startswith(("!", "/"))
            or not text.isprintable()
        ):
            raise ValueError("one plain-text prompt required")
        if (info.get("status") or {}).get("app") != "antigravity":
            raise ValueError("agent not ready")
        if info["status"].get("state") != "idle":
            raise ValueError("agent must be idle to receive a prompt")
        return call("send", "--if", "idle", "--", name, text)
    raise ValueError("unsupported request")


def main(args):
    if not args or args in (["-h"], ["--help"]):
        print(usage)
        return
    if args == ["--serve"]:
        if os.getuid() != owner:
            raise ValueError("owner only")
        data = sys.stdin.buffer.readline(16385)
        if len(data) > 16384 or not data.endswith(b"\n"):
            raise ValueError("invalid request size")
        request = json.loads(data)
        if not isinstance(request, list) or not all(
            isinstance(s, str) for s in request
        ):
            raise ValueError("expected strings")
        with (runtime / "talaria.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print(json.dumps({"result": manage(request)}))
    elif args == ["ls"] and os.getuid() == owner:
        print(manage(args))
    elif len(args) == 2 and args[0] in ("take", "release"):
        if os.getuid() != owner:
            raise ValueError("owner only")
        with (runtime / "talaria.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            _, marker = lookup(args[1])
            if args[0] == "release":
                marker.unlink(missing_ok=True)
                return
            already_manual = marker.exists()
            if not already_manual:
                marker.touch(exist_ok=False)
        try:
            subprocess.run([hc, "attach", args[1]], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            if not already_manual:
                marker.unlink(missing_ok=True)
            raise ValueError(f"attach failed: {exc}") from exc
    else:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(85)
            s.connect(endpoint)
            s.sendall(json.dumps(args, ensure_ascii=False).encode() + b"\n")
            reply = json.loads(s.makefile("rb").readline())
            if "error" in reply:
                sys.exit(reply["error"])
            print(reply["result"])


try:
    main(sys.argv[1:])
except (ValueError, OSError, subprocess.TimeoutExpired) as e:
    if sys.argv[1:] == ["--serve"]:
        print(json.dumps({"error": str(e)}))
    else:
        sys.exit(str(e))
