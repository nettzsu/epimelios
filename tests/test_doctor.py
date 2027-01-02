import sys
from unittest.mock import Mock

import pytest

from epimelios import cli, core, server


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["epimelios", "doctor", *args])
    cli.main()


def test_bridge_checks_only_list(monkeypatch, capsys):
    monkeypatch.setenv("EPIMELIOS_MODE", "bridge")
    request = Mock(return_value="agy-private")
    monkeypatch.setattr(server, "request", request)
    monkeypatch.delenv("EPIMELIOS_UID")
    invoke(monkeypatch)
    request.assert_called_once_with(["ls"])
    out = capsys.readouterr().out
    assert "bridge" in out and "agy-private" not in out


@pytest.mark.parametrize(
    ("agent", "env"),
    [
        ("agy", "EPIMELIOS_AGY"),
        ("codex", "EPIMELIOS_CODEX"),
        ("opencode", "EPIMELIOS_OPENCODE"),
    ],
)
def test_bridge_agent_checks_owner_program(monkeypatch, capsys, agent, env):
    monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(server, "request", lambda args: core.manage(args))
    call = Mock(return_value='{"terminals": []}')
    monkeypatch.setattr(core, "call", call)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, agent)
    assert "not enabled" in capsys.readouterr().err
    call.assert_not_called()
    monkeypatch.setenv(env, sys.executable)
    invoke(monkeypatch, agent)
    call.assert_called_once_with("ls", "--json", "--label", core.LABEL)


def test_missing_bridge_reports_socket(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("EPIMELIOS_SOCKET", str(tmp_path / "absent.sock"))
    with pytest.raises(SystemExit) as exc:
        invoke(monkeypatch)
    assert exc.value.code == 1
    assert "absent.sock" in capsys.readouterr().err


def test_direct_reports_multiple_failures_without_start(monkeypatch, capsys):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setenv("EPIMELIOS_CWD", "relative")
    monkeypatch.setattr(core, "call", lambda *_: pytest.fail("unexpected hc"))
    with pytest.raises(SystemExit) as exc:
        invoke(monkeypatch)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "EPIMELIOS_CWD" in err and "hc" in err and "agy" not in err


@pytest.mark.parametrize(
    ("agent", "key"), [("codex", "CODEX"), ("opencode", "OPENCODE")]
)
def test_direct_agent_without_agy(monkeypatch, tmp_path, agent, key):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setenv("EPIMELIOS_CWD", str(tmp_path))
    for env in ("HC", key):
        monkeypatch.setenv("EPIMELIOS_" + env, sys.executable)
    monkeypatch.setattr(core, "call", Mock(return_value='{"terminals": []}'))
    invoke(monkeypatch, agent)


def test_direct_probes_only_ls(monkeypatch, tmp_path):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setenv("EPIMELIOS_CWD", str(tmp_path))
    monkeypatch.setenv("EPIMELIOS_HC", sys.executable)
    monkeypatch.delenv("EPIMELIOS_AGY")
    call = Mock(return_value='{"terminals": []}')
    monkeypatch.setattr(core, "call", call)
    invoke(monkeypatch)
    call.assert_called_once_with("ls", "--json", "--label", core.LABEL)


def test_kanban_check_requires_hermes(monkeypatch):
    monkeypatch.delenv("EPIMELIOS_HERMES_PYTHON", raising=False)
    monkeypatch.setitem(sys.modules, "hermes_cli", None)
    with pytest.raises(SystemExit, match="EPIMELIOS_HERMES_PYTHON"):
        invoke(monkeypatch, "--kanban")


def test_timeout_does_not_echo_prompt(monkeypatch):
    monkeypatch.setenv("EPIMELIOS_MODE", "direct")
    monkeypatch.setattr(sys, "argv", ["epimelios", "send", "name", "private"])
    timeout = cli.subprocess.TimeoutExpired(["hc", "send", "private"], 70)
    monkeypatch.setattr(core, "manage", Mock(side_effect=timeout))
    with pytest.raises(SystemExit, match="timed out") as err:
        cli.main()
    assert "private" not in str(err.value)


def test_handoff_preserves_kanban_check(monkeypatch):
    monkeypatch.setenv("EPIMELIOS_HERMES_PYTHON", sys.executable)
    execv = Mock(side_effect=SystemExit(0))
    monkeypatch.setattr(cli.os, "execv", execv)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, "--kanban")
    assert execv.call_args.args[1][-2:] == ["doctor", "--kanban"]
