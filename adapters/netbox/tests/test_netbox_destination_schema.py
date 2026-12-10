"""The class method `read_destination_schema` reads the NetBox schema from its OpenAPI document.

The document is the one that a local NetBox 4.7.1 (`netboxcommunity/netbox:v4.7-5.1.1`) served on 2026-12-10, cut down
to the endpoints of `examples/netbox_to_infrahub/config.yml` (`development/trim_openapi.py`). The tests read the
example with NetBox as the destination. No test reads a live system.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import requests
import yaml
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi.sync_configuration import parse_sync_configuration

from infrahub_sync import SyncConfig
from infrahub_sync.configuration.capabilities import DestinationSchemaReadError, destination_token
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.errors import UnsupportedSchemaSemanticsError
from infrahub_sync.runtime_schema.models import ATTRIBUTE_TYPE_DOMAIN, build_runtime_models
from infrahub_sync_netbox.adapter import NetboxAdapter, NetboxModel

HERE = Path(__file__).parent
EXAMPLE = HERE.parents[2] / "examples" / "netbox_to_infrahub" / "config.yml"
DOCUMENT = HERE / "fixtures" / "netbox-4.7.1-openapi.json"
URL = "https://netbox.example.invalid"
TOKEN = "nbt_placeholder.placeholder-secret"  # noqa: S105 - a test value


def _example_as_destination() -> dict[str, Any]:
    """The NetBox example, with Infrahub as the source and NetBox as the destination."""
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    data["source"] = {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}}
    data["destination"] = {"name": "netbox", "credential": "netbox-token", "settings": {"url": URL}}
    return data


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
    package = parse_sync_configuration({"format_version": 1, "configuration": data or _example_as_destination()})
    if token is None:
        return NetboxAdapter.read_destination_schema(package, None), session
    with destination_token(token):
        return NetboxAdapter.read_destination_schema(package, None), session


def test_the_document_is_read_once_from_the_schema_address_with_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _, session = _read(monkeypatch)

    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == f"{URL}/api/schema/"
    assert call["params"] == {"format": "json"}
    assert call["headers"]["Authorization"] == f"Token {TOKEN}"


def test_each_endpoint_of_the_example_gives_its_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, _ = _read(monkeypatch)

    assert sorted(snapshot) == sorted({entry["name"] for entry in _example_as_destination()["schema_mapping"]})


def _destination_data() -> dict[str, Any]:
    """A configuration written for NetBox as the destination, on endpoints of the example.

    The example itself is written for NetBox as a source: some of its fields are computed by transforms, such as
    `namespace_name`, and are no property of NetBox, so an identifier made of them cannot be modelled.
    """
    data = _example_as_destination()
    data["schema_mapping"] = [
        {"name": "BuiltinTag", "mapping": "extras.tags", "identifiers": ["name"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "slug", "mapping": "slug"},
                    {"name": "description", "mapping": "description"}]},
        {"name": "LocationSite", "mapping": "dcim.sites", "identifiers": ["name"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "slug", "mapping": "slug"},
                    {"name": "status", "mapping": "status"}, {"name": "facility", "mapping": "facility"},
                    {"name": "tags", "mapping": "tags", "reference": "BuiltinTag"}]},
        {"name": "LocationRack", "mapping": "dcim.racks", "identifiers": ["name", "site"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "height", "mapping": "u_height"},
                    {"name": "site", "mapping": "site", "reference": "LocationSite"}]},
        {"name": "OrganizationManufacturer", "mapping": "dcim.manufacturers", "identifiers": ["name"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "slug", "mapping": "slug"}]},
        {"name": "DcimDeviceType", "mapping": "dcim.device_types", "identifiers": ["model", "manufacturer"],
         "fields": [{"name": "model", "mapping": "model"}, {"name": "slug", "mapping": "slug"},
                    {"name": "full_depth", "mapping": "full_depth"},
                    {"name": "manufacturer", "mapping": "manufacturer", "reference": "OrganizationManufacturer"}]},
        {"name": "IpamVRF", "mapping": "ipam.vrfs", "identifiers": ["name"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "enforce_unique", "mapping": "enforce_unique"}]},
        {"name": "IpamPrefix", "mapping": "ipam.prefixes", "identifiers": ["prefix", "vrf"],
         "fields": [{"name": "prefix", "mapping": "prefix"}, {"name": "status", "mapping": "status"},
                    {"name": "vrf", "mapping": "vrf", "reference": "IpamVRF"}]},
    ]  # fmt: skip
    return data


def test_sync_normalizes_the_snapshot_and_builds_a_model_for_each_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _destination_data()
    snapshot, _ = _read(monkeypatch, data=data)

    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=SyncConfig(**data), model_base=NetboxModel
    )

    assert sorted(models) == sorted(entry["name"] for entry in data["schema_mapping"])
    assert sorted(models) == sorted(snapshot)


SYNC_HAS_FLOAT = "Float" in ATTRIBUTE_TYPE_DOMAIN
"""Whether the Sync on the path models the kind `Float` (Sync branch `feat/float-attribute-type`; spec 003, plan D5)."""


def _position_data() -> dict[str, Any]:
    """NetBox as the destination of devices, with `position`, a decimal (`type: number, format: double`)."""
    data = _example_as_destination()
    data["schema_mapping"] = [
        {"name": "DcimDevice", "mapping": "dcim.devices", "identifiers": ["name"],
         "fields": [{"name": "name", "mapping": "name"}, {"name": "position", "mapping": "position"}]},
    ]  # fmt: skip
    return data


def test_the_rack_position_of_a_device_is_read_as_a_float(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, _ = _read(monkeypatch, data=_position_data())

    assert snapshot["DcimDevice"]["attributes"]["position"]["kind"] == "Float"


@pytest.mark.skipif(not SYNC_HAS_FLOAT, reason="the Sync on PYTHONPATH has no `Float` in ATTRIBUTE_TYPE_DOMAIN yet")
def test_sync_models_the_rack_position_as_a_float(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _position_data()
    snapshot, _ = _read(monkeypatch, data=data)

    model = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=SyncConfig(**data), model_base=NetboxModel
    )["DcimDevice"]

    # A half rack unit, as NetBox accepts it (`minimum: 0.5`).
    device = model.model_validate({"name": "device-1", "position": 1.5})
    assert getattr(device, "position") == pytest.approx(1.5)  # noqa: B009 - a field of a model built at run time


@pytest.mark.skipif(SYNC_HAS_FLOAT, reason="the Sync on PYTHONPATH models `Float`")
def test_a_sync_without_float_refuses_the_rack_position(monkeypatch: pytest.MonkeyPatch) -> None:
    data = _position_data()
    snapshot, _ = _read(monkeypatch, data=data)

    with pytest.raises(UnsupportedSchemaSemanticsError, match="Float"):
        build_runtime_models(
            snapshot=normalize_destination_schema(snapshot), configuration=SyncConfig(**data), model_base=NetboxModel
        )


def test_the_kinds_carry_what_netbox_states(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot, _ = _read(monkeypatch)

    site = snapshot["LocationSite"]
    assert site["human_friendly_id"] == ["name__value"]
    assert site["attributes"]["status"]["kind"] == "Dropdown"
    assert site["relationships"]["tags"]["cardinality"] == "many"
    assert snapshot["LocationRack"]["relationships"]["site"]["peer"] == "LocationSite"


@pytest.mark.parametrize(
    ("mapping", "kept"),
    [
        ("dcim.device_types", True),  # pynetbox turns `_` into `-`, as the source reads it
        ("dcim.device-types", True),
        ("dcim/device-types", True),
        ("dcim.unknown", False),
    ],
)
def test_a_mapping_names_the_endpoint_as_pynetbox_does(
    monkeypatch: pytest.MonkeyPatch, mapping: str, *, kept: bool
) -> None:
    data = _example_as_destination()
    data["schema_mapping"] = [
        {"name": "DcimDeviceType", "mapping": mapping, "identifiers": ["model"], "fields": [{"name": "model"}]}
    ]

    snapshot, _ = _read(monkeypatch, data=data)

    assert ("DcimDeviceType" in snapshot) is kept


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
    monkeypatch.setenv("NETBOX_ADDRESS", "https://elsewhere.example.invalid")
    monkeypatch.setenv("NETBOX_URL", "https://elsewhere.example.invalid")
    data = _example_as_destination()
    data["destination"]["settings"] = {}

    with pytest.raises(DestinationSchemaReadError) as raised:
        _read(monkeypatch, data=data)

    assert raised.value.reason == "unconfigured"
