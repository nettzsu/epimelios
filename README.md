# talaria

talaria lets [Hermes Agent](https://github.com/NousResearch/hermes-agent)
start and steer sandboxed Antigravity sessions in [herdr-core](https://herdr.dev/core/)
without giving Hermes access to your other terminals. You can take over a
session and hand it back. The agent still runs as your login user.

## NixOS

Install `herdr-core` and `antigravity-cli` system-wide. Sign in to `agy` as
the session owner and enable lingering for that user. The Hermes service
account must belong to the `hermes` group.

Add talaria to your system flake:

```nix
inputs.talaria.url = "github:nettzsu/talaria";
```

Pass `inputs` through `specialArgs`. In your host module, configure the
session owner and an existing working directory:

```nix
imports = [ inputs.talaria.nixosModules.default ];

services.talaria = {
  enable = true;
  user = "<username>";
  uid = 1000; # replace with the output of `id -u <username>`
  workdir = "/home/<username>/projects";
};
```

Omit `uid` if you already set `users.users.<username>.uid` in NixOS.

Rebuild NixOS and check `systemctl is-active talaria.socket`.

## Usage

Ask Hermes to use talaria. For example:

> Start an Antigravity session with talaria, ask it to review the README
> in the working directory without editing it, and tell me the session name.
> Leave it open so I can take over.

### What Hermes runs

`talaria start` opens an `agy --sandbox` terminal in `workdir` and prints
its name. The examples below use `agy-a1b2c3d4e5f6`. Use the actual name
from `talaria start` or `talaria ls`.

```sh
talaria status agy-a1b2c3d4e5f6
```

Hermes can read the reply in `done`, but can only send a prompt when
`status.state` is `idle`:

```sh
talaria send agy-a1b2c3d4e5f6 "Review the README without editing it."
```

`send` doesn't wait for a reply. Hermes checks `status` again for a new
turn, then runs `talaria read agy-a1b2c3d4e5f6` to see the last 40 lines.

### How you take over

From your own shell on the same host, list sessions and attach to one:

```sh
talaria ls
talaria take agy-a1b2c3d4e5f6
```

You now control the live terminal. The current turn keeps running, but
Hermes can't read, prompt or stop the session. Press `Ctrl+\` to detach,
then run `talaria release agy-a1b2c3d4e5f6` to give control back.

When you're finished, ask Hermes to run `talaria stop agy-a1b2c3d4e5f6`.
This closes the terminal and removes the session.
