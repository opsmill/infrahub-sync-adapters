"""The OpenAPI reader builds the snapshot that Sync normalizes, and the schema-read method refuses as Sync expects."""

from __future__ import annotations

import ast
import copy
import importlib
import json
from pathlib import Path
from typing import Any

import pytest
import requests
from openapi_documents import DOCUMENT, REF, configuration

import infrahub_sync_djangorestapi
from infrahub_sync import SyncConfig
from infrahub_sync.configuration.capabilities import DestinationSchemaReadError, destination_token
from infrahub_sync.runtime_schema.domain import normalize_destination_schema
from infrahub_sync.runtime_schema.errors import UnsupportedSchemaSemanticsError
from infrahub_sync.runtime_schema.models import build_runtime_models
from infrahub_sync_djangorestapi import http_client
from infrahub_sync_djangorestapi import openapi as openapi_module
from infrahub_sync_djangorestapi.adapter import DjangorestapiModel
from infrahub_sync_djangorestapi.openapi import (
    OpenApiDocumentError,
    OpenApiSchemaReadMixin,
    empty_value,
    snapshot_from_openapi,
)
from infrahub_sync_djangorestapi.sync_configuration import parse_sync_configuration

TOKEN = "placeholder-token"  # noqa: S105 - a test value


def _snapshot() -> dict[str, Any]:
    return snapshot_from_openapi(DOCUMENT, SyncConfig(**configuration()))


def test_each_mapped_endpoint_becomes_a_kind_named_by_the_mapping() -> None:
    assert sorted(_snapshot()) == ["TestRouter", "TestSite", "TestTag"]


def test_attribute_kinds_come_from_the_request_and_the_response() -> None:
    attributes = _snapshot()["TestSite"]["attributes"]

    assert {name: member["kind"] for name, member in attributes.items()} == {
        "asns": "List",
        "code": "Text",
        "contact": "Email",
        "data": "JSON",
        "enabled": "Boolean",
        "family": "Number",
        "homepage": "URL",
        "kind": "Dropdown",
        "label": "Text",
        "latitude": "Float",
        "loopback": "IPHost",
        "name": "Text",
        "opened": "DateTime",
        "routers": "Number",
        "status": "Dropdown",
    }
    assert attributes["status"]["choices"] == ["active", "planned"]
    assert attributes["kind"]["choices"] == ["active", "planned"]
    assert attributes["kind"]["optional"] is True
    assert attributes["enabled"]["default_value"] is True


def test_required_writable_and_read_only_properties() -> None:
    attributes = _snapshot()["TestSite"]["attributes"]

    assert (attributes["name"]["optional"], attributes["name"]["read_only"]) == (False, False)
    assert (attributes["code"]["optional"], attributes["code"]["read_only"]) == (False, False)
    assert (attributes["label"]["optional"], attributes["label"]["read_only"]) == (True, True)
    assert (attributes["routers"]["optional"], attributes["routers"]["read_only"]) == (True, True)
    assert all(member["unique"] is False for member in attributes.values())


def test_a_field_that_the_document_does_not_describe_is_left_out() -> None:
    assert "missing" not in _snapshot()["TestSite"]["attributes"]


def test_references_become_relationships_with_their_cardinality() -> None:
    site = _snapshot()["TestSite"]["relationships"]
    router = _snapshot()["TestRouter"]["relationships"]

    assert site["tags"] == {
        "peer": "TestTag",
        "cardinality": "many",
        "optional": True,
        "kind": "Generic",
        "read_only": False,
    }
    assert site["router"]["cardinality"] == "one"
    assert site["router"]["optional"] is True
    assert router["site"]["cardinality"] == "one"
    assert router["site"]["optional"] is True


def test_identity_paths_follow_the_identifiers_across_a_peer() -> None:
    snapshot = _snapshot()

    assert snapshot["TestSite"]["human_friendly_id"] == ["name__value"]
    assert snapshot["TestRouter"]["human_friendly_id"] == ["hostname__value", "site__name__value"]
    assert all(kind["uniqueness_constraints"] == [] for kind in snapshot.values())


def test_a_cycle_of_identifiers_ends_with_the_bare_field() -> None:
    data = configuration()
    data["schema_mapping"][0]["identifiers"] = ["router"]

    snapshot = snapshot_from_openapi(DOCUMENT, SyncConfig(**data))

    assert snapshot["TestRouter"]["human_friendly_id"] == ["hostname__value", "site__router"]
    assert snapshot["TestSite"]["human_friendly_id"] == ["router__hostname__value", "router__site"]


def test_the_same_document_and_configuration_give_an_equal_snapshot() -> None:
    reordered = copy.deepcopy(DOCUMENT)
    reordered["paths"] = dict(reversed(list(reordered["paths"].items())))

    assert snapshot_from_openapi(reordered, SyncConfig(**configuration())) == _snapshot()


def test_sync_normalizes_the_snapshot_and_refuses_only_mapped_kinds_outside_its_table() -> None:
    normalized = normalize_destination_schema(_snapshot())
    config = SyncConfig(**configuration())

    with pytest.raises(UnsupportedSchemaSemanticsError, match=r"Float|JSON"):
        build_runtime_models(snapshot=normalized, configuration=config, model_base=DjangorestapiModel)

    data = configuration()
    data["schema_mapping"][0]["fields"] = [
        field for field in data["schema_mapping"][0]["fields"] if field["name"] not in {"latitude", "data"}
    ]
    trimmed = SyncConfig(**data)
    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot_from_openapi(DOCUMENT, trimmed)),
        configuration=trimmed,
        model_base=DjangorestapiModel,
    )
    assert sorted(models) == ["TestRouter", "TestSite", "TestTag"]


@pytest.mark.parametrize("document", [[], {"openapi": "2.0", "paths": {}}, {"swagger": "2.0"}, {"openapi": "3.0.3"}])
def test_a_document_that_is_not_openapi_3_is_refused(document: Any) -> None:  # noqa: ANN401 - any JSON value
    with pytest.raises(OpenApiDocumentError):
        snapshot_from_openapi(document, SyncConfig(**configuration()))


# --- The schema-read class method ----------------------------------------------------------------------------


class _Reader(OpenApiSchemaReadMixin):
    schema_document_path = "schema/"


# A request component whose `required` list holds an object: reading it raises `TypeError` inside the reader, which
# the schema read must still report as `DestinationSchemaReadError` (critique E2).
_MALFORMED: dict[str, Any] = {
    "openapi": "3.0.3",
    "paths": {
        "/api/net/sites/": {
            "post": {"requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/S"}}}}}
        }
    },
    "components": {"schemas": {"S": {"type": "object", "required": [{"name": True}], "properties": {}}}},
}


def test_a_malformed_document_fails_inside_the_reader() -> None:
    with pytest.raises(TypeError):
        snapshot_from_openapi(_MALFORMED, SyncConfig(**configuration()))


class _Session:
    """Answers the schema request with `status` and `body`, or raises `error`; records each request."""

    def __init__(self, status: int = 200, body: Any = None, error: Exception | None = None) -> None:  # noqa: ANN401
        self.status = status
        self.body = DOCUMENT if body is None else body
        self.error = error
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401 - as requests
        self.calls.append((url, kwargs))
        if self.error is not None:
            raise self.error
        response = requests.Response()
        response.status_code = self.status
        response._content = self.body if isinstance(self.body, bytes) else __import__("json").dumps(self.body).encode()
        response.url = url
        return response


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> _Session:
    current = _Session()
    monkeypatch.setattr(http_client.requests, "Session", lambda: current)
    return current


def _package(**destination: Any) -> Any:  # noqa: ANN401 - a configuration package
    return parse_sync_configuration({"format_version": 1, "configuration": configuration(**destination)})


def test_the_schema_is_read_from_the_document_address_with_the_token_of_the_settings(session: _Session) -> None:
    snapshot = _Reader.read_destination_schema(_package(), None)

    assert sorted(snapshot) == ["TestRouter", "TestSite", "TestTag"]
    url, kwargs = session.calls[0]
    assert url == "https://target.example.invalid/api/schema/"
    assert kwargs["params"] == {"format": "json"}
    assert kwargs["headers"]["Authorization"] == "Token placeholder"


def test_a_stored_credential_reads_the_token_that_sync_gives(session: _Session) -> None:
    package = _package(credential="target-credential", settings={"url": "https://target.example.invalid"})

    with destination_token(TOKEN):
        _Reader.read_destination_schema(package, None)

    assert session.calls[0][1]["headers"]["Authorization"] == f"Token {TOKEN}"


def test_a_stored_credential_without_a_given_token_is_refused_before_any_request(session: _Session) -> None:
    package = _package(credential="target-credential", settings={"url": "https://target.example.invalid"})

    with pytest.raises(DestinationSchemaReadError) as raised:
        _Reader.read_destination_schema(package, None)

    assert raised.value.reason == "credentials"
    assert session.calls == []


def test_a_token_given_as_none_reads_without_a_token(session: _Session) -> None:
    package = _package(credential="target-credential", settings={"url": "https://target.example.invalid"})

    with destination_token(None):
        _Reader.read_destination_schema(package, None)

    assert "Authorization" not in session.calls[0][1]["headers"]


def test_the_environment_is_never_read(session: _Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GENERICRESTAPI_TOKEN", "ambient-token")
    monkeypatch.setenv("GENERICRESTAPI_URL", "https://ambient.example.invalid")

    _Reader.read_destination_schema(_package(settings={"url": "https://target.example.invalid"}), None)

    url, kwargs = session.calls[0]
    assert url.startswith("https://target.example.invalid/")
    assert "Authorization" not in kwargs["headers"]


def test_a_destination_without_an_address_is_unconfigured(session: _Session) -> None:
    with pytest.raises(DestinationSchemaReadError) as raised:
        _Reader.read_destination_schema(_package(settings={}), None)

    assert raised.value.reason == "unconfigured"
    assert session.calls == []


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (_Session(status=401), "unauthorized"),
        (_Session(status=403), "forbidden"),
        (_Session(status=500), "unreachable"),
        (_Session(status=404), "unreachable"),
        (_Session(error=requests.ConnectionError("pm.example.invalid refused")), "unreachable"),
        (_Session(error=requests.Timeout("pm.example.invalid timed out")), "timeout"),
        (_Session(body=b"<html>login</html>"), "invalid"),
        (_Session(body={"swagger": "2.0"}), "invalid"),
        (_Session(body=_MALFORMED), "invalid"),
    ],
)
def test_a_failed_read_is_classified_with_a_message_of_type_names_only(
    monkeypatch: pytest.MonkeyPatch, answer: _Session, reason: str
) -> None:
    monkeypatch.setattr(http_client.requests, "Session", lambda: answer)

    with pytest.raises(DestinationSchemaReadError) as raised:
        _Reader.read_destination_schema(_package(), None)

    assert raised.value.reason == reason
    assert "example.invalid" not in str(raised.value)
    assert "placeholder" not in str(raised.value)
    assert "html" not in str(raised.value)


def test_a_stored_credential_with_basic_authentication_is_refused_before_any_request(session: _Session) -> None:
    package = _package(
        credential="target-credential", settings={"url": "https://target.example.invalid", "auth_method": "basic"}
    )

    with destination_token(TOKEN), pytest.raises(DestinationSchemaReadError) as raised:
        _Reader.read_destination_schema(package, None)

    assert raised.value.reason == "credentials"
    assert session.calls == []


# --- Documents of other Django REST Framework tools ------------------------------------------------------------
#
# NetBox and Nautobot are not destinations in this version: their schema read comes later, once Sync accepts a
# `directory` source (spec 001 FR-008), and will fetch the document with `pynetbox.Api.openapi()` and
# `pynautobot.Api.openapi()`. These tests check now that the reader translates their documents.

FIXTURES = Path(__file__).parent / "fixtures"


def _tool_configuration(name: str, mapping: list[dict[str, Any]]) -> SyncConfig:
    return SyncConfig.model_validate(
        {
            "name": f"{name}-schema",
            "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
            "destination": {"name": name, "settings": {"url": "https://tool.example.invalid"}},
            "schema_mapping": mapping,
        }
    )


def test_the_netbox_document_gives_a_snapshot_that_sync_accepts() -> None:
    document = json.loads((FIXTURES / "netbox-4.7.6-openapi.json").read_text(encoding="utf-8"))
    config = _tool_configuration(
        "netbox",
        [
            {
                "name": "DcimSite",
                "mapping": "dcim/sites",
                "identifiers": ["name"],
                "fields": [
                    {"name": "name", "mapping": "name"},
                    {"name": "slug", "mapping": "slug"},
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
    )

    snapshot = snapshot_from_openapi(document, config)
    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=DjangorestapiModel
    )

    assert sorted(models) == ["DcimSite", "TenancyTenant"]
    assert snapshot["DcimSite"]["attributes"]["status"]["kind"] == "Dropdown"
    assert snapshot["DcimSite"]["relationships"]["tenant"]["cardinality"] == "one"


def test_the_nautobot_document_gives_a_snapshot_that_sync_accepts() -> None:
    document = json.loads((FIXTURES / "nautobot-handwritten-openapi.json").read_text(encoding="utf-8"))
    config = _tool_configuration(
        "nautobot",
        [
            {
                "name": "LocationGeneric",
                "mapping": "dcim/locations",
                "identifiers": ["name"],
                "fields": [
                    {"name": "name", "mapping": "name"},
                    {"name": "asn", "mapping": "asn"},
                    {"name": "status", "mapping": "status", "reference": "BuiltinStatus"},
                    {"name": "parent", "mapping": "parent", "reference": "LocationGeneric"},
                ],
            },
            {
                "name": "BuiltinStatus",
                "mapping": "extras/statuses",
                "identifiers": ["name"],
                "fields": [{"name": "name"}],
            },
        ],
    )

    snapshot = snapshot_from_openapi(document, config)
    models = build_runtime_models(
        snapshot=normalize_destination_schema(snapshot), configuration=config, model_base=DjangorestapiModel
    )

    assert sorted(models) == ["BuiltinStatus", "LocationGeneric"]
    assert snapshot["LocationGeneric"]["relationships"]["status"]["optional"] is False
    assert snapshot["LocationGeneric"]["attributes"]["asn"]["kind"] == "Number"


# --- Review findings 1, 2, 5 and 6 -----------------------------------------------------------------------------


class _RuntimeReader(OpenApiSchemaReadMixin):
    schema_document_path = "schema/"
    schema_default_settings = {  # noqa: RUF012 - a class attribute of the test
        "api_endpoint": "/api",
        "auth_method": "token",
        "url_env_vars": ["TOOL_URL"],
        "token_env_vars": ["TOOL_TOKEN"],
        "username_env_vars": ["TOOL_USERNAME"],
        "password_env_vars": ["TOOL_PASSWORD"],
    }


def test_basic_authentication_from_the_settings_is_used_for_the_read(session: _Session) -> None:
    package = _package(
        settings={"url": "https://target.example.invalid", "auth_method": "basic", "username": "u", "password": "p"}
    )

    _RuntimeReader.read_destination_schema(package, None)

    kwargs = session.calls[0][1]
    assert kwargs["auth"] == ("u", "p")
    assert "Authorization" not in kwargs["headers"]


def test_a_package_read_never_takes_the_address_or_the_token_from_the_environment(
    session: _Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The package comes from a registered configuration, so the read resolves as a registered run does."""
    monkeypatch.setenv("TOOL_URL", "https://ambient.example.invalid")
    monkeypatch.setenv("TOOL_TOKEN", "ambient-token")
    package = _package(credential="target-credential", settings={"url": "https://target.example.invalid"})

    with destination_token(TOKEN):
        _RuntimeReader.read_destination_schema(package, None)
    _RuntimeReader.read_destination_schema(_package(), None)

    for url, kwargs in session.calls:
        assert url == "https://target.example.invalid/api/schema/"
        assert "ambient" not in kwargs["headers"].get("Authorization", "")


def test_a_registered_run_reads_only_its_settings(session: _Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOL_URL", "https://ambient.example.invalid")
    monkeypatch.setenv("TOOL_TOKEN", "ambient-token")
    package = _package(
        settings={
            "url": "https://target.example.invalid",
            "token": "placeholder",
            "_infrahub_sync_registered_context": True,
        }
    )

    _RuntimeReader.read_destination_schema(package, None)

    url, kwargs = session.calls[0]
    assert url == "https://target.example.invalid/api/schema/"
    assert kwargs["headers"]["Authorization"] == "Token placeholder"


def test_a_ca_bundle_path_in_verify_ssl_reaches_the_request(session: _Session) -> None:
    package = _package(settings={"url": "https://target.example.invalid", "verify_ssl": "/etc/ssl/tool-ca.pem"})

    _Reader.read_destination_schema(package, None)

    assert session.calls[0][1]["verify"] == "/etc/ssl/tool-ca.pem"


def test_the_names_of_the_destination_contract_are_imported_lazily() -> None:
    """Review finding 5: no module-level import of the spec 036 contract, so a source run on an older Sync loads.

    `infrahub_sync.plan.*` and `infrahub_sync.configuration.capabilities` are imported inside the methods that use
    them; a module-level import is allowed only under `if TYPE_CHECKING:`.
    """
    contract = ("infrahub_sync.plan", "infrahub_sync.configuration.capabilities", "infrahub_sync.configuration")
    package = Path(infrahub_sync_djangorestapi.__file__).parent
    for module in ("adapter.py", "openapi.py", "http_client.py"):
        tree = ast.parse((package / module).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module is not None:
                lazy = node.module == "infrahub_sync.configuration.credentials"
                assert lazy or not node.module.startswith(contract), (module, node.module)


def test_basic_authentication_without_a_username_is_refused_as_missing_credentials(session: _Session) -> None:
    package = _package(settings={"url": "https://target.example.invalid", "auth_method": "basic", "password": "p"})

    with pytest.raises(DestinationSchemaReadError) as raised:
        _RuntimeReader.read_destination_schema(package, None)

    assert raised.value.reason == "credentials"
    assert session.calls == []


def test_a_blank_only_choice_is_not_nullable_and_clears_with_the_empty_text() -> None:
    document = copy.deepcopy(DOCUMENT)
    schemas = document["components"]["schemas"]
    schemas["WritableSiteRequest"]["properties"]["kind"] = {
        "oneOf": [{"$ref": f"{REF}StatusEnum"}, {"$ref": f"{REF}BlankEnum"}]
    }

    assert empty_value(document, "net/sites", "kind") == ""  # noqa: PLC1901 - the empty text itself
    assert empty_value(DOCUMENT, "net/sites", "kind") is None


# --- Critique E6: the private token names of Sync ---------------------------------------------------------------


def test_the_private_token_names_of_sync_still_exist() -> None:
    """Pins the names that `_given_destination_token` reads; a rename in Sync fails here first."""
    capabilities = importlib.import_module("infrahub_sync.configuration.capabilities")

    assert hasattr(capabilities, openapi_module.TOKEN_VARIABLE)
    assert hasattr(capabilities, openapi_module.NOT_GIVEN_CLASS)


def test_a_renamed_token_variable_is_refused_as_credentials(session: _Session, monkeypatch: pytest.MonkeyPatch) -> None:
    capabilities = importlib.import_module("infrahub_sync.configuration.capabilities")
    monkeypatch.delattr(capabilities, openapi_module.TOKEN_VARIABLE)
    package = _package(credential="target-credential", settings={"url": "https://target.example.invalid"})

    with pytest.raises(DestinationSchemaReadError) as raised:
        _Reader.read_destination_schema(package, None)

    assert raised.value.reason == "credentials"
    assert session.calls == []
