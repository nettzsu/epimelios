# hermes-kanban-herdr

Route `ready` cards assigned to `antigravity` on the `herdr` board to an
interactive Antigravity session through [epimelios](https://github.com/nettzsu/epimelios).
The worker attaches `result.md` and requests human review. It never approves its own work.

The executor is a Python module, not a dispatcher. It needs Python 3.11+ and
the `epimelios` package, but no Hermes installation. Pass an unused absolute
path under a shared directory and the UID of the account running Antigravity:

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

## Hermes worker

The wheel and Nix package include the worker. Hermes is optional for all other
commands. Run `epimelios kanban --help` to check your installation. No gateway
plugin, checkout or patched Hermes build is needed to run it.

If Hermes and epimelios share a Python environment, no interpreter setting is
needed. Otherwise set `EPIMELIOS_HERMES_PYTHON` to the absolute path of the
Python executable **inside the Hermes environment**, not the `hermes` command.
For example, with a Hermes virtualenv at `$HOME/.hermes/hermes-agent/venv`:

```sh
export EPIMELIOS_HERMES_PYTHON="$HOME/.hermes/hermes-agent/venv/bin/python"
"$EPIMELIOS_HERMES_PYTHON" -I -c 'from hermes_cli import kanban_db'
```

The worker uses isolated Python (`-I`), not `PYTHONPATH`. Pick an interpreter
without a conflicting epimelios installation. On Nix, use the Python environment
containing the Hermes package, not the bare interpreter.

Tested with upstream `666a61ed`. The worker calls internal Hermes Python APIs,
so rerun the integration tests before upgrading. Keep the same `HERMES_HOME`
as the board. Start with a disposable home and trusted cards only. Read-only
review is a prompt instruction, not a filesystem restriction.

Reserve `antigravity` and `human` as **non-profile** names on every dispatcher
sharing this board. Stock Hermes skips missing profiles. The worker refuses to
start if either name resolves to a local profile. Only `ready` cards assigned
to `antigravity` on `herdr` are eligible. Use managed scratch workspaces;
other workspace types are blocked. The agent receives the title, body and, on
resubmission, the latest requested changes. It does not get the rest of the
board or the profile's activity history.

Set `HERDR_AGENT_UID` to the numeric UID running Antigravity. Create a private
exchange directory inside the Antigravity working directory and set
`HERDR_KANBAN_DIR` to its absolute path. Choose one mode:

- **Bridge** (default): run `epimelios serve` as the owner. Give the worker
  access to the configured socket (`EPIMELIOS_SOCKET` to override). Both accounts
  need access to the exchange, including inherited permissions on new files.
- **Direct**: run Hermes as the Herdr owner with `hc` and `agy` available.
  Set `EPIMELIOS_KANBAN_MODE=direct`, `EPIMELIOS_UID=$(id -u)` and
  `HERDR_AGENT_UID=$(id -u)`. Set `EPIMELIOS_CWD` to the absolute working
  directory. Use the same configuration and private `XDG_RUNTIME_DIR` for
  `take` and `release`. No socket or server is needed. Takeover coordinates
  access but cannot isolate processes running as the same user.

Export the settings above. Create the board once,
then submit a card and start the worker:

```sh
hermes kanban boards create herdr
hermes kanban --board herdr create "Review the README" --assignee antigravity --workspace scratch
epimelios kanban --watch
```

Without `--watch`, the worker handles at most one card and exits. With it,
the worker processes one at a time and polls every five seconds when idle.
Keep the normal Hermes dispatcher for dependencies and stale claim recovery.
Inspect the `result.md` attachment on the `review` card assigned to `human`.

Antigravity runs in the configured working directory, not the Kanban
workspace. The adapter never
falls back to direct mode. Standalone callers pass `mode="direct"` to
`execute()` instead of setting `EPIMELIOS_KANBAN_MODE`.

### Takeover and recovery

Use `epimelios take` with the name in `task-<card-id>/session`. Detaching
alone does not release the session. While you have control, the card stays
`running` and the worker renews the claim. Use `epimelios release` to resume.
The worker waits for the original turn, never resends the prompt, and stops
for inspection if the turn counter jumps. The five-minute execution budget
excludes up to 15 minutes of manual control per attempt. An agent stuck in
`blocked` gets up to two minutes for intervention within the execution budget.
A paused card occupies this worker, not other Hermes workers.

The worker checks the backend before claiming a card. An unavailable backend
leaves queued work untouched. A one-shot run exits 1 on failure. `--watch`
waits 30 seconds after a failed attempt or availability check before checking
the queue again. Only busy reads are retried, never a launch or prompt.

On an interruption, inspect the card and `task-<card-id>/` in the exchange.
If `session` is empty, check `epimelios ls` and the worker logs: a lost start
reply does not prove that no session started. Resolve any live session and
move the attempt aside before unblocking. A rejected review is blocked only
if the worker still owns the run. If Hermes accepted the review but the new
attachment cannot be verified byte-for-byte, the worker keeps the exchange
and warns on the card. Check the original report before approval.

## Tests

From the repository root, run `uv run --locked pytest tests` for the core.
Using the same Python environment as the worker, run:

```sh
PYTHONPATH="src:.:${PYTHONPATH:-}" python -m unittest discover -s integrations/hermes/tests
```

The integration suite uses a disposable Hermes home and no live agent.
