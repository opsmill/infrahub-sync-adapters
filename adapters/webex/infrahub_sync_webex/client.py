"""Read-only Webex HTTP transport and validated source configuration."""

from __future__ import annotations

import math
import re
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Literal
from urllib.parse import parse_qs, parse_qsl, quote, quote_plus, urlencode, urljoin, urlsplit, urlunsplit

import requests
import structlog
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from infrahub_sync.adapters.rest_api_client import RestApiClient
from infrahub_sync.configuration.credentials import declared_settings

logger = structlog.get_logger(__name__)


class WebexResource(BaseModel):
    """Per-mapping extraction options, keyed by destination model name."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    response_key: str | None = "items"
    params: dict[str, Any] = Field(default_factory=dict)
    page_size: int | None = Field(default=None, gt=0)
    parent: str | None = None
    details: str | None = None
    read_only: bool = False


class WebexSettings(BaseModel):
    """Connection settings. The access token is the setting `token`, which the client takes out first."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    url: str = "https://webexapis.com"
    auth_method: Literal["token"] = "token"
    timeout: float = Field(default=30, gt=0, allow_inf_nan=False)
    retries: int = Field(default=3, ge=0)
    max_retry_delay: float = Field(default=300, gt=0, allow_inf_nan=False)
    page_size: int = Field(default=100, gt=0)
    org_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    resources: dict[str, WebexResource] = Field(default_factory=dict)


# The setting that holds the access token. Sync fills it from a stored credential in a registered sync.
CREDENTIAL_SETTING = "token"
# The settings that named an environment variable. The client reads no environment variable and refuses them.
ENVIRONMENT_NAME_SETTINGS = ("token_env", "client_id_env", "client_secret_env", "refresh_token_env")


def has_environment_reference(value: Any) -> bool:
    """Whether a setting value holds an `{env: NAME}` reference, which the client refuses."""
    if isinstance(value, dict) and set(value) == {"env"} and isinstance(value["env"], str):
        return True
    if isinstance(value, dict):
        return any(has_environment_reference(item) for item in value.values())
    if isinstance(value, list):
        return any(has_environment_reference(item) for item in value)
    return False


def settings_token(settings: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Split the settings into the connection settings and the access token.

    The token is the setting `token`. In a registered sync, Sync fills it from the stored credential that
    the source block names. The environment is not read, in a registered sync or in direct use: a setting
    that names an environment variable and an `{env: ...}` reference are refused. An `auth_method` other
    than `token` is refused too: the client does not sign in as a service app. A message names settings,
    never a value.
    """
    declared = declared_settings(settings)
    names = sorted(name for name in ENVIRONMENT_NAME_SETTINGS if name in declared)
    if names:
        msg = (
            f"Webex: the setting(s) {', '.join(names)} are not available: they name environment variables, "
            "and the client reads no environment variable. Declare the access token in the setting token, "
            "or name a stored credential in the source block of the sync configuration."
        )
        raise ValueError(msg)
    if has_environment_reference(declared):
        msg = (
            "Webex: an env reference is not available: the client reads no environment variable; "
            "state each value, such as the token, org_id or a query parameter, in the source settings"
        )
        raise ValueError(msg)
    if declared.get("auth_method", "token") != "token":
        msg = (
            "Webex: only auth_method token is available: the client does not sign in as a service app, "
            "and reads no client ID, client secret or refresh token. Declare the access token in the setting "
            "token, or name a stored credential in the source block of the sync configuration."
        )
        raise ValueError(msg)
    token = declared.get(CREDENTIAL_SETTING)
    if not isinstance(token, str) or not token:
        msg = (
            "Webex: the sync configuration gives no value for the setting token; declare the access token "
            "in the setting token, or name a stored credential with the field token in the source block"
        )
        raise ValueError(msg)
    return {key: value for key, value in declared.items() if key != CREDENTIAL_SETTING}, token


class WebexHTTPError(ValueError):
    """A safe Webex HTTP failure with a status usable by resource loaders."""

    def __init__(self, status: int, resource: str, reason: str) -> None:
        self.status = status
        super().__init__(f"Webex: {resource}: HTTP {status}: {reason}")


class WebexClient(RestApiClient):
    """GET-only client with Link pagination, authenticated with the access token of the settings."""

    def __init__(self, settings: dict[str, Any]) -> None:  # pylint: disable=super-init-not-called
        settings, token = settings_token(settings)
        try:
            self.options = WebexSettings.model_validate(settings)
        except ValidationError:
            msg = "Webex: invalid source settings; check the documented connection/resource options"
            raise ValueError(msg) from None
        self.base_url = self.options.url.rstrip("/")
        origin = urlsplit(self.base_url)
        extra_components = any((origin.username, origin.password, origin.path, origin.query, origin.fragment))
        if origin.scheme != "https" or not origin.hostname or extra_components:
            msg = "Webex: url must be an HTTPS origin without credentials, path, query or fragment"
            raise ValueError(msg)
        self.timeout = self.options.timeout
        self._token = token
        self.request_count = 0
        self._credentials: set[str] = {self._token}
        self._validate_organization()
        self._linked_org_id: str | None = None

    def _validate_organization(self) -> None:
        """Resolve one project scope, allowing resources to omit unsupported orgId."""
        candidates = [self.options.org_id, self.options.params.get("orgId")]
        candidates.extend(item.params.get("orgId") for item in self.options.resources.values())
        organizations = set()
        for value in candidates:
            if value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                msg = "Webex: orgId must be a fixed nonempty organization identifier"
                raise ValueError(msg)
            organizations.add(value)
        if len(organizations) > 1:
            msg = "Webex: one organization per project; resource orgId cannot differ from the project organization"
            raise ValueError(msg)
        self.options.org_id = next(iter(organizations), None)

    def _url(self, endpoint: str) -> str:
        url = urljoin(self.base_url + "/", endpoint)
        parts = urlsplit(url)
        origin = urlsplit(self.base_url)
        if (
            (parts.scheme, parts.netloc) != (origin.scheme, origin.netloc)
            or parts.username
            or parts.password
            or parts.fragment
        ):
            msg = "Webex: refused an endpoint, redirect or pagination link outside the configured HTTPS origin"
            raise ValueError(msg)
        linked_orgs = parse_qs(parts.query, keep_blank_values=True).get("orgId", [])
        if linked_orgs:
            organization = self.options.org_id or self._linked_org_id or linked_orgs[0]
            if any(not value.strip() or value != organization for value in linked_orgs):
                msg = "Webex: endpoint or pagination orgId differs from the project organization"
                raise ValueError(msg)
            self._linked_org_id = linked_orgs[0]
        return url

    def _redact(self, text: str) -> str:
        for secret in sorted(self._credentials, key=lambda value: -len(value)):
            for encoded in (secret, quote(secret, safe=""), quote_plus(secret)):
                text = text.replace(encoded, "[redacted]")
        text = re.sub(r"https?://\S+", "[redacted URL]", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(Bearer|Basic)\s+\S+", r"\1 [redacted]", text, flags=re.IGNORECASE)
        text = re.sub(
            r"\b(authorization|(?:access|refresh)[_ -]?token|token|client[_ -]?(?:secret|id)|password|secret|api[_ -]?key)"
            r"[\"']?\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)",
            r"\1=[redacted]",
            text,
            flags=re.IGNORECASE,
        )
        return " ".join(text.split())

    def resource_name(self, endpoint: str) -> str:
        """Return an endpoint path with credentials and query values excluded."""
        return self._redact(urlsplit(endpoint).path)

    @staticmethod
    def _retry_after(response: requests.Response) -> float | None:
        """Return a valid server-requested delay, or None for default backoff."""
        value = response.headers.get("Retry-After", "")
        try:
            delay = float(value)
        except ValueError:
            try:
                delay = (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                return None
        return max(0.0, delay) if math.isfinite(delay) else None

    def _perform_request(
        self,
        method: Literal["GET"],
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> requests.Response:
        if method != "GET":
            msg = "Webex: only GET data requests are permitted"
            raise ValueError(msg)
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self._token}"}
        self.request_count += 1
        logger.debug("Webex request", resource=self.resource_name(url), method=method, requests=self.request_count)
        return requests.request(
            method,
            url,
            headers=headers,
            params=params,
            timeout=self.timeout,
            allow_redirects=False,
        )

    def _send(self, method: Literal["GET"], url: str, *, params: dict[str, Any] | None = None) -> requests.Response:
        resource = self.resource_name(url)
        for attempt in range(self.options.retries + 1):
            try:
                response = self._perform_request(method, url, params=params)
            except (requests.Timeout, requests.ConnectionError):
                if attempt == self.options.retries:
                    msg = f"Webex: {resource}: timeout or connection failure after bounded retries"
                    raise ValueError(msg) from None
                time.sleep(min(2**attempt, self.options.max_retry_delay))
                continue
            except requests.RequestException:
                msg = f"Webex: {resource}: request failed"
                raise ValueError(msg) from None
            status = response.status_code
            if not isinstance(status, int):
                msg = f"Webex: {resource}: response lacks an HTTP status"
                raise TypeError(msg)
            if status == 429 or status >= 500:
                if attempt < self.options.retries:
                    delay = self._retry_after(response)
                    if delay is not None and delay > self.options.max_retry_delay:
                        reason = f"Retry-After of {delay:.0f}s exceeds max_retry_delay of {self.options.max_retry_delay:.0f}s"
                        raise WebexHTTPError(status, resource, reason)
                    if delay is None:
                        delay = min(2**attempt, self.options.max_retry_delay)
                    logger.warning("Webex retry", resource=resource, status=status, delay=delay)
                    time.sleep(delay)
                    continue
                reason = "rate limit retry budget exhausted" if status == 429 else "server retries exhausted"
                raise WebexHTTPError(status, resource, reason)
            return response
        msg = "Webex: retry budget exhausted"
        raise ValueError(msg)

    @staticmethod
    def _json(response: requests.Response, resource: str) -> Any:
        try:
            return response.json()
        except (ValueError, requests.exceptions.JSONDecodeError):
            msg = f"Webex: {resource}: response is not valid JSON"
            raise ValueError(msg) from None

    def _query_error(self, response: requests.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            return "request rejected; check endpoint and query settings"
        if isinstance(payload, dict) and isinstance(payload.get("message"), str):
            return f"query rejected: {self._redact(payload['message'])}"
        return "request rejected; check endpoint and query settings"

    def _get_response(self, endpoint: str, params: dict[str, Any] | None = None) -> requests.Response:
        url = self._url(endpoint)
        resource = self.resource_name(endpoint)
        organization = self.options.org_id or self._linked_org_id
        if params and params.get("orgId") is not None:
            organizations = params["orgId"] if isinstance(params["orgId"], list) else [params["orgId"]]
            if any(value != organization for value in organizations):
                msg = f"Webex: {resource}: query orgId differs from the project organization"
                raise ValueError(msg)
        response = self._send("GET", url, params=params)
        if response.status_code == 401:
            raise WebexHTTPError(401, resource, "authentication failed")
        if response.status_code == 403:
            raise WebexHTTPError(403, resource, "credential lacks permission for this resource")
        status = response.status_code
        if not isinstance(status, int):
            msg = f"Webex: {resource}: response lacks an HTTP status"
            raise TypeError(msg)
        if status == 400:
            raise WebexHTTPError(status, resource, self._query_error(response))
        if not 200 <= status < 300:
            raise WebexHTTPError(status, resource, "request rejected; check endpoint and query settings")
        return response

    def request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> Any:
        """Read JSON; reject inherited REST mutation helpers unconditionally."""
        if method != "GET" or data is not None:
            msg = "Webex: this adapter permits only GET data requests"
            raise ValueError(msg)
        return self._json(self._get_response(endpoint, params), self.resource_name(endpoint))

    def pages(self, endpoint: str, params: dict[str, Any]) -> list[Any]:
        """Read all pages, including empty intermediate pages, without leaking credentials."""
        parts = urlsplit(endpoint)
        omitted = {key for key, value in params.items() if value is None and key not in {"before", "after"}}
        path_params = {
            key: values[0] if len(values) == 1 else values
            for key, values in parse_qs(parts.query, keep_blank_values=True).items()
        }
        params = {
            key: value
            for key, value in (path_params | params).items()
            if value is not None and key not in {"before", "after"}
        }
        # Validate and pin the effective organization before stripping the endpoint query.
        self._url(urlunsplit(parts._replace(query=urlencode(params, doseq=True))))
        endpoint = urlunsplit(parts._replace(query=""))
        request_start = self.request_count
        pages: list[Any] = []
        seen: set[str] = set()
        next_url = self._url(endpoint)
        next_params: dict[str, Any] | None = params
        while next_url:
            prepared = requests.Request("GET", next_url, params=next_params).prepare()
            fingerprint = prepared.url or next_url
            if fingerprint in seen:
                msg = f"Webex: {self.resource_name(endpoint)}: pagination cycle detected"
                raise ValueError(msg)
            seen.add(fingerprint)
            response = self._get_response(next_url, next_params)
            pages.append(self._json(response, self.resource_name(endpoint)))
            link = response.links.get("next", {}).get("url")
            if link:
                linked = urlsplit(urljoin(next_url, link))
                query = [
                    (key, value) for key, value in parse_qsl(linked.query, keep_blank_values=True) if key not in omitted
                ]
                next_url = self._url(urlunsplit(linked._replace(query=urlencode(query))))
            else:
                next_url = ""
            linked_params = parse_qs(urlsplit(next_url).query, keep_blank_values=True)
            next_params = {key: value for key, value in params.items() if key not in linked_params} or None
        logger.info(
            "Webex resource fetched",
            resource=self.resource_name(endpoint),
            requests=self.request_count - request_start,
            total_requests=self.request_count,
        )
        return pages
