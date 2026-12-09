"""Lock, test and tag the adapters of this repository against the libraries of a Sync release.

Every function takes the repository root as an argument, so that the tests can run against temporary repositories.
Each command runs `git` and `uv` with argument lists, never through a shell.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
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
DEFAULT_BRANCH = "main"
# A tag needs passed tests on each of these Python versions, on the commit that it points to.
REQUIRED_PYTHONS = ("3.11", "3.12", "3.13")

# The actions of the release report (data model, "Release report"), in the order in which they are decided.
ERROR = "error"
BLOCKED_LOCK = "blocked: lock changed"
NONE = "none"
BLOCKED_TESTS = "blocked: tests failed"
NEW_VERSION = "needs a new version"
TAG = "tag"

# The results of `lock --output`, by adapter name: {"status": "changed" | "unchanged" | "failed", "message": "..."}.
LockResults = Mapping[str, Mapping[str, str]]
LOCK_FAILED = "failed"

# Errors that a malformed `pyproject.toml`, `uv.lock` or declaration raises while it is read.
MALFORMED = (OSError, ValueError, AttributeError, TypeError, KeyError)


class ReleaseError(Exception):
    """A problem that stops the whole command, such as a missing file of provided libraries."""


@dataclass(frozen=True)
class TestRecord:
    """The test results that `test --output` writes, and the state of the repository when the tests ran."""

    __test__ = False  # Not a test class, despite its name.

    commit: str
    uncommitted_paths: tuple[str, ...]
    pythons: tuple[str, ...]
    adapters: Mapping[str, Mapping[str, str]]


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
    # The tag of this version is on `HEAD` in the local repository but not on `origin`.
    unpushed: bool = False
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


def git_process(repo: Path, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
    """Run `git` in `repo` and return the finished process.

    Git never asks for a password and never reads the terminal, so a run cannot hang on a prompt or an editor.
    """
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            check=False,
            env=environment,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        msg = f"git {' '.join(args)} did not finish within {timeout} seconds."
        raise ReleaseError(msg) from error


def run_git(repo: Path, *args: str, check: bool = True, timeout: float | None = None) -> str:
    """Run `git` in `repo` and return its output. With `check`, a failure stops the command."""
    result = git_process(repo, *args, timeout=timeout)
    if check and result.returncode != 0:
        msg = f"git {' '.join(args)} failed: {result.stderr.strip()}"
        raise ReleaseError(msg)
    return result.stdout


def repository_root(start: Path) -> Path:
    """Return the root of the Git repository that holds `start`."""
    return Path(run_git(start, "rev-parse", "--show-toplevel").strip())


def head_commit(repo: Path) -> str:
    """Return the commit of `HEAD`."""
    return run_git(repo, "rev-parse", "HEAD").strip()


def uncommitted_paths(repo: Path) -> list[str]:
    """Return the files under `adapters/` that differ from `HEAD` or are not tracked, ignored files excepted."""
    output = run_git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", "adapters")
    entries = output.split("\0")
    paths = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:  # noqa: PLR2004 - two status letters, a space, and a path
            continue
        paths.append(entry[3:])
        if entry[0] in "RC":
            # A renamed or copied file is followed by its old path.
            paths.append(entries[index])
            index += 1
    return sorted(set(paths))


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


def lock_sources(adapter: Path) -> tuple[list[str], list[str]]:
    """Return the `directory` sources that the lock of `adapter` records, and the sources that are not allowed.

    A package comes from a package index (`registry`), from another adapter of this repository (`directory`), or is
    the project itself (`editable` or `virtual` with the path `.`). Any other source is a problem: a `path`, `git` or
    `url` source, or an `editable` or `virtual` source other than the project itself. A change in such a source
    would not mark the adapter as changed.
    """
    lock = read_toml(adapter / "uv.lock")
    directories: set[str] = set()
    problems: list[str] = []
    for package in lock.get("package", []):
        for kind, value in package.get("source", {}).items():
            if kind in {"registry", "subdirectory"}:
                continue
            if kind == "directory":
                directories.add(str(value))
            elif kind in {"editable", "virtual"} and value == ".":
                continue
            elif kind in {"editable", "virtual"}:
                problems.append(f'uv.lock names the {kind} source {value}; only the project itself (".") may be {kind}')
            else:
                problems.append(
                    f"uv.lock names the {kind} source {value}; use a package index or a directory under adapters/"
                )
    return sorted(directories), problems


def glob_regex(pattern: str) -> re.Pattern[str]:
    """Return a regular expression that matches the paths that the glob `pattern` of `cache-keys` matches."""
    parts = []
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            parts.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            parts.append(".*")
            index += 2
        elif pattern[index] == "*":
            parts.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            parts.append("[^/]")
            index += 1
        else:
            parts.append(re.escape(pattern[index]))
            index += 1
    return re.compile("".join(parts))


def cache_keys_problem(repo: Path, source: Path) -> str | None:
    """Return why the `cache-keys` of the directory source `source` do not cover its package code, or None.

    `uv` reinstalls a directory source only when a file of its `cache-keys` changed, so a `file` key must match each
    `.py` file of its package `infrahub_sync_<name>/`.
    """
    label = relative(repo, source)
    pyproject = source / "pyproject.toml"
    cache_keys = read_toml(pyproject).get("tool", {}).get("uv", {}).get("cache-keys") if pyproject.is_file() else None
    if not cache_keys:
        return f"uv.lock names the directory source {label}, whose pyproject.toml declares no cache-keys"
    patterns = [
        glob_regex(entry["file"])
        for entry in cache_keys
        if isinstance(entry, Mapping) and isinstance(entry.get("file"), str)
    ]
    package = f"infrahub_sync_{source.name}"
    files = sorted(path.relative_to(source).as_posix() for path in (source / package).rglob("*.py"))
    if not files:
        return f"uv.lock names the directory source {label}, which has no package {package}/"
    uncovered = [path for path in files if not any(pattern.fullmatch(path) for pattern in patterns)]
    if uncovered:
        return (
            f"uv.lock names the directory source {label}, whose cache-keys do not cover {', '.join(uncovered)}: "
            f'add {{ file = "{package}/**/*.py" }}'
        )
    return None


def check_adapter(repo: Path, adapter: Path) -> tuple[str, list[Path], list[str]]:
    """Return the version of `adapter`, the directories its lock depends on, and the problems found.

    A problem is a version of `pyproject.toml` that differs from the version of the declaration, a missing or
    malformed file, a lock source that is not allowed, or a `directory` source that is outside `adapters/` or whose
    `cache-keys` do not cover its package code.
    """
    problems: list[str] = []
    try:
        version = str(read_toml(adapter / "pyproject.toml").get("project", {}).get("version", ""))
    except MALFORMED as error:
        return "", [], [f"pyproject.toml cannot be read: {error}"]
    declaration_path = adapter / DECLARATION
    if not declaration_path.is_file():
        problems.append(f"{DECLARATION} is missing")
    else:
        try:
            declared = str(json.loads(declaration_path.read_text(encoding="utf-8")).get("version", ""))
        except MALFORMED as error:
            problems.append(f"{DECLARATION} cannot be read: {error}")
        else:
            if declared != version:
                problems.append(
                    f"the version of pyproject.toml ({version}) differs from that of {DECLARATION} ({declared})"
                )
    if not (adapter / "uv.lock").is_file():
        problems.append("uv.lock is missing")
        return version, [], problems
    try:
        directories, source_problems = lock_sources(adapter)
    except MALFORMED as error:
        problems.append(f"uv.lock cannot be read: {error}")
        return version, [], problems
    problems += source_problems
    adapters_root = (repo / "adapters").resolve()
    sources: list[Path] = []
    for source in directories:
        resolved = (adapter / source).resolve()
        if not resolved.is_relative_to(adapters_root):
            problems.append(f"uv.lock names the directory source {source}, which is outside adapters/")
            continue
        sources.append(resolved)
        try:
            problem = cache_keys_problem(repo, resolved)
        except MALFORMED as error:
            problem = f"the pyproject.toml of the directory source {relative(repo, resolved)} cannot be read: {error}"
        if problem:
            problems.append(problem)
    return version, sources, problems


def relative(repo: Path, path: Path) -> str:
    """Return `path` relative to the repository root, with forward slashes."""
    return path.resolve().relative_to(repo.resolve()).as_posix()


# Tags and changes


def tag_version(name: str, tag: str) -> Version | None:
    """Return the version of the tag `<name>/v<version>`, or None when it is not a PEP 440 version."""
    try:
        return Version(tag.removeprefix(f"{name}/v"))
    except InvalidVersion:
        return None


def last_tag(repo: Path, name: str) -> str | None:
    """Return the tag `<name>/v<version>` with the highest PEP 440 version, or None when the adapter has no tag."""
    best: tuple[Version, str] | None = None
    for tag in run_git(repo, "tag", "--list", f"{name}/v*").split():
        version = tag_version(name, tag)
        if version is not None and (best is None or version > best[0]):
            best = (version, tag)
    return best[1] if best else None


def changed_paths(repo: Path, tag: str, paths: Sequence[str]) -> list[str]:
    """Return the files under `paths` that differ between `tag` and `HEAD`.

    Only committed changes count: a tag points to `HEAD`, so a change that is not committed would not be part of the
    release. A lock that `lock` changed is reported as "lock changed" instead.
    """
    output = run_git(repo, "diff", "--name-only", "-z", f"refs/tags/{tag}", "HEAD", "--", *paths)
    return sorted(path for path in output.split("\0") if path)


def lock_changed(repo: Path, adapter: Path) -> bool:
    """Return True when `uv.lock` of `adapter` differs from `HEAD` in the working tree."""
    return bool(run_git(repo, "status", "--porcelain", "--", relative(repo, adapter / "uv.lock")).strip())


def has_remote(repo: Path) -> bool:
    """Return True when the repository has the remote `origin`."""
    return REMOTE in run_git(repo, "remote").split()


def local_tag_commit(repo: Path, tag: str) -> str | None:
    """Return the commit of the local tag `tag`, or None when the local repository has no such tag."""
    return run_git(repo, "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}", check=False).strip() or None


def remote_tags(repo: Path) -> set[str] | None:
    """Return the tags of `origin`, or None when the repository has no `origin`.

    When `origin` exists but cannot be read, the command stops: an unknown answer must not be taken for "the tag does
    not exist". The workflow passes `--local-tags` instead, after it fetched every tag.
    """
    if not has_remote(repo):
        return None
    try:
        output = run_git(repo, "ls-remote", "--tags", REMOTE, timeout=REMOTE_TIMEOUT_SECONDS)
    except ReleaseError as error:
        msg = (
            f"Cannot read the tags of {REMOTE}, so cannot tell which tags exist there. Fetch the tags and pass "
            f"--local-tags to read the local tags only. {error}"
        )
        raise ReleaseError(msg) from error
    tags = set()
    for line in output.splitlines():
        reference = line.split("\t")[-1]
        if reference.startswith("refs/tags/") and not reference.endswith("^{}"):
            tags.add(reference.removeprefix("refs/tags/"))
    return tags


def default_branch_problem(repo: Path, branch: str) -> str | None:
    """Return why `HEAD` may not be tagged, or None when `HEAD` is on `origin/<branch>`.

    A repository without `origin` is not checked: its tags cannot be pushed.
    """
    if not has_remote(repo):
        return None
    reference = f"refs/remotes/{REMOTE}/{branch}"
    if not run_git(repo, "rev-parse", "-q", "--verify", reference, check=False).strip():
        return f"{REMOTE}/{branch} is not known here. Fetch {REMOTE}, or name the default branch with --branch."
    if git_process(repo, "merge-base", "--is-ancestor", "HEAD", reference).returncode != 0:
        return (
            f"HEAD is not on {REMOTE}/{branch}. Tags are created only on commits of the default branch: merge the "
            f"changes first, or name the default branch with --branch."
        )
    return None


# Test and lock results


def read_test_results(path: Path | None) -> TestRecord | None:
    """Read a file written by `test --output`, or return None when no file is given."""
    if path is None:
        return None
    problem = f"{path} cannot be read as test results written by `adapter-release test --output`"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        msg = f"{problem}: {error!r}"
        raise ReleaseError(msg) from error
    adapters = document.get("adapters") if isinstance(document, dict) else None
    valid = (
        isinstance(document, dict)
        and isinstance(document.get("commit"), str)
        and isinstance(document.get("uncommitted_paths"), list)
        and all(isinstance(item, str) for item in document["uncommitted_paths"])
        and isinstance(document.get("pythons"), list)
        and all(isinstance(item, str) for item in document["pythons"])
        and isinstance(adapters, dict)
        and all(
            isinstance(results, dict) and all(isinstance(value, str) for value in results.values())
            for results in adapters.values()
        )
    )
    if not valid or not isinstance(document, dict) or not isinstance(adapters, dict):
        msg = (
            f"{problem}: it needs the fields commit, uncommitted_paths, pythons and adapters. Run `test --output` "
            "again with this version of the script."
        )
        raise ReleaseError(msg)
    return TestRecord(
        commit=document["commit"],
        uncommitted_paths=tuple(document["uncommitted_paths"]),
        pythons=tuple(document["pythons"]),
        adapters=adapters,
    )


def read_lock_results(path: Path | None) -> LockResults | None:
    """Read a file written by `lock --output`, or return None when no file is given."""
    if path is None:
        return None
    problem = f"{path} cannot be read as lock results written by `adapter-release lock --output`"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        msg = f"{problem}: {error!r}"
        raise ReleaseError(msg) from error
    adapters = document.get("adapters") if isinstance(document, dict) else None
    if not isinstance(adapters, dict) or not all(
        isinstance(result, dict) and isinstance(result.get("status"), str) for result in adapters.values()
    ):
        msg = f"{problem}: it needs the field adapters, with a status for each adapter."
        raise ReleaseError(msg)
    return adapters


def lock_problem(lock_results: LockResults | None, name: str) -> str | None:
    """Return why the lock of the adapter `name` cannot be trusted, from the results of `lock --output`."""
    if lock_results is None:
        return None
    result = lock_results.get(name)
    if result is None:
        return "no lock result for this adapter: run `lock --output` again"
    if result.get("status") == LOCK_FAILED:
        return f"uv lock failed: {result.get('message', '')}".strip()
    return None


def tests_problem(row: Row, record: TestRecord | None, head: str, directories: Sequence[str]) -> str | None:
    """Return why the tests of `row` do not allow a tag, or None when they passed on each required Python version.

    The results count only when they ran on `HEAD`, with no uncommitted change in the adapter or in its directory
    sources, and passed on each version of `REQUIRED_PYTHONS`.
    """
    if record is None:
        return "no test results: run `test --output FILE` and pass FILE with --test-results"
    if record.commit != head:
        return f"the test results are for commit {record.commit[:12]}, not for HEAD {head[:12]}"
    dirty = [
        path
        for path in record.uncommitted_paths
        if any(path == directory or path.startswith(f"{directory}/") for directory in directories)
    ]
    if dirty:
        return f"the tests ran with uncommitted changes in {', '.join(dirty)}"
    failed = [python for python, result in sorted(row.tests.items()) if result != "passed"]
    if failed:
        return f"tests failed on Python {', '.join(failed)}"
    missing = [python for python in REQUIRED_PYTHONS if python not in row.tests]
    if missing:
        return f"no test result on Python {', '.join(missing)}"
    return None


# Release report


def build_report(
    repo: Path,
    test_record: TestRecord | None,
    lock_results: LockResults | None = None,
    *,
    local_tags: bool = False,
) -> list[Row]:
    """Return one row of the release report for each adapter.

    The action is decided in this order: `error`, `blocked: lock changed`, `none` (not changed since the last tag),
    `blocked: tests failed`, `needs a new version`, `tag`. An adapter whose tag is on `HEAD` here but not on `origin`
    gets `tag` too, so that `tag --push` pushes it. With `local_tags`, `origin` is not read: the tags that exist are
    the local tags only.
    """
    head = head_commit(repo)
    on_origin = None if local_tags else remote_tags(repo)
    rows = []
    for adapter in adapter_directories(repo):
        name = adapter.name
        version, sources, problems = check_adapter(repo, adapter)
        row = Row(name=name, version=version, tag=f"{name}/v{version}")
        row.tests = dict(test_record.adapters.get(name, {})) if test_record else {}
        row.lock_changed = lock_changed(repo, adapter)
        row.last_tag = last_tag(repo, name)
        directories = [relative(repo, path) for path in [adapter, *sources]]
        if row.last_tag is None:
            row.changed = True
        else:
            row.changed_paths = changed_paths(repo, row.last_tag, directories)
            row.changed = bool(row.changed_paths)
        problems += version_problems(row)
        locked = lock_problem(lock_results, name)
        if locked:
            problems.append(locked)
        local_commit = local_tag_commit(repo, row.tag)
        row.unpushed = on_origin is not None and local_commit == head and row.tag not in on_origin
        exists = local_commit is not None or (on_origin is not None and row.tag in on_origin)
        decide(row, problems, tests_problem(row, test_record, head, directories), exists=exists)
        rows.append(row)
    return rows


def version_problems(row: Row) -> list[str]:
    """Return a problem when the version of `row` is not a PEP 440 version, or is lower than that of its last tag."""
    try:
        version = Version(row.version)
    except InvalidVersion:
        return [f"the version {row.version!r} of pyproject.toml is not a PEP 440 version"]
    if row.changed and row.last_tag:
        last = tag_version(row.name, row.last_tag)
        if last is not None and version < last:
            return [f"the version {row.version} is lower than that of the last tag {row.last_tag}"]
    return []


def decide(row: Row, problems: Sequence[str], tests: str | None, *, exists: bool) -> None:
    """Set the action of `row` and the reason for it. `tests` is why the tests do not allow a tag, or None."""
    since = f"changed since {row.last_tag}" if row.last_tag else "no tag yet"
    if problems:
        row.action, row.reason = ERROR, "; ".join(problems)
    elif row.lock_changed:
        row.action = BLOCKED_LOCK
        row.reason = f"adapters/{row.name}/uv.lock changed: merge the new lock before tagging"
    elif not row.changed and not row.unpushed:
        row.action, row.reason = NONE, f"not changed since {row.last_tag}"
    elif tests:
        row.action, row.reason = BLOCKED_TESTS, tests
    elif row.unpushed:
        row.action, row.reason = TAG, f"{row.tag} is on HEAD here but not on {REMOTE}: it will be pushed with --push"
    elif exists:
        row.action, row.reason = NEW_VERSION, f"{since}, but {row.tag} exists: needs a new version"
    else:
        row.action, row.reason = TAG, f"{since}: {row.tag} will be created"


def table_cell(text: str) -> str:
    """Return `text` as the content of one cell of a Markdown table."""
    return " ".join(text.split()).replace("|", "\\|")


def format_table(rows: Sequence[Row], sync_version: str) -> str:
    """Return the release report as a Markdown table, which reads in a terminal and in a GitHub job summary.

    The table ends with a blank line, so that a line printed after it does not become a row of the table.
    """
    lines = [
        f"Release report against the libraries of Sync {sync_version}",
        "",
        "| Adapter | Version | Lock changed | Tests | Changed since last tag | Action | Reason | Changed paths |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        tests = ", ".join(f"{python} {result}" for python, result in sorted(row.tests.items())) or "not run"
        changed = f"{'yes' if row.changed else 'no'} ({row.last_tag or 'no tag'})"
        paths = "<br>".join(table_cell(path) for path in row.changed_paths) or "-"
        lines.append(
            f"| {row.name} | {table_cell(row.version)} | {'yes' if row.lock_changed else 'no'} | {table_cell(tests)} "
            f"| {changed} | {row.action} | {table_cell(row.reason)} | {paths} |"
        )
    return "\n".join(lines) + "\n"


# Commands


def lock_adapters(repo: Path, sync: Path, output: Path | None = None) -> int:
    """Lock each adapter again with the provided libraries held at their versions, and print each lock that changed.

    With `output`, write the result of each adapter to that file, so that `plan` and `tag` give an adapter whose lock
    failed the action `error`. Return 1 when `uv lock` failed for an adapter.
    """
    arguments = ["uv", "lock", *upgrade_arguments(provided_library_pins(sync))]
    results: dict[str, dict[str, str]] = {}
    for adapter in adapter_directories(repo):
        lock = adapter / "uv.lock"
        before = lock.read_bytes() if lock.is_file() else None
        result = subprocess.run(arguments, cwd=adapter, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            lines = [line for line in result.stderr.splitlines() if line.strip()]
            message = lines[-1].strip() if lines else f"exit status {result.returncode}"
            results[adapter.name] = {"status": LOCK_FAILED, "message": message}
            print(f"{adapter.name}: uv lock failed: {result.stderr.strip()}")
            continue
        after = lock.read_bytes() if lock.is_file() else None
        status = "changed" if before != after else "unchanged"
        results[adapter.name] = {"status": status, "message": ""}
        print(f"{adapter.name}: uv.lock {status}")
    if output is not None:
        output.write_text(json.dumps({"adapters": results}, indent=2) + "\n", encoding="utf-8")
    return 1 if any(result["status"] == LOCK_FAILED for result in results.values()) else 0


def run_tests(repo: Path, sync: Path, pythons: Sequence[str], names: Sequence[str], output: Path | None) -> int:
    """Run the tests of each adapter on each Python version, print the results, and write them to `output`.

    The file also records the commit of `HEAD`, the uncommitted files under `adapters/` and the Python versions, so
    that `plan` and `tag` use the results only for the commit on which they ran.
    """
    adapters = {adapter.name: adapter for adapter in adapter_directories(repo)}
    unknown = sorted(set(names) - set(adapters))
    if unknown:
        msg = f"No adapter named {', '.join(unknown)} under {repo / 'adapters'}."
        raise ReleaseError(msg)
    selected = sorted(names) if names else sorted(adapters)
    commit = head_commit(repo)
    dirty = uncommitted_paths(repo)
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
        document = {"commit": commit, "uncommitted_paths": dirty, "pythons": list(pythons), "adapters": results}
        output.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    failed = any(result != "passed" for by_python in results.values() for result in by_python.values())
    return 1 if failed else 0


def sync_version_of(sync: Path) -> str:
    """Return the Sync version that the file of provided libraries names."""
    return str(read_provided_libraries(sync).get("sync_version", "unknown"))


def plan(  # noqa: PLR0913 - each argument is one option of the command line
    repo: Path,
    sync: Path,
    test_results: Path | None,
    lock_results: Path | None = None,
    *,
    as_json: bool,
    local_tags: bool = False,
) -> int:
    """Print the release report. Return 1 when a row is `error`."""
    sync_version = sync_version_of(sync)
    rows = build_report(repo, read_test_results(test_results), read_lock_results(lock_results), local_tags=local_tags)
    if as_json:
        print(json.dumps({"sync_version": sync_version, "adapters": [row.as_json() for row in rows]}, indent=2))
    else:
        print(format_table(rows, sync_version))
    return 1 if any(row.action == ERROR for row in rows) else 0


@dataclass(frozen=True)
class TagOptions:
    """The options of the `tag` command."""

    test_results: Path
    lock_results: Path
    push: bool = False
    as_json: bool = False
    local_tags: bool = False
    branch: str = DEFAULT_BRANCH
    tags_file: Path | None = None


def tag(repo: Path, sync: Path, options: TagOptions) -> int:
    """Create the tags of the `tag` rows on `HEAD`, and push them to `origin` with `push`.

    The tags are lightweight. Creates nothing when `HEAD` is not on the default branch of `origin`, or when a lock
    changed, even in an `error` row, because a tag must point to a commit that holds the new lock.

    Returns 1 when `HEAD` is not on the default branch, when a lock changed, when a row is `error`, and when no tag
    was created or pushed while a row is blocked. Returns 0 otherwise.
    """
    if options.push and options.local_tags:
        msg = "--push needs the tags of origin, so it cannot be used with --local-tags."
        raise ReleaseError(msg)
    sync_version = sync_version_of(sync)
    messages: list[str] = []
    created: list[str] = []
    to_push: list[str] = []
    pushed: list[str] = []

    def finish(rows: Sequence[Row], status: int) -> int:
        if options.tags_file is not None:
            options.tags_file.write_text("".join(f"{name}\n" for name in to_push), encoding="utf-8")
        if options.as_json:
            document = {
                "sync_version": sync_version,
                "adapters": [row.as_json() for row in rows],
                "created": created,
                "to_push": to_push,
                "pushed": pushed,
            }
            print(json.dumps(document, indent=2))
            for message in messages:
                print(message, file=sys.stderr)
        else:
            if rows:
                print(format_table(rows, sync_version))
            for message in messages:
                print(message)
        return status

    refusal = default_branch_problem(repo, options.branch)
    if refusal:
        messages.append(f"No tag created: {refusal}")
        return finish([], 1)
    rows = build_report(
        repo,
        read_test_results(options.test_results),
        read_lock_results(options.lock_results),
        local_tags=options.local_tags,
    )
    # Every changed lock blocks, also the lock of an adapter whose row is `error`.
    blocking = [row for row in rows if row.lock_changed]
    if blocking:
        locks = ", ".join(f"adapters/{row.name}/uv.lock" for row in blocking)
        messages.append(
            f"No tag created: these locks changed: {locks}. Merge the new locks, then run the release again."
        )
        return finish(rows, 1)
    to_push.extend(row.tag for row in rows if row.action == TAG)
    for name in to_push:
        if local_tag_commit(repo, name) is None:
            # `tag.gpgsign=false`: a lightweight tag, even where the Git configuration signs every tag.
            run_git(repo, "-c", "tag.gpgsign=false", "tag", name, "HEAD")
            created.append(name)
            messages.append(f"Created {name}")
    if options.push and to_push:
        run_git(repo, "push", "--atomic", REMOTE, *(f"refs/tags/{name}" for name in to_push))
        pushed.extend(to_push)
        messages.append(f"Pushed {', '.join(pushed)} to {REMOTE}")
    elif to_push:
        messages.append(f"Not pushed: {', '.join(to_push)}. Push them with --push.")
    if not to_push:
        messages.append("No tag to create or push.")
    if any(row.action == ERROR for row in rows):
        return finish(rows, 1)
    blocked = any(row.action in {BLOCKED_LOCK, BLOCKED_TESTS} for row in rows)
    return finish(rows, 1 if blocked and not to_push else 0)
