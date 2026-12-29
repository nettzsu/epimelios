"""One-host bridge provisioning. The Python process always runs as the owner."""

import fcntl
import grp
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from . import config

CONFIG = config.DEFAULT_CONFIG
UNIT = Path("/etc/systemd/system/epimelios.service")


def _owner():
    if not os.geteuid() or os.getuid() != os.geteuid():
        raise ValueError("Run setup as the Herdr owner, not root or sudo")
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
        raise ValueError("Bridge setup needs a systemd host")
    for path in (CONFIG, UNIT):
        for item in (path, *path.parents):
            try:
                info = item.lstat()
            except FileNotFoundError:
                continue
            if info.st_uid != 0 or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
                raise ValueError(f"Expected a trusted root-owned path: {item}")


def _admin(command, *args, data=None):
    # Never resolve privileged programs through the calling user's PATH.
    directory = "/usr/sbin" if command in ("groupadd", "usermod") else "/usr/bin"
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


def install(client, workdir, *, dry_run):
    # All owners see the same unit directory before either file exists.
    fd = os.open(UNIT.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Bridge setup is already running") from None
        _install(client, workdir, dry_run=dry_run)
    finally:
        os.close(fd)


def _install(client, workdir, *, dry_run):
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
    unit = (
        Path(__file__)
        .with_name("epimelios@.service")
        .read_text()
        .replace("/opt/epimelios/bin/epimelios", executable)
        .replace("%i", str(uid))
    )
    body = (
        f'# epimelios client: {client}\nmode = "bridge"\nuid = {uid}\n'
        f"workdir = {json.dumps(str(project), ensure_ascii=False)}\n\n[programs]\n"
        + "".join(
            f"{name} = {json.dumps(_binary(name), ensure_ascii=False)}\n"
            for name in ("hc", "agy")
        )
    )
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
    service = "epimelios.service"
    print(f"Owner UID {uid}, client {client}, project {project}")
    if dry_run:
        print(f"{CONFIG}:\n{body}{UNIT}:\n{unit}")
    print(
        f"Grant {client} membership in epimelios, enable lingering for UID {uid} and start {service}"
    )
    if dry_run:
        return
    _host()
    if not group:
        _admin("groupadd", "--system", "epimelios")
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
