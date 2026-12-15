# Design: CI/CD for the adapters repository

Status: implemented on the branch `004-adapters-ci-cd` on 2026-12-15, not yet reviewed. The implementation adds
to this design:

- `.github/CODEOWNERS` with `@opsmill/sa`, and `.github/dependabot.yml` for the GitHub Actions only. Dependabot does
  not update the `uv.lock` of the adapters, because `release-adapters.yml` locks them against the libraries of a Sync
  release.
- The commands `changed`, `check-fragments`, `prepare` and `notes` of `development/adapter_release`, which the
  workflows run.
- ty reads Sync from the checkout at `SYNC_REF` and `development/` from the repository root: without them, the tests
  of `aci`, `msgraphsync` and `netbox` do not type-check.

## Intent

Maintainers of `opsmill/infrahub-sync-adapters` have no checks on pull requests today. Lint, type and test failures
show up only when a maintainer runs the release workflow `release-adapters.yml` by hand, before a Sync release. Each
adapter is released on its own with the tag `<name>/v<version>`, so the checks, the changelog and the versions must
work for one adapter at a time.

## Goals

- Every pull request runs lint, type checks and the tests of each adapter it changes, on Python 3.11, 3.12 and 3.13.
- Every change to an adapter carries a changelog fragment in `adapters/<name>/changelog/`.
- A maintainer prepares a release by running one workflow, which opens one release pull request. That pull request
  raises the versions and writes each adapter's `CHANGELOG.md`.
- After that pull request merges, the existing workflow `release-adapters.yml` creates the tags, and a GitHub release
  is created for each tag with its changelog section.

## Non-goals

- Publishing the adapters to PyPI. Sync installs the adapters from Git tags.
- Using the shared workflows of `opsmill/opsmill-cicd-workflows`. That repository has no tags, its README says not to
  use it in production before v1, and none of its workflows accepts a working folder.
- Checking the prose with Vale (decided by Claude, open to change).

## Approaches considered

- **A. A release pull request built from the fragments (chosen by the user).** A workflow that a maintainer starts
  by hand raises the version of each adapter. The size of the increase follows the fragment types: `removed` gives a
  major version, `added` or `changed` a minor version, and `fixed` or `security` a patch. The workflow then runs
  towncrier and opens one pull request.
- B. Authors raise the version in their own pull request. Two open pull requests can raise one adapter to the same
  version, and nobody reviews the changelog.
- C. Labels `changes/major|minor|patch`, as in the other OpsMill repositories. A pull request that touches several
  adapters cannot say which adapter a label applies to.

## Design

1. **`ci.yml`, on pull requests and pushes to `main`.**
   - A job lists the changed adapters. It reuses the closure of `development/adapter_release`: a change to
     `genericrestapi` also changes `djangorestapi`, `peeringmanager` and `webex`, and a change to `djangorestapi`
     also changes `peeringmanager`.
   - A matrix job runs these checks for each changed adapter and each Python version: `uv lock --check`,
     `uv run ty check` and `uv run pytest`. Python runs against a checkout of `opsmill/infrahub-sync` at the
     repository variable `SYNC_REF`, set to `feature/v3-develop` until V3 is released.
   - A job checks the whole repository once: Ruff 0.15.5 check and format, yamllint, rumdl and actionlint. The
     configuration files for yamllint and rumdl are copied from `opsmill/infrahub-sync`.
   - A summary job named `ci-gate` that branch protection can require.
   - Actions are pinned to commit hashes, as in `release-adapters.yml`. Each workflow uses top-level
     `permissions: {}`, gives each job only what it needs, and cancels runs that a newer push replaced.
2. **`changelog-check.yml`, on pull requests.** Each changed adapter needs a fragment
   `adapters/<name>/changelog/<id>.<type>.md`. The label `ci/skip-changelog` skips the check. It is adapted from
   `infrahub-arista-avd/.github/workflows/changelog-check.yml`. Each adapter's `pyproject.toml` gets the
   `[tool.towncrier]` configuration of Sync, with its own title and links.
3. **Labels.** `.github/labels.yml` is copied from Sync, with one `adapter/<name>` label per adapter added.
   `labels.yml` keeps the repository labels in step with that file. `labeler.yml` puts the `adapter/<name>` labels
   on pull requests from the changed paths.
4. **`release-prepare.yml`, started by hand.**
   - It covers each adapter that has fragments, and each adapter that depends on one of those adapters. A dependent
     adapter with no fragment of its own gets a patch increase and a generated fragment that names the new version
     of the adapter it depends on.
   - The increase starts from the last `<name>/v*` tag. With no tag, the current version is released as it is.
   - The new version goes into `pyproject.toml` and `infrahub-sync-adapter.json`, which must be equal.
   - towncrier builds `adapters/<name>/CHANGELOG.md` and deletes the fragments.
   - The workflow pushes the branch `release/adapters-<date>` and opens the pull request.
5. **`release-adapters.yml`, extended.** After it pushes the tags, it creates one GitHub release for each tag, with
   the section of `CHANGELOG.md` for that version.

## Facts gathered on 2026-12-10

- With the pinned Ruff 0.15.5, `ruff check` and `ruff format --check` pass. `ty check` passes on all 11 adapters.
- The tests need Sync's V3 code. With only the Sync release on PyPI installed, they fail with missing modules.
- No adapter tag exists yet. The versions in `pyproject.toml` were raised by hand, for example `netbox` 1.1.0.
- `main` has no branch protection. The repository has no secrets and no variables.
- `opsmill/infrahub-mcp` has the secrets `GH_INFRAHUB_BOT_TOKEN`, `GH_UPDATE_PACKAGE_OTTO`, `PYPI_TOKEN`,
  `HARBOR_USERNAME` and `HARBOR_PASSWORD`, and the variable `HARBOR_HOST`.

## Settings the repository needs

- Secret `GH_INFRAHUB_BOT_TOKEN`: the bot token that `opsmill/infrahub-mcp` uses in `auto-bump.yml` and
  `release-publish.yml`. `release-prepare.yml` pushes the release branch and opens the release pull request with
  it, because a pull request opened with `GITHUB_TOKEN` does not start CI. An administrator has to add it.
- Variable `SYNC_REF`: the `opsmill/infrahub-sync` reference that the pull request checks test against, set to
  `feature/v3-develop` until V3 is released.
- No `PYPI_TOKEN`, because the adapters are not published to PyPI.

## Comparison with `opsmill/infrahub-mcp`

The release flow follows the flow of `infrahub-mcp`: a maintainer starts `auto-bump.yml`, which runs
`towncrier build` and opens a release pull request; the merge starts `release-publish.yml`, which creates the tag and
the GitHub release. The differences:

- One version and one tag per adapter (`<name>/v<version>`) instead of one for the repository (`v<version>`).
- The increase comes from the fragment types of each adapter, not from `changes/*` labels on the merged pull
  requests, so there is no `release-label-check.yml`.
- The tags are created by `release-adapters.yml`, after it locks and tests each adapter against a Sync reference,
  not on the merge itself.
- The tests run against a checkout of `opsmill/infrahub-sync`, and only for the adapters that changed.
- No PyPI or Docker publishing, no docs build.
- Actions pinned to commit hashes, where `infrahub-mcp` uses tags such as `actions/checkout@v7`.
- `changelog-check.yml` runs on pull requests; in `infrahub-mcp` it runs only when started by hand.

## Left open
- Branch protection on `main` that requires `ci-gate` and the changelog check, which an administrator has to set.
- Whether rumdl and yamllint report errors on the current Markdown and YAML files. This has not been checked.
