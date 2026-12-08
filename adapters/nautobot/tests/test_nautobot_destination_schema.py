"""Nautobot reads its destination schema into the snapshot that Sync accepts, and stays a source adapter.

Nautobot publishes no OpenAPI document, so the fixture is written by hand in the shape that drf-spectacular generates
for Nautobot 3.3 (see `info.x-recorded` in the fixture). No test reads a live system.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import requests
from infrahub_sync_genericrestapi import http_client

from infrahub_sync import SyncConfig
from infrahub_sync.configuration.models import parse_configuration_package
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.models import build_runtime_models
from infrahub_sync_nautobot.adapter import NautobotAdapter, NautobotModel

HERE = Path(__file__).parent
DOCUMENT = json.loads((HERE / "fixtures" / "nautobot-handwritten-openapi.json").read_text(encoding="utf-8"))
CONFIGURATION: dict[str, Any] = {
    "name": "nautobot-schema-read",
    "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
    "destination": {
        "name": "nautobot",
        "settings": {"url": "https://nautobot.example.invalid", "token": "placeholder"},
    },
    "schema_mapping": [
        {
            "name": "LocationGeneric",
            "mapping": "dcim/locations",
            "identifiers": ["name"],
            "fields": [
                {"name": "name", "mapping": "name"},
                {"name": "description", "mapping": "description"},
                {"name": "asn", "mapping": "asn"},
                {"name": "status", "mapping": "status", "reference": "BuiltinStatus"},
                {"name": "parent", "mapping": "parent", "reference": "LocationGeneric"},
            ],
        },
        {
            "name": "BuiltinStatus",
            "mapping": "extras/statuses",
            "identifiers": ["name"],
            "fields": [{"name": "name", "mapping": "name"}],
        },
    ],
}


class _Session:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401, ARG002 - as requests
        self.calls.append((url, kwargs))
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(DOCUMENT).encode()
        response.url = url
        return response


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> _Session:
    current = _Session()
    monkeypatch.setattr(http_client.requests, "Session", lambda: current)
    return current


def _read() -> dict[str, Any]:
    package = parse_configuration_package({"format_version": 1, "configuration": CONFIGURATION})
    return NautobotAdapter.read_destination_schema(package, None)


def test_the_schema_is_read_from_the_nautobot_document_address(session: _Session) -> None:
    _read()

    url, kwargs = session.calls[0]
    assert url == "https://nautobot.example.invalid/api/swagger.json"
    assert kwargs["headers"]["Authorization"] == "Token placeholder"


def test_sync_normalizes_the_snapshot_and_builds_the_models(session: _Session) -> None:
    snapshot = _read()
    config = SyncConfig(**CONFIGURATION)

    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=NautobotModel
    )

    assert sorted(models) == ["BuiltinStatus", "LocationGeneric"]
    location = snapshot["LocationGeneric"]
    assert location["human_friendly_id"] == ["name__value"]
    assert location["relationships"]["status"]["cardinality"] == "one"
    assert location["relationships"]["status"]["optional"] is False
    assert location["relationships"]["parent"]["optional"] is True
    assert location["attributes"]["asn"]["kind"] == "Number"
    assert session.calls


def test_the_declaration_keeps_the_role_source_only() -> None:
    declaration = json.loads((HERE.parent / "infrahub-sync-adapter.json").read_text(encoding="utf-8"))

    assert declaration["roles"] == ["source"]
    assert "destination_schema_read" not in declaration
    assert declaration.get("destination_write_operations", []) == []
