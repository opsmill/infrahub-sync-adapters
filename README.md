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

Peering Manager and Webex each carry a copy of the Generic REST adapter module so a worker can load them independently.
Keep their `genericrestapi.py` files in sync with `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`.

## Adapter tests

The adapter suites that exercise registered installs require the Sync checkout with registered-adapter support.
The published 3.0.0a6 wheel predates those interfaces. From an adapter directory, point Python at the Sync checkout:

```bash
PYTHONPATH=/path/to/infrahub-sync uv run --locked pytest
```
