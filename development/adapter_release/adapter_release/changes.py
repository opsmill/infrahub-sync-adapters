"""Find the adapters that a change touches, prepare a release from the changelog fragments, and read release notes.

These commands need no Sync checkout: they read the Git history and the files of `adapters/` only.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from packaging.version import InvalidVersion, Version

from adapter_release.release import (
    DECLARATION,
    MALFORMED,
    ReleaseError,
    adapter_directories,
    check_adapter,
    git_process,
    last_tag,
    run_git,
    tag_version,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

CHANGELOG_DIRECTORY = "changelog"
CHANGELOG_FILE = "CHANGELOG.md"

# The fragment types of `[tool.towncrier]` in each adapter's `pyproject.toml`, which are those of Sync.
FRAGMENT_TYPES = ("security", "removed", "deprecated", "added", "changed", "fixed", "housekeeping")
# The part of the version that a fragment type raises. Any other type raises the patch number.
MAJOR_TYPES = frozenset({"removed"})
MINOR_TYPES = frozenset({"added", "changed", "deprecated"})
MAJOR, MINOR, PATCH = 3, 2, 1

# Paths outside `adapters/` that adapter tests read, such as the example configurations, the schema snapshots, the
# schema-mapping page and the NetBox datasets. A change under one of them selects every adapter for testing.
SHARED_TEST_INPUTS = ("examples/", "tests/", "docs/", "development/netbox/")


@dataclass(frozen=True)
class Release:
    """The version that `prepare` gives one adapter, and why."""

    name: str
    previous: str
    version: str
    reason: str

    def as_json(self) -> dict[str, str]:
        """Return the release as the JSON object that `prepare --output` writes."""
        return {"name": self.name, "previous": self.previous, "version": self.version, "reason": self.reason}


# Fragments


def fragment_type(filename: str) -> str | None:
    """Return the type of the fragment `filename`, or None when towncrier would not read it.

    towncrier reads `<id>.<type>.md` and `<id>.<type>.<counter>.md`, where `<type>` is one of `FRAGMENT_TYPES`. It
    takes the last dotted part that is a type, so `123.unknown.fixed.md` is a `fixed` fragment.
    """
    if not filename.endswith(".md"):
        return None
    parts = filename.removesuffix(".md").split(".")
    if len(parts) > 2 and parts[-1].isdigit():  # noqa: PLR2004 - an id, a type and a counter
        parts = parts[:-1]
    if len(parts) < 2:  # noqa: PLR2004 - an id and a type
        return None
    return parts[-1] if parts[-1] in FRAGMENT_TYPES else None


def fragments(adapter: Path) -> list[Path]:
    """Return the fragments of `adapter` that towncrier reads: the direct children of `changelog/` with a type."""
    directory = adapter / CHANGELOG_DIRECTORY
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir() if path.is_file() and fragment_type(path.name))


def bump_level(types: Iterable[str]) -> int:
    """Return the part of the version that the fragment types `types` raise: MAJOR, MINOR or PATCH."""
    level = PATCH
    for kind in types:
        if kind in MAJOR_TYPES:
            return MAJOR
        if kind in MINOR_TYPES:
            level = MINOR
    return level


def raise_version(version: Version, level: int) -> Version:
    """Return `version` with the part `level` raised by one and the parts after it set to zero."""
    if level == MAJOR:
        return Version(f"{version.major + 1}.0.0")
    if level == MINOR:
        return Version(f"{version.major}.{version.minor + 1}.0")
    return Version(f"{version.major}.{version.minor}.{version.micro + 1}")


# Dependencies between adapters


def dependencies(repo: Path) -> dict[str, list[str]]:
    """Return, for each adapter, the adapters that its lock records as `directory` sources."""
    result: dict[str, list[str]] = {}
    for adapter in adapter_directories(repo):
        _, sources, _ = check_adapter(repo, adapter)
        result[adapter.name] = sorted(source.name for source in sources)
    return result


def with_dependents(depends_on: Mapping[str, list[str]], names: Iterable[str]) -> list[str]:
    """Return `names` and every adapter that depends on one of them, directly or through another adapter."""
    selected = set(names)
    grew = True
    while grew:
        grew = False
        for name, sources in depends_on.items():
            if name not in selected and selected.intersection(sources):
                selected.add(name)
                grew = True
    return sorted(selected)


# Changed adapters


def merge_base(repo: Path, base: str) -> str | None:
    """Return the merge base of `base` and `HEAD`, or None when `base` is not a commit of this repository."""
    if not base or set(base) == {"0"}:
        # GitHub gives 40 zeros as `before` for the first push of a branch.
        return None
    result = git_process(repo, "merge-base", base, "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def diff_names(repo: Path, start: str, *options: str) -> list[str]:
    """Return the files that differ between the commit `start` and `HEAD`."""
    output = run_git(repo, "diff", "--name-only", "-z", *options, start, "HEAD", "--")
    return sorted(path for path in output.split("\0") if path)


def adapter_of(path: str) -> str | None:
    """Return the adapter name of a path `adapters/<name>/...`, or None."""
    parts = path.split("/")
    return parts[1] if len(parts) > 2 and parts[0] == "adapters" else None  # noqa: PLR2004 - adapters, name, file


def changed_adapters(repo: Path, base: str) -> dict[str, Any]:
    """Return the adapters that the commits since the merge base of `base` and `HEAD` change.

    - `direct`: the adapters with a changed file other than a changelog fragment;
    - `affected`: those adapters and every adapter that depends on one of them, whose tests must run again. Every
      adapter when a path of `SHARED_TEST_INPUTS` changed, because adapter tests read those paths;
    - `missing_fragments`: the `direct` adapters to which the commits add no changelog fragment;
    - `all`: True when `base` is not a commit of this repository. Then every adapter is in `affected` and none in
      `direct`, because what changed is not known.
    """
    names = [adapter.name for adapter in adapter_directories(repo)]
    start = merge_base(repo, base)
    if start is None:
        return {"all": True, "base": None, "direct": [], "affected": names, "missing_fragments": []}
    direct: set[str] = set()
    shared = False
    for path in diff_names(repo, start):
        name = adapter_of(path)
        if name in names and path.split("/")[2] != CHANGELOG_DIRECTORY:
            direct.add(name)
        shared = shared or path.startswith(SHARED_TEST_INPUTS)
    with_fragment: set[str] = set()
    for path in diff_names(repo, start, "--diff-filter=A"):
        parts = path.split("/")
        is_fragment = len(parts) == 4 and parts[2] == CHANGELOG_DIRECTORY and fragment_type(parts[3])  # noqa: PLR2004
        if is_fragment:
            with_fragment.add(parts[1])
    return {
        "all": False,
        "base": start,
        "direct": sorted(direct),
        "affected": names if shared else with_dependents(dependencies(repo), direct),
        "missing_fragments": sorted(direct - with_fragment),
    }


# Release preparation


def read_version(adapter: Path) -> Version:
    """Return the version of the `pyproject.toml` of `adapter`."""
    text = (adapter / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'(?m)^version = "([^"]*)"', text)
    if match is None:
        msg = f'{adapter / "pyproject.toml"} has no line version = "...".'
        raise ReleaseError(msg)
    try:
        return Version(match.group(1))
    except InvalidVersion as error:
        msg = f"The version {match.group(1)!r} of {adapter.name} is not a PEP 440 version."
        raise ReleaseError(msg) from error


def write_version(adapter: Path, version: str) -> None:
    """Write `version` to the `pyproject.toml` and the declaration of `adapter`, keeping the rest of each file."""
    for filename, pattern, replacement in (
        ("pyproject.toml", r'(?m)^version = "[^"]*"', f'version = "{version}"'),
        (DECLARATION, r'"version": "[^"]*"', f'"version": "{version}"'),
    ):
        path = adapter / filename
        text = path.read_text(encoding="utf-8")
        new_text, count = re.subn(pattern, replacement, text, count=1)
        if count != 1:
            msg = f"{path} has no version to replace."
            raise ReleaseError(msg)
        path.write_text(new_text, encoding="utf-8")


def next_version(repo: Path, adapter: Path, level: int) -> tuple[Version, Version]:
    """Return the current version of `adapter` and the version to release, raised by `level` from its last tag.

    Without a tag, the current version is released as it is. A current version above the raised one is kept, so that
    a version raised by hand is never lowered.
    """
    current = read_version(adapter)
    tag = last_tag(repo, adapter.name)
    last = tag_version(adapter.name, tag) if tag else None
    if last is None:
        return current, current
    return current, max(current, raise_version(last, level))


def prepare(repo: Path) -> list[Release]:
    """Give a new version to each adapter that has fragments, and to each adapter that depends on one of them.

    The part of the version raised follows the fragment types: `removed` raises the major number; `added`, `changed`
    or `deprecated` the minor number; any other type the patch number. An adapter released only because it depends
    on a released adapter gets the patch number raised and a `housekeeping` fragment that names that release.
    Writes the versions and the fragments; building the changelogs with towncrier is left to the caller.
    """
    adapters = {adapter.name: adapter for adapter in adapter_directories(repo)}
    depends_on = dependencies(repo)
    releases: dict[str, Release] = {}
    for name, adapter in adapters.items():
        found = fragments(adapter)
        if not found:
            continue
        types = [kind for path in found if (kind := fragment_type(path.name))]
        current, version = next_version(repo, adapter, bump_level(types))
        reason = f"{len(found)} fragment(s): {', '.join(sorted(set(types)))}"
        releases[name] = Release(name, str(current), str(version), reason)
    # Each pass adds the adapters that depend on an adapter released in an earlier pass.
    pending = True
    while pending:
        pending = False
        for name in sorted(adapters):
            released = [source for source in depends_on.get(name, []) if source in releases]
            if not released:
                continue
            notes = [f"Depends on `{source}` {releases[source].version}." for source in released]
            fragment_names = [
                adapters[name] / CHANGELOG_DIRECTORY / f"+{source}-{releases[source].version}.housekeeping.md"
                for source in released
            ]
            missing = [(path, note) for path, note in zip(fragment_names, notes, strict=True) if not path.exists()]
            if name not in releases:
                current, version = next_version(repo, adapters[name], PATCH)
                reason = f"depends on {', '.join(released)}"
                releases[name] = Release(name, str(current), str(version), reason)
                pending = True
            for path, note in missing:
                path.parent.mkdir(exist_ok=True)
                path.write_text(note + "\n", encoding="utf-8")
    for release in releases.values():
        if release.version != release.previous:
            write_version(adapters[release.name], release.version)
    return [releases[name] for name in sorted(releases)]


def format_releases(releases: list[Release]) -> str:
    """Return the releases as a Markdown table for the release pull request and the job summary."""
    if not releases:
        return "No adapter has a changelog fragment: nothing to release.\n"
    lines = ["| Adapter | Version | New version | Reason |", "|---|---|---|---|"]
    lines += [f"| {r.name} | {r.previous} | {r.version} | {r.reason} |" for r in releases]
    return "\n".join(lines) + "\n"


# Release notes


def release_notes(repo: Path, tag: str) -> str | None:
    """Return the section of `adapters/<name>/CHANGELOG.md` for the tag `<name>/v<version>`, without its heading.

    Returns None when the changelog has no section for that version. A section starts at a level-2 heading that holds
    `v<version>]` and ends at the next level-2 heading.
    """
    name, separator, version = tag.partition("/v")
    if not separator or not name or not version:
        msg = f"The tag {tag!r} does not have the form <name>/v<version>."
        raise ReleaseError(msg)
    path = repo / "adapters" / name / CHANGELOG_FILE
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    except MALFORMED as error:
        msg = f"{path} cannot be read: {error}"
        raise ReleaseError(msg) from error
    marker = f"v{version}]"
    start = next(
        (index for index, line in enumerate(lines) if line.startswith("## ") and marker in line),
        None,
    )
    if start is None:
        return None
    end = next((index for index in range(start + 1, len(lines)) if lines[index].startswith("## ")), len(lines))
    return "\n".join(lines[start + 1 : end]).strip() + "\n"


def dump(document: object) -> str:
    """Return `document` as indented JSON with a final newline."""
    return json.dumps(document, indent=2) + "\n"
