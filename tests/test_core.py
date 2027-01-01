import json
import sys
from unittest.mock import MagicMock, Mock, call

import pytest

from epimelios import core

NAME = "agy-a1b2c3d4e5f6"


@pytest.fixture
def session():
    return {
        "name": NAME,
        "address": "t1",
        "labels": {"owner": "epimelios"},
        "argv": ["/opt/bin/agy", "--sandbox"],
        "state": "live",
        "status": {"app": "antigravity", "state": "idle"},
    }


@pytest.fixture
def hc(monkeypatch, session):
    def respond(op, *args):
        if op == "get":
            return json.dumps(session)
        if op == "ls":
            return json.dumps(
                {"terminals": [session, dict(session, address="remote/t1")]}
            )
        return ""

    mock = Mock(side_effect=respond)
    monkeypatch.setattr(core, "call", mock)
    return mock


def test_bridge_codex_requires_explicit_path(hc, monkeypatch, tmp_path):
    monkeypatch.delenv("EPIMELIOS_CODEX", raising=False)
    monkeypatch.setattr("shutil.which", lambda _: "/bin/codex")
    with pytest.raises(ValueError, match="not enabled"):
        core.manage(["start", "codex"])
    hc.assert_not_called()
    path = tmp_path / "bridge.toml"
    path.write_text('programs.codex = "/trusted/codex"')
    monkeypatch.setenv("EPIMELIOS_CONFIG", str(path))
    assert core.manage(["start", "codex"]).startswith("codex-")
    assert "/trusted/codex" in hc.call_args.args


def test_codex_session(hc, session, monkeypatch):
    monkeypatch.setenv("EPIMELIOS_CODEX", "/opt/bin/codex")
    name = core.manage(["start", "codex"], direct=True)
    assert name.startswith("codex-")
    argv = [
        "/opt/bin/codex",
        "--no-daemon",
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "on-request",
    ]
    assert hc.call_args.args[-len(argv) :] == tuple(argv)
    session.update(name=name, argv=argv, status={"app": "codex", "state": "idle"})
    assert core.manage(["ls"], direct=True) == name
    core.manage(["send", name, "review this"], direct=True)
    hc.assert_called_with("send", "--if", "idle", "--", name, "review this")
    for key, value in [("app", "antigravity"), ("state", "blocked"), ("state", "done")]:
        session["status"] = {"app": "codex", "state": "idle", key: value}
        with pytest.raises(ValueError):
            core.manage(["send", name, "review this"], direct=True)
        hc.assert_called_with("get", "--json", name)
    session["argv"] = ["/opt/bin/codex"]
    with pytest.raises(ValueError, match="not a managed"):
        core.manage(["stop", name], direct=True)


def test_session_lifecycle(hc, session, monkeypatch):
    monkeypatch.setattr(core.antigravity, "new_name", lambda: NAME)
    assert core.manage(["start"]) == NAME
    hc.assert_called_once_with(
        "run",
        "--bg",
        "--no-parent",
        "--no-notify",
        "--name",
        NAME,
        "--label",
        "owner=epimelios",
        "--cwd",
        "/work",
        "--",
        *session["argv"],
    )
    assert core.manage(["ls"]) == NAME
    core.manage(["send", NAME, "review this"])
    hc.assert_called_with("send", "--if", "idle", "--", NAME, "review this")
    core.manage(["read", NAME])
    hc.assert_called_with("read", "--lines", "40", NAME)
    core.manage(["stop", NAME])
    assert hc.call_args_list[-2:] == [call("kill", NAME), call("rm", NAME)]


@pytest.mark.parametrize(
    "change", [{"labels": {}}, {"argv": ["sh"]}, {"keep": True}, {"name": "other"}]
)
def test_refuses_unmanaged_terminal(hc, session, change):
    session.update(change)
    with pytest.raises(ValueError, match="not a managed terminal"):
        core.manage(["stop", NAME])
    hc.assert_called_once_with("get", "--json", NAME)


@pytest.mark.parametrize("state", ["working", "done", "blocked", "error"])
def test_only_idle_accepts_prompts(hc, session, state):
    session["status"]["state"] = state
    with pytest.raises(ValueError, match="idle"):
        core.manage(["send", NAME, "review this"])
    hc.assert_called_once_with("get", "--json", NAME)


@pytest.mark.parametrize("prompt", [" ", " /quit", "!sh", "first\nsecond"])
def test_rejects_non_prompt_input(hc, prompt):
    with pytest.raises(ValueError, match="plain-text"):
        core.manage(["send", NAME, prompt])


def test_take_blocks_access_until_release(hc, monkeypatch):
    attach = MagicMock()
    attach.wait.return_value = 0
    monkeypatch.setattr(core.subprocess, "Popen", Mock(return_value=attach))
    core.handoff("take", NAME)
    status = json.loads(core.manage(["status", NAME]))
    assert status["manual"] and status["status"] is None
    for args in (["read", NAME], ["send", NAME, "hello"], ["stop", NAME]):
        with pytest.raises(ValueError, match="manual control"):
            core.manage(args)
    core.handoff("release", NAME)
    core.manage(["read", NAME])
    hc.assert_called_with("read", "--lines", "40", NAME)


def test_old_attach_failure_preserves_new_take(hc, monkeypatch):
    def fail_after_retake():
        with core.session_lock(wait=False):
            assert core._marker(NAME).exists()
        core.handoff("release", NAME)
        core.handoff("take", NAME)
        return 1

    old, new = MagicMock(), MagicMock()
    old.wait.side_effect = fail_after_retake
    new.wait.return_value = 0
    monkeypatch.setattr(core.subprocess, "Popen", Mock(side_effect=[old, new]))
    with pytest.raises(ValueError, match="attach failed"):
        core.handoff("take", NAME)
    assert json.loads(core.manage(["status", NAME]))["manual"]


def test_nonzero_attach_keeps_manual_control(hc, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EPIMELIOS_HC", sys.executable)
    (tmp_path / "attach").write_text("raise SystemExit(1)\n")

    with pytest.raises(ValueError, match="attach failed"):
        core.handoff("take", NAME)
    with pytest.raises(ValueError, match="manual control"):
        core.manage(["read", NAME])


@pytest.mark.parametrize("already_manual", [True, False])
def test_failed_spawn_restores_previous_ownership(hc, already_manual):
    if already_manual:
        core._marker(NAME).touch()
    # The fixture points EPIMELIOS_HC at a missing executable.
    with pytest.raises(ValueError, match="attach failed"):
        core.handoff("take", NAME)
    assert json.loads(core.manage(["status", NAME]))["manual"] is already_manual
