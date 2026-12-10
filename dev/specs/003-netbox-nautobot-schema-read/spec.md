# Feature Specification: the NetBox and Nautobot schema read, without the write

**Feature Branch**: `003-netbox-nautobot-schema-read` (from `main` at `ae2d9df`)

**Created**: 2026-12-10

**Status**: Implemented, not pushed

**Input**: the request of the product owner, as the lead quoted it: "for nautobot and netbox we can prepare the work to
have the schema reading but do not need to finish all the writing block. we have a local netbox instance ... you can
surely test the schema check on it as it will not break anything". The product owner also asked to consider
`pynetbox.Api.openapi()` and `pynautobot.Api.openapi()` instead of fetching the document with an HTTP client of the
adapter.

## Summary

A team that later syncs data into NetBox or Nautobot needs Sync to check each plan against the NetBox or Nautobot
schema. Sync gets that schema from the class method `read_destination_schema(package, branch)` of the destination
adapter (spec 036 of `opsmill/infrahub-sync`). This specification gives that method to the NetBox and Nautobot adapter
classes, with the OpenAPI reader of the `djangorestapi` adapter, which Peering Manager already uses (spec 002).

The write to NetBox and Nautobot is not part of this work, and neither adapter becomes a destination. The product
owner decided on 2026-12-10 that this work adds the code only: both declarations stay as they are, with the role
`source` only, no `destination_schema_read` and no write operations. Sync does not call the method until a later
specification declares the role `destination` with its write operations, for two reasons (Sync `feature/v3-develop`
at `a7a72d03e`):

- Sync accepts `destination_schema_read: true` only with the role `destination`
  (`infrahub_sync/adapter_files/declaration.py:410-422`), and calls the method only through a declaration that states
  it (`registered_destination_schema_read`, `infrahub_sync/runtime_schema/worker.py:286`).
- The role `destination` without write operations would make every configuration with that destination fail
  validation: Sync always requests `update`, and `create` unless `SKIP_UNMATCHED_SRC` is set, and reports the
  operations that the adapter does not declare (`infrahub_sync/configuration/schema_validation.py:443-455`).

Until then, the method is tested directly, and it was run against a local NetBox by calling the class method
(`quickstart-results.md`).

Not decided here: when NetBox and Nautobot become destinations, and how Sync should model a NetBox decimal number
(see "Open points" in `plan.md`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The NetBox schema is read from NetBox (Priority: P1)

A developer who later adds the write to NetBox calls `NetboxAdapter.read_destination_schema` with a configuration whose
destination is NetBox, and gets a schema snapshot that Sync accepts.

**Acceptance Scenarios**:

1. **Given** a configuration whose destination block holds the NetBox address and a stored credential, **When** the
   method runs, **Then** it sends one GET of `<url>/api/schema/?format=json` with `Authorization: Token <token>`, and
   returns one kind for each mapping entry whose endpoint NetBox has.
2. **Given** a mapping entry written as the source writes it (`dcim.sites`, `dcim.device_types`), **When** the method
   runs, **Then** it finds the endpoint as pynetbox does (`/api/dcim/sites/`, `/api/dcim/device-types/`).
3. **Given** the snapshot of a configuration written for NetBox as a destination, **When** Sync normalizes it and
   builds the runtime models, **Then** Sync builds one model for each mapping entry.

### User Story 2 - The Nautobot schema is read from Nautobot (Priority: P1)

The same as User Story 1, for Nautobot: one GET of `<url>/api/swagger.json`, and a mapping such as `dcim.locations`.

### User Story 3 - A failed read gives the reasons of the djangorestapi reader (Priority: P1)

**Acceptance Scenarios**:

1. **Given** NetBox or Nautobot answers 401, 403 or another error, or cannot be reached, or does not answer in time,
   **When** the method runs, **Then** it raises `DestinationSchemaReadError` with the reason `unauthorized`,
   `forbidden`, `unreachable` or `timeout`, and a message without the token or the address.
2. **Given** a stored credential whose token Sync did not give to the read, or no `url` in the destination block,
   **When** the method runs, **Then** it raises the reason `credentials` or `unconfigured` before any request.

### Edge Cases

- An address in the worker's environment (`NETBOX_ADDRESS`, `NAUTOBOT_URL`) is never used by the read: the token of a
  stored credential is never sent to an address that the configuration does not name.
- A NetBox decimal number (`position` of a device) is read with the kind `Float`, which Sync does not model.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `NetboxAdapter` and `NautobotAdapter` have the class method `read_destination_schema(package, branch)`
  of `OpenApiSchemaReadMixin` (`djangorestapi`), with its address, credential and error rules unchanged.
- **FR-002**: Before the read, each mapping is written as the path that the adapter's client library builds: the
  segments between dots become path segments, and `_` becomes `-`.
- **FR-003**: NetBox reads `api/schema/?format=json`; Nautobot reads `api/swagger.json`.
- **FR-004**: The declarations keep the role `source` only, without `destination_schema_read` and without write
  operations.
- **FR-005**: Both adapters depend on `djangorestapi` through a `directory` source in their lock, and take the version
  1.1.0, with changelog fragments.
- **FR-006**: The tests read recorded or written documents only, never a live system.

## Success Criteria *(mandatory)*

- **SC-001**: The tests of `djangorestapi`, `genericrestapi`, `peeringmanager`, `webex`, `netbox` and `nautobot` pass,
  and `ruff` and `ty` pass in `netbox` and `nautobot`.
- **SC-002**: Against a local NetBox, the method reads one kind for each endpoint of the NetBox example
  (`quickstart-results.md`).

## Assumptions

- NetBox and Nautobot 1.1.0 can be installed only by a Sync version that accepts a `directory` source in a lock
  (spec 001, FR-008), because their locks record `djangorestapi` and `genericrestapi`. No Sync release accepts it yet;
  an earlier Sync version refuses the install with `adapter-source-local-path` and keeps 1.0.x, whose source read is the
  same. The product owner accepted this on 2026-12-10, although Sync does not call the new method yet.

- Nautobot answers `/api/swagger.json` with the JSON document and requires a token for it, as the code of Nautobot
  3.3.0 states (`nautobot/core/api/urls.py`; `SERVE_PERMISSIONS` in `nautobot/core/settings.py`). No Nautobot instance
  was read to check it.

## Out of scope

- The write to NetBox and Nautobot, the role `destination` and the write operations.
- A change to `djangorestapi` or to Sync.
