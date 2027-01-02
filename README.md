<p align="center">
  <img width="256" alt="logo" src="assets/talaria.png" />
</p>

<h1 align="center">epimelios</h1>

<p align="center">
  <a href="https://github.com/nettzsu/epimelios/actions/workflows/ci.yml"><img
    alt="CI"
    src="https://img.shields.io/github/actions/workflow/status/nettzsu/epimelios/ci.yml?style=flat-square&amp;labelColor=000&amp;color=fff&amp;label=ci"
  /></a>
  <a href="https://pypi.org/project/epimelios/"><img
    alt="PyPI"
    src="https://img.shields.io/pypi/v/epimelios?style=flat-square&amp;label=PyPI&amp;labelColor=000&amp;color=fff"
  /></a>
  <a href="LICENSE"><img
    alt="License: Apache-2.0"
    src="https://img.shields.io/badge/license-Apache--2.0-fff?style=flat-square&amp;labelColor=000"
  /></a>
  <a href="https://x.com/mlxviikuznetsov"><img
    alt="@mlxviikuznetsov on X"
    src="https://img.shields.io/badge/%40mlxviikuznetsov-000?style=flat-square&amp;logo=x&amp;logoColor=fff&amp;labelColor=000"
  /></a>
</p>

**epimelios** manages sessions with external coding agents in
[herdr-core](https://herdr.dev/core/) for [Hermes Agent](https://github.com/NousResearch/hermes-agent).
You can delegate work interactively, run automated reviews through Hermes
Kanban, and take over a live session without restarting the agent.

Interactive sessions support Antigravity, [Codex CLI](https://developers.openai.com/codex/cli/), and OpenCode.
If Hermes runs under a separate account,
the bridge limits its access to sessions managed by epimelios.

## Setup

Follow the [setup guide](docs/setup.md). Use direct mode if Hermes runs
under your account, or the bridge if it runs under a separate account.
Check the connection with `epimelios doctor`, `epimelios doctor codex`
or `epimelios doctor opencode`.

## Usage

### Interactive sessions

Ask Hermes:

> Start Antigravity with epimelios and ask it to review the README.
> Don't change any files. Leave the session open and tell me its name.

Ask for Codex or OpenCode instead to use `epimelios start codex` or
`epimelios start opencode`. Without an agent name, `epimelios start`
launches Antigravity.

Run `epimelios browse` as the owner on the same host. Select a session
with the arrows or `/` to search, then press Enter to take over.
`Ctrl+\` returns to the list without handing control back. Press `r`
then `y` to release the session, or `q` to quit and keep control.

While you have control, epimelios blocks reads, prompts and stops.
If you already know the name, [take and release](docs/cli.md) work directly.

### Kanban

The [Hermes Kanban worker](integrations/hermes/kanban/README.md) picks up
`ready` tasks on the `herdr` board, attaches `result.md` and moves the task
to `review`. Run `epimelios kanban --watch` once. Each task’s assignee
(`antigravity`, `codex` or `opencode`) selects the agent.
