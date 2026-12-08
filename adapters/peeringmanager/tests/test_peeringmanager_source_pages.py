"""Peering Manager as a source reads every page of each list, and reads many-peer fields given as lists of ids.

Before version 1.2.0 the adapter read only the first page of a list and left the other records out.
"""

from __future__ import annotations

import pytest
from infrahub_sync_genericrestapi import http_client
from infrahub_sync_genericrestapi.testing import PROXY_ADDRESS, FakeDjangoRestApi

from infrahub_sync import SyncAdapter, SyncConfig
from infrahub_sync_peeringmanager.adapter import PeeringmanagerAdapter

MAPPING = [
    {
        "name": "InfraAutonomousSystem",
        "mapping": "peering/autonomous-systems",
        "identifiers": ["asn"],
        "fields": [{"name": "asn", "mapping": "asn"}, {"name": "name", "mapping": "name"}],
    }
]


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeDjangoRestApi:
    fake = FakeDjangoRestApi(page_size=50)
    monkeypatch.setattr(http_client.requests, "Session", lambda: fake)
    return fake


def _source() -> PeeringmanagerAdapter:
    block = SyncAdapter(name="peeringmanager", settings={"url": "https://pm.example.invalid", "token": "placeholder"})
    config = SyncConfig.model_validate(
        {
            "name": "from-peering-manager",
            "source": block.model_dump(),
            "destination": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
            "schema_mapping": MAPPING,
        }
    )
    return PeeringmanagerAdapter(target="source", adapter=block, config=config)


def test_a_list_of_three_pages_is_read_in_full(api: FakeDjangoRestApi) -> None:
    for number in range(120):
        api.add("peering/autonomous-systems", {"asn": 64500 + number, "name": f"AS{number}"})
    source = _source()

    records = source.list_records("InfraAutonomousSystem", source.config.schema_mapping[0])

    assert len(records) == 120
    assert len(api.received) == 3


def test_the_pages_are_read_from_the_configured_host_only(api: FakeDjangoRestApi) -> None:
    for number in range(60):
        api.add("peering/autonomous-systems", {"asn": 64500 + number, "name": f"AS{number}"})
    source = _source()

    source.list_records("InfraAutonomousSystem", source.config.schema_mapping[0])

    assert {request.host for request in api.received} == {"pm.example.invalid"}
    assert not PROXY_ADDRESS.endswith("pm.example.invalid")
