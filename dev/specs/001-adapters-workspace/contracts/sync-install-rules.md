# Contract: what Sync accepts at install (blocked in this run)

Covers FR-008 to FR-012d. These changes belong to `opsmill/infrahub-sync`. They are not implemented in this run,
because another run is changing the same code (PR #465). This document is the input of the later pull request in that
repository. The line numbers are those of the alpha worktree at `2efb2cdaa`.

## Today

- `infrahub_sync/adapter_files/lock.py`, line 71: `_LOCAL_SOURCES = ("editable", "directory", "virtual", "path")`.
  Every such source is refused, except the project itself.
- `infrahub_sync/adapter_files/git_source.py`, lines 20-33: the reader fetches one tag or commit of one address,
  refuses submodules and redirects, and reads only the three root files of the adapter directory and the package
  that `entry` names.

## Rules to implement

1. `directory` source (FR-008, FR-010, FR-011):
    - accepted when its path, resolved from the adapter directory, stays inside the fetched repository, and the
      directory has no build step of its own to run (it holds a `pyproject.toml` whose build backend builds a pure
      Python package from its files, as `hatchling` does for the adapters of this repository);
    - the reader takes, from the same commit, the three root files and the package of each such directory, and
      follows their own `directory` sources, so the install holds exactly the directories the adapter depends on;
    - the stored source of the version (spec 031) holds those directories.
2. Every other local source, every URL source, and every Git source outside rule 3 stays refused (FR-009). The
   refusal names the dependency and the condition it fails.
3. Git source in the lock (FR-012 to FR-012d):
    - accepted only when pinned to a full commit;
    - when its address is a registered adapter source, the install fetches it with the same rules as the first
      repository, and FR-008 applies to the directory it takes;
    - when it is not, the install stops before any fetch. The install record shows the address, the commit and the
      dependency or submodule that names it;
    - the web interface and the API offer one choice: register the address as an adapter source, with an optional
      token, and continue the install. The default is not to register it. Only an account with the
      `manage-adapters` permission can choose;
    - once registered, later installs that need it do not ask again.
4. A Git submodule of the fetched repository is treated like a Git source pinned to the submodule's commit (rule 3).
5. A commit of this repository with no `directory` source keeps installing as today (FR-011).

## Changes to spec 031 that this needs

- Decision 6 and the answers to questions 3 and 19 of the session of 2026-12-07: no workspace, no root lock; the
  stored source holds the adapter directory, its lock and the adapter directories it depends on.
- The refusal of Git sources and submodules: replaced by rule 3.
