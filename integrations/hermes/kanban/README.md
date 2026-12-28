# Hermes Kanban worker

Assign a task on the `herdr` board to `antigravity`. Once the task is
`ready`, the worker opens an Antigravity session and sends the title and
body. It attaches the report as `result.md` and moves the task to `review`
with `human` as the assignee. You decide whether to approve it. If you
request changes and resubmit the task, the next prompt includes your latest
feedback. The prompt excludes other tasks and profile history.

Use a trusted board and working directory. The prompt asks Antigravity to
review files without changing them, but it doesn't prevent writes.

## Connect to Hermes

The wheel and Nix package both include `epimelios kanban`. Only this command
requires Hermes. It works with upstream Hermes without a gateway plugin.

If Hermes and epimelios share a Python environment, no interpreter setting is
needed. Otherwise set `EPIMELIOS_HERMES_PYTHON` to the absolute path of the
Python executable inside the Hermes environment, not the `hermes` command.
For example, with a Hermes virtualenv at `$HOME/.hermes/hermes-agent/venv`:

```sh
export EPIMELIOS_HERMES_PYTHON="$HOME/.hermes/hermes-agent/venv/bin/python"
"$EPIMELIOS_HERMES_PYTHON" -I -c 'from hermes_cli import kanban_db'
```

The worker runs the specified interpreter with `-I`, so it ignores
`PYTHONPATH`. Choose an environment without a conflicting epimelios install.
On Nix, use the Python environment that contains Hermes.

Set `HERMES_HOME` to the home that owns the board. For a first test, use a
disposable home. Keep the Hermes dispatcher running to handle dependencies
and recover stale claims.

Use `antigravity` and `human` as assignee names only. Don't create Hermes
profiles with those names on any host that dispatches work from this board.
Hermes skips tasks without a matching profile. The worker refuses to start
if it finds either profile locally.

## Configure the worker

Choose a managed `scratch` workspace for each task. The worker blocks other
workspace types. Antigravity runs in the working directory configured for
epimelios, not in the scratch workspace.

Set `HERDR_AGENT_UID` to the numeric UID running Antigravity. Create a private
exchange directory inside the Antigravity working directory and set
`HERDR_KANBAN_DIR` to its absolute path.
Export the variables in the shell that starts the worker.

### Bridge mode (default)

[Set up the bridge](../../../docs/setup.md) as the Herdr owner. Give the worker
access to the socket (`EPIMELIOS_SOCKET` overrides the configured path).
Both accounts need access to the exchange directory and any new files created
there. If the bridge is unavailable, the worker waits or exits rather than
switching to direct mode.

### Direct mode

Run Hermes as the Herdr owner with `hc` and `agy` on `PATH`. From the directory
you want Antigravity to work in, run:

```sh
export EPIMELIOS_KANBAN_MODE=direct
export EPIMELIOS_UID=$(id -u)
export HERDR_AGENT_UID=$(id -u)
export EPIMELIOS_CWD="$PWD"
```

You don't need a socket or a bridge process. Use the same configuration and
private `XDG_RUNTIME_DIR` for `take` and `release`. Taking over pauses the
worker but can't isolate processes running under the same account.

## Submit a task

Create the board once, then submit a task and start the worker:

```sh
hermes kanban boards create herdr
hermes kanban --board herdr create "Review the README" --assignee antigravity --workspace scratch
epimelios kanban --watch
```

Without `--watch`, the worker handles at most one card and exits. With it,
the worker processes one at a time and polls every five seconds when idle.
Open the task assigned to `human` to read `result.md`.

## Takeover and recovery

Use `epimelios take <NAME>` with the name in `task-<card-id>/session`.
While you have control, the task stays `running` and the worker renews the
claim. Detaching alone won't resume the worker. Run `epimelios release <NAME>`.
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

## Run a review from Python

You can call `execute()` without Hermes. Install epimelios with Python 3.11+
and pass an unused absolute path under the exchange directory and the UID of
the account running Antigravity. For direct access, pass `mode="direct"` to
`execute()`; only the Kanban worker reads `EPIMELIOS_KANBAN_MODE`.

```python
import os
from pathlib import Path

from epimelios.executor import execute

exchange = Path(os.environ["HERDR_KANBAN_DIR"])
uid = int(os.environ["HERDR_AGENT_UID"])

result = execute("Review the README.", directory=exchange / "review-1", agent_uid=uid)
print(result.report.decode("utf-8"))
```

The caller removes the directory after accepting the report. An interrupted
run may leave a live session. Inspect `session` before retrying.

## Tests

The worker uses internal Hermes APIs. We tested it against upstream commit
`666a61ed`. Run the integration tests before upgrading Hermes.

From the repository root, run `uv run --locked pytest tests` for the core.
Using the same Python environment as the worker, run:

```sh
PYTHONPATH="src:.:${PYTHONPATH:-}" python -m unittest discover -s integrations/hermes/tests
```

The integration suite uses a disposable Hermes home and no live agent.
