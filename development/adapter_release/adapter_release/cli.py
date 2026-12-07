"""Command line of the release script: `adapter-release lock|test|plan|tag`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from adapter_release.release import ReleaseError, lock_adapters, plan, repository_root, run_tests, tag

if TYPE_CHECKING:
    from collections.abc import Sequence

DEFAULT_PYTHONS = ("3.11", "3.12", "3.13")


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

    command("lock", "Lock each adapter again with the libraries that Sync provides held at their versions.")

    test = command("test", "Run the tests of each adapter on each Python version.")
    test.add_argument("--python", action="append", help="A Python version. Repeat it. Default: 3.11, 3.12 and 3.13.")
    test.add_argument("--adapter", action="append", default=[], help="An adapter name. Repeat it. Default: all.")
    test.add_argument("--output", type=Path, default=None, help="Write the results to this JSON file.")

    for name, help_text in (
        ("plan", "Print the release report."),
        ("tag", "Create the tags of the rows whose action is `tag`."),
    ):
        sub = command(name, help_text)
        sub.add_argument(
            "--test-results",
            type=Path,
            default=None,
            required=name == "tag",
            help="JSON file written by `test --output`.",
        )
        sub.add_argument("--json", action="store_true", help="Print the report as JSON.")
        if name == "tag":
            sub.add_argument("--push", action="store_true", help="Push the new tags to origin.")
    return root


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit status: 2 for a problem that stops the whole command."""
    arguments = parser().parse_args(argv)
    try:
        repo = arguments.repo.resolve() if arguments.repo else repository_root(Path.cwd())
        sync = arguments.sync.resolve()
        if arguments.command == "lock":
            return lock_adapters(repo, sync)
        if arguments.command == "test":
            pythons = arguments.python or list(DEFAULT_PYTHONS)
            return run_tests(repo, sync, pythons, arguments.adapter, arguments.output)
        if arguments.command == "plan":
            return plan(repo, sync, arguments.test_results, as_json=arguments.json)
        return tag(repo, sync, arguments.test_results, push=arguments.push, as_json=arguments.json)
    except ReleaseError as error:
        print(f"adapter-release: {error}", file=sys.stderr)
        return 2
