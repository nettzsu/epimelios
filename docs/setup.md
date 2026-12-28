# Setup

Use the bridge when Hermes and Herdr run under different accounts on the
same host. The Herdr owner runs the bridge and signs in to Antigravity.
Only the owner needs `hc` and `agy`.

If you only need Kanban and Hermes runs as the Herdr owner, skip the bridge
and [set up the worker in direct mode](../integrations/hermes/kanban/README.md#direct-mode).

## Manual installation

You need Python 3.11+, Git and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Antigravity requires glibc.

Install the CLI under both accounts. Check that the Hermes service can
find `epimelios` on its `PATH`:

```sh
uv tool install git+https://github.com/nettzsu/epimelios.git
epimelios --version
```

### Configure the bridge

Install [herdr-core](https://herdr.dev/core/) and Antigravity. Make sure the
bridge can find `hc` and `agy` on `PATH`. Run `agy` as the owner to sign in.

As the session owner, create the socket directory after each boot. Replace
`hermes` with the Hermes account's private group if it differs:

```sh
sudo install -d -o "$(id -un)" -g hermes -m 2750 /run/epimelios
```

The socket inherits the directory's group. Hermes can connect but cannot
replace the socket. Keep the owner's `XDG_RUNTIME_DIR` private and use the
same value for the server and the owner's CLI.

Create `/etc/epimelios/config.toml` as root, readable by both accounts.
Replace `1000` with the owner's `id -u` and set `workdir` to your project:

```toml
uid = 1000                              # EPIMELIOS_UID
workdir = "/home/user/projects"         # EPIMELIOS_CWD
socket = "/run/epimelios/bridge.sock"   # EPIMELIOS_SOCKET
```

To pin executable paths, add a `[programs]` table with `hc` and `agy`
(`EPIMELIOS_HC` and `EPIMELIOS_AGY`). Use absolute paths. Hermes must not be
able to modify the server's configuration or executables.

Set `EPIMELIOS_CONFIG` to select another file. Environment variables override
the corresponding settings.

### Start the server

Run this in the foreground as the session owner, not as root:

```sh
epimelios serve
```

Check the connection by running `epimelios ls` as the Hermes user. An empty
list is normal. Running it as the owner bypasses the bridge and queries `hc`
directly.

Restart the server after configuration changes. It removes the socket on
normal shutdown and never overwrites an existing path.

[Install the Hermes skill](../README.md#setup).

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

[Install the Hermes skill](../README.md#setup).
