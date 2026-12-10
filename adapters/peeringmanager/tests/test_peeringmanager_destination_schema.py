"""The schema read of the recorded Peering Manager 1.11.1 document gives a snapshot that Sync accepts.

The document is the one that the public demo served on 2026-12-08, cut down to the endpoints of the example
(`development/trim_openapi.py`). No test reads a live system.
"""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING, Any

import requests
from example_config import example_config, example_data, recorded_document
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi.sync_configuration import parse_sync_configuration

from infrahub_sync import SyncConfig
from infrahub_sync.configuration.capabilities import destination_token
from infrahub_sync.plan.keying import writable_convergence_reason
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.models import build_runtime_models
from infrahub_sync.runtime_schema.projection import compute_consumed_schema_fingerprint
from infrahub_sync_peeringmanager.adapter import PeeringmanagerAdapter, PeeringmanagerModel

if TYPE_CHECKING:
    import pytest

TOKEN = "placeholder-token"  # noqa: S105 - a test value


class _Session:
    def __init__(self, document: dict[str, Any]) -> None:
        self.document = document
        self.urls: list[str] = []

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401, ARG002 - as requests
        self.urls.append(url)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(self.document).encode()
        response.url = url
        return response


def _read(monkeypatch: pytest.MonkeyPatch, document: dict[str, Any], data: dict[str, Any] | None = None) -> Any:  # noqa: ANN401
    session = _Session(document)
    monkeypatch.setattr(http_client.requests, "Session", lambda: session)
    package = parse_sync_configuration({"format_version": 1, "configuration": data or example_data()})
    with destination_token(TOKEN):
        snapshot = PeeringmanagerAdapter.read_destination_schema(package, None)
    return snapshot, session


def test_the_schema_is_read_from_the_peering_manager_document_address(monkeypatch: pytest.MonkeyPatch) -> None:
    _, session = _read(monkeypatch, recorded_document())

    assert session.urls == ["https://demo.peering-manager.net/api/schema/"]


def test_sync_normalizes_the_snapshot_and_builds_a_model_for_each_mapping_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot, _ = _read(monkeypatch, recorded_document())
    config = example_config()

    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=PeeringmanagerModel
    )

    assert sorted(models) == sorted(entry.name for entry in config.schema_mapping)


def test_every_identifier_of_the_example_can_be_written(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, _ = _read(monkeypatch, recorded_document())
    normalized = normalize_destination_schema(snapshot)

    for entry in example_config().schema_mapping:
        node = normalized.kinds[entry.name]
        reason = writable_convergence_reason(
            node=node, identity_fields=entry.identifiers or [], schemas=normalized.kinds
        )
        assert reason is None, (entry.name, reason)


def test_a_property_that_peering_manager_computes_is_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    data = example_data()
    data["schema_mapping"].append(
        {
            "name": "InfraIXPConnection",
            "mapping": "net/connections",
            "identifiers": ["name"],
            "fields": [{"name": "name", "mapping": "name"}, {"name": "vlan", "mapping": "vlan"}],
        }
    )
    snapshot, _ = _read(monkeypatch, recorded_document(), data)
    normalized = normalize_destination_schema(snapshot)
    connection = normalized.kinds["InfraIXPConnection"]

    assert snapshot["InfraIXPConnection"]["attributes"]["name"]["read_only"] is True
    assert writable_convergence_reason(node=connection, identity_fields=["name"], schemas=normalized.kinds) is not None


def test_the_fingerprint_changes_when_a_mapped_property_of_peering_manager_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = example_config()
    before, _ = _read(monkeypatch, recorded_document())
    changed = copy.deepcopy(recorded_document())
    # Peering Manager stops accepting `affiliated` in a write: the attribute becomes read-only.
    del changed["components"]["schemas"]["WritableAutonomousSystemRequest"]["properties"]["affiliated"]
    after, _ = _read(monkeypatch, changed)
    unchanged, _ = _read(monkeypatch, recorded_document())

    def fingerprint(snapshot: dict[str, Any]) -> str:
        return compute_consumed_schema_fingerprint(
            configuration=config, snapshot=normalize_destination_schema(snapshot)
        )

    assert fingerprint(before) != fingerprint(after)
    assert fingerprint(before) == fingerprint(unchanged)


def test_the_example_maps_every_property_that_peering_manager_requires() -> None:
    document = recorded_document()
    schemas = document["components"]["schemas"]
    for entry in SyncConfig(**example_data()).schema_mapping:
        post = document["paths"][f"/api/{entry.mapping}/"]["post"]
        reference = post["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        required = set(schemas[reference.rsplit("/", 1)[-1]].get("required", []))
        mapped = {(field.mapping or field.name).split(".")[0] for field in entry.fields}
        assert required <= mapped, (entry.name, required - mapped)
