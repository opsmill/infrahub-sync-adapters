# Implementation Plan: Peering Manager as a Sync destination, and the destination schema read of NetBox and Nautobot

**Branch**: `002-peeringmanager-destination` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `dev/specs/002-peeringmanager-destination/spec.md`

## Summary

Three new modules in `adapters/genericrestapi/infrahub_sync_genericrestapi/` hold the shared code (research R1):

- `http_client.py`: a client that sends GET, POST and PATCH, follows `next` on the configured host, and retries a 429
  (R3, R4);
- `openapi.py`: the reader that turns a drf-spectacular document and a Sync configuration into a destination schema
  snapshot, and the class method `read_destination_schema` that NetBox, Nautobot and the destination base share
  (R5 to R8);
- `drf.py`: the destination base for Django REST Framework tools, with the peer resolver, the convergent write and the
  node reader (R9 to R11).

Peering Manager subclasses the base and declares the destination role. NetBox and Nautobot use the schema-read class
method only. The Generic REST adapter keeps Sync's `RestApiClient` for its own reads (R2), and its reference
conversion learns to read a list of ids (R12). Each changed adapter gets a new version and a changelog fragment
(R13). Tests use cut-down recorded OpenAPI documents and an in-memory fake of a Django REST Framework API (R14).

The Sync side is spec 036 of `opsmill/infrahub-sync`, read at commit `ce6da46eb` of the worktree
`write-non-infrahub-destinations`. This plan does not change Sync.

## Technical Context

**Language/Version**: Python `>=3.11,<3.14` (each adapter's `requires-python`).

**Primary Dependencies**: `infrahub-sync` `>=3.0.0a1,<4` (spec 036 checkout through `PYTHONPATH` for the tests);
`requests`, `structlog`, `diffsync` and `pydantic`, which Sync provides; `pynetbox` and `pynautobot` stay in their
adapters. No new runtime dependency.

**Storage**: none. Recorded OpenAPI documents are test fixtures.

**Testing**: pytest in each adapter project, `uv run --locked pytest` with
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations`. `ruff check`
and `ty check` where the development group holds them.

**Target Platform**: Sync workers (Linux) and developer computers (macOS, Linux).

**Project Type**: a repository of independent adapter projects.

**Performance Goals**: one GET of the OpenAPI document for each schema read; one list read (all pages) for each peer
lookup that the memo of the apply does not answer.

**Constraints**:

- No edit to `opsmill/infrahub-sync`; its spec 036 worktree is read only and keeps changing.
- No write to the Peering Manager demo and no live apply. No NetBox or Nautobot instance and no credential.
- No `editable` or workspace source in a lock (spec 001, FR-008).
- Messages never hold a token, a header, a response body or an address (Sync constitution Principle VI, contract
  `failure-types.md`).

**Scale/Scope**: three new shared modules, five changed adapters (`genericrestapi`, `peeringmanager`, `webex`,
`netbox`, `nautobot`), one example, about ten test files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|---|---|---|
| I. One adapter, one project | The shared modules live in the `genericrestapi` adapter project. NetBox and Nautobot import them through a declared dependency. No library-only directory is added under `adapters/`. | Pass |
| II. Sync provides its libraries | No new runtime dependency: `requests` is provided by Sync. NetBox and Nautobot add `infrahub-sync-genericrestapi`, an adapter of this repository, with their locks in the same commit. | Pass |
| III. Shared adapter code has one source | The client, the reader and the destination base exist once, in `genericrestapi`. | Pass |
| IV. Credentials and settings are declared | Peering Manager adds no setting. The token of a schema read comes from the settings or from Sync's token context variable, never from the environment. Fixtures hold placeholder values only. | Pass |
| V. Tests with locked dependencies | Each changed adapter gets tests in its `tests/`. No test needs a live system; the live run is a quickstart for the lead. | Pass |
| VI. Each adapter is released on its own | New versions for the five changed adapters, equal in `pyproject.toml` and the declaration. | Pass |
| Development workflow | A changelog fragment for each changed adapter; the README sentence about installs that no longer holds is corrected. | Pass |

Re-check after Phase 1: unchanged.

## Project Structure

### Documentation (this feature)

```text
dev/specs/002-peeringmanager-destination/
├── spec.md
├── plan.md                  # this file
├── research.md
├── data-model.md
├── quickstart.md            # the live run, for the lead
├── contracts/
│   ├── http-client.md
│   ├── openapi-reader.md
│   └── drf-destination.md
├── checklists/requirements.md
└── tasks.md                 # /speckit-tasks
```

### Source Code (repository root)

```text
adapters/
├── genericrestapi/
│   ├── pyproject.toml, infrahub-sync-adapter.json      # version 1.1.0
│   ├── changelog/+destination-base.added.md            # new directory
│   ├── infrahub_sync_genericrestapi/
│   │   ├── adapter.py           # reference conversion reads a list of ids
│   │   ├── http_client.py       # new
│   │   ├── openapi.py           # new
│   │   └── drf.py               # new
│   └── tests/
│       ├── fake_api.py          # in-memory Django REST Framework API
│       ├── test_http_client.py
│       ├── test_openapi_reader.py
│       ├── test_drf_destination.py
│       └── test_genericrestapi_reference_conversion.py   # + a list of ids
├── peeringmanager/
│   ├── pyproject.toml, uv.lock, infrahub-sync-adapter.json   # version 1.2.0, roles, schema read
│   ├── changelog/+destination.added.md, +source-pages.fixed.md
│   ├── infrahub_sync_peeringmanager/adapter.py               # subclasses the destination base
│   └── tests/
│       ├── fixtures/peering-manager-1.11.1-openapi.json      # cut down
│       ├── test_peeringmanager_client_settings.py            # patches the new client
│       ├── test_peeringmanager_declaration.py
│       ├── test_peeringmanager_destination_schema.py
│       ├── test_peeringmanager_apply.py
│       └── test_peeringmanager_source_pages.py
├── webex/       pyproject.toml, uv.lock, declaration, changelog   # version 1.1.1, lock only
├── netbox/      pyproject.toml, uv.lock, declaration, changelog, adapter.py, tests/   # version 1.1.0
└── nautobot/    pyproject.toml, uv.lock, declaration, changelog, adapter.py, tests/   # version 1.1.0
development/trim_openapi.py      # cuts a recorded document down to the paths that the tests use
examples/infrahub_to_peering-manager/config.yml
README.md                        # installs that need a `directory` source; the destination role
```

**Structure Decision**: the existing layout is kept. The shared code goes into `genericrestapi`, which Peering
Manager and Webex already depend on (R1).

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| NetBox and Nautobot locks record a `directory` source, which no Sync version installs yet | Principle III and design decision 3: the reader has one source, which NetBox and Nautobot import | A copy of the reader in each adapter breaks Principle III; a library-only project breaks Principle I and needs the same `directory` source |
| The adapter reads the private token context variable of Sync | Sync exposes no public reader of `destination_token` (contract FR-003) | Reading the environment or building an adapter instance would break the contract; the gap is reported to the lead |
| The live run is not part of the automated tests | Sync cannot load a destination adapter outside its package before spec 031 T281, and only the lead may write to the demo | A test against the live demo would write to a shared system without permission |
