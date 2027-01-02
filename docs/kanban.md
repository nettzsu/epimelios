# Kanban troubleshooting

[Start a review](../integrations/hermes/kanban/README.md) · [Bridge setup](setup.md#separate-accounts)

Run `epimelios doctor --kanban` as the Hermes user. On NixOS, check
`systemctl status epimelios-kanban` and `journalctl -u epimelios-kanban`.

## Hermes not found

The worker uses the Hermes Python environment provided by the NixOS module,
a shared Python install, or the standard Hermes and uv tool environments.
For a custom installation, put the interpreter path in the Hermes user's
`~/.config/epimelios/kanban.toml`:

```toml
python = "/opt/hermes/venv/bin/python"
```

Use a Python interpreter that can import `hermes_cli`, not the `hermes` command.
An existing `EPIMELIOS_HERMES_PYTHON` override takes precedence.

## Permissions

In direct mode `.epimelios-reviews` is private to the current user. On a
bridge, both accounts must be able to traverse the project path and share
files in that directory. Keep it out of version control. The NixOS module
sets permissions only when creating a new directory.

If you manage the bridge yourself, run these commands once as the project
owner in the configured working directory. Replace `hermes` with the client
account. Do not apply these permissions to the whole project.

```sh
mkdir -m 700 .epimelios-reviews &&
  setfacl -m "u:hermes:rwx,d:u:hermes:rwx,d:u:$(id -un):rwx,d:g::---,d:o::---" .epimelios-reviews
```

## Card stays ready

One worker handles one card at a time. Check the board, agent sign-in and bridge permissions. Reserve the assignee
names for external agents: matching local Hermes profiles take precedence.
Use `scratch` for the card. The agent runs in the configured project, not in
Hermes's scratch directory. Keep the Hermes dispatcher running for dependencies
and stale claims. A `review` status does not assign a specific reviewer.

## Takeover and recovery

As the owner, use `epimelios browse` or run `epimelios take <NAME>` with
the name in `.epimelios-reviews/task-<card-id>/session`.
While you have control, the task stays `running` and the worker renews the
claim. Detaching alone won't resume the worker. Release the session in
`browse` or run `epimelios release <NAME>`.
The worker waits for the original turn and stops for inspection if the turn
counter jumps. Other Hermes workers can keep processing tasks.

Each attempt gets five minutes, including up to two minutes waiting for help
in `blocked`. Manual control pauses that timer for up to 15 minutes total
per attempt.

The worker checks the backend before claiming a card. An unavailable backend
leaves queued work untouched. A one-shot run exits 1 on failure. `--watch`
waits 30 seconds after a failed attempt or availability check before checking
the queue again. The worker retries reads if the backend is busy. It never
retries a launch or resends a prompt.

After an interruption, inspect the task and `task-<card-id>/` in the exchange.
An empty `session` file can mean the session started but the reply got lost.
Check `epimelios ls` and the worker logs. Close any leftover session and move
the attempt directory aside before unblocking the task.

If Hermes rejects the review, the worker blocks the task only if it still
owns the run. If Hermes accepts the review but the worker can't verify an
exact copy of `result.md` on the task, it keeps the exchange directory and
posts a warning. Check the original report before approving the task.
