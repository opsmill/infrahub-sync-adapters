# Changelog of the `djangorestapi` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `djangorestapi/v<version>`.

<!-- towncrier release notes start -->

## [djangorestapi - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/djangorestapi/v1.0.1) - 2026-12-16

### Removed

- The destination schema read no longer takes environment variable names from the `*_env_vars` settings. It reads the address and the credentials from the settings only, as before for a registered sync.

### Added

- The `djangorestapi` adapter is the base of the adapters of tools built on Django REST Framework. It subclasses the `genericrestapi` adapter and adds an HTTP client that writes with POST and PATCH and reads every page of a list, a reader that turns the OpenAPI 3 document of a tool into the destination schema snapshot that Sync checks a plan against, and a destination base that applies a saved plan convergently and reads nodes for `verify`. An empty text in an answer is read as no value, so a second plan with no source change holds no operation. Peering Manager subclasses it. Its declaration states the role `source` only, and its lock records `genericrestapi` as a `directory` source.
  The schema read resolves the address and the credentials as the runtime client does, accepts a CA bundle path in `verify_ssl`, and refuses a stored credential with basic authentication. The names of the Sync destination contract are imported only when a destination method runs, so the adapter loads as a source on a Sync version without that contract. A lookup sends only the filters that the tool declares, and a kind without one is listed once for an apply. A write answer that is not JSON raises an HTTP error with the response, and a failed download of the OpenAPI document during an apply is reported as a failed schema read.

### Fixed

- The adapter works with Sync versions from before and after Sync renamed `ConfigurationPackage` to `SyncConfiguration` and `parse_configuration_package` to `parse_sync_configuration`. The module `infrahub_sync_djangorestapi.sync_configuration` imports the new names and falls back to the old ones, and the destination schema read and the tests take the names from it.

### Housekeeping

- Depends on `genericrestapi` 1.1.0.
