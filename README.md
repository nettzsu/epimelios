<p align="center">
  <img width="256" alt="logo" src="assets/talaria.png" />
</p>

<h1 align="center">epimelios</h1>

<p align="center">
  <a href="https://github.com/nettzsu/epimelios/actions/workflows/ci.yml"><img
    alt="CI"
    src="https://img.shields.io/github/actions/workflow/status/nettzsu/epimelios/ci.yml?style=flat-square&amp;labelColor=000&amp;color=fff&amp;label=ci"
  /></a>
  <a href="https://github.com/nettzsu/epimelios/releases"><img
    alt="Releases"
    src="https://img.shields.io/github/v/release/nettzsu/epimelios?style=flat-square&amp;labelColor=000&amp;color=fff"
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

Antigravity is currently the only supported agent. It runs under your account
with `--sandbox`. If Hermes runs under a separate account, the bridge limits
its access to sessions managed by epimelios.

## Setup

For interactive sessions, follow the [setup guide](docs/setup.md), then
install the [Hermes skill](integrations/hermes/SKILL.md) in your active profile:

```sh
hermes skills install https://raw.githubusercontent.com/nettzsu/epimelios/main/integrations/hermes/SKILL.md
```

## Usage

### Interactive sessions

Ask Hermes:

> Start Antigravity with epimelios and ask it to review the README.
> Don't change any files. Leave the session open and tell me its name.

Hermes waits for Antigravity to report `idle` before sending the prompt.
It reads the reply once the new turn reaches `done`.

To take over, run this on the same host with the name Hermes gave you:

```sh
epimelios take agy-a1b2c3d4e5f6
```

Taking over doesn't interrupt the current turn. Hermes can't read, prompt or
stop the session, even after you detach with `Ctrl+\`. To hand it back:

```sh
epimelios release agy-a1b2c3d4e5f6
```

When you're done, ask Hermes to stop the session.

### Kanban

The [Hermes Kanban worker](integrations/hermes/kanban/README.md) picks up
`ready` tasks assigned to `antigravity` on the `herdr` board. It attaches
`result.md` to each task and moves it to `review`.

Run `epimelios kanban --watch` alongside Hermes, either through the bridge
or directly as the Herdr owner.
