# Implementation report: Peering Manager as a Sync destination, through a Django REST Framework adapter base

- Spec directory: `dev/specs/002-peeringmanager-destination`
- Base commit: `3e32008` | Head commit: the commit that adds Phase 13, after `5079d94`
- Status: DONE. Every task is ticked, every new or changed test has a passing run, and a review took place.
- Sync worktree: `write-non-infrahub-destinations`, read at `ce6da46eb`; the last runs are against `7f2b9261f`.

## Chunk-by-chunk ledger

| Chunk | Tasks | ✅ / ⚠️ / ❌ | Commits | Decisions flagged |
|---|---|---|---|---|
| Phase 1: Setup (recorded documents) | 4 | 4 / 0 / 0 | `be30ff3` | Fixtures cut down with `development/trim_openapi.py`; the Nautobot document is written by hand |
| Phase 2: Foundational (shared code, first in `genericrestapi`) | 9 | 9 / 0 / 0 | `32a304f`, `6d96ac6` | Critique E2 (schema read raises only `DestinationSchemaReadError`); ruff and ty added to `genericrestapi` |
| Phase 3: User Story 1 (Peering Manager destination) | 5 | 5 / 0 / 0 | `35a1961` | Declaration with the destination role; version 1.2.0 |
| Phase 4: User Story 2 (schema read of the 1.11.1 document) | 2 | 2 / 0 / 0 | `d179cf0` | Fingerprint test on a consumed change |
| Phase 5: User Story 3 (source pages) | 1 | 1 / 0 / 0 | `9ce9f2f` | |
| Phase 6: NetBox and Nautobot | 2 | done, then removed | `e0bd29e`, reverted in `4d597a2` | Product owner's decision: out of this delivery |
| Phase 7: quickstart | 1 | 1 / 0 / 0 | `e890da3` | |
| Phase 8: Polish (versions, fragments, README) | 5 | 5 / 0 / 0 | `02d259f` | |
| Phase 9: rework after the critique and the product owner's decision | 11 | 11 / 0 / 0 | `4d597a2` | New adapter `djangorestapi` 1.0.0; NetBox and Nautobot back to PR #1; P1, E10, E1, E4, E7, E11 |
| Phase 10: findings of the first medium review | 8 | 8 / 0 / 0 | `1f04e13` | Lazy imports instead of a higher `sync_versions` (research R19) |
| Phase 11: findings of the final review | 1 | 1 / 0 / 0 | `0e9a739` | Two nits deferred then, fixed in Phases 12 and 13 (research R20, R22) |
| After the report: registered schema read, document drift | — | — | `cd9e26a` | Review finding 2 corrected (below) |
| Phase 12: the nine findings of the last review, none deferred | 1 | 1 / 0 / 0 | `5079d94` | Each fix's test fails with the fix reverted; ty clean without the Sync checkout (research R21) |
| Phase 13: the deferred findings | 1 | 1 / 0 / 0 | the commit after `5079d94` | Document failure, peer id 0, E5, E6, E8, E9; each test fails with its fix reverted (research R22) |

## Tasks not completed

None. Items that wait for the lead, outside the task list (tasks.md, "Waiting for the lead"):

- W1: the live quickstart against the Peering Manager demo. It needs Sync spec 031 T281, and a Sync version that accepts a
  `directory` source (spec 001 FR-008).
- W2: the NetBox and Nautobot schema read, a follow-up after FR-008.
- W4: a public reader of the destination token in Sync.
- W5: raise `sync_versions` once a Sync release holds spec 036.

## Local-pass evidence

| Test id | Type (unit/integration/e2e) | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---------|-----------------------------|-------------|----------------------|---------------------|--------------------|
| test_http_client | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_http_client.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_openapi_reader | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_openapi_reader.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_drf_destination | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_drf_destination.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_genericrestapi_reference_conversion | unit | cd adapters/genericrestapi && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_genericrestapi_reference_conversion.py | 2026-12-08T22:21:45Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | ======================== 96 passed, 1 warning in 0.16s ========================= (the four files together) |
| test_peeringmanager_client_settings | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_client_settings.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |
| test_peeringmanager_declaration | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_declaration.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |
| test_peeringmanager_apply | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_apply.py | 2026-12-08T22:22:41Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 20 passed, 1 warning in 0.14s (the three files together) |
| test_peeringmanager_destination_schema | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_destination_schema.py | 2026-12-08T22:23:03Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 6 passed, 1 warning in 0.20s |
| test_peeringmanager_source_pages | unit | cd adapters/peeringmanager && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_peeringmanager_source_pages.py | 2026-12-08T22:23:11Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 2 passed, 1 warning in 0.13s |
| test_netbox_destination_schema | unit | cd adapters/netbox && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_netbox_destination_schema.py | 2026-12-08T22:23:42Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 4 passed, 1 warning in 0.14s |
| test_nautobot_destination_schema | unit | cd adapters/nautobot && PYTHONPATH=<sync 036 worktree> uv run --locked pytest -p no:cacheprovider tests/test_nautobot_destination_schema.py | 2026-12-08T22:23:42Z | Sync worktree write-non-infrahub-destinations at ce6da46eb; Python 3.11.8; macOS | 3 passed, 1 warning in 0.13s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | Sync worktree at 9c9b10a70; Python 3.11.8; macOS | 113 passed, 1 warning in 0.18s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 28 passed, 1 warning in 0.23s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 146 passed, 2 skipped, 2 warnings in 1.59s |
| netbox suite | unit | cd adapters/netbox && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 92 passed, 1 warning in 0.46s |
| nautobot suite | unit | cd adapters/nautobot && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:25:02Z | same | 69 passed, 1 warning in 0.18s |
| djangorestapi suite (test_http_client, test_openapi_reader, test_djangorestapi_destination) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 79 passed, 1 warning in 0.30s |
| peeringmanager suite (test_peeringmanager_apply with the second-plan test, and the others) | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 29 passed, 1 warning in 0.48s |
| genericrestapi suite (test_genericrestapi_reference_conversion) | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 41 passed, 1 warning in 0.41s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 146 passed, 2 skipped, 2 warnings in 2.43s |
| netbox suite (unchanged from PR #1) | unit | cd adapters/netbox && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 88 passed, 1 warning in 3.49s |
| nautobot suite (unchanged from PR #1) | unit | cd adapters/nautobot && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:35:09Z | Sync worktree at 57e469049; Python 3.11.8; macOS | 66 passed, 1 warning in 0.85s |
| djangorestapi suite (new tests in test_openapi_reader, test_djangorestapi_destination, test_http_client) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 89 passed, 1 warning in 0.29s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 29 passed, 1 warning in 0.55s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 41 passed, 1 warning in 0.36s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:38:58Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 146 passed, 2 skipped, 2 warnings in 1.93s |
| djangorestapi suite (final-review tests) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 95 passed, 1 warning in 0.28s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 41 passed, 1 warning in 0.15s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 29 passed, 1 warning in 0.31s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:44:11Z | same | 146 passed, 2 skipped, 2 warnings in 1.65s |

| djangorestapi suite (registered-read test) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:49:32Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 95 passed, 1 warning in 0.18s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T22:49:32Z | same | 29 passed, 1 warning in 0.25s |

| djangorestapi suite (Phase 12 tests) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 99 passed, 1 warning in 0.16s |
| genericrestapi suite (peer id 0 test) | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | same | 42 passed, 1 warning in 0.14s |
| peeringmanager suite | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | same | 29 passed, 1 warning in 0.36s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | same | 146 passed, 2 skipped, 2 warnings in 1.55s |
| netbox suite (unchanged) | unit | cd adapters/netbox && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | same | 88 passed, 1 warning in 0.58s |
| nautobot suite (unchanged) | unit | cd adapters/nautobot && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:05:33Z | same | 66 passed, 1 warning in 0.31s |

| djangorestapi suite (Phase 13 tests) | unit | cd adapters/djangorestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:09:59Z | Sync worktree at 7f2b9261f; Python 3.11.8; macOS | 105 passed, 1 warning in 0.68s |
| peeringmanager suite (E9 tests) | unit | cd adapters/peeringmanager && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:09:59Z | same | 32 passed, 1 warning in 0.24s |
| genericrestapi suite | unit | cd adapters/genericrestapi && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:09:59Z | same | 42 passed, 1 warning in 0.16s |
| webex suite | unit | cd adapters/webex && PYTHONPATH=<sync> uv run --locked pytest -p no:cacheprovider | 2026-12-08T23:09:59Z | same | 146 passed, 2 skipped, 2 warnings in 1.43s |

Rows of the earlier chunks name test files that later moved from `genericrestapi` to `djangorestapi` (Phase 9); the
last rows are the runs of the final code.

## Review findings

Review mode: command (/code-review)

Three medium reviews were started: on 3e32008..02d259f (its 8 findings were carried into `djangorestapi` as Phase 10),
on 3e32008..4d597a2 (started, result not received), and on 3e32008..1f04e13, the final range before Phase 11 (8
findings, table below). The Phase 11 fixes and the registered-read fix after the report were tested but not reviewed
again.

| Severity | File | Line | Summary | Fixed or deferred |
|----------|------|------|---------|-------------------|
| important | djangorestapi/openapi.py | 118 | A `BlankEnum` branch made a choice nullable, so clearing it sent `null` | Fixed (T049) |
| important | djangorestapi/adapter.py | 269 | The source read ignored `response_key_pattern` | Fixed (T049); the `requests` exception is kept (critique E1) |
| important | djangorestapi/adapter.py | 277 | An empty-text identifier lost its key | Fixed (T049) |
| nit | djangorestapi/adapter.py | 286 | A failed fetch of the OpenAPI document during an apply looks like a refused write | Fixed (Phase 13): a schema-read failure before any write |
| nit | djangorestapi/adapter.py | 311 | A single-value relationship with several peers wrote the first | Fixed (T049) |
| nit | djangorestapi/openapi.py | 393 | Basic authentication without credentials was sent unauthenticated | Fixed (T049) |
| nit | genericrestapi/adapter.py | 212 | A peer id of 0 is dropped | Fixed (Phase 12); the pinned test now checks an empty object |
| nit | djangorestapi/testing.py | 51 | Misplaced docstring | Fixed (T049) |
| first review, 8 findings | djangorestapi | — | Basic authentication; runtime resolution of url and token; ambiguous and missing identity peers in verify (2); Sync version range; CA bundle path; update without an id; `next` path prefix | All fixed (Phase 10, T041 to T048); the version range by lazy imports (research R19) |

### The nine findings of the last review (lead's list), all fixed

| # | Finding | Fix and test (each test fails with its fix reverted) |
|---|---|---|
| 1 | Blank-only choices | "allows blank" and "allows null" tracked apart; `test_a_blank_only_choice_is_not_nullable_and_clears_with_the_empty_text` |
| 2 | Lookup filters | only the query parameters that the list operation declares; a 400 reads the whole list; `test_a_filter_that_the_list_operation_does_not_declare_is_not_sent`, `test_a_lookup_refused_with_400_reads_the_whole_list` |
| 3 | `_planned_record` | catches `PeerAmbiguousError` and `PeerNotFoundError`; `test_verify_reports_a_create_whose_identity_peer_is_ambiguous_as_differs` |
| 4 | Empty-text identifiers | never dropped; `test_an_identifier_that_holds_the_empty_text_keeps_its_value` |
| 5 | `next` path prefix | put back; `test_a_next_address_without_the_path_prefix_of_a_proxy_gets_it_back` |
| 6 | `response_key_pattern` | honoured, errors pass through (E1); `test_the_source_read_honours_the_response_key_pattern` |
| 7 | Destination settings | documented in the README and the example (url, and a stored credential or `token`); the environment is not resolved, because that would send a stored credential's token to an address from the worker's environment; `test_a_package_read_never_takes_the_address_or_the_token_from_the_environment` |
| 8 | ty and the version range | ty clean with the locked 3.0.0a6 wheel (local `PeerResolver` Protocol, run-time imports in tests); `sync_versions` stays `>=3.0.0a1,<4` because no published Sync holds spec 036 |
| 9 | `testing.py` docstring | moved (text only, no test) |

The eight findings of the first review are fixed, each with a test (research R19).

Critique findings E5, E6, E8 and E9 are fixed too (Phase 13, research R22). No finding is deferred.

## Autonomous decisions

- The code was drafted while the critique subagent ran (it ended twice without a report), then checked and committed
  chunk by chunk after the base commit, so the review covered all of it.
- The critique ran in-process in extension mode (verdict PROCEED); the subagent's report arrived later, and its
  findings were applied as the lead and the product owner decided (critique addendum).
- The shared code is the adapter `djangorestapi` (role `source` only), decided by the product owner. NetBox and
  Nautobot are unchanged.
- `genericrestapi` keeps version 1.1.0, because it holds one fix that both adapters built on it need (a list of peer
  ids) and the split of its client settings. Its ruff and ty set-up stays. Webex gets 1.1.1, because its lock records
  the new `genericrestapi`.
- Empty text and null (research R18). The second-plan test fails when the rule is turned off.
- Lazy imports of the Sync contract, instead of a higher `sync_versions` (research R19).
- Review finding 2, corrected after the report: the schema read resolves the address and the credentials as a
  registered run does, from the settings only. A configuration package carries no registered-run mark (Sync sets it
  only on a run's settings, `configuration/runtime.py:145-149`), so reading the environment there, as the first fix
  did, would have sent a stored credential's token to an address from the worker's environment. The read now sets the
  mark itself; a test checks that the environment is not read.
- Lazy imports checked: Peering Manager loads on the locked 3.0.0a6 wheel without the Sync checkout.
- `sync_versions` is `>=3.0.0a1,<4` in `djangorestapi` and `peeringmanager`, unchanged: the spec 036 contract is in no
  published Sync release (3.0.0a7 is published without it). Peering Manager's declaration field is the real gate.
- NetBox's `ty check` without the Sync checkout reports 2 unresolved imports in `tests/test_netbox_benchmark_changes.py`;
  that file is unchanged from PR #1. With the Sync checkout, ty passes.
- The release script finds `djangorestapi` by glob, its `cache-keys` cover its package, and the release script's
  tests pass.
- The constitution is out of date and was not amended: its adapter list lacks `djangorestapi`, and it says every
  adapter except `genericrestapi` runs ruff and ty, which is no longer true. This needs a maintainer's amendment.
- The example drops connections, uses the `bgp/` endpoints of 1.11.1, and computes slugs with transforms. Whether the
  Infrahub source accepts the transformed `slug` field is checked only by the live run (critique P3).
- The adapter reads Sync's private `_DESTINATION_TOKEN`: no public reader exists (W4).
- A reported process slip: commit `4d597a2` was staged with `git add -A -- <explicit paths>`, limited to the named
  paths.
- The lint loop of Phases 8 and 9 could hide Ruff findings; the final check uses exit codes and passes everywhere.

## Suggested next steps

1. Review the branch, then open the stacked pull request on `001-adapters-workspace`.
2. When Sync has T281 and accepts `directory` sources, run the live quickstart (W1).
3. Ask Sync for a public reader of the destination token (W4), and raise `sync_versions` once spec 036 is released
   (W5).
4. Plan the NetBox and Nautobot follow-up with `pynetbox.Api.openapi()` and `pynautobot.Api.openapi()` (W2).
