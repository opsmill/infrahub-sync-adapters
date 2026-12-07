# Infrahub Sync adapter sources

Each project in `adapters/` has its own declaration, Python package and locked build dependencies.
These projects were copied from OpsMill's Infrahub Sync checkout at `97ff0ee12` and retain its Apache 2.0 license.

To install NetBox from this private repository, register its HTTPS address as an adapter source in Sync with
a GitHub token granting read access to repository contents. Select a commit from this repository and enter
`adapters/netbox` as the project directory. To install from an authenticated local checkout instead, run:

```bash
infrahub-sync adapters install adapters/netbox --reason "Install the NetBox source adapter"
```

The other projects are aci, genericrestapi, ipfabricsync, msgraphsync, nautobot, peeringmanager, prometheus, slurpitsync and webex.
The IP Fabric project also needs the urllib3-future isolation index configured on the build worker.

The locks of `peeringmanager` and `webex` record `genericrestapi` as a `directory` source, as described in
"Dependencies between adapters" below. To install `peeringmanager` or `webex` from a commit where their locks record
this source, you need a Sync version that accepts a `directory` source inside the fetched repository. No Sync release accepts it
yet. An earlier Sync version refuses the install with the error `adapter-source-local-path`, because it refuses every
local source in a lock. The locks of the other adapters record no `directory` source, so those adapters install as
before.

## Dependencies between adapters

An adapter can use the code of another adapter of this repository by declaring it as a dependency. Peering Manager
and Webex depend on `genericrestapi` in this way, so the Generic REST code exists only in
`adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`. A fix to that file reaches both adapters.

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

## Adapter tests

The adapter suites that exercise registered installs require the Sync checkout with registered-adapter support.
The published 3.0.0a6 wheel predates those interfaces. From an adapter directory, point Python at the Sync checkout:

```bash
PYTHONPATH=/path/to/infrahub-sync uv run --locked pytest
```
