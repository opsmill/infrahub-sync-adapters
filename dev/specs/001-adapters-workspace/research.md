# Research: Adapters reuse each other's code without copies, each with its own lock

Each entry gives the decision, the reason, and the alternatives that were considered. The trials ran on 2026-12-07 in
`/private/tmp/claude-503/s/914787415839/scratchpad` with uv and Python 3.11. Nothing from them was committed.

## R1. How an adapter depends on another adapter of this repository

- Decision: a path dependency in the adapter's `pyproject.toml`:

  ```toml
  [project]
  dependencies = ["infrahub-sync>=3.0.0a1,<4", "infrahub-sync-genericrestapi"]

  [tool.uv.sources]
  infrahub-sync-genericrestapi = { path = "../genericrestapi" }
  ```

  The lock of the adapter then records `source = { directory = "../genericrestapi" }` (trial 1, 49 packages
  resolved for `peeringmanager`).
- Reason: FR-002 asks for a dependency on the directory, recorded in the adapter's own lock. FR-008 accepts a
  `directory` source only.
- Alternatives:
    - `{ path = "../genericrestapi", editable = true }`, or a uv workspace member: the lock records an `editable`
      source (trial 2 for the workspace member), which FR-008 refuses.
    - A Git dependency on this repository: needs FR-012a to FR-012d, which are blocked, and pins an earlier commit
      instead of the code of the same commit.

## R2. A change to `genericrestapi` reaches the adapters that depend on it

- Decision: `genericrestapi` declares the files that invalidate its build in `[tool.uv]`:

  ```toml
  [tool.uv]
  cache-keys = [{ file = "pyproject.toml" }, { file = "infrahub_sync_genericrestapi/**/*.py" }]
  ```

- Reason: uv installs a `directory` source as a built package and, by default, rebuilds it only when
  `pyproject.toml` changes. In trial 3, a line added to `adapter.py` of `genericrestapi` did not reach the
  environment of `peeringmanager`. With `cache-keys`, the change reached it at the next `uv run`, and the lock still
  recorded a `directory` source. User Story 1 depends on this.
- Alternatives: an editable dependency (refused by FR-008, see R1); a version change for each code change
  (contradicts User Story 1, "no other file needs a change").

## R3. The tests run against a Sync checkout

- Decision: unchanged from the README: `PYTHONPATH=<infrahub-sync checkout> uv run --locked pytest` from the adapter
  directory, with `--python 3.11`, `3.12` and `3.13` for FR-005.
- Reason: the published Sync `3.0.0a6` predates the interfaces of registered adapters (README).
- Baseline: the ten suites ran against an export of `opsmill/infrahub-sync` at `2efb2cdaa` before any change. The
  results are in [`overnight-2026-12-07.md`](./overnight-2026-12-07.md), section Progress.

## R4. Holding the libraries that Sync provides at a release's versions

- Decision: the method of `invoke adapters.lock` of `opsmill/infrahub-sync` (`tasks/adapters.py`, lines 200-236 at
  `2efb2cdaa`): `uv lock` with `--upgrade-package <name>==<version>` for each library of
  `infrahub_sync/provided_libraries.json`.
- Reason: the lock records those versions without a constraint in the project, so `uv run --locked` still accepts
  it. A requirement that a version cannot meet stops `uv lock` with an error, which the release reports.
- Alternatives: constraints in each `pyproject.toml` (they would stay after the release and conflict with the next).

## R5. The release workflow (FR-014 to FR-016)

- Decision: a script with unit tests in its own project, `development/adapter_release/`, and a thin GitHub Actions
  workflow, `.github/workflows/release-adapters.yml`, with a manual trigger only. Inputs: a required reference of
  `opsmill/infrahub-sync` (public), and `push-tags`, false by default. The script:
    1. reads `infrahub_sync/provided_libraries.json` from the Sync checkout, and fails with a clear message when it
       is missing;
    2. locks each adapter again (R4) and reports each lock that changed. When a lock changed, it creates no tag:
       a tag must point to a commit that holds the new lock, so the new locks go through a pull request first;
    3. runs the tests of each adapter on 3.11, 3.12 and 3.13 (R3);
    4. finds each adapter whose result changed since its last tag (R6);
    5. tags `<name>/v<version>` only when the locks are current, the tests pass, and no tag `<name>/v<version>`
       exists on `origin` (`git ls-remote --tags origin`). A changed adapter whose version is already tagged is
       reported as "needs a new version" (FR-016);
    6. pushes the tags only with `push-tags`.
- Reason: a script can be tested locally; a workflow cannot run before it is on the default branch.
- Alternatives: the logic inline in the workflow (not testable); a workflow that commits the new locks to the
  default branch itself (writes to a protected branch from CI).

## R6. When an adapter counts as changed

- Decision: since its last tag `<name>/v*` (the highest version), at least one of these changed: the adapter's own
  directory, which holds its lock, or a directory that its lock records as a `directory` source. An adapter with
  no tag counts as changed.
- Reason: FR-016 names the lock and the directories it depends on. The own directory is added because a change of
  the adapter's code also changes its result. This part is an assumption of the plan.

## R7. Reuse from a repository outside OpsMill (FR-007, FR-012)

- Decision: the README documents a Git dependency at a tag and in the adapter's directory, and states that Sync does
  not accept it yet (FR-012a to FR-012d are blocked). The trial result is in
  [`overnight-2026-12-07.md`](./overnight-2026-12-07.md), section Progress.
- Reason: decided in the session of 2026-12-07 (spec, Clarifications); the advisor asked to document only what a
  trial shows.

## R8. Out-of-date text (FR-006, SC-007)

- Decision: the search of SC-007 covers the whole repository except `dev/specs/`, `.specify/` and `.agents/`. Comments,
  READMEs and changelog fragments are reworded; no lint exception is removed. The command is in
  [`quickstart.md`](./quickstart.md).
- Reason: advisor decision 2 in [`overnight-2026-12-07.md`](./overnight-2026-12-07.md).

## R9. Versions of the adapters whose source changes

- Decision: raise the version of each adapter whose checksummed files differ from `c1d2b95`: `1.1.0` for
  `peeringmanager` and `webex`, `1.0.1` for the others. The version changes in `pyproject.toml` and in the
  declaration together, and the locks are updated after, `genericrestapi` first.
- Reason: Sync keeps one checksum for each adapter name and version, and the checksum covers `pyproject.toml`,
  `uv.lock`, `infrahub-sync-adapter.json` and the files of the package (`source_archive.py`, lines 457-487, alpha
  worktree at `2efb2cdaa`). New source under `1.0.0` would be refused for a deployment that installed `1.0.0`
  before. Critique finding E2; advisor decision 3 in [`overnight-2026-12-07.md`](./overnight-2026-12-07.md).
- Alternatives: no version change in this pull request (advisor decision 2, replaced).
