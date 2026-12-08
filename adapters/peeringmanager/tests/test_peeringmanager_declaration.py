"""The declaration states the destination role, the write operations and the schema read, and Sync accepts it."""

from __future__ import annotations

import importlib
import inspect
import json
import tomllib
from pathlib import Path

from infrahub_sync_peeringmanager.adapter import PeeringmanagerAdapter

PROJECT = Path(__file__).parents[1]
DECLARATION = PROJECT / "infrahub-sync-adapter.json"


def test_sync_accepts_the_declaration_of_a_destination() -> None:
    """Read as Sync reads the declaration of a source project, which leaves out `python_tag` and `platform`."""
    # Imported at run time: the Sync wheel of the lock predates registered adapters, so the type check cannot
    # resolve these modules; the tests run against the Sync checkout of spec 036.
    libraries = importlib.import_module("infrahub_sync.adapter_files.libraries")
    parse_declaration = importlib.import_module("infrahub_sync.adapter_files.declaration").parse_declaration
    document = json.loads(DECLARATION.read_text(encoding="utf-8"))
    document.setdefault("python_tag", libraries.PURE_PYTHON_TAG)
    document.setdefault("platform", libraries.PURE_PLATFORM)

    declaration = parse_declaration(json.dumps(document).encode())

    assert set(declaration.roles) == {"source", "destination"}
    assert set(declaration.destination_write_operations) == {"create", "update"}
    assert declaration.destination_schema_read is True


def test_the_declaration_and_the_project_state_the_same_version() -> None:
    project = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))

    assert json.loads(DECLARATION.read_text(encoding="utf-8"))["version"] == project["project"]["version"]


def test_the_adapter_class_offers_the_members_of_the_contract() -> None:
    for member in ("read_destination_schema", "new_peer_resolver", "apply_planned_operation", "read_planned_nodes"):
        assert callable(getattr(PeeringmanagerAdapter, member))
    # Sync calls the schema read on the class, without an instance (spec 036 of Sync, FR-003).
    assert isinstance(inspect.getattr_static(PeeringmanagerAdapter, "read_destination_schema"), classmethod)
    assert isinstance(inspect.getattr_static(PeeringmanagerAdapter, "destination_binding"), property)
