# Contract: release script and workflow

Covers FR-014 to FR-017. Based on research R4 to R6 and [`data-model.md`](../data-model.md).

## Command line

Run from `development/adapter_release/` with `uv run adapter-release <command>`, or from the repository root with
`uv run --project development/adapter_release adapter-release <command>`.

| Command | Arguments | What it does | Exit status |
|---|---|---|---|
| `lock` | `--sync PATH` | Locks each adapter again with each library of `PATH/infrahub_sync/provided_libraries.json` held at its version (`uv lock --upgrade-package <name>==<version>`), and prints each adapter whose lock changed. | 0; 2 when the file is missing or unreadable; 1 when `uv lock` fails for an adapter |
| `test` | `--sync PATH`, `--python VERSION` (repeatable, default 3.11, 3.12, 3.13), `--adapter NAME` (repeatable, default all), `--output FILE` (optional, JSON results) | Runs `uv run --locked --python VERSION pytest` in each adapter with `PYTHONPATH=PATH`, and prints passed or failed for each adapter and version. | 0 when all pass, 1 otherwise |
| `plan` | `--sync PATH`, `--test-results FILE` (optional, written by `test --output FILE`) | Prints the release report of `data-model.md` as a table, and as JSON with `--json`. Reads the tags from the local repository and checks `origin` with `git ls-remote --tags`. | 0; 1 when a row is `error` |
| `tag` | same as `plan`, plus `--push` | Creates the tags of the `tag` rows. Pushes them to `origin` only with `--push`. Creates nothing when a row is `blocked: lock changed`. | 0; 1 when nothing could be tagged because of a blocked row |

`plan` and `tag` also report `error` for an adapter whose lock names a `directory` source that declares no
`cache-keys` (critique E7), and list the paths that changed since the last tag (critique E1).

Messages name the adapter and the reason, for example
`peeringmanager: changed since peeringmanager/v1.0.0, but peeringmanager/v1.0.0 exists: needs a new version`.

## Workflow `.github/workflows/release-adapters.yml`

- Trigger: `workflow_dispatch` only. Inputs:
    - `sync-ref` (required): a tag, branch or commit of `opsmill/infrahub-sync`;
    - `push-tags` (boolean, default `false`).
- Permissions: `contents: read` for the workflow. Only the job that pushes tags gets `contents: write`, and it runs
  only when `push-tags` is true.
- `sync-ref` reaches the steps only as `ref:` of `actions/checkout` and through an environment variable, never
  inside a `run:` script (critique E4).
- Steps:
    1. check out this repository with all history and tags;
    2. check out `opsmill/infrahub-sync` at `sync-ref` into `sync/`;
    3. install uv and Python 3.11, 3.12 and 3.13;
    4. `adapter-release lock --sync sync`; if a lock changed, upload the changed locks as an artifact;
    5. `adapter-release test --sync sync --output results.json`;
    6. `adapter-release plan --sync sync --test-results results.json`, written to the job summary;
    7. `adapter-release tag --sync sync --test-results results.json`, with `--push` only when `push-tags` is true.
- It never publishes to PyPI (FR-017).

## Not verified in this run

GitHub runs a `workflow_dispatch` workflow only once its file is on the default branch. The script is tested locally;
the workflow file is checked for syntax only.
