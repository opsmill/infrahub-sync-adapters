# Tasks: Adapters reuse each other's code without copies, each with its own lock

**Input**: design documents in `dev/specs/001-adapters-workspace/`: [spec.md](./spec.md), [plan.md](./plan.md),
[research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/),
[quickstart.md](./quickstart.md).

**Scope guard for every task and every subagent**: write only inside `/Users/bkohler/automation/opsmill/infrahub-sync-adapters`.
Never write to `opsmill/infrahub-sync` or to `/Users/bkohler/.codex/worktrees/`. Tasks marked **BLOCKED** are not
implemented in this run (advisor decision 1 in [overnight-2026-12-07.md](./overnight-2026-12-07.md)).

**Test command** (research R3): from an adapter directory,
`PYTHONPATH=/private/tmp/claude-503/s/914787415839/scratchpad/sync-2efb2cdaa uv run --locked --python <3.11|3.12|3.13> pytest`.
Use `UV_PROJECT_ENVIRONMENT` outside the repository (for example under the scratchpad) so no environment directory
is left in the repository. The baseline is in the Progress section of the overnight log: every suite passed on the
three versions.

**Tests**: the release script gets unit tests (constitution, Principle V). The adapters keep their existing tests;
the only test change is the import of T008.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story of spec.md (US1 to US5)

## Phase 1: Setup

- [X] T001 Record the lint baseline: for each adapter whose `[dependency-groups] dev` holds `ruff` and `ty` (every
  adapter except `genericrestapi`), run `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and
  `uv run --locked ty check` from `adapters/<name>/`, and write the results under Progress in
  `dev/specs/001-adapters-workspace/overnight-2026-12-07.md`. Fix nothing at this step.

## Phase 2: Foundational (blocks US1)

- [X] T002 Add to `adapters/genericrestapi/pyproject.toml` the table
  `[tool.uv]` with `cache-keys = [{ file = "pyproject.toml" }, { file = "infrahub_sync_genericrestapi/**/*.py" }]`
  and a one-line comment saying that the adapters which depend on this directory rebuild it when its code changes
  (research R2, contract `adapter-dependency.md`). Run `uv lock --check` in `adapters/genericrestapi/`; the lock
  must stay valid with no change.

**Checkpoint**: `genericrestapi` tests still pass on 3.11, 3.12 and 3.13.

## Phase 3: User Story 1 - A maintainer fixes the Generic REST code once (P1) 🎯 MVP

**Goal**: the Generic REST code exists only in `adapters/genericrestapi`; `peeringmanager` and `webex` depend on that
directory (FR-002 to FR-005).

**Independent test**: quickstart steps 1, 2 and 3.

- [X] T003 [P] [US1] In `adapters/peeringmanager/pyproject.toml`: add `"infrahub-sync-genericrestapi"` to
  `[project] dependencies`; add `[tool.uv.sources]` with `infrahub-sync-genericrestapi = { path = "../genericrestapi" }`
  (no `editable`, no workspace, contract `adapter-dependency.md`); replace the comment "The adapter carries its
  shared Generic REST implementation." with one that says the adapter depends on the `genericrestapi` adapter of
  this repository by its directory. Keep the existing comment about `sync_versions`. Remove any per-file lint
  exception that names `genericrestapi.py`, if one exists.
- [X] T004 [P] [US1] Same as T003 in `adapters/webex/pyproject.toml`.
- [X] T005 [P] [US1] Delete `adapters/peeringmanager/infrahub_sync_peeringmanager/genericrestapi.py`, and change the
  import in `adapters/peeringmanager/infrahub_sync_peeringmanager/adapter.py` to
  `from infrahub_sync_genericrestapi.adapter import GenericrestapiAdapter, GenericrestapiModel`.
- [X] T006 [P] [US1] Delete `adapters/webex/infrahub_sync_webex/genericrestapi.py`, and change the import in
  `adapters/webex/infrahub_sync_webex/adapter.py` the same way.
- [X] T007 [US1] Run a plain `uv lock` in `adapters/peeringmanager/` and in `adapters/webex/` (after T002 to T006).
  Check with `git diff adapters/peeringmanager/uv.lock adapters/webex/uv.lock` that the only additions are the
  package `infrahub-sync-genericrestapi` with `source = { directory = "../genericrestapi" }` and the lines that name
  it; no other package changes version. Record the result under Progress in the overnight log.
- [X] T008 [US1] In `adapters/peeringmanager/tests/test_peeringmanager_client_settings.py`, replace
  `import infrahub_sync_peeringmanager.genericrestapi as generic_rest` with
  `import infrahub_sync_genericrestapi.adapter as generic_rest`. Change no assertion. The monkeypatch of
  `RestApiClient` must target the module where `GenericrestapiAdapter` is defined.
- [X] T009 [US1] Search `adapters/webex/tests/` and `adapters/peeringmanager/tests/` for any other reference to the
  removed modules (`infrahub_sync_webex.genericrestapi`, `infrahub_sync_peeringmanager.genericrestapi`) and change
  it the same way, assertions unchanged.
- [X] T010 [US1] Run the tests of `genericrestapi`, `peeringmanager` and `webex` on 3.11, 3.12 and 3.13, and run
  `ruff check`, `ruff format --check` and `ty check` in `peeringmanager` and `webex`. Compare with the baseline:
  the same number of tests must pass. Run quickstart steps 1, 2 and 3 and record the output under Progress.
- [X] T011 [US1] In `README.md`, remove the paragraph that says Peering Manager and Webex each carry a copy of the
  Generic REST module and must be kept in sync, and add a section "Dependencies between adapters" that explains the
  path dependency of contract `adapter-dependency.md`: the `pyproject.toml` lines, why no editable dependency and no
  uv workspace (Sync refuses the `editable` source they produce), and the `cache-keys` that the adapter which is
  depended on declares (FR-007).

**Checkpoint**: commit "Depend on genericrestapi instead of copying it in peeringmanager and webex".

## Phase 4: User Story 2 - An administrator installs Peering Manager from a tag (P1)

**Goal**: Sync installs `peeringmanager` with the `genericrestapi` directory of the same commit (FR-008 to FR-011).

- [ ] T012 [US2] **BLOCKED** (opsmill/infrahub-sync): accept a `directory` source inside the fetched repository with no
  build step of its own, in `infrahub_sync/adapter_files/lock.py`; rules 1, 2 and 5 of
  [contracts/sync-install-rules.md](./contracts/sync-install-rules.md).
- [ ] T013 [US2] **BLOCKED** (opsmill/infrahub-sync): read, from the same commit, the adapter directories that the lock
  names, in `infrahub_sync/adapter_files/git_source.py` and the stored source of spec 031; rule 1.
- [X] T014 [US2] In `README.md`, in the install instructions, state that installing `peeringmanager` or `webex` from a
  commit after this change needs a Sync version that accepts `directory` sources (FR-008), and that earlier Sync
  versions refuse it with an error about a local path (critique P2).

## Phase 5: User Story 3 - A team outside OpsMill builds its adapter on a maintained adapter (P2)

**Goal**: reuse from another repository without a copy (FR-012 to FR-013).

- [X] T015 [US3] In `README.md`, add a section "Reusing an adapter from another repository" based only on the trial
  recorded under Progress in the overnight log: a Git dependency with `git`, `subdirectory = "adapters/<name>"` and
  `tag = "<name>/v<version>"`; the lock pins the full commit; a dependency on `peeringmanager` also brings the
  `genericrestapi` directory of the same commit. Mention a Git submodule with a path dependency as the other way.
  State plainly that Sync does not accept a Git source or a submodule at install yet, and that, once it does, it will
  ask an administrator before fetching a repository that is not a registered adapter source (FR-012a to FR-012d).
  Do not mention PyPI except to say that the adapters are not published there (FR-013).
- [ ] T016 [US3] **BLOCKED** (opsmill/infrahub-sync): rules 3 and 4 of
  [contracts/sync-install-rules.md](./contracts/sync-install-rules.md): accept a Git source pinned to a full commit,
  stop the install before fetching an address that is not a registered adapter source, and the choice in the web
  interface and the API.

## Phase 6: User Story 4 - OpsMill locks and tags the adapters before a Sync release (P2)

**Goal**: a tested release script and a manual workflow (FR-014 to FR-017, contract
[release-script.md](./contracts/release-script.md), data model "Release report").

- [X] T017 [US4] Create the project `development/adapter_release/`: `pyproject.toml` (name `adapter-release`, Python
  `>=3.11,<3.14`, dependency `packaging`, dev group `pytest`, `ruff==0.15.5`, `ty==0.0.32`, a console script
  `adapter-release = "adapter_release:main"`, hatchling, `[tool.ruff] extend = "../../ruff.toml"`, pytest
  `testpaths = ["tests"]`), the package `adapter_release/__init__.py` exporting `main`, and its `uv.lock`.
- [X] T018 [US4] Write unit tests first in `development/adapter_release/tests/`, using temporary Git repositories with
  commit signing turned off (`-c commit.gpgsign=false -c tag.gpgsign=false`) and a fake `adapters/` tree. Cover:
  - reading `provided_libraries.json` and building the `--upgrade-package <name>==<version>` arguments; a missing
    file gives exit status 2 and a message naming the path;
  - the last tag of an adapter: the highest PEP 440 version among `<name>/v*`; no tag gives "no tag";
  - "changed since last tag": a change in the adapter's own directory, in a directory its lock names as a
    `directory` source, or no tag at all; and "not changed" otherwise; the report lists the changed paths;
  - the actions of the data model, quoted: `tag`, `none`, `needs a new version`, `blocked: lock changed`,
    `blocked: tests failed`, `error`;
  - `error` when the versions of `pyproject.toml` and `infrahub-sync-adapter.json` differ, and when a lock names a
    `directory` source whose `pyproject.toml` declares no `[tool.uv] cache-keys`;
  - `tag` creates nothing when a row is `blocked: lock changed`, creates `<name>/v<version>` for `tag` rows otherwise,
    and pushes only with `--push` (test with a bare repository as `origin`).
- [X] T019 [US4] Implement `development/adapter_release/adapter_release/` (one module or a few) with the commands
  `lock`, `test`, `plan` and `tag` of contract `release-script.md`, until the tests of T018 pass. Run commands with
  `subprocess.run` and argument lists, never a shell string. Then run `ruff check`, `ruff format --check` and
  `ty check` in the project.
- [X] T020 [US4] Write `.github/workflows/release-adapters.yml` as contract `release-script.md` describes: trigger
  `workflow_dispatch` only, inputs `sync-ref` (required, string) and `push-tags` (boolean, default false);
  `permissions: contents: read` at the top; the tag step in its own job with `contents: write` and
  `if: inputs.push-tags`; `sync-ref` used only as `ref:` of `actions/checkout` and through `env:`, never inside a
  `run:` script; actions pinned to full commit SHAs. Check the syntax with `actionlint` if it is installed, otherwise
  with a YAML parser, and record which.
- [X] T021 [US4] Run the script locally from the repository root: `uv run --project development/adapter_release
  adapter-release plan --sync /private/tmp/claude-503/s/914787415839/scratchpad/sync-2efb2cdaa` and record the
  report under Progress. Do not run `tag --push`. Do not run `lock` on the committed tree unless you restore every
  lock afterwards with `git checkout -- adapters/*/uv.lock`, and record that you did.
- [X] T022 [US4] In `README.md`, add a section "Releasing an adapter": the tag format `<name>/v<version>`, the
  workflow and its inputs, what blocks a tag, that adapters are not published to PyPI, and that the workflow runs
  only from the default branch.

## Phase 7: User Story 5 - A maintainer reads only current instructions (P3)

**Goal**: no out-of-date text (FR-006, SC-007, research R8). Reword comments and text only; keep every lint
exception and every setting.

- [X] T023 [P] [US5] Reword the comments of the `pyproject.toml` files that mention "the adapter file", "the build
  command" or "a copy of `infrahub_sync/adapters/...`": `adapters/aci/pyproject.toml`,
  `adapters/ipfabricsync/pyproject.toml`, `adapters/msgraphsync/pyproject.toml`, `adapters/nautobot/pyproject.toml`,
  `adapters/netbox/pyproject.toml`, `adapters/prometheus/pyproject.toml`, `adapters/slurpitsync/pyproject.toml`, and
  the remaining lines of `adapters/peeringmanager/pyproject.toml` and `adapters/webex/pyproject.toml`. Say what holds
  now: the dependencies list what Sync does not provide, and the code of the package is the only source of the
  adapter.
- [X] T024 [P] [US5] Reword the comments and docstrings in `adapters/ipfabricsync/infrahub_sync_ipfabricsync/adapter.py`
  (line 23), `adapters/msgraphsync/infrahub_sync_msgraphsync/adapter.py` (line 7) and
  `adapters/aci/tests/test_aci_verify_precedence.py` (line 4). Comments only; no code change.
- [X] T025 [P] [US5] Reword `adapters/msgraphsync/README.md` and `adapters/webex/README.md` where they describe the
  adapter file, the build, or the Generic REST code of the Sync package; `adapters/webex/README.md` must say that
  the adapter depends on the `genericrestapi` adapter of this repository.
- [X] T026 [P] [US5] Reword the comment at `ruff.toml` line 74 without changing any rule.
- [X] T027 [P] [US5] Reword the changelog fragments that use the out-of-date terms, without deleting them:
  `adapters/netbox/changelog/+carries-pynetbox.changed.md`, `adapters/nautobot/changelog/+carries-pynautobot.changed.md`,
  `adapters/prometheus/changelog/+prometheus-module-left-sync.changed.md`,
  `adapters/peeringmanager/changelog/+peeringmanager-module-left-sync.changed.md`, and any other match of quickstart
  step 5.
- [X] T028 [US5] Run quickstart step 5 and fix each remaining match, then run `ruff check` and `ruff format --check`
  in every adapter that has `ruff`.

**Checkpoint**: commit "Remove text about adapter files and builds".

## Phase 8: Polish and cross-cutting

- [ ] T029 Add the changelog fragments of FR-018: `adapters/peeringmanager/changelog/+depends-on-genericrestapi.changed.md`
  and `adapters/webex/changelog/+depends-on-genericrestapi.changed.md`, each saying that the adapter now depends on
  the `genericrestapi` adapter of this repository instead of carrying a copy of its code, and that installing it
  needs a Sync version that accepts that dependency.
- [ ] T030 Raise the versions (research R9, advisor decision 3), as the last change to the adapters: for each adapter,
  compare `pyproject.toml`, `uv.lock`, `infrahub-sync-adapter.json` and the files of its package with `c1d2b95`
  (`git diff --stat c1d2b95 -- <those paths>`). Where they differ: `1.1.0` for `peeringmanager` and `webex`, `1.0.1`
  for the others. Change `version` in `pyproject.toml` and in `infrahub-sync-adapter.json` together. Then run
  `uv lock` in `adapters/genericrestapi/` first, then in every other adapter whose version changed or whose lock
  names `genericrestapi`. Add no changelog fragment for a comment-only change. Record the version table under
  Progress.
- [ ] T031 Run the full test command on 3.11, 3.12 and 3.13 for all ten adapters and for
  `development/adapter_release/`, and `ruff check`, `ruff format --check` and `ty check` where available. Compare
  with the baseline and the lint baseline of T001; record the table under Progress.
- [ ] T032 Run every step of `quickstart.md` and record the output under Progress, including which steps cannot be
  verified (step 7).

## Dependencies

- T001 first. T002 before US1.
- US1 (T003 to T011) before US2's README task T014 and before US3 (T015 reads the trial of the changed adapters).
- US4 (T017 to T022) depends only on T002 (the cache-keys check of the script).
- US5 (T023 to T028) can run after US1, because T023 also edits the `pyproject.toml` of `peeringmanager` and `webex`.
- T029, then T030 after every other change to the adapters; T031 and T032 last.
- T012, T013 and T016 are BLOCKED and are not started.

## Parallel examples

- US1: T003 and T004, then T005 and T006, in parallel; then T007.
- US5: T023 to T027 in parallel (different files).
- US4 can run in parallel with US5.

## Implementation strategy

- MVP: Phases 1 to 3 (User Story 1). It removes the copies and is testable in this repository alone.
- Then US5 and US4, then the README tasks of US2 and US3, then the polish phase with the versions last.
- The pull request must not be merged before the Sync change of T012 and T013 (plan, Complexity Tracking).
