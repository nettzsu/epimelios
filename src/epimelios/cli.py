import argparse
import os
import subprocess
import sys


def parse_args():
    parser = argparse.ArgumentParser(prog="epimelios", allow_abbrev=False)
    parser.add_argument(
        "--version", action="store_true", help="show the installed version"
    )
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    commands = parser.add_subparsers(
        dest="command", title="commands", metavar="<COMMAND>"
    )
    commands.add_parser("start", help="start a sandboxed session")
    commands.add_parser("ls", help="list managed sessions")
    for name, description in (
        ("status", "show session status as JSON"),
        ("send", "send a prompt to an idle agent"),
        ("read", "print the last 40 terminal lines"),
        ("stop", "stop and remove a session"),
        ("take", "attach and take manual control (owner only)"),
        ("release", "return control to the bridge (owner only)"),
    ):
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument(
            "name", metavar="<NAME>", help="session name from epimelios ls"
        )
        if name == "send":
            command.add_argument(
                "text", metavar="<TEXT>", help="one line of plain text"
            )

    args = parser.parse_args()
    if args.serve or args.version:
        if args.command or (args.serve and args.version):
            parser.error("expected a single operation")
    elif not args.command:
        parser.print_help()
        parser.exit()
    return args


def main():
    args = parse_args()
    if args.version:
        from importlib.metadata import version

        print(f"epimelios {version('epimelios')}")
        return

    try:
        from . import core, server
    except KeyError as exc:
        sys.exit(f"missing {exc.args[0]}; use the NixOS module to configure epimelios")

    try:
        if args.serve:
            server.serve()
        elif args.command == "ls" and os.getuid() == core.OWNER:
            print(core.manage(["ls"]))
        elif args.command in ("take", "release"):
            if os.getuid() != core.OWNER:
                raise ValueError("owner only")
            core.handoff(args.command, args.name)
        else:
            request = [args.command]
            if hasattr(args, "name"):
                request.append(args.name)
            if args.command == "send":
                request.append(args.text)
            print(server.request(request))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
