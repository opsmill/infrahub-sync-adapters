"""Lock, test and tag the adapters of this repository against the libraries of a Sync release.

Every function takes the repository root as an argument, so that the tests can run against temporary repositories.
Each command runs `git` and `uv` with argument lists, never through a shell.
"""

from __future__ import annotations

import json
import os
import subprocess
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

PROVIDED_LIBRARIES = Path("infrahub_sync") / "provided_libraries.json"
DECLARATION = "infrahub-sync-adapter.json"
REMOTE = "origin"
REMOTE_TIMEOUT_SECONDS = 120

# The actions of the release report (data model, "Release report"), in the order in which they are decided.
ERROR = "error"
BLOCKED_LOCK = "blocked: lock changed"
NONE = "none"
BLOCKED_TESTS = "blocked: tests failed"
NEW_VERSION = "needs a new version"
TAG = "tag"

TestResults = Mapping[str, Mapping[str, str]]


class ReleaseError(Exception):
    """A problem that stops the whole command, such as a missing file of provided libraries."""


@dataclass
class Row:
    """One row of the release report: one adapter."""

    name: str
    version: str
    tag: str
    lock_changed: bool = False
    tests: dict[str, str] = field(default_factory=dict)
    last_tag: str | None = None
    changed: bool = False
    changed_paths: list[str] = field(default_factory=list)
    action: str = NONE
    reason: str = ""

    def as_json(self) -> dict[str, Any]:
        """Return the row as the JSON object that `plan --json` prints."""
        return {
            "name": self.name,
            "version": self.version,
            "tag": self.tag,
            "lock_changed": self.lock_changed,
            "tests": self.tests,
            "last_tag": self.last_tag or "no tag",
            "changed_since_last_tag": self.changed,
            "changed_paths": self.changed_paths,
            "action": self.action,
            "reason": self.reason,
        }


def run_git(repo: Path, *args: str, check: bool = True, timeout: float | None = None) -> str:
    """Run `git` in `repo` and return its output. Git never asks for a password, so a run cannot hang on a prompt."""
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
            env=environment,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        msg = f"git {' '.join(args)} did not finish within {timeout} seconds."
        raise ReleaseError(msg) from error
    if check and result.returncode != 0:
        msg = f"git {' '.join(args)} failed: {result.stderr.strip()}"
        raise ReleaseError(msg)
    return result.stdout


def repository_root(start: Path) -> Path:
    """Return the root of the Git repository that holds `start`."""
    return Path(run_git(start, "rev-parse", "--show-toplevel").strip())


# Provided libraries


def provided_libraries_path(sync: Path) -> Path:
    """Return the path of the file of provided libraries in the Sync checkout `sync`."""
    return sync / PROVIDED_LIBRARIES


def read_provided_libraries(sync: Path) -> dict[str, Any]:
    """Read `infrahub_sync/provided_libraries.json` of the Sync checkout `sync`."""
    path = provided_libraries_path(sync)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        complete = all(library["name"] and library["version"] for library in document["libraries"])
    except FileNotFoundError as error:
        msg = f"{path} does not exist. Pass the path of an opsmill/infrahub-sync checkout with --sync."
        raise ReleaseError(msg) from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        msg = f"{path} cannot be read as a list of provided libraries: {error!r}"
        raise ReleaseError(msg) from error
    if not complete:
        msg = f"{path} names a library without a name or a version."
        raise ReleaseError(msg)
    return document


def provided_library_pins(sync: Path) -> list[str]:
    """Return `<name>==<version>` for each library that the Sync checkout `sync` provides, in file order."""
    return [f"{library['name']}=={library['version']}" for library in read_provided_libraries(sync)["libraries"]]


def upgrade_arguments(pins: Sequence[str]) -> list[str]:
    """Return the `uv lock` arguments that hold each library of `pins` at its version for this run only."""
    arguments: list[str] = []
    for pin in pins:
        arguments += ["--upgrade-package", pin]
    return arguments


# Adapters


def adapter_directories(repo: Path) -> list[Path]:
    """Return each directory under `adapters/` that holds a `pyproject.toml`, by name."""
    return sorted(path.parent for path in (repo / "adapters").glob("*/pyproject.toml"))


def read_toml(path: Path) -> dict[str, Any]:
    """Read the TOML file `path`."""
    with path.open("rb") as file:
        return tomllib.load(file)


def directory_sources(adapter: Path) -> list[str]:
    """Return the `directory` sources that the lock of `adapter` records, as written in the lock."""
    lock = read_toml(adapter / "uv.lock")
    sources = []
    for package in lock.get("package", []):
        directory = package.get("source", {}).get("directory")
        if directory is not None:
            sources.append(directory)
    return sorted(set(sources))


def check_adapter(repo: Path, adapter: Path) -> tuple[str, list[Path], list[str]]:
    """Return the version of `adapter`, the directories its lock depends on, and the problems found.

    A problem is a version of `pyproject.toml` that differs from the version of the declaration, a missing file, or
    a `directory` source that is outside `adapters/` or whose `pyproject.toml` declares no `[tool.uv] cache-keys`.
    """
    problems: list[str] = []
    version = str(read_toml(adapter / "pyproject.toml").get("project", {}).get("version", ""))
    declaration_path = adapter / DECLARATION
    if not declaration_path.is_file():
        problems.append(f"{DECLARATION} is missing")
    else:
        declared = str(json.loads(declaration_path.read_text(encoding="utf-8")).get("version", ""))
        if declared != version:
            problems.append(
                f"the version of pyproject.toml ({version}) differs from that of {DECLARATION} ({declared})"
            )
    if not (adapter / "uv.lock").is_file():
        problems.append("uv.lock is missing")
        return version, [], problems
    adapters_root = (repo / "adapters").resolve()
    sources: list[Path] = []
    for source in directory_sources(adapter):
        resolved = (adapter / source).resolve()
        if not resolved.is_relative_to(adapters_root):
            problems.append(f"uv.lock names the directory source {source}, which is outside adapters/")
            continue
        label = relative(repo, resolved)
        sources.append(resolved)
        pyproject = resolved / "pyproject.toml"
        cache_keys = (
            read_toml(pyproject).get("tool", {}).get("uv", {}).get("cache-keys") if pyproject.is_file() else None
        )
        if not cache_keys:
            problems.append(f"uv.lock names the directory source {label}, whose pyproject.toml declares no cache-keys")
    return version, sources, problems


def relative(repo: Path, path: Path) -> str:
    """Return `path` relative to the repository root, with forward slashes."""
    return path.resolve().relative_to(repo.resolve()).as_posix()


# Tags and changes


def last_tag(repo: Path, name: str) -> str | None:
    """Return the tag `<name>/v<version>` with the highest PEP 440 version, or None when the adapter has no tag."""
    best: tuple[Version, str] | None = None
    for tag in run_git(repo, "tag", "--list", f"{name}/v*").split():
        try:
            version = Version(tag.removeprefix(f"{name}/v"))
        except InvalidVersion:
            continue
        if best is None or version > best[0]:
            best = (version, tag)
    return best[1] if best else None


def changed_paths(repo: Path, tag: str, paths: Sequence[str]) -> list[str]:
    """Return the files under `paths` that differ between `tag` and `HEAD`.

    Only committed changes count: a tag points to `HEAD`, so a change that is not committed would not be part of the
    release. A lock that `lock` changed is reported as "lock changed" instead.
    """
    output = run_git(repo, "diff", "--name-only", f"refs/tags/{tag}", "HEAD", "--", *paths)
    return sorted(output.split())


def lock_changed(repo: Path, adapter: Path) -> bool:
    """Return True when `uv.lock` of `adapter` differs from `HEAD` in the working tree."""
    return bool(run_git(repo, "status", "--porcelain", "--", relative(repo, adapter / "uv.lock")).strip())


def has_remote(repo: Path) -> bool:
    """Return True when the repository has the remote `origin`."""
    return REMOTE in run_git(repo, "remote").split()


def tag_exists(repo: Path, tag: str) -> bool:
    """Return True when `tag` exists in the local repository or on `origin`.

    A repository without `origin` is checked locally only. When `origin` exists but cannot be read, the command
    stops: an unknown answer must not be taken for "the tag does not exist".
    """
    reference = f"refs/tags/{tag}"
    if run_git(repo, "tag", "--list", tag).strip():
        return True
    if not has_remote(repo):
        return False
    try:
        output = run_git(repo, "ls-remote", "--tags", REMOTE, reference, timeout=REMOTE_TIMEOUT_SECONDS)
    except ReleaseError as error:
        msg = f"Cannot read the tags of {REMOTE}, so cannot tell whether {tag} exists there. {error}"
        raise ReleaseError(msg) from error
    return any(line.split("\t")[-1] == reference for line in output.splitlines())


# Release report


def tests_status(tests: Mapping[str, str]) -> str:
    """Return "passed" when every recorded run passed, "failed" when one failed, and "not run" when none is recorded."""
    if not tests:
        return "not run"
    return "passed" if all(result == "passed" for result in tests.values()) else "failed"


def build_report(repo: Path, test_results: TestResults | None, *, require_tests: bool) -> list[Row]:
    """Return one row of the release report for each adapter.

    The action is decided in this order: `error`, `blocked: lock changed`, `none` (not changed since the last tag),
    `blocked: tests failed`, `needs a new version`, `tag`. With `require_tests`, an adapter without a recorded test
    result counts as failed, so that `tag` never tags an adapter whose tests did not run.
    """
    rows = []
    for adapter in adapter_directories(repo):
        name = adapter.name
        version, sources, problems = check_adapter(repo, adapter)
        row = Row(name=name, version=version, tag=f"{name}/v{version}")
        row.tests = dict((test_results or {}).get(name, {}))
        row.lock_changed = lock_changed(repo, adapter)
        row.last_tag = last_tag(repo, name)
        if row.last_tag is None:
            row.changed = True
        else:
            row.changed_paths = changed_paths(
                repo, row.last_tag, [relative(repo, path) for path in [adapter, *sources]]
            )
            row.changed = bool(row.changed_paths)
        decide(repo, row, problems, require_tests=require_tests)
        rows.append(row)
    return rows


def decide(repo: Path, row: Row, problems: Sequence[str], *, require_tests: bool) -> None:
    """Set the action of `row` and the reason for it."""
    since = f"changed since {row.last_tag}" if row.last_tag else "no tag yet"
    tests = tests_status(row.tests)
    if problems:
        row.action, row.reason = ERROR, "; ".join(problems)
    elif row.lock_changed:
        row.action = BLOCKED_LOCK
        row.reason = f"adapters/{row.name}/uv.lock changed: merge the new lock before tagging"
    elif not row.changed:
        row.action, row.reason = NONE, f"not changed since {row.last_tag}"
    elif tests == "failed" or (tests == "not run" and require_tests):
        failed = [python for python, result in sorted(row.tests.items()) if result != "passed"]
        row.action = BLOCKED_TESTS
        row.reason = f"tests failed on Python {', '.join(failed)}" if failed else "no test result on record"
    elif tag_exists(repo, row.tag):
        row.action, row.reason = NEW_VERSION, f"{since}, but {row.tag} exists: needs a new version"
    else:
        row.action, row.reason = TAG, f"{since}: {row.tag} will be created"


def format_table(rows: Sequence[Row], sync_version: str) -> str:
    """Return the release report as a Markdown table, which reads in a terminal and in a GitHub job summary."""
    lines = [
        f"Release report against the libraries of Sync {sync_version}",
        "",
        "| Adapter | Version | Lock changed | Tests | Changed since last tag | Action | Reason | Changed paths |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        tests = ", ".join(f"{python} {result}" for python, result in sorted(row.tests.items())) or "not run"
        changed = f"{'yes' if row.changed else 'no'} ({row.last_tag or 'no tag'})"
        paths = "<br>".join(row.changed_paths) or "-"
        lines.append(
            f"| {row.name} | {row.version} | {'yes' if row.lock_changed else 'no'} | {tests} | {changed} "
            f"| {row.action} | {row.reason} | {paths} |"
        )
    return "\n".join(lines)


# Commands


def lock_adapters(repo: Path, sync: Path) -> int:
    """Lock each adapter again with the provided libraries held at their versions, and print each lock that changed."""
    arguments = ["uv", "lock", *upgrade_arguments(provided_library_pins(sync))]
    status = 0
    for adapter in adapter_directories(repo):
        lock = adapter / "uv.lock"
        before = lock.read_bytes() if lock.is_file() else None
        result = subprocess.run(arguments, cwd=adapter, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            print(f"{adapter.name}: uv lock failed: {result.stderr.strip()}")
            status = 1
            continue
        after = lock.read_bytes() if lock.is_file() else None
        print(f"{adapter.name}: uv.lock {'changed' if before != after else 'unchanged'}")
    return status


def run_tests(repo: Path, sync: Path, pythons: Sequence[str], names: Sequence[str], output: Path | None) -> int:
    """Run the tests of each adapter on each Python version, print the results, and write them to `output`."""
    adapters = {adapter.name: adapter for adapter in adapter_directories(repo)}
    unknown = sorted(set(names) - set(adapters))
    if unknown:
        msg = f"No adapter named {', '.join(unknown)} under {repo / 'adapters'}."
        raise ReleaseError(msg)
    selected = sorted(names) if names else sorted(adapters)
    environment = {**os.environ, "PYTHONPATH": str(sync.resolve())}
    results: dict[str, dict[str, str]] = {}
    for name in selected:
        for python in pythons:
            command = ["uv", "run", "--locked", "--python", python, "pytest"]
            completed = subprocess.run(command, cwd=adapters[name], env=environment, check=False)
            result = "passed" if completed.returncode == 0 else "failed"
            results.setdefault(name, {})[python] = result
            print(f"{name} on Python {python}: {result}")
    if output is not None:
        output.write_text(json.dumps({"adapters": results}, indent=2) + "\n", encoding="utf-8")
    failed = any(result != "passed" for by_python in results.values() for result in by_python.values())
    return 1 if failed else 0


def read_test_results(path: Path | None) -> TestResults | None:
    """Read a file written by `test --output`, or return None when no file is given."""
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))["adapters"]
    except (OSError, ValueError, KeyError) as error:
        msg = f"{path} cannot be read as test results written by `adapter-release test --output`: {error!r}"
        raise ReleaseError(msg) from error


def plan(repo: Path, sync: Path, test_results: Path | None, *, as_json: bool) -> int:
    """Print the release report. Return 1 when a row is `error`."""
    sync_version = str(read_provided_libraries(sync).get("sync_version", "unknown"))
    rows = build_report(repo, read_test_results(test_results), require_tests=False)
    print_report(rows, sync_version, as_json=as_json)
    return 1 if any(row.action == ERROR for row in rows) else 0


def print_report(rows: Sequence[Row], sync_version: str, *, as_json: bool) -> None:
    """Print the release report as JSON or as a table."""
    if as_json:
        print(json.dumps({"sync_version": sync_version, "adapters": [row.as_json() for row in rows]}, indent=2))
    else:
        print(format_table(rows, sync_version))


def tag(repo: Path, sync: Path, test_results: Path, *, push: bool, as_json: bool) -> int:
    """Create the tags of the `tag` rows on `HEAD`, and push them to `origin` with `push`.

    Creates nothing when a lock changed, even in an `error` row, because a tag must point to a commit that holds the new
    lock. Returns 1 in that case, and when a row is `error`.
    """
    sync_version = str(read_provided_libraries(sync).get("sync_version", "unknown"))
    rows = build_report(repo, read_test_results(test_results), require_tests=True)
    print_report(rows, sync_version, as_json=as_json)
    # Every changed lock blocks, also the lock of an adapter whose row is `error`.
    blocking = [row for row in rows if row.lock_changed]
    if blocking:
        locks = ", ".join(f"adapters/{row.name}/uv.lock" for row in blocking)
        print(f"No tag created: these locks changed: {locks}. Merge the new locks, then run the release again.")
        return 1
    tags = [row.tag for row in rows if row.action == TAG]
    for name in tags:
        run_git(repo, "tag", name, "HEAD")
        print(f"Created {name}")
    if push and tags:
        run_git(repo, "push", "--atomic", REMOTE, *(f"refs/tags/{name}" for name in tags))
        print(f"Pushed {len(tags)} tags to {REMOTE}")
    if not tags:
        print("No tag to create.")
    return 1 if any(row.action == ERROR for row in rows) else 0
