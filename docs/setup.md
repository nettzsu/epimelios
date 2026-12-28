# Setup

Choose the account that will run Antigravity. This guide calls it the owner.

- **Hermes runs as the owner:** use [direct mode](#one-account). No service or root access required.
- **Hermes has its own Linux account:** use the [bridge](#separate-accounts) on the same host.
- **NixOS with a separate Hermes account:** skip the manual steps and use the [NixOS module](#nixos-module).

The owner needs [herdr-core](https://herdr.dev/core/) (`hc`) and Antigravity
(`agy`, requires glibc). Run `agy` once as the owner to sign in.

## One account

Install with [uv](https://docs.astral.sh/uv/getting-started/installation/)
(Python 3.11+ and Git). From the project you want Antigravity to work in:

```sh
uv tool install git+https://github.com/nettzsu/epimelios.git
export EPIMELIOS_MODE=direct
export EPIMELIOS_UID="$(id -u)"
export EPIMELIOS_CWD="$PWD"
epimelios doctor
```

Start Hermes from this shell so it inherits the settings. For a service,
set the same variables in its environment, using the numeric UID and an
absolute project path. Use the same private `XDG_RUNTIME_DIR` for Hermes
and your shell so they see the same Herdr sessions.

Direct mode runs with your permissions. Taking over a session pauses
epimelios, but it doesn't prevent other programs under your account from
accessing Herdr. Continue to [Connect Hermes](#connect-hermes).

## Separate accounts

The owner runs `epimelios serve`. Hermes sends requests over a Unix socket.
Only the owner needs `hc` and `agy`. Install the CLI under **both** accounts:

```sh
uv tool install git+https://github.com/nettzsu/epimelios.git
epimelios --version
```

As root, create `/etc/epimelios/config.toml`. Use the owner's numeric UID
(`id -u` in the owner's shell) and an existing project directory. Make the
file readable by both accounts but writable only by root.

```toml
uid = 1000
workdir = "/home/alex/projects"
```

### Run the bridge in a terminal

In the owner's shell, replace `hermes` with the private group of the Hermes
account. Only trusted clients should belong to this group.

```sh
sudo install -d -o "$(id -un)" -g hermes -m 2750 /run/epimelios
epimelios serve
```

Leave the terminal open. The first command prepares the socket directory
for this boot. The socket inherits the group so Hermes can connect without
being able to replace it. Don't share the owner's `XDG_RUNTIME_DIR`.

In another shell **as the Hermes user**, run `epimelios doctor`. Restart
`serve` after changing its configuration. It removes its socket on normal
shutdown and refuses to overwrite an existing path.

Continue to [Connect Hermes](#connect-hermes).

## NixOS module

Install `herdr-core` and `antigravity-cli` system-wide. Sign in to `agy` as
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
it checks the owner, runtime directory, project and executables. In bridge
mode it checks the socket by asking the service to list sessions. Neither
check starts Antigravity or verifies your sign-in. A failed bridge request
never switches to direct mode.

`EPIMELIOS_CONFIG` selects a different TOML file. Environment variables
override the corresponding keys:

| TOML key | Environment | Default |
| --- | --- | --- |
| `mode` | `EPIMELIOS_MODE` | `bridge` |
| `uid` | `EPIMELIOS_UID` | Required for owner operations |
| `workdir` | `EPIMELIOS_CWD` | Required to start sessions |
| `socket` | `EPIMELIOS_SOCKET` | `/run/epimelios/bridge.sock` |
| `programs.hc` | `EPIMELIOS_HC` | Search `PATH` |
| `programs.agy` | `EPIMELIOS_AGY` | Search `PATH` |

Use absolute paths. In a split setup, keep the owner's executables and
configuration outside directories writable by Hermes.
