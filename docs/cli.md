# CLI reference

## Machine-Readable Commands
- `epimelios start [<AGENT>]`: start a managed session (`antigravity` by default, `codex` or `opencode`) and print its session name on stdout.
- `epimelios ls`: print managed session names, one per line.
- `epimelios status <NAME>`: print a JSON object with stable top-level keys `state`, `status` (`null` while `manual` is `true`), `manual` (boolean), and `turn`.

## Owner Control & Handoff
- `epimelios take <NAME>` (owner only): mark the session manual and attach; detaching (`Ctrl+\`) or attach exit keeps manual control, blocking `read`, `send`, and `stop`.
- `epimelios release <NAME>` (owner only): clear manual control and return the session to automation.
- `epimelios browse` (owner only): interactive session browser with keys:
  - `Up`/`Down` or `j`/`k`: move selection
  - `/`: filter sessions
  - `Enter`: take or reattach
  - `Ctrl+\`: detach (keeps manual control)
  - `r` then `y`: release manual control
  - `Ctrl+R`: refresh now (the list refreshes automatically every 3 seconds)
  - `q`: quit (keeps manual control)

## Bridge Ownership & Exit Codes
- Owner only: `serve`, `take`, `release`, `browse`, `bridge install`, and `bridge uninstall` require the session owner account (`bridge install`/`uninstall` refuse root/sudo).
- Bridge mode serves managed sessions as the owner over the Unix socket to the configured client and never falls back to direct mode on error.
- Exit codes: `0` success, `1` operational/check error, `2` invalid CLI arguments (`130` when `kanban` is interrupted).

## Implementation details
- Excluded from stability guarantees: bridge socket protocol, human-readable presentation (help, error, `doctor`, and `browse` formatting), and `hc`-defined fields (including nested `status` fields).
