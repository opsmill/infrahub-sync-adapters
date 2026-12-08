"""The Django REST Framework destination base writes convergently, resolves peers, and reads nodes for `verify`."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from infrahub_sync import SyncAdapter, SyncConfig
from infrahub_sync.plan.destination_check import DestinationNodeReader, compare_planned_operation
from infrahub_sync.plan.errors import PeerAmbiguousError, PeerNotFoundError, SkippedDeleteOperation
from infrahub_sync.plan.identity import operation_id
from infrahub_sync.plan.models import DestinationBindingRecord, PlannedOperation, RelationshipReference
from infrahub_sync.plan.peer_resolver import PeerResolver
from infrahub_sync.plan.write_surface import PlannedWriteDestination
from infrahub_sync_genericrestapi import http_client
from infrahub_sync_genericrestapi.drf import DjangoRestDestinationAdapter, DjangoRestPeerResolver
from infrahub_sync_genericrestapi.testing import FakeDjangoRestApi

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


class _Adapter(DjangoRestDestinationAdapter):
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
    assert isinstance(adapter.new_peer_resolver(), PeerResolver)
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
    resolver = DjangoRestPeerResolver(_adapter())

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
    resolver = DjangoRestPeerResolver(adapter)

    with pytest.raises(PeerNotFoundError):
        resolver.resolve(peer_kind="TestCommunity", identity={"name": "other"}, referring_operation_id="op")


def test_an_identity_across_a_peer_is_compared_with_the_peer_id(api: FakeDjangoRestApi) -> None:
    exchange = api.add("peering/internet-exchanges", {"name": "IX-1"})
    other = api.add("peering/internet-exchanges", {"name": "IX-2"})
    api.add("net/connections", {"vlan": 10, "internet_exchange_point": other["id"]})
    wanted = api.add("net/connections", {"vlan": 10, "internet_exchange_point": exchange["id"]})
    resolver = DjangoRestPeerResolver(_adapter())

    node_id = resolver.resolve(
        peer_kind="TestConnection",
        identity={"exchange": {"peer_kind": "TestExchange", "identity": {"name": "IX-1"}}, "vlan": 10},
        referring_operation_id="op",
    )

    assert node_id == str(wanted["id"])


def test_an_identity_without_components_is_refused_before_any_request(api: FakeDjangoRestApi) -> None:
    resolver = DjangoRestPeerResolver(_adapter())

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
    assert [request.method for request in api.received] == ["GET", "POST"]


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
