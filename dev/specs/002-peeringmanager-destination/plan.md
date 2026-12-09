# Implementation Plan: Peering Manager as a Sync destination, through a Django REST Framework adapter base

**Branch**: `002-peeringmanager-destination` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `dev/specs/002-peeringmanager-destination/spec.md`

**Changed on 2026-12-08** after the critique and the decision of the product owner: the shared code moved from
modules of `genericrestapi` to a new adapter project, `adapters/djangorestapi`, and NetBox and Nautobot left this
delivery (research R1, R17).

## Summary

A new adapter project, `adapters/djangorestapi`, subclasses the Generic REST adapter and holds the shared code
(research R1):

- `http_client.py`: a client that sends GET, POST and PATCH, follows `next` on the configured host, and retries a 429
  (R3, R4);
- `openapi.py`: the reader that turns a drf-spectacular document and a Sync configuration into a destination schema
  snapshot, and the class method `read_destination_schema` (R5 to R8);
- `adapter.py`: `DjangorestapiAdapter`, the destination base, with the peer resolver, the convergent write, the node
  reader and the empty-text rule (R9 to R11, R18), and `DjangorestapiModel`;
- `testing.py`: an in-memory fake of a Django REST Framework API for the tests of this adapter and its dependents.

Peering Manager subclasses `DjangorestapiAdapter` and declares the destination role. The Generic REST adapter keeps
Sync's `RestApiClient` for its own reads (R2); its client settings are split out so that the base reuses them, and its
reference conversion learns to read a list of ids (R12). Each changed adapter gets a new version and a changelog
fragment (R13). Tests use cut-down recorded OpenAPI documents and the fake API (R14).

The Sync side is spec 036 of `opsmill/infrahub-sync`, read at commit `ce6da46eb` and checked again at `9c9b10a70` of
the worktree `write-non-infrahub-destinations`. This plan does not change Sync.

## Technical Context

**Language/Version**: Python `>=3.11,<3.14` (each adapter's `requires-python`).

**Primary Dependencies**: `infrahub-sync` `>=3.0.0a1,<4` (spec 036 checkout through `PYTHONPATH` for the tests and
the type check); `requests`, `structlog`, `diffsync` and `pydantic`, which Sync provides; `infrahub-sync-genericrestapi`
and `infrahub-sync-djangorestapi`, adapters of this repository. No new third-party runtime dependency.

**Storage**: none. Recorded OpenAPI documents are test fixtures.

**Testing**: pytest in each adapter project, `uv run --locked pytest` with
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations`. `ruff check`,
`ruff format --check` and `ty check` (with the same `PYTHONPATH`) in each changed adapter.

**Target Platform**: Sync workers (Linux) and developer computers (macOS, Linux).

**Project Type**: a repository of independent adapter projects.

**Performance Goals**: one GET of the OpenAPI document for each schema read, and at most one more for each apply
that writes a `null`; one list read (all pages) for each peer lookup that the memo of the apply does not answer.

**Constraints**:

- No edit to `opsmill/infrahub-sync`; its spec 036 worktree is read only and keeps changing.
- No write to the Peering Manager demo and no live apply. No NetBox or Nautobot instance and no credential.
- No `editable` or workspace source in a lock (spec 001, FR-008).
- Messages never hold a token, a header, a response body or an address (Sync constitution Principle VI, contract
  `failure-types.md`).
- NetBox and Nautobot do not change (decision of the product owner).

**Scale/Scope**: one new adapter project, four changed adapters (`genericrestapi`, `djangorestapi`, `peeringmanager`,
`webex`), one example.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|---|---|---|
| I. One adapter, one project | `djangorestapi` is an adapter project with its declaration, package and tests. Peering Manager imports it through a declared dependency. | Pass |
| II. Sync provides its libraries | No new third-party runtime dependency: `requests` is provided by Sync. `djangorestapi` depends on `genericrestapi`, Peering Manager on both; each lock is committed with its `pyproject.toml`. | Pass |
| III. Shared adapter code has one source | The client, the reader and the destination base exist once, in `djangorestapi`. | Pass |
| IV. Credentials and settings are declared | Peering Manager adds no setting; `djangorestapi` declares the settings of `genericrestapi`. The token of a schema read comes from Sync's token context variable for a stored credential, else as the runtime client resolves it (the settings only in a registered run). Fixtures hold placeholder values only. | Pass |
| V. Tests with locked dependencies | Each changed adapter has tests in its `tests/`. No test needs a live system; the live run is a quickstart for the lead. | Pass |
| VI. Each adapter is released on its own | New versions for the changed adapters, equal in `pyproject.toml` and the declaration; `djangorestapi` starts at 1.0.0. | Pass |
| Development workflow | A changelog fragment for each changed adapter; the README describes `djangorestapi` and the destination. | Pass |

Re-check after Phase 1: unchanged.

## Project Structure

### Documentation (this feature)

```text
dev/specs/002-peeringmanager-destination/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/ (http-client.md, openapi-reader.md, drf-destination.md)
├── critiques/critique-20261208.md
├── checklists/requirements.md
├── alignment-check.md
└── tasks.md
```

### Source Code (repository root)

```text
adapters/
├── genericrestapi/            # 1.1.0: `_client_settings`, list of peer ids, ruff and ty in the dev group
├── djangorestapi/             # new, 1.0.0
│   ├── pyproject.toml, uv.lock, infrahub-sync-adapter.json, changelog/
│   ├── infrahub_sync_djangorestapi/ (adapter.py, http_client.py, openapi.py, testing.py)
│   └── tests/ (test_http_client.py, test_openapi_reader.py, openapi_documents.py,
│               test_djangorestapi_destination.py, fixtures/ with the NetBox and Nautobot documents)
├── peeringmanager/            # 1.2.0: subclasses DjangorestapiAdapter; destination role; tests and fixture
└── webex/                     # 1.1.1: lock only
development/trim_openapi.py
examples/infrahub_to_peering-manager/config.yml
README.md
```

**Structure Decision**: the shared code is an adapter project of its own, as the product owner decided; the existing
layout is otherwise kept.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| Peering Manager's lock records two `directory` sources, which no Sync version installs yet | Principle III and the product owner's structure: the destination base has one source, which Peering Manager subclasses | A copy in Peering Manager breaks Principle III |
| The adapter reads the private token context variable of Sync | Sync exposes no public reader of `destination_token` (contract FR-003) | Reading the environment or building an adapter instance would break the contract; the gap is reported to the lead |
| The live run is not part of the automated tests | Sync cannot load a destination adapter outside its package before spec 031 T281, nor install a `directory` source before spec 001 FR-008, and only the lead may write to the demo | A test against the live demo would write to a shared system without permission |
