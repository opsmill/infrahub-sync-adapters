"""Tests of the Microsoft Graph adapter credentials: where the tenant ID, client ID and secret come from, and which credential is built."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

pytest.importorskip("msgraph")

from azure.identity.aio import ClientSecretCredential
from msgraphsync_fakes import MSGRAPH_ENV, FakeCredential, GraphRouter, set_msgraphsync_env

from infrahub_sync_msgraphsync import adapter as msgraphsync
from infrahub_sync_msgraphsync.adapter import (
    MsgraphClient,
    MsgraphConfigError,
    MsgraphSettings,
    build_credential,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

SETTINGS_TENANT = "00000000-0000-0000-0000-000000000003"
SETTINGS_CLIENT = "00000000-0000-0000-0000-000000000004"
SECRET = "not-a-real-secret"  # noqa: S105 - fake value, tests check that it never appears in repr or messages
CREDENTIALS = {"tenant_id": SETTINGS_TENANT, "client_id": SETTINGS_CLIENT, "client_secret": SECRET}


class RecordedCredential(FakeCredential):
    """A fake credential that keeps the arguments it was constructed with."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ANN401 - records any constructor call
        super().__init__()
        self.args = args
        self.kwargs = kwargs


class CredentialRecorder:
    """Replacement for a credential class: each call builds a `RecordedCredential` and keeps it in `built`."""

    def __init__(self) -> None:
        self.built: list[RecordedCredential] = []

    def __call__(self, *args: Any, **kwargs: Any) -> RecordedCredential:  # noqa: ANN401 - same signature as the class
        credential = RecordedCredential(*args, **kwargs)
        self.built.append(credential)
        return credential


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> CredentialRecorder:
    """Replace the Azure credential class in `msgraphsync` with a recorder."""
    recorded = CredentialRecorder()
    monkeypatch.setattr(msgraphsync, "ClientSecretCredential", recorded)
    return recorded


@pytest.fixture(autouse=True)
def ambient(monkeypatch: pytest.MonkeyPatch) -> None:
    """The environment holds `MSGRAPH_*` values that differ from the settings; the adapter must not read them."""
    set_msgraphsync_env(monkeypatch)


def make_settings(raw: Mapping[str, Any] | None) -> MsgraphSettings:
    return MsgraphSettings.from_settings(raw)


def configured(raw: Mapping[str, Any]) -> MsgraphSettings:
    """The settings `raw`, with the credentials declared."""
    return MsgraphSettings.from_settings({**CREDENTIALS, **raw})


def test_client_secret_auth_builds_client_secret_credential_from_settings(recorder: CredentialRecorder) -> None:
    credential = build_credential(make_settings({"auth": "client_secret", **CREDENTIALS}))

    assert recorder.built == [credential]
    assert credential.args == (SETTINGS_TENANT, SETTINGS_CLIENT, SECRET)
    assert credential.kwargs == {}


def test_client_secret_is_the_default_auth(recorder: CredentialRecorder) -> None:
    credential = build_credential(make_settings(dict(CREDENTIALS)))

    assert recorder.built == [credential]


@pytest.mark.usefixtures("recorder")
def test_the_environment_is_never_read() -> None:
    settings = make_settings(dict(CREDENTIALS))
    credential = build_credential(settings)

    assert (settings.tenant_id, settings.client_id, settings.client_secret) == (
        SETTINGS_TENANT,
        SETTINGS_CLIENT,
        SECRET,
    )
    assert credential.args == (SETTINGS_TENANT, SETTINGS_CLIENT, SECRET)
    assert set(MSGRAPH_ENV.values()).isdisjoint(credential.args)


@pytest.mark.parametrize("missing", ["tenant_id", "client_id", "client_secret"])
def test_a_missing_value_is_not_filled_from_the_environment(missing: str) -> None:
    raw = {key: value for key, value in CREDENTIALS.items() if key != missing}

    with pytest.raises(MsgraphConfigError) as excinfo:
        make_settings(raw)

    message = str(excinfo.value)
    assert f"Declare the setting(s): {missing}." in message
    assert "MSGRAPH_" not in message
    assert SECRET not in message


def test_missing_everything_names_the_three_settings() -> None:
    with pytest.raises(MsgraphConfigError, match=r"Declare the setting\(s\): tenant_id, client_id, client_secret\."):
        make_settings({})


@pytest.mark.parametrize("raw", [{"auth": "default"}, {"auth": "default", **CREDENTIALS}])
def test_auth_default_is_refused_and_builds_no_credential(recorder: CredentialRecorder, raw: Mapping[str, Any]) -> None:
    with pytest.raises(MsgraphConfigError) as excinfo:
        make_settings(raw)

    message = str(excinfo.value)
    assert message.startswith("auth 'default' is not available: it reads the Azure credentials of the environment.")
    assert SECRET not in message
    assert recorder.built == []


def test_build_credential_returns_the_real_azure_credential_without_contacting_azure() -> None:
    credential = build_credential(make_settings(dict(CREDENTIALS)))
    try:
        assert isinstance(credential, ClientSecretCredential)
    finally:
        asyncio.run(credential.close())


def test_repr_of_settings_does_not_contain_the_secret() -> None:
    settings = make_settings(dict(CREDENTIALS))

    assert settings.client_secret == SECRET
    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert SETTINGS_TENANT in repr(settings)


def test_built_credential_is_closed_when_graph_client_exits(recorder: CredentialRecorder) -> None:
    async def open_and_exit() -> None:
        async with MsgraphClient(make_settings(dict(CREDENTIALS)), transport=GraphRouter().transport):
            pass

    asyncio.run(open_and_exit())

    assert len(recorder.built) == 1
    assert recorder.built[0].closed is True


@pytest.mark.parametrize(
    ("raw", "setting"),
    [
        pytest.param({"page_size": 0}, "'page_size'", id="page-size-zero"),
        pytest.param({"page_size": 1000}, "'page_size'", id="page-size-above-maximum"),
        pytest.param({"page_size": "abc"}, "'page_size'", id="page-size-not-integer"),
        pytest.param({"membership": "nested"}, "'membership'", id="membership-nested"),
        pytest.param({"auth": "token"}, "'auth'", id="auth-token"),
        pytest.param({"graph_url": "http://graph.example.com/v1.0"}, "'graph_url'", id="graph-url-http"),
        pytest.param({"timeout": 0}, "'timeout'", id="timeout-zero"),
        pytest.param({"max_retries": 11}, "'max_retries'", id="max-retries-above-maximum"),
        pytest.param({"scope": "users"}, "setting(s): scope", id="unknown-top-level-key"),
        pytest.param(
            {"collections": {"accounts": {"filter": "accountEnabled eq true"}}},
            "'collections.accounts.resource'",
            id="collection-without-resource",
        ),
        pytest.param(
            {"collections": {"accounts": {"resource": "devices"}}},
            "'collections.accounts.resource'",
            id="collection-resource-devices",
        ),
        pytest.param(
            {"collections": {"accounts": {"resource": "users", "top": 10}}},
            "'collections.accounts' has unknown key(s): top",
            id="collection-unknown-key",
        ),
        pytest.param(
            {"collections": {"accounts": {"resource": "users", "advanced_query": "yes"}}},
            "'collections.accounts.advanced_query'",
            id="advanced-query-not-boolean",
        ),
        pytest.param({"select": {"devices": ["id"]}}, "'select' has key 'devices'", id="select-key-devices"),
    ],
)
def test_invalid_setting_raises_config_error_naming_the_setting(raw: Mapping[str, Any], setting: str) -> None:
    with pytest.raises(MsgraphConfigError) as excinfo:
        configured(raw)

    assert setting in str(excinfo.value)


def test_given_credential_is_closed_when_graph_client_exits_on_error() -> None:
    credential = FakeCredential()

    async def open_and_fail() -> None:
        async with MsgraphClient(configured({}), transport=GraphRouter().transport, credential=credential):
            msg = "fake failure inside the client block"
            raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="fake failure"):
        asyncio.run(open_and_fail())

    assert credential.closed is True


def test_credential_is_closed_when_graph_client_setup_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    credential = FakeCredential()

    def failing_adapter(*_args: object, **_kwargs: object) -> None:
        msg = "fake failure while building the request adapter"
        raise RuntimeError(msg)

    monkeypatch.setattr(msgraphsync, "GraphRequestAdapter", failing_adapter)

    async def open_client() -> None:
        async with MsgraphClient(configured({}), transport=GraphRouter().transport, credential=credential):
            pass

    with pytest.raises(RuntimeError, match="fake failure while building"):
        asyncio.run(open_client())

    assert credential.closed is True


def test_member_of_users_collection_is_accepted() -> None:
    settings = configured({"collections": {"room_accounts": {"resource": "users", "member_of": SETTINGS_TENANT}}})

    assert settings.collections["room_accounts"].member_of == SETTINGS_TENANT


@pytest.mark.parametrize("member_of", ["", "   ", None, 42, False, []])
def test_member_of_requires_a_non_empty_string(member_of: object) -> None:
    with pytest.raises(MsgraphConfigError, match=r"collections\.room_accounts\.member_of.*non-empty string"):
        configured({"collections": {"room_accounts": {"resource": "users", "member_of": member_of}}})


def test_member_of_groups_collection_is_refused() -> None:
    with pytest.raises(MsgraphConfigError, match=r"member_of.*only with resource 'users'"):
        configured({"collections": {"room_accounts": {"resource": "groups", "member_of": SETTINGS_TENANT}}})


def test_unknown_collection_key_lists_member_of() -> None:
    with pytest.raises(MsgraphConfigError, match="Allowed keys: resource, filter, advanced_query, member_of"):
        configured({"collections": {"room_accounts": {"resource": "users", "unknown": True}}})
