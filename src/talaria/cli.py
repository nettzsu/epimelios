import os
import subprocess
import sys

USAGE = """Usage:
  talaria --version
  talaria start
  talaria ls
  talaria status <NAME>
  talaria send <NAME> <TEXT>
  talaria read <NAME>
  talaria stop <NAME>
  talaria take <NAME>
  talaria release <NAME>"""


def main():
    args = sys.argv[1:]
    if not args or args in (["-h"], ["--help"]):
        print(USAGE)
        return
    if args == ["--version"]:
        from importlib.metadata import version

        print(f"talaria {version('talaria')}")
        return

    try:
        from . import core, server
    except KeyError as exc:
        sys.exit(f"missing {exc.args[0]}; use the NixOS module to configure talaria")

    try:
        if args == ["--serve"]:
            server.serve()
        elif args == ["ls"] and os.getuid() == core.OWNER:
            print(core.manage(args))
        elif len(args) == 2 and args[0] in ("take", "release"):
            if os.getuid() != core.OWNER:
                raise ValueError("owner only")
            core.handoff(*args)
        else:
            print(server.request(args))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
