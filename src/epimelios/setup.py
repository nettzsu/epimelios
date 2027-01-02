"""One-host bridge provisioning. The Python process always runs as the owner."""

import fcntl
import grp
import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tomllib
from contextlib import contextmanager
from pathlib import Path

from . import config

CONFIG = config.DEFAULT_CONFIG
UNIT = Path("/etc/systemd/system/epimelios.service")


def _owner():
    if not os.geteuid() or os.getuid() != os.geteuid():
        raise ValueError("Run this command as the Herdr owner, not root or sudo")
    return os.getuid()


def _account(name):
    try:
        return pwd.getpwnam(name).pw_uid
    except KeyError:
        raise ValueError(f"Unknown client account: {name}") from None


def _group():
    try:
        return grp.getgrnam("epimelios")
    except KeyError:
        return None


def _binary(name):
    path = sys.argv[0] if name == "epimelios" else shutil.which(name)
    if not path or not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise ValueError(f"Install {name} and check the owner's PATH")
    return os.path.abspath(path)


def _host():
    if Path("/etc/NIXOS").exists():
        raise ValueError("Use services.epimelios in the NixOS module")
    if not Path("/run/systemd/system").is_dir():
        raise ValueError("Bridge installation needs a systemd host")
    for path in (CONFIG, UNIT, _receipt()):
        for item in (path, *path.parents):
            try:
                info = item.lstat()
            except FileNotFoundError:
                continue
            if item == path and not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Expected a regular file: {item}")
            if info.st_uid != 0 or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
                raise ValueError(f"Expected a trusted root-owned path: {item}")


def _admin(command, *args, data=None):
    # Never resolve privileged programs through the calling user's PATH.
    directory = (
        "/usr/sbin" if command in ("groupadd", "groupdel", "usermod") else "/usr/bin"
    )
    subprocess.run(
        ["/usr/bin/sudo", "--", f"{directory}/{command}", *args],
        input=data,
        text=True,
        check=True,
    )


def _new(path, contents):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return True
    if not stat.S_ISREG(info.st_mode) or path.read_bytes() != contents.encode():
        raise ValueError(
            f"refusing to overwrite {path}; inspect the existing installation"
        )
    return False


@contextmanager
def _lock():
    # All owners see the same unit directory before either file exists.
    fd = os.open(UNIT.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A bridge operation is already running") from None
        yield
    finally:
        os.close(fd)


def install(client, workdir, *, dry_run, codex=False, opencode=False):
    with _lock():
        _install(client, workdir, dry_run=dry_run, codex=codex, opencode=opencode)


def _install(client, workdir, *, dry_run, codex=False, opencode=False):
    uid = _owner()
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", client) or _account(client) in (
        0,
        uid,
    ):
        raise ValueError("Specify a separate non-root Linux account for --client")
    project = workdir.resolve(strict=True)
    if not project.is_dir() or not os.access(project, os.X_OK):
        raise ValueError(f"Cannot enter {project}")
    executable = _binary("epimelios")
    if not re.fullmatch(r"/[a-zA-Z0-9_./+-]+/epimelios", executable):
        raise ValueError(
            "Run the installed epimelios command from a simple absolute path"
        )
    unit = _unit(uid, executable)
    programs = ["hc"]
    if not (codex or opencode) or shutil.which("agy"):
        programs.append("agy")
    if codex:
        programs.append("codex")
    if opencode:
        programs.append("opencode")
    body = _config(uid, client, project, {name: _binary(name) for name in programs})
    if not dry_run:
        _host()
    new_config = _new(CONFIG, body)
    new_unit = _new(UNIT, unit)
    group = _group()
    if group and (
        set(group.gr_mem) - {client}
        or any(p.pw_gid == group.gr_gid and p.pw_name != client for p in pwd.getpwall())
    ):
        raise ValueError(
            "refusing to share the bridge with unrelated epimelios group members"
        )
    record = _receipt()
    if new_config != new_unit and not record.exists():
        raise ValueError(
            "Incomplete bridge installation without install.json; inspect existing files"
        )
    if record.exists():
        saved = _load(uid)
        if (
            saved["client"] != client
            or not group
            or group.gr_gid != saved["gid"]
            or saved["config"] != _digest(body)
            or saved["unit"] != _digest(unit)
        ):
            raise ValueError("Bridge installation changed; inspect install.json")
    service = "epimelios.service"
    print(f"Owner UID {uid}, client {client}, project {project}")
    if dry_run:
        print(f"{CONFIG}:\n{body}{UNIT}:\n{unit}")
    print(
        f"Grant {client} membership in epimelios, enable lingering for UID {uid} and start {service}"
    )
    if dry_run:
        return
    fresh = new_config and new_unit and not record.exists()
    if fresh:
        linger = _linger(uid)
    if not group:
        _admin("groupadd", "--system", "epimelios")
    if fresh:
        current = group or _group()
        if not current:
            raise ValueError("Cannot verify the epimelios group after creation")
        data = {
            "version": 1,
            "uid": uid,
            "client": client,
            "client_uid": _account(client),
            "gid": current.gr_gid,
            "group_created": not group,
            "directory_created": not CONFIG.parent.exists(),
            "member_added": client not in current.gr_mem,
            "linger_enabled": not linger,
            "config": _digest(body),
            "unit": _digest(unit),
        }
        _admin(
            "install", "-Dm644", "/dev/stdin", str(record), data=json.dumps(data) + "\n"
        )
    if not group or client not in group.gr_mem:
        _admin("usermod", "-aG", "epimelios", client)
    if new_config:
        _admin("install", "-Dm644", "/dev/stdin", str(CONFIG), data=body)
    if new_unit:
        _admin("install", "-m644", "/dev/stdin", str(UNIT), data=unit)
    _admin("loginctl", "enable-linger", str(uid))
    _admin("systemctl", "daemon-reload")
    _admin("systemctl", "enable", "--now", service)
    _admin("systemctl", "is-active", service)
    print(
        "Restart Hermes to load its new group, then run epimelios doctor as the client."
    )


def _unit(uid, executable):
    return (
        Path(__file__)
        .with_name("epimelios@.service")
        .read_text()
        .replace("/opt/epimelios/bin/epimelios", executable)
        .replace("%i", str(uid))
    )


def _config(uid, client, project, programs):
    return (
        f'# epimelios client: {client}\nmode = "bridge"\nuid = {uid}\n'
        f"workdir = {json.dumps(str(project), ensure_ascii=False)}\n\n[programs]\n"
        + "".join(
            f"{name} = {json.dumps(programs[name], ensure_ascii=False)}\n"
            for name in programs
        )
    )


def _receipt():
    return CONFIG.with_name("install.json")


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _linger(uid):
    path = Path("/var/lib/systemd/linger") / pwd.getpwuid(uid).pw_name
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _load(uid):
    data = json.loads(_receipt().read_text())
    if not (
        isinstance(data, dict)
        and data.get("version") == 1
        and data.get("uid") == uid
        and all(
            type(data.get(k)) is bool
            for k in (
                "member_added",
                "group_created",
                "linger_enabled",
                "directory_created",
            )
        )
        and all(type(data.get(k)) is int and data[k] > 0 for k in ("gid", "client_uid"))
        and all(
            isinstance(data.get(k), str) and re.fullmatch("[0-9a-f]{64}", data[k])
            for k in ("config", "unit")
        )
        and isinstance(data.get("client"), str)
        and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", data["client"])
    ):
        raise ValueError("Invalid install.json or wrong bridge owner")
    if _account(data["client"]) != data["client_uid"]:
        raise ValueError("Client account changed; inspect install.json")
    return data


def _check_service():
    output = subprocess.check_output(
        [
            "/usr/bin/systemctl",
            "show",
            "epimelios.service",
            "-p",
            "FragmentPath",
            "-p",
            "DropInPaths",
        ],
        text=True,
    )
    props = dict(line.split("=", 1) for line in output.splitlines())
    if props.get("FragmentPath") not in ("", str(UNIT)) or props.get("DropInPaths"):
        raise ValueError("Unexpected systemd unit or overrides; inspect the bridge")
    if not UNIT.exists() and props.get("FragmentPath"):
        raise ValueError(
            "Unit missing but still loaded; check systemctl status epimelios"
        )


def _legacy(uid):
    if not (CONFIG.exists() and UNIT.exists()):
        raise ValueError("Incomplete legacy bridge; inspect files manually")
    text = CONFIG.read_text()
    match = re.match(r"# epimelios client: ([a-zA-Z_][a-zA-Z0-9_-]*)\n", text)
    exe = re.search(
        r"^ExecStart=(/[a-zA-Z0-9_./+-]+/epimelios) serve$",
        UNIT.read_text(),
        re.MULTILINE,
    )
    cfg = tomllib.loads(text)
    programs = cfg.get("programs")
    if not (
        match
        and exe
        and isinstance(programs, dict)
        and set(programs) == {"hc", "agy"}
        and all(
            isinstance(v, str) and v.startswith("/")
            for v in [cfg.get("workdir"), *programs.values()]
        )
    ):
        raise ValueError("Unrecognized legacy installation")
    _new(CONFIG, _config(uid, match[1], cfg["workdir"], programs))
    _new(UNIT, _unit(uid, exe[1]))


def uninstall(*, dry_run, legacy=False):
    with _lock():
        _host()
        uid = _owner()
        record = _receipt()
        if not any(path.exists() for path in (record, CONFIG, UNIT)):
            print("No managed bridge found. Remove the CLI with your package manager.")
            return
        commands = []
        _check_service()
        if UNIT.exists():
            commands.append(("systemctl", "disable", "--now", "epimelios.service"))
        saved = None
        if record.exists():
            if legacy:
                raise ValueError("Found install.json; omit --legacy and preview again")
            saved = _load(uid)
            for path, key in ((UNIT, "unit"), (CONFIG, "config")):
                if (
                    path.exists()
                    and hashlib.sha256(path.read_bytes()).hexdigest() != saved[key]
                ):
                    raise ValueError(f"Refusing to remove modified {path}")
        elif legacy:
            _legacy(uid)
            print(
                "Legacy template only: edits to paths or client names cannot be detected."
            )
            print(f"{CONFIG}:\n{CONFIG.read_text()}{UNIT}:\n{UNIT.read_text()}")
            print("Keeping group, memberships and lingering. Review them manually.")
        else:
            raise ValueError(
                "No install.json. For 0.4.0, run epimelios bridge uninstall --legacy --dry-run"
            )
        for path in (CONFIG, UNIT):
            if path.exists():
                commands.append(("rm", "--", str(path)))
        commands.append(("systemctl", "daemon-reload"))
        if saved:
            group = _group()
            client = saved["client"]
            if group:
                if group.gr_gid != saved["gid"]:
                    raise ValueError("epimelios group changed; inspect install.json")
                remaining = set(group.gr_mem)
                if saved["member_added"] and client in remaining:
                    commands.append(("gpasswd", "-d", client, "epimelios"))
                    remaining.remove(client)
                if saved["group_created"]:
                    if remaining or any(
                        p.pw_gid == group.gr_gid for p in pwd.getpwall()
                    ):
                        print("Keeping epimelios group: still in use")
                    else:
                        commands.append(("groupdel", "epimelios"))
            if saved["linger_enabled"]:
                commands.append(("loginctl", "disable-linger", str(uid)))
            commands.append(("rm", "--", str(record)))
            if saved["directory_created"] and not set(CONFIG.parent.iterdir()) - {
                CONFIG,
                record,
            }:
                commands.append(("rmdir", "--", str(CONFIG.parent)))
        for command in commands:
            print(" ".join(command))
        if dry_run:
            return
        if legacy:
            try:
                answer = input("Remove the displayed legacy bridge files? Type yes: ")
            except EOFError:
                answer = ""
            if answer != "yes":
                raise ValueError("Uninstall cancelled")
        for command in commands:
            _admin(*command)
        print(
            "Bridge removed. Restart client sessions to refresh groups. Remove the CLI separately with your package manager."
        )
