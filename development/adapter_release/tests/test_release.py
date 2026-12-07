"""Tests of the release script against temporary Git repositories."""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING

import pytest
from conftest import Workspace, git

from adapter_release import main
from adapter_release.release import (
    ReleaseError,
    build_report,
    last_tag,
    provided_library_pins,
    upgrade_arguments,
)

if TYPE_CHECKING:
    from pathlib import Path


def plan_json(workspace: Workspace, capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, dict]:
    """Run `plan --json` and return its exit status and its rows by adapter name."""
    status = main(["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--json", *extra])
    document = json.loads(capsys.readouterr().out)
    return status, {row["name"]: row for row in document["adapters"]}


def write_results(path: Path, results: dict[str, dict[str, str]]) -> Path:
    """Write a file of test results in the format of `test --output`."""
    path.write_text(json.dumps({"adapters": results}), encoding="utf-8")
    return path


def all_passed(*names: str) -> dict[str, dict[str, str]]:
    """Return test results in which each adapter of `names` passed on the three versions."""
    return {name: {"3.11": "passed", "3.12": "passed", "3.13": "passed"} for name in names}


# Provided libraries


def test_pins_and_upgrade_arguments(workspace: Workspace) -> None:
    pins = provided_library_pins(workspace.sync)
    assert pins == ["diffsync==2.1.0", "requests==2.32.5"]
    assert upgrade_arguments(pins) == [
        "--upgrade-package",
        "diffsync==2.1.0",
        "--upgrade-package",
        "requests==2.32.5",
    ]


def test_missing_provided_libraries_exits_with_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sync = tmp_path / "no-sync"
    with pytest.raises(ReleaseError):
        provided_library_pins(sync)
    status = main(["lock", "--sync", str(sync), "--repo", str(tmp_path)])
    assert status == 2
    assert str(sync / "infrahub_sync" / "provided_libraries.json") in capsys.readouterr().err


# Last tag


def test_last_tag_is_the_highest_pep440_version(workspace: Workspace) -> None:
    for tag in ("netbox/v1.2.0", "netbox/v1.10.0", "netbox/v1.10.0rc1", "netbox/vnot-a-version", "netboxx/v9.0.0"):
        workspace.tag(tag)
    assert last_tag(workspace.repo, "netbox") == "netbox/v1.10.0"


def test_no_tag_gives_no_tag(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    assert last_tag(workspace.repo, "netbox") is None
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["last_tag"] == "no tag"
    assert rows["netbox"]["changed_since_last_tag"] is True


# Changed since last tag


def tag_all(workspace: Workspace, version: str = "1.0.0") -> None:
    for name in ("genericrestapi", "peeringmanager", "netbox"):
        workspace.tag(f"{name}/v{version}")


def test_not_changed_since_last_tag(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    _, rows = plan_json(workspace, capsys)
    for row in rows.values():
        assert row["changed_since_last_tag"] is False
        assert row["changed_paths"] == []
        assert row["action"] == "none"


def test_change_in_own_directory(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    workspace.commit()
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["changed_since_last_tag"] is True
    assert rows["netbox"]["changed_paths"] == ["adapters/netbox/README.md"]
    assert rows["peeringmanager"]["changed_since_last_tag"] is False


def test_change_in_directory_source(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    module = workspace.repo / "adapters" / "genericrestapi" / "infrahub_sync_genericrestapi" / "__init__.py"
    module.write_text('"""Fixed."""\n', encoding="utf-8")
    workspace.commit()
    _, rows = plan_json(workspace, capsys)
    expected = ["adapters/genericrestapi/infrahub_sync_genericrestapi/__init__.py"]
    assert rows["peeringmanager"]["changed_since_last_tag"] is True
    assert rows["peeringmanager"]["changed_paths"] == expected
    assert rows["genericrestapi"]["changed_paths"] == expected
    assert rows["netbox"]["changed_since_last_tag"] is False


def test_uncommitted_change_does_not_count(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["changed_since_last_tag"] is False


def test_table_lists_changed_paths(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    workspace.commit()
    assert main(["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo)]) == 0
    output = capsys.readouterr().out
    assert "adapters/netbox/README.md" in output
    assert "| netbox | 1.0.0 |" in output


# Actions


def test_action_tag(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    _, rows = plan_json(workspace, capsys)
    assert {row["action"] for row in rows.values()} == {"tag"}
    assert rows["netbox"]["tag"] == "netbox/v1.0.0"
    assert rows["netbox"]["reason"] == "no tag yet: netbox/v1.0.0 will be created"


def test_action_none(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "none"


def test_action_needs_a_new_version(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    workspace.commit()
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "needs a new version"
    assert rows["netbox"]["reason"] == "changed since netbox/v1.0.0, but netbox/v1.0.0 exists: needs a new version"


def test_action_blocked_lock_changed(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    with (workspace.repo / "adapters" / "netbox" / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["lock_changed"] is True
    assert rows["netbox"]["action"] == "blocked: lock changed"
    assert rows["peeringmanager"]["action"] == "tag"


def test_action_blocked_tests_failed(workspace: Workspace, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    results = all_passed("genericrestapi", "peeringmanager", "netbox")
    results["netbox"]["3.12"] = "failed"
    path = write_results(tmp_path / "results.json", results)
    _, rows = plan_json(workspace, capsys, "--test-results", str(path))
    assert rows["netbox"]["tests"] == {"3.11": "passed", "3.12": "failed", "3.13": "passed"}
    assert rows["netbox"]["action"] == "blocked: tests failed"
    assert rows["genericrestapi"]["action"] == "tag"


def test_action_error_when_versions_differ(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    workspace.write_adapter("netbox", version="1.1.0", declaration_version="1.0.0")
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["netbox"]["action"] == "error"
    assert "1.1.0" in rows["netbox"]["reason"]
    assert "1.0.0" in rows["netbox"]["reason"]


def test_action_error_when_directory_source_has_no_cache_keys(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace.write_adapter("genericrestapi", cache_keys=False)
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["peeringmanager"]["action"] == "error"
    assert "cache-keys" in rows["peeringmanager"]["reason"]
    assert "adapters/genericrestapi" in rows["peeringmanager"]["reason"]
    assert rows["genericrestapi"]["action"] == "tag"


def test_error_wins_over_every_other_action(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    workspace.write_adapter("netbox", version="1.1.0", declaration_version="1.0.0")
    workspace.commit()
    with (workspace.repo / "adapters" / "netbox" / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "error"


def test_lock_changed_wins_over_failed_tests(workspace: Workspace) -> None:
    with (workspace.repo / "adapters" / "netbox" / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")
    results = {"netbox": {"3.11": "failed"}}
    rows = {row.name: row for row in build_report(workspace.repo, results, require_tests=False)}
    assert rows["netbox"].action == "blocked: lock changed"


def test_unchanged_adapter_with_failed_tests_is_none(workspace: Workspace) -> None:
    tag_all(workspace)
    rows = {row.name: row for row in build_report(workspace.repo, {"netbox": {"3.11": "failed"}}, require_tests=False)}
    assert rows["netbox"].action == "none"


def test_tests_not_run_in_plan(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["tests"] == {}
    assert rows["netbox"]["action"] == "tag"


# Tag


def run_tag(workspace: Workspace, results: Path, *extra: str) -> int:
    return main(
        [
            "tag",
            "--sync",
            str(workspace.sync),
            "--repo",
            str(workspace.repo),
            "--test-results",
            str(results),
            *extra,
        ]
    )


def add_origin(workspace: Workspace, tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    git(workspace.repo, "remote", "add", "origin", str(origin))
    return origin


def test_tag_creates_tags_of_tag_rows(workspace: Workspace, tmp_path: Path) -> None:
    tag_all(workspace)
    workspace.write_adapter("netbox", version="1.0.1")
    workspace.commit()
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi", "peeringmanager", "netbox"))
    assert run_tag(workspace, results) == 0
    assert "netbox/v1.0.1" in workspace.tags()
    assert git(workspace.repo, "rev-parse", "netbox/v1.0.1^{commit}") == git(workspace.repo, "rev-parse", "HEAD")


def test_tag_creates_nothing_when_a_lock_changed(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with (workspace.repo / "adapters" / "netbox" / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi", "peeringmanager", "netbox"))
    assert run_tag(workspace, results) == 1
    assert workspace.tags() == []
    assert "adapters/netbox/uv.lock" in capsys.readouterr().out


def test_tag_skips_adapters_without_test_results(workspace: Workspace, tmp_path: Path) -> None:
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi"))
    assert run_tag(workspace, results) == 0
    assert workspace.tags() == ["genericrestapi/v1.0.0"]


def test_tag_does_not_push_without_push(workspace: Workspace, tmp_path: Path) -> None:
    origin = add_origin(workspace, tmp_path)
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi", "peeringmanager", "netbox"))
    assert run_tag(workspace, results) == 0
    assert len(workspace.tags()) == 3
    assert not git(origin, "tag", "--list")


def test_tag_pushes_with_push(workspace: Workspace, tmp_path: Path) -> None:
    origin = add_origin(workspace, tmp_path)
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi", "peeringmanager", "netbox"))
    assert run_tag(workspace, results, "--push") == 0
    assert git(origin, "tag", "--list").split() == ["genericrestapi/v1.0.0", "netbox/v1.0.0", "peeringmanager/v1.0.0"]


def test_tag_on_origin_needs_a_new_version(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    origin = add_origin(workspace, tmp_path)
    git(workspace.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(origin, "tag", "netbox/v1.0.0", "main")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "needs a new version"


def test_unreachable_origin_stops_with_2(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(workspace.repo, "remote", "add", "origin", str(tmp_path / "missing.git"))
    assert main(["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo)]) == 2
    assert "origin" in capsys.readouterr().err


# Lock and test


def test_lock_reports_changed_locks(workspace: Workspace, fake_uv: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (workspace.repo / "adapters" / "netbox" / "CHANGE_LOCK").touch()
    assert main(["lock", "--sync", str(workspace.sync), "--repo", str(workspace.repo)]) == 0
    output = capsys.readouterr().out
    assert "netbox: uv.lock changed" in output
    assert "peeringmanager: uv.lock unchanged" in output
    calls = fake_uv.read_text(encoding="utf-8").splitlines()
    assert len(calls) == 3
    assert all(
        call.endswith("lock --upgrade-package diffsync==2.1.0 --upgrade-package requests==2.32.5") for call in calls
    )


def test_lock_failure_exits_with_1(workspace: Workspace, fake_uv: Path) -> None:  # noqa: ARG001
    (workspace.repo / "adapters" / "netbox" / "FAIL_LOCK").touch()
    assert main(["lock", "--sync", str(workspace.sync), "--repo", str(workspace.repo)]) == 1


def test_test_command_writes_results(
    workspace: Workspace, fake_uv: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (workspace.repo / "adapters" / "netbox" / "FAIL_TESTS").touch()
    output = tmp_path / "results.json"
    monkeypatch.chdir(tmp_path)
    status = main(
        [
            "test",
            "--sync",
            "sync",
            "--repo",
            str(workspace.repo),
            "--python",
            "3.11",
            "--python",
            "3.13",
            "--adapter",
            "netbox",
            "--adapter",
            "genericrestapi",
            "--output",
            str(output),
        ]
    )
    assert status == 1
    results = json.loads(output.read_text(encoding="utf-8"))["adapters"]
    assert results == {
        "genericrestapi": {"3.11": "passed", "3.13": "passed"},
        "netbox": {"3.11": "failed", "3.13": "failed"},
    }
    calls = fake_uv.read_text(encoding="utf-8").splitlines()
    assert f"genericrestapi PYTHONPATH={workspace.sync} run --locked --python 3.11 pytest" in calls


def test_test_command_unknown_adapter_exits_with_2(workspace: Workspace, fake_uv: Path) -> None:  # noqa: ARG001
    assert main(["test", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--adapter", "nope"]) == 2


def test_tag_creates_nothing_when_an_error_row_has_a_changed_lock(workspace: Workspace, tmp_path: Path) -> None:
    workspace.write_adapter("netbox", version="1.1.0", declaration_version="1.0.0")
    workspace.commit()
    with (workspace.repo / "adapters" / "netbox" / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")
    results = write_results(tmp_path / "results.json", all_passed("genericrestapi", "peeringmanager", "netbox"))
    assert run_tag(workspace, results) == 1
    assert workspace.tags() == []


def test_directory_source_outside_adapters_is_an_error(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = workspace.repo / "adapters" / "netbox" / "uv.lock"
    lock.write_text(
        lock.read_text(encoding="utf-8")
        + '\n[[package]]\nname = "outside"\nsource = { directory = "../../../elsewhere" }\n',
        encoding="utf-8",
    )
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["netbox"]["action"] == "error"
    assert "../../../elsewhere" in rows["netbox"]["reason"]
    assert "outside adapters/" in rows["netbox"]["reason"]
