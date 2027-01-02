# CLI reference

## Sessions

`<AGENT>` is `agy`, `codex` or `opencode`. Herdr reports `agy` as
`antigravity` in `status.app`; use `antigravity` as the Kanban assignee too.

- `epimelios doctor [<AGENT>]`: check connectivity and, if named, the agent executable.
- `epimelios doctor --kanban`: check worker settings, the board and available agents.
- `epimelios start <AGENT>`: start a managed session and print its name.
- `epimelios ls`: print managed session names, one per line.
- `epimelios status <NAME>`: print a JSON object with stable top-level keys `state`, `status` (`null` while `manual` is `true`), `manual` (boolean), and `turn`.

- `epimelios send <NAME> <TEXT>`: send one quoted prompt to an idle agent.
- `epimelios read <NAME>`: print the last 40 terminal lines.
- `epimelios stop <NAME>`: stop and remove the session.
- `epimelios kanban [--watch]`: process one ready card or [keep watching](../integrations/hermes/kanban/README.md).

## Owner controls

- `epimelios take <NAME>` (owner only): mark the session manual and attach; detaching (`Ctrl+\`) or attach exit keeps manual control, blocking `read`, `send`, and `stop`.
- `epimelios release <NAME>` (owner only): clear manual control and return the session to automation.
- `epimelios browse` (owner only): interactive session browser with keys:
  - `Up`/`Down` or `j`/`k`: move selection
  - `/`: filter sessions; `Esc` ends the search
  - `Enter`: take or reattach
  - `Ctrl+\`: detach (keeps manual control)
  - `r` then `y`: release manual control
  - `Ctrl+R`: refresh now (the list refreshes automatically every 3 seconds)
  - `q`: quit (keeps manual control)

## Bridge and exit codes

- `epimelios bridge install --client hermes --agents agy,codex,opencode`: install a bridge allowing these three agents. Omit any you do not want to grant.
- `epimelios bridge uninstall`: remove the bridge, not the CLI. Use `--dry-run` to preview either operation.
- Owner only: `serve`, `take`, `release`, `browse`, `bridge install`, and `bridge uninstall` require the session owner account (`bridge install`/`uninstall` refuse root/sudo).
- Bridge mode serves managed sessions as the owner over the Unix socket to the configured client and never falls back to direct mode on error.
- Exit codes: `0` success, `1` operational/check error, `2` invalid CLI arguments (`130` when `kanban` is interrupted).

## Python reviews without Hermes

Run from the project directory with Python 3.11+. The caller owns cleanup
of the result directory. Use a new directory for each attempt.

```python
import os
from pathlib import Path
from epimelios.executor import execute

result = execute(
    "Review the README.", agent="codex", mode="direct",
    directory=Path.cwd() / "review-1", agent_uid=os.getuid(),
)
print(result.report.decode())
```

## Stability

Use the top-level `status` keys for automation. The socket protocol, display
text and nested fields supplied by `hc` may change.
