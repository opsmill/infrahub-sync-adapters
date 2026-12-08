"""The Peering Manager adapter: a source, and a destination that Sync applies a saved plan to.

Peering Manager is built on Django REST Framework. The adapter subclasses the destination base of the `genericrestapi`
adapter (`infrahub_sync_genericrestapi.drf`), which reads every page of a list, writes with POST and PATCH, and reads
the destination schema from the OpenAPI document at `api/schema/?format=json`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from infrahub_sync_genericrestapi.adapter import GenericrestapiModel
from infrahub_sync_genericrestapi.drf import DjangoRestDestinationAdapter

if TYPE_CHECKING:
    from infrahub_sync import (
        SyncAdapter,
        SyncConfig,
    )

DEFAULT_SETTINGS: dict[str, Any] = {
    "auth_method": "token",
    "api_endpoint": "/api",
    "url_env_vars": ["PEERING_MANAGER_ADDRESS", "PEERING_MANAGER_URL"],
    "token_env_vars": ["PEERING_MANAGER_TOKEN"],
    "username_env_vars": ["PEERING_MANAGER_USERNAME"],
    "password_env_vars": ["PEERING_MANAGER_PASSWORD"],
    "response_key_pattern": "results",
}
"""The settings that the adapter uses when the configuration does not set them."""


class PeeringmanagerAdapter(DjangoRestDestinationAdapter):
    """Peering Manager adapter, a Django REST Framework destination."""

    schema_document_path: ClassVar[str] = "schema/"
    schema_document_params: ClassVar[dict[str, str]] = {"format": "json"}
    schema_default_settings: ClassVar[dict[str, Any]] = {"api_endpoint": "/api", "auth_method": "token"}

    def __init__(self, target: str, adapter: SyncAdapter, config: SyncConfig, **kwargs) -> None:
        settings = {**DEFAULT_SETTINGS, **(adapter.settings or {})}
        super().__init__(
            target=target,
            adapter=adapter.model_copy(update={"settings": settings}),
            config=config,
            adapter_type="PeeringManager",
            **kwargs,
        )


class PeeringmanagerModel(GenericrestapiModel):
    """PeeringManager model that extends the generic REST API model."""
