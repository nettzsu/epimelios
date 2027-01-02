# Setup

Install [herdr-core](https://herdr.dev/core/) and sign in to at least one
agent (`agy`, `codex` or `opencode`) as the project owner. Open the project
in that agent once to handle trust prompts.

Choose **one** setup: [same account](#one-account), [separate Linux accounts](#separate-accounts)
or [NixOS](#nixos-module). Then [connect Hermes](#connect-hermes).

## One account

Run in the project as the same user as Hermes. No service or sudo required.

```sh
uv tool install epimelios
epimelios doctor
```

Sessions use the current directory and your permissions. Taking control
pauses automation, not other programs running under your account.

## Separate accounts

On Linux with systemd, run `uv tool install epimelios` under both accounts.
As the owner, run this from the project directory:

```sh
epimelios bridge install --client hermes --agents agy
```

Replace `hermes` with the trusted client account. List only installed agents
you want to allow, e.g. `--agents agy,codex`. They run as the owner.
Use `--dry-run` to preview group, lingering and service changes without sudo.

Restart Hermes for group membership. Run `epimelios doctor` as the client.
For Kanban, [share the report directory](kanban.md#permissions) once.

## NixOS module

With the Hermes NixOS module enabled, install your agent system-wide. Add
`inputs.epimelios.url = "github:nettzsu/epimelios";` to the flake and pass
`inputs` through `specialArgs`. In the host configuration:

```nix
imports = [ inputs.epimelios.nixosModules.default ];

users.users.alex.linger = true;
services.epimelios = {
  enable = true;
  user = "alex";
  uid = 1000;
  workdir = "/srv/project";
  agents = [ "agy" ];
  kanban.enable = true;
};
```

Use your own login, UID (`id -u`), project and agents. Omit `uid` if NixOS
already declares it. The owner needs write access to the project. The separate
Hermes user needs to traverse the path, not write to the project root.

Rebuild and restart Hermes once. The worker starts automatically. For a
bridge without Kanban, omit `kanban.enable`; only a `hermes` account is required.

## Connect Hermes

**[Kanban reviews](../integrations/hermes/kanban/README.md)** need no skill.
For **[interactive sessions](../README.md#interactive-sessions)**, install the skill:

```sh
hermes skills install https://raw.githubusercontent.com/nettzsu/epimelios/main/integrations/hermes/SKILL.md
```

## Uninstall

If you installed a bridge via CLI, finish active sessions and stop the worker.
Run as the owner **before** removing the CLI:

```sh
epimelios bridge uninstall --dry-run
epimelios bridge uninstall
```

Run `uv tool uninstall epimelios` for each installation. On NixOS remove the
module configuration and rebuild instead.

<details>
<summary>Agent permissions and advanced configuration</summary>

- Antigravity uses `--sandbox` and requires glibc.
- Codex uses `workspace-write` with approvals on request.
- OpenCode runs with normal permissions, not in an OS sandbox. Use only on trusted projects.

Run `epimelios doctor` in the same environment as Hermes. In direct mode
it checks the owner, runtime directory, project and `hc`. In bridge
mode it lists sessions. `doctor <AGENT>` also checks the selected executable
on the owner side. No probe starts an agent or verifies your sign-in.
A failed bridge request never switches to direct mode.

An existing config file, `EPIMELIOS_CONFIG`, `EPIMELIOS_UID`, `EPIMELIOS_SOCKET`
(`HERDR_AGENT_UID` also counts for Kanban) or the
`/run/epimelios` directory selects the bridge unless you specify a mode.

The default file is `/etc/epimelios/config.toml`. `EPIMELIOS_CONFIG` selects another. Environment variables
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

See [Kanban troubleshooting](kanban.md) for custom Hermes installations.
</details>
