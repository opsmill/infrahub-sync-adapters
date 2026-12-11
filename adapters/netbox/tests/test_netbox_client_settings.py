"""The real `pynetbox` client that the adapter builds carries the url and the token of its settings.

Moved from `tests/compose/test_source_credentials.py` of the Sync repository, where it built the
NetBox module of the Sync package. The settings are the whole authority, in a registered run and in
direct use: the adapter reads no variable of the environment for an address or a credential. `pynetbox.api()` sends no
request, so the construction runs offline.
"""

from __future__ import annotations

import pytest

from infrahub_sync import SyncAdapter, SyncConfig
from infrahub_sync_netbox.adapter import NetboxAdapter

DECLARED_URL = "https://netbox.declared.invalid"
DECLARED_TOKEN = "declared-token-for-a-test-only"  # noqa: S105 - a value of this test, not a secret
AMBIENT_URL = "https://netbox.ambient.invalid"
AMBIENT_TOKEN = "ambient-token-for-a-test-only"  # noqa: S105 - a value of this test, not a secret
REGISTERED_CONTEXT = "_infrahub_sync_registered_context"


def _config(settings: dict[str, object]) -> SyncConfig:
    return SyncConfig(
        name="netbox-client-settings",
        source=SyncAdapter(name="netbox", settings=settings),
        destination=SyncAdapter(name="infrahub", settings={"url": "https://infrahub.invalid"}),
        schema_mapping=[],
    )


@pytest.fixture(autouse=True)
def _ambient(monkeypatch: pytest.MonkeyPatch) -> None:
    """The worker holds a conflicting address and token in its environment."""
    monkeypatch.setenv("NETBOX_ADDRESS", AMBIENT_URL)
    monkeypatch.setenv("NETBOX_URL", AMBIENT_URL)
    monkeypatch.setenv("NETBOX_TOKEN", AMBIENT_TOKEN)


@pytest.mark.parametrize("registered", [True, False], ids=["registered", "direct"])
def test_a_run_builds_the_client_from_its_settings_only(registered: bool) -> None:  # noqa: FBT001
    settings: dict[str, object] = {"url": DECLARED_URL, "token": DECLARED_TOKEN}
    if registered:
        settings[REGISTERED_CONTEXT] = True
    config = _config(settings)

    adapter = NetboxAdapter(target="source", adapter=config.source, config=config)

    assert adapter.client.base_url == f"{DECLARED_URL}/api"
    assert adapter.client.token == DECLARED_TOKEN


@pytest.mark.parametrize("registered", [True, False], ids=["registered", "direct"])
def test_a_run_without_a_token_in_its_settings_is_refused(registered: bool) -> None:  # noqa: FBT001
    settings: dict[str, object] = {"url": DECLARED_URL}
    if registered:
        settings[REGISTERED_CONTEXT] = True
    config = _config(settings)

    with pytest.raises(ValueError, match="Both url and token must be specified"):
        NetboxAdapter(target="source", adapter=config.source, config=config)
