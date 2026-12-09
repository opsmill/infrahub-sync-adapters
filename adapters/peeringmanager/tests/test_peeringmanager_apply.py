"""The apply of the example writes to Peering Manager convergently, and `verify` reads what it wrote.

The API is an in-memory fake that answers like Django REST Framework (`infrahub_sync_djangorestapi.testing`), with
the answer shapes of the recorded 1.11.1 document: many-peer fields as lists of integer ids, foreign keys as nested
objects. These answers are built by hand from that document, not recorded from the demo.
"""

from __future__ import annotations

from typing import Any

import pytest
import requests
from diffsync import Adapter
from example_config import example_config, recorded_document
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi.openapi import snapshot_from_openapi
from infrahub_sync_djangorestapi.testing import FakeDjangoRestApi

from infrahub_sync import SyncAdapter
from infrahub_sync.plan.destination_check import compare_planned_operation
from infrahub_sync.plan.identity import operation_id
from infrahub_sync.plan.models import PlannedOperation, RelationshipReference
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.models import build_runtime_models
from infrahub_sync_peeringmanager.adapter import PeeringmanagerAdapter, PeeringmanagerModel

ENDPOINTS = (
    "peering/autonomous-systems",
    "bgp/communities",
    "bgp/routing-policies",
    "peering/bgp-groups",
    "peering/internet-exchanges",
)
REQUIRED = {"peering/internet-exchanges": frozenset({"local_autonomous_system"})}
"""What Peering Manager 1.11.1 requires on a create beyond its OpenAPI document (live run of 2026-12-09)."""
NESTED = {"peering/internet-exchanges": {"local_autonomous_system"}}
"""Properties that Peering Manager 1.11.1 reads as a nested object with `id`, as the demo answers them."""


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeDjangoRestApi:
    fake = FakeDjangoRestApi(page_size=2, required=REQUIRED, nested=NESTED)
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
    local_as = RelationshipReference(
        field="local_as", peer_kind="InfraAutonomousSystem", cardinality="one", peers=[{"asn": 64500}]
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
            [local_as, policies],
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
    assert api.records["peering/internet-exchanges"][0]["local_autonomous_system"] == 1


def test_an_internet_exchange_without_a_local_autonomous_system_is_refused(api: FakeDjangoRestApi) -> None:
    """Peering Manager 1.11.1 answers 400 on such a create, which the live run of 2026-12-09 met on resume."""
    exchange = _operation(
        "create", "InfraIXP", {"name": "Lonely IX"}, {"name": "Lonely IX", "slug": "lonely-ix", "status": "enabled"}
    )

    with pytest.raises(requests.HTTPError) as raised:
        _apply(_adapter(), [exchange])

    assert raised.value.response is not None
    assert raised.value.response.status_code == 400
    assert api.records["peering/internet-exchanges"] == []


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


def test_a_second_plan_with_no_source_change_holds_no_operation(api: FakeDjangoRestApi) -> None:
    """Load Peering Manager back after the apply, as a plan does, and diff it with the data the plan wrote.

    Peering Manager answers an empty text as `""` where the source holds `null`; the adapter reads it as `null`, so the
    diff holds no update (critique P1). The models are Sync's runtime models, built from the recorded document.
    """
    operations = _plan()
    _apply(_adapter(), operations)
    config = example_config()
    snapshot = snapshot_from_openapi(recorded_document(), config)
    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=PeeringmanagerModel
    )
    order = [entry.name for entry in config.schema_mapping]
    # Peering Manager answers the text properties that the plan left empty as `""`.
    for records in api.records.values():
        for record in records:
            for prop in ("description", "comments"):
                record.setdefault(prop, "")

    destination_class = type("LoadedPeeringManager", (PeeringmanagerAdapter,), {**models, "top_level": order})
    block = SyncAdapter(name="peeringmanager", settings={"url": "https://demo.peering-manager.net", "token": "t"})
    destination = destination_class(
        target="destination", adapter=block, config=config.model_copy(update={"destination": block})
    )
    destination.load()

    source_class = type("PlannedSource", (Adapter,), {**models, "top_level": order})
    source = source_class()
    for operation in operations:
        data: dict[str, Any] = dict(operation.payload or {})
        for reference in operation.relationships or ():
            keys = sorted(str(next(iter(peer.values()))) for peer in reference.peers)
            data[reference.field] = keys[0] if reference.cardinality == "one" else keys
        source.add(models[operation.kind](**data))

    diff = source.diff_to(destination)

    assert not diff.has_diffs(), diff.str()

    # The same comparison sees a change made in Peering Manager after the apply.
    api.records["peering/autonomous-systems"][0]["name"] = "Renamed in Peering Manager"
    reloaded = destination_class(
        target="destination", adapter=block, config=config.model_copy(update={"destination": block})
    )
    reloaded.load()
    assert source.diff_to(reloaded).has_diffs()


# --- Critique E9: a fake that applies only the filters and choices of the recorded document ----------------------


@pytest.fixture
def recorded_api(monkeypatch: pytest.MonkeyPatch) -> FakeDjangoRestApi:
    fake = FakeDjangoRestApi.from_document(
        recorded_document(), list(ENDPOINTS), page_size=2, required=REQUIRED, nested=NESTED
    )
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    return fake


def test_the_apply_of_the_example_against_the_recorded_filters_and_choices(recorded_api: FakeDjangoRestApi) -> None:
    operations = _plan()
    _apply(_adapter(), operations)

    _apply(_adapter(), operations)

    assert {endpoint: len(recorded_api.records[endpoint]) for endpoint in ENDPOINTS} == {
        "peering/autonomous-systems": 1,
        "bgp/communities": 2,
        "bgp/routing-policies": 1,
        "peering/bgp-groups": 0,
        "peering/internet-exchanges": 1,
    }
    reads = _adapter().read_planned_nodes(operations)
    assert {compare_planned_operation(operation, reads[operation.operation_id]) for operation in operations} == {
        "matches"
    }


def test_a_choice_that_peering_manager_does_not_list_is_refused_with_400(recorded_api: FakeDjangoRestApi) -> None:
    operation = _operation(
        "create",
        "InfraBGPCommunity",
        {"name": "odd"},
        {"name": "odd", "label": "Odd", "value": "64500:1", "community_type": "sideways"},
    )

    with pytest.raises(requests.HTTPError) as raised:
        _apply(_adapter(), [operation])

    assert raised.value.response is not None
    assert raised.value.response.status_code == 400
    assert recorded_api.records["bgp/communities"] == []


def test_a_filter_that_the_recorded_document_does_not_list_is_ignored(recorded_api: FakeDjangoRestApi) -> None:
    """The 1.11.1 document lists no `import_routing_policies` filter for BGP groups, so the fake ignores it."""
    recorded_api.add("peering/bgp-groups", {"name": "Group A", "slug": "group-a", "import_routing_policies": [1]})
    recorded_api.add("peering/bgp-groups", {"name": "Group B", "slug": "group-b", "import_routing_policies": [2]})

    answer = recorded_api.request(
        "GET", "https://demo.peering-manager.net/api/peering/bgp-groups/?import_routing_policies=1"
    )

    assert "import_routing_policies" not in recorded_api.filters["peering/bgp-groups"]
    assert answer.json()["count"] == 2
