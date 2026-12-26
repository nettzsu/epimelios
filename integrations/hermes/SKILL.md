---
name: epimelios
description: Use when delegating to Antigravity through epimelios.
---

Run `epimelios` on the host with the bridge installed. If the socket is
unavailable, report the error rather than switching to direct `hc` access.

## Delegate a task

1. Run `epimelios start` and keep the returned session name. Reuse an existing
   session only if the user identifies it. `epimelios ls` lists managed sessions.
2. Run `epimelios status <NAME>`. Record `turn`. Send only when `manual` is
   false, `status.app` is `antigravity` and `status.state` is `idle`.
3. Run `epimelios send <NAME> <TEXT>`. Pass one quoted line of plain text
   with the task, working directory and acceptance criteria. Do not send
   secrets, shell escapes or slash commands.
4. `send` returns before the reply. Check status again for a new turn and
   completion. If a send times out, check the session before retrying.
   If blocked on approval, ask the owner to intervene.
5. Use `epimelios read <NAME>` to inspect the last 40 terminal lines. Check
   the actual result before reporting success. `done` permits reading,
   not another send.

## Hand control back

The owner can run `epimelios take <NAME>` from their own shell. While `manual`
is true, leave the session alone. Detaching does not return control; wait
for the owner to run `epimelios release <NAME>` and recheck status.

Stop only sessions you started for this task, unless the user asks to keep
one open or has taken control. Run `epimelios stop <NAME>` and confirm the
name is absent from `epimelios ls`.
