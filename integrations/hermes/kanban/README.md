# Hermes Kanban worker

Assign a task on the `herdr` board to `antigravity`, `codex` or `opencode`.
Use `antigravity` on the board even though the CLI calls it `agy`. Once the
task is `ready`, the worker opens a session and sends the title and body. It attaches the report as `result.md` and moves the task to `review`.
The worker doesn't choose a reviewer. On first submission, the task stays
assigned to the original agent. If you request changes, the next prompt includes
your feedback. Hermes reuses the reviewer recorded when changes were requested.

Use a trusted board and working directory. The review instructions are not a
security boundary. Codex runs with workspace write access and OpenCode
(v2.6.7 via `opencode --standalone`) runs with its normal permissions (not an
OS sandbox; use it only on trusted projects). The worker asks the agent to inspect files
without changing the project and write only the report.

## Connect to Hermes

The wheel and Nix package both include `epimelios kanban`. The worker and
`doctor --kanban` require Hermes. It works with upstream Hermes without a gateway plugin.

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

Reserve `antigravity`, `codex` and `opencode` for the worker on hosts that
dispatch this board. The worker skips names that match a local Hermes profile,
unknown assignees and unassigned cards.

## Configure the worker

Choose a managed `scratch` workspace for each task. The worker blocks other
workspace types. The agent runs in the working directory configured for
epimelios, not in the scratch workspace.

### Direct mode

Start the worker in the trusted project directory. A fresh install uses direct mode.
Keep the interpreter setting from [Connect to Hermes](#connect-to-hermes)
if Hermes is installed separately.

A legacy `HERDR_AGENT_UID` selects the bridge unless the mode is explicit.
Remove it for a fresh direct setup or set `EPIMELIOS_MODE=direct`.

The worker uses your UID and creates `.epimelios-reviews` in the project
with mode `0700`. If the directory exists, it must be private and owned by
you. Set `EPIMELIOS_CWD` to pin the project or `HERDR_KANBAN_DIR` to use an
existing exchange directory inside it.

Keep the exchange directory out of version control. Use the same private
`XDG_RUNTIME_DIR` for `take` and `release`. If you previously set
`EPIMELIOS_KANBAN_MODE`, it overrides `EPIMELIOS_MODE` for the worker and
`doctor --kanban` only. Unset it to use the same mode for both workflows.

### Bridge mode

[Set up the bridge](../../../docs/setup.md#separate-accounts) first. The
worker runs as the Hermes user. Set `HERDR_KANBAN_DIR` to an absolute
directory inside the project. The worker reads the owner UID from the bridge
configuration. If the client has no UID configured, set `HERDR_AGENT_UID`.

Both accounts need to traverse the parent directories and read and write new
files in the exchange. A shared directory alone isn't enough: a restrictive
umask can leave the task subdirectory unwritable. For example, on a filesystem
with POSIX ACLs, as the owner in the project directory, create a **new**
exchange directory for the owner and the `hermes` account:

```sh
mkdir -m 700 .epimelios-reviews
setfacl -m "u:hermes:rwx,d:u:hermes:rwx,d:u:$(id -un):rwx,d:g::---,d:o::---" .epimelios-reviews
```

In the worker's shell, substitute the actual project path:

```sh
export HERDR_KANBAN_DIR=/home/alex/projects/.epimelios-reviews
```

## Submit a task

Create the board once. Choose one of the three example tasks below.
Run the check before submitting work. It checks the
backend, board and worker settings without claiming tasks. It can't verify
that the other account can write a report.

```sh
hermes kanban boards create herdr
epimelios doctor --kanban
hermes kanban --board herdr create "Review the README" --assignee antigravity --workspace scratch
hermes kanban --board herdr create "Review the tests" --assignee codex --workspace scratch
hermes kanban --board herdr create "Review the docs" --assignee opencode --workspace scratch
epimelios kanban --watch
```

One worker handles all configured agents in board priority order. On a bridge, each agent
must be [enabled explicitly](../../../docs/setup.md#separate-accounts). If an executable is
missing or the bridge disallows an agent, its cards stay `ready` while the
worker checks the next card. It never substitutes another agent. The doctor
reports each agent separately and succeeds if at least one is available.

Without `--watch`, the worker handles at most one card and exits. With it,
the worker processes one at a time and polls every five seconds when idle.
Open the task in `review` to read `result.md`.

## Takeover and recovery

As the owner, use `epimelios browse` or run `epimelios take <NAME>` with
the name in `task-<card-id>/session`.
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

## Run a review from Python

You can call `execute()` without Hermes. Set `HERDR_KANBAN_DIR` and
`HERDR_AGENT_UID` explicitly for this example. Install epimelios with Python 3.11+
and pass an unused absolute path under the exchange directory and the UID of
the account running the agent. Specify the agent explicitly. For direct access, pass `mode="direct"` to
`execute()`; only the Kanban worker reads `EPIMELIOS_KANBAN_MODE`.

```python
import os
from pathlib import Path

from epimelios.executor import execute

exchange = Path(os.environ["HERDR_KANBAN_DIR"])
uid = int(os.environ["HERDR_AGENT_UID"])

result = execute(
    "Review the README.", agent="codex", directory=exchange / "review-1", agent_uid=uid
)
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
