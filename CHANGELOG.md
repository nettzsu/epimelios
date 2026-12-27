# Changelog

## Unreleased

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
