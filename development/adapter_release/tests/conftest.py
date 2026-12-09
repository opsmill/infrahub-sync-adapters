"""Fixtures that build a temporary Git repository with a fake `adapters/` tree and a fake Sync checkout."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

PROVIDED_LIBRARIES = {
    "sync_version": "3.0.0",
    "libraries": [
        {"name": "diffsync", "version": "2.1.0", "modules": []},
        {"name": "requests", "version": "2.32.5", "modules": []},
    ],
}

# A fake `uv` for the `lock` and `test` commands. It records each call in `UV_LOG`. `uv lock` appends a line to
# `uv.lock` when the adapter directory holds a file `CHANGE_LOCK`, and fails when it holds `FAIL_LOCK`.
# `uv run` fails when the adapter directory holds `FAIL_TESTS`.
FAKE_UV = """#!/bin/sh
echo "$(basename "$PWD") PYTHONPATH=$PYTHONPATH $*" >> "$UV_LOG"
if [ "$1" = "lock" ]; then
    if [ -f FAIL_LOCK ]; then echo "No solution found" >&2; exit 1; fi
    if [ -f CHANGE_LOCK ]; then echo "# relocked" >> uv.lock; fi
    exit 0
fi
if [ "$1" = "run" ] && [ -f FAIL_TESTS ]; then exit 1; fi
exit 0
"""


def git(repo: Path, *args: str) -> str:
    """Run `git` in `repo` with signing turned off, and return its output."""
    result = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


@dataclass
class Workspace:
    """A temporary repository of adapters and a Sync checkout next to it."""

    repo: Path
    sync: Path

    def write_adapter(
        self,
        name: str,
        *,
        version: str = "1.0.0",
        declaration_version: str | None = None,
        directory_sources: tuple[str, ...] = (),
        cache_keys: str = "package",
    ) -> Path:
        """Write the files of the adapter `name` and return its directory.

        `cache_keys` is `package` (keys that cover the package code), `pyproject` (`pyproject.toml` only) or `none`.
        """
        directory = self.repo / "adapters" / name
        (directory / f"infrahub_sync_{name}").mkdir(parents=True, exist_ok=True)
        (directory / f"infrahub_sync_{name}" / "__init__.py").write_text(f'"""Adapter {name}."""\n', encoding="utf-8")
        pyproject = f'[project]\nname = "infrahub-sync-{name}"\nversion = "{version}"\n'
        if cache_keys == "package":
            pyproject += f'\n[tool.uv]\ncache-keys = [{{ file = "pyproject.toml" }}, {{ file = "infrahub_sync_{name}/**/*.py" }}]\n'
        elif cache_keys == "pyproject":
            pyproject += '\n[tool.uv]\ncache-keys = [{ file = "pyproject.toml" }]\n'
        (directory / "pyproject.toml").write_text(pyproject, encoding="utf-8")
        declaration = {"format_version": 1, "name": name, "version": declaration_version or version}
        (directory / "infrahub-sync-adapter.json").write_text(json.dumps(declaration) + "\n", encoding="utf-8")
        lock = f'version = 1\n\n[[package]]\nname = "infrahub-sync-{name}"\nsource = {{ editable = "." }}\n'
        for source in directory_sources:
            lock += f'\n[[package]]\nname = "infrahub-sync-{source}"\nsource = {{ directory = "../{source}" }}\n'
        (directory / "uv.lock").write_text(lock, encoding="utf-8")
        return directory

    def commit(self, message: str = "change") -> None:
        """Commit every change of the repository."""
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def tag(self, name: str) -> None:
        """Create the lightweight tag `name` on `HEAD`."""
        git(self.repo, "tag", name)

    def tags(self) -> list[str]:
        """Return the local tags of the repository."""
        return git(self.repo, "tag", "--list").split()


@pytest.fixture
def isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the configuration of this machine out of every `git` call, the script's included."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for variable in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{variable}_NAME", "Test")
        monkeypatch.setenv(f"{variable}_EMAIL", "test@example.com")


@pytest.fixture
def workspace(tmp_path: Path, isolated_git: None) -> Workspace:  # noqa: ARG001
    """A repository with three adapters: `genericrestapi`, `peeringmanager` that depends on it, and `netbox`."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "config", "tag.gpgsign", "false")
    sync = tmp_path / "sync"
    (sync / "infrahub_sync").mkdir(parents=True)
    (sync / "infrahub_sync" / "provided_libraries.json").write_text(json.dumps(PROVIDED_LIBRARIES), encoding="utf-8")
    space = Workspace(repo=repo, sync=sync)
    space.write_adapter("genericrestapi")
    space.write_adapter("peeringmanager", directory_sources=("genericrestapi",))
    space.write_adapter("netbox")
    space.commit("initial")
    return space


@pytest.fixture
def fake_uv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put the fake `uv` first on `PATH` and return the file in which it records its calls."""
    bin_directory = tmp_path / "bin"
    bin_directory.mkdir()
    executable = bin_directory / "uv"
    executable.write_text(FAKE_UV, encoding="utf-8")
    executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "uv.log"
    log.touch()
    monkeypatch.setenv("PATH", f"{bin_directory}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("UV_LOG", str(log))
    return log
