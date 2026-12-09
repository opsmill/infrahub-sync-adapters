# Feature Specification: Peering Manager as a Sync destination, through a Django REST Framework adapter base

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

- a new adapter project, `adapters/djangorestapi`, built on the Generic REST adapter, as Peering Manager is. It
  holds:
  - an HTTP client that writes (POST, PATCH) and reads every page of a list;
  - a reader that turns the OpenAPI 3 document of a Django REST Framework tool into the destination schema snapshot
    that Sync expects;
  - the destination base that implements the contract: the peer resolver, the apply and the node reader;
- Peering Manager as a destination, built on that project, with a working example. It is the only destination of
  this delivery.

NetBox and Nautobot do not change in this delivery (decision of the product owner, 2026-12-08; see "Out of scope").

Not decided in this specification: when the live run can take place. It needs two changes of Sync: the loading of a
destination adapter outside the Sync package (spec 031 T281), and the install of an adapter whose lock records a
`directory` source (spec 001 FR-008). Until then, the Peering Manager destination is tested with recorded documents
only, and the live run waits for the lead.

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

### User Story 4 - The lead runs the example against the live systems (Priority: P3)

The lead follows a written quickstart: plan, apply, `verify`, an interrupted apply and its resume against the public
Peering Manager demo.

**Why this priority**: The design asks for one live run. It cannot run in this delivery, because Sync does not load
a destination adapter outside its package yet (spec 031 T281), Sync does not install an adapter whose lock records a
`directory` source yet (spec 001 FR-008), and only the lead may write to the demo.

**Independent Test**: The quickstart lists each command and the result to expect.

**Acceptance Scenarios**:

1. **Given** a Sync version that loads destination adapters, **When** the lead follows the quickstart, **Then** each
   step states the command to run and the result to expect.

Additional acceptance scenarios of User Story 1, from the critique:

8. **Given** a sync that was applied, **When** the team plans again with no source change, **Then** the plan holds no
   operation, although Peering Manager answers an empty text as `""` where the source holds `null`.
9. **Given** an apply that was interrupted, **When** the team runs `verify` before resuming it, **Then** every
   operation that was applied is `matches`, including a field that the plan writes as `null`. After a successful
   apply or resume, scenario 8 is the check: Sync refuses `verify` on a run that holds its write admission
   (decided 2026-12-09, after the live run).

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
- An empty text (`""`) in an answer: read as `null`. A `null` written to a text property that the tool does not let
  be null: sent as `""`.
- An update whose node no longer exists (404): reported with Sync's `StaleDestinationIdError`, with the HTTP error as
  its cause.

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
  destination token context variable, and refuse with the reason `credentials` when no token was given. A stored
  credential with `auth_method: basic` MUST be refused with the reason `credentials`, because Sync gives the read one
  token only. Otherwise the address, the token, or the username and password of `basic`, MUST be resolved as the
  runtime client of a registered run resolves them (`select_runtime_credential` with the registered-run mark): from
  the settings only, never from the worker's environment (review finding 2). `verify_ssl` MAY be a boolean or the path of a CA bundle
  (review finding 6).
- **FR-014**: A failed read MUST raise Sync's `DestinationSchemaReadError` with a short reason (`unconfigured`,
  `credentials`, `timeout`, `unreachable`, `unauthorized`, `forbidden`, `invalid`) and a message that holds
  exception type names only. It MUST raise no other exception: a document whose members have unexpected types is
  `invalid`.

#### Django REST Framework destination base

- **FR-015**: The `djangorestapi` adapter MUST provide one destination base for Django REST Framework tools, with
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
  that the planned peers resolve to, in the shapes of Sync's `PlannedNodeRead` and `DestinationNode`. Every payload
  attribute MUST be present in `DestinationNode.attributes`, with `None` when the node does not hold it, and every
  payload relationship that holds `null` MUST be present in `peers` as an empty set.
- **FR-018a**: Every read MUST take an empty text (`""`) as `null`: the load before a plan, the node read of `verify`
  and the peer lookup. A write of `null` to a text property that the tool's OpenAPI document does not mark nullable
  MUST send `""`. The document is read at most once for each adapter instance, and only when such a write happens.
- **FR-018b**: An update whose destination id the tool answers with 404 MUST raise Sync's `StaleDestinationIdError`,
  with the HTTP error as its cause.
- **FR-019**: `destination_binding` MUST hold the configured address of the tool and no branch.
- **FR-020**: When Sync loads the destination before a plan, the base MUST read every page of each mapped endpoint,
  and MUST read a many-peer property given as a list of ids as well as one given as a list of nested objects. A
  failed read MUST raise the `requests` exception unchanged; no message of the adapter MAY hold `str()` of it.

#### Peering Manager

- **FR-021**: The Peering Manager adapter MUST subclass the `djangorestapi` adapter. Its declaration MUST state
  `roles: ["source", "destination"]`, `destination_write_operations: ["create", "update"]` and
  `destination_schema_read: true`.
- **FR-022**: Peering Manager as a source MUST read every page of each list (FR-002).
- **FR-023**: `examples/infrahub_to_peering-manager/config.yml` MUST describe a sync from Infrahub to Peering Manager
  that the recorded Peering Manager 1.11.1 document accepts: every endpoint exists, every identifier is writable, and
  every required property is mapped.

#### Repository rules

- **FR-025**: The shared code MUST live in one new adapter project, `adapters/djangorestapi`, which depends on
  `genericrestapi` and which Peering Manager depends on, each lock updated in the same commit (constitution
  Principles I to III; decision of the product owner, 2026-12-08).
- **FR-026**: Each adapter whose files change MUST get a new version in `pyproject.toml` and in its declaration, and
  a changelog fragment (constitution Principle VI, research R9 of spec 001).
- **FR-027**: The automated tests MUST use recorded OpenAPI documents and answers built from their components. No
  test of the default run MAY need a live system.
- **FR-028**: A quickstart MUST describe the live run of User Story 4 for the lead.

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
- **SC-005**: After an apply, a second plan with no source change holds zero operations, and `verify` reports
  `matches` for every applied operation.
- **SC-006**: The lead's live quickstart completes each step with the expected result (waits for the lead).

## Assumptions

Nobody could answer a question during this run. Each open point was decided as follows.

- **Where the shared code lives** (decision of the product owner, 2026-12-08). In a new adapter project,
  `adapters/djangorestapi`, with its own declaration, built on `genericrestapi` as Peering Manager was. Other adapters
  subclass it, as Peering Manager does. Its declaration states the role `source` only: Peering Manager is the only
  destination of this delivery, and a Django REST Framework tool needs its own schema address and defaults.
  Peering Manager's lock records `djangorestapi` and `genericrestapi` as `directory` sources.
- **The Generic REST adapter keeps Sync's client for its own reads.** The design says that genericrestapi keeps
  importing `RestApiClient` from Sync until the Infrahub module move decides where it goes. Peering Manager and the
  destination base build the new client instead, so Webex does not change behavior.
- **Recorded answers.** The lead allowed only the OpenAPI document of the Peering Manager demo to be downloaded. The
  answers used by the tests are built by hand from the response components of that document, not recorded from the
  demo.
- **Fixture size.** The recorded documents are cut down to the paths that the tests use and every component they
  refer to. The fixture records the source address, the version and the cut.
- **Other documents in the reader's tests.** The reader is also tested on the OpenAPI document published with NetBox
  4.7.6 and on a small document written by hand in the shape that drf-spectacular generates for Nautobot, which
  publishes none. Neither adapter changes.
- **Schema address.** Peering Manager serves the document at `api/schema/?format=json` (its URL configuration).
- **Empty text and null** (critique P1, required by the lead). Peering Manager answers an empty text as `""`. Every read
  takes it as `null`, and a `null` written to a text property that may not be null is sent as `""`. A source value
  that is truly `""` is then planned as `null`, which writes the same `""`.
- **Error classes of Sync** (critique E4). An update without a destination id raises `MissingDestinationIdError`; an
  update whose node is gone raises `StaleDestinationIdError`. A create whose identity has no component keeps
  `PeerNotFoundError`, with a next action that forbids creating the node, because the lookup is the same as for a
  peer.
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
- **Live systems.** The live quickstart waits for the lead. It is written as documentation and marked as waiting,
  not failed.
- **Two copies of one adapter package in one process** (critique E2, a known open gap of spec 031 T281). A sync whose
  source and destination both depend on `genericrestapi` or `djangorestapi`, such as a later NetBox to Peering Manager
  sync, loads two copies of that package in one process, and the first one found wins. This is a limit of this
  delivery, to be solved by T281 in Sync, not in this repository.

## Out of scope

- **The NetBox and Nautobot schema read.** It comes in a follow-up, once Sync accepts a `directory` source (spec 001
  FR-008). That follow-up will fetch the document with `pynetbox.Api.openapi()` (`pynetbox/core/api.py:271`) and
  `pynautobot.Api.openapi()` (`pynautobot/core/api.py:209`), and translate it with the reader of `djangorestapi`.
  Their declarations keep `roles: ["source"]` until then, and they do not change in this delivery.
- Writing to NetBox or Nautobot, deleting nodes in Peering Manager, branches for any destination other than Infrahub
  (design, non-goals).
