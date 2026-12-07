# Contract: one adapter depends on another adapter of this repository

Covers FR-001 to FR-005 and FR-007. Based on research R1 and R2.

## The depending adapter

`adapters/<name>/pyproject.toml`:

```toml
[project]
dependencies = [
    "infrahub-sync>=3.0.0a1,<4",
    "infrahub-sync-genericrestapi",
]

[tool.uv.sources]
infrahub-sync-genericrestapi = { path = "../genericrestapi" }
```

- The path is relative to the adapter directory and names a directory under `adapters/`.
- No `editable = true`, and no `[tool.uv.workspace]` anywhere in the repository: both make the lock record an
  `editable` source, which Sync refuses (FR-008).
- The code imports the other adapter's package by its own name, for example
  `from infrahub_sync_genericrestapi.adapter import GenericrestapiAdapter, GenericrestapiModel`.
- `uv lock` in the adapter directory updates the lock in the same commit (constitution, Principle II).

Resulting lock entries:

```toml
[[package]]
name = "infrahub-sync-genericrestapi"
version = "1.0.0"
source = { directory = "../genericrestapi" }
```

## The adapter that is depended on

`adapters/<name>/pyproject.toml` declares which files invalidate its build:

```toml
[tool.uv]
cache-keys = [{ file = "pyproject.toml" }, { file = "infrahub_sync_<name>/**/*.py" }]
```

Without it, uv keeps the build it made from the earlier code (research R2).

## Checks

- `uv run --locked pytest` in the depending adapter runs against the code of the directory in the same commit.
- `grep -n 'editable = "\.\./' adapters/*/uv.lock` finds nothing.
- An adapter that depends on no other adapter has no `directory` source in its lock.
