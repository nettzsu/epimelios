<p align="center">
  <img width="256" alt="logo" src="assets/talaria.png" />
</p>

<h1 align="center">epimelios</h1>

<p align="center">
  <a href="https://github.com/nettzsu/epimelios/actions/workflows/ci.yml"><img
    alt="CI"
    src="https://img.shields.io/github/actions/workflow/status/nettzsu/epimelios/ci.yml?style=flat-square&amp;labelColor=000&amp;color=fff&amp;label=ci"
  /></a>
  <a href="https://github.com/nettzsu/epimelios/releases"><img
    alt="Releases"
    src="https://img.shields.io/github/v/release/nettzsu/epimelios?style=flat-square&amp;labelColor=000&amp;color=fff"
  /></a>
  <a href="LICENSE"><img
    alt="License: Apache-2.0"
    src="https://img.shields.io/badge/license-Apache--2.0-fff?style=flat-square&amp;labelColor=000"
  /></a>
  <a href="https://x.com/mlxviikuznetsov"><img
    alt="@mlxviikuznetsov on X"
    src="https://img.shields.io/badge/%40mlxviikuznetsov-000?style=flat-square&amp;logo=x&amp;logoColor=fff&amp;labelColor=000"
  /></a>
</p>

**epimelios** lets [Hermes Agent](https://github.com/NousResearch/hermes-agent)
start and steer sandboxed Antigravity sessions in [herdr-core](https://herdr.dev/core/)
without giving Hermes access to your other terminals. You can take over a
session and hand it back. The agent still runs as your login user.

## NixOS

Install `herdr-core` and `antigravity-cli` system-wide. Sign in to `agy` as
the session owner and enable lingering for that user. The module grants the `hermes`
account access to the bridge through a dedicated `epimelios` group.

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

## Configuration

The NixOS module already sets the required environment variables. For other
launchers, epimelios reads `/etc/epimelios/config.toml` by default. Set
`EPIMELIOS_CONFIG` to use another file. Environment variables override the
corresponding settings.

```toml
uid = 1000                         # EPIMELIOS_UID
workdir = "/home/user/projects"    # EPIMELIOS_CWD
socket = "/run/epimelios.sock"     # EPIMELIOS_SOCKET

[programs]
hc = "/usr/local/bin/hc"           # EPIMELIOS_HC
agy = "/usr/local/bin/agy"         # EPIMELIOS_AGY
```

Use the session owner's numeric UID and an existing working directory. Omit
`[programs]` to look up both executables on `PATH`. Keep the server's config
and executable paths outside directories writable by the client. The client
only needs the socket path.

## Standalone server

Instead of socket activation, run `epimelios serve` in the foreground as the
configured session owner. Set `socket` to a path such as `/run/epimelios/bridge.sock`.
The parent directory must already exist. For a separate client account, use a
trusted directory owned by the session owner, with the client group and mode
`2750` so the socket inherits that group. Do not grant the client write access
to the directory. Use a private `XDG_RUNTIME_DIR` shared by the server and the
owner's CLI, not by the client.

The socket is created with mode `0660` and removed on normal shutdown.
Existing paths are never overwritten. Restart the server after changing the
configuration.

## Hermes skill

Install the [skill](integrations/hermes/SKILL.md) as the user running Hermes,
using the same profile:

```sh
hermes skills install https://raw.githubusercontent.com/nettzsu/epimelios/main/integrations/hermes/SKILL.md
```

Check that `hermes skills list` shows `epimelios` as enabled.

## Usage

Ask Hermes to use epimelios. For example:

> Start an Antigravity session with epimelios, ask it to review the README
> in the working directory without editing it, and tell me the session name.
> Leave it open so I can take over.

### What Hermes runs

`epimelios start` opens an `agy --sandbox` terminal in `workdir` and prints
its name. The examples below use `agy-a1b2c3d4e5f6`. Use the actual name
from `epimelios start` or `epimelios ls`.

```sh
epimelios status agy-a1b2c3d4e5f6
```

Hermes can read the reply in `done`, but can only send a prompt when
`status.state` is `idle`:

```sh
epimelios send agy-a1b2c3d4e5f6 "Review the README without editing it."
```

`send` doesn't wait for a reply. Hermes checks `status` again for a new
turn, then runs `epimelios read agy-a1b2c3d4e5f6` to see the last 40 lines.

### How you take over

From your own shell on the same host, list sessions and attach to one:

```sh
epimelios ls
epimelios take agy-a1b2c3d4e5f6
```

You now control the live terminal. The current turn keeps running, but
Hermes can't read, prompt or stop the session. Press `Ctrl+\` to detach,
then run `epimelios release agy-a1b2c3d4e5f6` to give control back.

When you're finished, ask Hermes to run `epimelios stop agy-a1b2c3d4e5f6`.
This closes the terminal and removes the session.
