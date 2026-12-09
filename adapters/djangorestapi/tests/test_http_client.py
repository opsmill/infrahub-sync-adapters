"""The HTTP client reads every page on the configured host, retries a 429, and raises the `requests` exceptions."""

from __future__ import annotations

import json
from urllib.parse import urlsplit

import pytest
import requests

from infrahub_sync_djangorestapi.http_client import MAX_RETRIES, MAX_RETRY_DELAY, HttpApiClient, retry_delay
from infrahub_sync_djangorestapi.testing import PROXY_ADDRESS, FakeDjangoRestApi

BASE = "https://pm.example.invalid/api"
TOKEN = "placeholder-token"  # noqa: S105 - a test value


def _client(api: FakeDjangoRestApi, sleeps: list[float] | None = None, auth_method: str = "token") -> HttpApiClient:
    waits = sleeps if sleeps is not None else []
    return HttpApiClient(base_url=BASE, auth_method=auth_method, api_token=TOKEN, session=api, sleep=waits.append)


def test_a_list_read_returns_every_page() -> None:
    api = FakeDjangoRestApi(page_size=50)
    for number in range(120):
        api.add("peering/autonomous-systems", {"asn": 64500 + number, "name": f"AS{number}"})

    records = _client(api).list_all("peering/autonomous-systems/")

    assert len(records) == 120
    assert [request.method for request in api.received] == ["GET", "GET", "GET"]


def test_each_next_page_goes_to_the_configured_host() -> None:
    api = FakeDjangoRestApi(page_size=1)
    api.add("bgp/communities", {"slug": "a"})
    api.add("bgp/communities", {"slug": "b"})

    _client(api).list_all("bgp/communities/")

    assert {request.host for request in api.received} == {"pm.example.invalid"}
    assert PROXY_ADDRESS not in {f"http://{request.host}" for request in api.received}
    assert api.received[1].params == {"limit": "1", "offset": "1"}


def test_a_next_address_that_repeats_stops_the_read() -> None:
    class Looping(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: object) -> requests.Response:
            response = super().request(method, url, **kwargs)
            response._content = b'{"results": [], "next": "http://other.invalid/api/x/?offset=1"}'
            return response

    api = Looping()
    api.add("x", {"name": "a"})

    with pytest.raises(ValueError, match="repeats"):
        _client(api).list_all("x/")


def test_a_429_is_retried_after_the_delay_of_retry_after() -> None:
    api = FakeDjangoRestApi()
    api.add("peering/autonomous-systems", {"asn": 64500, "name": "AS1"})
    api.fail_next(429, {"Retry-After": "2"})
    sleeps: list[float] = []

    records = _client(api, sleeps).list_all("peering/autonomous-systems/")

    assert len(records) == 1
    assert sleeps == [2.0]


def test_a_429_that_lasts_raises_an_http_error_with_its_response() -> None:
    api = FakeDjangoRestApi()
    api.add("x", {"name": "a"})
    for _ in range(MAX_RETRIES + 1):
        api.fail_next(429, {"Retry-After": "120"})
    sleeps: list[float] = []

    with pytest.raises(requests.HTTPError) as raised:
        _client(api, sleeps).post("x/", {"name": "b"})

    assert raised.value.response is not None
    assert raised.value.response.status_code == 429
    assert sleeps == [MAX_RETRY_DELAY] * MAX_RETRIES
    assert len(api.received) == MAX_RETRIES + 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 500, 503])
def test_a_refused_write_raises_an_http_error_and_is_not_retried(status: int) -> None:
    api = FakeDjangoRestApi()
    api.add("x", {"name": "a"})
    api.fail_next(status)

    with pytest.raises(requests.HTTPError) as raised:
        _client(api).patch("x/1/", {"name": "b"})

    assert raised.value.response is not None
    assert raised.value.response.status_code == status
    assert len(api.received) == 1
    assert TOKEN not in str(raised.value)


def test_a_transport_failure_raises_the_requests_exception() -> None:
    class Unreachable:
        def request(self, method: str, url: str, **kwargs: object) -> requests.Response:  # noqa: PLR6301 - as a session
            raise requests.ConnectionError

    client = HttpApiClient(base_url=BASE, auth_method="none", session=Unreachable())

    with pytest.raises(requests.ConnectionError):
        client.get("x/")


def test_an_answer_that_is_not_json_is_refused_with_a_fixed_message() -> None:
    class Html(FakeDjangoRestApi):
        def request(self, method: str, url: str, **kwargs: object) -> requests.Response:
            response = super().request(method, url, **kwargs)
            response._content = b"<html>login</html>"
            return response

    api = Html()
    api.add("x", {"name": "a"})

    with pytest.raises(ValueError, match=r"^The answer of the API is not JSON\.$"):
        _client(api).get("x/")


def test_writes_send_their_json_body() -> None:
    api = FakeDjangoRestApi()
    api.add("x", {"name": "seed"})
    client = _client(api)

    created = client.post("x/", {"name": "a"})
    client.patch(f"x/{created['id']}/", {"name": "b"})

    assert [(request.method, request.path, request.body) for request in api.writes()] == [
        ("POST", "/api/x/", {"name": "a"}),
        ("PATCH", f"/api/x/{created['id']}/", {"name": "b"}),
    ]


@pytest.mark.parametrize(
    ("method", "header", "value"),
    [
        ("token", "Authorization", f"Token {TOKEN}"),
        ("x-auth-token", "X-Auth-Token", TOKEN),
        ("api-key", "Authorization", f"Api-Key {TOKEN}"),
        ("key", "Authorization", f"Key {TOKEN}"),
    ],
)
def test_each_token_method_sets_its_header(method: str, header: str, value: str) -> None:
    api = FakeDjangoRestApi()
    api.add("x", {"name": "a"})

    _client(api, auth_method=method).get("x/")

    assert api.received[0].headers[header] == value


def test_a_token_method_without_a_token_is_refused() -> None:
    with pytest.raises(ValueError, match="needs a token"):
        HttpApiClient(base_url=BASE, auth_method="token", api_token=None)


@pytest.mark.parametrize(
    ("header", "delay"),
    [
        (None, 1.0),
        ("3", 3.0),
        ("0.5", 0.5),
        ("600", MAX_RETRY_DELAY),
        ("Wed, 21 Oct 2015 07:28:00 GMT", 1.0),
        ("-4", 1.0),
    ],
)
def test_the_retry_delay(header: str | None, delay: float) -> None:
    assert retry_delay(header) == delay


def test_a_next_address_without_the_path_prefix_of_a_proxy_gets_it_back() -> None:
    """Review finding 8: a tool served below `/pm` may write `next` without it."""

    class Prefixed:
        def __init__(self) -> None:
            self.paths: list[str] = []

        def request(self, method: str, url: str, **kwargs: object) -> requests.Response:
            parts = urlsplit(url)
            self.paths.append(parts.path)
            response = requests.Response()
            response.status_code = 200
            following = "http://internal.invalid/api/x/?offset=1" if len(self.paths) == 1 else None
            response._content = json.dumps({"results": [{"id": len(self.paths)}], "next": following}).encode()
            return response

    session = Prefixed()
    client = HttpApiClient(base_url="https://pm.example.invalid/pm/api", auth_method="none", session=session)

    records = client.list_all("x/")

    assert [record["id"] for record in records] == [1, 2]
    assert session.paths == ["/pm/api/x/", "/pm/api/x/"]
