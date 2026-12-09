"""An in-memory API that answers like Django REST Framework, for the tests of this adapter and of its dependents.

`FakeDjangoRestApi` stands for the `requests.Session` of `HttpApiClient`. It holds the records of each endpoint, and
answers:

- GET on a list, with exact filters on the properties that its records hold and pages of `page_size` records whose
  `next` address names another host, as a tool behind a proxy writes it;
- GET and PATCH on `<endpoint>/<id>/`;
- POST on a list, which gives the record the next integer id.

Each request is recorded in `received`. `fail_next` queues answers with a status, for 429 retries and refusals. No
request leaves the process.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

import requests

from .openapi import list_query_parameters, request_choices

PROXY_ADDRESS = "http://proxy.internal"
"""The scheme and host that the fake writes in `next`, as a tool behind a proxy does."""


@dataclass
class RecordedRequest:
    """One request that the fake received."""

    method: str
    path: str
    params: dict[str, Any]
    body: Any
    headers: dict[str, str]
    host: str


@dataclass
class FakeDjangoRestApi:
    """An in-memory REST API below `api_path`, keyed by endpoint (for example `peering/autonomous-systems`)."""

    api_path: str = "/api"
    page_size: int = 50
    records: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    nested: dict[str, set[str]] = field(default_factory=dict)
    """Per endpoint, the properties that a read answers as `{"id": ...}`, as a foreign key is answered."""
    documents: dict[str, Any] = field(default_factory=dict)
    """Answers of GET by exact path, for example the OpenAPI document at `/api/schema/`."""
    filters: dict[str, frozenset[str]] = field(default_factory=dict)
    """Per endpoint, the query parameters that filter its list. An endpoint without an entry filters on every property
    that its records hold; with an entry, any other parameter is ignored, as a tool ignores an unknown filter."""
    choices: dict[str, dict[str, frozenset[Any]]] = field(default_factory=dict)
    """Per endpoint, the allowed values of each choice property; a write with another value is answered with 400."""
    required: dict[str, frozenset[str]] = field(default_factory=dict)
    """Per endpoint, the properties that a create must hold, also when the OpenAPI document does not require them (Peering
    Manager 1.11.1 requires `local_autonomous_system` on an internet exchange); a POST without one is answered with
    400."""

    @classmethod
    def from_document(cls, document: dict[str, Any], endpoints: list[str], **kwargs: Any) -> FakeDjangoRestApi:  # noqa: ANN401
        """A fake whose filters and choices are the ones that a recorded OpenAPI document lists for `endpoints`."""
        fake = cls(**kwargs)
        fake.documents[f"{fake.api_path}/schema/"] = document
        for endpoint in endpoints:
            key = endpoint.strip("/")
            fake.records.setdefault(key, [])
            fake.filters[key] = list_query_parameters(document, key)
            fake.choices[key] = request_choices(document, key)
        return fake

    received: list[RecordedRequest] = field(default_factory=list)
    queued: list[tuple[int, dict[str, str], str | None]] = field(default_factory=list)
    next_id: int = 1

    # --- Setting the fake up -----------------------------------------------------------------------------------

    def add(self, endpoint: str, record: dict[str, Any]) -> dict[str, Any]:
        """Store a record under `endpoint`, giving it the next id when it has none, and return it."""
        stored = dict(record)
        if "id" not in stored:
            stored["id"] = self.next_id
            self.next_id += 1
        else:
            self.next_id = max(self.next_id, int(stored["id"]) + 1)
        self.records.setdefault(endpoint.strip("/"), []).append(stored)
        return stored

    def fail_next(self, status: int, headers: dict[str, str] | None = None, method: str | None = None) -> None:
        """Answer the next request, or the next request with `method`, with `status` instead of handling it."""
        self.queued.append((status, headers or {}, method))

    def writes(self) -> list[RecordedRequest]:
        """The POST and PATCH requests received, in order."""
        return [request for request in self.received if request.method in {"POST", "PATCH"}]

    # --- The session -------------------------------------------------------------------------------------------

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401, PLR0911 - as requests
        """Answer one request as the API would."""
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query))
        params.update({key: str(value) for key, value in (kwargs.get("params") or {}).items()})
        body = copy.deepcopy(kwargs.get("json"))
        self.received.append(
            RecordedRequest(
                method, parts.path, dict(params), copy.deepcopy(body), dict(kwargs.get("headers") or {}), parts.netloc
            )
        )
        for position, (status, headers, only) in enumerate(self.queued):
            if only is None or only == method:
                del self.queued[position]
                return _response(status, {"detail": "queued answer"}, url, headers)
        if method == "GET" and parts.path in self.documents:
            return _response(200, self.documents[parts.path], url)
        if not parts.path.startswith(self.api_path + "/"):
            return _response(404, {"detail": "Not found."}, url)
        endpoint, node_id = self._split(parts.path.removeprefix(self.api_path + "/"))
        if endpoint is None:
            return _response(404, {"detail": "Not found."}, url)
        if node_id is None and method == "GET":
            return self._list(endpoint, params, url)
        refused = self._refused_choice(endpoint, body) if method in {"POST", "PATCH"} else None
        if refused is not None:
            return _response(400, {refused: ["The value is not a valid choice."]}, url)
        if node_id is None and method == "POST":
            missing = sorted(name for name in self.required.get(endpoint, ()) if (body or {}).get(name) is None)
            if missing:
                return _response(400, {name: ["This field is required."] for name in missing}, url)
            stored = self.add(endpoint, body or {})
            return _response(201, self._render(endpoint, stored), url)
        record = self._find(endpoint, node_id)
        if record is None:
            return _response(404, {"detail": "No object matches the given query."}, url)
        if method == "GET":
            return _response(200, self._render(endpoint, record), url)
        if method == "PATCH":
            record.update(body or {})
            return _response(200, self._render(endpoint, record), url)
        return _response(405, {"detail": "Method not allowed."}, url)

    def _refused_choice(self, endpoint: str, body: Any) -> str | None:  # noqa: ANN401 - a JSON body
        """The first property of `body` whose value is not one of the endpoint's choices, or `None`."""
        allowed = self.choices.get(endpoint, {})
        for name, value in (body or {}).items():
            if name in allowed and value not in allowed[name]:
                return name
        return None

    def _split(self, path: str) -> tuple[str | None, str | None]:
        """Split a path below the API path into an endpoint and a node id."""
        segments = [segment for segment in path.split("/") if segment]
        for size in range(len(segments), 0, -1):
            endpoint = "/".join(segments[:size])
            if endpoint in self.records:
                rest = segments[size:]
                if not rest:
                    return endpoint, None
                if len(rest) == 1:
                    return endpoint, rest[0]
        return None, None

    def _find(self, endpoint: str, node_id: str | None) -> dict[str, Any] | None:
        return next((record for record in self.records[endpoint] if str(record["id"]) == node_id), None)

    def _render(self, endpoint: str, record: dict[str, Any]) -> dict[str, Any]:
        rendered = copy.deepcopy(record)
        for prop in self.nested.get(endpoint, set()):
            value = rendered.get(prop)
            if value is not None and not isinstance(value, dict):
                rendered[prop] = {"id": value}
        for prop in self.choices.get(endpoint, {}):
            value = rendered.get(prop)
            if value is not None and value != "" and not isinstance(value, dict):  # noqa: PLC1901 - only the empty text
                # A choice is read as `{"value": ..., "label": ...}`, as Peering Manager and NetBox answer it.
                rendered[prop] = {"value": value, "label": str(value).replace("-", " ").capitalize()}
        return rendered

    def _list(self, endpoint: str, params: dict[str, str], url: str) -> requests.Response:
        limit = int(params.pop("limit", self.page_size))
        offset = int(params.pop("offset", 0))
        records = self.records[endpoint]
        known = self.filters.get(endpoint)
        if known is None:
            known = frozenset(key for record in records for key in record)
        for key, value in params.items():
            if key in known:
                records = [record for record in records if _text(record.get(key)) == value]
        page = records[offset : offset + limit]
        following = None
        if offset + limit < len(records):
            query = urlencode({**params, "limit": limit, "offset": offset + limit})
            following = f"{PROXY_ADDRESS}{self.api_path}/{endpoint}/?{query}"
        answer = {
            "count": len(records),
            "next": following,
            "previous": None,
            "results": [self._render(endpoint, record) for record in page],
        }
        return _response(200, answer, url)


def _text(value: Any) -> str:  # noqa: ANN401 - a JSON value
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, dict):
        return str(value.get("value", value.get("id")))
    return str(value)


def _response(status: int, payload: Any, url: str, headers: dict[str, str] | None = None) -> requests.Response:  # noqa: ANN401
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(payload).encode()  # noqa: SLF001 - building an answer by hand
    response.headers.update({"Content-Type": "application/json", **(headers or {})})
    response.url = url
    response.encoding = "utf-8"
    return response
