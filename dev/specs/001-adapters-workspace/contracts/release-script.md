# Contract: release script and workflow

Covers FR-014 to FR-017. Based on research R4 to R6 and [`data-model.md`](../data-model.md).

## Command line

Run from `development/adapter_release/` with `uv run adapter-release <command>`, or from the repository root with
`uv run --project development/adapter_release adapter-release <command>`.

Every command takes `--sync PATH` (an `opsmill/infrahub-sync` checkout) and `--repo PATH` (the root of this
repository; by default, the Git repository of the current directory). Exit status 2 means a problem that stops the
whole command, for example a missing or malformed file of provided libraries, test results or lock results, or a
`git` command that failed.

| Command | Other arguments | What it does | Exit status |
|---|---|---|---|
| `lock` | `--output FILE` (optional) | Locks each adapter again with each library of `PATH/infrahub_sync/provided_libraries.json` held at its version (`uv lock --upgrade-package <name>==<version>`), and prints whether each lock changed. With `--output`, writes the result of each adapter to a JSON file (see below). | 0; 1 when `uv lock` failed for an adapter (the other adapters are still locked); 2 |
| `test` | `--python VERSION` (repeatable, default 3.11, 3.12, 3.13), `--adapter NAME` (repeatable, default all), `--output FILE` (optional) | Runs `uv run --locked --python VERSION pytest` in each adapter with `PYTHONPATH=PATH`, and prints passed or failed for each adapter and version. With `--output`, writes the results to a JSON file (see below). | 0 when all pass; 1 otherwise; 2 for an unknown adapter |
| `plan` | `--test-results FILE` and `--lock-results FILE` (both optional), `--json`, `--local-tags` | Prints the release report of `data-model.md` as a table that ends with a blank line, or as JSON with `--json`. Reads the local tags, and the tags of `origin` with one `git ls-remote --tags` unless `--local-tags` is given. Changes nothing. | 0; 1 when a row is `error`; 2, also when `origin` exists but cannot be read without `--local-tags` |
| `tag` | `--test-results FILE` and `--lock-results FILE` (both required), `--json`, `--local-tags`, `--push`, `--branch NAME` (default `main`), `--tags-file FILE` | Gives each adapter the same action as `plan`. Creates a lightweight tag `<name>/v<version>` on `HEAD` for each `tag` row (`git -c tag.gpgsign=false tag <name> HEAD`, with no input from the terminal), unless the tag is already there. With `--push`, pushes the tags of the `tag` rows with `git push --atomic origin`. With `--tags-file`, writes the names of these tags, one per line. With `--json`, stdout holds only the JSON document, which adds `created`, `to_push` and `pushed`; the other messages go to stderr. | see below |

Exit status of `tag`:

- 1, and no tag created, when `HEAD` is not an ancestor of `origin/<branch>`. A repository without `origin` is not
  checked, because its tags cannot be pushed. The workflow also runs the tag job only on the default branch.
- 1, and no tag created, when the lock of any adapter changed, even in an `error` row.
- 1 when a row is `error`; the tags of the other `tag` rows are still created.
- 1 when no tag was created or pushed and a row is `blocked: lock changed` or `blocked: tests failed`.
- 2 for `--push` with `--local-tags`, because `--push` needs the tags of `origin`; and as for every command.
- 0 otherwise, including when nothing changed.

The tags of `origin`:

- Without `--local-tags`, a tag on `HEAD` here that `origin` does not have, for example after a `tag` without
  `--push` or after a failed push, gets the action `tag` with the reason
  `<name>/v<version> is on HEAD here but not on origin: it will be pushed with --push`. `tag --push` then pushes it.
- With `--local-tags`, `origin` is not read; the tags that exist are the local tags. Use it after fetching every
  tag, as the workflow does, where the job has no credentials to read `origin`.

The results file of `test --output` holds `commit` (the commit of `HEAD`), `uncommitted_paths` (the files under
`adapters/` that differed from `HEAD` or were not tracked when the tests started), `pythons` (the versions run) and
`adapters` (`passed` or `failed` per adapter and version). `plan` and `tag` give `blocked: tests failed` to a changed
adapter unless the file is for `HEAD`, no file of `uncommitted_paths` is in the adapter or in one of its `directory`
sources, and its tests passed on 3.11, 3.12 and 3.13. The reason says which condition failed. Without
`--test-results`, every changed adapter is blocked.

The results file of `lock --output` holds `adapters`, with `status` (`changed`, `unchanged` or `failed`) and
`message` (the last line of the `uv lock` error) for each adapter. With `--lock-results`, an adapter whose lock
failed gets `error` with the reason `uv lock failed: <message>`, and an adapter that the file does not name gets
`error` with the reason `no lock result for this adapter`.

`plan` and `tag` also report `error` for an adapter when:

- the version of `pyproject.toml` differs from that of the declaration, is not a PEP 440 version, or is lower than
  the version of the last tag while the adapter changed. A version equal to that of the last tag gives
  `needs a new version`;
- `pyproject.toml`, the declaration or `uv.lock` is missing or cannot be read;
- the lock names a source other than a package index (`registry`), the project itself (`editable` or `virtual` with
  the path `.`) or a `directory` under `adapters/`. A `path`, `git` or `url` source is an error, as is an `editable`
  or `virtual` source with another path;
- a `directory` source declares no `[tool.uv] cache-keys`, or no `file` key of them matches each `.py` file of its
  package `infrahub_sync_<name>/` (critique E7).

They also list the paths that changed since the last tag (critique E1).

Messages name the adapter and the reason, for example
`peeringmanager: changed since peeringmanager/v1.0.0, but peeringmanager/v1.0.0 exists: needs a new version`.

## Workflow `.github/workflows/release-adapters.yml`

- Trigger: `workflow_dispatch` only. Inputs:
    - `sync-ref` (required): a tag, branch or commit of `opsmill/infrahub-sync`;
    - `push-tags` (boolean, default `false`).
- Permissions: `contents: read` for the workflow. Only the job that pushes tags gets `contents: write`. It runs only
  when `push-tags` is true and the workflow runs on the default branch. Every checkout sets
  `persist-credentials: false`, and `setup-uv` gets an empty `github-token` in that job, so no step that runs `uv`
  or the release script has a token. The checkouts use the token to fetch and do not store it.
- `sync-ref` reaches the steps only as `ref:` of `actions/checkout` and through an environment variable, never
  inside a `run:` script (critique E4).
- Steps of the job "Lock, test and plan":
    1. check out this repository with all history and tags;
    2. check out `opsmill/infrahub-sync` at `sync-ref` into `sync/`;
    3. install uv and Python 3.11, 3.12 and 3.13;
    4. `adapter-release lock --sync sync --output lock-results.json`. Exit status 1 does not stop the job, because
       the file records which adapters failed; if a lock changed, the locks that changed, and only those, are
       uploaded as the artifact `changed-locks`;
    5. `adapter-release test --sync sync --output results.json`;
    6. `adapter-release plan --sync sync --test-results results.json --lock-results lock-results.json --local-tags`,
       written to the job summary.
- Steps of the job "Create and push the tags", when `push-tags` is true:
    1. the same checkouts, and uv; download `results.json`;
    2. `adapter-release lock --sync sync --output lock-results.json` again, in this fresh checkout;
    3. `adapter-release tag --sync sync --test-results results.json --lock-results lock-results.json --local-tags
       --branch <default branch> --tags-file tags.txt`, without `--push`, written to the job summary;
    4. the last step, the only `run:` step that receives the token: when `tags.txt` is not empty,
       `git push --atomic origin refs/tags/<tag> ...`. The token reaches `git` through the environment as an HTTP
       header that the log masks. This step also runs when step 3 exited 1 after it tagged other adapters.
- It never publishes to PyPI (FR-017).

## Not verified in this run

GitHub runs a `workflow_dispatch` workflow only once its file is on the default branch. The script is tested locally;
the workflow file is checked for syntax only.
