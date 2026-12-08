# Feature Specification: Peering Manager as a Sync destination, and the destination schema read of NetBox and Nautobot

**Feature Branch**: `002-peeringmanager-destination` (stacked on `001-adapters-workspace`, PR #1)

**Created**: 2026-12-08

**Status**: Draft

**Input**: The section "Adapters spec (stacked on PR #1)" of the approved design
`docs/superpowers/specs/2026-12-08-write-non-infrahub-destinations-design.md` of `opsmill/infrahub-sync` (branch
`036-write-non-infrahub-destinations`), with what the rest of that design says about adapters: decisions 1 to 3, 5,
7, 9 and 13, the goals, non-goals, anti-goals and constraints, "The contract between Sync and a destination
adapter", "Tests" and "Order". The exact contract is in `dev/specs/036-write-non-infrahub-destinations/contracts/`
and `spec.md` of that branch.

## Summary

Sync V3 writes only to Infrahub. The Sync side of this work (spec 036 of `opsmill/infrahub-sync`) defines what a
destination adapter outside the Sync package must offer so that a team can plan, apply, verify and resume a sync into
it. This specification delivers that adapter side in `opsmill/infrahub-sync-adapters`:

- an HTTP client that writes (POST, PATCH) and reads every page of a list;
- a shared reader that turns the OpenAPI 3 document of a Django REST Framework tool into the destination schema
  snapshot that Sync expects;
- a shared destination base for Django REST Framework tools that implements the contract;
- Peering Manager as a destination, with a working example;
- the destination schema read for NetBox and Nautobot, which stay source adapters.

Not decided in this specification: when Sync can load a destination adapter outside its package (spec 031 T281 of
Sync). Until then, the Peering Manager destination is tested with recorded documents only, and the live run waits
for the lead.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A team syncs Infrahub data into Peering Manager with a saved plan (Priority: P1)

A network team keeps its autonomous systems, BGP communities, routing policies, BGP groups and internet exchanges in
Infrahub. It configures a sync with Infrahub as the source and Peering Manager as the destination. It plans the
sync, reviews the saved plan, applies it, runs `verify`, and resumes an apply that was interrupted, as it does when
Infrahub is the destination.

**Why this priority**: This is the reason for the work. The user asked to sync to other tools such as Peering
Manager, as in Sync 2.0, without losing the saved plan.

**Independent Test**: Load the Peering Manager adapter class, give it planned operations and a recorded Peering
Manager API, and check the requests it sends, the node ids it returns, and the nodes it reads back for `verify`.

**Acceptance Scenarios**:

1. **Given** a planned create of an autonomous system that Peering Manager does not hold, **When** the apply runs the
   operation, **Then** the adapter sends one POST with the mapped fields under their Peering Manager names and
   returns the id of the new node as text.
2. **Given** a planned create whose node already exists in Peering Manager with the same identifiers (an apply was
   interrupted after that write), **When** the resumed apply runs the operation again, **Then** the adapter sends a
   PATCH to that node instead of a POST, so no duplicate node is created.
3. **Given** a planned update that carries the destination id recorded at plan time, **When** the apply runs it,
   **Then** the adapter sends one PATCH to that node with the planned fields only.
4. **Given** a planned routing policy that refers to BGP communities by their identifiers, **When** the apply runs
   it, **Then** the adapter resolves each community to its Peering Manager id and sends the ids in the
   relationship field.
5. **Given** a peer identity that matches no node, or more than one node, **When** the apply resolves it, **Then**
   the adapter raises the "peer not found" or the "peer ambiguous" error that Sync defines.
6. **Given** an interrupted run, **When** the team runs `verify`, **Then** the adapter reads the node of each create
   and update without writing, and Sync reports each operation as matching, differing or missing.
7. **Given** a write that Peering Manager refuses, **When** the apply fails, **Then** the adapter raises the HTTP
   error of the `requests` library with its response, so Sync classifies the failure by status code.

---

### User Story 2 - The plan carries type checks from the live Peering Manager schema (Priority: P1)

When a team plans a sync into Peering Manager, Sync reads the destination schema from Peering Manager. The plan
checks the type of each value against it, and the plan fingerprint changes when the part of the Peering Manager
schema that the configuration uses changes.

**Why this priority**: The user rejected a destination without a schema. Without the schema read, Sync refuses the
destination.

**Independent Test**: Call the schema-read method with a configuration and a recorded Peering Manager OpenAPI
document, and check that Sync's own normalization and model building accept the result.

**Acceptance Scenarios**:

1. **Given** the example configuration and the recorded OpenAPI document of Peering Manager 1.11.1, **When** the
   schema is read, **Then** the result has one kind for each mapping entry, named by the mapping's `name`, and Sync
   normalizes it and builds a model for each kind without an error.
2. **Given** a mapped field that Peering Manager computes (read-only), **When** the schema is read, **Then** that
   attribute is marked read-only.
3. **Given** a mapping entry with `identifiers`, **When** the schema is read, **Then** the kind's human-friendly ID
   lists those identifiers in the path form that Sync reads.
4. **Given** the same document and configuration, **When** the schema is read twice, **Then** both results are equal.
5. **Given** a destination block that names a stored credential, **When** the schema is read outside a token given
   by Sync, **Then** the read is refused with the reason `credentials` before any request.
6. **Given** a Peering Manager that does not answer, refuses the token, or returns a document that is not an
   OpenAPI 3 document, **When** the schema is read, **Then** the read fails with Sync's schema-read error and a short
   reason, and the message holds no response text, token or address.

---

### User Story 3 - Peering Manager as a source reads every page (Priority: P2)

A team that syncs from Peering Manager into Infrahub gets every node of each list, not only the first page.

**Why this priority**: The Peering Manager source reads only the first page today and silently leaves out the
rest. The new client fixes it at no extra cost.

**Independent Test**: Give the source a recorded list answered in three pages and check that it returns every
record.

**Acceptance Scenarios**:

1. **Given** a list of 120 nodes answered in pages of 50, **When** the source reads it, **Then** it returns 120
   records.
2. **Given** a page whose `next` address names another host, **When** the source reads it, **Then** the next request
   goes to the configured host with the path and query of `next`, and no request goes to the other host.

---

### User Story 4 - NetBox and Nautobot read their destination schema (Priority: P3)

The NetBox and Nautobot adapters can read their destination schema into the same snapshot shape. This prepares
their write path for a later delivery. They are not declared as destinations, so Sync still refuses them as
destinations.

**Why this priority**: The design asks for it to prepare a later delivery. Nothing uses it in this delivery.

**Independent Test**: Call the schema-read method of each adapter with a recorded OpenAPI document and check that
Sync normalizes the result.

**Acceptance Scenarios**:

1. **Given** the OpenAPI document published with NetBox 4.7.6 and a configuration that maps sites and prefixes,
   **When** the NetBox schema is read, **Then** Sync normalizes the result.
2. **Given** a small document in the shape that Nautobot serves, **When** the Nautobot schema is read, **Then** Sync
   normalizes the result.
3. **Given** the NetBox and Nautobot declarations, **When** they are read, **Then** they keep the role `source` only
   and do not state `destination_schema_read`.

---

### User Story 5 - The lead runs the example against the live systems (Priority: P3)

The lead follows a written quickstart: plan, apply, `verify`, an interrupted apply and its resume against the public
Peering Manager demo, and a read-only schema read against a NetBox instance.

**Why this priority**: The design asks for one live run. It cannot run in this delivery, because Sync does not load
a destination adapter outside its package yet, and because only the lead may write to the demo.

**Independent Test**: The quickstart lists each command and the result to expect.

**Acceptance Scenarios**:

1. **Given** a Sync version that loads destination adapters, **When** the lead follows the quickstart, **Then** each
   step states the command to run and the result to expect.

### Edge Cases

- A mapping field whose `mapping` crosses a nested object, such as `status.value`: the value is read at that path
  and written to the first segment, `status`.
- A many-peer field that Peering Manager returns as a list of integer ids instead of nested objects.
- An enum that allows the empty text and `null`: the choices keep the text values, and `null` makes the attribute
  optional.
- An integer enum, such as `address_family`: the attribute is a number.
- A mapping entry whose endpoint the document does not describe: the kind is left out of the snapshot, so Sync
  reports the missing kind with its own finding.
- A mapped field that the document does not describe: the member is left out, so Sync reports the missing field.
- A peer filter that the list endpoint does not accept: the API returns the whole list, so the adapter compares every
  record with the identity before it binds one.
- A 429 answer: the client waits as `Retry-After` says, at most a bounded time, and retries a bounded number of
  times.
- A planned delete: the adapter refuses it without a request, as the Infrahub adapter does.
- A `next` page address on another host or scheme, as a tool behind a proxy writes it: the request goes to the
  configured host with the path and query of `next`.
- A `next` address that repeats an earlier one: the read stops with an error instead of looping.
- An answer that is not JSON: refused with a fixed message.

## Requirements *(mandatory)*

### Functional Requirements

#### HTTP client

- **FR-001**: The repository MUST hold an HTTP client that sends GET, POST and PATCH requests with JSON bodies and
  the authentication methods of the current Generic REST client (`token`, `x-auth-token`, `api-key`, `key`,
  `basic`, `none`).
- **FR-002**: Every list read MUST follow the `next` address of each page until it is empty. Each next request MUST
  go to the configured scheme, host and port, with the path and query of the `next` address, so that the token is
  never sent to another host, and a tool behind a proxy that writes another scheme or host in `next` still works.
  A list read MUST stop with an error after a bounded number of pages, or when a `next` address repeats.
- **FR-003**: The client MUST retry a request answered with 429 after the delay that `Retry-After` gives, a bounded
  number of times, with a bounded delay for each retry. It MUST NOT retry any other status.
- **FR-004**: A failed request MUST raise the exception of the `requests` library (`HTTPError` with its response,
  `ConnectionError`, `Timeout`), not a builtin exception, so that Sync classifies a failed write by status code. No
  message that the client writes MAY contain a token, a request header or a response body.

#### Shared OpenAPI reader

- **FR-005**: The repository MUST hold one reader that takes an OpenAPI 3 document generated by drf-spectacular and
  a Sync configuration, and returns a destination schema snapshot in the shape that Sync documents
  (`infrahub_sync/configuration/capabilities.py:35-41` of spec 036).
- **FR-006**: The snapshot MUST hold one kind for each mapping entry whose endpoint the document describes, named by
  the entry's `name`, and one member for each mapped field that the document describes, named by the field's
  `name`. The Peering Manager property comes from the field's `mapping`, or from its `name` when it has no mapping.
- **FR-007**: The reader MUST take what is writable from the request component of the endpoint's create operation
  (for example `WritableConnectionRequest` or `CommunityRequest`) and what is read from the response component (for
  example `Connection`). A property that the request component does not hold MUST be marked read-only.
- **FR-008**: Each attribute MUST get an attribute kind from Sync's attribute kinds (`ATTRIBUTE_TYPE_DOMAIN`), with
  the table of the plan. A property type that has no matching kind MUST get a kind outside that table, so that
  Sync refuses it only when the configuration maps it.
- **FR-009**: A field with a `reference` MUST become a relationship to the kind that the reference names, with the
  cardinality `many` when the property is a list and `one` otherwise.
- **FR-010**: The human-friendly ID of each kind MUST list the mapping's `identifiers` in the path form that Sync
  reads: `<field>__value` for an attribute, and `<field>__<component>` for each component of the peer kind's
  human-friendly ID for a relationship. A kind MUST declare no uniqueness constraint, and no attribute MUST be marked
  unique, because OpenAPI does not describe them.
- **FR-011**: The same document and configuration MUST give an equal snapshot.

#### Schema-read method

- **FR-012**: Each adapter that reads its destination schema MUST provide the class method
  `read_destination_schema(package, branch)`. It reads the document from the tool's schema address, ignores
  `branch`, and returns the snapshot of FR-005. It sends no request before it is called.
- **FR-013**: When the destination block names a stored credential, the method MUST read the token from Sync's
  destination token context variable, and refuse with the reason `credentials` when no token was given. Otherwise it
  MUST read the token from the destination settings. It MUST NOT read a token or an address from environment
  variables.
- **FR-014**: A failed read MUST raise Sync's `DestinationSchemaReadError` with a short reason (`unconfigured`,
  `credentials`, `timeout`, `unreachable`, `unauthorized`, `forbidden`, `invalid`) and a message that holds
  exception type names only. It MUST raise no other exception: a document whose members have unexpected types is
  `invalid`.

#### Shared Django REST Framework destination base

- **FR-015**: The repository MUST hold one destination base for Django REST Framework tools that provides
  `read_destination_schema`, `new_peer_resolver()`, `apply_planned_operation(*, operation, peers)`,
  `read_planned_nodes(operations)` and the attribute `destination_binding`.
- **FR-016**: The peer resolver MUST satisfy Sync's `PeerResolver` Protocol. It looks a peer up with a GET on the
  peer kind's endpoint, filtered on the identity's values when the endpoint accepts the filter, follows every page,
  and binds a record only when every identity value equals the record's value. It MUST raise `PeerNotFoundError` for
  no match and `PeerAmbiguousError` for more than one, and remember the node id of each completed write.
- **FR-017**: `apply_planned_operation` MUST write convergently: a create first looks the node up by its identity,
  then sends a PATCH when one node matches and a POST when none matches, and refuses when several match. An update
  sends a PATCH to the destination id recorded in the plan. A delete is refused without a request. The body holds
  only the planned fields, under their API property names, with each relationship as the ids of its resolved peers.
  The method returns the node id as text.
- **FR-018**: `read_planned_nodes` MUST read, without writing, the node of each planned create and update, and the ids
  that the planned peers resolve to, in the shapes of Sync's `PlannedNodeRead` and `DestinationNode`.
- **FR-019**: `destination_binding` MUST hold the configured address of the tool and no branch.
- **FR-020**: When Sync loads the destination before a plan, the base MUST read every page of each mapped endpoint,
  and MUST read a many-peer property given as a list of ids as well as one given as a list of nested objects.

#### Peering Manager

- **FR-021**: The Peering Manager adapter MUST use the destination base. Its declaration MUST state
  `roles: ["source", "destination"]`, `destination_write_operations: ["create", "update"]` and
  `destination_schema_read: true`.
- **FR-022**: Peering Manager as a source MUST read every page of each list (FR-002).
- **FR-023**: `examples/infrahub_to_peering-manager/config.yml` MUST describe a sync from Infrahub to Peering Manager
  that the recorded Peering Manager 1.11.1 document accepts: every endpoint exists, every identifier is writable, and
  every required property is mapped.

#### NetBox and Nautobot

- **FR-024**: The NetBox and Nautobot adapters MUST provide `read_destination_schema` through the shared reader.
  Their declarations MUST keep `roles: ["source"]` and MUST NOT state `destination_schema_read`.

#### Repository rules

- **FR-025**: The shared code MUST live in one adapter project, and each adapter that uses it MUST declare a
  dependency on that project, with its lock updated in the same commit (constitution Principles II and III).
- **FR-026**: Each adapter whose files change MUST get a new version in `pyproject.toml` and in its declaration, and
  a changelog fragment (constitution Principle VI, research R9 of spec 001).
- **FR-027**: The automated tests MUST use recorded OpenAPI documents and answers built from their components. No
  test of the default run MAY need a live system.
- **FR-028**: A quickstart MUST describe the live run of User Story 5 for the lead.

### Key Entities

- **Destination schema snapshot**: a mapping of kind names to their human-friendly ID, uniqueness constraints,
  attributes and relationships, in the shape that Sync normalizes.
- **Mapping entry**: a `schema_mapping` item of the configuration. Its `name` is the kind, its `mapping` the API
  endpoint, its `identifiers` the identity, and its fields the members with their API property paths.
- **Planned operation**: one create or update of a saved plan, with its kind, identity, payload, relationship
  references and, for an update, the destination id.
- **Peer resolver**: the object that turns a peer identity into a node id for one apply.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The tests of each changed adapter pass with locked dependencies against the Sync checkout of spec 036,
  and `ruff` and `ty` pass where the adapter's development group includes them.
- **SC-002**: The snapshot read from the recorded Peering Manager document for the example configuration is
  accepted by Sync's normalization and model building, with zero errors, for every mapping entry.
- **SC-003**: Running the same planned create twice against a recorded API, as a resume does, gives one POST and one
  PATCH, and zero duplicate nodes.
- **SC-004**: A list answered in three pages is read in full: zero records are left out.
- **SC-005**: The NetBox and Nautobot snapshots read from their recorded documents are accepted by Sync's
  normalization.
- **SC-006**: The lead's live quickstart completes each step with the expected result (waits for the lead).

## Assumptions

Nobody could answer a question during this run. Each open point was decided as follows.

- **Where the shared code lives.** In `adapters/genericrestapi`, as new modules next to the Generic REST adapter.
  Constitution Principle I requires each directory under `adapters/` to be an adapter with a declaration, so a
  library-only project would break it. Peering Manager already depends on `genericrestapi`. NetBox and Nautobot gain
  the same dependency, so their locks record a `directory` source, like Peering Manager and Webex. No Sync version
  installs such a lock yet (spec 001, FR-008), so the README sentence that says NetBox installs as before changes.
- **The Generic REST adapter keeps Sync's client for its own reads.** The design says that genericrestapi keeps
  importing `RestApiClient` from Sync until the Infrahub module move decides where it goes. Peering Manager and the
  destination base build the new client instead, so Webex does not change behavior.
- **Recorded answers.** The lead allowed only the OpenAPI document of the Peering Manager demo to be downloaded. The
  answers used by the tests are built by hand from the response components of that document, not recorded from the
  demo.
- **Fixture size.** The recorded documents are cut down to the paths that the tests use and every component they
  refer to. The fixture records the source address, the version and the cut.
- **Nautobot document.** Nautobot publishes no OpenAPI document in its repository or releases. Its fixture is a small
  document written by hand in the shape that drf-spectacular generates for Nautobot, and a recorded document waits
  for the lead.
- **Schema addresses.** Peering Manager and NetBox serve the document at `api/schema/?format=json`; Nautobot at
  `api/swagger.json` (URL configuration of each project at the versions above).
- **Identity paths.** The human-friendly ID uses the Infrahub path form (`asn__value`), because several parts of Sync
  read that form.
- **Number types.** Sync's attribute kinds have no decimal number. An OpenAPI `number` property gets a kind outside
  the table, so Sync refuses a configuration that maps it, with its own message.
- **Retries.** A 429 answer is retried at most 3 times, each after the `Retry-After` delay capped at 60 seconds, or
  1 second when the header is missing or cannot be read.
- **The token context variable.** Sync exposes no public function that returns the token of
  `destination_token`. The adapter reads the context variable of `infrahub_sync/configuration/capabilities.py` in
  one function, and the gap is reported to the lead.
- **Sync version range.** Sync versions before spec 036 refuse the field `destination_schema_read` at install. The
  range `>=3.0.0a1,<4` stays, because no Sync release holds spec 036 yet and a higher bound would refuse the install
  on the spec 036 checkout that the lead uses.
- **Example.** The example of Sync names endpoints of an earlier Peering Manager version (`peering/communities`), an
  identifier that Peering Manager computes (`name` of a connection), and leaves out required slugs. The example of
  this repository follows the recorded 1.11.1 document and leaves connections out, because a connection has no
  writable property that identifies it.
- **Live systems.** The live quickstart and the read-only NetBox schema read wait for the lead. They are written as
  documentation and marked as waiting, not failed.
