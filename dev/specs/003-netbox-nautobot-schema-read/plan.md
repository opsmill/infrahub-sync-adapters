# Implementation Plan: the NetBox and Nautobot schema read, without the write

**Branch**: `003-netbox-nautobot-schema-read` | **Date**: 2026-12-10 | **Spec**: [spec.md](./spec.md)

## Summary

`NetboxAdapter` and `NautobotAdapter` subclass `OpenApiSchemaReadMixin` of `djangorestapi` 1.0.1, set the address of
their document, and write each mapping as an endpoint path before they call the mixin. Both depend on `djangorestapi`
through a `directory` source, take the version 1.1.0, and keep a declaration with the role `source` only.

The Sync side is `feature/v3-develop` of `opsmill/infrahub-sync` at `a7a72d03e` (spec 036). This plan does not change
Sync or `djangorestapi`.

## Technical Context

**Language/Version**: Python `>=3.11,<3.14`.

**Primary Dependencies**: `infrahub-sync` `>=3.0.0a1,<4`; `pynetbox` `>=7.6,<8` and `pynautobot` `>=2.5,<3`
(unchanged); `infrahub-sync-djangorestapi` and `infrahub-sync-genericrestapi` from their directories. No new
third-party dependency.

**Testing**: from each adapter directory,
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/v3-develop-003-read uv run --locked pytest`,
`uv run --locked ruff check`, `uv run --locked ruff format --check` and `uv run --locked ty check` with the same
`PYTHONPATH`. The same commands also run with
`PYTHONPATH=/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/pr476-new-names`, a Sync after the rename of
`ConfigurationPackage` to `SyncConfiguration` (Sync PR #476): the adapters take both names from
`infrahub_sync_djangorestapi.sync_configuration`.

**Constraints**: no change to Sync; no write to NetBox; no Nautobot instance, local or public; messages never hold a
token or an address.

## Decisions

### D1. The document is fetched by the HTTP client of `djangorestapi`, not by `openapi()` of pynetbox or pynautobot

What each `openapi()` sends was read in the code of the locked versions and, for NetBox, captured against a local
NetBox 4.7.1 (`quickstart-results.md`).

| | `pynetbox.Api.openapi()` (7.8.0 and 7.9.0) | `pynautobot.Api.openapi()` (2.7.2) | `djangorestapi` HTTP client |
|---|---|---|---|
| Requests | `GET /api/` to read the `API-Version` header, then `GET /api/schema/` (NetBox 3.5 and later) or `GET /api/docs/?format=openapi` | `GET /api/` in the constructor (version check), then `GET /api/docs/?format=openapi`, which Nautobot 3.3 redirects to `/api/swagger.json` | one GET of the configured address |
| Token sent | No. `openapi()` builds its request without the token, so a wrong token is never found | Yes, `Authorization: Token <token>` | Yes, `Authorization: Token <token>` |
| Timeout | none | none | the `timeout` setting, 60 seconds by default |
| Failure | `pynetbox.RequestError`; `packaging.InvalidVersion` when `API-Version` is missing | `pynautobot.RequestError` | `requests` exceptions, which `schema_read_error` turns into the reasons of Sync |

Using `openapi()` would also mean writing again, in each adapter, the address and credential rules of
`read_destination_schema` (private functions of `djangorestapi`), or adding a hook to the mixin, which needs a new
`djangorestapi` version and a new lock and version of `peeringmanager`. The HTTP client keeps one source for these
rules (constitution Principle III) and the same error reasons as Peering Manager.

For NetBox, `openapi()` sends the token only if the caller puts an `Authorization` header on the pynetbox session
itself, which is no longer the library's own request. For Nautobot, `openapi()` would work; it was not
chosen because it has no timeout, sends one more request, and would need the code above.

The `Token` scheme works with NetBox v2 tokens (`nbt_...`) on NetBox 4.7.1: `/api/status/` answered 200 with
`Token nbt_...` and with `Bearer nbt_...`.

### D2. The declaration keeps the role `source` only

Sync refuses `destination_schema_read: true` without the role `destination` ("can be true only with the role
destination", `infrahub_sync/adapter_files/declaration.py:419`), and calls the method only through a declaration that
states it (`registered_destination_schema_read`, `infrahub_sync/runtime_schema/worker.py:286`). Declaring the role
`destination` with no write operation is accepted by the declaration, but every configuration with that destination
then gets the finding "does not support requested destination write operations", because Sync always requests
`update` (`requested_destination_write_operations`, `infrahub_sync/__init__.py:278`;
`infrahub_sync/configuration/schema_validation.py:443-455`).

Decided by the product owner on 2026-12-10: code only. The declarations keep the role `source` only, with no
`destination_schema_read` and no write operations, and Sync does not call `read_destination_schema` until a later
specification declares the role `destination` with its write operations. The method is tested directly and was run
against a local NetBox by calling the class method.

### D3. A mapping is written as the path of its endpoint in each adapter

The NetBox and Nautobot sources name an endpoint as `dcim.sites` (`resolve_endpoint` of Sync), and the OpenAPI reader
matches paths that end in `/dcim/sites/`. Each adapter writes the mapping as its client library builds the path
(`Endpoint.name.replace("_", "-")` in pynetbox and pynautobot). The rule is three lines in each adapter rather than in
`djangorestapi`, so that `djangorestapi` and `peeringmanager` keep their versions.

### D4. Test documents

- NetBox: the document of the local NetBox 4.7.1, cut by `development/trim_openapi.py` to the 18 endpoints of
  `examples/netbox_to_infrahub/config.yml`.
- Nautobot: the document of a local Nautobot 3.3.0 (`/api/swagger.json`), cut to the 26 endpoints of the
  `nautobot-v2_to_infrahub` example of Sync. It replaced the document written by hand for spec 002, after the product
  owner allowed a local Nautobot on 2026-12-10. Nautobot writes its paths without `/api`; the reader matches the end of
  a path, so this needs no change.

### D5. A decimal stays `Float`; Sync gets the kind

NetBox 4.7.1 states decimals as `type: number, format: double` (`position` and `latitude` of a device, `weight`,
`u_height` of a device type). Sync's runtime models had no type that holds them: `Number` (int) refuses 1.5, `Text`
(str) refuses 1.5 and 42.0, `List` refuses both, and the Infrahub destination has no decimal either. A plan already
carries a float (`canonical_value`, `infrahub_sync/plan/canonical.py`).

The product owner chose on 2026-12-10 to add the kind `Float` to `ATTRIBUTE_TYPE_DOMAIN` of Sync (branch
`feat/float-attribute-type`), so the reader of `djangorestapi` keeps `Float` and does not change. The NetBox tests
check both cases, chosen by whether the Sync on `PYTHONPATH` holds `Float`:

- with `Float`, Sync builds the model of a device with `position`, and the model keeps 1.5;
- without it, Sync refuses that configuration (`UnsupportedSchemaSemanticsError`).

Run on 2026-12-10 with `PYTHONPATH` set to the Sync branch `feat/float-attribute-type` at `b9aa90021`: the netbox
suite gave 110 passed and 1 skipped. The test with `Float` passed (the device model keeps `position` 1.5), and the
test of a Sync without `Float` was skipped. ty passed with the same `PYTHONPATH`. That branch still has the names from
before Sync PR #476, so the run also used the fallback of `infrahub_sync_djangorestapi.sync_configuration`.

The rules of the kind on that branch (`infrahub_sync/runtime_schema/models.py`, module docstring), which a later NetBox
destination must follow:

- a `Float` attribute cannot identify a record, because two tools can round the same decimal differently. NetBox
  `position` is not an identifier in any configuration of this specification;
- a value read as an int, a decimal string or a `Decimal` becomes a float, so 42 and 42.0 are the same value, and
  -0.0 is stored as 0.0;
- NaN and the infinities are refused when the value is loaded, because the canonical JSON of a plan cannot hold them.

## Constitution Check

| Principle | Result |
|---|---|
| I. One adapter, one project | Pass: each adapter changes in its own project. |
| II. Sync provides its libraries | Pass: no new third-party dependency; both locks committed. |
| III. Shared adapter code has one source | Pass, with D3 as a recorded exception of three lines. |
| IV. Credentials and settings are declared | Pass: no new setting; the token comes from Sync's destination token. |
| V. Tests with locked dependencies | Pass: no test reads a live system. |
| VI. Each adapter is released on its own | Pass: 1.1.0 in `pyproject.toml` and in the declaration. |

## Open points

- **Sync does not call the method yet.** A later specification declares the role `destination` with the write
  operations of NetBox and Nautobot (D2).
- **NetBox and Nautobot 1.1.0 need a Sync version that accepts `directory` sources, even as sources.** No Sync release
  accepts them yet; an earlier Sync version keeps 1.0.x. Accepted by the product owner on 2026-12-10 (spec,
  "Assumptions"; the changelog fragments `+depends-on-djangorestapi.changed.md`).
- **A decimal number needs the Sync branch `feat/float-attribute-type` (D5).** Until a Sync with `Float` is released,
  Sync refuses a configuration that maps a decimal, for every adapter built on the reader, Peering Manager included.
  The NetBox test of `position` with `Float` passed against that branch at `b9aa90021`.
- **For the later destination specification: the NetBox example is written for NetBox as a source.** Some of its
  fields are computed by transforms (`namespace_name`) and are no property of NetBox. A NetBox destination needs its
  own example.
- **How NetBox treats a wrong token on its document is unexplained.** NetBox serves the document without a token. The
  later checks answered 403 to a wrong token, and the first one answered 200 (`quickstart-results.md`). The cause was
  not found before the NetBox was removed; Nautobot did not show the same pattern. This does not change D1:
  `openapi()` of pynetbox sends no token in either case.
- **Fixed in this branch: the lock of `djangorestapi` on `main` was not the one that the release workflow writes.**
  Locked against the libraries of the Sync checkout, it changed (for example `anyio` 4.16.0 to 4.15.1), so the release
  report blocked every adapter that records it. The base branch `fix/sync-configuration-names` (`50bec80`) holds the
  lock that the release tool writes, so this branch no longer changes it.
