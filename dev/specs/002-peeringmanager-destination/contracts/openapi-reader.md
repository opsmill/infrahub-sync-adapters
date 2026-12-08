# Contract: the OpenAPI reader of `infrahub_sync_djangorestapi.openapi`

## Functions

```python
snapshot_from_openapi(document: Mapping[str, Any], configuration: SyncConfig) -> dict[str, Any]
```

`empty_value(document, mapping, prop)` returns `""` for a text property of the endpoint's request component that is
not nullable, else `None` (research R18).

Returns the destination schema snapshot of the configuration's `schema_mapping`, in the shape of
`infrahub_sync/configuration/capabilities.py:35-41` (spec 036). Raises `OpenApiDocumentError` (a `ValueError`) when
the document is not an OpenAPI 3 mapping with `paths`. Never sends a request.

```python
class OpenApiSchemaReadMixin:
    schema_document_path: ClassVar[str]           # under the API path, for example "schema/"
    schema_document_params: ClassVar[dict[str, str]]  # for example {"format": "json"}
    schema_default_settings: ClassVar[dict[str, Any]]  # for example {"api_endpoint": "/api", "auth_method": "token"}

    @classmethod
    def read_destination_schema(cls, package: ConfigurationPackage, branch: str | None) -> dict[str, Any]
```

## Snapshot built for one mapping entry

```json
{
  "InfraAutonomousSystem": {
    "human_friendly_id": ["asn__value"],
    "uniqueness_constraints": [],
    "attributes": {
      "asn": {"kind": "Number", "optional": false, "default_value": null, "unique": false, "read_only": false}
    },
    "relationships": {
      "bgp_communities": {"peer": "InfraBGPCommunity", "cardinality": "many", "optional": true,
                          "kind": "Generic", "read_only": false}
    }
  }
}
```

A `Dropdown` attribute also holds `choices`, a list of text values.

## Rules

- The kind is the entry's `name`; a member is the field's `name`. The API property is the field's `mapping`, else its
  `name`.
- An entry whose endpoint is not in the document is left out. A field whose property is in neither component is
  left out.
- A field with `reference` is a relationship to the kind that `reference` names; `many` when the property is an
  array in either component.
- A property that the request component does not hold is `read_only: true` and `optional: true`.
- `human_friendly_id`: `<field>__value` for an attribute identifier; `<field>__<component>` for each component of the
  peer kind's human-friendly ID for a relationship identifier, bare `<field>` when the peer has none or in a cycle.
- Kinds of attributes: research R6.
- The same document and configuration give an equal result.

## `read_destination_schema`

| Situation | Result |
|---|---|
| no `url` in the settings or in the adapter's `url_env_vars` (outside a registered run) | `DestinationSchemaReadError`, reason `unconfigured` |
| no stored credential | the token, or the username and password of `basic`, resolved with `select_runtime_credential` |
| destination names a stored credential, no token given through `destination_token` | reason `credentials`, no request |
| token given as `None` | read without a token |
| destination names a stored credential and `auth_method: basic` | reason `credentials`, no request |
| timeout | reason `timeout` |
| connection failure, or HTTP status other than 401 and 403 | reason `unreachable` |
| HTTP 401 | reason `unauthorized` |
| HTTP 403 | reason `forbidden` |
| answer not JSON, or not OpenAPI 3 | reason `invalid` |

`branch` is ignored. Messages hold exception type names only.
