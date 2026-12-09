# Spec 002 live run results: Peering Manager as a destination

This file records the two live runs of [quickstart.md](./quickstart.md) against the public Peering
Manager demo on 2026-12-09. The same record is in the Sync repository, in
`dev/specs/036-write-non-infrahub-destinations/quickstart-results.md` on branch
`036-write-non-infrahub-destinations`.

Result of the second run, with commit `4c731c25`: steps 1 to 5 and step 9 pass. The resume of step 6
writes 52 operations without creating any node twice, then stops because Peering Manager refuses to
create an internet exchange without a local autonomous system, which the example does not map. Steps
7 and 8 were not run. See [T031, second run](#t031-second-run-with-adapters-commit-4c731c25).

The sections up to "Changes that the example needs" record the first run, with commit `051ae4a9a`.
Result of the first run: steps 1 and 2 pass. Step 3, the plan, fails because the `peeringmanager`
adapter cannot read the `status` of a Peering Manager BGP group, which the demo returns as an object.
The run stopped there, and Sync wrote nothing to the demo. Commit `4c731c25` fixed that bug, and the
run was done again.

## What the run used

- Peering Manager: the public demo, `https://demo.peering-manager.net`, version 1.11.1. The demo is
  shared with other people. The product owner approved writing to it.
- Adapter: `peeringmanager` 1.2.0 from this repository, commit
  `051ae4a9a74a3583d3d6b10778564179fcafa645`, directory `adapters/peeringmanager`. It was installed
  through a Sync adapter source that holds a GitHub token, because the repository is private. The
  stored source has the SHA-256 `7902f8c77968bdd42d0f725b8c5a4607eb2e9d6e538ff57ce89463b6b1589a9d`.
  `adapters install --check` and the install accepted the `directory` sources of the lock for
  `djangorestapi` and `genericrestapi`. No other adapter was installed.
- Sync: branch `036-write-non-infrahub-destinations`, head `db089ba7a`, in the development stack of
  that branch (`uv run invoke dev.infrahub`, Compose project `sync-pm-live`). The Sync API reports
  `server_version` 3.0.0a7. The stack's Infrahub reports version 1.11.9 (`/api/info`).
- Infrahub schema: every file of `frontend/vendor/infrahub/models/base/` of the Sync repository, then
  `frontend/vendor/infrahub/models/examples/extension_peering_manager.yml`. Every field that the
  example maps exists in the loaded schema, except `slug` on `InfraBGPPeerGroup` and `InfraIXP`, which
  the example's transforms fill.
- Infrahub data, created at 2026-12-09T12:59:13Z, every name with the prefix `sync-live-test-`:
  - 45 `InfraAutonomousSystem`, ASNs 65100 to 65144;
  - 4 `InfraBGPCommunity`;
  - 3 `InfraBGPRoutingPolicy`, each with one community;
  - 3 `InfraBGPPeerGroup`, each with import and export policies and one community;
  - 2 `InfraIXP`, each with import and export policies and one community.
- Stored credential `peering-manager-demo`, created at 2026-12-09T13:00:24Z with a write-enabled
  token of the demo.

## Demo records before the run

Counted at 2026-12-09T12:54:46Z, over every record of each endpoint. A test record is one whose ASN
is between 65100 and 65149, or whose name or slug starts with `sync-live-test-`.

- `peering/autonomous-systems`: 10 records, 0 test records. The demo's only private-range ASNs are
  64800 and 65404, outside the test range.
- `bgp/communities`: 5 records, 0 test records.
- `bgp/routing-policies`: 3 records, 0 test records.
- `peering/bgp-groups`: 2 records, 0 test records.
- `peering/internet-exchanges`: 1 record, 0 test records.

At 2026-12-09T12:59:35Z, the id, identifier and `last_updated` of each of these 21 records were saved
to compare after the run. Then two test records were created directly on the demo, with a
description that differs from the source, so that the plan would hold updates as well as creates:

- the autonomous system 65100, `sync-live-test-as-65100` (Peering Manager id 11);
- the community with the slug `sync-live-test-comm-1` (Peering Manager id 6).

## Step 1: register the configuration (pass, after a setup change)

- 2026-12-09T13:00:30Z: `infrahub-sync configs register examples/infrahub_to_peering-manager/config.yml`
  with the unmodified example. Result: `400 configs-request`, with `reason: null`.
- `infrahub-sync configs check` on the same file names the cause: `422 configs-validation`, reason
  `v2_configuration`. The example is a v2 `config.yml`, and Sync 3 registers only a configuration
  package (`format_version: 1` with a `configuration:` block). The example has no package file.
- 2026-12-09T13:01:40Z, setup change: `infrahub-sync configs convert <example> --output
  <scratch>/package.yml --source-url http://infrahub-server:8000 --yes`. The package was written to a
  scratch directory; the example in this repository is not changed. The converter changed three
  things and left `schema_mapping` as it was:
  - it put the configuration in a package;
  - it set the source `url` to `http://infrahub-server:8000`, the address of Infrahub inside the
    stack, instead of `http://localhost:8000`, which the worker container cannot reach;
  - it added `credential: infrahub-token` to the source block.
- `configs check` on the package: 0 findings.
- 2026-12-09T13:01:49Z: `infrahub-sync configs register <scratch>/package.yml`. Result: configuration
  `20261209T1301-f9909fa5`, version 1, no finding.
- The `slug` fields (critique P3) were not changed: registration, validation and the source read of
  step 3 accepted them.

## Step 2: validate with the destination (pass)

- 2026-12-09T13:01:54Z: `infrahub-sync configs validate to-peering-manager 1 --destination`.
- Result after 10 seconds: destination schema fingerprint
  `bfb4fa32ac47097ae29a664f1355ea95036f6cb10bc83c5c9c243af8b8cd245a`, 0 findings. The check record
  `chk-ecd45d720ca044338334beb9b8693db7` has `state: done`. The worker loaded `peeringmanager` 1.2.0
  with the role `destination`.

## Step 3: plan (fail, adapter bug)

- 2026-12-09T13:02:23Z: `infrahub-sync plan --config to-peering-manager --version 1`. Run
  `20261209T1302-17299e20` ends at 13:02:34Z with `phase: plan-failed`, `plan failed: SideLoadError`,
  `failure type: internal_error (destination peeringmanager)`.
- The source read succeeded (45 autonomous systems, 4 communities, 3 routing policies, 3 BGP groups,
  2 internet exchanges). The destination read failed. The worker log holds the cause:

  ```text
  SideLoadError: An error occurred while loading PeeringManager "PeeringmanagerAdapter":
  1 validation error for InfraBGPPeerGroup
  status
    Input should be a valid string [type=string_type,
    input_value={'value': 'enabled', 'label': 'Enabled'}, input_type=dict]
  ```

- Cause: Peering Manager 1.11.1 returns the `status` of a BGP group and of an internet exchange as an
  object, `{"value": "enabled", "label": "Enabled"}`, checked on the demo for both endpoints. A write
  takes the plain value, `"enabled"`. The adapter puts the object unchanged into the `status` field,
  which is a string, so it cannot read any BGP group of the destination. Internet exchanges would fail
  the same way.
- Code: the destination load stores each mapped value as `get_value(record, field.mapping)` returns
  it (`adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py`, lines 185 to 188). The read
  that `verify` uses, `read_value` in `adapters/djangorestapi/infrahub_sync_djangorestapi/adapter.py`
  (lines 93 to 96), also returns the object. The older reference mapping in the Sync repository,
  `examples/infrahub_to_peering-manager/config.yml`, maps the status to `status.value`; this example
  maps it to `status`. Whether the fix belongs in the adapter or in the example mapping is not
  decided; `status.value` was not tried.
- Why the offline tests pass: the fake API in
  `adapters/djangorestapi/infrahub_sync_djangorestapi/testing.py` returns the body that the test
  wrote, `"status": "enabled"`, so no test reads the object form that Peering Manager returns.
- On the demo, the `type` of communities and routing policies and the `address_family` of routing
  policies are plain values.
- Sync wrote nothing to the demo.

## Steps not run

Steps 4 to 8 need a plan. Step 9 needs only the registered configuration version, but was not run
either, because the rules of the run require a stop at the first failure.

- Step 4: apply, with the worker stopped partway.
- Step 5: verify the uncertain operations.
- Step 6: resume, and check that no node is created twice.
- Step 7: verify every operation.
- Step 8: plan again with no source change.
- Step 9: create a schedule with the write target `branch-review`.

## Demo records after the run

Counted at 2026-12-09T13:03Z, with the same rule as before the run:

- `peering/autonomous-systems`: 11 records, 1 test record (the autonomous system 65100 created before
  the plan).
- `bgp/communities`: 6 records, 1 test record (`sync-live-test-comm-1`, created before the plan).
- `bgp/routing-policies`: 3 records, 0 test records.
- `peering/bgp-groups`: 2 records, 0 test records.
- `peering/internet-exchanges`: 1 record, 0 test records.

The 21 records that were on the demo before the run are unchanged: same ids, identifiers and
`last_updated`. The two test records created before the plan stay on the demo; the adapter writes no
deletes, and the run did not remove them.

## Changes that the example needs

- The example is a v2 `config.yml`, which Sync 3 does not register. A run needs the package that
  `infrahub-sync configs convert` writes, or a `package.yml` beside the example.
- Its source `url`, `http://localhost:8000`, does not reach Infrahub from a Sync worker container. In
  the development stack the address is `http://infrahub-server:8000`.

## T031, second run with adapters commit 4c731c25

Adapters commit `4c731c25da3ff95551de51d0ca958dae0a19f8f9` on branch `002-peeringmanager-destination`
fixes the bug of the first run: `djangorestapi` reads a choice that the API answers as
`{value, label}` as its value, in the plan's destination read and in `verify`. The adapter versions
did not change (`djangorestapi` 1.0.0, `peeringmanager` 1.2.0); neither was released. The example is
the same as in the first run.

Result: steps 1 to 5 and step 9 pass. Step 6 stops: the resume writes 52 operations without creating
any node twice, then Peering Manager refuses to create an internet exchange because it has no local
autonomous system, which the example does not map. Steps 7 and 8 were not run.

### Setup of the second run

- 2026-12-09T13:10:13Z: `uv run invoke dev.destroy` on the `sync-pm-live` stack, which this run
  started. The stack held `peeringmanager` 1.2.0 from commit `051ae4a9a`, and Sync refuses the same
  name and version with another checksum (`adapter-version-exists`). Sync removes only a version
  that is not active, so it has no way to replace the active 1.2.0; a new stack was the clean way.
- 2026-12-09T13:10:34Z to 13:11:22Z: `uv run invoke dev.infrahub`, with the same project name and the
  same image `infrahub-sync:036-pm-live`.
- 2026-12-09T13:11:34Z to 13:12:08Z: the same Infrahub schema files and the same 57 test nodes as in
  the first run.
- 2026-12-09T13:12:09Z: the adapter source `opsmill-adapters` (with a GitHub token), the stored
  credential `peering-manager-demo`, and `adapters install --source opsmill-adapters --ref
  4c731c25da3ff95551de51d0ca958dae0a19f8f9 --directory adapters/peeringmanager`. Stored source
  SHA-256 `972f976a5aa0d8c2e971a8cb747f007f2f5680f60268e2018c225af788d73bbd`, ready on 1 worker.

### Demo records before the second run

Counted at 2026-12-09T13:12:17Z with the same rule as in the first run:

- `peering/autonomous-systems`: 11 records, 1 test record (the autonomous system 65100, id 11);
- `bgp/communities`: 6 records, 1 test record (`sync-live-test-comm-1`, id 6);
- `bgp/routing-policies`: 3 records, 0 test records;
- `peering/bgp-groups`: 2 records, 0 test records;
- `peering/internet-exchanges`: 1 record, 0 test records.

Both test records still had the description "Pre-existing on the demo before the run". The 21 other
records were unchanged since the first baseline.

### Step 1: register the configuration (pass, after the same setup change)

- 2026-12-09T13:12:27Z: `configs register` with the unmodified example: `400 configs-request`, no
  reason. `configs check`: `422`, reason `v2_configuration`.
- 2026-12-09T13:12:28Z: `configs convert` with `--source-url http://infrahub-server:8000`, as in the
  first run. The package is the same: package checksum
  `1c90e058252912390127d0cf265237192cf9bd8d08784c841cb6807848d06d9d`, 0 findings.
- `configs register`: configuration `20261209T1312-f5f41708`, version 1, no finding.

### Step 2: validate with the destination (pass)

- 2026-12-09T13:12:33Z to 13:12:47Z: `configs validate to-peering-manager 1 --destination`.
  Fingerprint `bfb4fa32ac47097ae29a664f1355ea95036f6cb10bc83c5c9c243af8b8cd245a`, 0 findings. Check
  `chk-ef654250639e4f49834951b82bf22433`: `state: done`, no failure.

### Step 3: plan (pass)

- 2026-12-09T13:12:52Z to 13:12:58Z: `plan --config to-peering-manager --version 1`. Run
  `20261209T1312-060c21b7`.
- The destination read succeeded: 23 nodes (11 autonomous systems, 6 communities, 2 BGP groups,
  3 routing policies, 1 internet exchange). The source read: 57 nodes.
- Plan checksum `1bbaaabf37b41ed411b6ddfa5b7a40f307666b88b254368940c1abba3ff9f8af`, schema
  fingerprint `bfb4fa32…`, `destination_branch: <none>`, 0 left out, 0 problems.
- 78 operations: 55 creates, 2 updates, 21 deletes.
  - Creates: 44 autonomous systems, 3 communities, 3 routing policies, 3 BGP groups, 2 internet
    exchanges.
  - Updates: the autonomous system 65100 (destination id 11) and the community
    `sync-live-test-comm-1` (destination id 6).
  - Deletes: the 21 demo records that are not in the source. The plan prints "21 delete
    operation(s) are recorded and NONE will be executed by apply".
- Every create and update targets a test identifier (checked on the saved plan, `runs plan --json`).

### Step 4: apply, with the worker stopped partway (pass)

- 2026-12-09T13:13:53Z: `apply 20261209T1312-060c21b7 --expected-checksum 1bbaaabf… --no-wait`.
- A script polled the demo and ran `docker kill sync-pm-live-sync-worker-1` at 13:14:03.372Z, when
  the count of test autonomous systems reached 11 (10 created by the apply). One more create landed
  before the worker stopped.
- Demo records at 13:14:21Z: 12 test autonomous systems (ids 11 to 22) and 2 test communities (ids 6
  and 7), no other test record, no duplicate. The update of community id 6 had landed; the update of
  the autonomous system 65100 had not.
- By 13:14:41Z, with the worker still stopped, `runs show` reports `phase: interrupted`,
  `outcome: ambiguous`, `reconciliation_required: true`, `progress: 0/78 operations committed (no
  position saved)`, `resumable: yes (verify required)`, and every operation uncertain.
- 13:14:53Z: `docker start sync-pm-live-sync-worker-1`, healthy at 13:14:59Z. 20 seconds later the
  run was still interrupted and the demo counts had not changed: the restart does not resume the run.

### Step 5: verify (pass)

- 2026-12-09T13:15:26Z to 13:15:33Z: `verify 20261209T1312-060c21b7`. The 9 checks pass. One line for
  each of the 57 creates and updates:
  - autonomous systems: 11 creates `matches`, 33 creates `missing`, 1 update `differs`;
  - communities: 1 create `matches`, 2 creates `missing`, 1 update `matches`;
  - routing policies: 3 creates `missing`;
  - BGP groups: 3 creates `missing`;
  - internet exchanges: 2 creates `missing`.
- These states agree with the demo records counted at 13:14:21Z.

### Step 6: resume (fail: Peering Manager refuses an internet exchange)

- 2026-12-09T13:15:40Z to 13:15:58Z: `runs resume 20261209T1312-060c21b7 --expected-checksum
  1bbaaabf…`. The resume starts from the first operation and writes 52 operations, then fails:
  `failure type: destination_rejected_write (destination peeringmanager)`, `cause: The destination
  (peeringmanager) rejected a write to InfraIXP (HTTP 400)`, failed operation `op_a2bdf232c0a6f831`,
  create `sync-live-test-ixp-2`. `runs show`: `phase: resume-interrupted`, `outcome: ambiguous`,
  `progress: 68/78 operations committed`, BGP groups not reached.
- Cause: the run record and the worker log do not hold Peering Manager's answer. The same create body,
  sent directly to the demo, gets `400 {"local_autonomous_system":["This field is required."]}`.
  - The recorded OpenAPI document of Peering Manager 1.11.1 lists `local_autonomous_system` on
    `WritableInternetExchangeRequest` as nullable and not required (required: `name`, `slug`), so the
    destination schema read and the validation of step 2 cannot report it.
  - The example maps no local autonomous system for `InfraIXP`. The Infrahub schema has an optional
    `local_as` relationship from `InfraIXP` to `InfraAutonomousSystem`.
  - Not decided: whether the example maps `local_as` (and the source data fills it), or the adapter
    treats the property as required.
- What the resume shows before the failure:
  - No node was created twice. The 12 autonomous systems and the community that existed at
    13:14:21Z keep their ids and identifiers. The resume created only new ids: autonomous systems 23
    to 55, communities 8 and 9, routing policies 4 to 6. The demo holds each test ASN 65100 to 65144
    once, and no endpoint has two test records with the same ASN or slug.
  - The resume counts the 12 creates that already matched among the 52 operations it wrote, and gave
    them no new id. The run log does not record HTTP methods, so that they were sent as PATCH is not
    shown directly. Whether Peering Manager refuses a second autonomous system with the same ASN was
    not checked.
  - The update of the autonomous system 65100 landed: its description is now "Sync live test AS
    65100".
- The run stopped here, as the rules of the run require.

### Steps 7 and 8: not run

Step 7 (verify every operation) and step 8 (plan again with no source change) need a resume that
succeeds.

### Step 9: schedule with branch review (pass)

- 2026-12-09T13:17:00Z: `schedules create --name sync-live-test-branch-review --config
  to-peering-manager --version 1 --cron "0 0 1 1 *"`, with no write target option, so each run would
  write to a new branch for review. Result: `422 destination-has-no-branches`. No schedule was
  created. The yearly cron was chosen so that an accepted schedule would not start a run soon.

### Demo records after the second run

Counted at 2026-12-09T13:17:06Z:

- `peering/autonomous-systems`: 55 records, 45 test records, no duplicate;
- `bgp/communities`: 9 records, 4 test records, no duplicate;
- `bgp/routing-policies`: 6 records, 3 test records, no duplicate;
- `peering/bgp-groups`: 2 records, 0 test records;
- `peering/internet-exchanges`: 1 record, 0 test records.

The 21 records that were on the demo before the first run are unchanged: same ids, identifiers and
`last_updated`. The 52 test records stay on the demo: the adapter writes no deletes, and the 21
recorded deletes were not executed.

### Sync observations seen again

The two Sync observations of the first run were seen again and are handled separately by the lead:
`configs register` refuses a v2 file with no reason, and the cause of a failed destination read is
only in the worker log. In this run, Peering Manager's answer to the refused create is in neither the
run record nor the worker log.
