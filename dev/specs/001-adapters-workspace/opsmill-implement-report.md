# Implement report: spec 001, adapters reuse each other's code without copies

**Status: INCOMPLETE.** Three tasks (T012, T013, T016) are blocked on purpose: they change `opsmill/infrahub-sync`,
where another run changes the same code (advisor decision 1). Every other task is done and has local-pass evidence.

- Spec directory: `dev/specs/001-adapters-workspace`
- Base commit: `785202f`; head commit: `7844232` before this report
- Run: unattended, evening of 2026-12-07; implementation from about 16:45 to 18:00 UTC

## Chunk ledger

| Chunk | Tasks | ✅ / ⚠️ / ❌ | Commits | Flagged |
|---|---|---|---|---|
| 1. Setup | T001 | 1 / 0 / 0 | `214a1ec` | ty fails in test files of aci, msgraphsync and netbox before any change, because they import Sync modules that the locked `infrahub-sync` 3.0.0a6 lacks |
| 2. Foundational | T002 | 1 / 0 / 0 | `1b8fa98` | none |
| 3. User Story 1 | T003-T011 | 9 / 0 / 0 | `918d087`, fixup `8f12d58` | quickstart step 1 needed `--exclude-dir=.venv` (fixed by the orchestrator) |
| 4. User Story 2 | T014 (T012, T013 blocked) | 1 / 0 / 0 | `5538161` | none |
| 5. User Story 3 | T015 (T016 blocked) | 1 / 0 / 0 | `cacf733` | none |
| 6. User Story 4 | T017-T022 | 6 / 0 / 0 | `ccb3c2e`, `b4b1d6d`, `5ce9f51` | `lock` and `test` were only tested against a fake `uv`; the orchestrator then ran them with the real `uv` on a scratch clone |
| 7. User Story 5 | T023-T028 | 6 / 0 / 0 | `a919ee1` | three out-of-date texts that the search terms miss; two fixed in chunk 8, the third (links to pages that do not exist) is under Risks |
| 8. Polish | T029-T032 + item E | 5 / 0 / 0 | `e34a9d3`, `9fa82b4`, `3a348ad` | all ten versions raised, because every adapter's checksummed files changed (comments included) |
| Review fixes | findings 1-15, A-C | 17 / 1 / 0 | `26f455a`, `7844232` | finding 10 partly verified (see Risks) |

## Tasks not completed

- T012, T013 (User Story 2) and T016 (User Story 3): **BLOCKED**, not started. They implement
  [contracts/sync-install-rules.md](./contracts/sync-install-rules.md) in `opsmill/infrahub-sync`.

## Local-pass evidence

All runs used `PYTHONPATH` set to an export of `opsmill/infrahub-sync` at `2efb2cdaa`
(`/private/tmp/claude-503/s/914787415839/scratchpad/sync-2efb2cdaa`) for the adapters, and environments outside the
repository.

| Test id | Type | Run command | Passed at (ISO 8601) | Environment context | Verbatim pass line |
|---|---|---|---|---|---|
| `adapters/peeringmanager/tests/test_peeringmanager_client_settings.py` (13 tests, import changed by T008) | unit | `uv run --locked --python 3.11 pytest -p no:cacheprovider -vv tests/test_peeringmanager_client_settings.py` (in `adapters/peeringmanager`) | 2026-12-07T16:54:54Z | Sync export `2efb2cdaa` | `13 passed, 1 warning in 0.14s` |
| same, full suites of all ten adapters after every change (T031) | unit | `uv run --locked --python <3.11/3.12/3.13> pytest -p no:cacheprovider` per adapter | 2026-12-07T17:19:15Z, 17:19:40Z, 17:20:57Z | Sync export `2efb2cdaa` | e.g. `13 passed in 3.34s` (peeringmanager 3.13); every suite equals the baseline |
| `development/adapter_release/tests/test_release.py` (68 tests, new) | unit | `uv run --locked --python 3.11 pytest` (in `development/adapter_release`) | 2026-12-07T17:54:37Z | temporary Git repositories, fake and real `uv` | `68 passed in 23.07s` |
| same | unit | `... --python 3.12 pytest` | 2026-12-07T17:55:01Z | same | `68 passed in 22.58s` |
| same | unit | `... --python 3.13 pytest` | 2026-12-07T17:55:24Z | same | `68 passed in 22.39s` |

The node IDs of the 68 tests and their `PASSED` lines are in the run logs of the chunk-6 and fix subagents, listed in
the overnight log. The release workflow `.github/workflows/release-adapters.yml` was checked with `actionlint` only:
GitHub runs a manual workflow only from the default branch.

## Review findings

Review mode: command (/code-review), at its `xhigh` level, over `785202f..3a348ad`.

| Severity | File | Summary | Outcome |
|---|---|---|---|
| important | workflow:49 | dry run fails on a private repository (`ls-remote` without credentials) | fixed: `--local-tags` |
| important | release.py:423 | tags created without `--push` are never pushed later | fixed |
| important | release.py:423 | `tag` hangs where `tag.gpgsign=true` | fixed: lightweight tags, stdin closed |
| important | workflow:104 | tags on unmerged commits | fixed: default-branch check in the workflow and the script |
| important | release.py:413 | any results file is trusted | fixed: commit, uncommitted paths and Python versions recorded and checked |
| important | release.py:347 | a failed `uv lock` is not recorded | fixed: `lock --output`, `error` row |
| important | release.py:155 | non-`directory` local sources pass | fixed: `error` |
| important | release.py:168 | invalid or lower versions are tagged | fixed: `error` |
| important | release.py:419 | `tag --json` is not JSON | fixed |
| important | workflow:109 | write token left in `.git/config` | fixed in part: see Risks |
| important | webex and peeringmanager declarations | `sync_versions` admits Sync versions that refuse them | deferred by advisor decision 4; in Blocked |
| nit | release.py:333 | table ends without a blank line | fixed |
| nit | release.py:227 | paths with spaces | fixed: `-z` |
| nit | release.py:173 | malformed files give a traceback | fixed: `error` row or exit 2 |
| nit | release.py:194 | cache-keys coverage not checked | fixed |
| (cut) | peeringmanager changelog | contradicting fragment | fixed |
| (cut) | release.py | exit 0 when nothing tagged because of blocks | fixed: exit 1 |
| (cut) | workflow | artifact holds every lock | fixed: changed locks only |

## Autonomous decisions

The full list, with the options considered, is in [overnight-2026-12-07.md](./overnight-2026-12-07.md), section
"Advisor decisions":

1. Only this repository is changed tonight; the Sync part is blocked.
2. Design points of the plan: the wide reading of FR-006, a script with tests, a README section on reuse.
3. All ten versions raised (`1.1.0` for `peeringmanager` and `webex`, `1.0.1` for the others), because Sync keeps
   one checksum for each name and version.
4. Review triage: `sync_versions` unchanged; every other important finding fixed.

Also decided by the orchestrator: quickstart step 1 fixed directly (`8f12d58`); the release script was checked with
the real `uv` on a scratch clone, because the subagent tests used a fake one.

## Suggested next steps

1. Implement T012, T013 and T016 in `opsmill/infrahub-sync` after PR #465 settles, and change spec 031 to one lock
   per adapter.
2. Before the first tag of `peeringmanager` and `webex`, raise the lower bound of their `sync_versions` and of their
   `infrahub-sync` dependency.
3. After merge, run the release workflow once with `push-tags` false to check it on GitHub.
