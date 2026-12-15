"""Webex HTTP contract tests, with no real credentials or network traffic."""

from __future__ import annotations

import json
import traceback
from unittest.mock import Mock
from urllib.parse import parse_qs, quote, quote_plus, urlsplit

import pytest
import requests
from rich.console import Console
from rich.traceback import Traceback
from structlog.testing import capture_logs

from infrahub_sync_webex import client as webex_client
from infrahub_sync_webex.client import WebexClient, WebexHTTPError

TOKEN = "invented-access-value"  # noqa: S105 - a fake value
AMBIENT_TOKEN = "ambient-access-value"  # noqa: S105 - a fake value


def make_client(settings: dict) -> WebexClient:
    """Build a client from settings that declare the access token, as every run must."""
    return WebexClient({"token": TOKEN, **settings})


def response(payload: object = None, status: int = 200, **headers: str) -> requests.Response:
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(payload if payload is not None else {"items": []}).encode()
    result.headers.update(headers)
    return result


@pytest.fixture(name="http")
def _http_fixture(monkeypatch: pytest.MonkeyPatch) -> Mock:
    # The environment holds another token: the client must not read it.
    monkeypatch.setenv("WEBEX_TOKEN", AMBIENT_TOKEN)
    mock = Mock(return_value=response())
    monkeypatch.setattr(requests, "request", mock)
    monkeypatch.setattr("infrahub_sync_webex.client.time.sleep", Mock())
    return mock


@pytest.mark.parametrize("org_id", [None, "example-org"])
def test_get_and_pagination_through_empty_page(org_id: str | None, http: Mock) -> None:
    http.side_effect = [
        response(
            {"items": [{"id": "1"}]},
            Link='<https://webexapis.com/v1/locations?max=100&after=one&orgId=example-org>; rel="next"',
        ),
        response({"items": []}, Link='</v1/locations?max=100&after=two&orgId=example-org>; rel="next"'),
        response({"items": [{"id": "2"}]}),
    ]
    params: dict[str, object] = {"max": 100}
    if org_id is not None:
        params["orgId"] = org_id
    client = make_client({"org_id": org_id})
    pages = client.pages("/v1/locations", params)
    assert [obj["id"] for page in pages for obj in page["items"]] == ["1", "2"]
    assert http.call_count == 3
    assert http.call_args_list[0].kwargs["params"] == params
    assert http.call_args_list[1].kwargs["params"] is None
    assert client.options.org_id == org_id
    assert all(call.args[0] == "GET" and call.kwargs["allow_redirects"] is False for call in http.call_args_list)
    assert http.call_args_list[0].kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert AMBIENT_TOKEN not in str(http.call_args_list)


@pytest.mark.parametrize("explicit_filter", [None, "explicit-room"])
def test_endpoint_query_is_preserved_without_duplicate_parameters(explicit_filter: str | None, http: Mock) -> None:
    http.side_effect = [
        response(Link='</v1/devices?after=one>; rel="next"'),
        response(Link='</v1/devices?after=two&max=50>; rel="next"'),
        response(),
    ]
    params: dict[str, object] = {"max": 100, "before": "ignored", "after": "ignored"}
    if explicit_filter is not None:
        params["workspaceId"] = explicit_filter
    make_client({}).pages(
        "/v1/devices?workspaceId=first-room&workspaceId=url-room&max=10&before=ignored&after=ignored", params
    )
    queries = []
    for call in http.call_args_list:
        prepared = requests.Request("GET", call.args[1], params=call.kwargs["params"]).prepare()
        queries.append(parse_qs(urlsplit(str(prepared.url)).query))
    fixed = {"workspaceId": [explicit_filter] if explicit_filter else ["first-room", "url-room"], "max": ["100"]}
    assert queries == [fixed, {**fixed, "after": ["one"]}, {**fixed, "after": ["two"], "max": ["50"]}]


def test_endpoint_organization_is_preserved_when_next_link_omits_it(http: Mock) -> None:
    http.side_effect = [response(Link='</v1/devices?after=one>; rel="next"'), response()]
    client = make_client({})
    client.pages("/v1/devices?orgId=example-org", {})
    queries = []
    for call in http.call_args_list:
        prepared = requests.Request("GET", call.args[1], params=call.kwargs["params"]).prepare()
        queries.append(parse_qs(urlsplit(str(prepared.url)).query))
    assert queries == [{"orgId": ["example-org"]}, {"orgId": ["example-org"], "after": ["one"]}]
    assert client.options.org_id is None


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD"])
def test_mutations_rejected(method: str, http: Mock) -> None:
    with pytest.raises(ValueError, match="only GET"):
        make_client({}).request(method, "/v1/workspaces")
    http.assert_not_called()


@pytest.mark.parametrize(
    ("status", "reason"), [(401, "authentication"), (403, "permission"), (400, "query"), (302, "rejected")]
)
def test_status_errors_exclude_raw_body(status: int, reason: str, http: Mock) -> None:
    http.return_value = response({"message": "invented-access-value"}, status)
    with pytest.raises(WebexHTTPError, match=reason) as exc:
        make_client({}).get("/v1/locations")
    assert "invented-access-value" not in str(exc.value)
    assert "/v1/locations" in str(exc.value)
    assert http.call_count == 1


@pytest.mark.parametrize(
    "failure", [requests.Timeout("invented-access-value"), requests.ConnectionError("invented-access-value")]
)
def test_network_failure_suppresses_unsafe_chain(failure: Exception, http: Mock) -> None:
    http.side_effect = failure
    with pytest.raises(ValueError, match=r"Webex.*locations.*bounded") as exc:
        make_client({"retries": 1}).get("/v1/locations")
    assert http.call_count == 2
    assert "invented-access-value" not in "".join(traceback.format_exception(exc.value))


def test_rate_limit_retry_after(http: Mock) -> None:
    http.side_effect = [response(status=429, **{"Retry-After": "7"}), response()]
    make_client({}).get("/v1/locations")

    webex_client.time.sleep.assert_called_once_with(7.0)  # ty: ignore[unresolved-attribute]


@pytest.mark.parametrize(("settings", "header"), [({}, "301"), ({"max_retry_delay": 5}, "6")])
def test_retry_after_above_limit_fails_without_sleeping(settings: dict[str, int], header: str, http: Mock) -> None:
    http.return_value = response(status=429, **{"Retry-After": header})
    with pytest.raises(WebexHTTPError, match="exceeds max_retry_delay"):
        make_client(settings).get("/v1/locations")
    webex_client.time.sleep.assert_not_called()  # ty: ignore[unresolved-attribute]
    assert http.call_count == 1


@pytest.mark.usefixtures("http")
def test_request_events_are_debug_level() -> None:
    with capture_logs() as logs:
        make_client({}).get("/v1/locations")
    assert [event["log_level"] for event in logs if event["event"] == "Webex request"] == ["debug"]


@pytest.mark.parametrize("status", [429, 503])
def test_retry_exhaustion(status: int, http: Mock) -> None:
    http.return_value = response(status=status)
    with pytest.raises(WebexHTTPError, match="exhausted"):
        make_client({"retries": 2}).get("/v1/locations")
    assert http.call_count == 3


@pytest.mark.parametrize(
    "url",
    [
        "https://external.example/v1/locations",
        "http://webexapis.com/v1/locations",
        "https://user:pass@webexapis.com/v1/locations",
    ],
)
def test_unsafe_page_url_rejected(url: str, http: Mock) -> None:
    http.return_value = response(Link=f'<{url}>; rel="next"')
    with pytest.raises(ValueError, match="origin"):
        make_client({}).pages("/v1/locations", {})
    assert http.call_count == 1


def test_cycle_rejected(http: Mock) -> None:
    http.return_value = response(Link='</v1/locations>; rel="next"')
    with pytest.raises(ValueError, match="cycle"):
        make_client({}).pages("/v1/locations", {})
    assert http.call_count == 1


def test_invalid_json_does_not_echo_body(http: Mock) -> None:
    item = response()
    item._content = b"invented-access-value"
    http.return_value = item
    with pytest.raises(ValueError, match="not valid JSON") as exc:
        make_client({}).get("/v1/locations")
    assert "invented-access-value" not in "".join(traceback.format_exception(exc.value))


def test_parameter_environment_reference_is_refused_before_any_request(
    http: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The variable is set, and the client still refuses the reference instead of reading it."""
    monkeypatch.setenv("WEBEX_REVIEW_EXAMPLE", "invented-org-from-environment")
    with pytest.raises(ValueError, match="an env reference is not available") as exc:
        make_client({"resources": {"Example": {"params": {"orgId": {"env": "WEBEX_REVIEW_EXAMPLE"}}}}})
    assert "invented-org-from-environment" not in str(exc.value)
    http.assert_not_called()


@pytest.mark.parametrize(
    "settings",
    [
        {"timeout": 0},
        {"retries": -1},
        {"page_size": 0},
        {"client_secret": "invented-secret-value"},
    ],
)
def test_invalid_settings(settings: dict, http: Mock) -> None:
    with pytest.raises(ValueError) as exc:
        make_client(settings)
    assert "invented-secret-value" not in str(exc.value)
    http.assert_not_called()


def _render_failure(client: WebexClient) -> str:
    rendered: Traceback | None = None
    try:
        client.get("/v1/locations")
    except ValueError as exc:
        rendered = Traceback.from_exception(type(exc), exc, exc.__traceback__, show_locals=True)
    else:
        pytest.fail("expected a Webex failure")
    assert rendered is not None
    console = Console(record=True, width=200)
    with console.capture() as captured:
        console.print(rendered)
    return captured.get()


def _render_settings_failure(settings: dict) -> tuple[str, str]:
    rendered: Traceback | None = None
    message = ""
    try:
        make_client(settings)
    except ValueError as exc:
        message = str(exc)
        rendered = Traceback.from_exception(type(exc), exc, exc.__traceback__, show_locals=True)
    else:
        pytest.fail("expected invalid Webex settings")
    assert rendered is not None
    console = Console(width=200)
    with console.capture() as captured:
        console.print(rendered)
    return message, captured.get()


@pytest.mark.parametrize("field", ["token_env", "client_id_env", "client_secret_env", "refresh_token_env"])
def test_credential_environment_names_are_refused(field: str, http: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEBEX_REVIEW_CREDENTIAL", "invented-review-secret")
    message, traceback_output = _render_settings_failure({field: {"env": "WEBEX_REVIEW_CREDENTIAL"}})
    assert f"the setting(s) {field} are not available" in message
    assert "invented-review-secret" not in message
    assert "invented-review-secret" not in traceback_output
    http.assert_not_called()


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param({"org_id": {"env": "WEBEX_REVIEW_ORG"}}, id="org-id"),
        pytest.param({"params": {"type": {"env": "WEBEX_REVIEW_FILTER"}}}, id="source-parameter"),
        pytest.param({"resources": {"Workspace": {"params": {"type": {"env": "WEBEX_REVIEW_FILTER"}}}}}, id="resource"),
    ],
)
def test_environment_references_are_refused_in_direct_use(
    settings: dict, http: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The variables are set, and the client still refuses each reference instead of reading it."""
    monkeypatch.setenv("WEBEX_REVIEW_ORG", "example-org")
    monkeypatch.setenv("WEBEX_REVIEW_FILTER", "meetingRoom")
    with pytest.raises(ValueError, match="an env reference is not available") as exc:
        make_client(settings)
    assert "example-org" not in str(exc.value)
    assert "meetingRoom" not in str(exc.value)
    http.assert_not_called()


def test_transport_failure_hides_credentials_with_traceback_locals(http: Mock) -> None:
    """Protect credentials with the unchanged CLI's local-variable display."""
    http.side_effect = requests.Timeout("invented-access-value")
    output = _render_failure(make_client({"retries": 0}))
    assert "timeout or connection failure" in output
    assert "invented-access-value" not in output


@pytest.mark.parametrize("cursor", ["before", "after"])
@pytest.mark.parametrize("placement", ["params", "endpoint"])
def test_start_cursor_still_loads_all_pages(cursor: str, placement: str, http: Mock) -> None:
    http.side_effect = [
        response({"items": [{"id": "first"}]}, Link='</v1/devices?after=next&orgId=invented-org-a>; rel="next"'),
        response({"items": [{"id": "last"}]}),
    ]
    endpoint = f"/v1/devices?{cursor}=invented-start&max=1" if placement == "endpoint" else "/v1/devices"
    params = {cursor: "invented-start", "max": 1} if placement == "params" else {}
    pages = make_client({"params": {cursor: "invented-start"}}).pages(endpoint, params)
    assert [record["id"] for page in pages for record in page["items"]] == ["first", "last"]
    assert "invented-start" not in str(http.call_args_list)
    assert "after=next" in http.call_args_list[1].args[1]


@pytest.mark.parametrize(
    "settings",
    [
        {"org_id": "invented-org-a", "params": {"orgId": "invented-org-b"}},
        {"org_id": "invented-org-a", "resources": {"Device": {"params": {"orgId": "invented-org-b"}}}},
        {"params": {"orgId": "invented-org-a"}, "resources": {"Device": {"params": {"orgId": "invented-org-b"}}}},
        {"resources": {"Device": {"params": {"orgId": {"parent": "org"}}}}},
        {"resources": {"Device": {"params": {"orgId": ""}}}},
    ],
)
def test_conflicting_organizations_fail_before_http(settings: dict, http: Mock) -> None:
    with pytest.raises(ValueError, match="organization"):
        make_client(settings)
    http.assert_not_called()


@pytest.mark.parametrize("endpoint", ["/v1/devices?orgId=invented-org-b", "/v1/devices?orgId="])
def test_endpoint_organization_cannot_change_project_scope(endpoint: str, http: Mock) -> None:
    with pytest.raises(ValueError, match="organization"):
        make_client({"org_id": "invented-org-a"}).pages(endpoint, {})
    http.assert_not_called()


@pytest.mark.parametrize("org_id", [None, "invented-org-a"])
def test_pagination_cannot_switch_organizations(org_id: str | None, http: Mock) -> None:
    http.side_effect = [
        response(Link='</v1/devices?after=one&orgId=invented-org-a>; rel="next"'),
        response(Link='</v1/devices?after=two&orgId=invented-org-b>; rel="next"'),
        response(),
    ]
    with pytest.raises(ValueError, match="organization"):
        make_client({"org_id": org_id}).pages("/v1/devices", {})
    assert http.call_count == 2


@pytest.mark.parametrize("settings", [{"org_id": "invented-org-a"}, {"params": {"orgId": "invented-org-a"}}])
def test_first_link_cannot_change_configured_organization(settings: dict, http: Mock) -> None:
    http.return_value = response(Link='</v1/devices?after=one&orgId=invented-org-b>; rel="next"')
    with pytest.raises(ValueError, match="organization"):
        make_client(settings).pages("/v1/devices", {})
    assert http.call_count == 1


def test_pinned_organization_applies_across_resources(http: Mock) -> None:
    http.side_effect = [
        response(Link='</v1/locations?after=one&orgId=invented-org-a>; rel="next"'),
        response(),
        response(Link='</v1/devices?after=one&orgId=invented-org-b>; rel="next"'),
    ]
    client = make_client({})
    client.pages("/v1/locations", {})
    client._validate_organization()
    with pytest.raises(ValueError, match="organization"):
        client.pages("/v1/devices", {})
    assert http.call_count == 3


@pytest.mark.parametrize("query", ["orgId=", "orgId=%20", "orgId=invented-org-a&orgId=invented-org-b"])
def test_first_link_rejects_invalid_organization(query: str, http: Mock) -> None:
    http.return_value = response(Link=f'</v1/devices?after=one&{query}>; rel="next"')
    with pytest.raises(ValueError, match="organization"):
        make_client({}).pages("/v1/devices", {})
    assert http.call_count == 1


def test_pinned_organization_allows_links_without_org_id(http: Mock) -> None:
    http.side_effect = [
        response(Link='</v1/locations?after=one&orgId=invented-org-a>; rel="next"'),
        response(Link='</v1/locations?after=two>; rel="next"'),
        response(),
    ]
    assert len(make_client({}).pages("/v1/locations", {})) == 3
    assert http.call_count == 3


def test_pinned_organization_is_isolated_per_client(http: Mock) -> None:
    http.side_effect = [
        response(Link='</v1/devices?after=one&orgId=invented-org-a>; rel="next"'),
        response(),
        response(Link='</v1/devices?after=one&orgId=invented-org-b>; rel="next"'),
        response(),
    ]
    assert len(make_client({}).pages("/v1/devices", {})) == 2
    assert len(make_client({}).pages("/v1/devices", {})) == 2
    assert http.call_count == 4


@pytest.mark.parametrize(
    "failure",
    [
        "authentication",
        "permission",
        "timeout",
        "connection",
        "rate_limit",
        "server",
    ],
)
def test_failure_matrix_names_source_resource_and_hides_credentials(failure: str, http: Mock) -> None:
    failures = {
        "authentication": response({"message": "invented-access-value"}, 401),
        "permission": response({"message": "invented-secret-value"}, 403),
        "timeout": requests.Timeout("invented-access-value"),
        "connection": requests.ConnectionError("invented-access-value"),
        "rate_limit": response({"message": "invented-refresh-value"}, 429),
        "server": response({"message": "invented-secret-value"}, 503),
    }
    http.side_effect = [failures[failure]]
    with capture_logs() as logs:
        output = _render_failure(make_client({"retries": 0}))
    assert "Webex" in output
    assert "/v1/locations" in output
    for credential in ["invented-access-value", "invented-secret-value", "invented-refresh-value"]:
        assert credential not in output
        assert credential not in str(logs)


@pytest.mark.parametrize(
    "message",
    [
        "Invalid workspaceType: expected room or desk",
        "Invalid workspaceType; token=invented-access-value",
        "Invalid workspaceType; Authorization: Bearer unknown-bearer-value",
        "Invalid workspaceType; Authorization: Basic unknown-basic-value",
        "Invalid workspaceType; refresh_token=unknown-refresh-value; client_secret=unknown-secret-value",
        "Invalid workspaceType; https://user:unknown-password@host.example/path?token=unknown-url-value",
        "Invalid workspaceType; encoded=" + quote("invented-access-value", safe=""),
    ],
)
def test_query_400_repeats_safe_webex_message(message: str, http: Mock) -> None:
    http.return_value = response({"message": message, "other": "invented-access-value"}, 400)
    with capture_logs() as logs:
        output = _render_failure(make_client({}))
    assert "Webex" in output
    assert "/v1/locations" in output
    assert "HTTP 400" in output
    assert "Invalid workspaceType" in output
    for secret in [
        "invented-access-value",
        "unknown-bearer-value",
        "unknown-basic-value",
        "unknown-refresh-value",
        "unknown-secret-value",
        "unknown-password",
        "unknown-url-value",
    ]:
        assert secret not in output
        assert secret not in str(logs)


@pytest.mark.parametrize("encoding", ["plain", "percent", "form"])
def test_query_400_redacts_credentials_with_special_characters(encoding: str, http: Mock) -> None:
    encodings = {
        "plain": "invented-token/with space+value",
        "percent": quote("invented-token/with space+value", safe=""),
        "form": quote_plus("invented-token/with space+value"),
    }
    http.return_value = response({"message": f"Invalid query; echoed value {encodings[encoding]}"}, 400)
    with capture_logs() as logs:
        output = _render_failure(make_client({"token": "invented-token/with space+value"}))
    assert "Invalid query" in output
    assert "invented-token" not in output
    assert "invented-token" not in str(logs)


@pytest.mark.parametrize("status", [429, 503])
@pytest.mark.parametrize("retry_after", [None, "invalid", "nan", "inf"])
def test_default_backoff_is_capped_until_retry_exhaustion(status: int, retry_after: str | None, http: Mock) -> None:
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    http.return_value = response(status=status, **headers)
    with pytest.raises(WebexHTTPError, match=r"retries exhausted|retry budget exhausted"):
        make_client({"retries": 10}).get("/v1/locations")
    assert http.call_count == 11
    assert [call.args[0] for call in webex_client.time.sleep.call_args_list] == [  # ty: ignore[unresolved-attribute]
        1,
        2,
        4,
        8,
        16,
        32,
        64,
        128,
        256,
        300,
    ]


@pytest.mark.parametrize("failure", [requests.Timeout, requests.ConnectionError])
def test_transport_backoff_is_capped(failure: type[requests.RequestException], http: Mock) -> None:
    http.side_effect = failure("invented failure")
    with pytest.raises(ValueError, match="bounded retries"):
        make_client({"retries": 4, "max_retry_delay": 3}).get("/v1/locations")
    assert http.call_count == 5
    assert [call.args[0] for call in webex_client.time.sleep.call_args_list] == [1, 2, 3, 3]  # ty: ignore[unresolved-attribute]


def test_repeated_endpoint_query_values_survive_pagination(http: Mock) -> None:
    http.side_effect = [response(Link='</v1/example?after=one>; rel="next"'), response()]
    make_client({}).pages("/v1/example?type=a&type=b", {})
    queries = [
        parse_qs(urlsplit(str(requests.Request("GET", call.args[1], params=call.kwargs["params"]).prepare().url)).query)
        for call in http.call_args_list
    ]
    assert queries == [{"type": ["a", "b"]}, {"type": ["a", "b"], "after": ["one"]}]


@pytest.mark.parametrize("org_query", ["orgId=example-org", "orgId=example-org&orgId=example-org"])
def test_endpoint_organization_with_repeated_values(org_query: str, http: Mock) -> None:
    make_client({}).pages(f"/v1/example?{org_query}", {})
    prepared = requests.Request("GET", http.call_args.args[1], params=http.call_args.kwargs["params"]).prepare()
    assert parse_qs(urlsplit(str(prepared.url)).query)["orgId"] == ["example-org"] * org_query.count("orgId=")


def test_null_initial_cursors_allow_server_continuation(http: Mock) -> None:
    http.side_effect = [response(Link='</v1/example?after=one>; rel="next"'), response()]
    make_client({}).pages("/v1/example?before=ignored", {"before": None, "after": None})
    assert urlsplit(http.call_args_list[1].args[1]).query == "after=one"
