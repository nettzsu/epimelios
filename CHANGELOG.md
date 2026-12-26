# Changelog

## Unreleased

### Added

- `epimelios serve` listens on a Unix socket without systemd socket activation.
- Optional TOML configuration in `/etc/epimelios/config.toml` or at the path
  specified by `EPIMELIOS_CONFIG`. Environment variables take precedence.

### Changed

- Clients can connect with just `EPIMELIOS_SOCKET`. The bridge now looks up
  `hc` and `agy` on `PATH` unless `EPIMELIOS_HC` and `EPIMELIOS_AGY` are set.

## [0.1.0] - 2026-12-26

### Added

- Initial release.
