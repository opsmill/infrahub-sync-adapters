"""NetBox reads its destination schema into the snapshot that Sync accepts, and stays a source adapter.

The fixture is `contrib/openapi.json` of NetBox 4.7.6, cut down to sites, prefixes and tenants
(`development/trim_openapi.py`). No test reads a live system; the read-only run against a NetBox instance waits for
the lead (`dev/specs/002-peeringmanager-destination/quickstart.md`).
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
from infrahub_sync_netbox.adapter import NetboxAdapter, NetboxModel

HERE = Path(__file__).parent
DOCUMENT = json.loads((HERE / "fixtures" / "netbox-4.7.6-openapi.json").read_text(encoding="utf-8"))


def _configuration(token: str = "placeholder") -> dict[str, Any]:  # noqa: S107 - a placeholder value
    return {
        "name": "netbox-schema-read",
        "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
        "destination": {"name": "netbox", "settings": {"url": "https://netbox.example.invalid", "token": token}},
        "schema_mapping": [
            {
                "name": "DcimSite",
                "mapping": "dcim/sites",
                "identifiers": ["name"],
                "fields": [
                    {"name": "name", "mapping": "name"},
                    {"name": "slug", "mapping": "slug"},
                    {"name": "status", "mapping": "status.value"},
                    {"name": "description", "mapping": "description"},
                    {"name": "tenant", "mapping": "tenant", "reference": "TenancyTenant"},
                ],
            },
            {
                "name": "IpamPrefix",
                "mapping": "ipam/prefixes",
                "identifiers": ["prefix"],
                "fields": [
                    {"name": "prefix", "mapping": "prefix"},
                    {"name": "status", "mapping": "status.value"},
                    {"name": "tenant", "mapping": "tenant", "reference": "TenancyTenant"},
                ],
            },
            {
                "name": "TenancyTenant",
                "mapping": "tenancy/tenants",
                "identifiers": ["name"],
                "fields": [{"name": "name", "mapping": "name"}, {"name": "slug", "mapping": "slug"}],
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


def _read(token: str = "placeholder") -> dict[str, Any]:  # noqa: S107 - a placeholder value
    package = parse_configuration_package({"format_version": 1, "configuration": _configuration(token)})
    return NetboxAdapter.read_destination_schema(package, None)


def test_the_schema_is_read_from_the_netbox_document_address(session: _Session) -> None:
    _read()

    url, kwargs = session.calls[0]
    assert url == "https://netbox.example.invalid/api/schema/"
    assert kwargs["params"] == {"format": "json"}
    assert kwargs["headers"]["Authorization"] == "Token placeholder"


def test_a_v2_token_is_sent_as_a_bearer_token(session: _Session) -> None:
    _read("nbt_placeholder.secret")

    assert session.calls[0][1]["headers"]["Authorization"] == "Bearer nbt_placeholder.secret"


def test_sync_normalizes_the_snapshot_and_builds_the_models(session: _Session) -> None:
    snapshot = _read()
    config = SyncConfig(**_configuration())

    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=NetboxModel
    )

    assert sorted(models) == ["DcimSite", "IpamPrefix", "TenancyTenant"]
    site = snapshot["DcimSite"]
    assert site["human_friendly_id"] == ["name__value"]
    assert site["attributes"]["status"]["kind"] == "Dropdown"
    assert "active" in site["attributes"]["status"]["choices"]
    assert site["relationships"]["tenant"] == {
        "peer": "TenancyTenant",
        "cardinality": "one",
        "optional": True,
        "kind": "Generic",
        "read_only": False,
    }
    assert session.calls


def test_the_declaration_keeps_the_role_source_only() -> None:
    declaration = json.loads((HERE.parent / "infrahub-sync-adapter.json").read_text(encoding="utf-8"))

    assert declaration["roles"] == ["source"]
    assert "destination_schema_read" not in declaration
    assert declaration.get("destination_write_operations", []) == []
