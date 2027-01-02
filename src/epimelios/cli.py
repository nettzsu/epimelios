import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import config, core, doctor, executor, server


class _CommandFormatter(argparse.HelpFormatter):
    def add_argument(self, action):
        # Keep <COMMAND> in usage, but list the commands directly in help.
        if isinstance(action, argparse._SubParsersAction):
            self.add_arguments(action._get_subactions())
            return
        super().add_argument(action)


def parse_args():
    def add_command(subparsers, name, *, help, description=None, **kwargs):
        return subparsers.add_parser(
            name, help=help, description=description or help, **kwargs
        )

    parser = argparse.ArgumentParser(
        prog="epimelios",
        allow_abbrev=False,
        formatter_class=_CommandFormatter,
    )
    parser._positionals.title = "commands"
    parser.add_argument(
        "--version", action="store_true", help="show the installed version"
    )
    commands = parser.add_subparsers(dest="command", metavar="<COMMAND>")
    bridge = add_command(
        commands,
        "bridge",
        help="install or remove the systemd bridge",
        allow_abbrev=False,
        formatter_class=_CommandFormatter,
    )
    bridge._positionals.title = "commands"
    actions = bridge.add_subparsers(dest="action", required=True, metavar="<COMMAND>")
    install = add_command(
        actions,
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
        "--opencode",
        action="store_true",
        help="allow the client to start OpenCode sessions in trusted projects (normal permissions, no OS sandbox)",
    )
    install.add_argument(
        "--workdir",
        type=Path,
        default=Path("."),
        metavar="<DIR>",
        help="project directory (default: current)",
    )
    install.add_argument(
        "--dry-run", action="store_true", help="preview without sudo or writes"
    )
    remove = add_command(
        actions,
        "uninstall",
        help="remove the systemd bridge, not the CLI",
        allow_abbrev=False,
    )
    remove.add_argument(
        "--dry-run", action="store_true", help="preview without sudo or writes"
    )
    remove.add_argument(
        "--legacy",
        action="store_true",
        help="confirm removal of 0.4.0 files only; keep group access and lingering",
    )
    add_command(commands, "serve", help="listen on the Unix socket (owner only)")
    diagnostics = add_command(
        commands,
        "doctor",
        help="check setup without starting an agent",
        usage="%(prog)s [-h] [--kanban | <AGENT>]",
        allow_abbrev=False,
    )
    diagnostics.add_argument(
        "--kanban",
        action="store_true",
        help="check all agents, worker settings, and the herdr board",
    )
    worker = add_command(
        commands,
        "kanban",
        help="run a Hermes Kanban review worker",
        description="review one ready task on the herdr board with its assigned agent",
        allow_abbrev=False,
    )
    worker.add_argument(
        "--watch",
        action="store_true",
        help="process cards serially and poll every five seconds when idle",
    )
    start = add_command(commands, "start", help="start an agent session")
    agents = ", ".join(core.AGENTS)
    for command in (start, diagnostics):
        command.add_argument(
            "agent",
            nargs="?",
            choices=tuple(core.AGENTS),
            metavar="<AGENT>",
            help=f"agent to use: {agents} (default: antigravity)",
        )
    add_command(commands, "ls", help="list managed sessions")
    add_command(commands, "browse", help="browse and take over sessions (owner only)")
    for name, help_text in (
        ("status", "show session status as JSON"),
        ("send", "send a prompt to an idle agent"),
        ("read", "print the last 40 terminal lines"),
        ("stop", "stop and remove a session"),
        ("take", "attach and take manual control (owner only)"),
        ("release", "return control to automation (owner only)"),
    ):
        command = add_command(commands, name, help=help_text)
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
                        opencode=args.opencode,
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
        elif args.command in ("take", "release", "browse"):
            if not config.is_owner(direct=config.mode() == "direct"):
                raise ValueError("owner only")
            if args.command == "browse":
                from . import browse

                browse.run()
            else:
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
