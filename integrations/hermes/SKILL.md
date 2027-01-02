---
name: epimelios
description: Use when delegating to Antigravity, Codex or OpenCode via epimelios.
---

Use `epimelios` in the configured environment. Run `epimelios doctor`
(`epimelios doctor codex` for Codex, `epimelios doctor opencode` for OpenCode)
to check connectivity. If the bridge is unavailable, report the error. Never
switch modes or call `hc` to bypass a failed request.

## Delegate a task

1. Run `epimelios start` for Antigravity, `epimelios start codex` for Codex,
   or `epimelios start opencode` for OpenCode.
   Keep the returned name. Only reuse a session the user identifies.
2. Run `epimelios status <NAME>`. Record `turn`. Send only when `manual` is
   false, `status.app` matches the chosen agent (`antigravity`, `codex` or
   `opencode`) and `status.state` is `idle`.
3. Run `epimelios send <NAME> <TEXT>`. Pass one quoted line of plain text
   with the task, working directory and acceptance criteria. Do not send
   secrets, shell escapes or slash commands.
4. `send` returns before the agent replies. Wait for `turn` to advance and
   `status.state` to reach `done` (for OpenCode, `idle` or `done` with
   `turn` incremented by exactly 1). If `send` times out, check whether the
   prompt arrived before retrying. If the agent needs approval, ask the owner.
5. Run `epimelios read <NAME>` to inspect the last 40 terminal lines. Verify
   the result before reporting success. Reading can clear `done`; recheck
   status and wait for `idle` before sending another prompt.

## Hand control back

The owner can run `epimelios take <NAME>` from their own shell. While `manual`
is true, leave the session alone. Detaching does not return control; wait
for the owner to run `epimelios release <NAME>` and recheck status.

Stop only sessions you started for this task, unless the user asks to keep
one open or has taken control. Run `epimelios stop <NAME>` and confirm the
name is absent from `epimelios ls`.
