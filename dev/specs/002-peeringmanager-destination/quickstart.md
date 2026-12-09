# Quickstart: check Peering Manager as a destination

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
| `genericrestapi` | the reference conversion reads a list of peer ids; the client settings are unchanged |
| `djangorestapi` | pages and retries of the client; the reader's kinds, identity and refusals, also on the NetBox and Nautobot documents; the destination base against the fake API, the empty-text rule and the error classes |
| `peeringmanager` | the snapshot of the recorded 1.11.1 document is accepted by Sync; the declaration; the apply of the example; a second plan with no change holds no operation; `verify` matches; the source reads every page |
| `webex` | unchanged behavior with the new `genericrestapi` version |

## Live run (waits for the lead)

These steps write to the public Peering Manager demo. Only the lead runs them.

Prerequisites:

- a Sync deployment from branch `036-write-non-infrahub-destinations` that loads a destination adapter outside its
  package (spec 031 T281);
- the `peeringmanager` adapter at version 1.2.0, installed from a commit of this branch. Sync must accept the
  `directory` sources of its lock, `djangorestapi` and `genericrestapi` (spec 001, FR-008);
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
7. Plan again without changing the source. Expected: no create and no update. This is the check after a successful
   resume: Sync refuses `verify` on a run that holds its write admission (`409 run-execution-conflict`), for every
   destination (decided 2026-12-09, after the live run).
