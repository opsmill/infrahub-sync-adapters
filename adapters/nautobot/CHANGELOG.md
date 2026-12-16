# Changelog of the `nautobot` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `nautobot/v<version>`.

<!-- towncrier release notes start -->

## [nautobot - v1.1.0](https://github.com/opsmill/infrahub-sync-adapters/tree/nautobot/v1.1.0) - 2026-12-16

### Removed

- The adapter no longer reads `NAUTOBOT_ADDRESS`, `NAUTOBOT_URL` or `NAUTOBOT_TOKEN` from the environment when it runs outside a registered sync. Declare `url` and `token` in the settings.

### Added

- The Nautobot adapter class has the class method `read_destination_schema`, which reads the Nautobot schema from the OpenAPI document of Nautobot (`<url>/api/swagger.json`) with the token of the destination's stored credential, through the reader of the `djangorestapi` adapter. A mapping names its endpoint as the source does (`dcim.locations`). The declaration still states the role `source` only, so Sync does not call this method yet: the write to Nautobot is not written, and Sync accepts `destination_schema_read` only with the role `destination`. The tests read the document of Nautobot 3.3.0, recorded from a local instance.

### Changed

- The Nautobot adapter now depends on the `djangorestapi` adapter of this repository, which depends on `genericrestapi`. Its lock records both as `directory` sources, so installing this version needs a Sync version that accepts a dependency on another adapter of this repository. No Sync release accepts it yet: an earlier Sync version refuses the install with `adapter-source-local-path`, and a team on such a version keeps Nautobot 1.0.x, which reads Nautobot as a source in the same way.
- The Nautobot adapter now installs `pynautobot` as a dependency. Sync no longer provides it, because the Nautobot module left the Sync package. The tests of the Nautobot adapter that the Sync repository held, the Nautobot cases of its shared static-value and reference tests, and the client-settings case of its compose credential test are now tests of this project.

### Housekeeping

- Depends on `djangorestapi` 1.0.1.
- Depends on `genericrestapi` 1.1.0.
