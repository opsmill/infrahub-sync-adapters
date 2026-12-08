# Alignment check: spec 002 against the request

## Source

- The request of the lead (inline): implement the "Adapters spec (stacked on PR #1)" section of the design, with
  decisions 1 to 3, 5, 7, 9 and 13, the goals, non-goals, anti-goals, constraints, "The contract between Sync and a
  destination adapter", "Tests" and "Order", and the rules on tests and live systems.
- The design, read from disk:
  `/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations/docs/superpowers/specs/2026-12-08-write-non-infrahub-destinations-design.md`.
- The contract of Sync spec 036 at commit `ce6da46eb`: `contracts/destination-adapter.md`, `declaration.md`,
  `failure-types.md`, `infrahub_sync/plan/peer_resolver.py`.

## Verdict

⚠️ MINOR DRIFT. Every requirement of the adapters section is in the spec. Three test points differ from the design,
each because of an instruction of the lead or a fact found in the sources, and each is recorded in the Assumptions
section. One example kind is left out, with its reason.

## Findings

| Severity | Category | PRD reference | Spec reference | Description |
|---|---|---|---|---|
| Minor | changed | Design, "Tests": "recorded responses from the live demo" | Assumptions, "Recorded answers"; FR-027 | The lead allowed only the OpenAPI document of the demo to be downloaded. The answers are built by hand from its response components. The lead's instruction governs. |
| Minor | changed | Design, "Tests": "Nautobot. Automated tests use a recorded OpenAPI document only" | Assumptions, "Nautobot document"; US4 scenario 2 | Nautobot publishes no OpenAPI document, and the lead forbade any instance. The fixture is written by hand and labelled; a recorded document waits for the lead. |
| Minor | changed | Design, Peering Manager: "`examples/infrahub_to_peering-manager` becomes a working example" | FR-023; Assumptions, "Example" | The example of Sync names endpoints that Peering Manager 1.11.1 does not have and an identifier it computes. The spec's example follows the recorded document and leaves connections out, because no writable property identifies a connection. |
| Info | added | Design decision 3 (one shared reader that NetBox and Nautobot import) | Assumptions, "Where the shared code lives"; FR-025 | NetBox and Nautobot gain a dependency on `genericrestapi`, so their locks record a `directory` source that no Sync version installs yet. This follows from decision 3 and constitution Principle III; it is not a new requirement. |
| Info | added | Design, "HTTP client with writes" | FR-002 | The `next` address is rebuilt on the configured host, and a list read stops after a bounded number of pages. A precision of "follows `next`", for token safety. |
| Info | added | Sync spec 036, "The adapter waits and retries a 429" | FR-003 | Bounds of the retry (3 times, 60 seconds). A precision. |
| None | — | Contract: `read_destination_schema(package, branch)`, token from `destination_token` | FR-012, FR-013 | Present. The private context variable is read, and the gap is reported (Assumptions). |
| None | — | Contract: `new_peer_resolver`, `apply_planned_operation`, `DestinationNodeReader`, `destination_binding` | FR-015 to FR-019 | Present. |
| None | — | Design, reader: kinds, `ATTRIBUTE_TYPE_DOMAIN`, foreign keys, read-only, identity from `identifiers` as `human_friendly_id`, request and response components | FR-005 to FR-011 | Present. |
| None | — | Design, Peering Manager declaration: roles, write operations, schema-read field | FR-021 | Present. |
| None | — | Design, NetBox and Nautobot: schema read through the shared reader, `roles: ["source"]`, no declaration field | FR-024 (removed later) | Present in the first pass; moved out of scope by the product owner (re-check below). |
| None | — | Non-goals: no delete in Peering Manager, no write to NetBox or Nautobot, no branches | FR-017 (delete refused), "Out of scope", FR-019 (no branch) | Present. |
| None | — | Design, "Tests": live quickstart against the demo, read-only NetBox run | User Story 4, FR-028 | The demo run is documentation waiting for the lead; the NetBox run left with the NetBox schema read (re-check below). |
| None | — | Design, "Order" (client and pagination, reader, base, Peering Manager, then NetBox and Nautobot) | tasks.md phases 2 to 6 | Present. |

## Re-check after the decision of the product owner (2026-12-08)

| Severity | Category | PRD reference | Spec reference | Description |
|---|---|---|---|---|
| Minor | changed | Design, NetBox and Nautobot: "Each adapter gets the schema-read method through the shared reader"; design decision 3 | Spec, "Out of scope"; FR-025 | The product owner moved the NetBox and Nautobot schema read to a follow-up, once Sync accepts a `directory` source, and put the shared code in an adapter project of its own. The decision of the product owner governs. |
| Info | added | Design goal: a repeatable plan, `verify` | FR-018, FR-018a, SC-005 | The empty-text rule and the node read with every payload key make a second plan empty and `verify` match; required by the lead from the critique. |

ALIGNMENT: MINOR_DRIFT
