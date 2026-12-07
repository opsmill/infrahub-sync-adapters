# Overnight run of 2026-12-07: spec 001, adapters reuse each other's code without copies

The user asked for an unattended run on the evening of 2026-12-07: `/speckit-opsmill-prep`, then
`/speckit-opsmill-implement`, then a draft pull request, CI and review comments. This file records every advisor
question, its answer and what was done next, the blocked items, the progress and the risks.

## Advisor decisions

### 1. Scope of tonight's run, given the concurrent spec 031 run

- Context: at 17:21 another unattended session started implementing spec 031 on branch
  `feat/git-only-adapter-alpha` of `opsmill/infrahub-sync` (PR #465). FR-008 to FR-012d of this spec change the same
  Sync code: `lock.py`, `git_source.py`, the install flow, the web interface and the API.
- Options considered:
    - implement the Sync part on a new branch from `2efb2cdaa`;
    - message the other session about the change to one lock per adapter;
    - implement only the part in this repository and record the Sync part as blocked (recommended).
- Answer: implement only what is in this repository. Put FR-008 to FR-012d in "Blocked", do not write to
  `opsmill/infrahub-sync`, do not message the other run, and add one Hivemind `issue` note naming PR #465. Guards:
    - in `tasks.md`, put the Sync tasks in a phase marked blocked, and tell every implement subagent to write only in
      this repository;
    - a critique finding must not rewrite a decision recorded under Clarifications; such findings go under Risks;
    - skip the alignment check (the prep input is empty, rule 5a.3).

  Before the plan is fixed:
    - run the test of User Story 1 literally, to check that a change in `genericrestapi` reaches the tests of
      `peeringmanager` with no version change;
    - take a baseline of the ten test suites against a fixed `git archive` export of `opsmill/infrahub-sync`;
    - for FR-015, reuse the method of `invoke adapters.lock`, as a GitHub Actions workflow with a manual trigger
      and a dry run, and push no tag tonight.

  For the pull request:
    - this repository has no workflow, so there is no check to watch, and none is added to create one;
    - push `chore/speckit-setup` and use it as the base;
    - the first line of the description says not to merge before the Sync change, and that User Stories 2 and 3
      are not verified.
- Done next: started this log, then the trial and the baseline.

### 2. Design points of the plan

- Context: five points were open while writing the plan.
    - FR-006 names the README and the `pyproject.toml` files, but SC-007 searches the whole repository.
    - Whether to change any adapter version in this pull request.
    - The shape of the release workflow of FR-014 to FR-016.
    - What the README says about reuse outside OpsMill (FR-007), while Sync does not accept it yet.
    - Guards for the plan.
- Options considered: the narrow or the wide reading of FR-006; version changes now or at release; logic in the
  workflow file or in a script; a README section now or later. Recommended: wide reading, no version change, a
  script with tests, a README section that says Sync does not accept it yet.
- Answer:
    - Out-of-date text: take the wide reading. Cover `.py` comments, adapter READMEs, `ruff.toml` and the changelog
      fragments; exclude `dev/specs/`, `.specify/` and `.agents/`; write the search command in `quickstart.md`.
      Reword comments only, keep every lint exception, reword fragments rather than delete them, and add one
      fragment for `peeringmanager` and one for `webex` (FR-018).
    - Versions: change none. Record under Risks that version `1.0.0` of `peeringmanager`, `webex` and
      `genericrestapi` now names a different source than at `c1d2b95`.
    - Release workflow: logic in a script with unit tests, a thin workflow with a manual trigger, a required Sync
      reference and a dry run by default. The script fails clearly when the reference has no
      `provided_libraries.json`. If locking again changes a lock, report and create no tag. Tag only when the
      locks are current, the tests pass on 3.11, 3.12 and 3.13, and the version has no tag. "Changed" means the
      lock, the adapter's own directory, or a directory its lock names changed since its last tag (the own
      directory part is an assumption). An adapter with no earlier tag counts as changed. A manual trigger only
      works once the file is on the default branch, so the workflow is not verified tonight.
    - README: write the section and say Sync does not accept it yet. Document only what a scratch trial shows,
      with a local clone as the Git source, and also try a Git dependency on `peeringmanager`.
    - Guards: wait for the baseline before editing `adapters/`, and repeat it on 3.12 and 3.13. Lock
      `peeringmanager` and `webex` with a plain `uv lock` and check that the diff adds only `genericrestapi`. The
      test that imports the removed module imports `infrahub_sync_genericrestapi.adapter`, with its assertions
      unchanged. A contract in `contracts/` specifies FR-008 to FR-012d for the later `infrahub-sync` pull request.
- Done next: started the baseline on three Python versions and the Git dependency trial, and wrote the plan.

### 3. Versions, after critique finding E2 (replaces the version part of decision 2)

- Context: critique finding E2. Sync keeps one checksum for each adapter name and version. This change gives several
  adapters new source under the same version `1.0.0`, so a deployment that installed `1.0.0` from `c1d2b95` would be
  refused when it installs a later commit.
- Options considered: keep "no version change" and record the refusal as a risk; raise the versions of the changed
  adapters in this pull request (recommended).
- Answer: raise them, as the last implementation task. Not a question for the user, because FR-016 and Principle VI
  already require a new version for changed source, and nothing is tagged or merged tonight. Rule:
    1. for each adapter, compare the files that the checksum covers with `c1d2b95`, and raise the version only where
       they differ;
    2. `1.1.0` for `peeringmanager` and `webex` (new dependency, module removed), `1.0.1` for the others that differ;
    3. change `pyproject.toml` and the declaration together, then lock, `genericrestapi` first;
    4. check that the lock diff adds only `genericrestapi` before this step;
    5. search the tests and `examples/` for a hard-coded `1.0.0` first;
    6. add no changelog fragment for a comment-only change.
- Checked before applying: the checksum covers `pyproject.toml`, `uv.lock`, `infrahub-sync-adapter.json` and the
  files of the package that `entry` names (`infrahub_sync/adapter_files/source_archive.py`, lines 457-487, alpha
  worktree at `2efb2cdaa`). `git ls-remote --tags origin` lists no tag.
- Done next: updated the plan, the research and the critique resolution.

### 4. Review findings of `/code-review` over `785202f..3a348ad`

- Context: the review returned 11 findings rated important and 4 minor ones. One asks to raise the lower bound of
  `sync_versions` of `peeringmanager` and `webex`, which touches the intent of the spec. Before the review, a run of
  the release script with the real `uv` on a scratch clone also showed that `plan` gives the action `tag` to adapters
  with no test results, or with results on 3.11 only, while `tag` blocks them.
- Options considered: raise `sync_versions` now, add a rule that holds back these two adapters, or record a follow-up
  (recommended); for the other findings, fix them all in one pass.
- Answer:
    - `sync_versions`: no change and no hold rule. No Sync version accepts `directory` sources yet, so there is no
      bound to write, and Principle I requires the same range on the `infrahub-sync` dependency. Record the
      follow-up in the contract, the pull request description and the Blocked section.
    - Fix the ten other important findings. The remote tag check moves behind an option that reads local tags only,
      which the workflow uses after fetching every tag; no token in a job that runs adapter tests. `tag` keeps
      creating local tags; `--push` also pushes a tag on `HEAD` that is missing on `origin`. Only the last workflow
      step gets the write token and runs a plain `git push --atomic`. Tags are lightweight, created with
      `-c tag.gpgsign=false`, with stdin closed. `plan` and `tag` give the same action and require results for
      3.11, 3.12 and 3.13 on the current commit. Make `git` and `url` sources an `error` only after checking the
      locks (checked: the ten locks hold only `registry`, `editable` for the project itself, and the two `directory`
      sources). Bring the contract and quickstart step 6 in line afterwards.
    - Minor findings: record them, except the earlier `peeringmanager` changelog fragment, which is reworded because
      it contradicts the FR-018 fragment. Changelog files are outside the checksum, so no version changes.
    - Verify with the real `uv` on the scratch clone, with its `origin` pointed to a bare scratch repository before
      any `--push`, and rerun `actionlint`.
    - Commits carry no session link: the commit skill says to strip it, and a pushed commit cannot be rewritten
      without a force push.
- Done next: dispatched one fix subagent with these rules.

### 5. Marking the pull request ready with no check on the branch

- Context: draft pull request #1 was opened against `chore/speckit-setup`. This repository has no workflow that runs on
  a pull request, so no check exists. The instruction says to mark the pull request ready when all checks pass.
- Options considered: keep it as a draft until a check exists; mark it ready, since no check fails or is pending
  (recommended).
- Answer: mark it ready after a second look at the check runs and statuses of the head commit, and after searching
  the pushed commits for a session link. Start no monitoring agent while there is nothing to watch; check again
  after each push. Request no reviewer. Wait for comments with a polling monitor and handle each wake with
  `opsmill-product-addressing-review`.
- Checked: the head commit has 0 check runs and 0 statuses; no commit message holds a session link.
- Done next: recorded the risks below, pushed, marked the pull request ready.

## Blocked

- FR-008 to FR-012d (tasks T012, T013 and T016): the rules of `contracts/sync-install-rules.md` change
  `opsmill/infrahub-sync`, where another unattended run changes the same code tonight (PR #465). Recommended answer:
  implement them in a follow-up pull request on `opsmill/infrahub-sync` after PR #465 settles, and change spec 031
  (decision 6, questions 3 and 19) to one lock per adapter.
- Lower bound of `sync_versions` for `peeringmanager` and `webex`: both declare `>=3.0.0a1,<4`, but no Sync release
  installs them since they depend on a `directory` source. Recommended answer: before their first tag, raise the
  lower bound in `infrahub-sync-adapter.json` and in the `infrahub-sync` dependency of `pyproject.toml` to the first
  Sync version that accepts `directory` sources.

## Progress

- Phase 1 (specify) committed as `bc52cde`; phase 2 (plan) as `d2e153b`; phase 3 (critique) as `2263860`.
- Trial of User Story 1 (research R2): without `cache-keys` on `genericrestapi`, a change to its `adapter.py` did not
  reach the environment of `peeringmanager`; with `cache-keys` it did, and the lock still recorded a `directory`
  source.
- Trial of reuse from another repository (research R7), with a local Git repository holding the changed
  `peeringmanager` and `genericrestapi`, tagged `genericrestapi/v1.0.0` and `peeringmanager/v1.0.0`:
    - a project that depends on `genericrestapi` by `{ git = ..., subdirectory = "adapters/genericrestapi", tag =
      "genericrestapi/v1.0.0" }` locks; the lock records `source = { git = "<address>?subdirectory=adapters%2Fgenericrestapi&tag=genericrestapi%2Fv1.0.0#<full commit>" }`;
    - a project that depends on `peeringmanager` the same way also locks: uv resolves the `../genericrestapi` path
      of `peeringmanager` inside the same Git commit, and records `genericrestapi` as a `git` source with
      `subdirectory=adapters%2Fgenericrestapi` at that commit. `uv sync` installs both, and
      `import infrahub_sync_genericrestapi.adapter` works.
  The first run of this trial hung at `git commit` because commit signing was on; the rerun turned signing off for
  the scratch repository only.
- Baseline before any change: this repository at `c1d2b95` (full `git archive`), tests run with `PYTHONPATH` set to an
  export of `opsmill/infrahub-sync` at `2efb2cdaa`, `uv run --locked --python <version> pytest`. Every suite passed
  on 3.11, 3.12 and 3.13: aci 83, genericrestapi 41, ipfabricsync 16, msgraphsync 183, nautobot 66, netbox 88,
  peeringmanager 13, prometheus 10, slurpitsync 43, webex 146 passed and 2 skipped. A first run had failures in
  `netbox` only because the export left out `examples/`; it was discarded.
- Lint baseline before any change (task T001), at `785202f`. In each of the nine adapters whose development group
  holds `ruff` and `ty` (all except `genericrestapi`), `uv run --locked ruff check .`, `uv run --locked ruff format
  --check .` and `uv run --locked ty check` were run from `adapters/<name>/`, with the environment kept outside the
  repository. Nothing was fixed.
    - `ruff format --check` passed in all nine adapters.
    - `ruff check` passed in seven adapters and failed in two:
        - `peeringmanager`: 6 errors, all in `infrahub_sync_peeringmanager/genericrestapi.py` (I001 once, ANN002
          once, ANN401 once, PLR6201 once, PLR6301 twice);
        - `webex`: 5 errors, I001 in `infrahub_sync_webex/adapter.py` and four in
          `infrahub_sync_webex/genericrestapi.py` (I001, ANN002, ANN003, PLR6201).
    - `ty check` passed in six adapters and failed in three, only in test files:
        - `aci`: 4 errors in `tests/test_aci_verify_precedence.py` (3 `unresolved-import`, 1 `unknown-argument`);
        - `msgraphsync`: 4 errors in `tests/test_msgraphsync_registered_credentials.py` (3 `unresolved-import`,
          1 `unknown-argument`);
        - `netbox`: 2 `unresolved-import` errors in `tests/test_netbox_benchmark_changes.py`, which imports
          `development.netbox.datasets`.
    - The `aci` and `msgraphsync` errors name `infrahub_sync.adapter_files` and `PACKAGED_DECLARATIONS`, which the
      `infrahub-sync` version in each lock does not provide. The test baseline above passed only because
      `PYTHONPATH` pointed to `opsmill/infrahub-sync` at `2efb2cdaa`; `ty` ran without that path.
- User Story 1 (tasks T003 to T011):
    - Lock (T007): a plain `uv lock` in `adapters/peeringmanager/` and `adapters/webex/` printed
      `Added infrahub-sync-genericrestapi v1.0.0`. In each lock, the diff adds only the package
      `infrahub-sync-genericrestapi` 1.0.0 with `source = { directory = "../genericrestapi" }`, its line in the
      dependencies of the adapter and its line in `requires-dist`. No other package changed version.
    - Lint (T010), from each adapter directory with the environment outside the repository:
        - `ruff check` passes in `peeringmanager` and `webex`. The errors of the baseline were in the removed copies,
          except I001 in `webex/adapter.py`. After the change of import, ruff sorted the import of
          `infrahub_sync_genericrestapi` with the third-party imports (`ruff check --fix --select I001`) in
          `webex/adapter.py` and in the test of `peeringmanager`. `known-first-party` was not changed.
        - `ruff format --check` passes in both.
        - `ty check` passes in both, with and without `PYTHONPATH` set to the Sync export.
    - Tests (T010), same command as the baseline: on 3.11, 3.12 and 3.13, `genericrestapi` 41 passed,
      `peeringmanager` 13 passed, `webex` 146 passed and 2 skipped. Same counts as the baseline.
    - Quickstart steps 1 to 3 (T010):
        - Step 1 printed only `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py` among the files of
          the repository, but the command as written also lists
          `adapters/*/.venv/lib/python3.11/site-packages/infrahub_sync/adapters/genericrestapi.py` in each adapter
          that has a local `.venv`. With `--exclude-dir=.venv` it prints only the expected file.
        - Step 2 printed `peeringmanager True` and `webex True`; `git checkout` restored the file, and
          `git status` shows no change in `adapters/genericrestapi/`.
        - Step 3 printed `no shared lock`, then `adapters/peeringmanager/uv.lock` and `adapters/webex/uv.lock`,
          then `no editable sibling`.
- User Story 4 (tasks T017 to T022):
    - Release script (T017 to T019): `development/adapter_release/`, 33 tests, passed on Python 3.11, 3.12 and 3.13
      (`uv run --locked --python <version> pytest`, environment outside the repository). `ruff check`,
      `ruff format --check` and `ty check` pass in the project.
    - Decisions of the script:
        - "Changed since last tag" counts committed changes only (`git diff --name-only <tag> HEAD`), because a tag
          points to `HEAD`. A lock that `lock` changed in the working tree gives `blocked: lock changed`.
        - Actions are decided in this order: `error`, `blocked: lock changed`, `none`, `blocked: tests failed`,
          `needs a new version`, `tag`.
        - `plan` without `--test-results` shows the tests as `not run`. `tag` requires `--test-results`, and an
          adapter without a recorded result is `blocked: tests failed`.
        - When `origin` exists but `git ls-remote` fails, `plan` and `tag` stop with exit status 2 instead of taking
          the tag for absent. A repository without `origin` is checked locally only.
        - `tag` creates no tag when any lock changed, also in an `error` row. It creates lightweight tags on `HEAD`
          and pushes them with one `git push --atomic`. It returns 1 when a
          row is `error`, after creating the other tags.
    - Workflow (T020): `.github/workflows/release-adapters.yml`, checked with `actionlint` 1.7.12 (with
      `shellcheck` installed): no finding. The tag job starts from a fresh checkout, so it runs `lock` again before
      `tag --push`. It runs only when `push-tags` is true; without it, step 7 of the contract (`tag` without
      `--push`) does not run, and the job summary holds the report of `plan`. Actions pinned by commit, from
      `gh api repos/<owner>/<repo>/releases/latest` and `gh api repos/<owner>/<repo>/git/ref/tags/<tag>` (each a
      lightweight tag that points to a commit): `actions/checkout` v7.0.1
      `3d3c42e5aac5ba805825da76410c181273ba90b1`, `astral-sh/setup-uv` v10.4.2
      `36300bab3f61b84e19f32b6bd26b7897f3c7e951`, `actions/upload-artifact` v7.0.2
      `cf430e030ddbb5b0abf93d22962f4752f3646cd9`, `actions/download-artifact` v8.0.2
      `9000827ccba6bdab643e8b6fd33ac0654aef8333`.
    - Local plan (T021), 2026-12-07T17:08:05Z, from the repository root:
      `uv run --project development/adapter_release adapter-release plan --sync <Sync export at 2efb2cdaa>`, exit
      status 0. `git ls-remote` on `origin` succeeded and found no adapter tag. Every adapter is at 1.0.0, has no
      tag, lock not changed, tests not run, action `tag`, reason `no tag yet: <name>/v1.0.0 will be created`, for
      aci, genericrestapi, ipfabricsync, msgraphsync, nautobot, netbox, peeringmanager, prometheus, slurpitsync and
      webex. `lock` and `tag` were not run on this repository, so no lock changed and no tag was created.
- Versions (tasks T029 and T030):
    - Changelog (T029): `adapters/peeringmanager/changelog/+depends-on-genericrestapi.changed.md` and
      `adapters/webex/changelog/+depends-on-genericrestapi.changed.md`.
    - No test and nothing under `examples/` holds an adapter version `1.0.0`. The tables of
      `adapters/msgraphsync/README.md` and `adapters/webex/README.md` named `1.0.0` as the version of the
      declaration; they now name the new version.
    - The files that the checksum covers differ from `c1d2b95` in all ten adapters
      (`git diff --stat c1d2b95 HEAD -- pyproject.toml uv.lock infrahub-sync-adapter.json <package>`):

      | Adapter | Old | New | Files that differ from `c1d2b95` |
      |---|---|---|---|
      | aci | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only) |
      | genericrestapi | 1.0.0 | 1.0.1 | `pyproject.toml` (`[tool.uv] cache-keys` and comments) |
      | ipfabricsync | 1.0.0 | 1.0.1 | `pyproject.toml` and `adapter.py` (comments only) |
      | msgraphsync | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only), `adapter.py` (docstring only) |
      | nautobot | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only) |
      | netbox | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only) |
      | peeringmanager | 1.0.0 | 1.1.0 | `pyproject.toml`, `uv.lock`, `adapter.py`, `genericrestapi.py` removed |
      | prometheus | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only) |
      | slurpitsync | 1.0.0 | 1.0.1 | `pyproject.toml` (comments only) |
      | webex | 1.0.0 | 1.1.0 | `pyproject.toml`, `uv.lock`, `adapter.py`, `genericrestapi.py` removed |

    - No changelog fragment was added for the comment-only changes. `genericrestapi` has no `changelog` directory, and
      none was added for `cache-keys`.
    - `uv lock` ran in `genericrestapi` first, then in the nine others. Each lock changes only the version of its own
      adapter; the locks of `peeringmanager` and `webex` also change `infrahub-sync-genericrestapi` from 1.0.0 to
      1.0.1. No other package changed version.
- Final tests (task T031). Command from each adapter directory: `PYTHONPATH=<Sync export at 2efb2cdaa>
  UV_PROJECT_ENVIRONMENT=<directory outside the repository> uv run --locked --python <version> pytest -p no:cacheprovider`;
  in `development/adapter_release/` the same without `PYTHONPATH`. Every run exited with status 0. Runs started at
  2026-12-07T17:19:15Z (3.11), 2026-12-07T17:19:40Z (3.12) and 2026-12-07T17:20:57Z (3.13).

  | Project | 3.11 | 3.12 | 3.13 | Baseline |
  |---|---|---|---|---|
  | aci | 83 passed | 83 passed | 83 passed | 83 passed |
  | genericrestapi | 41 passed | 41 passed | 41 passed | 41 passed |
  | ipfabricsync | 16 passed | 16 passed | 16 passed | 16 passed |
  | msgraphsync | 183 passed | 183 passed | 183 passed | 183 passed |
  | nautobot | 66 passed | 66 passed | 66 passed | 66 passed |
  | netbox | 88 passed | 88 passed | 88 passed | 88 passed |
  | peeringmanager | 13 passed | 13 passed | 13 passed | 13 passed |
  | prometheus | 10 passed | 10 passed | 10 passed | 10 passed |
  | slurpitsync | 43 passed | 43 passed | 43 passed | 43 passed |
  | webex | 146 passed, 2 skipped | 146 passed, 2 skipped | 146 passed, 2 skipped | 146 passed, 2 skipped |
  | adapter_release | 33 passed | 33 passed | 33 passed | 33 passed (T017 to T019) |

- Final lint (task T031), `uv run --locked ruff check .`, `ruff format --check .` and `ty check`, without `PYTHONPATH`,
  environment outside the repository. `genericrestapi` has no `ruff` or `ty` in its development group.

  | Project | `ruff check` | `ruff format --check` | `ty check` | Compared with T001 |
  |---|---|---|---|---|
  | aci | passed | passed | 4 errors | same 4 errors in `tests/test_aci_verify_precedence.py` |
  | ipfabricsync | passed | passed | passed | same |
  | msgraphsync | passed | passed | 4 errors | same 4 errors in `tests/test_msgraphsync_registered_credentials.py` |
  | nautobot | passed | passed | passed | same |
  | netbox | passed | passed | 2 errors | same 2 errors in `tests/test_netbox_benchmark_changes.py` |
  | peeringmanager | passed | passed | passed | `ruff check` failed before (6 errors in the removed copy) |
  | prometheus | passed | passed | passed | same |
  | slurpitsync | passed | passed | passed | same |
  | webex | passed | passed | passed | `ruff check` failed before (5 errors, four in the removed copy) |
  | adapter_release | passed | passed | passed | not in T001; passed at T017 to T019 |

- Quickstart (task T032), 2026-12-07T17:22:44Z, with `UV_PROJECT_ENVIRONMENT` set outside the repository:
    - Step 1 printed only `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`.
    - Step 2 printed `peeringmanager True` and `webex True`. `git checkout` removed the marker, and `git status`
      showed no change under `adapters/`.
    - Step 3 printed `no shared lock`, then `adapters/peeringmanager/uv.lock` and `adapters/webex/uv.lock`, then
      `no editable sibling`.
    - Step 4 is the test run of task T031 above: no failure.
    - Step 5 printed `no match`.
    - Step 6: the 33 tests of the release script passed. `adapter-release plan --sync <Sync export at 2efb2cdaa>`
      exited with status 0 and printed "Release report against the libraries of Sync 3.0.0a6". Every adapter shows
      lock changed `no`, tests `not run`, changed since last tag `yes (no tag)`, action `tag`, and no `error` row:
      aci, genericrestapi, ipfabricsync, msgraphsync, nautobot, netbox, prometheus and slurpitsync at 1.0.1 (reason
      `no tag yet: <name>/v1.0.1 will be created`), peeringmanager and webex at 1.1.0
      (`no tag yet: <name>/v1.1.0 will be created`). No tag was created.
    - Step 7 cannot be verified in this repository alone: the install of `peeringmanager` from a tag (User Story 2)
      and the reuse from another repository (User Story 3) need the Sync changes of `contracts/sync-install-rules.md`,
      and `.github/workflows/release-adapters.yml` runs only once it is on the default branch.

- Review findings of decision 4, fixed in `26f455a` (findings 1 to 10, 12 to 15, A, B and C; finding 11 is in the
  Blocked section). The 68 tests of the release script passed on Python 3.11 (2026-12-07T17:54:37Z), 3.12
  (17:55:01Z) and 3.13 (17:55:24Z), with `UV_PROJECT_ENVIRONMENT` outside the repository. `ruff check`,
  `ruff format --check` and `ty check` passed. `actionlint .github/workflows/release-adapters.yml` reported nothing.
- Verification with the real `uv`, 2026-12-07T17:56Z, on a scratch clone of `26f455a` (branch
  `001-adapters-workspace`). Before any push, the clone's `origin` was set to a bare scratch repository that holds
  `main` and `001-adapters-workspace`, then fetched. `R` is
  `uv run --project <clone>/development/adapter_release adapter-release`, and `A` is
  `--repo <clone> --sync <Sync export at 2efb2cdaa> --test-results results.json --lock-results locks.json`.
    - `$R lock --repo <clone> --sync <export> --output locks.json`: exit 0, all ten locks `unchanged`, and the file
      records `unchanged` for each adapter.
    - `$R test ... --adapter genericrestapi --adapter peeringmanager --output results.json`: exit 0, both passed on
      3.11, 3.12 and 3.13. The file records commit `26f455a4fe21...`, `uncommitted_paths: []` and the three versions.
    - `$R plan $A`: exit 0. `genericrestapi` (1.0.1) and `peeringmanager` (1.1.0) show `tag`; the eight other
      adapters show `blocked: tests failed` with "no test result on Python 3.11, 3.12, 3.13". `plan --json` gives the
      same actions. The table ends with a blank line.
    - `$R tag $A`: exit 1, "No tag created: HEAD is not on origin/main. ...", no tag.
    - `$R tag $A --branch 001-adapters-workspace`: exit 0, "Created genericrestapi/v1.0.1", "Created
      peeringmanager/v1.1.0", "Not pushed: ... Push them with --push." Both tags are lightweight (`git cat-file -t`
      prints `commit`) on `26f455a`, although the Git configuration of this machine sets `tag.gpgsign=true`. The bare
      repository had no tag.
    - `$R tag $A --branch 001-adapters-workspace --push --json`: exit 0, stdout is JSON with `created: []` and
      `to_push` and `pushed` both `[genericrestapi/v1.0.1, peeringmanager/v1.1.0]`. The two rows show `tag` with
      "... is on HEAD here but not on origin: it will be pushed with --push". The bare repository then held both
      tags.
    - A second `$R tag $A --branch 001-adapters-workspace --push`: both rows `none` ("not changed since ..."), "No tag
      to create or push.", nothing new in the bare repository. Exit 1, as the contract says, because the eight other
      adapters are blocked and nothing was tagged.
    - The path of the workflow's tag job, after both tags were deleted in the clone and in the bare repository:
      `$R tag $A --local-tags --branch 001-adapters-workspace --tags-file tags.txt` exited 0, created both tags and
      wrote their two names to `tags.txt`. The commands of the step "Push the tags", without the token header
      (`mapfile -t tags < tags.txt`, then `git push --atomic origin refs/tags/<tag> ...`), pushed both tags to the
      bare repository.
    - Not verified: that `astral-sh/setup-uv` installs uv with `github-token: ""`, which the tag job now passes so
      that the action does not receive the write token. Its source at the pinned commit sends the token only to
      `https://github.com` download URLs.

## Review comments

## Risks

- Pull request #1 targets `chore/speckit-setup`, which is itself not merged into `main`.
- The spec files contain local paths (`/Users/...`, the scratchpad under `/private/tmp/...`, the Codex worktree):
  `spec.md`, `research.md`, `tasks.md`, `opsmill-implement-report.md` and this log. The repository is expected to
  become public; replacing them is a decision for the user.
- Versions: all ten adapters were raised (`1.1.0` for `peeringmanager` and `webex`, `1.0.1` for the others), chosen by
  the advisor (decision 3). Eight of them changed only in comments.
- The release workflow has never run on GitHub; only `actionlint` checked it. The `setup-uv` step of the tag job gets
  an empty `github-token`, which was not tested; the checkout steps of that job still use the job's write token to
  fetch, although they keep no credentials.
- Registering a second repository as an adapter source (FR-012b) makes Sync trust it for every later install that
  needs it (critique E5).
- `adapters/msgraphsync/README.md` and `adapters/webex/README.md` link to `adapters/README.md` and to
  `docs/docs/adapters/*.mdx`, which do not exist in this repository. These links were there before this change.
- The earlier changelog fragments of several adapters were reworded; their facts are unchanged.
