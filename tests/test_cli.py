import sys
from unittest.mock import Mock

import pytest

from epimelios import cli, server


def test_prompt_reaches_bridge_as_one_argument(monkeypatch):
    request = Mock(return_value="")
    monkeypatch.setattr(server, "request", request)
    args = ["send", "agy-a1b2c3d4e5f6", "review the README"]
    monkeypatch.setattr(sys, "argv", ["epimelios", *args])
    cli.main()
    request.assert_called_once_with(args)


@pytest.mark.parametrize(
    "args",
    [
        ["send", "name"],
        ["ls", "extra"],
        ["start"],
        ["start", "antigravity"],
        ["doctor", "antigravity"],
        ["start", "/bin/sh"],
        ["--serve"],
        ["kanban", "--wat"],
        ["kanban", "extra"],
        ["kanban", "codex"],
        ["kanban", "antigravity"],
        ["doctor", "--kanban", "codex"],
        ["doctor", "--kanban", "opencode"],
        ["--version", "ls"],
        ["serve", "extra"],
    ],
)
def test_invalid_arguments_exit_before_connecting(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["epimelios", *args])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize("action", ["take", "release"])
def test_only_owner_can_handoff(monkeypatch, action):
    monkeypatch.setenv("EPIMELIOS_MODE", "bridge")
    monkeypatch.delenv("EPIMELIOS_UID")
    monkeypatch.setattr(sys, "argv", ["epimelios", action, "agy-a1b2c3d4e5f6"])
    with pytest.raises(SystemExit, match="owner only"):
        cli.main()


def test_kanban_help_without_hermes(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "hermes_cli", None)
    monkeypatch.setattr(sys, "argv", ["epimelios", "kanban", "--help"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    assert "--watch" in capsys.readouterr().out


def test_kanban_without_hermes(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_HERMES_PYTHON", raising=False)
    monkeypatch.setitem(sys.modules, "hermes_cli", None)
    monkeypatch.setattr(sys, "argv", ["epimelios", "kanban"])
    with pytest.raises(SystemExit, match="kanban.toml"):
        cli.main()


@pytest.mark.parametrize(
    "location",
    [".hermes/hermes-agent/venv", ".local/share/uv/tools/hermes-agent", "custom"],
)
def test_kanban_finds_hermes_without_exports(tmp_path, monkeypatch, location):
    python = tmp_path / location / "bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    if location == "custom":
        path = tmp_path / ".config/epimelios/kanban.toml"
        path.parent.mkdir(parents=True)
        path.write_text(f'python = "{python}"\n')
    monkeypatch.setitem(sys.modules, "hermes_cli", None)
    monkeypatch.setattr(sys, "argv", ["epimelios", "doctor", "--kanban"])
    launch = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr("os.execv", launch)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    assert launch.call_args.args[0] == str(python)


def test_kanban_uses_explicit_interpreter(monkeypatch):
    monkeypatch.setenv("EPIMELIOS_HERMES_PYTHON", "/hermes/bin/python")
    monkeypatch.setattr(sys, "argv", ["epimelios", "kanban", "--watch"])
    launch = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr("os.execv", launch)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    python, args = launch.call_args.args
    assert python == "/hermes/bin/python"
    assert args[:2] == [python, "-I"]
    assert args[-2:] == ["kanban", "--watch"]


@pytest.mark.parametrize(
    "args",
    [
        ["start", "codex"],
        ["start", "opencode"],
        ["start", "agy"],
        ["ls"],
        ["status", "name"],
        ["read", "name"],
        ["send", "name", "hello world"],
        ["stop", "name"],
    ],
)
def test_direct_commands_use_lock(monkeypatch, args):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setattr(sys, "argv", ["epimelios", *args])
    monkeypatch.setattr(server, "request", lambda _: pytest.fail("unexpected bridge"))
    manage = Mock(return_value="")
    monkeypatch.setattr(cli.core, "manage", manage)
    with cli.core.session_lock(wait=False), pytest.raises(SystemExit):
        cli.main()
    manage.assert_not_called()
    cli.main()
    expected = ["start", "antigravity"] if args == ["start", "agy"] else args
    manage.assert_called_once_with(expected, direct=True)


def test_direct_rejects_mismatched_owner(monkeypatch):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setenv("EPIMELIOS_UID", str(cli.os.getuid() + 1))
    monkeypatch.setattr(sys, "argv", ["epimelios", "start", "agy"])
    monkeypatch.setattr(server, "request", lambda _: pytest.fail("unexpected bridge"))
    monkeypatch.setattr(cli.core, "manage", lambda _: pytest.fail("unexpected hc"))
    with pytest.raises(SystemExit, match="owner UID"):
        cli.main()


def test_bridge_ls_does_not_fall_back_for_owner(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["epimelios", "ls"])
    monkeypatch.setattr(server, "request", Mock(side_effect=OSError("offline")))
    monkeypatch.setattr(cli.core, "manage", lambda _: pytest.fail("unexpected hc"))
    with pytest.raises(SystemExit, match="offline"):
        cli.main()


def test_direct_only_needs_mode(monkeypatch, tmp_path):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.delenv("EPIMELIOS_UID")
    monkeypatch.delenv("EPIMELIOS_CWD")
    monkeypatch.chdir(tmp_path)
    call = Mock(return_value="")
    monkeypatch.setattr(cli.core, "call", call)
    monkeypatch.setattr(sys, "argv", ["epimelios", "start", "agy"])
    cli.main()
    args = call.call_args.args
    assert args[args.index("--cwd") + 1] == str(tmp_path)
    handoff = Mock()
    monkeypatch.setattr(cli.core, "handoff", handoff)
    monkeypatch.setattr(sys, "argv", ["epimelios", "release", "name"])
    cli.main()
    handoff.assert_called_once_with("release", "name")
    with pytest.raises(SystemExit, match="owner only"):
        monkeypatch.setattr(sys, "argv", ["epimelios", "serve"])
        cli.main()


def _help(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, "argv", ["epimelios", *args, "--help"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("args", [(), ("bridge",)])
def test_subcommand_help_layout(monkeypatch, capsys, args):
    out = _help(monkeypatch, capsys, *args)
    usage, body = out.split("\n\n", 1)
    assert "<COMMAND>" in usage
    assert out.index("\ncommands:\n") < out.index("\noptions:\n")
    assert "<COMMAND>" not in body
    if not args:
        assert "EPIMELIOS_MODE" not in out


def test_subcommand_help_details(monkeypatch, capsys):
    install = _help(monkeypatch, capsys, "bridge", "install")
    assert "--workdir <DIR>" in install

    start = _help(monkeypatch, capsys, "start")
    start_usage, start_body = start.split("\n\n", 1)
    assert start_usage.endswith(" <AGENT>")
    assert "default:" not in start_body
    assert "<AGENT>" in start_body
    assert all(name in start_body for name in ("codex", "opencode", "agy"))

    doctor = _help(monkeypatch, capsys, "doctor")
    doctor_usage, doctor_body = doctor.split("\n\n", 1)
    assert "[--kanban | <AGENT>]" in " ".join(doctor_usage.split())
    assert "<AGENT>" in doctor_body
    assert all(name in doctor_body for name in ("codex", "opencode", "agy"))

    kanban = _help(monkeypatch, capsys, "kanban")
    assert "EPIMELIOS_HERMES_PYTHON" not in kanban
