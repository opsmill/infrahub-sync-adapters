"""The example configuration of this repository and the recorded Peering Manager document, for the tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from infrahub_sync import SyncConfig

HERE = Path(__file__).parent
EXAMPLE = HERE.parents[2] / "examples" / "infrahub_to_peering-manager" / "config.yml"
DOCUMENT_PATH = HERE / "fixtures" / "peering-manager-1.11.1-openapi.json"


def example_data() -> dict[str, Any]:
    """The example configuration, as a mapping."""
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def example_config() -> SyncConfig:
    """The example configuration, as Sync reads it."""
    return SyncConfig(**example_data())


def recorded_document() -> dict[str, Any]:
    """The OpenAPI document of the Peering Manager demo, version 1.11.1, cut down to the example's endpoints."""
    return json.loads(DOCUMENT_PATH.read_text(encoding="utf-8"))
