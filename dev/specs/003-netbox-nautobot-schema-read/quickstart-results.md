# Quickstart results: the NetBox and Nautobot schema read against local instances

# NetBox

Run on 2026-12-10 between 12:10 and 12:30 (+01:00). Every request was a GET. Nothing was written to NetBox.

## The NetBox that was read

- Started with the development tooling of Sync (`invoke netbox.start`, worktree of `feature/v3-develop` at
  `a7a72d03e`), with `development/netbox/netbox.local.env` setting `COMPOSE_PROJECT_NAME=infrahub-sync-netbox-003-read`
  and `NETBOX_PORT=8093`. No dataset was loaded: NetBox was empty, which does not change its OpenAPI document.
- Image `netboxcommunity/netbox:v4.7-5.1.1`. `/api/status/` answered `netbox-version: 4.7.1`; the document states
  `info.version: 4.7.1-Docker-5.1.1 (4.7)`.
- Token: the v2 token that the tooling creates (`nbt_<key>.<secret>`), given to the read through Sync's
  `destination_token`, as a stored credential gives it.
- Removed at the end with `invoke netbox.destroy` (containers and volumes), and `netbox.local.env` deleted.

## Result of `NetboxAdapter.read_destination_schema(package, None)`

| Configuration | Kinds read | Sync builds the runtime models |
|---|---|---|
| `examples/netbox_to_infrahub/config.yml` with NetBox as the destination | 21: BuiltinTag, DcimCircuit, DcimDevice, DcimDeviceType, DcimPlatform, InterfaceLag, InterfacePhysical, InterfaceVirtual, IpamAggregate, IpamIPAddress, IpamNamespace, IpamPrefix, IpamRouteTarget, IpamVLAN, IpamVLANGroup, IpamVRF, LocationRack, LocationSite, OrganizationManufacturer, OrganizationProvider, OrganizationRIR | not tried: the example is written for NetBox as a source (`plan.md`, "Open points") |
| The destination configuration of `tests/test_netbox_destination_schema.py` | 7: BuiltinTag, DcimDeviceType, IpamPrefix, IpamVRF, LocationRack, LocationSite, OrganizationManufacturer | yes, the same 7 |

Every mapping entry of the example gave its kind: its 22 entries hold 21 distinct names (`DcimDevice` is listed
twice). `LocationSite` was read with `human_friendly_id: ["name__value"]`, `status` as a `Dropdown` with the choices
`active`, `decommissioning`, `planned`, `retired` and `staging`, and `tags` as a relationship of cardinality `many`.

## Refusals

| Case | Result |
|---|---|
| A wrong token (`nbt_<key>.<wrong secret>`) | `DestinationSchemaReadError`, reason `forbidden` (NetBox answered 403) |
| Nothing listens at the address (port 8099) | `DestinationSchemaReadError`, reason `unreachable` (`ConnectionError`) |

No message held the token or the address.

## What `pynetbox.Api.openapi()` sends (pynetbox 7.8.0)

Requests captured with a response hook of the pynetbox session:

1. `GET /api/` with no `Authorization` header. NetBox answered 403 and the header `API-Version: 4.7`, which pynetbox
   reads to choose the address of the document.
2. `GET /api/schema/` with no `Authorization` header. NetBox answered 200 with the document.

The token given to `pynetbox.api(url, token=...)` was not sent, whether it was right, wrong or absent: `openapi()`
builds its request without the token (`pynetbox/core/api.py`, `Api.openapi`). pynetbox 7.9.0, which the lock gives on
Python 3.12 and later, has the same code.

## NetBox answers to the document without a token

`GET /api/schema/?format=json` answers 200 without an `Authorization` header: the document is public. With a wrong
token, the later checks answered 403, whatever the token scheme (`Token` or `Bearer`).

The first check, a few minutes after NetBox started, answered 200 to every wrong token. The later checks did not repeat
it. This is unexplained: the cause was not found before the NetBox was removed. The Nautobot run below did not show the
same pattern.

# Nautobot

Run on 2026-12-10 between 12:40 and 12:50 (+01:00), after the product owner allowed a local Nautobot. Every request was
a GET. Nothing was written to Nautobot, and no public Nautobot was read.

## The Nautobot that was read

- A disposable Compose project `nautobot-003-read`, outside both repositories: `networktocode/nautobot:3.3.0-py3.12`,
  `postgres:16-alpine` and `redis:7-alpine`, with the port bound to `127.0.0.1:8094`. The image created the superuser
  and its token from environment variables with placeholder values. No dataset was loaded.
- `/api/status/` answered `nautobot-version: 3.3.0` and `API-Version: 3.3`; the document states
  `info.version: 3.3.0 (3.3)`.
- Removed at the end with `docker compose down --volumes` (containers, volume and network), together with the Compose
  file, the downloaded document and the pulled Nautobot image.

## The document

- `GET /api/swagger.json` answered 18 305 885 bytes, 485 paths. It is the fixture
  `adapters/nautobot/tests/fixtures/nautobot-3.3.0-openapi.json`, cut to the 26 endpoints of the
  `nautobot-v2_to_infrahub` example of Sync (26 paths, 156 components). It replaces the document written by hand.
- Nautobot writes its paths without `/api`, and states `servers: [{"url": "/api"}]`. The document written by hand had
  `/api` in its paths. The reader matches the end of each path, so it finds both.
- Nautobot 3.3 states `latitude` of a location as a string with `format: decimal`, which the reader reads as `Text`.

## The token requirement and the redirect

| Request | Answer (two rounds, same result) |
|---|---|
| `GET /api/swagger.json` without a token | 403 |
| with the right token | 200 |
| with a wrong token | 403 |
| `GET /api/docs/?format=openapi`, redirect not followed | 301, `Location: /api/swagger.json` |

`pynautobot.Api.openapi()` (pynautobot 2.7.2) sent `GET /api/docs/?format=openapi` (301) and then
`GET /api/swagger.json` (200), both with the token. With a wrong token it raised `pynautobot.core.query.RequestError`
(403).

## Result of `NautobotAdapter.read_destination_schema(package, None)`

| Configuration | Result |
|---|---|
| The destination configuration of `tests/test_nautobot_destination_schema.py` | 6 kinds: BuiltinStatus, BuiltinTag, ChoiceDeviceType, ChoiceLocationType, LocationGeneric, OrganizationManufacturer. Sync built the same 6 runtime models. |
| One mapping entry for each endpoint of the example (26, and the BGP app's `plugins.bgp.autonomous-systems`) | 26 kinds. `plugins.bgp.autonomous-systems` gave none: the BGP app is not installed in the image. |
| A wrong token, twice | `DestinationSchemaReadError`, reason `forbidden`, both times |
| Nothing listens at the address (port 8099) | `DestinationSchemaReadError`, reason `unreachable` |
