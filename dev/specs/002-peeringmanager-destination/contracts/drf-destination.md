# Contract: the Django REST Framework destination base of `infrahub_sync_djangorestapi.adapter`

`DjangorestapiAdapter(OpenApiSchemaReadMixin, GenericrestapiAdapter)` implements the contract of spec 036
(`dev/specs/036-write-non-infrahub-destinations/contracts/destination-adapter.md` in `opsmill/infrahub-sync`).

## Members

| Member | Behavior |
|---|---|
| `read_destination_schema(package, branch)` | class method of the mixin ([openapi-reader.md](./openapi-reader.md)) |
| `destination_binding` | `DestinationBindingRecord(url=<configured url>, branch=None)` |
| `new_peer_resolver()` | a new `DjangorestapiPeerResolver` for one apply |
| `apply_planned_operation(*, operation, peers)` | the convergent write below; returns the node id as text |
| `read_planned_nodes(operations)` | `{operation_id: PlannedNodeRead}` for each create and update |
| `list_records(model_name, element)` | every page of the entry's endpoint (plan load and source read) |
| `_create_rest_client(settings)` | builds `HttpApiClient` |
| `record_to_data(record, element, model)` | the conversion of `genericrestapi`, with `""` dropped for attributes (research R18) |

## `DjangorestapiPeerResolver`

- `remember(kind, identity, node_id)`: memo keyed by kind and the canonical identity.
- `resolve(*, peer_kind, identity, referring_operation_id)`: memo first, else `find(peer_kind, identity)`; one record
  gives its id; none raises `PeerNotFoundError`; several raise `PeerAmbiguousError`. Only a success is remembered.
- `find(kind, identity) -> list[dict]`: research R9. An unknown kind raises `ValueError` (a defect, as in the
  Infrahub adapter).

## Convergent write

| Action | Requests |
|---|---|
| `create`, no node matches the identity | `POST <endpoint>/` |
| `create`, one node matches | `PATCH <endpoint>/<id>/` |
| `create`, several match | none; `PeerAmbiguousError` |
| `update` | `PATCH <endpoint>/<destination_id>/`; no id: `MissingDestinationIdError`; 404: `StaleDestinationIdError` from the HTTP error |
| `delete` | none; `SkippedDeleteOperation` |

The body holds:

- each payload attribute under the first segment of its API property; a `null` for a text property that may not be
  null is sent as `""` (research R18);
- a payload field that is a relationship and holds `null` as `null`;
- each relationship reference as the resolved peer id (`one`, `null` when it names no peer) or the list of ids
  (`many`). An id made of digits is sent as an integer.

After a successful write, the resolver remembers the node id under the operation's kind and identity. A failed
request raises the `requests` exception with its response.

A lookup sends only the filters that the list operation declares; without one, the kind's whole list is read once for
the apply with `limit=1000` and kept up to date with the apply's writes (critique E8). A failed download of the
OpenAPI document during an apply raises `DestinationSchemaReadError` before any write.

`list_records` and every read let a `requests` exception through unchanged. Every read takes `""` as `null`.
