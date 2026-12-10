"""The class method `read_destination_schema` reads the Nautobot schema from its OpenAPI document.

The document is the one that a local Nautobot 3.3.0 (`networktocode/nautobot:3.3.0-py3.12`) served at
`/api/swagger.json` on 2026-12-10, cut down to the endpoints of the `nautobot-v2_to_infrahub` example of Sync
(`development/trim_openapi.py`). Nautobot writes its paths without `/api` (`servers: [{"url": "/api"}]`). No test reads
a live system.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import requests
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi.sync_configuration import parse_sync_configuration

from infrahub_sync import SyncConfig
from infrahub_sync.configuration.capabilities import DestinationSchemaReadError, destination_token
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.models import build_runtime_models
from infrahub_sync_nautobot.adapter import NautobotAdapter, NautobotModel

DOCUMENT = Path(__file__).parent / "fixtures" / "nautobot-3.3.0-openapi.json"
EXAMPLE_ENDPOINTS = [
    # The endpoints of `examples/nautobot-v2_to_infrahub/config.yml` of Sync, as its mapping entries name them.
    "extras.tags", "extras.roles", "extras.statuses", "tenancy.tenant-groups", "tenancy.tenants",
    "dcim.location-types", "dcim.locations", "dcim.racks", "dcim.manufacturers", "dcim.platforms",
    "dcim.device-types", "dcim.devices", "circuits.providers", "circuits.provider-networks", "circuits.circuit-types",
    "circuits.circuits", "ipam.namespaces", "ipam.route-targets", "ipam.vrfs", "ipam.vlan-groups", "ipam.vlans",
    "ipam.prefixes", "ipam.ip-addresses", "dcim.interfaces", "dcim.front-ports", "dcim.rear-ports",
]  # fmt: skip
PLUGIN_ENDPOINT = "plugins.bgp.autonomous-systems"
"""The example's endpoint of the BGP app, which the recorded Nautobot does not have installed."""
URL = "https://nautobot.example.invalid"
TOKEN = "placeholder-token"  # noqa: S105 - a test value


def _data() -> dict[str, Any]:
    """Nautobot as the destination, with its endpoints named as the source names them."""
    return {
        "name": "to-nautobot",
        "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
        "destination": {"name": "nautobot", "credential": "nautobot-token", "settings": {"url": URL}},
        "schema_mapping": [
            {
                "name": "LocationGeneric",
                "mapping": "dcim.locations",
                "identifiers": ["name"],
                "fields": [
                    {"name": "name", "mapping": "name"},
                    {"name": "asn", "mapping": "asn"},
                    {"name": "status", "mapping": "status", "reference": "BuiltinStatus"},
                    {"name": "parent", "mapping": "parent", "reference": "LocationGeneric"},
                    {"name": "location_type", "mapping": "location_type", "reference": "ChoiceLocationType"},
                    {"name": "tags", "mapping": "tags", "reference": "BuiltinTag"},
                ],
            },
            {
                "name": "BuiltinStatus",
                "mapping": "extras.statuses",
                "identifiers": ["name"],
                "fields": [{"name": "name", "mapping": "name"}],
            },
            {
                "name": "ChoiceLocationType",
                "mapping": "dcim.location-types",
                "identifiers": ["name"],
                "fields": [{"name": "name", "mapping": "name"}, {"name": "nestable", "mapping": "nestable"}],
            },
            {
                "name": "BuiltinTag",
                "mapping": "extras.tags",
                "identifiers": ["name"],
                "fields": [{"name": "name", "mapping": "name"}, {"name": "color", "mapping": "color"}],
            },
            {
                "name": "OrganizationManufacturer",
                "mapping": "dcim.manufacturers",
                "identifiers": ["name"],
                "fields": [{"name": "name", "mapping": "name"}],
            },
            {
                "name": "ChoiceDeviceType",
                "mapping": "dcim.device_types",
                "identifiers": ["model", "manufacturer"],
                "fields": [
                    {"name": "model", "mapping": "model"},
                    {"name": "manufacturer", "mapping": "manufacturer", "reference": "OrganizationManufacturer"},
                ],
            },
        ],
    }


def _document() -> dict[str, Any]:
    return json.loads(DOCUMENT.read_text(encoding="utf-8"))


class _Session:
    """Answers each request with `answer`: a document, an HTTP status, or an exception to raise."""

    def __init__(self, answer: Any) -> None:  # noqa: ANN401 - see the docstring
        self.answer = answer
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401 - as requests
        self.calls.append({"method": method, "url": url, **kwargs})
        if isinstance(self.answer, Exception):
            raise self.answer
        response = requests.Response()
        response.url = url
        if isinstance(self.answer, int):
            response.status_code = self.answer
            response._content = b'{"detail": "refused"}'
        else:
            response.status_code = 200
            response._content = json.dumps(self.answer).encode()
        return response


def _read(
    monkeypatch: pytest.MonkeyPatch,
    answer: Any = None,  # noqa: ANN401 - see `_Session`
    data: dict[str, Any] | None = None,
    token: str | None = TOKEN,
) -> tuple[dict[str, Any], _Session]:
    session = _Session(_document() if answer is None else answer)
    monkeypatch.setattr(http_client.requests, "Session", lambda: session)
    package = parse_sync_configuration({"format_version": 1, "configuration": data or _data()})
    if token is None:
        return NautobotAdapter.read_destination_schema(package, None), session
    with destination_token(token):
        return NautobotAdapter.read_destination_schema(package, None), session


def test_the_document_is_read_once_from_swagger_json_with_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _, session = _read(monkeypatch)

    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == f"{URL}/api/swagger.json"
    assert not call["params"]
    assert call["headers"]["Authorization"] == f"Token {TOKEN}"


def test_sync_normalizes_the_snapshot_and_builds_a_model_for_each_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, _ = _read(monkeypatch)

    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=SyncConfig(**_data()), model_base=NautobotModel
    )

    names = sorted(entry["name"] for entry in _data()["schema_mapping"])
    assert sorted(snapshot) == names
    assert sorted(models) == names
    location = snapshot["LocationGeneric"]
    assert location["human_friendly_id"] == ["name__value"]
    assert location["relationships"]["status"]["optional"] is False
    assert location["relationships"]["location_type"]["optional"] is False
    assert location["relationships"]["tags"]["cardinality"] == "many"
    assert location["attributes"]["asn"]["kind"] == "Number"
    assert snapshot["ChoiceLocationType"]["attributes"]["nestable"]["kind"] == "Boolean"


@pytest.mark.parametrize(
    ("mapping", "kept"),
    [
        *[(endpoint, True) for endpoint in EXAMPLE_ENDPOINTS],
        (PLUGIN_ENDPOINT, False),
        ("dcim.location_types", True),  # pynautobot turns `_` into `-`, as the source reads it
        ("dcim/locations", True),
        ("dcim.unknown", False),
    ],
)
def test_a_mapping_names_the_endpoint_as_pynautobot_does(
    monkeypatch: pytest.MonkeyPatch, mapping: str, *, kept: bool
) -> None:
    data = _data()
    data["schema_mapping"] = [
        {"name": "LocationGeneric", "mapping": mapping, "identifiers": ["name"], "fields": [{"name": "name"}]}
    ]

    snapshot, _ = _read(monkeypatch, data=data)

    assert ("LocationGeneric" in snapshot) is kept


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (401, "unauthorized"),
        (403, "forbidden"),
        (500, "unreachable"),
        (requests.ConnectionError("refused"), "unreachable"),
        (requests.Timeout("slow"), "timeout"),
        ({"not": "a document"}, "invalid"),
    ],
)
def test_a_failed_read_has_the_reason_of_the_djangorestapi_reader(
    monkeypatch: pytest.MonkeyPatch,
    answer: Any,  # noqa: ANN401 - see `_Session`
    reason: str,
) -> None:
    with pytest.raises(DestinationSchemaReadError) as raised:
        _read(monkeypatch, answer)

    assert raised.value.reason == reason
    assert TOKEN not in str(raised.value)
    assert URL not in str(raised.value)


def test_a_stored_credential_whose_token_was_not_given_is_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(DestinationSchemaReadError) as raised:
        _read(monkeypatch, token=None)

    assert raised.value.reason == "credentials"


def test_the_address_comes_from_the_destination_block_and_never_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NAUTOBOT_ADDRESS", "https://elsewhere.example.invalid")
    monkeypatch.setenv("NAUTOBOT_URL", "https://elsewhere.example.invalid")
    data = _data()
    data["destination"]["settings"] = {}

    with pytest.raises(DestinationSchemaReadError) as raised:
        _read(monkeypatch, data=data)

    assert raised.value.reason == "unconfigured"
