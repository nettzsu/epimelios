import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import config, core, doctor, executor, server


def parse_args():
    parser = argparse.ArgumentParser(
        prog="epimelios",
        allow_abbrev=False,
        epilog="Fresh installs use direct mode. Set EPIMELIOS_MODE=bridge for a separate account.",
    )
    parser.add_argument(
        "--version", action="store_true", help="show the installed version"
    )
    commands = parser.add_subparsers(
        dest="command", title="commands", metavar="<COMMAND>"
    )
    bridge = commands.add_parser(
        "bridge", help="install or remove the systemd bridge", allow_abbrev=False
    )
    actions = bridge.add_subparsers(dest="action", required=True)
    install = actions.add_parser(
        "install",
        help="install the bridge for a separate Linux account",
        allow_abbrev=False,
    )
    install.add_argument(
        "--client",
        required=True,
        metavar="<USER>",
        help="Linux user allowed to connect to the bridge",
    )
    install.add_argument(
        "--codex", action="store_true", help="allow the client to start Codex sessions"
    )
    install.add_argument(
        "--workdir",
        type=Path,
        default=Path("."),
        help="project directory (default: current)",
    )
    install.add_argument(
        "--dry-run", action="store_true", help="preview without sudo or writes"
    )
    remove = actions.add_parser(
        "uninstall", help="remove the systemd bridge, not the CLI", allow_abbrev=False
    )
    remove.add_argument(
        "--dry-run", action="store_true", help="preview without sudo or writes"
    )
    remove.add_argument(
        "--legacy",
        action="store_true",
        help="confirm removal of 0.4.0 files only; keep group access and lingering",
    )
    commands.add_parser("serve", help="listen on the Unix socket (owner only)")
    diagnostics = commands.add_parser(
        "doctor", help="check setup without starting an agent", allow_abbrev=False
    )
    diagnostics.add_argument(
        "--kanban",
        action="store_true",
        help="also check worker settings and the herdr board",
    )
    worker = commands.add_parser(
        "kanban",
        help="run a Hermes Kanban review worker",
        description="Review one ready task on the herdr board using its assignee (antigravity or codex). Set EPIMELIOS_HERMES_PYTHON to the absolute path of Hermes Python if installed separately.",
        allow_abbrev=False,
    )
    worker.add_argument(
        "--watch",
        action="store_true",
        help="process cards serially and poll every five seconds when idle",
    )
    start = commands.add_parser("start", help="start a sandboxed session")
    for command in (start, diagnostics):
        command.add_argument(
            "agent",
            nargs="?",
            choices=tuple(core.AGENTS),
            help="agent to use (default: antigravity)",
        )
    commands.add_parser("ls", help="list managed sessions")
    for name, description in (
        ("status", "show session status as JSON"),
        ("send", "send a prompt to an idle agent"),
        ("read", "print the last 40 terminal lines"),
        ("stop", "stop and remove a session"),
        ("take", "attach and take manual control (owner only)"),
        ("release", "return control to automation (owner only)"),
    ):
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument(
            "name", metavar="<NAME>", help="session name from epimelios ls"
        )
        if name == "send":
            command.add_argument(
                "text", metavar="<TEXT>", help="one line of plain text"
            )

    argv = sys.argv[1:]
    if argv and argv[0] in ("setup", "uninstall"):
        action = "install" if argv[0] == "setup" else "uninstall"
        print(
            f"epimelios {argv[0]} is deprecated; use epimelios bridge {action}",
            file=sys.stderr,
        )
        argv = ["bridge", action, *argv[1:]]
    args = parser.parse_args(argv)
    if args.command == "doctor" and args.kanban and args.agent:
        parser.error("--kanban checks all agents; omit the agent name")
    if args.version and args.command:
        parser.error("expected a single operation")
    if not args.version and not args.command:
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
        if args.command == "bridge":
            from . import setup

            try:
                if args.action == "install":
                    setup.install(
                        args.client,
                        args.workdir,
                        dry_run=args.dry_run,
                        codex=args.codex,
                    )
                else:
                    setup.uninstall(dry_run=args.dry_run, legacy=args.legacy)
            except subprocess.CalledProcessError as exc:
                program = exc.cmd[2] if exc.cmd[0] == "/usr/bin/sudo" else exc.cmd[0]
                sys.exit(
                    f"bridge {args.action} stopped at {program} (exit {exc.returncode})"
                )
        elif args.command == "doctor" and not args.kanban:
            doctor.run(agent=args.agent or "antigravity")
        elif args.command in ("kanban", "doctor"):
            python = os.environ.get("EPIMELIOS_HERMES_PYTHON")
            if python:
                if not os.path.isabs(python):
                    raise ValueError("EPIMELIOS_HERMES_PYTHON must be an absolute path")
                script = Path(__file__).with_name("_hermes.py")
                os.execv(python, [python, "-I", str(script), *sys.argv[1:]])
            try:
                from .kanban.runner import run_worker
            except ImportError as exc:
                sys.exit(
                    f"Cannot load Hermes Kanban ({exc}). Set EPIMELIOS_HERMES_PYTHON to the Python interpreter with Hermes installed."
                )
            if args.command == "doctor":
                doctor.run(kanban=True)
                return
            try:
                run_worker(args.watch)
            except RuntimeError as exc:
                sys.exit(str(exc))
            except KeyboardInterrupt:
                raise SystemExit(130) from None
        elif args.command == "serve":
            server.listen()
        elif args.command in ("take", "release"):
            if not config.is_owner(direct=config.mode() == "direct"):
                raise ValueError("owner only")
            core.handoff(args.command, args.name)
        else:
            request = [args.command]
            if args.command == "start" and args.agent:
                request.append(args.agent)
            if hasattr(args, "name"):
                request.append(args.name)
            if args.command == "send":
                request.append(args.text)
            send = executor.transport(config.mode())
            print(send(*request))
    except subprocess.TimeoutExpired:
        sys.exit("hc timed out; check status before retrying")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
