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
    TestRecord,
    build_report,
    format_table,
    last_tag,
    provided_library_pins,
    upgrade_arguments,
)

if TYPE_CHECKING:
    from pathlib import Path

ADAPTERS = ("genericrestapi", "peeringmanager", "netbox")


def all_passed(*names: str) -> dict[str, dict[str, str]]:
    """Return test results in which each adapter of `names` passed on the three versions."""
    return {name: {"3.11": "passed", "3.12": "passed", "3.13": "passed"} for name in names or ADAPTERS}


def head(workspace: Workspace) -> str:
    return git(workspace.repo, "rev-parse", "HEAD").strip()


def write_results(
    workspace: Workspace,
    results: dict[str, dict[str, str]] | None = None,
    *,
    commit: str | None = None,
    uncommitted: tuple[str, ...] = (),
) -> Path:
    """Write a file of test results in the format of `test --output`, for `HEAD` unless `commit` is given."""
    path = workspace.repo.parent / "results.json"
    document = {
        "commit": commit or head(workspace),
        "uncommitted_paths": list(uncommitted),
        "pythons": ["3.11", "3.12", "3.13"],
        "adapters": all_passed() if results is None else results,
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def write_lock_results(workspace: Workspace, failed: tuple[str, ...] = ()) -> Path:
    """Write a file of lock results in the format of `lock --output`, in which the adapters of `failed` failed."""
    path = workspace.repo.parent / "locks.json"
    adapters = {
        name: {"status": "failed", "message": "No solution found"}
        if name in failed
        else {"status": "unchanged", "message": ""}
        for name in ADAPTERS
    }
    path.write_text(json.dumps({"adapters": adapters}), encoding="utf-8")
    return path


def plan_json(
    workspace: Workspace, capsys: pytest.CaptureFixture[str], *extra: str, results: bool = True
) -> tuple[int, dict]:
    """Run `plan --json`, with test results in which every adapter passed unless `results` is False.

    Return its exit status and its rows by adapter name.
    """
    arguments = ["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--json"]
    if results and "--test-results" not in extra:
        arguments += ["--test-results", str(write_results(workspace))]
    status = main([*arguments, *extra])
    document = json.loads(capsys.readouterr().out)
    return status, {row["name"]: row for row in document["adapters"]}


def run_tag(workspace: Workspace, *extra: str, results: Path | None = None, locks: Path | None = None) -> int:
    return main(
        [
            "tag",
            "--sync",
            str(workspace.sync),
            "--repo",
            str(workspace.repo),
            "--test-results",
            str(results or write_results(workspace)),
            "--lock-results",
            str(locks or write_lock_results(workspace)),
            *extra,
        ]
    )


def add_origin(workspace: Workspace, tmp_path: Path) -> Path:
    """Add a bare repository as `origin`, push `main` to it, and fetch it."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    git(workspace.repo, "remote", "add", "origin", str(origin))
    git(workspace.repo, "push", "-q", "origin", "main")
    git(workspace.repo, "fetch", "-q", "origin")
    return origin


def tag_all(workspace: Workspace, version: str = "1.0.0") -> None:
    for name in ADAPTERS:
        workspace.tag(f"{name}/v{version}")


def append_to_lock(workspace: Workspace, name: str) -> None:
    with (workspace.repo / "adapters" / name / "uv.lock").open("a", encoding="utf-8") as lock:
        lock.write("# relocked\n")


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


def test_changed_path_with_a_space(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "my notes.md").write_text("Notes\n", encoding="utf-8")
    workspace.commit()
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["changed_paths"] == ["adapters/netbox/my notes.md"]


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


def test_table_ends_with_a_blank_line(workspace: Workspace) -> None:
    rows = build_report(workspace.repo, None)
    table = format_table(rows, "3.0.0")
    assert table.endswith("|\n")
    assert table.splitlines()[-1].startswith("| peeringmanager |")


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
    append_to_lock(workspace, "netbox")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["lock_changed"] is True
    assert rows["netbox"]["action"] == "blocked: lock changed"
    assert rows["peeringmanager"]["action"] == "tag"


def test_action_blocked_tests_failed(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    results = all_passed()
    results["netbox"]["3.12"] = "failed"
    _, rows = plan_json(workspace, capsys, "--test-results", str(write_results(workspace, results)))
    assert rows["netbox"]["tests"] == {"3.11": "passed", "3.12": "failed", "3.13": "passed"}
    assert rows["netbox"]["action"] == "blocked: tests failed"
    assert rows["netbox"]["reason"] == "tests failed on Python 3.12"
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
    workspace.write_adapter("genericrestapi", cache_keys="none")
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["peeringmanager"]["action"] == "error"
    assert "cache-keys" in rows["peeringmanager"]["reason"]
    assert "adapters/genericrestapi" in rows["peeringmanager"]["reason"]
    assert rows["genericrestapi"]["action"] == "tag"


def test_action_error_when_cache_keys_do_not_cover_the_package(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace.write_adapter("genericrestapi", cache_keys="pyproject")
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["peeringmanager"]["action"] == "error"
    assert "do not cover infrahub_sync_genericrestapi/__init__.py" in rows["peeringmanager"]["reason"]


def test_error_wins_over_every_other_action(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    workspace.write_adapter("netbox", version="1.1.0", declaration_version="1.0.0")
    workspace.commit()
    append_to_lock(workspace, "netbox")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "error"


def test_lock_changed_wins_over_failed_tests(workspace: Workspace) -> None:
    append_to_lock(workspace, "netbox")
    record = TestRecord(head(workspace), (), ("3.11",), {"netbox": {"3.11": "failed"}})
    rows = {row.name: row for row in build_report(workspace.repo, record)}
    assert rows["netbox"].action == "blocked: lock changed"


def test_unchanged_adapter_with_failed_tests_is_none(workspace: Workspace) -> None:
    tag_all(workspace)
    record = TestRecord(head(workspace), (), ("3.11",), {"netbox": {"3.11": "failed"}})
    rows = {row.name: row for row in build_report(workspace.repo, record)}
    assert rows["netbox"].action == "none"


# Test results: `plan` and `tag` give the same action


def test_plan_without_test_results_blocks(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    _, rows = plan_json(workspace, capsys, results=False)
    assert rows["netbox"]["tests"] == {}
    assert rows["netbox"]["action"] == "blocked: tests failed"
    assert rows["netbox"]["reason"].startswith("no test results")


def test_results_of_another_commit_block(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    results = write_results(workspace, commit="0" * 40)
    _, rows = plan_json(workspace, capsys, "--test-results", str(results))
    assert {row["action"] for row in rows.values()} == {"blocked: tests failed"}
    assert "not for HEAD" in rows["netbox"]["reason"]


def test_results_with_uncommitted_changes_block_that_adapter(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    results = write_results(workspace, uncommitted=("adapters/genericrestapi/infrahub_sync_genericrestapi/x.py",))
    _, rows = plan_json(workspace, capsys, "--test-results", str(results))
    assert rows["genericrestapi"]["action"] == "blocked: tests failed"
    assert rows["peeringmanager"]["action"] == "blocked: tests failed"
    assert "uncommitted changes" in rows["peeringmanager"]["reason"]
    assert rows["netbox"]["action"] == "tag"


def test_a_missing_python_version_blocks(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    results = all_passed()
    del results["netbox"]["3.13"]
    _, rows = plan_json(workspace, capsys, "--test-results", str(write_results(workspace, results)))
    assert rows["netbox"]["action"] == "blocked: tests failed"
    assert rows["netbox"]["reason"] == "no test result on Python 3.13"


@pytest.mark.parametrize(
    "content",
    ['{"adapters": {"netbox": {"3.11": "passed"}}}', "[]", '{"commit": 1}', "not json"],
    ids=["old-format", "list", "wrong-types", "not-json"],
)
def test_malformed_test_results_exit_with_2(
    workspace: Workspace, capsys: pytest.CaptureFixture[str], content: str
) -> None:
    path = workspace.repo.parent / "bad.json"
    path.write_text(content, encoding="utf-8")
    status = main(["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--test-results", str(path)])
    assert status == 2
    assert "cannot be read as test results" in capsys.readouterr().err


# Versions and lock sources


@pytest.mark.parametrize("version", ["", "not-a-version"])
def test_invalid_version_is_an_error(workspace: Workspace, capsys: pytest.CaptureFixture[str], version: str) -> None:
    workspace.write_adapter("netbox", version=version)
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["netbox"]["action"] == "error"
    assert "not a PEP 440 version" in rows["netbox"]["reason"]


def test_version_lower_than_last_tag_is_an_error(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    workspace.tag("netbox/v2.0.0")
    workspace.write_adapter("netbox", version="1.5.0")
    workspace.commit()
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "error"
    assert rows["netbox"]["reason"] == "the version 1.5.0 is lower than that of the last tag netbox/v2.0.0"


@pytest.mark.parametrize(
    "source",
    [
        '{ editable = "../genericrestapi" }',
        '{ virtual = "../genericrestapi" }',
        '{ path = "../genericrestapi" }',
        '{ git = "https://example.com/repo.git?rev=main#abc" }',
        '{ url = "https://example.com/x-1.0.tar.gz" }',
    ],
    ids=["editable", "virtual", "path", "git", "url"],
)
def test_lock_source_that_is_not_allowed_is_an_error(
    workspace: Workspace, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    lock = workspace.repo / "adapters" / "netbox" / "uv.lock"
    lock.write_text(
        lock.read_text(encoding="utf-8") + f'\n[[package]]\nname = "other"\nsource = {source}\n', encoding="utf-8"
    )
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["netbox"]["action"] == "error"
    assert "uv.lock names the" in rows["netbox"]["reason"]
    assert rows["genericrestapi"]["action"] == "tag"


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


@pytest.mark.parametrize(
    ("file", "content"),
    [
        ("pyproject.toml", "[project\n"),
        ("infrahub-sync-adapter.json", "{not json"),
        ("infrahub-sync-adapter.json", "[]"),
        ("uv.lock", "package = 1\n"),
        ("uv.lock", "[[package\n"),
    ],
    ids=["pyproject", "declaration-json", "declaration-list", "lock-types", "lock-toml"],
)
def test_malformed_file_is_an_error_row(
    workspace: Workspace, capsys: pytest.CaptureFixture[str], file: str, content: str
) -> None:
    (workspace.repo / "adapters" / "netbox" / file).write_text(content, encoding="utf-8")
    workspace.commit()
    status, rows = plan_json(workspace, capsys)
    assert status == 1
    assert rows["netbox"]["action"] == "error"
    assert "cannot be read" in rows["netbox"]["reason"]
    assert rows["genericrestapi"]["action"] == "tag"


# Tag


def test_tag_creates_tags_of_tag_rows(workspace: Workspace) -> None:
    tag_all(workspace)
    workspace.write_adapter("netbox", version="1.0.1")
    workspace.commit()
    assert run_tag(workspace) == 0
    assert "netbox/v1.0.1" in workspace.tags()
    assert git(workspace.repo, "rev-parse", "netbox/v1.0.1^{commit}") == git(workspace.repo, "rev-parse", "HEAD")


def test_tag_is_lightweight_where_tag_gpgsign_is_true(workspace: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    git(workspace.repo, "config", "tag.gpgsign", "true")
    git(workspace.repo, "config", "gpg.program", "false")
    git(workspace.repo, "config", "core.editor", "false")
    monkeypatch.setenv("GIT_EDITOR", "false")
    assert run_tag(workspace) == 0
    assert len(workspace.tags()) == 3
    assert git(workspace.repo, "cat-file", "-t", "refs/tags/netbox/v1.0.0").strip() == "commit"


def test_tag_creates_nothing_when_a_lock_changed(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    append_to_lock(workspace, "netbox")
    assert run_tag(workspace) == 1
    assert workspace.tags() == []
    assert "adapters/netbox/uv.lock" in capsys.readouterr().out


def test_tag_skips_adapters_without_test_results(workspace: Workspace) -> None:
    assert run_tag(workspace, results=write_results(workspace, all_passed("genericrestapi"))) == 0
    assert workspace.tags() == ["genericrestapi/v1.0.0"]


def test_tag_exits_1_when_nothing_is_tagged_because_rows_are_blocked(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    results = all_passed()
    results["netbox"]["3.11"] = "failed"
    tag_all(workspace)
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    workspace.write_adapter("netbox", version="1.0.1")
    workspace.commit()
    assert run_tag(workspace, results=write_results(workspace, results)) == 1
    assert "No tag to create or push." in capsys.readouterr().out
    assert "netbox/v1.0.1" not in workspace.tags()


def test_tag_exits_0_when_nothing_changed(workspace: Workspace) -> None:
    tag_all(workspace)
    assert run_tag(workspace) == 0


def test_tag_json_output_is_json(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_tag(workspace, "--json") == 0
    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["created"] == ["genericrestapi/v1.0.0", "netbox/v1.0.0", "peeringmanager/v1.0.0"]
    assert document["to_push"] == document["created"]
    assert document["pushed"] == []
    assert "Created netbox/v1.0.0" in captured.err


def test_tag_writes_the_tags_file(workspace: Workspace, tmp_path: Path) -> None:
    tags_file = tmp_path / "tags.txt"
    assert run_tag(workspace, "--tags-file", str(tags_file)) == 0
    assert tags_file.read_text(encoding="utf-8").splitlines() == [
        "genericrestapi/v1.0.0",
        "netbox/v1.0.0",
        "peeringmanager/v1.0.0",
    ]


def test_tag_gives_error_to_an_adapter_whose_lock_failed(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_tag(workspace, "--json", locks=write_lock_results(workspace, failed=("netbox",))) == 1
    rows = {row["name"]: row for row in json.loads(capsys.readouterr().out)["adapters"]}
    assert rows["netbox"]["action"] == "error"
    assert rows["netbox"]["reason"] == "uv lock failed: No solution found"
    assert workspace.tags() == ["genericrestapi/v1.0.0", "peeringmanager/v1.0.0"]


def test_tag_does_not_push_without_push(workspace: Workspace, tmp_path: Path) -> None:
    origin = add_origin(workspace, tmp_path)
    assert run_tag(workspace) == 0
    assert len(workspace.tags()) == 3
    assert not git(origin, "tag", "--list")


def test_tag_pushes_with_push(workspace: Workspace, tmp_path: Path) -> None:
    origin = add_origin(workspace, tmp_path)
    assert run_tag(workspace, "--push") == 0
    assert git(origin, "tag", "--list").split() == ["genericrestapi/v1.0.0", "netbox/v1.0.0", "peeringmanager/v1.0.0"]


def test_tag_push_pushes_tags_created_earlier_without_push(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    origin = add_origin(workspace, tmp_path)
    assert run_tag(workspace) == 0
    capsys.readouterr()
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "tag"
    assert rows["netbox"]["reason"] == "netbox/v1.0.0 is on HEAD here but not on origin: it will be pushed with --push"
    assert run_tag(workspace, "--push", "--json") == 0
    document = json.loads(capsys.readouterr().out)
    assert document["created"] == []
    assert document["pushed"] == ["genericrestapi/v1.0.0", "netbox/v1.0.0", "peeringmanager/v1.0.0"]
    assert len(git(origin, "tag", "--list").split()) == 3


def test_second_tag_push_reports_nothing_new(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_origin(workspace, tmp_path)
    assert run_tag(workspace, "--push") == 0
    capsys.readouterr()
    assert run_tag(workspace, "--push", "--json") == 0
    document = json.loads(capsys.readouterr().out)
    assert document["to_push"] == []
    assert {row["action"] for row in document["adapters"]} == {"none"}


def test_tag_refuses_a_head_that_is_not_on_the_default_branch(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_origin(workspace, tmp_path)
    git(workspace.repo, "checkout", "-q", "-b", "feature")
    (workspace.repo / "adapters" / "netbox" / "README.md").write_text("Notes\n", encoding="utf-8")
    workspace.commit()
    assert run_tag(workspace) == 1
    assert "HEAD is not on origin/main" in capsys.readouterr().out
    assert workspace.tags() == []
    git(workspace.repo, "push", "-q", "origin", "feature")
    git(workspace.repo, "fetch", "-q", "origin")
    assert run_tag(workspace, "--branch", "feature") == 0
    assert len(workspace.tags()) == 3


def test_tag_refuses_push_with_local_tags(workspace: Workspace, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_tag(workspace, "--push", "--local-tags") == 2
    assert "--local-tags" in capsys.readouterr().err


def test_tag_on_origin_needs_a_new_version(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    origin = add_origin(workspace, tmp_path)
    git(origin, "tag", "netbox/v1.0.0", "main")
    _, rows = plan_json(workspace, capsys)
    assert rows["netbox"]["action"] == "needs a new version"


def test_unreachable_origin_stops_with_2(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(workspace.repo, "remote", "add", "origin", str(tmp_path / "missing.git"))
    assert main(["plan", "--sync", str(workspace.sync), "--repo", str(workspace.repo)]) == 2
    assert "--local-tags" in capsys.readouterr().err


def test_local_tags_does_not_read_origin(
    workspace: Workspace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(workspace.repo, "remote", "add", "origin", str(tmp_path / "missing.git"))
    status, rows = plan_json(workspace, capsys, "--local-tags")
    assert status == 0
    assert rows["netbox"]["action"] == "tag"


def test_tag_creates_nothing_when_an_error_row_has_a_changed_lock(workspace: Workspace) -> None:
    workspace.write_adapter("netbox", version="1.1.0", declaration_version="1.0.0")
    workspace.commit()
    append_to_lock(workspace, "netbox")
    assert run_tag(workspace) == 1
    assert workspace.tags() == []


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


def test_lock_failure_exits_with_1_and_is_recorded(
    workspace: Workspace,
    fake_uv: Path,  # noqa: ARG001
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (workspace.repo / "adapters" / "netbox" / "FAIL_LOCK").touch()
    (workspace.repo / "adapters" / "genericrestapi" / "CHANGE_LOCK").touch()
    output = tmp_path / "locks.json"
    arguments = ["--sync", str(workspace.sync), "--repo", str(workspace.repo)]
    assert main(["lock", *arguments, "--output", str(output)]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["adapters"] == {
        "genericrestapi": {"status": "changed", "message": ""},
        "netbox": {"status": "failed", "message": "No solution found"},
        "peeringmanager": {"status": "unchanged", "message": ""},
    }
    capsys.readouterr()
    _, rows = plan_json(workspace, capsys, "--lock-results", str(output))
    assert rows["netbox"]["action"] == "error"
    assert rows["netbox"]["reason"] == "uv lock failed: No solution found"
    assert rows["genericrestapi"]["action"] == "blocked: lock changed"
    assert rows["peeringmanager"]["action"] == "tag"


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
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["adapters"] == {
        "genericrestapi": {"3.11": "passed", "3.13": "passed"},
        "netbox": {"3.11": "failed", "3.13": "failed"},
    }
    assert document["commit"] == head(workspace)
    assert document["uncommitted_paths"] == ["adapters/netbox/FAIL_TESTS"]
    assert document["pythons"] == ["3.11", "3.13"]
    calls = fake_uv.read_text(encoding="utf-8").splitlines()
    assert f"genericrestapi PYTHONPATH={workspace.sync} run --locked --python 3.11 pytest" in calls


def test_results_of_the_test_command_allow_a_tag(workspace: Workspace, fake_uv: Path, tmp_path: Path) -> None:  # noqa: ARG001
    output = tmp_path / "results.json"
    assert main(["test", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--output", str(output)]) == 0
    assert run_tag(workspace, results=output) == 0
    assert len(workspace.tags()) == 3


def test_test_command_unknown_adapter_exits_with_2(workspace: Workspace, fake_uv: Path) -> None:  # noqa: ARG001
    assert main(["test", "--sync", str(workspace.sync), "--repo", str(workspace.repo), "--adapter", "nope"]) == 2
