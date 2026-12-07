# Implementation Plan: Adapters reuse each other's code without copies, each with its own lock

**Branch**: `001-adapters-workspace` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `dev/specs/001-adapters-workspace/spec.md`

## Summary

`peeringmanager` and `webex` stop carrying a copy of the Generic REST code. Each depends on `adapters/genericrestapi`
by a path dependency, and its own lock records it as a `directory` source (research R1). `genericrestapi` declares
`cache-keys`, so a change to its code reaches the adapters that depend on it without a version change (R2). The
out-of-date text about adapter files and builds is reworded across the repository (R8). A release script with unit
tests, and a GitHub Actions workflow with a manual trigger, lock the adapters against a Sync release, test them and tag
the changed ones (R4 to R6). The README explains both kinds of reuse (R7).

The Sync part (FR-008 to FR-012d) changes `opsmill/infrahub-sync`. It is specified in
[`contracts/sync-install-rules.md`](./contracts/sync-install-rules.md) and is **not implemented in this run**: another
run is changing the same code tonight (PR #465 of `opsmill/infrahub-sync`), and the advisor decided to leave it
blocked (see [`overnight-2026-12-07.md`](./overnight-2026-12-07.md), decision 1).

## Technical Context

**Language/Version**: Python `>=3.11,<3.14` (each adapter's `requires-python`); the release script too.

**Primary Dependencies**: uv (locks, path sources, `cache-keys`); hatchling (build backend of each adapter);
`infrahub-sync` `>=3.0.0a1,<4`; `packaging` for the release script's version ordering.

**Storage**: files and Git tags only.

**Testing**: pytest in each adapter project, run with `PYTHONPATH` pointing to an `opsmill/infrahub-sync` checkout
with registered-adapter support (`2efb2cdaa` tonight); pytest for the release script with temporary Git repositories.

**Target Platform**: developer computers (macOS, Linux) and GitHub Actions `ubuntu-latest`.

**Project Type**: a repository of ten independent Python projects, plus one development tool.

**Performance Goals**: none beyond the current test times.

**Constraints**:

- No lock shared by several adapters (FR-001); no `editable` or `virtual` source in an adapter lock (FR-008).
- No write to `opsmill/infrahub-sync` in this run.
- No tag pushed in this run; the workflow runs with a dry run by default.
- Sync keeps one checksum for each adapter name and version, so changed source needs a new version (research R9).
- The repository has no CI, and the workflow of FR-015 only runs once it is on the default branch.

**Scale/Scope**: ten adapters; two of them (`peeringmanager`, `webex`) gain a dependency on a third.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|---|---|---|
| I. One adapter, one project | Each adapter keeps its directory, declaration, package and tests. `peeringmanager` and `webex` import `genericrestapi` through a declared dependency, which Principle I allows "through a declared dependency (Principle III)". | Pass |
| II. Sync provides its libraries | No library that Sync provides is added. The new dependency is an adapter of this repository. Each lock is updated in the same commit as its `pyproject.toml`. | Pass |
| III. Shared adapter code has one source | The two copies are removed; the code lives in `genericrestapi` only. | Pass |
| IV. Credentials and settings are declared | No declaration changes. The release workflow uses the `GITHUB_TOKEN` of the run only. | Pass |
| V. Tests with locked dependencies | Each adapter's tests run with `uv run --locked` on 3.11, 3.12 and 3.13; the release script has its own tests. | Pass, with the exception under Complexity Tracking |
| VI. Each adapter is released on its own | The release script tags `<name>/v<version>`, never publishes to PyPI, and refuses a tag when the version is already tagged. Each adapter whose checksummed files change gets a new version in this pull request (research R9). | Pass |
| Development workflow | Changelog fragments for `peeringmanager` and `webex` (FR-018); out-of-date text removed (FR-006). | Pass |

Re-check after Phase 1: unchanged.

## Project Structure

### Documentation (this feature)

```text
dev/specs/001-adapters-workspace/
├── spec.md
├── plan.md                     # this file
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── adapter-dependency.md   # how one adapter depends on another (this repository)
│   ├── release-script.md       # command line of the release script and its workflow
│   └── sync-install-rules.md   # FR-008 to FR-012d, for the later opsmill/infrahub-sync pull request
├── checklists/requirements.md
├── overnight-2026-12-07.md     # log of tonight's run
└── tasks.md                    # /speckit-tasks
```

### Source Code (repository root)

```text
adapters/
├── genericrestapi/
│   └── pyproject.toml                      # + [tool.uv] cache-keys
├── peeringmanager/
│   ├── pyproject.toml                      # + dependency and [tool.uv.sources] path
│   ├── uv.lock                             # + infrahub-sync-genericrestapi, directory source
│   ├── infrahub_sync_peeringmanager/
│   │   ├── adapter.py                      # imports infrahub_sync_genericrestapi.adapter
│   │   └── genericrestapi.py               # removed
│   ├── tests/test_peeringmanager_client_settings.py   # import changed, assertions unchanged
│   └── changelog/+depends-on-genericrestapi.changed.md
├── webex/                                  # the same changes as peeringmanager
└── */pyproject.toml, *.py, README.md, changelog/*   # out-of-date text reworded; versions raised where the
                                                    # checksummed files changed (research R9)
development/adapter_release/
├── pyproject.toml, uv.lock
├── adapter_release.py                      # lock, test, changed, tag
└── tests/
.github/workflows/release-adapters.yml      # manual trigger, dry run by default
README.md                                   # dependencies between adapters, reuse outside OpsMill, release
ruff.toml                                   # comment reworded
```

**Structure Decision**: the existing layout is kept. The release script gets its own project, with its own lock, as
every project of this repository does.

## Complexity Tracking

| Exception | Why needed | Simpler alternative rejected because |
|---|---|---|
| An install of `peeringmanager` or `webex` from this branch is refused by Sync until FR-008 lands in `opsmill/infrahub-sync` | The copies must go (FR-004), and the Sync part is blocked tonight | Keeping the copies until Sync changes would leave FR-004 and User Story 1 undone |
| The release workflow is not run before merge | GitHub runs a manual workflow only from the default branch | Adding a pull request trigger would add CI to this repository, which the spec does not ask for |
