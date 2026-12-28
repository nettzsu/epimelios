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
        ["--serve"],
        ["kanban", "--wat"],
        ["kanban", "extra"],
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
    with pytest.raises(SystemExit, match="EPIMELIOS_HERMES_PYTHON"):
        cli.main()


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
