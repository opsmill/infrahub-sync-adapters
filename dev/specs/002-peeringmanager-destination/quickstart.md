# Quickstart: check Peering Manager as a destination, and the NetBox schema read

## Offline checks (no live system)

From each adapter directory, with the Sync checkout of spec 036:

```bash
export PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations
uv run --locked pytest
uv run ruff check     # adapters whose development group holds ruff
uv run ty check       # adapters whose development group holds ty
```

| Adapter | What the tests check |
|---|---|
| `genericrestapi` | pages and retries of the client; the reader's kinds, identity and refusals; the destination base against the fake API |
| `peeringmanager` | the snapshot of the recorded 1.11.1 document is accepted by Sync; the declaration; the apply of the example; the source reads every page |
| `netbox` | the snapshot of the NetBox 4.7.6 document is accepted by Sync; the declaration keeps the role `source` |
| `nautobot` | the snapshot of the hand-written document is accepted by Sync; the declaration keeps the role `source` |
| `webex` | unchanged behavior with the new `genericrestapi` version |

## Live run (waits for the lead)

These steps write to the public Peering Manager demo and read a NetBox instance. Only the lead runs them.

Prerequisites:

- a Sync deployment from branch `036-write-non-infrahub-destinations` that loads a destination adapter outside its
  package (spec 031 T281);
- the `peeringmanager` adapter at version 1.2.0, installed from a commit of this branch. Sync must accept the
  `directory` source of its lock (spec 001, FR-008);
- a stored credential that holds a token of the Peering Manager demo (`https://demo.peering-manager.net`, as the
  Peering Manager documentation names it);
- an Infrahub source that holds autonomous systems, BGP communities, routing policies, BGP groups and internet
  exchanges.

The demo is shared and can be reset. Record its address and the time of each step in `quickstart-results.md`.

1. Create the stored credential `peering-manager-demo` with the demo token (the example's destination block names it),
   then register `examples/infrahub_to_peering-manager/config.yml` as a configuration. Expected: no error finding.
   If the Infrahub source refuses the `slug` fields that the transforms fill (critique P3), adjust the example and
   record the change.
2. `infrahub-sync configs validate <config> <version> --destination`. Expected: the job ends `done`, with the
   destination schema read.
3. `infrahub-sync plan <config>`. Expected: create and update operations, a schema fingerprint, and a destination
   binding without a branch.
4. `infrahub-sync apply <run>`, stopped after a few operations (stop the worker). Expected: the run is interrupted.
5. `infrahub-sync verify <run>`. Expected: each uncertain operation is `matches`, `differs` or `missing`.
6. `infrahub-sync runs resume <run>`. Expected: no node is created twice in Peering Manager (each create that had
   succeeded is sent again as a PATCH); the run succeeds.
7. `infrahub-sync verify <run>`. Expected: every operation `matches`.
8. Plan again without changing the source. Expected: no create and no update.

## Read-only NetBox schema read (waits for the lead)

Against a NetBox instance, with a token that can read. Nothing is written.

```python
from infrahub_sync.configuration.capabilities import destination_token
from infrahub_sync.configuration.models import parse_configuration_package
from infrahub_sync_netbox.adapter import NetboxAdapter

package = parse_configuration_package({
    "format_version": 1,
    "configuration": {
        "name": "netbox-schema-read",
        "source": {"name": "infrahub", "settings": {"url": "http://infrahub.invalid"}},
        "destination": {"name": "netbox", "settings": {"url": "<NetBox address>", "token": "<token>"}},
        "schema_mapping": [
            {"name": "DcimSite", "mapping": "dcim/sites", "identifiers": ["name"],
             "fields": [{"name": "name", "mapping": "name"}, {"name": "status", "mapping": "status.value"}]},
        ],
    },
})
snapshot = NetboxAdapter.read_destination_schema(package, None)
```

Expected: `snapshot["DcimSite"]["human_friendly_id"] == ["name__value"]`, and Sync's
`normalize_destination_schema(snapshot)` raises nothing. Do not commit the address or the token.
