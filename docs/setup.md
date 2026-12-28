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
epimelios doctor
```

Start Hermes in this shell. New sessions use your UID and the directory
where you run `epimelios start`. To stay in one project even when Hermes
changes directories, set `export EPIMELIOS_CWD="$PWD"` before starting it.
Use the same private `XDG_RUNTIME_DIR` for Hermes and your shell.

Direct mode runs with your permissions. Taking over a session pauses
epimelios, but it doesn't prevent other programs under your account from
accessing Herdr. Continue to [Connect Hermes](#connect-hermes).

## Separate accounts

The bridge runs as the owner. Hermes connects over a Unix socket. These
steps use `alex` (UID `1000`) for the owner and `hermes` for the client.
Substitute your accounts and an existing project path. Use one bridge per host.

**1. Install the CLI once** on a systemd host with Git, Python 3.11+ and the
Python `venv` module. From a clean directory, fetch the release:

```sh
git clone --branch v0.4.0 --depth 1 https://github.com/nettzsu/epimelios.git
cd epimelios
sudo python3 -m venv /opt/epimelios
sudo /opt/epimelios/bin/pip install .
sudo ln -s /opt/epimelios/bin/epimelios /usr/local/bin/epimelios
sudo install -d -m 755 /etc/epimelios
```

**2. Create `/etc/epimelios/config.toml`** as root, readable by both users.
Check the UID with `id -u alex`. If `hc` or `agy` isn't on the service's
`PATH` (`/usr/local/bin:/usr/bin:/bin`), add its absolute path under
`[programs]` as shown in the [settings table](#troubleshooting).

```toml
uid = 1000
workdir = "/home/alex/projects"
```

**3. Enable the [service](../systemd/epimelios@.service).** The number after
`@` must match `uid` above. The `epimelios` group grants access to the
bridge. Add only the trusted Hermes account.

```sh
sudo groupadd --system epimelios
sudo usermod -aG epimelios hermes
sudo loginctl enable-linger alex
sudo install -m 644 systemd/epimelios@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now epimelios@1000.service
systemctl is-active epimelios@1000.service
```

systemd creates `/run/epimelios` whenever it starts the bridge. Restart
Hermes to pick up group membership and make sure `/usr/local/bin` is on
its `PATH`. Run `epimelios doctor` as the Hermes user in a fresh session.
After editing the configuration, restart `epimelios@1000.service`.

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
| `uid` | `EPIMELIOS_UID` | Current UID in direct mode; required for `serve` |
| `workdir` | `EPIMELIOS_CWD` | Current directory in direct mode; required for bridge launches |
| `socket` | `EPIMELIOS_SOCKET` | `/run/epimelios/bridge.sock` |
| `programs.hc` | `EPIMELIOS_HC` | Search `PATH` |
| `programs.agy` | `EPIMELIOS_AGY` | Search `PATH` |

Use absolute paths. In a split setup, keep the owner's executables and
configuration outside directories writable by Hermes.
