# Quickstart: validate spec 001

All commands run from the repository root unless a step says otherwise. `SYNC` is an `opsmill/infrahub-sync`
checkout with registered-adapter support, for example an export of commit `2efb2cdaa`:

```bash
git -C /path/to/infrahub-sync archive 2efb2cdaa | tar -x -C /tmp/sync-2efb2cdaa
```

## 1. The Generic REST code exists once (SC-001, User Story 1)

```bash
grep -rln 'class GenericrestapiAdapter' adapters --include=*.py --exclude-dir=.venv
```

Expected: `adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py` only.

## 2. A change to `genericrestapi` reaches `peeringmanager` and `webex` (SC-002)

```bash
echo '# quickstart marker' >> adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py
for a in peeringmanager webex; do
  (cd adapters/$a && uv run --locked python -c \
    "import pathlib, infrahub_sync_genericrestapi.adapter as m; print('$a', 'quickstart marker' in pathlib.Path(m.__file__).read_text())")
done
git checkout adapters/genericrestapi/infrahub_sync_genericrestapi/adapter.py
```

Expected: `peeringmanager True` and `webex True`, with no other file changed.

## 3. Each adapter keeps its own lock (FR-001, FR-002, contract `adapter-dependency.md`)

```bash
test ! -e uv.lock && ! grep -rq 'tool.uv.workspace' --include=pyproject.toml . && echo "no shared lock"
grep -l 'directory = "../genericrestapi"' adapters/*/uv.lock
grep -n 'editable = "\.\./' adapters/*/uv.lock || echo "no editable sibling"
```

Expected: `no shared lock`; only the locks of `peeringmanager` and `webex`; `no editable sibling`.

## 4. All tests pass on three Python versions (SC-003, FR-005)

```bash
for py in 3.11 3.12 3.13; do
  for d in adapters/*/; do
    (cd "$d" && PYTHONPATH="$SYNC" uv run --locked --python "$py" pytest -q) || echo "FAILED: $d $py"
  done
done
```

Expected: no `FAILED` line. Compare with the baseline in `overnight-2026-12-07.md`.

## 5. No out-of-date text (SC-007, FR-006)

```bash
grep -rniE 'adapter file|build command|a copy of `infrahub_sync/|copy of the generic rest|carries its shared' \
  --exclude-dir=.git --exclude-dir=dev --exclude-dir=.specify --exclude-dir=.agents --exclude-dir=.venv . \
  || echo "no match"
```

Expected: `no match`.

## 6. The release script (FR-014 to FR-016, contract `release-script.md`)

```bash
(cd development/adapter_release && uv run --locked pytest -q)
release="uv run --project development/adapter_release adapter-release"
$release plan --sync "$SYNC"
$release lock --sync "$SYNC" --output /tmp/locks.json
$release test --sync "$SYNC" --adapter genericrestapi --adapter peeringmanager --output /tmp/results.json
$release plan --sync "$SYNC" --test-results /tmp/results.json --lock-results /tmp/locks.json
```

Expected: the tests pass. Each `plan` prints one row per adapter and creates nothing. Without test results, every
adapter shows `blocked: tests failed`. With the results, on a commit with no tag, `genericrestapi` and
`peeringmanager` show `tag` and the other adapters show `blocked: tests failed` with "no test result on Python 3.11,
3.12, 3.13". To check `tag`, use a scratch clone whose `origin` is a bare scratch repository: `tag` refuses a commit
that is not on `origin/main` unless `--branch` names its branch, creates lightweight tags, and pushes them only with
`--push`; a second `tag --push` pushes nothing.

## 7. Not verifiable in this repository alone

- User Story 2 (install of `peeringmanager` from a tag) and User Story 3 (reuse from another repository) need the Sync
  changes of `contracts/sync-install-rules.md`.
- The workflow `.github/workflows/release-adapters.yml` runs only once it is on the default branch.
