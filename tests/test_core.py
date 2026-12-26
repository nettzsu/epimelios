import json
from unittest.mock import Mock, call

import pytest

from epimelios import core

NAME = "agy-a1b2c3d4e5f6"


@pytest.fixture
def session():
    return {
        "name": NAME,
        "address": "t1",
        "labels": {"owner": "epimelios"},
        "argv": ["/run/current-system/sw/bin/agy", "--sandbox"],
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


def test_session_lifecycle(hc, session, monkeypatch):
    monkeypatch.setattr(core.agent, "new_name", lambda: NAME)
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
    monkeypatch.setattr(core.subprocess, "run", Mock())
    core.handoff("take", NAME)
    status = json.loads(core.manage(["status", NAME]))
    assert status["manual"] and status["status"] is None
    for args in (["read", NAME], ["send", NAME, "hello"], ["stop", NAME]):
        with pytest.raises(ValueError, match="manual control"):
            core.manage(args)
    core.handoff("release", NAME)
    core.manage(["read", NAME])
    hc.assert_called_with("read", "--lines", "40", NAME)


@pytest.mark.parametrize("already_manual", [True, False])
def test_failed_attach_restores_previous_ownership(hc, monkeypatch, already_manual):
    if already_manual:
        core.valid(NAME).touch()
    monkeypatch.setattr(
        core.subprocess, "run", Mock(side_effect=OSError("attach failed"))
    )
    with pytest.raises(ValueError, match="attach failed"):
        core.handoff("take", NAME)
    assert json.loads(core.manage(["status", NAME]))["manual"] is already_manual
