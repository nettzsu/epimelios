import io
import json
import sys

import pytest

from epimelios import core, server


def serve(data, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data)))
    server.serve()
    return json.loads(capsys.readouterr().out)


def test_non_owner_cannot_serve(monkeypatch, capsys):
    monkeypatch.setattr(core, "OWNER", -1)
    assert serve(b'["ls"]\n', monkeypatch, capsys) == {"error": "owner only"}


@pytest.mark.parametrize(
    "data",
    [
        b"{}\n",
        b"[1]\n",
        b'["ls"]',
        b" " * 16384 + b"\n",
        b'["take", "agy-a1b2c3d4e5f6"]\n',
        b'["read", "remote/t1"]\n',
    ],
)
def test_invalid_requests_never_reach_hc(data, monkeypatch, capsys):
    monkeypatch.setattr(core, "call", lambda *args: pytest.fail("unexpected hc call"))
    assert "error" in serve(data, monkeypatch, capsys)


def test_list_reply(monkeypatch, capsys):
    monkeypatch.setattr(core, "call", lambda *args: '{"terminals": []}')
    assert serve(b'["ls"]\n', monkeypatch, capsys) == {"result": ""}
