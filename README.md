# Infrahub Sync adapter sources

Each project in `adapters/` has its own declaration, Python package and locked build dependencies.
These projects were copied from OpsMill's Infrahub Sync checkout at `97ff0ee12` and retain its Apache 2.0 license.

To install NetBox from this private repository, register its HTTPS address as an adapter source in Sync with
a GitHub token granting read access to repository contents. Select a commit from this repository and enter
`adapters/netbox` as the project directory. To install from an authenticated local checkout instead, run:

```bash
infrahub-sync adapters install adapters/netbox --reason "Install the NetBox source adapter"
```

The other projects are aci, djangorestapi, genericrestapi, ipfabricsync, msgraphsync, nautobot, peeringmanager, prometheus, slurpitsync and webex.
Installing the IP Fabric adapter needs access to the urllib3-future isolation index
(https://jawah.github.io/urllib3.future/isolation/simple/), which its lock names.

The locks of `djangorestapi`, `nautobot`, `netbox`, `peeringmanager` and `webex` record `genericrestapi` as a
`directory` source, and the locks of `nautobot`, `netbox` and `peeringmanager` also record `djangorestapi`, as
described in "Dependencies between adapters" below. To
install one of these adapters from a commit where its lock records such a source, you need a Sync version that accepts
a `directory` source inside the fetched repository. No Sync
release accepts it yet. An earlier Sync version refuses the install with the error `adapter-source-local-path`, because
it refuses every local source in a lock. The locks of the other adapters record no `directory` source, so those
adapters install as before.

## Dependencies between adapters

An adapter can use the code of another adapter of this repository by declaring it as a dependency. Peering Manager
and Webex depend on `genericrestapi` in this way, so the Generic REST code exists only in
`adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`. A fix to that file reaches both adapters. The
`djangorestapi` adapter subclasses the Generic REST adapter in the same way, and Peering Manager subclasses
`djangorestapi`.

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

The code imports the other adapter's package by its own name, for example
`from infrahub_sync_genericrestapi.adapter import GenericrestapiAdapter, GenericrestapiModel`. After a change to the
dependencies, run `uv lock` in the adapter directory and commit the lock in the same commit. The lock then records
the other adapter as `source = { directory = "../genericrestapi" }`. Each adapter keeps its own lock, and that lock
includes only the adapters it depends on.

The dependency is not editable, and the repository has no uv workspace. Both an editable path and a workspace make
the lock record an `editable` source, and Sync refuses a lock with an `editable` source.

The adapter that other adapters depend on declares which files make uv build it again, in its own `pyproject.toml`:

```toml
[tool.uv]
cache-keys = [{ file = "pyproject.toml" }, { file = "infrahub_sync_genericrestapi/**/*.py" }]
```

Without this table, uv keeps the build that it made from the earlier code, and the tests of Peering Manager and
Webex would not run against a change to `genericrestapi`.

## Destination adapters

Peering Manager is a destination from version 1.2.0: a team can plan a sync into Peering Manager, apply the saved
plan, run `verify` and resume an interrupted apply. Its declaration states the roles `source` and `destination`, the
write operations `create` and `update`, and `destination_schema_read`, which only a Sync version with spec 036 of
`opsmill/infrahub-sync` accepts. `examples/infrahub_to_peering-manager/config.yml` is an example for Peering Manager
1.11.

The shared code of these destinations is the `djangorestapi` adapter (`adapters/djangorestapi`), which subclasses
the Generic REST adapter:

- `http_client.py`: a client that writes with POST and PATCH and reads every page of a list;
- `openapi.py`: a reader that turns the OpenAPI 3 document of a Django REST Framework tool and the configuration into
  the destination schema snapshot that Sync checks a plan against, and the class method `read_destination_schema`;
- `adapter.py`: `DjangorestapiAdapter`, a destination base that applies a saved plan convergently, resolves peers by
  their identifiers, and reads nodes for `verify`.

Its declaration states the role `source` only: a tool needs its own schema address and defaults, which a subclass such
as Peering Manager gives.

A Peering Manager destination needs `url` in its settings, and either a stored credential (`credential:` in the
destination block) or `token` in its settings. Sync reads the destination schema from the sync configuration
only: no adapter of this repository reads an address or a credential from the environment in its own code (the
Microsoft Graph README describes what its Azure library still reads), so that a stored
credential's token is never sent to an address taken from the worker's environment. Basic
authentication works with `username` and `password` in the settings, not with a stored credential. NetBox and Nautobot are source adapters only; their schema read comes once Sync accepts a
`directory` source.

## Reusing an adapter from another repository

A team that writes its own adapter in its own repository can use the code of an adapter of this repository without
copying it. The adapters of this repository are not published to PyPI, so the team declares this repository as a Git
dependency of its adapter.

This repository is at https://github.com/opsmill/infrahub-sync-adapters. It is private today. A team outside OpsMill
can depend on it only once the repository is public, or once the team has read access to it.

In the `pyproject.toml` of its adapter, the team names the adapter package, the address of this repository, the
directory of the adapter and a tag:

```toml
[project]
dependencies = [
    "infrahub-sync-genericrestapi",
]

[tool.uv.sources]
infrahub-sync-genericrestapi = { git = "https://github.com/opsmill/infrahub-sync-adapters", subdirectory = "adapters/genericrestapi", tag = "genericrestapi/v1.0.0" }
```

The tag has the form `<name>/v<version>`. No adapter tag exists yet: the release workflow of this repository creates
the tags, and `genericrestapi/v1.0.0` is only an example.

After `uv lock`, the lock records the full commit of the tag, in the form
`source = { git = "https://github.com/opsmill/infrahub-sync-adapters?subdirectory=adapters%2Fgenericrestapi&tag=genericrestapi%2Fv1.0.0#<full commit>" }`.

A team that depends on `peeringmanager` in the same way, with `subdirectory = "adapters/peeringmanager"` and a
`peeringmanager/v<version>` tag, also gets `genericrestapi`. uv reads the `../genericrestapi` path of `peeringmanager`
in the same commit, and the lock records `genericrestapi` as a `git` source with
`subdirectory=adapters%2Fgenericrestapi` at that commit. `uv sync` then installs both adapters.

These results come from a trial with a local copy of this repository that held the tags `genericrestapi/v1.0.0` and
`peeringmanager/v1.0.0`.

The other way is to add this repository as a Git submodule of the team's repository, and to depend on the adapter
directory by path. The lock then records a `directory` source. This way was not tested.

Sync does not accept a Git source or a submodule at install yet. Once it does, an install that needs a repository that
is not a registered adapter source will stop before Sync fetches that repository. Sync will show the administrator the
address of the repository, the commit, and the dependency or submodule that names it. The administrator will then
choose whether to register that address as an adapter source, with its own optional token, and continue the install.
The default choice will be not to register it. Once the address is registered, later installs that need it will not
ask again. Sync will fetch that repository with the same rules as this one: the `https` protocol only, no redirect, no
hook, and the pinned commit only.

## Adapter tests

The adapter suites that exercise registered installs require the Sync checkout with registered-adapter support.
The published 3.0.0a6 wheel predates those interfaces. From an adapter directory, point Python at the Sync checkout:

```bash
PYTHONPATH=/path/to/infrahub-sync uv run --locked pytest
```

## Checks on pull requests

The workflow "CI" (`.github/workflows/ci.yml`) runs on each pull request and each push to `main`. It runs a check
only when a file of its kind changed:

- Ruff 0.15.5 checks the formatting and the lint rules of the whole repository, with the root `ruff.toml` that each
  adapter's `pyproject.toml` extends;
- yamllint checks the YAML files with `.yamllint.yml`, rumdl checks the Markdown files with `.rumdl.toml`, and
  actionlint checks the workflows;
- the release script in `development/adapter_release` runs its own lock check, type check and tests;
- for each changed adapter, and each adapter that depends on a changed adapter, the workflow runs
  `uv lock --check`, the ty type check and the tests on Python 3.11, 3.12 and 3.13. The tests and the type check
  read Sync from a checkout of `opsmill/infrahub-sync` at the repository variable `SYNC_REF`, or at
  `feature/v3-develop` when the variable is not set. A change to the CI configuration itself tests every adapter.

The job "CI gate" fails when any other job failed or was cancelled, so branch protection can require that one check.

To list the adapters that your branch changes, as CI does:

```bash
uv run --project development/adapter_release adapter-release changed --base origin/main
```

## Changelog fragments

Each adapter has its own changelog, `adapters/<name>/CHANGELOG.md`, which towncrier builds from the fragments in
`adapters/<name>/changelog/`. A pull request that changes a file of an adapter, other than a fragment, must add a
fragment for that adapter. The workflow "Changelog" (`.github/workflows/changelog-check.yml`) fails otherwise. The
label `ci/skip-changelog` skips the check, for a change that users do not see.

A fragment is a file `<id>.<type>.md`, with the issue number as `<id>`, or `+` followed by a short name when there
is no issue: for example `adapters/netbox/changelog/+schema-read.added.md`. Its text is one entry of the changelog.
The type decides the section of the changelog and the part of the version that the next release raises:

| Type | Section | Version raised |
|---|---|---|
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

Each adapter is released on its own, with the tag `<name>/v<version>`, for example `netbox/v1.2.0`. The version is
the `version` of the adapter's `pyproject.toml` and of its `infrahub-sync-adapter.json`, which must be equal. The
adapters are not published to PyPI: Sync installs them from a commit or a tag of this repository.

A release has two steps, each a workflow that a maintainer runs from the Actions tab, on `main`.

### 1. Prepare the release pull request

The workflow "Prepare the adapter release" (`.github/workflows/release-prepare.yml`) gives a new version to each
adapter that has changelog fragments, and to each adapter that depends on one of those adapters:

- the new version raises the version of the adapter's last tag by the part that its fragment types give (see
  "Changelog fragments"). An adapter with no tag is released at its current version, and a version already raised by
  hand above the computed one is kept;
- an adapter that is released only because it depends on a released adapter gets its patch number raised and a
  `housekeeping` fragment that names the new version of that adapter;
- the workflow writes the version to `pyproject.toml` and `infrahub-sync-adapter.json`, builds `CHANGELOG.md` with
  towncrier, which deletes the fragments, and locks each adapter again, because a lock records the versions of the
  adapters it depends on.

The workflow pushes the result to the branch `release/adapters` and opens a pull request with the label
`ci/skip-changelog`, or updates the open one. Review each new section of `CHANGELOG.md`: it becomes the text of the
GitHub release. The workflow pushes and opens the pull request with the secret `GH_INFRAHUB_BOT_TOKEN`, because a pull
request opened with the token of the workflow starts no checks.

To see the new versions without a pull request, run `prepare` locally; it changes the version files and writes the
fragments, but does not run towncrier:

```bash
uv run --project development/adapter_release adapter-release prepare
```

### 2. Tag the adapters and create the GitHub releases

After the release pull request is merged, and before each Sync release, a maintainer runs the workflow "Release
adapters" (`.github/workflows/release-adapters.yml`). It has two inputs:

- `sync-ref` (required): the tag, branch or commit of `opsmill/infrahub-sync` whose libraries the adapters are locked
  against, as listed in `infrahub_sync/provided_libraries.json` of that reference;
- `push-tags` (default false): when false, the workflow only reports; when true, it also creates the tags, pushes
  them, and creates one GitHub release for each tag. The text of a release is the section of the adapter's
  `CHANGELOG.md` for that version; without such a section, it says so and the job shows a warning.

The workflow locks each adapter again with each library that Sync provides held at its version
(`uv lock --upgrade-package <name>==<version>`), runs the tests of each adapter on Python 3.11, 3.12 and 3.13, and
writes a release report to the job summary. The report gives one row per adapter and one of these actions:

- `tag`: the adapter changed since its last tag, or has no tag, and `<name>/v<version>` will be created. A tag that
  exists on `HEAD` here but not on `origin` also gets `tag`, so that it is pushed;
- `none`: nothing changed since the last tag;
- `needs a new version`: the adapter changed, but `<name>/v<version>` already exists here or on `origin`. Raise the
  version in `pyproject.toml` and in the declaration, then run the workflow again;
- `blocked: lock changed`: locking again changed the adapter's `uv.lock`. The workflow uploads the locks that changed
  as the artifact `changed-locks`. Commit them through a pull request, then run the workflow again;
- `blocked: tests failed`: the tests failed on at least one of Python 3.11, 3.12 and 3.13, did not run on one of
  them, ran on another commit, or ran with uncommitted changes in the adapter or in a directory it depends on;
- `error`: for example, the two versions differ, the version is not a valid version or is lower than the last tag,
  `uv lock` failed, the lock names a source other than a package index, the project itself or a `directory` under
  `adapters/`, or the `[tool.uv] cache-keys` of a `directory` source do not cover the `.py` files of its package.

An adapter counts as changed when a file changed since its last tag, in its own directory or in a directory that its
`uv.lock` records as a `directory` source. A change to `genericrestapi` therefore also changes `peeringmanager` and
`webex`. The report lists the paths that changed. Only committed changes count, because a tag points to a commit.

A tag is blocked in these cases:

- the adapter's tests failed or did not run;
- the tag `<name>/v<version>` already exists;
- the adapter's row is `error`;
- any adapter's lock changed. Then no tag is created for any adapter, because each tag must point to a commit that
  holds the current locks;
- the commit is not on the default branch. The workflow creates tags only when it runs on the default branch, and the
  script refuses a commit that is not on `origin/main` (or the branch given with `--branch`).

The tags are lightweight tags: they name a commit and carry no message or signature. The script creates them even
where the Git configuration signs every tag (`tag.gpgsign`). In the workflow, the checkouts keep no credentials, so
the steps that run `uv` and the release script have none; only the last two steps receive the write token. They run
`git push --atomic` for the tags that the script created, then `gh release create` for each of those tags.

GitHub runs a manually triggered workflow only when its file is on the default branch, so the workflow can run only
after it is merged there. To run the release locally, from the repository root:

```bash
release="uv run --project development/adapter_release adapter-release"
$release lock --sync /path/to/infrahub-sync --output lock-results.json
$release test --sync /path/to/infrahub-sync --output results.json
$release plan --sync /path/to/infrahub-sync --test-results results.json --lock-results lock-results.json
$release tag --sync /path/to/infrahub-sync --test-results results.json --lock-results lock-results.json
$release notes --tag netbox/v1.2.0   # the text of the GitHub release of a tag
```

`plan` and `tag` give the same action for each adapter. `tag` creates the tags locally, and pushes them to `origin`
only with `--push`; a later `tag --push` also pushes tags that an earlier run created but did not push. Both read the
tags of `origin` with `git ls-remote`, or only the local tags with `--local-tags` after a `git fetch --tags`.
`uv run --project development/adapter_release adapter-release --help` lists the options of each command.
