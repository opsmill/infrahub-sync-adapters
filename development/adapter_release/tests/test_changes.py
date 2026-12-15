"""Tests of the commands that find changed adapters, prepare a release and read release notes."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from conftest import Workspace, git

from adapter_release import main
from adapter_release.changes import (
    MAJOR,
    MINOR,
    PATCH,
    bump_level,
    changed_adapters,
    fragment_type,
    prepare,
    release_notes,
)
from adapter_release.release import ReleaseError

if TYPE_CHECKING:
    from pathlib import Path


def add_file(workspace: Workspace, path: str, text: str = "text\n") -> None:
    target = workspace.repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def branch(workspace: Workspace) -> str:
    """Start the branch `work` and return the commit it starts from."""
    git(workspace.repo, "switch", "-q", "-c", "work")
    return git(workspace.repo, "rev-parse", "HEAD").strip()


def version_of(workspace: Workspace, name: str) -> tuple[str, str]:
    adapter = workspace.repo / "adapters" / name
    pyproject = (adapter / "pyproject.toml").read_text(encoding="utf-8")
    declaration = json.loads((adapter / "infrahub-sync-adapter.json").read_text(encoding="utf-8"))
    return pyproject.split('version = "')[1].split('"')[0], declaration["version"]


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("+schema-read.added.md", "added"),
        ("123.fixed.md", "fixed"),
        ("123.fixed.2.md", "fixed"),
        ("123.unknown.fixed.md", "fixed"),
        ("123.unknown.md", None),
        ("README.md", None),
        ("123.fixed.txt", None),
    ],
)
def test_fragment_type(filename: str, expected: str | None) -> None:
    assert fragment_type(filename) == expected


@pytest.mark.parametrize(
    ("types", "expected"),
    [(["fixed"], PATCH), (["fixed", "added"], MINOR), (["changed", "removed"], MAJOR), (["housekeeping"], PATCH)],
)
def test_bump_level(types: list[str], expected: int) -> None:
    assert bump_level(types) == expected


def test_changed_a_change_to_a_source_counts_for_its_dependents(workspace: Workspace) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/genericrestapi/infrahub_sync_genericrestapi/client.py")
    workspace.commit()

    result = changed_adapters(workspace.repo, start)

    assert result["direct"] == ["genericrestapi"]
    assert result["affected"] == ["genericrestapi", "peeringmanager"]
    assert result["missing_fragments"] == ["genericrestapi"]


def test_changed_a_new_fragment_satisfies_the_check(workspace: Workspace) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/netbox/infrahub_sync_netbox/adapter.py")
    add_file(workspace, "adapters/netbox/changelog/+schema.added.md")
    workspace.commit()

    result = changed_adapters(workspace.repo, start)

    assert result["direct"] == ["netbox"]
    assert result["missing_fragments"] == []


def test_changed_a_fragment_alone_changes_no_adapter(workspace: Workspace) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/netbox/changelog/+schema.added.md")
    add_file(workspace, "README.md")
    workspace.commit()

    result = changed_adapters(workspace.repo, start)

    assert result["direct"] == []
    assert result["affected"] == []


def test_changed_a_fragment_of_unknown_type_does_not_count(workspace: Workspace) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/netbox/infrahub_sync_netbox/adapter.py")
    add_file(workspace, "adapters/netbox/changelog/+schema.feature.md")
    workspace.commit()

    assert changed_adapters(workspace.repo, start)["missing_fragments"] == ["netbox"]


@pytest.mark.parametrize(
    "path", ["examples/netbox_to_infrahub/config.yml", "tests/data/snapshot.json", "development/netbox/data.py"]
)
def test_changed_a_shared_test_input_selects_every_adapter(workspace: Workspace, path: str) -> None:
    start = branch(workspace)
    add_file(workspace, path)
    workspace.commit()

    result = changed_adapters(workspace.repo, start)

    assert result["direct"] == []
    assert result["affected"] == ["genericrestapi", "netbox", "peeringmanager"]
    assert result["missing_fragments"] == []


def test_changed_the_base_is_the_merge_base(workspace: Workspace) -> None:
    branch(workspace)
    add_file(workspace, "adapters/netbox/infrahub_sync_netbox/adapter.py")
    workspace.commit()
    git(workspace.repo, "switch", "-q", "main")
    add_file(workspace, "adapters/genericrestapi/infrahub_sync_genericrestapi/client.py")
    workspace.commit()
    git(workspace.repo, "switch", "-q", "work")

    assert changed_adapters(workspace.repo, "main")["direct"] == ["netbox"]


@pytest.mark.parametrize("base", ["0" * 40, "", "no-such-branch"])
def test_changed_an_unknown_base_selects_every_adapter(workspace: Workspace, base: str) -> None:
    result = changed_adapters(workspace.repo, base)

    assert result["all"] is True
    assert result["affected"] == ["genericrestapi", "netbox", "peeringmanager"]
    assert result["missing_fragments"] == []


def test_check_fragments_fails_and_names_the_adapter(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/netbox/infrahub_sync_netbox/adapter.py")
    workspace.commit()

    status = main(["check-fragments", "--base", start, "--repo", str(workspace.repo)])

    assert status == 1
    assert "adapters/netbox changed" in capsys.readouterr().out


def test_changed_prints_json(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    start = branch(workspace)
    add_file(workspace, "adapters/netbox/infrahub_sync_netbox/adapter.py")
    workspace.commit()

    assert main(["changed", "--base", start, "--repo", str(workspace.repo)]) == 0
    assert json.loads(capsys.readouterr().out)["affected"] == ["netbox"]


def test_prepare_without_a_tag_the_current_version_is_released(workspace: Workspace) -> None:
    add_file(workspace, "adapters/netbox/changelog/+schema.added.md")

    releases = prepare(workspace.repo)

    assert [(r.name, r.previous, r.version) for r in releases] == [("netbox", "1.0.0", "1.0.0")]
    assert version_of(workspace, "netbox") == ("1.0.0", "1.0.0")


@pytest.mark.parametrize(
    ("filename", "expected"),
    [("+a.fixed.md", "1.2.4"), ("+a.added.md", "1.3.0"), ("+a.removed.md", "2.0.0")],
)
def test_prepare_the_fragment_types_raise_the_version_from_the_last_tag(
    workspace: Workspace, filename: str, expected: str
) -> None:
    workspace.tag("netbox/v1.2.3")
    add_file(workspace, f"adapters/netbox/changelog/{filename}")

    (release,) = prepare(workspace.repo)

    assert release.version == expected
    assert version_of(workspace, "netbox") == (expected, expected)


def test_prepare_a_version_raised_by_hand_is_kept(workspace: Workspace) -> None:
    workspace.tag("netbox/v1.0.0")
    workspace.write_adapter("netbox", version="3.0.0")
    add_file(workspace, "adapters/netbox/changelog/+a.fixed.md")

    (release,) = prepare(workspace.repo)

    assert release.version == "3.0.0"


def test_prepare_dependents_get_a_patch_and_a_fragment(workspace: Workspace) -> None:
    workspace.tag("genericrestapi/v1.0.0")
    workspace.tag("peeringmanager/v1.0.0")
    add_file(workspace, "adapters/genericrestapi/changelog/+a.added.md")

    releases = {r.name: r.version for r in prepare(workspace.repo)}

    assert releases == {"genericrestapi": "1.1.0", "peeringmanager": "1.0.1"}
    fragment = workspace.repo / "adapters/peeringmanager/changelog/+genericrestapi-1.1.0.housekeeping.md"
    assert fragment.read_text(encoding="utf-8") == "Depends on `genericrestapi` 1.1.0.\n"


def test_prepare_dependents_through_another_adapter_are_released(workspace: Workspace) -> None:
    workspace.write_adapter("djangorestapi", directory_sources=("genericrestapi",))
    workspace.write_adapter("netbox", directory_sources=("djangorestapi", "genericrestapi"))
    workspace.commit()
    add_file(workspace, "adapters/genericrestapi/changelog/+a.fixed.md")

    names = [r.name for r in prepare(workspace.repo)]

    assert names == ["djangorestapi", "genericrestapi", "netbox", "peeringmanager"]


def test_prepare_nothing_to_release(workspace: Workspace, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    output = tmp_path / "releases.json"

    assert main(["prepare", "--repo", str(workspace.repo), "--output", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8")) == []
    assert "nothing to release" in capsys.readouterr().out


CHANGELOG = """# Changelog

<!-- towncrier release notes start -->

## [netbox - v1.2.0](https://github.com/opsmill/infrahub-sync-adapters/tree/netbox/v1.2.0) - 2026-12-15

### Added

- Reads the schema.

## [netbox - v1.1.0](https://github.com/opsmill/infrahub-sync-adapters/tree/netbox/v1.1.0) - 2026-11-01

### Fixed

- Older fix.
"""


def test_notes_returns_the_section_of_the_version(workspace: Workspace) -> None:
    add_file(workspace, "adapters/netbox/CHANGELOG.md", CHANGELOG)

    assert release_notes(workspace.repo, "netbox/v1.2.0") == "### Added\n\n- Reads the schema.\n"
    assert release_notes(workspace.repo, "netbox/v1.1.0") == "### Fixed\n\n- Older fix.\n"


def test_notes_a_missing_section_or_file(workspace: Workspace) -> None:
    add_file(workspace, "adapters/netbox/CHANGELOG.md", CHANGELOG)

    assert release_notes(workspace.repo, "netbox/v9.0.0") is None
    assert release_notes(workspace.repo, "aci/v1.0.0") is None
    assert main(["notes", "--tag", "netbox/v9.0.0", "--repo", str(workspace.repo)]) == 1


def test_notes_a_tag_of_another_form_is_refused(workspace: Workspace) -> None:
    with pytest.raises(ReleaseError):
        release_notes(workspace.repo, "v1.0.0")
