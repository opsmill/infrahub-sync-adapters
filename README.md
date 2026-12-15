# Infrahub Sync adapters

This repository holds the adapters that OpsMill maintains for Infrahub Sync 3. An adapter connects Sync to one
external system, such as NetBox, Nautobot or IP Fabric. Sync installs each adapter from a tag or a commit of this
repository; the adapters are not published to the Python Package Index.

The documentation for Sync and for each adapter is in the [`opsmill/infrahub-sync`](https://github.com/opsmill/infrahub-sync)
repository, and is published at [feature-v3-develop.infrahub-sync.pages.dev](https://feature-v3-develop.infrahub-sync.pages.dev/).
This README describes how to work in this repository: its layout, the checks on pull requests and the release of an
adapter.

The adapters are open source under the Apache 2.0 license; see [LICENSE.txt](LICENSE.txt).

## Adapters in this repository

Each directory in `adapters/` is a project of its own, with a `pyproject.toml`, a `uv.lock`, a declaration
`infrahub-sync-adapter.json` and a changelog.

| Adapter | Directory | Roles | Documentation |
| --- | --- | --- | --- |
| Cisco ACI | `adapters/aci` | source | [Cisco ACI adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/aci) |
| Django REST Framework base | `adapters/djangorestapi` | source | None: a base for other adapters, such as Peering Manager |
| Generic REST API | `adapters/genericrestapi` | source | [Generic REST API adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/genericrestapi) |
| IP Fabric | `adapters/ipfabricsync` | source | [IP Fabric adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/ipfabric) |
| Microsoft Graph | `adapters/msgraphsync` | source | [Microsoft Graph adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/msgraphsync) |
| Nautobot | `adapters/nautobot` | source | [Nautobot adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/nautobot) |
| NetBox | `adapters/netbox` | source | [NetBox adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/netbox) |
| Peering Manager | `adapters/peeringmanager` | source, destination | [Peering Manager adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/peering-manager) |
| Prometheus | `adapters/prometheus` | source | [Prometheus adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/prometheus) |
| Slurp'it | `adapters/slurpitsync` | source | [Slurp'it adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/slurpit) |
| Webex | `adapters/webex` | source | [Webex adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/webex) |

`examples/` holds two sync configurations: `netbox_to_infrahub` and `infrahub_to_peering-manager`.

## Install an adapter in Sync

An administrator records this repository once as an adapter source. An Adapter Manager or an administrator then
installs an adapter from a tag or a full commit SHA, and names the directory of the adapter:

```bash
infrahub-sync adapters sources create opsmill --address https://github.com/opsmill/infrahub-sync-adapters
infrahub-sync adapters install --source opsmill --ref <tag or commit> --directory adapters/netbox \
  --reason "Install the NetBox adapter"
```

Add `--check` to run every check of the install without storing anything. A release tag has the form
`<name>/v<version>`, for example `netbox/v1.2.0`. No release tag exists yet, so install from a commit.

The IP Fabric adapter needs one more setting on the deployment, because its lock takes `urllib3-future` from the
isolation index of that project.

[Manage adapter versions](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/managing-adapters) describes the
install, the package index settings and the causes of a refused install.
[Write an adapter](https://feature-v3-develop.infrahub-sync.pages.dev/adapters/authoring-adapters) describes how to
change a maintained adapter in a fork.

## Dependencies between adapters

An adapter can use the code of another adapter of this repository, so that shared code exists in one place only:

- Webex depends on `genericrestapi`;
- `djangorestapi` subclasses the Generic REST API adapter, and Peering Manager subclasses `djangorestapi`;
- NetBox and Nautobot depend on `djangorestapi`, which reads their schema from OpenAPI, and through it on
  `genericrestapi`.

A fix to `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py` therefore reaches every adapter that
depends on it.

The adapter that depends on another one names it by its directory in its `pyproject.toml`:

```toml
[project]
dependencies = [
    "infrahub-sync>=3.0.0a1,<4",
    "infrahub-sync-genericrestapi",
]

[tool.uv.sources]
infrahub-sync-genericrestapi = { path = "../genericrestapi" }
```

The code imports the package of the other adapter by its own name, for example
`from infrahub_sync_genericrestapi.adapter import GenericrestapiAdapter`. After you change the dependencies, run
`uv lock` in the adapter directory and commit the lock in the same commit. The lock then records the other adapter as
`source = { directory = "../genericrestapi" }`. Each adapter keeps its own lock, which includes only the adapters it
depends on.

Do not make the dependency editable, and do not add a uv workspace. Both make the lock record an `editable` source,
and Sync refuses a lock with an `editable` source.

The adapter that other adapters depend on lists, in its own `pyproject.toml`, the files that make uv build it again:

```toml
[tool.uv]
cache-keys = [{ file = "pyproject.toml" }, { file = "infrahub_sync_genericrestapi/**/*.py" }]
```

Without this table, uv keeps the build of the earlier code, and the tests of the adapters that depend on it run
against that earlier code.

## Run the tests of an adapter

The tests import Sync from a checkout of `opsmill/infrahub-sync`, as CI does. From the directory of an adapter:

```bash
PYTHONPATH=/path/to/infrahub-sync uv run --locked pytest
PYTHONPATH=/path/to/infrahub-sync uv run --locked ty check
```

CI uses the branch `feature/v3-develop` of `opsmill/infrahub-sync`, or the reference in the repository variable
`SYNC_REF` when it is set.

## Checks on pull requests

The workflow "CI" (`.github/workflows/ci.yml`) runs on each pull request and each push to `main`. It runs a check
only when a file of its kind changed:

- Ruff 0.15.5 checks the formatting and the lint rules of the whole repository, with the root `ruff.toml` that the
  `pyproject.toml` of each adapter extends.
- yamllint checks the YAML files with `.yamllint.yml`, rumdl checks the Markdown files with `.rumdl.toml`, and
  actionlint checks the workflows.
- The release script in `development/adapter_release` runs its own lock check, type check and tests.
- For each changed adapter, and each adapter that depends on a changed adapter, the workflow runs `uv lock --check`,
  the ty type check and the tests on Python 3.11, 3.12 and 3.13. A change to the CI configuration tests every
  adapter.

The job "CI gate" fails when any other job failed or was cancelled, so branch protection requires only that check.

To list the adapters that your branch changes, as CI does:

```bash
uv run --project development/adapter_release adapter-release changed --base origin/main
```

## Changelog fragments

Each adapter has its own changelog, `adapters/<name>/CHANGELOG.md`, which towncrier builds from the fragments in
`adapters/<name>/changelog/`. A pull request that changes a file of an adapter, other than a fragment, must add a
fragment for that adapter, or the workflow "Changelog" (`.github/workflows/changelog-check.yml`) fails. The label
`ci/skip-changelog` skips the check, for a change that users do not notice.

A fragment is a file `<id>.<type>.md`. The `<id>` is the issue number, or `+` followed by a short name when there is
no issue, for example `adapters/netbox/changelog/+schema-read.added.md`. The text of the file is one entry of the
changelog. The type sets the section of the changelog and the part of the version that the next release raises:

| Type | Section | Version raised |
| --- | --- | --- |
| `removed` | Removed | major |
| `added`, `changed`, `deprecated` | Added, Changed, Deprecated | minor |
| `fixed`, `security`, `housekeeping` | Fixed, Security, Housekeeping | patch |

A change to an adapter that other adapters depend on, such as `genericrestapi`, needs a fragment for that adapter
only. The release preparation writes a `housekeeping` fragment for each adapter that depends on it.

To check your branch before you push:

```bash
uv run --project development/adapter_release adapter-release check-fragments --base origin/main
```

## Releasing an adapter

Each adapter is released on its own, with the tag `<name>/v<version>`, for example `netbox/v1.2.0`. The version is the
`version` in the `pyproject.toml` of the adapter and in its `infrahub-sync-adapter.json`; the two must be equal.

A release has two steps. Each step is a workflow that a maintainer runs from the Actions tab, on `main`.

### 1. Prepare the release pull request

The workflow "Prepare the adapter release" (`.github/workflows/release-prepare.yml`) gives a new version to each
adapter that has changelog fragments, and to each adapter that depends on one of those adapters:

- The new version raises the version of the last tag of the adapter by the part that its fragment types set (see
  [Changelog fragments](#changelog-fragments)). An adapter with no tag is released at its current version. A version
  that you already raised above the computed one is kept.
- An adapter that is released only because it depends on a released adapter gets its patch number raised, and a
  `housekeeping` fragment that names the new version of that adapter.
- The workflow writes the version to `pyproject.toml` and `infrahub-sync-adapter.json`, builds `CHANGELOG.md` with
  towncrier, which deletes the fragments, and locks each adapter again, because a lock records the versions of the
  adapters it depends on.

The workflow pushes the result to the branch `release/adapters` and opens a pull request with the label
`ci/skip-changelog`, or updates the open one. Review each new section of `CHANGELOG.md`: it becomes the text of the
GitHub release. The workflow opens the pull request with the secret `GH_INFRAHUB_BOT_TOKEN`, because GitHub starts no
checks on a pull request that the token of the workflow opens.

To view the new versions without a pull request, run `prepare` locally. It changes the version files and writes the
fragments, but does not run towncrier:

```bash
uv run --project development/adapter_release adapter-release prepare
```

### 2. Tag the adapters and create the GitHub releases

After the release pull request is merged, and before each Sync release, a maintainer runs the workflow "Release
adapters" (`.github/workflows/release-adapters.yml`). It has two inputs:

- `sync-ref` (required): the tag, branch or commit of `opsmill/infrahub-sync` whose libraries the adapters are locked
  against, as listed in `infrahub_sync/provided_libraries.json` at that reference.
- `push-tags` (default `false`): when `false`, the workflow only reports. When `true`, it also creates the tags,
  pushes them, and creates one GitHub release for each tag. The text of a release is the section of `CHANGELOG.md`
  for that version. Without such a section, the release says so and the job shows a warning.

The workflow locks each adapter again with each library that Sync provides held at its version
(`uv lock --upgrade-package <name>==<version>`), runs the tests of each adapter on Python 3.11, 3.12 and 3.13, and
writes a release report to the job summary. The report has one row for each adapter, with one of these actions:

- `tag`: the adapter changed since its last tag, or has no tag, and `<name>/v<version>` will be created. A tag that
  exists on `HEAD` locally but not on `origin` also gets `tag`, so that it is pushed.
- `none`: nothing changed since the last tag.
- `needs a new version`: the adapter changed, but `<name>/v<version>` already exists locally or on `origin`. Raise
  the version in `pyproject.toml` and in the declaration, then run the workflow again.
- `blocked: lock changed`: locking again changed the `uv.lock` of the adapter. The workflow uploads the changed locks
  as the artifact `changed-locks`. Commit them through a pull request, then run the workflow again.
- `blocked: tests failed`: the tests failed on at least one of Python 3.11, 3.12 and 3.13, did not run on one of
  them, ran on another commit, or ran with uncommitted changes in the adapter or in a directory it depends on.
- `error`: for example, the two versions differ, the version is not valid or is lower than the last tag, `uv lock`
  failed, the lock names a source other than a package index, the project itself or a `directory` under `adapters/`,
  or the `[tool.uv] cache-keys` of a `directory` source do not cover the `.py` files of its package.

An adapter counts as changed when a committed file changed since its last tag, in its own directory or in a directory
that its `uv.lock` records as a `directory` source. A change to `genericrestapi` therefore also changes the adapters
that depend on it. The report lists the paths that changed.

No tag is created for an adapter when:

- its tests failed or did not run;
- the tag `<name>/v<version>` already exists;
- its row is `error`;
- the lock of any adapter changed. Then no tag is created for any adapter, because each tag must point to a commit
  that holds the current locks;
- the commit is not on the default branch. The workflow creates tags only when it runs on the default branch, and the
  script refuses a commit that is not on `origin/main`, or on the branch given with `--branch`.

The tags are lightweight tags: they name a commit and carry no message or signature, even where the Git configuration
signs every tag (`tag.gpgsign`). In the workflow, the checkouts keep no credentials, so the steps that run `uv` and
the release script have none. Only the last two steps receive the write token: they run `git push --atomic` for the
new tags, then `gh release create` for each of them.

GitHub runs a manually started workflow only when its file is on the default branch. To run the release locally, from
the repository root:

```bash
release="uv run --project development/adapter_release adapter-release"
$release lock --sync /path/to/infrahub-sync --output lock-results.json
$release test --sync /path/to/infrahub-sync --output results.json
$release plan --sync /path/to/infrahub-sync --test-results results.json --lock-results lock-results.json
$release tag --sync /path/to/infrahub-sync --test-results results.json --lock-results lock-results.json
$release notes --tag netbox/v1.2.0   # the text of the GitHub release of a tag
```

`plan` and `tag` give the same action for each adapter. `tag` creates the tags locally, and pushes them to `origin`
only with `--push`. A later `tag --push` also pushes tags that an earlier run created but did not push. Both commands
read the tags of `origin` with `git ls-remote`, or only the local tags with `--local-tags` after a `git fetch --tags`.
`adapter-release --help` lists the options of each command.
