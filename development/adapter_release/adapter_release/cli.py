"""Command line of the release script: `adapter-release lock|test|plan|tag|changed|check-fragments|prepare|notes`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from adapter_release.changes import (
    FRAGMENT_TYPES,
    changed_adapters,
    dump,
    format_releases,
    prepare,
    release_notes,
)
from adapter_release.release import (
    DEFAULT_BRANCH,
    REQUIRED_PYTHONS,
    ReleaseError,
    TagOptions,
    lock_adapters,
    plan,
    repository_root,
    run_tests,
    tag,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

LOCAL_COMMANDS = frozenset({"changed", "check-fragments", "prepare", "notes"})


def parser() -> argparse.ArgumentParser:
    """Return the parser of the command line."""
    root = argparse.ArgumentParser(
        prog="adapter-release",
        description="Lock, test and tag the adapters of this repository against the libraries of a Sync release.",
    )
    commands = root.add_subparsers(dest="command", required=True)

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.add_argument("--sync", type=Path, required=True, help="Path of an opsmill/infrahub-sync checkout.")
        sub.add_argument(
            "--repo",
            type=Path,
            default=None,
            help="Root of this repository. By default, the Git repository of the current directory.",
        )
        return sub

    lock = command("lock", "Lock each adapter again with the libraries that Sync provides held at their versions.")
    lock.add_argument("--output", type=Path, default=None, help="Write the result of each adapter to this JSON file.")

    test = command("test", "Run the tests of each adapter on each Python version.")
    test.add_argument("--python", action="append", help="A Python version. Repeat it. Default: 3.11, 3.12 and 3.13.")
    test.add_argument("--adapter", action="append", default=[], help="An adapter name. Repeat it. Default: all.")
    test.add_argument(
        "--output", type=Path, default=None, help="Write the results, the commit and the Python versions to this file."
    )

    for name, help_text in (
        ("plan", "Print the release report."),
        ("tag", "Create the lightweight tags of the rows whose action is `tag`."),
    ):
        sub = command(name, help_text)
        sub.add_argument(
            "--test-results",
            type=Path,
            default=None,
            required=name == "tag",
            help="JSON file written by `test --output`. Without it, every changed adapter is blocked.",
        )
        sub.add_argument(
            "--lock-results",
            type=Path,
            default=None,
            required=name == "tag",
            help="JSON file written by `lock --output`. An adapter whose lock failed gets the action `error`.",
        )
        sub.add_argument("--json", action="store_true", help="Print the report as JSON.")
        sub.add_argument(
            "--local-tags",
            action="store_true",
            help="Read the local tags only, and do not read the tags of origin. Fetch every tag first.",
        )
        if name == "tag":
            sub.add_argument(
                "--push",
                action="store_true",
                help="Push the new tags, and the tags on HEAD that origin does not have, to origin.",
            )
            sub.add_argument(
                "--branch",
                default=DEFAULT_BRANCH,
                help=f"Default branch of origin. HEAD must be on it. Default: {DEFAULT_BRANCH}.",
            )
            sub.add_argument(
                "--tags-file", type=Path, default=None, help="Write the names of the tags to push, one per line."
            )

    # The commands below read the Git history and the files of `adapters/` only, so they take no `--sync`.
    def local_command(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.add_argument(
            "--repo",
            type=Path,
            default=None,
            help="Root of this repository. By default, the Git repository of the current directory.",
        )
        return sub

    for name, help_text in (
        ("changed", "Print, as JSON, the adapters that the commits since the merge base of --base and HEAD change."),
        (
            "check-fragments",
            "Fail when an adapter changed since the merge base of --base and HEAD has no new fragment.",
        ),
    ):
        sub = local_command(name, help_text)
        sub.add_argument(
            "--base",
            required=True,
            help="A branch, tag or commit. When it is not a commit of this repository, every adapter counts as changed.",
        )

    prepare_command = local_command(
        "prepare",
        "Raise the version of each adapter that has changelog fragments, and of the adapters that depend on it.",
    )
    prepare_command.add_argument("--output", type=Path, default=None, help="Write the new versions to this JSON file.")

    notes_command = local_command(
        "notes", "Print the section of an adapter's CHANGELOG.md for a tag <name>/v<version>."
    )
    notes_command.add_argument("--tag", required=True, help="The tag <name>/v<version>.")
    return root


def run_local_command(repo: Path, arguments: argparse.Namespace) -> int:
    """Run one of the commands that need no Sync checkout."""
    if arguments.command == "changed":
        print(dump(changed_adapters(repo, arguments.base)), end="")
        return 0
    if arguments.command == "check-fragments":
        result = changed_adapters(repo, arguments.base)
        if result["all"]:
            print(f"{arguments.base} is not a commit of this repository: no fragment is checked.")
            return 0
        for name in result["missing_fragments"]:
            print(
                f"adapters/{name} changed, but no changelog fragment was added under adapters/{name}/changelog/. "
                f"Add a file <id>.<type>.md, where <type> is one of: {', '.join(FRAGMENT_TYPES)}."
            )
        if not result["missing_fragments"]:
            changed = ", ".join(result["direct"]) or "none"
            print(f"Each changed adapter has a new changelog fragment. Changed adapters: {changed}.")
        return 1 if result["missing_fragments"] else 0
    if arguments.command == "prepare":
        releases = prepare(repo)
        if arguments.output is not None:
            arguments.output.write_text(dump([release.as_json() for release in releases]), encoding="utf-8")
        print(format_releases(releases), end="")
        return 0
    notes = release_notes(repo, arguments.tag)
    if notes is None:
        print(f"adapter-release: the changelog has no section for {arguments.tag}.", file=sys.stderr)
        return 1
    print(notes, end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit status: 2 for a problem that stops the whole command."""
    arguments = parser().parse_args(argv)
    try:
        repo = arguments.repo.resolve() if arguments.repo else repository_root(Path.cwd())
        if arguments.command in LOCAL_COMMANDS:
            return run_local_command(repo, arguments)
        sync = arguments.sync.resolve()
        if arguments.command == "lock":
            return lock_adapters(repo, sync, arguments.output)
        if arguments.command == "test":
            pythons = arguments.python or list(REQUIRED_PYTHONS)
            return run_tests(repo, sync, pythons, arguments.adapter, arguments.output)
        if arguments.command == "plan":
            return plan(
                repo,
                sync,
                arguments.test_results,
                arguments.lock_results,
                as_json=arguments.json,
                local_tags=arguments.local_tags,
            )
        options = TagOptions(
            test_results=arguments.test_results,
            lock_results=arguments.lock_results,
            push=arguments.push,
            as_json=arguments.json,
            local_tags=arguments.local_tags,
            branch=arguments.branch,
            tags_file=arguments.tags_file,
        )
        return tag(repo, sync, options)
    except ReleaseError as error:
        print(f"adapter-release: {error}", file=sys.stderr)
        return 2
