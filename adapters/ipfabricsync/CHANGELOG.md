# Changelog of the `ipfabricsync` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `ipfabricsync/v<version>`.

<!-- towncrier release notes start -->

## [ipfabricsync - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/ipfabricsync/v1.0.1) - 2026-12-16

### Removed

- The adapter no longer reads `IPF_URL` or `IPF_TOKEN` from the environment when it runs outside a registered sync. Declare `base_url` and `auth` in the settings. The adapter also sets TLS verification and the snapshot in every run, so the `IPF_*` variables and the `.env` file that the IP Fabric library reads no longer change them.

### Changed

- The IP Fabric module left the Sync package, so this project is the only source of the IP Fabric adapter. The adapter still imports `utils` of `infrahub_sync.adapters`, which stays in the Sync package. The IP Fabric cases of the filter-role and registered-credential tests of the Sync repository are now tests of this project, against the installed `ipfabric` instead of a stub. The call that builds `IPFClient` is typed, so the type check of this project no longer ignores `invalid-argument-type` for the adapter module.

### Fixed

- The error raised when the URL or the token is missing names the settings of the sync configuration, not the old "registered package settings".
