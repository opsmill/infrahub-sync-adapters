"""The Django REST Framework adapter base: a source and a destination for a tool such as Peering Manager.

It subclasses the Generic REST adapter (`infrahub_sync_genericrestapi.adapter`), as Peering Manager subclasses this
adapter.

Sync applies a saved plan through a destination adapter that offers the members of its contract (spec 036 of Sync,
`contracts/destination-adapter.md`):

- the class method `read_destination_schema(package, branch)`, from `OpenApiSchemaReadMixin`;
- `destination_binding`, the address that the plan records, without a branch;
- `new_peer_resolver()`, which returns an object of Sync's `PeerResolver` Protocol;
- `apply_planned_operation(*, operation, peers)`, which writes one planned create or update and returns the node id;
- `read_planned_nodes(operations)`, the `DestinationNodeReader` that `verify` uses.

A mapping entry of the configuration names the kind (`name`), the endpoint (`mapping`), the identity
(`identifiers`) and the API property of each field (`fields[].mapping`). The plan names kinds and fields by the
entry's names, so this module translates them to the endpoint and the API properties.

Writes are convergent, as Sync requires: a create first looks its node up by identity and updates it when it exists,
so the create that a resume sends again does not make a second node.

These tools answer an empty text property as `""`, where a source such as Infrahub holds `null`. Every read of this
module, the load before a plan and the node read of `verify` included, takes `""` as `null`. A write of `null` to a
text property that the tool does not let be null sends `""`, as the OpenAPI document of the tool says. So a second plan
with no source change holds no operation, and `verify` finds what the apply wrote.

The names of Sync's saved-plan contract (`infrahub_sync.plan`, spec 036 of Sync) are imported inside the methods that
use them, so that the adapter still loads as a source on a Sync version without that contract.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol

import requests
from infrahub_sync_genericrestapi.adapter import GenericrestapiAdapter, GenericrestapiModel

from .http_client import HttpApiClient
from .openapi import OpenApiSchemaReadMixin, empty_value, list_query_parameters, property_path, schema_read_error

if TYPE_CHECKING:
    from infrahub_sync import SchemaMappingField, SchemaMappingModel
    from infrahub_sync.plan.destination_check import DestinationNode, PlannedNodeRead
    from infrahub_sync.plan.models import DestinationBindingRecord, PlannedOperation, RelationshipReference


class PeerResolver(Protocol):
    """The peer resolver that an apply gives the adapter: the shape of Sync's `infrahub_sync.plan.peer_resolver.PeerResolver`.

    Declared here, with the same two members, so that the type check does not need a Sync version that holds spec 036.
    """

    def remember(self, kind: str, identity: Mapping[str, Any], node_id: str) -> None:
        """Remember the node id of a completed write."""

    def resolve(self, *, peer_kind: str, identity: Mapping[str, Any], referring_operation_id: str) -> str:
        """Resolve one peer identity to one node id."""


RESERVED_QUERY_PARAMETERS = frozenset({"limit", "offset", "ordering", "format", "fields", "exclude", "brief", "q"})
"""Query parameters that Django REST Framework and the tools give another meaning than a filter on a field."""
NOT_FOUND = 404
LIST_PAGE_SIZE = 1000
"""The page size that a whole-list read asks for with `limit`."""
BAD_REQUEST = 400


def api_id(node_id: str) -> int | str:
    """The id as the API takes it: an integer when it is made of digits (Peering Manager), else text (Nautobot)."""
    return int(node_id) if node_id.isdigit() else node_id


def node_id_of(value: Any) -> str | None:  # noqa: ANN401 - a JSON value
    """The id of a peer as the API answers it: a nested object with `id`, or the id itself."""
    if isinstance(value, Mapping):
        value = value.get("id")
    if value is None or isinstance(value, bool):
        return None
    return str(value)


def value_at(record: Mapping[str, Any], path: Sequence[str]) -> Any:  # noqa: ANN401 - a JSON value
    """The value of `record` at an API property path, or `None` when a segment is missing."""
    current: Any = record
    for segment in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(segment)
    return current


def choice_value(value: Any) -> Any:  # noqa: ANN401 - a JSON value
    """The value of a choice as the API reads it, `{"value": ..., "label": ...}`, or `value` unchanged.

    Django REST Framework tools such as Peering Manager and NetBox read a choice property (for example `status`) as an
    object with its `value` and its `label`, and take only the value on a write.
    """
    if isinstance(value, Mapping) and "value" in value and set(value) <= {"value", "label"}:
        return value["value"]
    return value


def read_value(record: Mapping[str, Any], path: Sequence[str]) -> Any:  # noqa: ANN401 - a JSON value
    """The value of `record` at an API property path, with a choice read as its value and the empty text as `None`."""
    value = choice_value(value_at(record, path))
    return None if value == "" else value  # noqa: PLC1901 - only the empty text, never 0 or False


def peer_ids_at(record: Mapping[str, Any], prop: str) -> frozenset[str]:
    """The ids of the peers that a relationship property of `record` holds."""
    value = record.get(prop)
    items = value if isinstance(value, list) else [value]
    return frozenset(node_id for node_id in (node_id_of(item) for item in items) if node_id is not None)


def _is_peer_reference(value: Any) -> bool:  # noqa: ANN401 - an identity value
    """Whether an identity value names a peer, as Sync records it: `{"peer_kind": ..., "identity": ...}`."""
    return isinstance(value, Mapping) and isinstance(value.get("peer_kind"), str) and "identity" in value


class DjangorestapiPeerResolver:
    """Resolve a plan's peer identities to node ids of a Django REST Framework tool, for one apply.

    It satisfies Sync's `PeerResolver` Protocol (`infrahub_sync/plan/peer_resolver.py`). A memo keyed by the kind
    and the canonical identity holds every resolved peer and every completed write. Only a success is remembered,
    so a later operation that refers to a peer that was not found looks it up again.
    """

    def __init__(self, adapter: DjangorestapiAdapter) -> None:
        self._adapter = adapter
        self._memo: dict[tuple[str, bytes], str] = {}
        # The whole list of each kind that has no exact filter for the identity, read once for the apply.
        self._lists: dict[str, list[dict[str, Any]]] = {}

    @staticmethod
    def _key(kind: str, identity: Mapping[str, Any]) -> tuple[str, bytes]:
        from infrahub_sync.plan.canonical import canonical_json_bytes
        from infrahub_sync.plan.identity import canonical_identity

        return (kind, canonical_json_bytes(canonical_identity(identity, kind=kind)))

    def remember(self, kind: str, identity: Mapping[str, Any], node_id: str) -> None:
        """Remember the node id of a completed write of `kind` with `identity`."""
        self._memo[self._key(kind, identity)] = node_id

    def resolve(self, *, peer_kind: str, identity: Mapping[str, Any], referring_operation_id: str) -> str:
        """Resolve one peer identity to one node id.

        Raises:
            PeerNotFoundError: the identity matches no node.
            PeerAmbiguousError: it matches more than one.
        """
        from infrahub_sync.plan.canonical import canonical_json_bytes
        from infrahub_sync.plan.errors import PeerAmbiguousError, PeerNotFoundError
        from infrahub_sync.plan.identity import canonical_identity

        key = self._key(peer_kind, identity)
        remembered = self._memo.get(key)
        if remembered is not None:
            return remembered
        records = self.find(peer_kind, identity, referring_operation_id=referring_operation_id)
        readable = canonical_json_bytes(canonical_identity(identity, kind=peer_kind)).decode("utf-8")
        if not records:
            msg = (
                f"No node of kind {peer_kind!r} at the destination matches the peer identity {readable}, "
                f"referenced by operation {referring_operation_id!r}."
            )
            raise PeerNotFoundError(msg, peer_kind=peer_kind)
        if len(records) > 1:
            msg = (
                f"{len(records)} nodes of kind {peer_kind!r} at the destination match the peer identity {readable}, "
                f"referenced by operation {referring_operation_id!r}, so the peer is ambiguous."
            )
            raise PeerAmbiguousError(msg, peer_kind=peer_kind)
        node_id = node_id_of(records[0])
        if node_id is None:
            msg = f"The destination answered a {peer_kind!r} node without an id."
            raise ValueError(msg)
        self._memo[key] = node_id
        return node_id

    def find(self, kind: str, identity: Mapping[str, Any], *, referring_operation_id: str) -> list[dict[str, Any]]:
        """Return every record of `kind` whose values equal every component of `identity`.

        The GET is filtered on each direct value of a one-segment property, as an exact filter of the tool would
        take it. A tool ignores a filter that it does not know and answers the whole list, so each record is
        compared with every component before it is kept. A component that names a peer is resolved first and
        compared with the id of the record's peer; a peer that does not exist means that no record matches.

        Raises:
            PeerNotFoundError: the identity has no component to compare, so no lookup can be made safely.
            ValueError: the configuration maps no kind `kind`, a defect.
        """
        from infrahub_sync.plan.errors import PeerNotFoundError

        entry = self._adapter.mapping_entry(kind)
        fields = {field.name: field for field in entry.fields or ()}
        params: dict[str, Any] = {}
        checks: list[tuple[list[str], Any, bool]] = []
        for name, value in identity.items():
            field = fields.get(name)
            path = property_path(field) if field is not None else [name]
            if _is_peer_reference(value):
                try:
                    peer_id = self.resolve(
                        peer_kind=value["peer_kind"],
                        identity=value["identity"],
                        referring_operation_id=referring_operation_id,
                    )
                except PeerNotFoundError:
                    return []
                checks.append((path[:1], peer_id, True))
                continue
            checks.append((path, value, False))
            if len(path) == 1 and path[0] not in RESERVED_QUERY_PARAMETERS and isinstance(value, (str, int)):
                params[path[0]] = str(value).lower() if isinstance(value, bool) else value
        if not checks:
            msg = (
                f"The identity of kind {kind!r}, referenced by operation {referring_operation_id!r}, has no "
                "component, so a lookup would bind any node."
            )
            raise PeerNotFoundError(
                msg,
                next_action=(
                    f"Whether a {kind!r} node exists at the destination was never established, so do not create one. "
                    "Add an identifier to that kind's `identifiers` in the schema mapping, then run `plan` again."
                ),
                peer_kind=kind,
            )
        accepted = self._adapter.query_parameters(entry)
        params = {name: value for name, value in params.items() if name in accepted}
        endpoint = self._adapter.endpoint_of(entry)
        records: list[dict[str, Any]] | None = None
        if params:
            try:
                records = self._adapter.client.list_all(endpoint, params=params)
            except requests.HTTPError as exc:
                # A tool that refuses a filter value (400) is asked for the whole list; the comparison decides.
                if exc.response is None or exc.response.status_code != BAD_REQUEST:
                    raise
        if records is None:
            records = self._whole_list(kind, endpoint)
        return [record for record in records if all(_matches(record, check) for check in checks)]

    def _whole_list(self, kind: str, endpoint: str) -> list[dict[str, Any]]:
        """Every record of `kind`, read once for the apply in pages of `LIST_PAGE_SIZE` (critique E8)."""
        cached = self._lists.get(kind)
        if cached is None:
            cached = self._adapter.client.list_all(endpoint, params={"limit": LIST_PAGE_SIZE})
            self._lists[kind] = cached
        return cached

    def record_written(self, kind: str, record: Mapping[str, Any]) -> None:
        """Keep the whole list of `kind`, when it was read, in step with a node that the apply just wrote."""
        cached = self._lists.get(kind)
        node_id = node_id_of(record)
        if cached is None or node_id is None:
            return
        cached[:] = [item for item in cached if node_id_of(item) != node_id]
        cached.append(dict(record))


def _matches(record: Mapping[str, Any], check: tuple[list[str], Any, bool]) -> bool:
    from infrahub_sync.plan.destination_check import comparable_value

    path, expected, is_peer = check
    if is_peer:
        return expected in peer_ids_at(record, path[0])
    return comparable_value(read_value(record, path)) == comparable_value(expected)


class DjangorestapiAdapter(OpenApiSchemaReadMixin, GenericrestapiAdapter):
    """A source and destination adapter of a Django REST Framework tool, through its REST API and OpenAPI document."""

    client: HttpApiClient  # the base class declares the client of Sync; this subclass builds `HttpApiClient`
    _destination_address: str = ""
    _schema_document: Any = None
    _document_unavailable: bool = False

    def _create_rest_client(self, settings: dict) -> HttpApiClient:  # ty: ignore[invalid-method-override]
        """Build the client that writes and reads every page, and keep the address for the binding."""
        resolved = self._client_settings(settings)
        self._destination_address = resolved.pop("address")
        return HttpApiClient(**resolved)

    @property
    def destination_binding(self) -> DestinationBindingRecord:
        """The address that the plan records and that apply, `verify` and resume compare. No branch."""
        from infrahub_sync.plan.models import DestinationBindingRecord

        return DestinationBindingRecord(url=self._destination_address, branch=None)

    # --- Configuration lookups ---------------------------------------------------------------------------------

    def mapping_entry(self, kind: str) -> SchemaMappingModel:
        """The mapping entry of `kind`.

        Raises:
            ValueError: the configuration maps no kind `kind`, with an endpoint. The plan was derived against
                another configuration: a defect, not a refusal of the destination.
        """
        for entry in self.config.schema_mapping:
            if entry.name == kind and entry.mapping:
                return entry
        msg = f"The configuration maps no kind {kind!r} with an endpoint, so no node of that kind can be written"
        raise ValueError(msg)

    @staticmethod
    def endpoint_of(entry: SchemaMappingModel) -> str:
        """The endpoint of a mapping entry, below the API path, ending with a slash."""
        return f"{str(entry.mapping).strip('/')}/"

    @staticmethod
    def _field(entry: SchemaMappingModel, name: str) -> SchemaMappingField | None:
        return next((field for field in entry.fields or () if field.name == name), None)

    def _property(self, entry: SchemaMappingModel, name: str) -> list[str]:
        field = self._field(entry, name)
        return property_path(field) if field is not None else [name]

    # --- Reads -------------------------------------------------------------------------------------------------

    def list_records(self, model_name: str, element: SchemaMappingModel) -> list[dict[str, Any]]:  # noqa: ARG002
        """Return every record of the entry's endpoint, every page included.

        The records are read under `response_key_pattern` (`results` for Django REST Framework), formatted as the
        Generic REST adapter formats it. A failed read raises the `requests` exception unchanged (critique E1), so Sync
        classifies it by its class and status.
        """
        if not element.mapping:
            return []
        pattern = self.settings.get("response_key_pattern")
        default_key = str(element.mapping).rstrip("/").rsplit("/", maxsplit=1)[-1]
        key = pattern.format(resource=element.mapping, default=default_key) if isinstance(pattern, str) else "results"
        return self.client.list_all(self.endpoint_of(element), params=dict(self.params) or None, results_key=key)

    def record_to_data(
        self, record: dict[str, Any], element: SchemaMappingModel, model: type[GenericrestapiModel]
    ) -> dict:
        """Convert one record to model data, with a choice read as its value and an empty text as no value (`None`)."""
        # Only a property that a field maps whole: a mapping such as `status.value` still reads inside the object.
        whole = {field.mapping for field in element.fields or () if field.mapping and not field.reference}
        record = {prop: choice_value(value) if prop in whole else value for prop, value in record.items()}
        data = super().record_to_data(record=record, element=element, model=model)
        identifiers = set(element.identifiers or ())
        for field in element.fields or ():
            if field.reference or field.name in identifiers:
                # An identifier keeps its value, so the node keeps its key.
                continue
            if data.get(field.name) == "":  # noqa: PLC1901 - only the empty text
                del data[field.name]
        return data

    def _document(self) -> Any:  # noqa: ANN401 - decoded JSON
        """The tool's OpenAPI document, read once for the adapter instance."""
        if self._schema_document is None:
            self._schema_document = self.client.get(self.schema_document_path, params=dict(self.schema_document_params))
        return self._schema_document

    def query_parameters(self, entry: SchemaMappingModel) -> frozenset[str]:
        """The query parameters that the list operation of `entry` declares; none when the document cannot be read.

        A lookup sends only these as filters, so a parameter that the tool does not know is never sent. Without the
        document the lookup reads the whole list, and the comparison of each record decides.
        """
        if self._document_unavailable:
            return frozenset()
        try:
            return list_query_parameters(self._document(), str(entry.mapping))
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            # Asked once for each adapter instance: the lookups of the apply then read whole lists.
            self._document_unavailable = True
            return frozenset()

    def _written_value(self, entry: SchemaMappingModel, prop: str, value: Any) -> Any:  # noqa: ANN401 - JSON
        """The value to send for `prop`: `None` becomes `""` when the tool does not let the text property be null.

        When the OpenAPI document cannot be read, the operation fails with Sync's `DestinationSchemaReadError` before
        any write.
        """
        if value is not None:
            return value
        try:
            document = self._document()
        except (requests.RequestException, ValueError) as exc:
            # A failed download of the document is a failed schema read (reason `unreachable`, `unauthorized`,
            # `forbidden`, `timeout` or `invalid`), raised before any write, never a refused write.
            raise schema_read_error(exc) from None
        return empty_value(document, str(entry.mapping), prop)

    # --- The write surface -------------------------------------------------------------------------------------

    def new_peer_resolver(self) -> DjangorestapiPeerResolver:
        """Build the peer resolver of one apply."""
        return DjangorestapiPeerResolver(self)

    def _body(self, entry: SchemaMappingModel, operation: PlannedOperation, peers: PeerResolver) -> dict[str, Any]:
        """The JSON body of one write: the planned fields under their API property names."""
        body: dict[str, Any] = {}
        for name, value in (operation.payload or {}).items():
            prop = self._property(entry, name)[0]
            body[prop] = self._written_value(entry, prop, value)
        for reference in operation.relationships or ():
            ids = [
                api_id(
                    peers.resolve(
                        peer_kind=reference.peer_kind, identity=peer, referring_operation_id=operation.operation_id
                    )
                )
                for peer in reference.peers
            ]
            prop = self._property(entry, reference.field)[0]
            if reference.cardinality != "many" and len(ids) > 1:
                msg = (
                    f"Operation {operation.operation_id!r} gives {len(ids)} peers to the single-value relationship "
                    f"{reference.field!r}. Nothing was written for this operation"
                )
                raise ValueError(msg)
            body[prop] = ids if reference.cardinality == "many" else (ids[0] if ids else None)
        return body

    def apply_planned_operation(self, *, operation: PlannedOperation, peers: PeerResolver) -> str:
        """Write one planned create or update convergently and return the node id as text.

        A create looks its node up by identity first: one match is updated with a PATCH, none is created with a POST,
        several are refused. An update sends a PATCH to the destination id recorded in the plan. The resolver
        remembers the node id of the write.

        Raises:
            SkippedDeleteOperation: the operation is a delete, which is not applied; no request is sent.
            MissingDestinationIdError: an update carries no destination id; no request is sent.
            StaleDestinationIdError: the node of an update no longer exists (the tool answered 404); the HTTP error
                stays the cause, so Sync reads its status.
            PeerNotFoundError: a peer identity matches no node.
            PeerAmbiguousError: a peer identity, or the identity of a create, matches more than one node.
            requests.RequestException: the tool refused the write or did not answer; an `HTTPError` carries its
                response.
        """
        from infrahub_sync.plan.errors import (
            MissingDestinationIdError,
            PeerAmbiguousError,
            SkippedDeleteOperation,
            StaleDestinationIdError,
        )

        if operation.action == "delete":
            msg = (
                f"Operation {operation.operation_id!r} is a delete of a {operation.kind!r} node. Applying deletes is "
                "not supported, so the delete was not executed and the destination was not touched."
            )
            raise SkippedDeleteOperation(msg)
        entry = self.mapping_entry(operation.kind)
        if operation.action == "update" and not operation.destination_id:
            msg = (
                f"Operation {operation.operation_id!r} is an update and carries no destination id. Nothing was written."
            )
            raise MissingDestinationIdError(msg)
        body = self._body(entry, operation, peers)
        endpoint = self.endpoint_of(entry)
        if operation.action == "update":
            try:
                answer = self.client.patch(f"{endpoint}{operation.destination_id}/", body)
            except requests.HTTPError as exc:
                if exc.response is None or exc.response.status_code != NOT_FOUND:
                    raise
                msg = (
                    f"Operation {operation.operation_id!r} updates the {operation.kind!r} node "
                    f"{operation.destination_id!r}, which the destination no longer holds. Nothing was written."
                )
                raise StaleDestinationIdError(msg) from exc
        else:
            finder = peers if isinstance(peers, DjangorestapiPeerResolver) else self.new_peer_resolver()
            matches = finder.find(operation.kind, operation.identity, referring_operation_id=operation.operation_id)
            if len(matches) > 1:
                msg = (
                    f"Operation {operation.operation_id!r} creates a {operation.kind!r} node, and {len(matches)} nodes "
                    "at the destination already match its identity, so the node to update is ambiguous. Nothing "
                    "was written for this operation."
                )
                raise PeerAmbiguousError(msg, peer_kind=operation.kind)
            existing = node_id_of(matches[0]) if matches else None
            answer = self.client.patch(f"{endpoint}{existing}/", body) if existing else self.client.post(endpoint, body)
        node_id = node_id_of(answer) if isinstance(answer, Mapping) else None
        if node_id is None:
            msg = f"The destination answered the write of operation {operation.operation_id!r} without a node id."
            raise ValueError(msg)
        peers.remember(operation.kind, operation.identity, node_id)
        if isinstance(peers, DjangorestapiPeerResolver) and isinstance(answer, Mapping):
            peers.record_written(operation.kind, answer)
        return node_id

    # --- The node reader of `verify` ---------------------------------------------------------------------------

    def read_planned_nodes(self, operations: Sequence[PlannedOperation]) -> dict[str, PlannedNodeRead]:
        """Read the node of each planned create and update, and the ids of its planned peers, without writing.

        Raises:
            requests.RequestException: a read failed. Sync turns it into its fixed `verify` message.
        """
        from infrahub_sync.plan.destination_check import PlannedNodeRead

        resolver = self.new_peer_resolver()
        reads: dict[str, PlannedNodeRead] = {}
        for operation in operations:
            if operation.action not in {"create", "update"}:
                continue
            entry = self.mapping_entry(operation.kind)
            record, ambiguous = self._planned_record(entry, operation, resolver)
            node = None if record is None else self._destination_node(entry, operation, record)
            planned_peers = {
                reference.field: self._planned_peer_ids(resolver, reference, operation.operation_id)
                for reference in operation.relationships or ()
            }
            reads[operation.operation_id] = PlannedNodeRead(node=node, planned_peers=planned_peers, ambiguous=ambiguous)
        return reads

    def _planned_record(
        self, entry: SchemaMappingModel, operation: PlannedOperation, resolver: DjangorestapiPeerResolver
    ) -> tuple[dict[str, Any] | None, bool]:
        """The record of the operation's node, and whether several records match a create's identity."""
        if operation.action == "update" and operation.destination_id:
            try:
                answer = self.client.get(f"{self.endpoint_of(entry)}{operation.destination_id}/")
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == NOT_FOUND:
                    return None, False
                raise
            return (answer if isinstance(answer, dict) else None), False
        from infrahub_sync.plan.errors import PeerAmbiguousError, PeerNotFoundError

        try:
            matches = resolver.find(operation.kind, operation.identity, referring_operation_id=operation.operation_id)
        except PeerAmbiguousError:
            # A peer of the identity matches several nodes, so which node the plan names is not known.
            return None, True
        except PeerNotFoundError:
            # The identity has no component to look the node up with.
            return None, False
        if len(matches) > 1:
            return None, True
        return (matches[0] if matches else None), False

    def _destination_node(
        self, entry: SchemaMappingModel, operation: PlannedOperation, record: Mapping[str, Any]
    ) -> DestinationNode:
        """What the record holds for the fields that the operation writes."""
        from infrahub_sync.plan.destination_check import DestinationNode

        attributes: dict[str, Any] = {}
        node_peers: dict[str, frozenset[str]] = {}
        for name in operation.payload or {}:
            field = self._field(entry, name)
            path = self._property(entry, name)
            if field is not None and field.reference:
                node_peers[name] = peer_ids_at(record, path[0])
            else:
                attributes[name] = read_value(record, path)
        for reference in operation.relationships or ():
            node_peers[reference.field] = peer_ids_at(record, self._property(entry, reference.field)[0])
        return DestinationNode(attributes=attributes, peers=node_peers)

    @staticmethod
    def _planned_peer_ids(
        resolver: DjangorestapiPeerResolver, reference: RelationshipReference, operation_id: str
    ) -> frozenset[str] | None:
        """The ids that the planned peers resolve to, or `None` when one of them matches no node or several."""
        from infrahub_sync.plan.errors import PeerAmbiguousError, PeerNotFoundError

        ids: set[str] = set()
        for peer in reference.peers:
            try:
                ids.add(
                    resolver.resolve(peer_kind=reference.peer_kind, identity=peer, referring_operation_id=operation_id)
                )
            except (PeerNotFoundError, PeerAmbiguousError):
                return None
        return frozenset(ids)


class DjangorestapiModel(GenericrestapiModel):
    """The model base of a Django REST Framework tool."""
