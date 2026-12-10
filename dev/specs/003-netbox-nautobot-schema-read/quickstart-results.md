# Quickstart results: the NetBox schema read against a local NetBox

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

The first check, a few minutes after NetBox started, answered 200 to every wrong token. It was not repeated with the
same result, and its cause is not known.

## Nautobot

No Nautobot instance was started, and no public Nautobot instance was read. The Nautobot tests read a document written
by hand in the shape of Nautobot 3.3 (spec 002). An attempt to generate the document of Nautobot 3.3.0 from its Python
package (`nautobot-server spectacular`) stopped because the command needs a database.
