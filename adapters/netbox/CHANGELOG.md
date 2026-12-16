# Changelog of the `netbox` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `netbox/v<version>`.

<!-- towncrier release notes start -->

## [netbox - v1.1.0](https://github.com/opsmill/infrahub-sync-adapters/tree/netbox/v1.1.0) - 2026-12-16

### Removed

- The adapter no longer reads `NETBOX_ADDRESS`, `NETBOX_URL` or `NETBOX_TOKEN` from the environment when it runs outside a registered sync. Declare `url` and `token` in the settings.

### Added

- The NetBox adapter class has the class method `read_destination_schema`, which reads the NetBox schema from the OpenAPI document of NetBox (`<url>/api/schema/?format=json`) with the token of the destination's stored credential, through the reader of the `djangorestapi` adapter. A mapping names its endpoint as the source does (`dcim.sites`, `dcim.device_types`). The declaration still states the role `source` only, so Sync does not call this method yet: the write to NetBox is not written, and Sync accepts `destination_schema_read` only with the role `destination`.

### Changed

- The NetBox adapter now depends on the `djangorestapi` adapter of this repository, which depends on `genericrestapi`. Its lock records both as `directory` sources, so installing this version needs a Sync version that accepts a dependency on another adapter of this repository. No Sync release accepts it yet: an earlier Sync version refuses the install with `adapter-source-local-path`, and a team on such a version keeps NetBox 1.0.x, which reads NetBox as a source in the same way.
- The NetBox adapter now installs `pynetbox` as a dependency. Sync no longer provides it, because the NetBox module left the Sync package. The tests of the NetBox adapter that the Sync repository held, and the NetBox cases of its shared static-value and reference tests, are now tests of this project.

### Housekeeping

- Depends on `djangorestapi` 1.0.1.
- Depends on `genericrestapi` 1.1.0.
