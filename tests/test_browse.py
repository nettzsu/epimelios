import curses
import io
import json
import os
import sys
from unittest.mock import Mock

import pytest

from epimelios import browse, cli, core

IDLE = "agy-a1b2c3d4e5f6"
MANUAL = "agy-111111111111"


class _TTY(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self._tty = tty

    def isatty(self):
        return self._tty


def _session(name, title=""):
    return {
        "name": name,
        "address": f"t-{name[-4:]}",
        "labels": {"owner": "epimelios"},
        "argv": ["/opt/bin/agy", "--sandbox"],
        "state": "live",
        "title": title,
        "status": {"app": "antigravity", "state": "idle"},
    }


@pytest.mark.parametrize(
    ("mode", "uid"),
    [("bridge", None), ("direct", str(os.getuid() + 1))],
)
def test_browse_owner_guard_before_hc(monkeypatch, mode, uid):
    monkeypatch.setenv("EPIMELIOS_MODE", mode)
    if uid is None:
        monkeypatch.delenv("EPIMELIOS_UID", raising=False)
    else:
        monkeypatch.setenv("EPIMELIOS_UID", uid)
    monkeypatch.setattr(core, "call", lambda *_: pytest.fail("unexpected hc"))
    run = Mock()
    monkeypatch.setattr(browse, "run", run)
    monkeypatch.setattr(sys, "argv", ["epimelios", "browse"])
    with pytest.raises(SystemExit, match="owner only"):
        cli.main()
    run.assert_not_called()


def test_browse_extra_args_exit_2(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["epimelios", "browse", "extra"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    ("stdin_tty", "stdout_tty"),
    [(False, True), (True, False), (False, False)],
)
def test_browse_non_tty_exits_1(monkeypatch, capsys, stdin_tty, stdout_tty):
    monkeypatch.setattr(sys, "stdin", _TTY(stdin_tty))
    monkeypatch.setattr(sys, "stdout", _TTY(stdout_tty))
    monkeypatch.setattr(browse, "sessions", Mock(return_value=[]))
    monkeypatch.setattr(
        curses, "wrapper", lambda *a, **kw: pytest.fail("unexpected curses")
    )
    monkeypatch.setattr(sys, "argv", ["epimelios", "browse"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    err = capsys.readouterr().err
    code = exc.value.code
    if isinstance(code, str):
        message = code
    else:
        assert code == 1
        message = err
    assert any(word in message.lower() for word in ("tty", "terminal", "interactive"))


def test_browse_empty_tty_prints_no_managed_sessions(monkeypatch):
    stdout = _TTY(True)
    monkeypatch.setattr(sys, "stdin", _TTY(True))
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(browse, "sessions", Mock(return_value=[]))
    monkeypatch.setattr(
        curses, "wrapper", lambda *a, **kw: pytest.fail("unexpected curses")
    )
    browse.run()
    assert "No managed sessions" in stdout.getvalue()


def test_browse_sessions_returns_tuples_with_manual_state(monkeypatch):
    rows = [_session(IDLE, "review PR"), _session(MANUAL, "manual fix")]
    by_name = {row["name"]: row for row in rows}

    def respond(op, *args):
        if op == "ls":
            return json.dumps({"terminals": rows})
        if op == "get":
            return json.dumps(by_name[args[-1]])
        return ""

    monkeypatch.setattr(core, "call", Mock(side_effect=respond))
    core._marker(MANUAL).touch()

    assert browse.sessions() == [(IDLE, "idle", "review PR"), (MANUAL, "manual", "")]
