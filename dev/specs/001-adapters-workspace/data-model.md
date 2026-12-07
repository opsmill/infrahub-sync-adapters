# Data model: Adapters reuse each other's code without copies, each with its own lock

No database is involved. The entities are files of this repository and Git tags.

## Adapter project

- Where: `adapters/<name>/`.
- Fields: `name` (the directory name, and `name` in `infrahub-sync-adapter.json`); `version` (equal in
  `pyproject.toml` and the declaration); `lock` (`adapters/<name>/uv.lock`); `dependencies on adapters` (the
  `directory` sources of its lock).
- Rules:
    - the two versions are equal, or the release script stops with an error for that adapter;
    - the lock holds no `editable` or `virtual` source other than the project itself (`source = { editable = "." }`);
    - a `directory` source resolves, from the adapter directory, to another directory under `adapters/`.

## Adapter dependency

- Where: `[project] dependencies` and `[tool.uv.sources]` of the depending adapter, and its lock.
- Fields: the package name (`infrahub-sync-<name>`), the path (`../<name>`).
- Lock form: `source = { directory = "../<name>" }` on the package, and `{ name = ..., directory = "../<name>" }`
  under the metadata of the depending project.
- Rule: the directory it names declares `cache-keys` that cover its package code (research R2).

## Adapter tag

- Form: `<name>/v<version>`, for example `peeringmanager/v1.1.0`.
- The last tag of an adapter is the tag `<name>/v*` with the highest version, by PEP 440 ordering.

## Provided libraries

- Where: `infrahub_sync/provided_libraries.json` of an `opsmill/infrahub-sync` reference.
- Fields used: `sync_version`, and `libraries[].name` and `libraries[].version`.

## Release report

- Produced by the release script, one row per adapter.
- Fields: `name`; `version`; `lock changed` (yes or no); `tests` (passed or failed, per Python version);
  `changed since last tag` (yes or no, with the last tag or "no tag"); `action`, one of:
    - `tag` (`<name>/v<version>` will be or was created);
    - `none` (not changed);
    - `needs a new version` (changed, but `<name>/v<version>` exists);
    - `blocked: lock changed` (merge the new lock first);
    - `blocked: tests failed`;
    - `error` (for example, versions that differ).
- State: with `push-tags` false, no row is acted on. With `push-tags` true, only `tag` rows create and push a tag,
  and only when no row of the run is `blocked: lock changed`.
