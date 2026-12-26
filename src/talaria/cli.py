import os
import subprocess
import sys

from . import core, server


def main():
    args = sys.argv[1:]
    try:
        if not args or args in (["-h"], ["--help"]):
            print(core.USAGE)
        elif args == ["--serve"]:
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
