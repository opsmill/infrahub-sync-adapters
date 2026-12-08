"""A small OpenAPI document in the shape that drf-spectacular generates, and the configuration that maps it.

The document holds what the reader must handle in Peering Manager and NetBox documents:

- a request component named `Writable<X>Request` and a response component named `<X>`;
- a request body wrapped in `oneOf` with an array branch, as NetBox writes it;
- a foreign key written as an integer, or as `oneOf` an integer and a nested request, and read as a nested object;
- a many-peer field read as a list of integers, as Peering Manager 1.11 answers it;
- a choice read as an object with `value`, an enum with the empty text and null, and an integer enum;
- read-only properties, a decimal number and a JSON property.
"""

from __future__ import annotations

from typing import Any

REF = "#/components/schemas/"


def _list_path(name: str, *, wrapped_body: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {"$ref": f"{REF}Writable{name}Request"}
    if wrapped_body:
        body = {"oneOf": [body, {"type": "array", "items": body}]}
    return {
        "get": {
            "responses": {"200": {"content": {"application/json": {"schema": {"$ref": f"{REF}Paginated{name}List"}}}}}
        },
        "post": {
            "requestBody": {"content": {"application/json": {"schema": body}}},
            "responses": {"201": {"content": {"application/json": {"schema": {"$ref": f"{REF}{name}"}}}}},
        },
    }


def _paginated(name: str) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "count": {"type": "integer"},
            "next": {"type": "string", "nullable": True, "format": "uri"},
            "results": {"type": "array", "items": {"$ref": f"{REF}{name}"}},
        },
    }


DOCUMENT: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {"title": "Test API", "version": "1.0"},
    "paths": {
        "/api/net/sites/": _list_path("Site", wrapped_body=True),
        "/api/net/sites/{id}/": {"get": {}},
        "/api/net/routers/": _list_path("Router"),
        "/api/net/tags/": _list_path("Tag"),
    },
    "components": {
        "schemas": {
            "PaginatedSiteList": _paginated("Site"),
            "PaginatedRouterList": _paginated("Router"),
            "PaginatedTagList": _paginated("Tag"),
            "StatusEnum": {"enum": ["active", "planned"], "type": "string"},
            "NullEnum": {"enum": [None]},
            "BlankEnum": {"enum": [""]},
            "WritableSiteRequest": {
                "type": "object",
                "required": ["name", "slug"],
                "properties": {
                    "name": {"type": "string", "maxLength": 100},
                    "slug": {"type": "string"},
                    "status": {"$ref": f"{REF}StatusEnum"},
                    "kind": {
                        "oneOf": [{"$ref": f"{REF}StatusEnum"}, {"$ref": f"{REF}BlankEnum"}, {"$ref": f"{REF}NullEnum"}]
                    },
                    "family": {"enum": [0, 4, 6], "type": "integer"},
                    "latitude": {"type": "number", "format": "double", "nullable": True},
                    "contact": {"type": "string", "format": "email"},
                    "homepage": {"type": "string", "format": "uri"},
                    "opened": {"type": "string", "format": "date-time"},
                    "loopback": {"type": "string", "format": "ipv4"},
                    "asns": {"type": "array", "items": {"type": "integer"}},
                    "data": {"nullable": True},
                    "enabled": {"type": "boolean", "default": True},
                    "tags": {"type": "array", "items": {"type": "integer"}},
                    "router": {
                        "oneOf": [
                            {"type": "integer"},
                            {"allOf": [{"$ref": f"{REF}NestedRouterRequest"}], "nullable": True},
                        ],
                        "nullable": True,
                    },
                },
            },
            "Site": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "readOnly": True},
                    "display": {"type": "string", "readOnly": True},
                    "name": {"type": "string"},
                    "slug": {"type": "string"},
                    "status": {
                        "type": "object",
                        "properties": {"value": {"$ref": f"{REF}StatusEnum"}, "label": {"type": "string"}},
                    },
                    "kind": {"type": "string"},
                    "family": {"type": "integer"},
                    "latitude": {"type": "number", "nullable": True},
                    "contact": {"type": "string"},
                    "homepage": {"type": "string"},
                    "opened": {"type": "string"},
                    "loopback": {"type": "string"},
                    "asns": {"type": "array", "items": {"type": "integer"}},
                    "data": {"nullable": True},
                    "enabled": {"type": "boolean"},
                    "tags": {"type": "array", "items": {"type": "integer"}},
                    "router": {"allOf": [{"$ref": f"{REF}NestedRouter"}], "nullable": True},
                    "router_count": {"type": "integer", "readOnly": True},
                },
            },
            "WritableRouterRequest": {
                "type": "object",
                "required": ["hostname"],
                "properties": {"hostname": {"type": "string"}, "site": {"type": "integer"}},
            },
            "Router": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "readOnly": True},
                    "hostname": {"type": "string"},
                    "site": {"$ref": f"{REF}NestedSite"},
                },
            },
            "NestedRouter": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "hostname": {"type": "string"}},
            },
            "NestedRouterRequest": {"type": "object", "properties": {"hostname": {"type": "string"}}},
            "NestedSite": {"type": "object", "properties": {"id": {"type": "integer"}, "name": {"type": "string"}}},
            "WritableTagRequest": {
                "type": "object",
                "required": ["slug"],
                "properties": {"slug": {"type": "string"}},
            },
            "Tag": {"type": "object", "properties": {"id": {"type": "integer"}, "slug": {"type": "string"}}},
        }
    },
}


def configuration(**destination: Any) -> dict[str, Any]:  # noqa: ANN401 - settings of the destination block
    """A Sync configuration that maps the document, with the destination block `destination`."""
    block = {"name": "target", "settings": {"url": "https://target.example.invalid", "token": "placeholder"}}
    block.update(destination)
    return {
        "name": "openapi-reader",
        "source": {"name": "infrahub", "settings": {"url": "https://infrahub.example.invalid"}},
        "destination": block,
        "schema_mapping": [
            {
                "name": "TestSite",
                "mapping": "net/sites",
                "identifiers": ["name"],
                "fields": [
                    {"name": "name", "mapping": "name"},
                    {"name": "code", "mapping": "slug"},
                    {"name": "status", "mapping": "status.value"},
                    {"name": "kind", "mapping": "kind"},
                    {"name": "family", "mapping": "family"},
                    {"name": "latitude", "mapping": "latitude"},
                    {"name": "contact", "mapping": "contact"},
                    {"name": "homepage", "mapping": "homepage"},
                    {"name": "opened", "mapping": "opened"},
                    {"name": "loopback", "mapping": "loopback"},
                    {"name": "asns", "mapping": "asns"},
                    {"name": "data", "mapping": "data"},
                    {"name": "enabled", "mapping": "enabled"},
                    {"name": "label", "mapping": "display"},
                    {"name": "routers", "mapping": "router_count"},
                    {"name": "missing", "mapping": "not_in_the_document"},
                    {"name": "tags", "mapping": "tags", "reference": "TestTag"},
                    {"name": "router", "mapping": "router", "reference": "TestRouter"},
                ],
            },
            {
                "name": "TestRouter",
                "mapping": "net/routers",
                "identifiers": ["hostname", "site"],
                "fields": [
                    {"name": "hostname", "mapping": "hostname"},
                    {"name": "site", "mapping": "site", "reference": "TestSite"},
                ],
            },
            {
                "name": "TestTag",
                "mapping": "net/tags",
                "identifiers": ["slug"],
                "fields": [{"name": "slug", "mapping": "slug"}],
            },
            {"name": "TestAbsent", "mapping": "net/absent", "identifiers": ["name"], "fields": [{"name": "name"}]},
        ],
    }
