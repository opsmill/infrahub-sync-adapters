# Infrahub Sync Adapters Constitution

`opsmill/infrahub-sync-adapters` holds the adapters that OpsMill maintains for Infrahub Sync: aci,
genericrestapi, ipfabricsync, msgraphsync, nautobot, netbox, peeringmanager, prometheus,
slurpitsync and webex. Sync installs an adapter from a commit of this repository and loads it on its
workers. The behavior of a sync (read-only by default, idempotent runs, approval before a write,
handling of secrets) is governed by the constitution of `opsmill/infrahub-sync`. This constitution
governs what an adapter project controls: its declaration, its dependencies, its code, its tests and
its releases.

## Core Principles

### I. One adapter, one project

Each adapter lives in `adapters/<name>/` and can be installed on its own.

- The directory MUST contain the declaration `infrahub-sync-adapter.json`, a `pyproject.toml`, one
  Python package named `infrahub_sync_<name>`, and its tests under `tests/`.
- The `entry` of the declaration MUST name the adapter and model classes of that package.
- `sync_versions` in the declaration and the range of the `infrahub-sync` dependency in
  `pyproject.toml` MUST name the same versions.
- An adapter MUST NOT import code from another adapter's directory, except through a declared
  dependency (Principle III).

**Rationale:** Sync installs, versions and loads each adapter separately. A project that only
works with files outside its directory, or whose declaration disagrees with its dependencies,
fails at install time on a worker instead of in review.

### II. Sync provides its libraries; the adapter declares the rest

- The dependencies of an adapter MUST list only the libraries that Sync does not provide, such as
  the vendor client (`pynetbox`, `pynautobot`, `ipfabric`, `slurpit-sdk`), plus the
  `infrahub-sync` range of Principle I.
- Libraries that Sync provides (`diffsync`, `structlog`, `requests` and the others listed in
  `infrahub_sync/provided_libraries.json` of `opsmill/infrahub-sync`) MUST NOT be added as
  dependencies of an adapter.
- Every dependency MUST be locked with `uv`. A change to the dependencies MUST update the lock in
  the same commit.
- A package index other than PyPI MUST be declared in the adapter's own `pyproject.toml`, as
  `ipfabricsync` does for `urllib3-future`.

**Rationale:** The worker runs an adapter next to the libraries of its Sync release. Declaring a
library that Sync already provides can install a second version that conflicts with Sync's own.

### III. Shared adapter code has one source

- Code that several adapters use MUST live in one adapter project, and the adapters that use it
  MUST depend on that project.
- Adding a new copy of another adapter's code is not allowed.

**Rationale:** Copies drift apart and a fix reaches only one of them. Today `peeringmanager` and
`webex` each keep a copy of the Generic REST code of `genericrestapi`. Spec 001 of this repository
(session of 2026-12-07) replaces those copies with a dependency on the `genericrestapi` directory.
Each adapter keeps its own lock, and that lock includes only the adapters it depends on.

### IV. Credentials and settings are declared, never committed

- The declaration MUST list every setting the adapter accepts in `allowed_settings`, and every
  setting that holds a secret in `credential_setting_paths` and `credential_fields`, so that Sync
  can store those values as credentials and keep them out of configurations, logs and output.
- `request_error_modules` MUST name the modules whose exceptions mean that the remote system
  refused or failed a request.
- No file of this repository MAY contain a real token, password or internal hostname. Examples
  under `examples/` and test fixtures MUST use placeholder values.

**Rationale:** Sync handles secrets from what the declaration says. A secret setting that is
missing from the declaration is treated as plain configuration, and can be shown or logged.

### V. Tests run against a Sync checkout with locked dependencies

- A change to an adapter MUST come with tests in that adapter's `tests/` directory, in the same
  commit or pull request.
- The tests MUST pass with `uv run --locked pytest` from the adapter directory, with `PYTHONPATH`
  pointing to an `opsmill/infrahub-sync` checkout that has registered-adapter support, as the
  README describes.
- Tests MUST NOT need a live remote system. Tests that do MUST be marked and left out of the
  default run.
- Adapters whose development group includes `ruff` and `ty` MUST pass `uv run ruff check` and
  `uv run ty check` from their directory. Today every adapter except `genericrestapi` does.

**Rationale:** This repository has no CI. The locked test run on each adapter is the only check
that the adapter still works with the Sync interfaces it needs.

### VI. Each adapter is released on its own

- Each adapter MUST carry its own version, in `pyproject.toml` and in the `version` of its
  declaration, and both MUST be equal.
- A release of an adapter MUST be tagged `<name>/v<version>`, for example `netbox/v1.2.0`.
- The adapters MUST NOT be published to PyPI. Sync installs them from this repository.
- Before each Sync release, the adapters MUST be locked again against the libraries of that
  release and tested. An adapter whose result changed MUST get a new version and tag.

**Rationale:** Adapters change at different rates from Sync and from each other. These rules come
from the decisions of 2026-12-05 and 2026-12-07 recorded in spec 031 of `opsmill/infrahub-sync`
and in its brief for the adapters workspace.

## Technology Constraints

- Python `>=3.11,<3.14` for every adapter. The type check targets Python 3.11.
- `uv` for locking and running; `hatchling` builds each package.
- Lint and format rules come from the root `ruff.toml`. An adapter's `pyproject.toml` extends it
  with `extend = "../../ruff.toml"` and lists only its own exceptions.
- A new runtime dependency MUST be justified in the pull request that adds it.

## Development Workflow

- Specs live under `dev/specs/`, one directory per spec, and are written with Spec Kit.
- A change that users of an adapter can notice MUST add a fragment in `adapters/<name>/changelog/`.
- Commits are small and scoped, with an imperative subject line. Do not force-push shared branches.
- Text that describes an earlier model of adapters (adapter files, build commands, copies of
  modules from `opsmill/infrahub-sync`) MUST be removed when the code it describes changes.

## Governance

This constitution is the reference for how adapters are built, tested and released in
`opsmill/infrahub-sync-adapters`. For the behavior of a sync, the constitution of
`opsmill/infrahub-sync` governs, and this one MUST NOT contradict it.

- **Compliance:** Every pull request and review MUST check these principles. Reviewers SHOULD cite
  the principle number when they flag an issue, for example "Principle II: `structlog` is
  provided by Sync".
- **Amendments:** A change needs a written proposal with its reason, approval by a maintainer, a
  migration plan when existing adapters must change, and a new version number.
- **Versioning:** This constitution has its own semantic version.
    - MAJOR: a principle is removed or redefined.
    - MINOR: a principle or section is added, or guidance is expanded.
    - PATCH: clarifications and wording.
- **Runtime guidance:** `README.md`, `CLAUDE.md` and the specs under `dev/specs/` hold the
  day-to-day instructions. Where they conflict with this constitution, the constitution governs.

**Version**: 1.0.1 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-07
