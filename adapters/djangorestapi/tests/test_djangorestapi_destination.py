"""The Django REST Framework destination base writes convergently, resolves peers, and reads nodes for `verify`."""

from __future__ import annotations

import copy
import importlib
import json
from typing import Any

import pytest
import requests

from infrahub_sync import SyncAdapter, SyncConfig
from infrahub_sync.configuration.capabilities import DestinationSchemaReadError
from infrahub_sync.plan.destination_check import DestinationNodeReader, compare_planned_operation
from infrahub_sync.plan.errors import (
    MissingDestinationIdError,
    PeerAmbiguousError,
    PeerNotFoundError,
    SkippedDeleteOperation,
    StaleDestinationIdError,
)
from infrahub_sync.plan.identity import operation_id
from infrahub_sync.plan.models import DestinationBindingRecord, PlannedOperation, RelationshipReference
from infrahub_sync.plan.write_surface import PlannedWriteDestination
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi.adapter import DjangorestapiAdapter, DjangorestapiModel, DjangorestapiPeerResolver
from infrahub_sync_djangorestapi.testing import FakeDjangoRestApi

ADDRESS = "https://tool.example.invalid"

MAPPING: list[dict[str, Any]] = [
    {
        "name": "TestCommunity",
        "mapping": "bgp/communities",
        "identifiers": ["name"],
        "fields": [
            {"name": "name", "mapping": "slug"},
            {"name": "value", "mapping": "value"},
        ],
    },
    {
        "name": "TestPolicy",
        "mapping": "bgp/routing-policies",
        "identifiers": ["name"],
        "fields": [
            {"name": "name", "mapping": "slug"},
            {"name": "weight", "mapping": "weight"},
            {"name": "communities", "mapping": "communities", "reference": "TestCommunity"},
        ],
    },
    {
        "name": "TestConnection",
        "mapping": "net/connections",
        "identifiers": ["exchange", "vlan"],
        "fields": [
            {"name": "vlan", "mapping": "vlan"},
            {"name": "status", "mapping": "status.value"},
            {"name": "exchange", "mapping": "internet_exchange_point", "reference": "TestExchange"},
        ],
    },
    {
        "name": "TestExchange",
        "mapping": "peering/internet-exchanges",
        "identifiers": ["name"],
        "fields": [{"name": "name", "mapping": "name"}],
    },
]


class _Adapter(DjangorestapiAdapter):
    pass


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeDjangoRestApi:
    fake = FakeDjangoRestApi(page_size=2)
    for endpoint in ("bgp/communities", "bgp/routing-policies", "net/connections", "peering/internet-exchanges"):
        fake.records.setdefault(endpoint, [])
    fake.nested["net/connections"] = {"internet_exchange_point"}
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    return fake


def _adapter() -> _Adapter:
    block = SyncAdapter(name="target", settings={"url": ADDRESS, "token": "placeholder", "api_endpoint": "/api"})
    config = SyncConfig.model_validate(
        {
            "name": "drf-destination",
            "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
            "destination": block.model_dump(),
            "schema_mapping": MAPPING,
        }
    )
    return _Adapter(target="destination", adapter=block, config=config)


def _operation(  # noqa: PLR0913, PLR0917 - the fields of a planned operation
    action: str,
    kind: str,
    identity: dict[str, Any],
    payload: dict[str, Any] | None = None,
    relationships: list[RelationshipReference] | None = None,
    destination_id: str | None = None,
) -> PlannedOperation:
    return PlannedOperation(
        operation_id=operation_id(action, kind, identity),
        action=action,  # ty: ignore[invalid-argument-type] - a literal of the test
        kind=kind,
        identity=identity,
        tier=0,
        payload=payload,
        relationships=relationships,
        destination_id=destination_id,
    )


def _community(name: str, value: str = "65000:1") -> PlannedOperation:
    return _operation("create", "TestCommunity", {"name": name}, {"name": name, "value": value})


def test_the_adapter_offers_the_write_surface_and_the_node_reader(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()

    assert isinstance(adapter, PlannedWriteDestination)
    assert isinstance(adapter, DestinationNodeReader)
    # Imported at run time: the Sync wheel of the lock predates spec 036, so the type check cannot resolve it.
    sync_resolver = importlib.import_module("infrahub_sync.plan.peer_resolver").PeerResolver
    assert isinstance(adapter.new_peer_resolver(), sync_resolver)
    assert adapter.destination_binding == DestinationBindingRecord(url=ADDRESS, branch=None)
    assert api.received == []


def test_a_create_of_a_new_node_sends_one_post_under_the_api_names(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    peers = adapter.new_peer_resolver()

    node_id = adapter.apply_planned_operation(operation=_community("transit"), peers=peers)

    assert node_id == "1"
    assert [(request.method, request.path, request.body) for request in api.writes()] == [
        ("POST", "/api/bgp/communities/", {"slug": "transit", "value": "65000:1"})
    ]
    assert peers.resolve(peer_kind="TestCommunity", identity={"name": "transit"}, referring_operation_id="x") == "1"


def test_a_create_sent_again_after_an_interruption_updates_the_node_it_created(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    operation = _community("transit")
    first = adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    second = adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert first == second
    assert [request.method for request in api.writes()] == ["POST", "PATCH"]
    assert len(api.records["bgp/communities"]) == 1


def test_a_create_whose_identity_matches_several_nodes_is_refused(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "transit", "value": "1"})
    api.add("bgp/communities", {"slug": "transit", "value": "2"})
    adapter = _adapter()

    with pytest.raises(PeerAmbiguousError):
        adapter.apply_planned_operation(operation=_community("transit"), peers=adapter.new_peer_resolver())

    assert api.writes() == []


def test_an_update_sends_a_patch_to_the_recorded_id(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"id": 7, "slug": "transit", "value": "1"})
    adapter = _adapter()
    operation = _operation("update", "TestCommunity", {"name": "transit"}, {"name": "transit", "value": "2"}, None, "7")

    assert adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver()) == "7"
    assert [(request.method, request.path, request.body) for request in api.writes()] == [
        ("PATCH", "/api/bgp/communities/7/", {"slug": "transit", "value": "2"})
    ]


def test_a_delete_is_refused_without_a_request(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    operation = _operation("delete", "TestCommunity", {"name": "transit"})

    with pytest.raises(SkippedDeleteOperation):
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.received == []


def test_relationships_are_written_as_the_ids_of_their_resolved_peers(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"id": 3, "slug": "a", "value": "1"})
    api.add("bgp/communities", {"id": 4, "slug": "b", "value": "2"})
    api.add("bgp/communities", {"id": 5, "slug": "c", "value": "3"})
    adapter = _adapter()
    reference = RelationshipReference(
        field="communities", peer_kind="TestCommunity", cardinality="many", peers=[{"name": "a"}, {"name": "c"}]
    )
    operation = _operation("create", "TestPolicy", {"name": "p"}, {"name": "p", "weight": 10}, [reference])

    adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.writes()[-1].body == {"slug": "p", "weight": 10, "communities": [3, 5]}


def test_a_peer_written_earlier_in_the_apply_resolves_from_the_memo(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    peers = adapter.new_peer_resolver()
    adapter.apply_planned_operation(operation=_community("a"), peers=peers)
    reads_before = len(api.received)
    reference = RelationshipReference(
        field="communities", peer_kind="TestCommunity", cardinality="many", peers=[{"name": "a"}]
    )

    adapter.apply_planned_operation(
        operation=_operation("create", "TestPolicy", {"name": "p"}, {"name": "p"}, [reference]), peers=peers
    )

    lookups = [request for request in api.received[reads_before:] if request.path == "/api/bgp/communities/"]
    assert lookups == []


def test_a_peer_that_matches_no_node_or_several_is_refused(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "twice", "value": "1"})
    api.add("bgp/communities", {"slug": "twice", "value": "2"})
    resolver = DjangorestapiPeerResolver(_adapter())

    with pytest.raises(PeerNotFoundError):
        resolver.resolve(peer_kind="TestCommunity", identity={"name": "absent"}, referring_operation_id="op")
    with pytest.raises(PeerAmbiguousError):
        resolver.resolve(peer_kind="TestCommunity", identity={"name": "twice"}, referring_operation_id="op")


def test_a_filter_that_the_tool_ignores_does_not_bind_another_node(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "other", "value": "1"})
    adapter = _adapter()
    # The fake applies a filter only on a property that its records hold, so a filter on another property gets
    # the whole list back, as a tool answers when it ignores a filter that it does not know.
    adapter.config.schema_mapping[0].fields[0].mapping = "unknown_property"
    resolver = DjangorestapiPeerResolver(adapter)

    with pytest.raises(PeerNotFoundError):
        resolver.resolve(peer_kind="TestCommunity", identity={"name": "other"}, referring_operation_id="op")


def test_an_identity_across_a_peer_is_compared_with_the_peer_id(api: FakeDjangoRestApi) -> None:
    exchange = api.add("peering/internet-exchanges", {"name": "IX-1"})
    other = api.add("peering/internet-exchanges", {"name": "IX-2"})
    api.add("net/connections", {"vlan": 10, "internet_exchange_point": other["id"]})
    wanted = api.add("net/connections", {"vlan": 10, "internet_exchange_point": exchange["id"]})
    resolver = DjangorestapiPeerResolver(_adapter())

    node_id = resolver.resolve(
        peer_kind="TestConnection",
        identity={"exchange": {"peer_kind": "TestExchange", "identity": {"name": "IX-1"}}, "vlan": 10},
        referring_operation_id="op",
    )

    assert node_id == str(wanted["id"])


def test_an_identity_without_components_is_refused_before_any_request(api: FakeDjangoRestApi) -> None:
    resolver = DjangorestapiPeerResolver(_adapter())

    with pytest.raises(PeerNotFoundError, match="no component"):
        resolver.find("TestCommunity", {}, referring_operation_id="op")

    assert api.received == []


def test_a_refused_write_raises_the_http_error_with_its_response(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    api.fail_next(422, method="POST")

    with pytest.raises(requests.HTTPError) as raised:
        adapter.apply_planned_operation(operation=_community("transit"), peers=adapter.new_peer_resolver())

    assert raised.value.response is not None
    assert raised.value.response.status_code == 422
    assert [request.method for request in api.received if request.path != "/api/schema/"] == ["GET", "POST"]


def test_verify_reads_matching_differing_and_missing_nodes(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"id": 1, "slug": "a", "value": "1"})
    api.add("bgp/communities", {"id": 2, "slug": "b", "value": "2"})
    api.add("bgp/routing-policies", {"id": 9, "slug": "p", "weight": 5, "communities": [1]})
    adapter = _adapter()
    matching = _community("a", "1")
    differing = _community("b", "changed")
    missing = _community("c")
    policy = _operation(
        "update",
        "TestPolicy",
        {"name": "p"},
        {"name": "p", "weight": 5},
        [
            RelationshipReference(
                field="communities", peer_kind="TestCommunity", cardinality="many", peers=[{"name": "a"}]
            )
        ],
        "9",
    )
    gone = _operation("update", "TestCommunity", {"name": "z"}, {"name": "z"}, None, "404")
    writes_before = len(api.writes())

    reads = adapter.read_planned_nodes([matching, differing, missing, policy, gone])

    states = {
        operation.operation_id: compare_planned_operation(operation, reads[operation.operation_id])
        for operation in (matching, differing, missing, policy, gone)
    }
    assert states == {
        matching.operation_id: "matches",
        differing.operation_id: "differs",
        missing.operation_id: "missing",
        policy.operation_id: "matches",
        gone.operation_id: "missing",
    }
    assert len(api.writes()) == writes_before


def test_verify_reads_a_choice_at_its_full_path(api: FakeDjangoRestApi) -> None:
    exchange = api.add("peering/internet-exchanges", {"name": "IX-1"})
    api.add("net/connections", {"vlan": 10, "status": {"value": "active"}, "internet_exchange_point": exchange["id"]})
    adapter = _adapter()
    identity = {"exchange": {"peer_kind": "TestExchange", "identity": {"name": "IX-1"}}, "vlan": 10}
    operation = _operation(
        "create",
        "TestConnection",
        identity,
        {"vlan": 10, "status": "active"},
        [
            RelationshipReference(
                field="exchange", peer_kind="TestExchange", cardinality="one", peers=[{"name": "IX-1"}]
            )
        ],
    )

    reads = adapter.read_planned_nodes([operation])

    assert compare_planned_operation(operation, reads[operation.operation_id]) == "matches"


def test_a_plan_load_reads_every_page(api: FakeDjangoRestApi) -> None:
    for number in range(5):
        api.add("bgp/communities", {"slug": f"c{number}", "value": str(number)})
    adapter = _adapter()

    records = adapter.list_records("TestCommunity", adapter.config.schema_mapping[0])

    assert len(records) == 5


# --- Failures and empty values (critique E1, E4, P1, E10) ------------------------------------------------------

COMMUNITY_DOCUMENT: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {"title": "Test API", "version": "1.0"},
    "paths": {
        "/api/bgp/communities/": {
            "post": {
                "requestBody": {
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CommunityRequest"}}}
                }
            }
        }
    },
    "components": {
        "schemas": {
            "CommunityRequest": {
                "type": "object",
                "required": ["slug"],
                "properties": {
                    "slug": {"type": "string"},
                    "value": {"type": "string", "maxLength": 50},
                    "description": {"type": "string", "nullable": True},
                },
            }
        }
    },
}


def test_a_read_failure_on_a_later_page_passes_through_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    class RefusesPageTwo(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
            if len(self.received) == 1:
                self.fail_next(401)
            return super().request(method, url, **kwargs)

    fake = RefusesPageTwo(page_size=2)
    for number in range(5):
        fake.add("bgp/communities", {"slug": f"c{number}", "value": str(number)})
    for endpoint in ("bgp/routing-policies", "net/connections", "peering/internet-exchanges"):
        fake.records.setdefault(endpoint, [])
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    adapter = _adapter()

    with pytest.raises(requests.HTTPError) as raised:
        adapter.list_records("TestCommunity", adapter.config.schema_mapping[0])

    assert raised.value.response is not None
    assert raised.value.response.status_code == 401


def test_a_null_is_written_as_the_empty_text_when_the_tool_refuses_null(api: FakeDjangoRestApi) -> None:
    api.documents["/api/schema/"] = COMMUNITY_DOCUMENT
    api.add("bgp/communities", {"id": 7, "slug": "a", "value": "1", "description": "old"})
    adapter = _adapter()
    adapter.config.schema_mapping[0].fields.append(
        adapter.config.schema_mapping[0].fields[0].model_copy(update={"name": "description", "mapping": "description"})
    )
    operation = _operation(
        "update", "TestCommunity", {"name": "a"}, {"name": "a", "value": None, "description": None}, None, "7"
    )

    adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.writes()[-1].body == {"slug": "a", "value": "", "description": None}
    schema_reads = [request for request in api.received if request.path == "/api/schema/"]
    assert len(schema_reads) == 1


def test_an_empty_text_is_read_as_no_value_so_verify_matches(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "a", "value": ""})
    adapter = _adapter()
    operation = _operation("create", "TestCommunity", {"name": "a"}, {"name": "a", "value": None})

    reads = adapter.read_planned_nodes([operation])

    assert compare_planned_operation(operation, reads[operation.operation_id]) == "matches"


def test_verify_records_a_value_that_the_node_does_not_hold_as_none(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "a"})
    adapter = _adapter()
    operation = _operation("create", "TestCommunity", {"name": "a"}, {"name": "a", "value": None})

    node = adapter.read_planned_nodes([operation])[operation.operation_id].node

    assert node is not None
    assert node.attributes == {"name": "a", "value": None}


@pytest.mark.usefixtures("api")
def test_an_update_of_a_node_that_is_gone_is_a_stale_destination_id() -> None:
    adapter = _adapter()
    operation = _operation("update", "TestCommunity", {"name": "a"}, {"name": "a", "value": "1"}, None, "404")

    with pytest.raises(StaleDestinationIdError) as raised:
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    cause = raised.value.__cause__
    assert isinstance(cause, requests.HTTPError)
    assert cause.response is not None
    assert cause.response.status_code == 404


# --- Review findings 3, 4 and 7 --------------------------------------------------------------------------------


def test_verify_reports_a_create_whose_identity_peer_is_ambiguous_as_differs(api: FakeDjangoRestApi) -> None:
    api.add("peering/internet-exchanges", {"name": "IX-1"})
    api.add("peering/internet-exchanges", {"name": "IX-1"})
    adapter = _adapter()
    identity = {"exchange": {"peer_kind": "TestExchange", "identity": {"name": "IX-1"}}, "vlan": 10}
    operation = _operation(
        "create",
        "TestConnection",
        identity,
        {"vlan": 10},
        [
            RelationshipReference(
                field="exchange", peer_kind="TestExchange", cardinality="one", peers=[{"name": "IX-1"}]
            )
        ],
    )

    read = adapter.read_planned_nodes([operation])[operation.operation_id]

    assert (read.node, read.ambiguous) == (None, True)
    assert compare_planned_operation(operation, read) == "differs"


def test_verify_reports_a_create_whose_identity_peer_is_missing_as_missing(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    identity = {"exchange": {"peer_kind": "TestExchange", "identity": {"name": "absent"}}, "vlan": 10}
    operation = _operation(
        "create",
        "TestConnection",
        identity,
        {"vlan": 10},
        [
            RelationshipReference(
                field="exchange", peer_kind="TestExchange", cardinality="one", peers=[{"name": "absent"}]
            )
        ],
    )

    read = adapter.read_planned_nodes([operation])[operation.operation_id]

    assert (read.node, read.ambiguous) == (None, False)
    assert compare_planned_operation(operation, read) == "missing"
    assert api.writes() == []


def test_a_create_whose_identity_peer_is_missing_is_refused_without_a_post(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    identity = {"exchange": {"peer_kind": "TestExchange", "identity": {"name": "absent"}}, "vlan": 10}
    operation = _operation(
        "create",
        "TestConnection",
        identity,
        {"vlan": 10},
        [
            RelationshipReference(
                field="exchange", peer_kind="TestExchange", cardinality="one", peers=[{"name": "absent"}]
            )
        ],
    )

    with pytest.raises(PeerNotFoundError):
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.writes() == []


def test_an_update_without_a_destination_id_is_refused_before_any_request(api: FakeDjangoRestApi) -> None:
    adapter = _adapter()
    # The plan model refuses such an update; a hand-built operation still reaches the adapter.
    operation = PlannedOperation.model_construct(
        operation_id="op-0001",
        action="update",
        kind="TestCommunity",
        identity={"name": "a"},
        tier=0,
        payload={"name": "a"},
        relationships=None,
        destination_id=None,
    )

    with pytest.raises(MissingDestinationIdError):
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.received == []


# --- Findings of the final review ------------------------------------------------------------------------------


def test_a_null_for_a_choice_that_allows_blank_but_not_null_is_written_as_the_empty_text(
    api: FakeDjangoRestApi,
) -> None:
    document = copy.deepcopy(COMMUNITY_DOCUMENT)
    schemas = document["components"]["schemas"]
    schemas["ModeEnum"] = {"enum": ["a", "b"], "type": "string"}
    schemas["BlankEnum"] = {"enum": [""]}
    schemas["CommunityRequest"]["properties"]["value"] = {
        "oneOf": [{"$ref": "#/components/schemas/ModeEnum"}, {"$ref": "#/components/schemas/BlankEnum"}]
    }
    api.documents["/api/schema/"] = document
    api.add("bgp/communities", {"id": 7, "slug": "a", "value": "a"})
    adapter = _adapter()
    operation = _operation("update", "TestCommunity", {"name": "a"}, {"name": "a", "value": None}, None, "7")

    adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.writes()[-1].body == {"slug": "a", "value": ""}


def test_the_source_read_honours_the_response_key_pattern(monkeypatch: pytest.MonkeyPatch) -> None:
    class DataKey(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
            response = super().request(method, url, **kwargs)
            payload = json.loads(response.content)
            response._content = json.dumps({"data": payload["results"], "next": payload["next"]}).encode()
            return response

    fake = DataKey(page_size=2)
    for number in range(3):
        fake.add("bgp/communities", {"slug": f"c{number}", "value": str(number)})
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    adapter = _adapter()
    adapter.settings = {**adapter.settings, "response_key_pattern": "data"}

    records = adapter.list_records("TestCommunity", adapter.config.schema_mapping[0])

    assert len(records) == 3


def test_an_identifier_that_holds_the_empty_text_keeps_its_value(api: FakeDjangoRestApi) -> None:
    class Community(DjangorestapiModel):
        _modelname = "TestCommunity"
        _identifiers = ("name",)
        _attributes = ("value",)
        name: str
        value: str | None = None

    adapter = _adapter()
    entry = adapter.config.schema_mapping[0]

    data = adapter.record_to_data({"id": 3, "slug": "", "value": ""}, entry, Community)

    assert data["name"] == ""  # noqa: PLC1901 - the empty text itself
    assert "value" not in data
    assert api.received == []


def test_a_plan_load_reads_a_choice_mapped_whole_as_its_value(api: FakeDjangoRestApi) -> None:
    """The live run of 2026-12-09: Peering Manager reads `status` as `{value, label}`, which failed the plan load."""

    class Community(DjangorestapiModel):
        _modelname = "TestCommunity"
        _identifiers = ("name",)
        _attributes = ("value",)
        name: str
        value: str | None = None

    adapter = _adapter()
    entry = adapter.config.schema_mapping[0]

    data = adapter.record_to_data(
        {"id": 3, "slug": "a", "value": {"value": "enabled", "label": "Enabled"}}, entry, Community
    )

    assert data["value"] == "enabled"
    assert api.received == []


def test_a_plan_load_still_reads_a_choice_at_its_full_path(api: FakeDjangoRestApi) -> None:
    class Connection(DjangorestapiModel):
        _modelname = "TestConnection"
        _identifiers = ("vlan",)
        _attributes = ("status",)
        vlan: int
        status: str | None = None

    adapter = _adapter()
    connections = adapter.config.schema_mapping[2]
    entry = connections.model_copy(
        update={"identifiers": ["vlan"], "fields": [field for field in connections.fields if not field.reference]}
    )

    data = adapter.record_to_data(
        {"id": 4, "vlan": 10, "status": {"value": "active", "label": "Active"}}, entry, Connection
    )

    assert data["status"] == "active"
    assert api.received == []


def test_an_object_that_is_not_a_choice_is_read_unchanged() -> None:
    from infrahub_sync_djangorestapi.adapter import choice_value

    assert choice_value({"value": "a", "label": "A"}) == "a"
    assert choice_value({"value": "a"}) == "a"
    assert choice_value({"id": 1, "value": "a"}) == {"id": 1, "value": "a"}
    assert choice_value({"label": "A"}) == {"label": "A"}
    assert choice_value("a") == "a"


def test_a_single_value_relationship_with_several_peers_is_refused(api: FakeDjangoRestApi) -> None:
    exchange_one = api.add("peering/internet-exchanges", {"name": "IX-1"})
    api.add("peering/internet-exchanges", {"name": "IX-2"})
    adapter = _adapter()
    reference = RelationshipReference.model_construct(
        field="exchange", peer_kind="TestExchange", cardinality="one", peers=[{"name": "IX-1"}, {"name": "IX-2"}]
    )
    operation = PlannedOperation.model_construct(
        operation_id="op-0002",
        action="update",
        kind="TestConnection",
        identity={"vlan": 10},
        tier=0,
        payload={"vlan": 10},
        relationships=[reference],
        destination_id=str(exchange_one["id"]),
    )

    with pytest.raises(ValueError, match="single-value"):
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert api.writes() == []


# --- Lookup filters (final review, finding 2) ------------------------------------------------------------------


def _community_list_document(*parameters: str) -> dict[str, Any]:
    document = copy.deepcopy(COMMUNITY_DOCUMENT)
    document["paths"]["/api/bgp/communities/"]["get"] = {
        "parameters": [{"name": name, "in": "query", "schema": {"type": "string"}} for name in parameters]
    }
    return document


def test_a_lookup_sends_only_the_filters_that_the_list_operation_declares(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "a", "value": "1"})
    api.documents["/api/schema/"] = _community_list_document("slug")
    resolver = DjangorestapiPeerResolver(_adapter())

    resolver.resolve(peer_kind="TestCommunity", identity={"name": "a"}, referring_operation_id="op")

    lookups = [request for request in api.received if request.path == "/api/bgp/communities/"]
    assert lookups[0].params == {"slug": "a"}


def test_a_filter_that_the_list_operation_does_not_declare_is_not_sent(api: FakeDjangoRestApi) -> None:
    api.add("bgp/communities", {"slug": "a", "value": "1"})
    api.documents["/api/schema/"] = _community_list_document("q", "id")
    resolver = DjangorestapiPeerResolver(_adapter())

    node_id = resolver.resolve(peer_kind="TestCommunity", identity={"name": "a"}, referring_operation_id="op")

    lookups = [request for request in api.received if request.path == "/api/bgp/communities/"]
    assert lookups[0].params == {"limit": "1000"}
    assert node_id == "1"


def test_a_lookup_refused_with_400_reads_the_whole_list(monkeypatch: pytest.MonkeyPatch) -> None:
    class RefusesFilters(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
            if "slug" in (kwargs.get("params") or {}):
                self.fail_next(400)
            return super().request(method, url, **kwargs)

    fake = RefusesFilters()
    for endpoint in ("bgp/routing-policies", "net/connections", "peering/internet-exchanges"):
        fake.records.setdefault(endpoint, [])
    fake.add("bgp/communities", {"slug": "a", "value": "1"})
    fake.documents["/api/schema/"] = _community_list_document("slug")
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    resolver = DjangorestapiPeerResolver(_adapter())

    node_id = resolver.resolve(peer_kind="TestCommunity", identity={"name": "a"}, referring_operation_id="op")

    lookups = [request.params for request in fake.received if request.path == "/api/bgp/communities/"]
    assert lookups == [{"slug": "a"}, {"limit": "1000"}]
    assert node_id == "1"


@pytest.mark.parametrize(("status", "reason"), [(403, "forbidden"), (401, "unauthorized"), (500, "unreachable")])
def test_a_failed_document_download_during_an_apply_is_a_schema_read_failure(
    api: FakeDjangoRestApi, status: int, reason: str
) -> None:
    """The document is needed to write a `null`; a failed download is a failed schema read, raised before any write."""
    api.add("bgp/communities", {"id": 7, "slug": "a", "value": "1"})
    api.documents["/api/schema/"] = COMMUNITY_DOCUMENT
    api.fail_next(status, method="GET")
    adapter = _adapter()
    operation = _operation("update", "TestCommunity", {"name": "a"}, {"name": "a", "value": None}, None, "7")

    with pytest.raises(DestinationSchemaReadError) as raised:
        adapter.apply_planned_operation(operation=operation, peers=adapter.new_peer_resolver())

    assert raised.value.reason == reason
    assert raised.value.__cause__ is None
    assert api.writes() == []


def test_a_write_answer_that_is_not_json_raises_an_http_error_with_its_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Critique E5: the write may have been applied, so Sync must record a failed operation, not a defect."""

    class HtmlOnWrite(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
            response = super().request(method, url, **kwargs)
            if method == "POST":
                response._content = b"<html>proxy page</html>"
            return response

    fake = HtmlOnWrite()
    for endpoint in ("bgp/communities", "bgp/routing-policies", "net/connections", "peering/internet-exchanges"):
        fake.records.setdefault(endpoint, [])
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    adapter = _adapter()

    with pytest.raises(requests.HTTPError) as raised:
        adapter.apply_planned_operation(operation=_community("transit"), peers=adapter.new_peer_resolver())

    assert raised.value.response is not None
    assert raised.value.response.status_code == 201
    assert "proxy page" not in str(raised.value)


def test_a_kind_without_an_exact_filter_is_listed_once_for_the_apply(api: FakeDjangoRestApi) -> None:
    """Critique E8: the whole list is read once, with `limit`, and the nodes that the apply writes join it."""
    api.add("bgp/communities", {"slug": "a", "value": "1"})
    adapter = _adapter()
    peers = adapter.new_peer_resolver()

    adapter.apply_planned_operation(operation=_community("b"), peers=peers)
    adapter.apply_planned_operation(operation=_community("c"), peers=peers)
    reads_before = len(api.received)
    peers._memo.clear()
    found = [
        peers.resolve(peer_kind="TestCommunity", identity={"name": name}, referring_operation_id="op")
        for name in ("a", "b", "c")
    ]

    lists = [request for request in api.received if request.path == "/api/bgp/communities/" and request.method == "GET"]
    assert len(lists) == 1
    assert lists[0].params == {"limit": "1000"}
    assert len(api.received) == reads_before
    assert found == ["1", "2", "3"]
