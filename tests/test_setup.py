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
    monkeypatch.setattr(setup, "_linger", lambda uid: False)
    monkeypatch.setattr(setup, "_check_service", lambda: None)
    monkeypatch.setattr(setup, "_group", lambda: None)
    monkeypatch.setattr(setup.pwd, "getpwall", list)
    monkeypatch.setattr(setup, "_owner", lambda: 1234)
    monkeypatch.setattr(setup, "_binary", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(setup, "_admin", Mock())
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "agents", ["agy", "codex", "opencode", "opencode,agy", "agy,codex,opencode"]
)
def test_only_requested_agents_are_enabled(host, bridge, monkeypatch, agents):
    argv = ["epimelios", "bridge", "install", "--client", "hermes", "--agents", agents]
    monkeypatch.setattr(sys, "argv", argv)
    cli.main()
    programs = tomllib.loads(setup.CONFIG.read_text())["programs"]
    assert list(programs) == ["hc", *sorted(agents.split(","))]


@pytest.mark.parametrize(
    "agents", ["", ",", "agy,", "codex,,agy", "agy,agy", "unknown", "antigravity", "hc"]
)
def test_invalid_agent_list(host, monkeypatch, agents):
    argv = ["epimelios", "bridge", "install", "--client", "hermes", "--agents", agents]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    setup._admin.assert_not_called()


def test_opencode_alone_does_not_require_agy_or_codex(host, bridge, monkeypatch):
    monkeypatch.setattr(
        setup.shutil,
        "which",
        lambda name: None if name in ("agy", "codex") else f"/usr/local/bin/{name}",
    )

    def binary(name):
        if name in ("agy", "codex"):
            raise ValueError(f"Install {name}")
        return f"/usr/local/bin/{name}"

    monkeypatch.setattr(setup, "_binary", binary)
    setup.install("hermes", host, dry_run=False, agents=("opencode",))
    cfg = tomllib.loads(setup.CONFIG.read_text())
    assert cfg["programs"] == {
        "hc": "/usr/local/bin/hc",
        "opencode": "/usr/local/bin/opencode",
    }


def test_opencode_opt_in_respects_existing_config(host, bridge):
    provision(host)
    before = setup.CONFIG.read_text()
    with pytest.raises(ValueError, match="refusing"):
        setup.install("hermes", host, dry_run=False, agents=("opencode",))
    setup._admin.assert_not_called()
    assert setup.CONFIG.read_text() == before


def test_preview(host, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "epimelios",
            "bridge",
            "install",
            "--client",
            "hermes",
            "--agents",
            "agy",
            "--dry-run",
        ],
    )
    cli.main()
    setup._admin.assert_not_called()
    assert not list(host.iterdir())
    output = capsys.readouterr().out
    assert "hermes" in output and "epimelios.service" in output


def test_competing_client_cannot_enter_during_setup(host, monkeypatch):
    monkeypatch.setattr(setup, "_group", lambda: SimpleNamespace(gr_mem=[], gr_gid=998))

    def compete(*args, **kwargs):
        setup._admin.side_effect = None
        with pytest.raises(ValueError, match="already running"):
            setup.install("second", host, dry_run=False, agents=("agy",))
        assert setup._admin.call_count == 1

    setup._admin.side_effect = compete
    setup.install("hermes", host, dry_run=False, agents=("agy",))
    assert setup._admin.call_count > 1


def test_apply_twice(host, monkeypatch):
    monkeypatch.setattr(setup, "_group", lambda: SimpleNamespace(gr_mem=[], gr_gid=998))

    def apply(*args, data=None):
        if data is not None:
            assert args[-1] in (
                str(setup.CONFIG),
                str(setup.UNIT),
                str(host / "install.json"),
            )
            with open(args[-1], "x") as f:
                f.write(data)

    setup._admin.side_effect = apply
    setup.install("hermes", host, dry_run=False, agents=("agy",))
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
    setup.install("hermes", host, dry_run=False, agents=("agy",))
    assert all(not c.kwargs.get("data") for c in setup._admin.call_args_list)
    assert all(
        c.args[0] not in ("groupadd", "usermod") for c in setup._admin.call_args_list
    )


@pytest.mark.parametrize("name", ["CONFIG", "UNIT"])
def test_conflict_blocks_every_write(host, name):
    getattr(setup, name).write_text("custom")
    with pytest.raises(ValueError, match="refusing"):
        setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.assert_not_called()


@pytest.mark.parametrize("missing", ["CONFIG", "UNIT"])
def test_partial_untracked_install_refused_before_mutation(host, bridge, missing):
    provision(host)
    (host / "install.json").unlink()
    getattr(setup, missing).unlink()
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.assert_not_called()
    assert not getattr(setup, missing).exists()
    assert not (host / "install.json").exists()


@pytest.mark.parametrize("uid", [0, 1234])
def test_wrong_client(host, monkeypatch, uid):
    monkeypatch.setattr(setup, "_account", lambda name: uid)
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.assert_not_called()


def test_unrelated_group(host, monkeypatch):
    monkeypatch.setattr(
        setup, "_group", lambda: SimpleNamespace(gr_mem=["other"], gr_gid=998)
    )
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.assert_not_called()


def test_reject_unsafe_service_path(host, monkeypatch):
    monkeypatch.setattr(setup, "_binary", lambda name: "/bin/x\nUser=root")
    with pytest.raises(ValueError):
        setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.assert_not_called()


def test_no_privileged_cli(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(ValueError, match="root"):
        setup._owner()


@pytest.fixture
def bridge(host, monkeypatch):
    group = SimpleNamespace(gr_mem=[], gr_gid=998)

    def apply(*args, data=None):
        if data is not None:
            with open(args[-1], "x") as f:
                f.write(data)
        elif args[0] == "groupadd":
            monkeypatch.setattr(setup, "_group", lambda: group)
        elif args[0] == "usermod":
            group.gr_mem.append(args[-1])
        elif args[0] == "gpasswd":
            group.gr_mem.remove(args[-2])
        elif args[0] == "rm":
            os.unlink(args[-1])

    setup._admin.side_effect = apply
    return group


def provision(host):
    setup.install("hermes", host, dry_run=False, agents=("agy",))
    setup._admin.reset_mock()


def test_uninstall_cli(host, bridge, monkeypatch):
    provision(host)
    provision(host)
    monkeypatch.setattr(sys, "argv", ["epimelios", "bridge", "uninstall", "--dry-run"])
    cli.main()
    setup._admin.assert_not_called()
    monkeypatch.setattr(sys, "argv", ["epimelios", "bridge", "uninstall"])
    cli.main()
    commands = [c.args for c in setup._admin.call_args_list]
    assert commands[0] == ("systemctl", "disable", "--now", "epimelios.service")
    assert ("systemctl", "daemon-reload") in commands
    assert ("loginctl", "disable-linger", "1234") in commands
    assert ("groupdel", "epimelios") in commands
    assert not bridge.gr_mem and not list(host.iterdir())
    setup._admin.reset_mock()
    cli.main()
    setup._admin.assert_not_called()


@pytest.mark.parametrize("member", [False, True])
def test_preserve_existing_access(host, bridge, monkeypatch, member):
    if member:
        bridge.gr_mem.append("hermes")
    monkeypatch.setattr(setup, "_group", lambda: bridge)
    monkeypatch.setattr(setup, "_linger", lambda uid: True)
    provision(host)
    setup.uninstall(dry_run=False)
    assert not any(
        c.args[0] in ("loginctl", "groupdel") for c in setup._admin.call_args_list
    )
    assert bridge.gr_mem == (["hermes"] if member else [])


@pytest.mark.parametrize("file", ["config.toml", "epimelios@.service", "install.json"])
def test_refuse_drift(host, bridge, file):
    provision(host)
    (host / file).write_text("modified")
    with pytest.raises(ValueError):
        setup.uninstall(dry_run=False)
    setup._admin.assert_not_called()


def test_preserve_shared_group(host, bridge):
    provision(host)
    bridge.gr_mem.append("another")
    setup.uninstall(dry_run=False)
    assert bridge.gr_mem == ["another"]
    assert not any(c.args[0] == "groupdel" for c in setup._admin.call_args_list)


def test_reject_legacy_when_receipt_exists(host, bridge):
    provision(host)
    with pytest.raises(ValueError, match="legacy"):
        setup.uninstall(dry_run=False, legacy=True)
    setup._admin.assert_not_called()


def test_legacy_edited_path_needs_confirmation(host, bridge, monkeypatch, capsys):
    provision(host)
    (host / "install.json").unlink()
    setup.CONFIG.write_text(setup.CONFIG.read_text().replace(str(host), "/custom"))
    monkeypatch.setattr("builtins.input", lambda _: "no")
    setup.uninstall(dry_run=True, legacy=True)
    assert "/custom" in capsys.readouterr().out
    with pytest.raises(ValueError, match="cancelled"):
        setup.uninstall(dry_run=False, legacy=True)
    setup._admin.assert_not_called()


def test_legacy_requires_consent_and_no_account_changes(host, bridge, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    provision(host)
    (host / "install.json").unlink()
    provision(host)
    with pytest.raises(ValueError, match="legacy"):
        setup.uninstall(dry_run=False)
    setup._admin.assert_not_called()
    setup.uninstall(dry_run=False, legacy=True)
    assert not any(
        c.args[0] in ("loginctl", "groupdel", "gpasswd")
        for c in setup._admin.call_args_list
    )
    assert not list(host.iterdir())


@pytest.mark.parametrize("drift", ["uid", "gid", "client"])
def test_identity_drift_blocks_every_write(host, bridge, monkeypatch, drift):
    provision(host)
    if drift == "uid":
        monkeypatch.setattr(setup, "_owner", lambda: 9123)
    elif drift == "gid":
        bridge.gr_gid += 1
    else:
        monkeypatch.setattr(setup, "_account", lambda name: 2346)
    with pytest.raises(ValueError):
        setup.uninstall(dry_run=False)
    setup._admin.assert_not_called()


def test_legacy_rejects_modified_unit(host, bridge):
    provision(host)
    (host / "install.json").unlink()
    setup.UNIT.write_text(setup.UNIT.read_text() + "# customized\n")
    with pytest.raises(ValueError):
        setup.uninstall(dry_run=False, legacy=True)
    setup._admin.assert_not_called()


def test_uninstall_uses_setup_lock(host, bridge):
    provision(host)
    with setup._lock(), pytest.raises(ValueError, match="already running"):
        setup.uninstall(dry_run=False)
    setup._admin.assert_not_called()


def test_keep_group_if_primary(host, bridge, monkeypatch):
    provision(host)
    monkeypatch.setattr(setup.pwd, "getpwall", lambda: [SimpleNamespace(pw_gid=998)])
    setup.uninstall(dry_run=False)
    assert not any(c.args[0] == "groupdel" for c in setup._admin.call_args_list)


def test_only_clean_created_empty_config_dir(host, bridge, monkeypatch):
    folder = host / "epimelios"
    monkeypatch.setattr(setup, "CONFIG", folder / "config.toml")
    original = setup._admin.side_effect

    def apply(*args, data=None):
        if data is not None:
            folder.mkdir(exist_ok=True)
        if args[0] == "rmdir":
            folder.rmdir()
        original(*args, data=data)

    setup._admin.side_effect = apply
    provision(host)
    setup.uninstall(dry_run=False)
    assert not folder.exists()


def test_interrupted_uninstall_resumes(host, bridge):
    provision(host)
    original = setup._admin.side_effect

    def fail(*args, data=None):
        if args[0] == "gpasswd":
            raise OSError("interrupted")
        original(*args, data=data)

    setup._admin.side_effect = fail
    with pytest.raises(OSError):
        setup.uninstall(dry_run=False)
    assert (host / "install.json").exists()
    setup._admin.side_effect = original
    setup.uninstall(dry_run=False)
    assert not bridge.gr_mem and not list(host.iterdir())


@pytest.mark.parametrize(
    "old, action, flags",
    [
        ("setup", "install", ["--client", "hermes", "--agents", "agy"]),
        ("uninstall", "uninstall", ["--legacy"]),
    ],
)
def test_old_commands_warn_and_forward(old, action, flags, monkeypatch, capsys):
    method = Mock()
    monkeypatch.setattr(setup, action, method)
    monkeypatch.setattr(sys, "argv", ["epimelios", old, *flags, "--dry-run"])
    cli.main()
    assert f"epimelios bridge {action}" in capsys.readouterr().err
    method.assert_called_once()
    assert method.call_args.kwargs["dry_run"]
    if action == "uninstall":
        assert method.call_args.kwargs["legacy"]
    else:
        assert method.call_args.args[0] == "hermes"


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["install"],
        ["install", "--client", "hermes"],
        ["install", "--client", "hermes", "--agy"],
        ["install", "--client", "hermes", "--antigravity"],
        ["install", "--legacy", "--client", "hermes"],
        ["uninstall", "--client", "hermes"],
        ["uninstall", "--dry"],
    ],
)
def test_invalid_bridge_args(args, monkeypatch, host):
    monkeypatch.setattr(sys, "argv", ["epimelios", "bridge", *args])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    setup._admin.assert_not_called()
