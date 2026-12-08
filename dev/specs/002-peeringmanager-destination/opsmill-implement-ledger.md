# Implementation ledger

Base commit: 3e32008

Note: the shared modules, the adapters' changes and their tests were drafted in the working tree while the critique
subagent ran (it ended twice without a report). Each chunk below checks its part, runs its tests, and commits it, so
every change of this feature lands after the base commit and the review covers it.

## Chunk: Phase 1: Setup

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T001 | ✅ done | |
| T002 | ✅ done | |
| T003 | ✅ done | |
| T004 | ✅ done | |

Decisions worth flagging: the Peering Manager fixture keeps the six endpoints of the example, their detail paths and
`net/connections` (164 KB of 2 MB). The NetBox fixture keeps sites, prefixes and tenants (174 KB of 14.8 MB). The
Nautobot fixture is written by hand, because Nautobot publishes no OpenAPI document; its `info.x-recorded` says so.
No fixture holds a token-like value (checked with a pattern search).
Lint and format: `development/trim_openapi.py` checked with the root `ruff.toml` in the Polish phase (T028).

No new or modified tests in this chunk.

## Chunk: Phase 2: Foundational (shared code in `adapters/genericrestapi`)

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T005 | ✅ done | |
| T006 | ✅ done | |
| T007 | ✅ done | |
| T008 | ✅ done | |
| T009 | ✅ done | |
| T010 | ✅ done | |
| T011 | ✅ done | |
| T012 | ✅ done | |
| T013 | ✅ done | |

Decisions worth flagging:
- Critique E2 applied: the schema read classifies `TypeError`, `KeyError` and `AttributeError` of a malformed document
  as `invalid`, with a test.
- The fake API lives in the package (`infrahub_sync_genericrestapi/testing.py`) so that the Peering Manager tests use
  it without a copy (critique E1).
- `genericrestapi` gets `ruff` and `ty` in its development group, with the configuration pattern of the other
  adapters, so that its new modules are checked; `uv.lock` updated in the same commit. ty needs `PYTHONPATH` set to
  the Sync worktree, because the locked `infrahub-sync` wheel predates `infrahub_sync.plan.peer_resolver`.
- `HttpApiClient` takes every argument after `auth_method` by keyword.
- The test that pinned the old failure on a list of ids (`'str' object has no attribute 'get'`) now checks that an id
  is read as the peer id (research R12).
Lint and format: `uv run --locked ruff check .`: All checks passed; `ruff format --check .`: 15 files already
formatted; `PYTHONPATH=<sync> uv run --locked ty check`: no diagnostic. Whole project: ======================== 113 passed, 1 warning in 0.16s ========================.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_http_client | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_http_client.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_openapi_reader | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_openapi_reader.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_drf_destination | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_drf_destination.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_genericrestapi_reference_conversion | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_genericrestapi_reference_conversion.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |

## Chunk: Phase 3: User Story 1 - A team syncs Infrahub data into Peering Manager with a saved plan

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T014 | ✅ done | |
| T015 | ✅ done | |
| T016 | ✅ done | |
| T017 | ✅ done | |
| T018 | ✅ done | |

Decisions worth flagging:
- `PeeringmanagerAdapter` keeps its defaults in one table (`DEFAULT_SETTINGS`); the configuration's settings override
  them, as before.
- The example configuration (T019) is committed with this chunk, because the apply test reads it; T019 is ticked
  with the schema test of the next chunk.
- Version 1.2.0 in `pyproject.toml` and the declaration; `uv.lock` updated (genericrestapi 1.1.0 and its development
  group).
- The declaration test reads the declaration as Sync reads a source project: it adds `python_tag` and `platform`
  (`infrahub_sync/adapter_files/source_archive.py:173-196`).
Lint and format: `uv run --locked ruff check .`: All checks passed; `ruff format`: clean; `PYTHONPATH=<sync> uv run
--locked ty check`: All checks passed.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_peeringmanager_client_settings | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_client_settings.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |
| test_peeringmanager_declaration | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_declaration.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |
| test_peeringmanager_apply | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_apply.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |

## Chunk: Phase 4: User Story 2 - The plan carries type checks from the live Peering Manager schema

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T019 | ✅ done | |
| T020 | ✅ done | |

Decisions worth flagging: the fingerprint test removes `affiliated` from the request component (it becomes read-only), a change that the plan consumes; a change to a nullable property's `required` does not change what Sync consumes, so it was not used.
Lint and format: `uv run --locked ruff check .`, `ruff format --check .` and `PYTHONPATH=<sync> uv run --locked ty check` pass in `adapters/peeringmanager`.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_peeringmanager_destination_schema | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_destination_schema.py | 2026-12-08T22:23:03Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 6 passed, 1 warning in 0.20s |

## Chunk: Phase 5: User Story 3 - Peering Manager as a source reads every page

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T021 | ✅ done | |

Decisions worth flagging: none; the source reads through the same `list_records` of the destination base (FR-022).
Lint and format: `uv run --locked ruff check .`, `ruff format --check .` and `PYTHONPATH=<sync> uv run --locked ty check` pass in `adapters/peeringmanager`.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_peeringmanager_source_pages | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_source_pages.py | 2026-12-08T22:23:11Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 2 passed, 1 warning in 0.13s |

## Chunk: Phase 6: User Story 4 - NetBox and Nautobot read their destination schema (NetBox)

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T022 | ✅ done | |

Decisions worth flagging: NetBox sends a v2 token (`nbt_`) as `Bearer`, a v1 token as `Token`. Version 1.1.0; the lock records `genericrestapi` as a `directory` source, which no Sync version installs yet (research R1). The whole NetBox suite passes (92 tests).
Lint and format: `uv run --locked ruff check .`, `ruff format --check .` and `PYTHONPATH=<sync> uv run --locked ty check` pass in `adapters/netbox`.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_netbox_destination_schema | unit | cd adapters/netbox && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_netbox_destination_schema.py | 2026-12-08T22:23:42Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 4 passed, 1 warning in 0.14s |

## Chunk: Phase 6: User Story 4 - NetBox and Nautobot read their destination schema (Nautobot)

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T023 | ✅ done | |

Decisions worth flagging: Nautobot reads `api/swagger.json`; its fixture is written by hand (no published document). Version 1.1.0; the lock records `genericrestapi` as a `directory` source. The whole Nautobot suite passes (69 tests).
Lint and format: `uv run --locked ruff check .`, `ruff format --check .` and `PYTHONPATH=<sync> uv run --locked ty check` pass in `adapters/nautobot`.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_nautobot_destination_schema | unit | cd adapters/nautobot && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_nautobot_destination_schema.py | 2026-12-08T22:23:42Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 3 passed, 1 warning in 0.13s |

## Chunk: Phase 7: User Story 5 - The lead runs the example against the live systems

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T024 | ✅ done | |

Decisions worth flagging: the quickstart names the stored credential of the example (`peering-manager-demo`) and the check of the slug transforms (critique P3). The live steps themselves wait for the lead (tasks.md, W1 and W2).
Lint and format: `uv run --locked ruff check .`, `ruff format --check .` and `PYTHONPATH=<sync> uv run --locked ty check` pass in `adapters/peeringmanager`.

No new or modified tests in this chunk.

## Chunk: Phase 8: Polish and release rules

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T025 | ✅ done | |
| T026 | ✅ done | |
| T027 | ✅ done | |
| T028 | ✅ done | |
| T029 | ✅ done | |

Decisions worth flagging:
- Versions, equal in `pyproject.toml` and the declaration: genericrestapi 1.1.0, peeringmanager 1.2.0, webex 1.1.1,
  netbox 1.1.0, nautobot 1.1.0. Each lock was updated with its version; the four dependents were locked again after
  `genericrestapi` gained its development group.
- Changelog fragments: two for genericrestapi (new `changelog/` directory), two for peeringmanager, one for webex, two
  each for netbox and nautobot.
- The README states that four locks now record a `directory` source, and describes the destination adapters.
- `development/trim_openapi.py` is exempt from `INP001` with a file-level comment: it is a standalone script.
- The Sync worktree moved during the run, from `ce6da46eb` to `9c9b10a70`; the full run below is against
  `9c9b10a70`.
Lint and format: in each of the five adapters, `uv run --locked ruff check .`: All checks passed; `ruff format --check
.`: already formatted; `PYTHONPATH=<sync> uv run --locked ty check`: All checks passed. `development/trim_openapi.py`:
ruff check and format pass with the root configuration.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | Sync worktree at 9c9b10a70; Python 3.11.8; macOS | 113 passed, 1 warning in 0.18s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 28 passed, 1 warning in 0.23s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 146 passed, 2 skipped, 2 warnings in 1.59s |
| netbox suite | unit | cd adapters/netbox && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 92 passed, 1 warning in 0.46s |
| nautobot suite | unit | cd adapters/nautobot && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 69 passed, 1 warning in 0.18s |

## Chunk: Phase 9: Rework after the critique and the decision of the product owner (2026-12-08)

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T030 | ✅ done | |
| T031 | ✅ done | |
| T032 | ✅ done | |
| T033 | ✅ done | |
| T034 | ✅ done | |
| T035 | ✅ done | |
| T036 | ✅ done | |
| T037 | ✅ done | |
| T038 | ✅ done | |
| T039 | ✅ done | |
| T040 | ✅ done | |

Decisions worth flagging:
- The shared code moved, with `git mv`, from `genericrestapi` to the new adapter project `djangorestapi` 1.0.0
  (`DjangorestapiAdapter`, `DjangorestapiModel`, declaration with the role `source` only). Peering Manager subclasses
  it; its lock records `djangorestapi` and `genericrestapi` as `directory` sources.
- NetBox and Nautobot are back to their state of PR #1 (`git checkout 6e251f3 -- adapters/netbox adapters/nautobot`),
  versions 1.0.1; their OpenAPI documents stay as reader fixtures of `djangorestapi`.
- Empty text rule (P1): reads take `""` as `null`; a write of `null` to a non-nullable text property sends `""`, from
  the OpenAPI document read once for each adapter instance. The second-plan test fails when the rule is turned off
  (checked by hand), so it tests the rule.
- E11: basic authentication with a stored credential is refused with the reason `credentials`.
- E4: `MissingDestinationIdError` and `StaleDestinationIdError` (with the HTTP error as its cause).
- E7: `bearer` removed from the client.
- The background `/code-review` started on the earlier diff before this rework; the review phase reviews the final
  diff.
- The Sync worktree moved to `57e469049` during the run; the run below is against it.
Lint and format: in genericrestapi, djangorestapi, peeringmanager and webex, `ruff check`, `ruff format --check` and
`ty check` (with `PYTHONPATH`) pass; NetBox and Nautobot are unchanged and pass too.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| djangorestapi suite (test_http_client, test_openapi_reader, test_djangorestapi_destination) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 79 passed, 1 warning in 0.30s |
| peeringmanager suite (test_peeringmanager_apply with the second-plan test, and the others) | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 29 passed, 1 warning in 0.48s |
| genericrestapi suite (test_genericrestapi_reference_conversion) | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 41 passed, 1 warning in 0.41s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 146 passed, 2 skipped, 2 warnings in 2.43s |
| netbox suite (unchanged from PR #1) | unit | cd adapters/netbox && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 88 passed, 1 warning in 3.49s |
| nautobot suite (unchanged from PR #1) | unit | cd adapters/nautobot && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 66 passed, 1 warning in 0.85s |

## Chunk: Phase 10: Findings of the medium review (3e32008..4d597a2), in `djangorestapi`

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T041 | ✅ done | |
| T042 | ✅ done | |
| T043 | ✅ done | |
| T044 | ✅ done | |
| T045 | ✅ done | |
| T046 | ✅ done | |
| T047 | ✅ done | |
| T048 | ✅ done | |

Decisions worth flagging:
- Finding 5: lazy imports, not a higher `sync_versions`. 3.0.0a7 is published without spec 036 and the Sync checkout
  reports 3.0.0a7, so 3.0.0a8 could neither be locked nor installed on the checkout (research R19, tasks W5).
- Finding 2 changes FR-013: outside a stored credential, the schema read resolves the address and the token as the
  runtime client does, the environment included outside a registered run.
- The lazy-import test inspects the modules' top-level imports: Sync's own package imports `infrahub_sync.plan.models`,
  so a subprocess that hides those modules cannot load Sync at all.
Lint and format: `ruff check`, `ruff format` and `ty check` (with `PYTHONPATH`) pass in genericrestapi, djangorestapi,
peeringmanager and webex.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| djangorestapi suite (new tests in test_openapi_reader, test_djangorestapi_destination, test_http_client) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 89 passed, 1 warning in 0.29s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 29 passed, 1 warning in 0.55s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 41 passed, 1 warning in 0.36s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 146 passed, 2 skipped, 2 warnings in 1.93s |

## Chunk: Phase 11: Findings of the final review (3e32008..1f04e13)

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T049 | ✅ done | |

Decisions worth flagging: research R20. The lint loop of the earlier chunks read the last line of `ruff check -q`,
which can be blank and hide findings; the final check below uses the exit code of `ruff check` and `ruff format
--check` in genericrestapi, djangorestapi, peeringmanager, webex, netbox and nautobot: all 0.
Lint and format: exit code 0 everywhere; `ty check` (with `PYTHONPATH`): All checks passed in the four changed
adapters.

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| djangorestapi suite (final-review tests) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 95 passed, 1 warning in 0.28s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 41 passed, 1 warning in 0.15s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 29 passed, 1 warning in 0.31s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 146 passed, 2 skipped, 2 warnings in 1.65s |

## Review

Review mode: command (/code-review)
Why not a full review: n/a. Three reviews ran at the medium level: on 3e32008..02d259f (finished after the
restructure; its 8 findings were carried into `djangorestapi` as Phase 10), on 3e32008..4d597a2 (superseded), and on
the final range before Phase 11, 3e32008..1f04e13 (8 findings). The Phase 11 fixes were tested but not reviewed again.

| Severity | File | Line | Summary | Fixed or deferred |
|----------|------|------|---------|-------------------|
| important | djangorestapi/openapi.py | 118 | A `BlankEnum` branch made a choice nullable, so clearing it sent `null` | Fixed (T049) |
| important | djangorestapi/adapter.py | 269 | The source read ignored `response_key_pattern` | Fixed (T049); the `requests` exception is kept (critique E1) |
| important | djangorestapi/adapter.py | 277 | An empty-text identifier lost its key | Fixed (T049) |
| nit | djangorestapi/adapter.py | 286 | A failed fetch of the OpenAPI document during an apply looks like a refused write | Deferred |
| nit | djangorestapi/adapter.py | 311 | A single-value relationship with several peers wrote the first | Fixed (T049) |
| nit | djangorestapi/openapi.py | 393 | Basic authentication without credentials was sent unauthenticated | Fixed (T049) |
| nit | genericrestapi/adapter.py | 212 | A peer id of 0 is dropped | Deferred: pinned as a blank entry by an existing test |
| nit | djangorestapi/testing.py | 51 | Misplaced docstring | Fixed (T049) |
| first review, 8 findings | djangorestapi | — | Basic authentication; runtime resolution of url and token; ambiguous and missing identity peers in verify (2); Sync version range; CA bundle path; update without an id; `next` path prefix | All fixed (Phase 10, T041 to T048); the version range by lazy imports (research R19) |
