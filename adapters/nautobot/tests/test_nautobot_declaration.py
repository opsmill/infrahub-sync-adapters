"""The declaration states the source role only, and the class offers the schema read for a later destination role."""

from __future__ import annotations

import importlib
import inspect
import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from infrahub_sync_nautobot.adapter import NautobotAdapter

PROJECT = Path(__file__).parents[1]
DECLARATION = PROJECT / "infrahub-sync-adapter.json"


def _parse(document: dict[str, Any]) -> Any:  # noqa: ANN401 - the declaration class of Sync
    """Read as Sync reads the declaration of a source project, which leaves out `python_tag` and `platform`."""
    # Imported at run time: the Sync wheel of the lock predates registered adapters; the tests run against the Sync
    # checkout of spec 036.
    libraries = importlib.import_module("infrahub_sync.adapter_files.libraries")
    parse_declaration = importlib.import_module("infrahub_sync.adapter_files.declaration").parse_declaration
    document = {"python_tag": libraries.PURE_PYTHON_TAG, "platform": libraries.PURE_PLATFORM, **document}
    return parse_declaration(json.dumps(document).encode())


def test_sync_accepts_the_declaration_of_a_source_without_the_schema_read() -> None:
    declaration = _parse(json.loads(DECLARATION.read_text(encoding="utf-8")))

    assert declaration.roles == ("source",)
    assert declaration.destination_schema_read is False
    assert declaration.destination_write_operations == ()


def test_sync_refuses_the_schema_read_without_the_destination_role() -> None:
    # Why the declaration does not state `destination_schema_read` yet: Sync accepts it only with the role
    # `destination` (`AdapterFileDeclaration`, spec 036 of Sync, FR-002), and the write to Nautobot is not written yet.
    document = json.loads(DECLARATION.read_text(encoding="utf-8"))
    document["destination_schema_read"] = True

    with pytest.raises(Exception, match="only with the role destination"):
        _parse(document)


def test_the_declaration_and_the_project_state_the_same_version() -> None:
    project = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))

    assert json.loads(DECLARATION.read_text(encoding="utf-8"))["version"] == project["project"]["version"]


def test_the_schema_read_is_a_class_method() -> None:
    # Sync calls the schema read on the class, without an instance (spec 036 of Sync, FR-003).
    assert isinstance(inspect.getattr_static(NautobotAdapter, "read_destination_schema"), classmethod)
