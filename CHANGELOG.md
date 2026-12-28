# Changelog

## Unreleased

### Added

- Run Antigravity tasks from Python through the bridge or directly as the
  Herdr owner. Manual takeover pauses execution until release or timeout.
- Run `epimelios kanban` for one card or add `--watch` for continuous
  processing. The worker includes requested changes on resubmission and
  verifies reports before cleanup.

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
