# Changelog of the `slurpitsync` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `slurpitsync/v<version>`.

<!-- towncrier release notes start -->

## [slurpitsync - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/slurpitsync/v1.0.1) - 2026-12-16

### Changed

- The Slurp'it module left the Sync package, so this project is the only source of the Slurp'it adapter. The adapter still imports `utils` of `infrahub_sync.adapters`, which stays in the Sync package. The Slurp'it cases of the reference-conversion, filter-role and registered-credential tests of the Sync repository are now tests of this project, against the installed `slurpit-sdk` instead of a stub. The test of the lowest `slurpit-sdk` version reads the requirement of this project, because the root `pyproject.toml` no longer has a `slurpit` extra.
