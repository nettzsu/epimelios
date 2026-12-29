import os
import sys
import tomllib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from epimelios import cli, setup


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(setup, "_host", lambda: None)
    monkeypatch.setattr(setup, "CONFIG", tmp_path / "config.toml")
    monkeypatch.setattr(setup, "UNIT", tmp_path / "epimelios@.service")
    monkeypatch.setattr(setup, "_account", lambda name: 2345)
    monkeypatch.setattr(setup, "_group", lambda: None)
    monkeypatch.setattr(setup.pwd, "getpwall", list)
    monkeypatch.setattr(setup, "_owner", lambda: 1234)
    monkeypatch.setattr(setup, "_binary", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(setup, "_admin", Mock())
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_preview(host, monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["epimelios", "setup", "--client", "hermes", "--dry-run"]
    )
    cli.main()
    setup._admin.assert_not_called()
    assert not list(host.iterdir())
    output = capsys.readouterr().out
    assert "hermes" in output and "epimelios.service" in output


def test_competing_client_cannot_enter_during_setup(host):
    def compete(*args, **kwargs):
        setup._admin.side_effect = None
        with pytest.raises(ValueError, match="already running"):
            setup.install("second", host, dry_run=False)
        assert setup._admin.call_count == 1

    setup._admin.side_effect = compete
    setup.install("hermes", host, dry_run=False)
    assert setup._admin.call_count > 1


def test_apply_twice(host, monkeypatch):
    def apply(*args, data=None):
        if data is not None:
            assert args[-1] in (str(setup.CONFIG), str(setup.UNIT))
            with open(args[-1], "x") as f:
                f.write(data)

    setup._admin.side_effect = apply
    setup.install("hermes", host, dry_run=False)
    cfg = tomllib.loads(setup.CONFIG.read_text())
    assert cfg["uid"] == 1234 and cfg["workdir"] == str(host)
    assert cfg["mode"] == "bridge"
    unit = setup.UNIT.read_text()
    assert "User=1234" in unit and "Group=epimelios" in unit and "%i" not in unit
    assert "RuntimeDirectory=epimelios" in unit
    assert "ExecStart=/usr/local/bin/epimelios serve" in unit
    monkeypatch.setattr(
        setup, "_group", lambda: SimpleNamespace(gr_mem=["hermes"], gr_gid=998)
    )
    setup._admin.reset_mock()
    setup.install("hermes", host, dry_run=False)
    assert all(not c.kwargs.get("data") for c in setup._admin.call_args_list)
    assert all(
        c.args[0] not in ("groupadd", "usermod") for c in setup._admin.call_args_list
    )


@pytest.mark.parametrize("name", ["CONFIG", "UNIT"])
def test_conflict_blocks_every_write(host, name):
    getattr(setup, name).write_text("custom")
    with pytest.raises(ValueError, match="refusing"):
        setup.install("hermes", host, dry_run=False)
    setup._admin.assert_not_called()


@pytest.mark.parametrize("uid", [0, 1234])
def test_wrong_client(host, monkeypatch, uid):
    monkeypatch.setattr(setup, "_account", lambda name: uid)
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False)
    setup._admin.assert_not_called()


def test_unrelated_group(host, monkeypatch):
    monkeypatch.setattr(
        setup, "_group", lambda: SimpleNamespace(gr_mem=["other"], gr_gid=998)
    )
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False)
    setup._admin.assert_not_called()


def test_reject_unsafe_service_path(host, monkeypatch):
    monkeypatch.setattr(setup, "_binary", lambda name: "/bin/x\nUser=root")
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False)
    setup._admin.assert_not_called()


def test_no_privileged_cli(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(ValueError, match="root"):
        setup._owner()
