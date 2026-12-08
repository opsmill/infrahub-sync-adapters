"""The apply of the example writes to Peering Manager convergently, and `verify` reads what it wrote.

The API is an in-memory fake that answers like Django REST Framework (`infrahub_sync_genericrestapi.testing`), with
the answer shapes of the recorded 1.11.1 document: many-peer fields as lists of integer ids, foreign keys as nested
objects. These answers are built by hand from that document, not recorded from the demo.
"""

from __future__ import annotations

from typing import Any

import pytest
from example_config import example_config
from infrahub_sync_genericrestapi import http_client
from infrahub_sync_genericrestapi.testing import FakeDjangoRestApi

from infrahub_sync import SyncAdapter
from infrahub_sync.plan.destination_check import compare_planned_operation
from infrahub_sync.plan.identity import operation_id
from infrahub_sync.plan.models import PlannedOperation, RelationshipReference
from infrahub_sync_peeringmanager.adapter import PeeringmanagerAdapter

ENDPOINTS = (
    "peering/autonomous-systems",
    "bgp/communities",
    "bgp/routing-policies",
    "peering/bgp-groups",
    "peering/internet-exchanges",
)


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeDjangoRestApi:
    fake = FakeDjangoRestApi(page_size=2)
    for endpoint in ENDPOINTS:
        fake.records.setdefault(endpoint, [])
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    return fake


def _adapter() -> PeeringmanagerAdapter:
    config = example_config()
    block = SyncAdapter(
        name="peeringmanager", settings={"url": "https://demo.peering-manager.net", "token": "placeholder-token"}
    )
    return PeeringmanagerAdapter(
        target="destination", adapter=block, config=config.model_copy(update={"destination": block})
    )


def _operation(  # noqa: PLR0913, PLR0917 - the fields of a planned operation
    action: str,
    kind: str,
    identity: dict[str, Any],
    payload: dict[str, Any],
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


def _plan() -> list[PlannedOperation]:
    communities = RelationshipReference(
        field="bgp_communities",
        peer_kind="InfraBGPCommunity",
        cardinality="many",
        peers=[{"name": "transit"}, {"name": "blackhole"}],
    )
    policies = RelationshipReference(
        field="import_policies", peer_kind="InfraBGPRoutingPolicy", cardinality="many", peers=[{"name": "accept-all"}]
    )
    return [
        _operation("create", "InfraAutonomousSystem", {"asn": 64500}, {"asn": 64500, "name": "Example AS"}),
        _operation(
            "create",
            "InfraBGPCommunity",
            {"name": "transit"},
            {"name": "transit", "label": "Transit", "value": "64500:100", "community_type": "ingress"},
        ),
        _operation(
            "create",
            "InfraBGPCommunity",
            {"name": "blackhole"},
            {"name": "blackhole", "label": "Blackhole", "value": "64500:666", "community_type": "ingress"},
        ),
        _operation(
            "create",
            "InfraBGPRoutingPolicy",
            {"name": "accept-all"},
            {"name": "accept-all", "label": "Accept all", "policy_type": "import-policy", "weight": 0},
            [communities],
        ),
        _operation(
            "create",
            "InfraIXP",
            {"name": "Example IX"},
            {"name": "Example IX", "slug": "example-ix", "status": "enabled"},
            [policies],
        ),
    ]


def _apply(adapter: PeeringmanagerAdapter, operations: list[PlannedOperation]) -> list[str]:
    peers = adapter.new_peer_resolver()
    return [adapter.apply_planned_operation(operation=operation, peers=peers) for operation in operations]


def test_the_apply_writes_each_node_under_the_peering_manager_names(api: FakeDjangoRestApi) -> None:
    _apply(_adapter(), _plan())

    writes = [(request.method, request.path, request.body) for request in api.writes()]
    assert writes[0] == ("POST", "/api/peering/autonomous-systems/", {"asn": 64500, "name": "Example AS"})
    assert writes[1] == (
        "POST",
        "/api/bgp/communities/",
        {"slug": "transit", "name": "Transit", "value": "64500:100", "type": "ingress"},
    )
    policy = api.records["bgp/routing-policies"][0]
    assert policy["communities"] == [2, 3]
    assert api.records["peering/internet-exchanges"][0]["import_routing_policies"] == [policy["id"]]


def test_a_resume_after_an_interruption_creates_no_second_node(api: FakeDjangoRestApi) -> None:
    operations = _plan()
    _apply(_adapter(), operations[:3])

    _apply(_adapter(), operations[2:])

    assert {endpoint: len(api.records[endpoint]) for endpoint in ENDPOINTS} == {
        "peering/autonomous-systems": 1,
        "bgp/communities": 2,
        "bgp/routing-policies": 1,
        "peering/bgp-groups": 0,
        "peering/internet-exchanges": 1,
    }
    assert [request.method for request in api.writes()] == ["POST", "POST", "POST", "PATCH", "POST", "POST"]


def test_verify_finds_every_applied_operation_matching(api: FakeDjangoRestApi) -> None:
    operations = _plan()
    _apply(_adapter(), operations)
    writes = len(api.writes())

    reads = _adapter().read_planned_nodes(operations)

    assert {compare_planned_operation(operation, reads[operation.operation_id]) for operation in operations} == {
        "matches"
    }
    assert len(api.writes()) == writes


def test_an_update_patches_the_node_that_the_plan_recorded(api: FakeDjangoRestApi) -> None:
    node = api.add("peering/autonomous-systems", {"asn": 64500, "name": "Old name"})
    update = _operation(
        "update", "InfraAutonomousSystem", {"asn": 64500}, {"asn": 64500, "name": "New name"}, None, str(node["id"])
    )

    _apply(_adapter(), [update])

    assert api.records["peering/autonomous-systems"] == [{"id": node["id"], "asn": 64500, "name": "New name"}]
