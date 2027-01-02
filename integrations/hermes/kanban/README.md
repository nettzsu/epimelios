# Hermes Kanban

After [setup](../../../docs/setup.md), start the worker as the Hermes user
in the project directory. **Skip this on NixOS** if `kanban.enable` is on.

```sh
epimelios kanban --watch
```

The worker creates the `herdr` board on first run. Ask Hermes:

> Create a scratch task on herdr. Assign it to antigravity and ask it to
> review the README for outdated examples.

Use `antigravity` (not `agy`), `codex` or `opencode`. When the card reaches
`review`, open the attached `result.md`.

`scratch` doesn't isolate the agent. It runs in your project and is asked
not to edit files. Only run cards you trust.

<details>
<summary><h2>Troubleshooting</h2></summary>

Run `epimelios doctor --kanban` as the Hermes user. On NixOS, check
`journalctl -u epimelios-kanban` for worker errors.

### Hermes not found

In `~/.config/epimelios/kanban.toml` under the Hermes account, set
`python = "/opt/hermes/venv/bin/python"` to the interpreter that can import
`hermes_cli`. `EPIMELIOS_HERMES_PYTHON` takes precedence.

### Permissions

Only bridge users need to share `.epimelios-reviews`. Both accounts need
to traverse the project path. The NixOS module sets permissions when it
creates the directory. For a CLI bridge, run this once as the project owner
in the project root, replacing `hermes` with the client account:

```sh
mkdir -m 700 .epimelios-reviews &&
  setfacl -m "u:hermes:rwx,d:u:hermes:rwx,d:u:$(id -un):rwx,d:g::---,d:o::---" .epimelios-reviews
```

Keep this directory out of version control. Don't share the whole project.

### Card stuck

If a card stays `ready`, check the board (`herdr`), workspace (`scratch`)
and agent sign-in. A local Hermes profile with the same name as the assignee
takes precedence. Each worker handles one card at a time.

### Takeover and recovery

After [taking control](../../../README.md#interactive-sessions), release the
session to resume the worker. Detaching leaves the card `running`.

After an interruption, check `epimelios ls` and `.epimelios-reviews/task-<card-id>/`.
An empty `session` file doesn't mean the agent failed to start. Confirm which
session belongs to the attempt, close it if still active, then move the directory
aside before unblocking the card. If the attachment couldn't be verified, check
the original `result.md` before approving the review.

</details>
