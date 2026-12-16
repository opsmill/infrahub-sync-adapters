# Changelog of the `aci` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `aci/v<version>`.

<!-- towncrier release notes start -->

## [aci - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/aci/v1.0.1) - 2026-12-16

### Removed

- The adapter no longer reads `CISCO_APIC_URL`, `CISCO_APIC_USERNAME`, `CISCO_APIC_PASSWORD` or `CISCO_APIC_VERIFY` from the environment when it runs outside a registered sync. Declare `url`, `username`, `password` and `verify` in the settings.

### Changed

- The ACI module left the Sync package, so this project is the only source of the ACI adapter. The adapter still imports `references` and `utils` of `infrahub_sync.adapters`, which stay in the Sync package. The ACI cases of the filter-role test and of the registered-credential tests of the Sync repository are now tests of this project. The registered case of the TLS verification test reads the declaration of this project, because the Sync package no longer holds an ACI declaration.
