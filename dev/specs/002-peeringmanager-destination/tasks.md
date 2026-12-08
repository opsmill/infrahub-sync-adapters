---

description: "Tasks of Peering Manager as a Sync destination, and the destination schema read of NetBox and Nautobot"
---

# Tasks: Peering Manager as a Sync destination

**Input**: Design documents from `dev/specs/002-peeringmanager-destination/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: required by constitution Principle V and FR-027. Every test command runs from the adapter directory with
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations uv run --locked pytest`.

**Organization**: grouped by user story. No task pushes the branch or opens, edits or comments on a pull request.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency)
- **[Story]**: the user story of the task (US1 to US5)

## Phase 1: Setup

**Purpose**: the recorded documents that every later test reads.

- [X] T001 Write `development/trim_openapi.py`, which keeps the given paths of an OpenAPI document and every component they refer to, and records the source in `info.x-recorded` (research R14)
- [X] T002 [P] Record `adapters/peeringmanager/tests/fixtures/peering-manager-1.11.1-openapi.json` from the demo document downloaded read-only on 2026-12-08, cut to the six endpoints of the example and their detail paths, plus `net/connections`
- [X] T003 [P] Record `adapters/netbox/tests/fixtures/netbox-4.7.6-openapi.json` from `contrib/openapi.json` of NetBox `v4.7.6`, cut to sites, prefixes and tenants
- [X] T004 [P] Write `adapters/nautobot/tests/fixtures/nautobot-handwritten-openapi.json` by hand in the drf-spectacular shape of Nautobot 3.3, labelled as written by hand in `info.x-recorded`

---

## Phase 2: Foundational (shared code in `adapters/genericrestapi`)

**Purpose**: the client, the reader and the destination base that every user story uses.

- [X] T005 Write `adapters/genericrestapi/infrahub_sync_genericrestapi/http_client.py`: GET, POST, PATCH, `list_all` following `next` on the configured host, a stop after 10 000 pages or a repeated `next`, 429 retries, `requests` exceptions (contract `http-client.md`, FR-001 to FR-004)
- [X] T006 Write `adapters/genericrestapi/infrahub_sync_genericrestapi/testing.py`, the in-memory Django REST Framework API with pages, filters, detail, POST, PATCH and queued answers (research R14)
- [X] T007 [P] Write `adapters/genericrestapi/tests/test_http_client.py`: three pages, `next` on the configured host, a repeated `next`, 429 retry and give-up, refusals not retried, transport failure, non-JSON answer, headers of each token method, retry delays
- [X] T008 Write `adapters/genericrestapi/infrahub_sync_genericrestapi/openapi.py`: `snapshot_from_openapi` with request and response components, attribute kinds, relationships, identity paths (contract `openapi-reader.md`, FR-005 to FR-011, research R5 to R7)
- [X] T009 In `openapi.py`, write `OpenApiSchemaReadMixin.read_destination_schema` with the token rules and error reasons of FR-012 to FR-014, classifying `TypeError`, `KeyError` and `AttributeError` of a malformed document as `invalid` (critique E2)
- [X] T010 [P] Write `adapters/genericrestapi/tests/openapi_documents.py` and `adapters/genericrestapi/tests/test_openapi_reader.py`: kinds, required and read-only properties, left-out fields and endpoints, relationships, identity paths and cycles, equal snapshots, Sync's normalization and model building, refused documents, and each schema-read rule and reason, including a malformed document
- [X] T011 In `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`, split the client settings into `_client_settings`, and read a many-peer item that is not a mapping as the peer id (research R2, R12); update `adapters/genericrestapi/tests/test_genericrestapi_reference_conversion.py`
- [X] T012 Write `adapters/genericrestapi/infrahub_sync_genericrestapi/drf.py`: `DjangoRestDestinationAdapter` and `DjangoRestPeerResolver` (contract `drf-destination.md`, FR-015 to FR-020, research R9 to R11)
- [X] T013 Write `adapters/genericrestapi/tests/test_drf_destination.py`: write surface and node reader types, POST, convergent PATCH on a create sent again, ambiguous create, update, delete refused, relationship ids, memo, peer not found and ambiguous, ignored filter, identity across a peer, empty identity, refused write, `verify` states, choice at its full path, plan load of every page

**Checkpoint**: `uv run --locked pytest` passes in `adapters/genericrestapi`.

---

## Phase 3: User Story 1 - A team syncs Infrahub data into Peering Manager with a saved plan (Priority: P1) 🎯 MVP

**Goal**: Peering Manager applies planned creates and updates convergently and answers `verify`.

**Independent Test**: `adapters/peeringmanager/tests/test_peeringmanager_apply.py` against the fake API.

- [ ] T014 [US1] Make `PeeringmanagerAdapter` in `adapters/peeringmanager/infrahub_sync_peeringmanager/adapter.py` subclass `DjangoRestDestinationAdapter`, with its defaults in one table and the schema address `schema/?format=json`
- [ ] T015 [US1] State `roles: ["source", "destination"]`, `destination_write_operations: ["create", "update"]` and `destination_schema_read: true` in `adapters/peeringmanager/infrahub-sync-adapter.json` (FR-021)
- [ ] T016 [P] [US1] Point `adapters/peeringmanager/tests/test_peeringmanager_client_settings.py` at the new client of the destination base
- [ ] T017 [P] [US1] Write `adapters/peeringmanager/tests/test_peeringmanager_declaration.py`: Sync parses the declaration as a source project, versions agree, the class offers the members of the contract
- [ ] T018 [US1] Write `adapters/peeringmanager/tests/example_config.py` and `adapters/peeringmanager/tests/test_peeringmanager_apply.py`: the apply of the example under Peering Manager names, a resume that creates no second node, `verify` finds every operation matching, an update

---

## Phase 4: User Story 2 - The plan carries type checks from the live Peering Manager schema (Priority: P1)

**Goal**: the schema read of the recorded 1.11.1 document gives a snapshot that Sync accepts for the example.

**Independent Test**: `adapters/peeringmanager/tests/test_peeringmanager_destination_schema.py`.

- [ ] T019 [US2] Write `examples/infrahub_to_peering-manager/config.yml` for Peering Manager 1.11.1: `bgp/` endpoints, required slugs through transforms, writable identifiers, no connections (FR-023, research R15)
- [ ] T020 [US2] Write `adapters/peeringmanager/tests/test_peeringmanager_destination_schema.py`: the document address, Sync's normalization and model building for each entry, every identifier writable, a computed property read-only, the fingerprint changes with a consumed property and not otherwise, every required property mapped

---

## Phase 5: User Story 3 - Peering Manager as a source reads every page (Priority: P2)

**Goal**: the source returns every record of a list.

**Independent Test**: `adapters/peeringmanager/tests/test_peeringmanager_source_pages.py`.

- [ ] T021 [US3] Write `adapters/peeringmanager/tests/test_peeringmanager_source_pages.py`: three pages read in full, pages read from the configured host only

---

## Phase 6: User Story 4 - NetBox and Nautobot read their destination schema (Priority: P3)

**Goal**: both adapters read their schema through the shared reader and stay source adapters.

**Independent Test**: the two test files below.

- [ ] T022 [P] [US4] Give `NetboxAdapter` the mixin in `adapters/netbox/infrahub_sync_netbox/adapter.py`, with `schema/?format=json` and `Bearer` for a v2 token; add the `genericrestapi` dependency and path source to `adapters/netbox/pyproject.toml`; write `adapters/netbox/tests/test_netbox_destination_schema.py`
- [ ] T023 [P] [US4] Give `NautobotAdapter` the mixin in `adapters/nautobot/infrahub_sync_nautobot/adapter.py`, with `swagger.json`; add the dependency and path source to `adapters/nautobot/pyproject.toml`; write `adapters/nautobot/tests/test_nautobot_destination_schema.py`

---

## Phase 7: User Story 5 - The lead runs the example against the live systems (Priority: P3)

- [ ] T024 [US5] Check that `dev/specs/002-peeringmanager-destination/quickstart.md` matches the final example, versions and commands

---

## Phase 8: Polish and release rules

- [ ] T025 Raise the versions and lock again, `genericrestapi` first: `genericrestapi` 1.1.0, `peeringmanager` 1.2.0, `webex` 1.1.1, `netbox` 1.1.0, `nautobot` 1.1.0, each equal in `pyproject.toml` and the declaration, each `uv.lock` committed with it (research R13)
- [ ] T026 [P] Add changelog fragments: `adapters/genericrestapi/changelog/` (new directory), `adapters/peeringmanager/changelog/`, `adapters/webex/changelog/`, `adapters/netbox/changelog/`, `adapters/nautobot/changelog/`
- [ ] T027 [P] Update `README.md`: the NetBox and Nautobot locks record a `directory` source, and Peering Manager is a destination from 1.2.0
- [ ] T028 Run `uv run ruff check` and `uv run ty check` in `adapters/peeringmanager`, `adapters/netbox`, `adapters/nautobot` and `adapters/webex`, and `ruff check` with the root configuration on the new files of `adapters/genericrestapi`; fix what they report
- [ ] T029 Run the tests of `genericrestapi`, `peeringmanager`, `webex`, `netbox` and `nautobot` against the current Sync worktree, and record the counts in the implementation report

## Waiting for the lead (not tasks of this run)

These steps need a live system or a Sync change that this run may not make. They are written as documentation, and
they are not failures of this run.

- W1: the live quickstart against the Peering Manager demo: plan, apply, `verify`, an interrupted apply and its
  resume (quickstart.md, "Live run"). Needs Sync spec 031 T281 and a Sync version that accepts a `directory` source.
- W2: the read-only schema read against a NetBox instance (quickstart.md, "Read-only NetBox schema read").
- W3: a recorded Nautobot OpenAPI document to replace the hand-written fixture.
- W4: a public reader of the destination token in Sync, to replace the read of `_DESTINATION_TOKEN`.

## Dependencies & Execution Order

- Phase 1 before every test that reads a fixture.
- Phase 2 before every user story: the stories use the client, the reader and the base.
- US1 and US2 can run in either order after Phase 2; US3 needs T014; US4 needs T008 and T009.
- T025 after every change of `pyproject.toml` or the declarations; T028 and T029 last.
