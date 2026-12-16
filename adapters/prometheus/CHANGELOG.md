# Changelog of the `prometheus` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `prometheus/v<version>`.

<!-- towncrier release notes start -->

## [prometheus - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/prometheus/v1.0.1) - 2026-12-16

### Removed

- The adapter no longer reads `PROM_URL`, `PROM_ADDRESS`, `PROM_USERNAME`, `PROM_PASSWORD` or `PROM_TOKEN` from the environment when it runs outside a registered sync. Declare `url` and the credentials in the settings.

### Changed

- The Prometheus module left the Sync package, so this project is the only source of the Prometheus adapter. Sync still provides `prometheus-client`, because Prefect requires it. The Prometheus cases of the filter-role test and of the registered-credential test of the Sync repository are now tests of this project, in its first `tests/` directory.
