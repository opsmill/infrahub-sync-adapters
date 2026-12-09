# Feature Specification: Adapters reuse each other's code without copies, each with its own lock

**Feature Branch**: `001-adapters-workspace`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "`~/.codex/worktrees/9837/infrahub-sync/dev/specs/031-registered-adapters/brief-adapters-workspace.md`",
changed in the session of 2026-12-07 below.

## Summary

- Problem: `peeringmanager` and `webex` each keep a copy of the Generic REST code of `genericrestapi`, and the README
  asks maintainers to keep the three files identical by hand. A team outside OpsMill that wants to build an adapter
  on top of a maintained adapter has no way to do it except copying its code. Comments in this repository still
  describe the earlier model of adapter files and builds.
- Needed: each adapter keeps its own lock. An adapter that uses another adapter's code depends on that adapter's
  directory in the same repository, and its lock includes it: the lock of `peeringmanager` includes `genericrestapi`,
  and the lock of the Infrahub adapter includes neither. Sync accepts such a dependency when it installs an adapter.
  Users outside OpsMill can install any declared adapter and reuse its code in their own adapters "without
  duplicating code as much as possible".
- An adapter in another repository can depend on a maintained adapter through a Git submodule or a Git dependency.
  Sync never fetches that second repository on its own: when it is not yet a registered adapter source, Sync asks the
  administrator whether to register it, and the answer is no unless the administrator confirms (FR-012).

## Sources

- [`brief-adapters-workspace.md`](https://github.com/opsmill/infrahub-sync/blob/feat/git-only-adapter-alpha/dev/specs/031-registered-adapters/brief-adapters-workspace.md)
  of spec 031 in `opsmill/infrahub-sync`, commit `2efb2cdaa`. On 2026-12-07 this commit was not pushed: the link
  works once branch `feat/git-only-adapter-alpha` is pushed. The session of 2026-12-07 below replaces its decision of
  one workspace with one lock.
- [`spec.md`](https://github.com/opsmill/infrahub-sync/blob/feat/git-only-adapter-alpha/dev/specs/031-registered-adapters/spec.md)
  of spec 031, session of 2026-12-05 (decisions 5, 6 and 13) and session of 2026-12-07 (answers to questions 8, 15, 19
  and 21).
- [`handoff-2026-12-05.md`](https://github.com/opsmill/infrahub-sync/blob/feat/git-only-adapter-alpha/dev/specs/031-registered-adapters/handoff-2026-12-05.md)
  of spec 031, section "Facts about `opsmill/infrahub-sync-adapters` at `8d4c6f3`".
- `infrahub_sync/adapter_files/lock.py` of `opsmill/infrahub-sync` at `4cf025a19`, line 71: the lock check refuses
  every `editable`, `directory`, `virtual` and `path` source.
- This repository at `669f3b8`: `README.md`, `adapters/*/pyproject.toml`, `adapters/*/infrahub-sync-adapter.json`, and
  the constitution, version 1.0.0.
- A trial on 2026-12-07 in a scratch copy of `adapters/peeringmanager` and `adapters/genericrestapi`, described under
  Assumptions. Nothing was committed.

## Clarifications

### Session 2026-12-07

- Q: Does the repository have one lock for all adapters? → A: No. "We should not have one lock for all adapters. We
  will have one lock per adapter." The lock of `peeringmanager` includes `genericrestapi`. The Infrahub adapter needs
  neither, so it has its own lock without them. This replaces the decision of one workspace with one root lock in the
  brief and in spec 031 (session of 2026-12-05, decision 6, and the answer to question 19).
- Q: Who reuses the adapters? → A: OpsMill and people outside OpsMill. People outside OpsMill must be able to use any
  adapter that OpsMill declares and reuse it in their own adapters, with "something simple without duplicating code
  as much as possible, so they can integrate more seamlessly". A Git submodule with a uv workspace was named as one
  possible way, "or something else".
- Q: How does OpsMill reuse code between its own adapters? → A: Inside the same repository, "in the same tree, from
  one folder to the others".
- Facts checked in the same session, by trials in a scratch directory and in the code of `opsmill/infrahub-sync`
  (alpha worktree at `2efb2cdaa`):
    - A path dependency on another adapter's directory is recorded in the lock as a `directory` source, both for a
      sibling (`../genericrestapi`) and for a nested copy (`../vendor/adapters/genericrestapi`).
    - A uv workspace member is recorded as an `editable` source instead. A Git submodule combined with the uv
      workspace feature would therefore be refused by the rule of FR-008.
    - Sync's Git reader (`infrahub_sync/adapter_files/git_source.py`, lines 20-33) refuses submodules and redirects,
      so a fetch never leaves the address that the administrator registered. A submodule only points to a commit of
      a second repository: its code is not in the fetched repository.
- Q: May Sync fetch a second repository when it installs an adapter? → A: Only when an administrator agrees. The
  answer is "something between" fetching any address that the fetched content names and fetching only registered
  adapter sources, because registering every source first "will be counterintuitive on some usage for customers".
  When an adapter uses another source through a Git submodule, a Git dependency "or whatever you want to call
  them", Sync tells the administrator that the adapter uses another source and asks whether to add it. The default
  is not to add it. The question is an item of the web interface and of the API for now. A deployment setting may
  come later.
- The three questions of the first draft (one resolution for every adapter, change detection with a shared lock, and
  pull requests that move other adapters' versions) no longer apply, because no lock is shared.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A maintainer fixes the Generic REST code once (Priority: P1)

An OpsMill maintainer fixes a bug in the Generic REST code. Today the maintainer changes three files: the
`genericrestapi` adapter and the copies in `peeringmanager` and `webex`. After this change the maintainer changes the
`genericrestapi` directory only. `peeringmanager` and `webex` use the fix through their dependency on that directory.

**Why this priority**: removing the copies is the reason the work started. A fix that reaches only one copy is a
defect that users of the other adapters keep.

**Independent Test**: change one line of the Generic REST code in `adapters/genericrestapi`, then run the tests of
`peeringmanager` and `webex`. Both test runs exercise the changed line, and no other file needs a change.

**Acceptance Scenarios**:

1. **Given** the change is made, **When** a maintainer searches the repository for the Generic REST code, **Then** it
   is found in `adapters/genericrestapi` only.
2. **Given** a change to the Generic REST code in `genericrestapi`, **When** the tests of `peeringmanager` and `webex`
   run, **Then** they run against the changed code.
3. **Given** the change is made, **When** a maintainer reads the README, **Then** it no longer asks to keep copies of
   the Generic REST code identical.

---

### User Story 2 - An administrator installs Peering Manager from a tag (Priority: P1)

A Sync administrator installs the `peeringmanager` adapter from this repository, at a tag such as
`peeringmanager/v1.1.0`. Sync installs the adapter together with the `genericrestapi` code of the same commit, and the
first plan that uses Peering Manager as a source runs.

**Why this priority**: without it, removing the copies breaks the install of `peeringmanager` and `webex` for every
deployment.

**Independent Test**: on a Sync checkout with the rule of FR-008, install `peeringmanager` from a commit of this
repository that has the change, then run a plan with a Peering Manager source. The install succeeds and the plan runs.

**Acceptance Scenarios**:

1. **Given** a commit of this repository with the change, **When** an administrator installs `peeringmanager` or
   `webex` from it, **Then** Sync accepts the install and installs the `genericrestapi` directory of that commit with
   the adapter.
2. **Given** an install of `netbox`, which depends on no other adapter, **When** the install completes, **Then** no
   other adapter's code is installed with it.
3. **Given** a lock that names a directory outside the fetched repository, or a directory with a build step of its
   own, **When** an administrator installs an adapter from it, **Then** Sync refuses the install and names the
   dependency and the reason.

---

### User Story 3 - A team outside OpsMill builds its adapter on a maintained adapter (Priority: P2)

A network team outside OpsMill needs an adapter for a REST API that OpsMill does not support. In its own repository,
the team writes a small adapter on top of `genericrestapi`, as `peeringmanager` does, without copying the Generic REST
code. It locks its adapter, registers its repository as an adapter source in Sync, and installs the adapter. When
OpsMill releases a new `genericrestapi` tag, the team moves to it by changing one reference and locking again.

**Why this priority**: it opens the maintained adapters to reuse outside OpsMill. It depends on the repository
becoming public (spec 031, decision 13), so it can follow User Stories 1 and 2.

**Independent Test**: in a repository outside this one, create an adapter that depends on `genericrestapi` at a tag
through a Git submodule or a Git dependency (FR-012). Lock it, install it in Sync, agree to register the second
repository when Sync asks, and run a plan with it.

**Acceptance Scenarios**:

1. **Given** a public tag of `genericrestapi`, **When** a team outside OpsMill depends on it from its own repository,
   **Then** the team's repository contains no copy of the Generic REST code.
2. **Given** that adapter, and `opsmill/infrahub-sync-adapters` registered as an adapter source, **When** an
   administrator installs it in Sync, **Then** Sync installs the `genericrestapi` code at the commit that the team's
   lock pins, with no question.
4. **Given** that adapter, and a second repository that is not a registered adapter source, **When** an
   administrator installs it, **Then** Sync stops before fetching the second repository, shows its address and
   commit, and asks whether to register it. The install continues only when the administrator agrees.
3. **Given** a new tag of `genericrestapi`, **When** the team moves to it, **Then** the team changes one reference and
   locks again, and changes no copied code.

---

### User Story 4 - OpsMill locks and tags the adapters before a Sync release (Priority: P2)

Before each Sync release, an OpsMill release manager runs a workflow of this repository. It locks each adapter again
against the libraries of that Sync release, runs the tests of each adapter, and tags each adapter whose result
changed with `<name>/v<version>`. The Sync release then lists those tags.

**Why this priority**: the order of a Sync release in spec 031 (question 21) needs it, but it can follow the change
of the adapters themselves.

**Independent Test**: run the workflow against a list of provided libraries where one library changes version. The
workflow reports the adapters whose result changed, tags only those, and creates no other tag.

**Acceptance Scenarios**:

1. **Given** the libraries of a Sync release, **When** the workflow runs, **Then** each adapter is locked with those
   libraries held at the release's versions, and the tests of each adapter run.
2. **Given** a change to `genericrestapi` since the last tags, **When** the workflow runs, **Then** `peeringmanager`
   and `webex` count as changed, even when their own locks did not change.
3. **Given** an adapter whose tests fail, **When** the workflow ends, **Then** no tag is created for it and the
   workflow reports the failure.

---

### User Story 5 - A maintainer reads only current instructions (Priority: P3)

A maintainer who opens an adapter's `pyproject.toml` or the README reads how the adapter is installed, reused and
tested today. No text describes the adapter file, the build command, or a copy of a module of `opsmill/infrahub-sync`.

**Why this priority**: out-of-date text misleads, but it does not break an install.

**Independent Test**: search the repository for "adapter file", "build command" and "a copy of
`infrahub_sync/adapters/`". No match is found.

**Acceptance Scenarios**:

1. **Given** the change, **When** a maintainer searches for the terms of the Independent Test, **Then** there is no
   match.

---

### Edge Cases

- `ipfabricsync` takes `urllib3-future` from its own package index. It keeps its own lock and its own index, as
  today.
- A deployment that installed `peeringmanager` or `webex` from an earlier tag keeps its copy of the Generic REST code
  until it installs a new tag.
- An install from a commit made before this change, where no adapter depends on another, keeps working.
- An adapter that depends on an adapter that itself depends on a third one: the install includes all three
  directories, and only those.
- The lock of `peeringmanager` names the `genericrestapi` directory but not its code. A change to the Generic REST
  code therefore does not change the lock of `peeringmanager` (see FR-016).
- A team outside OpsMill depends on a tag of `genericrestapi` that OpsMill later moves to another commit. The team's
  lock pins the full commit, so the install does not change until the team locks again.
- The administrator refuses to register the second repository. The install ends with no version installed, and the
  refusal names the address.
- A team copies the adapter directory into its own repository with `git subtree`. No second repository is needed, and
  FR-008 alone applies.

## Requirements *(mandatory)*

### Functional Requirements

#### Each adapter keeps its own lock

- **FR-001**: Each adapter project under `adapters/` MUST keep its own lock. The repository MUST NOT have a lock
  shared by several adapters.
- **FR-002**: An adapter that uses another adapter's code MUST depend on that adapter's directory in this repository,
  and its lock MUST include that dependency. An adapter's lock MUST NOT include an adapter it does not use.
- **FR-003**: `genericrestapi` MUST stay an adapter that can be installed on its own.
- **FR-004**: `peeringmanager` and `webex` MUST depend on the `genericrestapi` directory. Their copies of the Generic
  REST code MUST be removed.
- **FR-005**: The tests of each adapter MUST run from its own directory with its locked dependencies, on each Python
  version that its `requires-python` allows (3.11, 3.12 and 3.13 today). The tests of `peeringmanager` and `webex`
  MUST run against the `genericrestapi` directory of the same commit.
- **FR-006**: Text that describes the adapter file, the build command, a copy of a module of `opsmill/infrahub-sync`,
  or the copies of the Generic REST code MUST be removed from the README and the `pyproject.toml` files.
- **FR-007**: The README MUST explain how an adapter depends on another adapter of this repository: by a path
  dependency on its directory, not as a uv workspace member, because Sync refuses the `editable` source that a
  workspace member gets in a lock. It MUST also explain how a repository outside OpsMill reuses a maintained adapter
  (FR-012).

#### What Sync accepts at install (`opsmill/infrahub-sync`)

- **FR-008**: When Sync checks the lock of an adapter at install, it MUST accept a `directory` source only when both
  conditions hold:
    - its path, resolved from the adapter directory, stays inside the fetched repository;
    - it has no build step of its own to run.

  Sync installs such a directory as files, as it installs the adapter's own package. This rule changes
  `infrahub_sync/adapter_files/lock.py` of `opsmill/infrahub-sync`, which refuses every `directory` source today
  (line 71).
- **FR-009**: Sync MUST keep refusing every other local source and every URL source in a lock, and every Git source
  except under FR-012 to FR-012d. A refusal MUST name the dependency and the condition it fails.
- **FR-010**: An install MUST include only the directories that the adapter depends on, directly or through another
  adapter, and not every adapter of the repository.
- **FR-011**: Sync MUST keep accepting a commit of this repository where no adapter depends on another.

#### Reuse outside OpsMill

- **FR-012**: A team outside OpsMill MUST be able to reuse a maintained adapter from its own repository, through a Git
  submodule or a Git dependency that names this repository at a tag or a full commit, and install the result in
  Sync. The team's lock MUST pin the full commit of the second repository.
- **FR-012a**: When an install needs a repository that is not a registered adapter source, Sync MUST NOT fetch it.
  Sync MUST stop the install and show the administrator the address of that repository, the commit, and the
  dependency or submodule that names it.
- **FR-012b**: The web interface and the API MUST let the administrator choose whether to register that address as an
  adapter source, with its own optional token, and then continue the install. The default choice MUST be not to
  register it. Only an account that may manage adapters can make the choice.
- **FR-012c**: Once the address is a registered adapter source, later installs that need it MUST NOT ask again.
- **FR-012d**: Sync MUST fetch the second repository with the same rules as the first: the `https` protocol only, no
  redirect, no hook, the pinned commit only, and FR-008 applied to the directory it takes from it.
- **FR-013**: The reuse of FR-012 MUST NOT need a package published to PyPI, because the maintained adapters are not
  published there (spec 031, decision 5).

#### Releases

- **FR-014**: Each adapter MUST be tagged on its own, as `<name>/v<version>`, where the version is the version of its
  declaration and of its `pyproject.toml`.
- **FR-015**: A workflow of this repository MUST lock each adapter against the libraries of a Sync release (the
  versions in `infrahub_sync/provided_libraries.json` of that release), run the tests of each adapter, and tag each
  adapter whose result changed. It MUST NOT tag an adapter whose tests fail.
- **FR-016**: An adapter's result counts as changed when its lock changed, or when the code of an adapter directory it
  depends on changed, since its last tag. A changed adapter MUST get a new version before it is tagged, because Sync
  keeps one checksum for each adapter name and version (spec 031 handoff, "Risks"). A change to the Generic REST code
  therefore requires a new version of `peeringmanager` and `webex`.
- **FR-017**: The maintained adapters MUST NOT be published to PyPI.
- **FR-018**: The next release of `peeringmanager` and of `webex` MUST say, in its changelog, that the adapter now
  depends on `genericrestapi` instead of carrying a copy of its code.

### Key Entities

- **Adapter project**: a directory under `adapters/` with its declaration, its package, its tests and its own lock. It
  has a name, a version, and the adapter directories it depends on.
- **Adapter dependency**: a dependency of one adapter project on another adapter's directory in the same repository,
  recorded in the first adapter's lock as a `directory` source.
- **Adapter tag**: `<name>/v<version>`, pointing to the commit of one adapter release.
- **Provided libraries**: the libraries that a Sync release provides, with their versions, listed in
  `infrahub_sync/provided_libraries.json` of that release.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The Generic REST code exists in one place in this repository, down from three.
- **SC-002**: A fix to the Generic REST code changes files in one adapter directory only.
- **SC-003**: All ten adapters install from one commit and pass their tests on Python 3.11, 3.12 and 3.13.
- **SC-004**: An administrator installs `peeringmanager` and `webex` from a tag with no extra step compared with
  `netbox`.
- **SC-005**: A team outside OpsMill builds and installs an adapter on top of `genericrestapi` with no copy of its
  code, and moves to a new `genericrestapi` tag by changing one reference.
- **SC-005a**: No install fetches a repository that is not a registered adapter source without an administrator
  agreeing to register it first.
- **SC-006**: Before a Sync release, the workflow tags only the adapters whose result changed, and creates no tag for
  an adapter whose tests fail.
- **SC-007**: A search of this repository for the out-of-date terms of User Story 5 returns no match.

## Assumptions

- A trial on 2026-12-07 added a dependency on `../genericrestapi` to a scratch copy of `peeringmanager` and locked it
  with uv. The lock resolved 49 packages and recorded `infrahub-sync-genericrestapi 1.0.0` with
  `source = { directory = "../genericrestapi" }`. The trial did not install the result in Sync.
- Sync's Git reader reads only the three root files of the adapter directory and the package that `entry` names
  (`infrahub_sync/adapter_files/git_source.py`, lines 27-33, alpha worktree at `2efb2cdaa`). FR-008 therefore also
  needs Sync to read, from the same commit, the adapter directories that the lock names. That is a change to
  spec 031.
- The rule of FR-008 is implemented in `opsmill/infrahub-sync`, in its own pull request, before or with the first
  commit of this repository that removes the copies. Until then, an install of `peeringmanager` or `webex` from such a
  commit is refused.
- Spec 031 of `opsmill/infrahub-sync` stores, for each installed version, what the install needs. Its text still
  names the root `pyproject.toml`, the root `uv.lock` and the workspace members (session of 2026-12-07, question 3).
  It must be changed to store the adapter directory, its lock and the adapter directories it depends on.
- FR-012 to FR-012d change spec 031, which refuses every Git source in a lock and every submodule
  (`git_source.py`, lines 20-22). Where Sync stores the source of the second repository for each installed version
  follows the storage of spec 031.
- User Story 3 needs this repository to be public, which spec 031 expects "after the test" (decision 13).
- The workflow of FR-015 runs in this repository. Which CI service runs it is not known: this repository has no CI
  today.
- The SBOM for each adapter tag is a later change (spec 031, question 20) and is not part of this spec.

## Out of Scope

- How Sync stores, fetches and installs an adapter version, apart from the rules of FR-008 to FR-012 (spec 031).
- Moving the Infrahub adapter to this repository. Spec 031 decides it; the Infrahub project then becomes one more
  adapter project with its own lock.
- Making this repository public.
- A deployment setting that registers a second repository without asking. It was named in the session of 2026-12-07 as a possible
  later change.
