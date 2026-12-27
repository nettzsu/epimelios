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
