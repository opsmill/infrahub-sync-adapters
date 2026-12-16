# Changelog of the `peeringmanager` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `peeringmanager/v<version>`.

<!-- towncrier release notes start -->

## [peeringmanager - v1.2.1](https://github.com/opsmill/infrahub-sync-adapters/tree/peeringmanager/v1.2.1) - 2026-12-16

### Removed

- The adapter no longer reads `PEERING_MANAGER_*` variables from the environment when it runs outside a registered sync. Declare `url`, `token`, `username` and `password` in the settings.

### Added

- Peering Manager is a destination: a team can plan a sync into Peering Manager, apply the saved plan, run `verify` and resume an interrupted apply. The adapter reads the destination schema from the OpenAPI document of Peering Manager (`api/schema/?format=json`) and writes creates and updates through the REST API; a planned delete is not applied. A create that a resume sends again updates the node that the first attempt created, so no node is created twice. The declaration states the roles `source` and `destination`, the write operations `create` and `update`, and `destination_schema_read`, which needs a Sync version with spec 036. `examples/infrahub_to_peering-manager/config.yml` is a working example for Peering Manager 1.11.
  An empty text that Peering Manager answers (`""`) is read as no value, and no value is written as an empty text where Peering Manager does not accept `null`, so a second plan with no source change holds no operation and `verify` reports `matches`.

### Changed

- The Peering Manager adapter now depends on the `genericrestapi` adapter of this repository instead of carrying a copy of its code. Installing this version needs a Sync version that accepts a dependency on another adapter of this repository.
- The Peering Manager adapter subclasses the `djangorestapi` adapter of this repository, which subclasses `genericrestapi`. Its lock records both as `directory` sources, so installing this version needs a Sync version that accepts a dependency on another adapter of this repository.
- The Peering Manager module left the Sync package, so this project is the only source of the Peering Manager adapter. The adapter subclasses the classes of the `genericrestapi` adapter of this repository (`infrahub_sync_genericrestapi.adapter`). The Peering Manager cases of the registered-credential tests of the Sync repository are now tests of this project, which has a `tests` directory for the first time.

### Fixed

- Peering Manager as a source reads every page of each list. Before, it read only the first page and left the other nodes out. Each next page is requested from the configured address, so a Peering Manager behind a proxy that writes another address in `next` still works, and the token is never sent to another host. Many-peer fields that Peering Manager 1.11 answers as lists of ids, such as `communities`, are read too.
- The adapter works with Sync versions from before and after Sync renamed `ConfigurationPackage` to `SyncConfiguration` and `parse_configuration_package` to `parse_sync_configuration`, because it depends on `djangorestapi` 1.0.1, which accepts both names.

### Housekeeping

- Depends on `djangorestapi` 1.0.1.
- Depends on `genericrestapi` 1.1.0.
