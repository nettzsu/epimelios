# Changelog

## Unreleased

## [1.1.0] - 2027-01-02

### Added

- Configure bridge access with `services.epimelios.agents` and run the Kanban
  worker at boot with `services.epimelios.kanban.enable` on NixOS.
- The worker creates the `herdr` board on first run, finds standard Hermes
  installs and uses the project's `.epimelios-reviews` directory by default.

### Breaking changes

- Removed the `setup` and `uninstall` aliases. Use `epimelios bridge install`
  and `epimelios bridge uninstall` instead.
- Removed `--legacy`. Both commands now refuse to modify existing bridge
  files without `install.json`.

## [1.0.0] - 2027-01-02

### Breaking changes

- `start` requires `agy`, `codex` or `opencode`. `doctor` checks connectivity
  unless you name an agent. Kanban still uses `antigravity`, not `agy`.
- `bridge install` requires `--agents` instead of individual flags. For example,
  `--agents agy,codex` enables only Antigravity and Codex. On NixOS, set
  `programs.agy` explicitly in the bridge configuration to keep Antigravity enabled.

### Added

- Use `epimelios browse` to find, take and release sessions without typing names.
- Run OpenCode interactively or assign Kanban cards to `opencode`. Bridge
  owners must explicitly enable it. OpenCode runs with its normal permissions.

### Fixed

- Reject attempts to take a finished session before marking it manual.
- Refuse a partial bridge installation without an installation record.

## [0.5.0] - 2027-01-02

### Added

- Start interactive Codex CLI sessions with `epimelios start codex`.
  Bridge owners must explicitly enable Codex.
- One Kanban worker handles both `codex` and `antigravity` cards. It leaves
  unavailable agents’ tasks in the queue without reassigning them.

### Changed

- Use `epimelios bridge install` and `epimelios bridge uninstall` instead of
  `epimelios setup` and `epimelios uninstall`. The old commands still work
  but print a deprecation warning.
- CLI help lists commands before options and shows that `doctor` accepts
  either an agent name or `--kanban`, not both.

## [0.4.1] - 2027-01-01

### Added

- Remove a systemd bridge with `epimelios uninstall`. Preview changes with
  `--dry-run`. New installs record the changes made by `setup` so removal
  preserves existing group membership and lingering.

## [0.4.0] - 2026-12-29

### Added

- Run interactive sessions and Kanban reviews without a bridge when Hermes
  runs as the Herdr owner. Direct mode uses your UID and current directory.
- The Kanban worker creates a private `.epimelios-reviews` directory in direct
  mode. With the bridge, it can read the owner UID from the shared configuration.
- Run `epimelios setup --client hermes` as the Herdr owner to set up the
  [systemd service](src/epimelios/epimelios@.service). Use `--dry-run` to
  preview the changes. See the [setup guide](docs/setup.md).
- Check the connection with `epimelios doctor`. Add `--kanban` to check the
  worker settings and board without claiming a task.

### Changed

- `epimelios ls` now uses the configured mode even for the owner. Fresh
  installs default to direct mode. If your bridge client relied on the socket
  alone, set `EPIMELIOS_MODE=bridge` before upgrading so it stays on the
  bridge even when the runtime directory is missing.
- `EPIMELIOS_KANBAN_MODE` still overrides the shared mode for Kanban.

## [0.3.1] - 2026-12-28

### Changed

- The Kanban worker now leaves reviewer selection to Hermes. New tasks stay
  assigned to `antigravity` when they first move to `review`.

## [0.3.0] - 2026-12-28

### Added

- `epimelios kanban` processes one ready task assigned to `antigravity` on
  the `herdr` board. Add `--watch` to keep checking for tasks. The worker
  attaches a Markdown report to the task. If you request changes and
  resubmit the task, Antigravity gets your feedback with the next prompt.
- The worker pauses on `epimelios take`, keeps the card claimed for up to
  15 minutes and resumes on `epimelios release` without resending the prompt.
- Run reviews from Python with `epimelios.executor.execute`. Both the worker
  and the Python API support the bridge or direct access as the Herdr owner.

## [0.2.1] - 2026-12-27

### Fixed

- A failed `hc attach` no longer releases a newer takeover. Once `hc` starts,
  use `epimelios release` to hand control back, even if the connection drops.
- Bridge requests now share one timeout across all `hc` calls. Interrupted
  replies tell you to check the session before retrying. Timeout errors no
  longer include prompt text.
- The default socket is now `/run/epimelios/bridge.sock`, matching the setup
  guide and NixOS module. Explicit socket paths still take precedence.

## [0.2.0] - 2026-12-27

### Added

- `epimelios serve` listens on a Unix socket without systemd socket activation.
- Optional TOML configuration in `/etc/epimelios/config.toml` or at the path
  specified by `EPIMELIOS_CONFIG`. Environment variables take precedence.

### Changed

- NixOS now runs `epimelios.service` instead of `epimelios.socket`. Restart
  Hermes after switching to pick up the new `epimelios` group. The socket
  moved to `/run/epimelios/bridge.sock`.
- Clients can connect with just `EPIMELIOS_SOCKET`. The bridge now looks up
  `hc` and `agy` on `PATH` unless `EPIMELIOS_HC` and `EPIMELIOS_AGY` are set.

### Removed

- Removed the internal `--serve` handler for socket activation. Run
  `epimelios serve` as a foreground process instead.

## [0.1.0] - 2026-12-26

### Added

- Initial release.