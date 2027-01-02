# Setup

Choose the account that will run the agent. This guide calls it the owner.

- **Hermes runs as the owner:** use [direct mode](#one-account). No service or root access required.
- **Hermes has its own Linux account:** use the [bridge](#separate-accounts) on the same host.
- **NixOS with a separate Hermes account:** skip the manual steps and use the [NixOS module](#nixos-module).

The owner needs [herdr-core](https://herdr.dev/core/) (`hc`) and at least one
agent. Sign in as the owner and open the project in that CLI first to handle
any trust prompts.

- Antigravity (`agy`, requires glibc) runs with `--sandbox`. Use
  `epimelios doctor agy` and `epimelios start agy`.
- Codex CLI (`codex`) runs with `--no-daemon --sandbox workspace-write
  --ask-for-approval on-request`. It can edit files in the workspace.
  Use `epimelios doctor codex` and `epimelios start codex` for this agent.
- OpenCode v2.6.7 (`opencode`) runs via `opencode --standalone` with its
  normal permissions. It is not an OS sandbox; use it only on trusted
  projects. In direct mode it only needs to be on `PATH`. Use
  `epimelios doctor opencode` and `epimelios start opencode`.

## One account

Install with [uv](https://docs.astral.sh/uv/getting-started/installation/)
(Python 3.11+). From the project you want the agent to work in:

```sh
uv tool install epimelios
epimelios doctor
```

A fresh install uses direct mode. New sessions use your UID and the directory
where you run `epimelios start <AGENT>`. To stay in one project even when Hermes
changes directories, set `export EPIMELIOS_CWD="$PWD"` before starting it.
Use the same private `XDG_RUNTIME_DIR` for Hermes and your shell.

Direct mode runs with your permissions. Taking over a session pauses
epimelios, but it doesn't prevent other programs under your account from
accessing Herdr. Continue to [Connect Hermes](#connect-hermes).

## Separate accounts

On Linux with systemd, install the CLI under both accounts. Only the owner
needs `hc` and the agent CLI. From the project directory, run the second command
**only as the owner**. Replace `hermes` with the trusted client account.

```sh
uv tool install epimelios
epimelios bridge install --client hermes --agents agy,codex
```

`--agents` takes one or more comma-separated names: `agy`, `codex`, `opencode`.
The example enables only Antigravity and Codex. Both must be installed.

To change agents on an existing CLI-managed bridge, preview
`epimelios bridge uninstall --dry-run`, then [uninstall](#uninstall) and
reinstall with the new list. Editing the recorded configuration by hand
prevents automatic removal. Installing a binary alone does not grant access.

Use `--dry-run` to preview the files and permissions without invoking sudo.
The command uses the current directory unless you pass `--workdir <DIR>`.
It asks for sudo to create the `epimelios` group, add the client, install
`/etc/epimelios/config.toml` and `epimelios.service`, enable lingering and
start the bridge at boot. The bridge runs as the owner. Keep the owner's
CLI installed. Setup refuses to overwrite different files.

Restart Hermes to pick up the new group. Run `epimelios doctor` in a fresh
session as the client. If the check fails, inspect `systemctl status epimelios`.

Continue to [Connect Hermes](#connect-hermes).

## Uninstall

In direct mode, just run `uv tool uninstall epimelios`. On NixOS, remove the
module configuration and rebuild instead.

If you installed the bridge, pause any Kanban worker and finish your sessions first.
Run these commands as the bridge owner, **before** removing the CLI:

```sh
epimelios bridge uninstall --dry-run
epimelios bridge uninstall
```

The preview needs no sudo. Uninstall stops and disables the service, then
removes its unit and configuration. New installations record changes in
`/etc/epimelios/install.json` and refuse to delete edited files. Only
membership and lingering enabled by the installer are reversed. A group it
created is kept if it still has members. Check the preview if other services
now rely on lingering or the group.

**Installed with 0.4.0?** Upgrade the owner's CLI first, then add `--legacy`
to both commands. This checks the file templates, but cannot detect changes
to paths or the client name. Review the displayed files before typing `yes`.
Review group membership and lingering yourself: 0.4.0 did not record their
previous state. Reinstalling cannot recover it.

Restart client processes to drop stale groups. Run `uv tool uninstall epimelios`
under each account that installed the CLI. This leaves Herdr, agent credentials,
project files and review reports alone.

## NixOS module

Install `herdr-core` and your agent CLI system-wide. Sign in as
the session owner and enable lingering for that user. The module adds the
`hermes` account to the `epimelios` group.

Add epimelios to your system flake:

```nix
inputs.epimelios.url = "github:nettzsu/epimelios";
```

Pass `inputs` through `specialArgs`. In your host module, configure the
session owner and an existing working directory:

```nix
imports = [ inputs.epimelios.nixosModules.default ];

services.epimelios = {
  enable = true;
  user = "<username>";
  uid = 1000; # replace with the output of `id -u <username>`
  workdir = "/home/<username>/projects";
};
```

Keep only the lines for agents you want to enable. The module no longer
enables Antigravity automatically. Set `agy` explicitly when upgrading.

```nix
environment.etc."epimelios/config.toml".text = ''
  [programs]
  agy = "/run/current-system/sw/bin/agy"
  codex = "/run/current-system/sw/bin/codex"
  opencode = "/run/current-system/sw/bin/opencode"
'';
```

Omit `uid` if you already set `users.users.<username>.uid` in NixOS.

Rebuild NixOS and check `systemctl is-active epimelios.service`. Restart
Hermes after the first switch to pick up the new group membership. The
module sets the socket path to `/run/epimelios/bridge.sock` for both the
server and the CLI.

Run `epimelios doctor` as the Hermes user.

## Connect Hermes

For [interactive sessions](../README.md#interactive-sessions), install the
[skill](../integrations/hermes/SKILL.md) in the profile you use:

```sh
hermes skills install https://raw.githubusercontent.com/nettzsu/epimelios/main/integrations/hermes/SKILL.md
```

For [Kanban reviews](../integrations/hermes/kanban/README.md), follow the
worker instructions instead. The worker doesn't need the skill.

## Troubleshooting

Run `epimelios doctor` in the same environment as Hermes. In direct mode
it checks the owner, runtime directory, project and `hc`. In bridge
mode it lists sessions. `doctor <AGENT>` also checks the selected executable
on the owner side. No probe starts an agent or verifies your sign-in.
A failed bridge request never switches to direct mode.

An existing config file, `EPIMELIOS_CONFIG`, `EPIMELIOS_UID`, `EPIMELIOS_SOCKET`
(`HERDR_AGENT_UID` also counts for Kanban) or the
`/run/epimelios` directory selects the bridge unless you specify a mode.
For legacy clients that relied on the socket alone, set `EPIMELIOS_MODE=bridge`
in the Hermes service before upgrading. Otherwise a new process started while
both the directory and configuration are absent will use direct mode.

`EPIMELIOS_CONFIG` selects a different TOML file. Environment variables
override the corresponding keys:

| TOML key | Environment | Default |
| --- | --- | --- |
| `mode` | `EPIMELIOS_MODE` | `direct` on a fresh install; `bridge` with existing configuration |
| `uid` | `EPIMELIOS_UID` | Current UID in direct mode; required for `serve` and owner controls on the bridge |
| `workdir` | `EPIMELIOS_CWD` | Current directory in direct mode; required for bridge launches |
| `socket` | `EPIMELIOS_SOCKET` | `/run/epimelios/bridge.sock` |
| `programs.hc` | `EPIMELIOS_HC` | Search `PATH` |
| `programs.agy` | `EPIMELIOS_AGY` | Search `PATH` in direct mode; disabled on the bridge |
| `programs.codex` | `EPIMELIOS_CODEX` | Search `PATH` in direct mode; disabled on the bridge |
| `programs.opencode` | `EPIMELIOS_OPENCODE` | Search `PATH` in direct mode; disabled on the bridge |

Use absolute paths. In a split setup, keep the owner's executables and
configuration outside directories writable by Hermes.

If Hermes is installed in a separate Python environment, set
`EPIMELIOS_HERMES_PYTHON` to the absolute path of its Python interpreter for
`epimelios kanban` and `epimelios doctor --kanban`.
