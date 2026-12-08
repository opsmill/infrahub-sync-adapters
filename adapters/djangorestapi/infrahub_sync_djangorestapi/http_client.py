"""An HTTP client that reads every page of a list and writes with POST and PATCH.

The Generic REST adapter reads through the client of Sync (`infrahub_sync.adapters.rest_api_client`), which sends GET
requests only and returns the first page of a list. A destination adapter needs to write, and every list read needs
every page. This client is used by the destination base of `infrahub_sync_djangorestapi.adapter` and by the schema read
of `infrahub_sync_djangorestapi.openapi`.

A failed request raises the exception of `requests` itself: `HTTPError`, which carries its response, or
`ConnectionError` and `Timeout`. Sync classifies a failed write by those classes and by the status code of the
response. No message of this module holds a token, a header, a response body or an address.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, Protocol, cast
from urllib.parse import urlsplit, urlunsplit

import requests

if TYPE_CHECKING:
    from collections.abc import Callable

MAX_PAGES = 10_000
"""The most pages that one list read follows, so that a `next` chain that never ends stops."""
MAX_RETRIES = 3
"""How many times a request answered with 429 is sent again."""
MAX_RETRY_DELAY = 60.0
"""The longest wait before a retry, in seconds, whatever `Retry-After` says."""
DEFAULT_RETRY_DELAY = 1.0
"""The wait before a retry when `Retry-After` is missing or is not a number of seconds."""
TOO_MANY_REQUESTS = 429

_TOKEN_SCHEMES = {
    "token": ("Authorization", "Token {}"),
    "x-auth-token": ("X-Auth-Token", "{}"),
    "api-key": ("Authorization", "Api-Key {}"),
    "key": ("Authorization", "Key {}"),
}


class HttpSession(Protocol):
    """What the client needs of a `requests.Session`; the tests pass a fake."""

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401 - as requests
        """Send one request."""


class HttpApiClient:
    """A JSON client of one REST API, below one base address."""

    def __init__(  # noqa: PLR0913 - the settings of the API
        self,
        base_url: str,
        auth_method: str,
        *,
        api_token: str | None = None,
        username: str | None = None,
        password: str | None = None,
        timeout: float | None = 30,
        verify: bool | str | None = True,
        session: HttpSession | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        parts = urlsplit(self.base_url)
        self._scheme = parts.scheme
        self._netloc = parts.netloc
        self._base_path = parts.path.rstrip("/")
        self.timeout = timeout
        self.verify = True if verify is None else verify
        self._session = session if session is not None else cast("HttpSession", requests.Session())
        self._sleep = sleep
        self._auth: tuple[str, str] | None = None
        self.headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth_method in _TOKEN_SCHEMES:
            if not api_token:
                msg = f"The authentication method {auth_method!r} needs a token."
                raise ValueError(msg)
            header, template = _TOKEN_SCHEMES[auth_method]
            self.headers[header] = template.format(api_token)
        elif auth_method == "basic":
            if not username or not password:
                msg = "The authentication method 'basic' needs a username and a password."
                raise ValueError(msg)
            self._auth = (username, password)
        elif auth_method != "none":
            msg = f"The authentication method {auth_method!r} is not supported."
            raise ValueError(msg)

    def url_of(self, path: str) -> str:
        """Return the address of `path`, below the base address."""
        return f"{self.base_url}/{path.lstrip('/')}"

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:  # noqa: ANN401 - decoded JSON
        """Send a GET request and return the decoded answer."""
        return self._send("GET", self.url_of(path), params=params)

    def post(self, path: str, body: dict[str, Any]) -> Any:  # noqa: ANN401 - decoded JSON
        """Send a POST request with a JSON body and return the decoded answer."""
        return self._send("POST", self.url_of(path), body=body)

    def patch(self, path: str, body: dict[str, Any]) -> Any:  # noqa: ANN401 - decoded JSON
        """Send a PATCH request with a JSON body and return the decoded answer."""
        return self._send("PATCH", self.url_of(path), body=body)

    def list_all(
        self, path: str, params: dict[str, Any] | None = None, results_key: str = "results"
    ) -> list[dict[str, Any]]:
        """Return every record of a list, following the `next` address of each page.

        A page is a mapping whose `results_key` (`results` by default) holds the records; an answer that is a list is one page. Each next request
        goes to the configured scheme, host and port, with the path and query of `next`: the token never goes to
        another host, and a tool behind a proxy that writes another scheme or host in `next` still works.
        """
        records: list[dict[str, Any]] = []
        answer = self._send("GET", self.url_of(path), params=params)
        seen: set[str] = set()
        for _ in range(MAX_PAGES):
            if isinstance(answer, list):
                records.extend(item for item in answer if isinstance(item, dict))
                return records
            if not isinstance(answer, dict):
                msg = "A page of the API is neither a list nor a mapping."
                raise ValueError(msg)  # noqa: TRY004 - an answer the API should not give, not a caller's type
            results = answer.get(results_key)
            if isinstance(results, list):
                records.extend(item for item in results if isinstance(item, dict))
            following = answer.get("next")
            if not following:
                return records
            if not isinstance(following, str):
                msg = "The `next` address of a page of the API is not text."
                raise ValueError(msg)  # noqa: TRY004 - an answer the API should not give, not a caller's type
            address = self._on_configured_host(following)
            if address in seen:
                msg = "The `next` address of a page of the API repeats an earlier page."
                raise ValueError(msg)
            seen.add(address)
            answer = self._send("GET", address)
        msg = f"A list of the API has more than {MAX_PAGES} pages."
        raise ValueError(msg)

    def _on_configured_host(self, address: str) -> str:
        """Return `address` with the scheme, host and port of the base address, and its path prefix.

        A tool served below a path prefix by a proxy (for example `https://host/pm/api`) may write `next` without the
        prefix (`http://internal/api/...`). When the path of `next` does not start with the base path, the part of the
        base path before its longest tail that starts the path of `next` is put back in front of it.
        """
        parts = urlsplit(address)
        return urlunsplit((self._scheme, self._netloc, self._with_prefix(parts.path), parts.query, ""))

    def _with_prefix(self, path: str) -> str:
        base = self._base_path
        if not base or path == base or path.startswith(base + "/"):
            return path
        segments = [segment for segment in base.split("/") if segment]
        for start in range(1, len(segments)):
            tail = "/" + "/".join(segments[start:])
            if path == tail or path.startswith(tail + "/"):
                return "/" + "/".join(segments[:start]) + path
        return path

    def _send(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Any:  # noqa: ANN401 - decoded JSON
        """Send one request, retry a 429, raise the `requests` exception of a failure, and decode the answer."""
        response = self._session.request(
            method,
            url,
            headers=self.headers,
            params=params,
            json=body,
            auth=self._auth,
            timeout=self.timeout,
            verify=self.verify,
        )
        for _ in range(MAX_RETRIES):
            if response.status_code != TOO_MANY_REQUESTS:
                break
            self._sleep(retry_delay(response.headers.get("Retry-After")))
            response = self._session.request(
                method,
                url,
                headers=self.headers,
                params=params,
                json=body,
                auth=self._auth,
                timeout=self.timeout,
                verify=self.verify,
            )
        response.raise_for_status()
        if not response.content:
            return None
        try:
            return response.json()
        except requests.exceptions.JSONDecodeError:
            msg = "The answer of the API is not JSON."
            if method in {"POST", "PATCH"}:
                # A write whose answer cannot be read may have been applied: an `HTTPError` with the response lets
                # Sync record a failed operation and classify it, instead of a defect.
                raise requests.HTTPError(msg, response=response) from None
            raise ValueError(msg) from None


def retry_delay(value: str | None) -> float:
    """Return the wait before a retry: `Retry-After` in seconds, capped, or the default."""
    if value is None:
        return DEFAULT_RETRY_DELAY
    try:
        seconds = float(value.strip())
    except ValueError:
        return DEFAULT_RETRY_DELAY
    if seconds != seconds or seconds < 0:  # noqa: PLR0124 - a NaN is not equal to itself
        return DEFAULT_RETRY_DELAY
    return min(seconds, MAX_RETRY_DELAY)
