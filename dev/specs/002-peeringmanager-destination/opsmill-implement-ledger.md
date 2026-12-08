# Implementation ledger

Base commit: 3e32008

Note: the shared modules, the adapters' changes and their tests were drafted in the working tree while the critique
subagent ran (it ended twice without a report). Each chunk below checks its part, runs its tests, and commits it, so
every change of this feature lands after the base commit and the review covers it.

## Chunk: Phase 1: Setup

| Task | Outcome | Reason when not done |
|------|---------|----------------------|
| T001 | ✅ done | |
| T002 | ✅ done | |
| T003 | ✅ done | |
| T004 | ✅ done | |

Decisions worth flagging: the Peering Manager fixture keeps the six endpoints of the example, their detail paths and
`net/connections` (164 KB of 2 MB). The NetBox fixture keeps sites, prefixes and tenants (174 KB of 14.8 MB). The
Nautobot fixture is written by hand, because Nautobot publishes no OpenAPI document; its `info.x-recorded` says so.
No fixture holds a token-like value (checked with a pattern search).
Lint and format: `development/trim_openapi.py` checked with the root `ruff.toml` in the Polish phase (T028).

No new or modified tests in this chunk.
