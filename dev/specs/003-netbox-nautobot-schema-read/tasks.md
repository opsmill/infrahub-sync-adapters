---
description: "Tasks of the NetBox and Nautobot schema read, without the write"
---

# Tasks: the NetBox and Nautobot schema read

**Input**: `spec.md` and `plan.md` of this directory.

**Tests**: every test command runs from the adapter directory with
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/v3-develop-003-read uv run --locked pytest`.
No task pushes the branch or opens a pull request.

## Phase 1: Research

- [X] T001 Read whether Sync accepts `destination_schema_read` without the role `destination` (plan D2), and report the options to the lead
- [X] T002 Read what `pynetbox.Api.openapi()` and `pynautobot.Api.openapi()` send, and capture the pynetbox requests against the local NetBox (plan D1)
- [X] T003 Run the six adapter suites before any change (all passed)

## Phase 2: Setup

- [X] T004 [P] Add `infrahub-sync-djangorestapi` and the two `directory` sources to `adapters/netbox/pyproject.toml` and lock
- [X] T005 [P] The same in `adapters/nautobot/pyproject.toml`
- [X] T006 Record `adapters/netbox/tests/fixtures/netbox-4.7.1-openapi.json` from the local NetBox, cut to the 18 endpoints of the NetBox example
- [X] T007 Record `adapters/nautobot/tests/fixtures/nautobot-3.3.0-openapi.json` from a local Nautobot 3.3.0, cut to the 26 endpoints of the Nautobot example of Sync (it replaced the copy of the document written by hand for spec 002)

## Phase 3: User Stories 1 and 3 - NetBox (tests first)

- [X] T008 Write `adapters/netbox/tests/test_netbox_destination_schema.py` and see it fail
- [X] T009 Add `endpoint_path`, `with_endpoint_paths` and `read_destination_schema` to `adapters/netbox/infrahub_sync_netbox/adapter.py`
- [X] T010 Write `adapters/netbox/tests/test_netbox_declaration.py`

## Phase 4: User Stories 2 and 3 - Nautobot (tests first)

- [X] T011 Write `adapters/nautobot/tests/test_nautobot_destination_schema.py` and see it fail
- [X] T012 Add the same members to `adapters/nautobot/infrahub_sync_nautobot/adapter.py`, with `swagger.json` as the address
- [X] T013 Write `adapters/nautobot/tests/test_nautobot_declaration.py`

## Phase 5: Release and documentation

- [X] T014 [P] Version 1.1.0 in both `pyproject.toml` files and both declarations
- [X] T015 [P] Changelog fragments `+schema-read.added.md` and `+depends-on-djangorestapi.changed.md` in both adapters
- [X] T016 [P] `README.md`: the locks that record `djangorestapi`, and what NetBox and Nautobot read

## Phase 6: Checks

- [X] T017 The six suites, and `ruff check`, `ruff format --check` and `ty check` in `netbox` and `nautobot`
- [X] T018 Run `read_destination_schema` against a local NetBox, record `quickstart-results.md`, then `invoke netbox.destroy`
- [X] T019 Run `adapter-release lock`, `test` and `plan` against the Sync checkout: the `netbox` and `nautobot` locks do not change, and their tests pass on Python 3.11, 3.12 and 3.13. The `djangorestapi` lock of `main` changed; the base branch `fix/sync-configuration-names` holds the lock that the release tool writes
- [X] T021 Rebase onto `fix/sync-configuration-names` (`50bec80`): `netbox` and `nautobot` take `SyncConfiguration` and `parse_sync_configuration` from `infrahub_sync_djangorestapi.sync_configuration`, and their locks record `djangorestapi` 1.0.1. The six suites pass with Sync before (`a7a72d03e`) and after (`95aa56524`, PR #476) the rename
- [X] T020 Run `read_destination_schema` against a local Nautobot 3.3.0, check the token requirement and the redirect of `docs/?format=openapi`, record `quickstart-results.md`, then remove the Compose project, its volume, its files and the image
