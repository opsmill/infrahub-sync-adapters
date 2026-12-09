# Research: Peering Manager as a Sync destination

Sources read on 2026-12-08:

- Sync worktree `/Users/bkohler/automation/opsmill/infrahub-sync/.worktrees/write-non-infrahub-destinations`, branch
  `036-write-non-infrahub-destinations`, commit `ce6da46eb`: the design
  `docs/superpowers/specs/2026-12-08-write-non-infrahub-destinations-design.md`, `dev/specs/036-write-non-infrahub-destinations/`
  (`spec.md`, `contracts/`), `infrahub_sync/plan/peer_resolver.py`, `plan/write_surface.py`,
  `plan/destination_check.py`, `plan/models.py`, `plan/keying.py`, `plan/derive.py:508-519`,
  `runtime_schema/domain.py`, `runtime_schema/models.py`, `runtime_schema/projection.py:148-162`,
  `configuration/capabilities.py:35-41, 194-263`, `generator/__init__.py:45-75`, `service/flow.py:1474-1509`,
  `service/failure_cause.py:245-283`, `adapters/infrahub.py:469-653, 1907-1986`,
  `tests/adapter_files/destination_adapters.py`.
- The OpenAPI document of the Peering Manager demo, `https://demo.peering-manager.net/api/schema/?format=json`,
  version 1.11.1, downloaded read-only on 2026-12-08 (2 001 270 bytes).
- `contrib/openapi.json` of NetBox at tag `v4.7.6` (14 860 527 bytes).
- The URL configuration of Nautobot `v3.3.0` (`nautobot/core/api/urls.py`), NetBox `v4.7.6` (`netbox/netbox/urls.py`)
  and Peering Manager (`peering_manager/urls.py`).

## R1. Where the shared code lives

- Decision (product owner, 2026-12-08): in a new adapter project, `adapters/djangorestapi`, with its declaration
  (`roles: ["source"]`), its package `infrahub_sync_djangorestapi` and its tests. It subclasses the Generic REST
  adapter, and Peering Manager subclasses it. It depends on `genericrestapi` by a path source; Peering Manager depends
  on `djangorestapi` and `genericrestapi` by path sources.
- Earlier decision of this run, replaced: the code was first drafted as modules of `genericrestapi`, with NetBox and
  Nautobot depending on it. The critique (X1) found that NetBox and Nautobot could then no longer be installed; the
  product owner chose the new project and moved NetBox and Nautobot out of this delivery.
- Why the declaration states `source` only: Peering Manager is the only destination of this delivery, and each
  Django REST Framework tool needs its own schema address and defaults, which the subclass gives.
- Consequence: Peering Manager's lock records two `directory` sources. Sync refuses every local source in a lock
  (`adapter-source-local-path`) until spec 001 FR-008 lands, as for Peering Manager and Webex today.

## R2. The Generic REST adapter keeps Sync's client for its own reads

- Decision: `GenericrestapiAdapter._create_rest_client` keeps building Sync's `RestApiClient`. The destination base
  overrides it and builds the new client.
- Reason: the design says genericrestapi keeps importing `RestApiClient` from Sync until the move of the Infrahub
  module decides where it goes. Webex, which subclasses the Generic REST adapter, keeps its behavior.

## R3. Pagination

- Decision: a list read follows `next` until it is empty. Each next request is built from the configured scheme, host
  and port, plus the path and query of `next`. The read stops with an error after 10 000 pages, or when a `next`
  address repeats.
- Reason: the token must never go to another host, and a Peering Manager behind a TLS proxy often writes `http://` in
  `next`. Django REST Framework builds `next` from the request, so its path and query are correct.
- A page is a mapping with `results`; an answer that is a list is one page.

## R4. Retries and errors

- Decision: a 429 is retried at most 3 times. The delay is `Retry-After` in seconds, capped at 60, or 1 second when the
  header is missing or is a date. No other status is retried. A failed request raises the exception of `requests`
  (`HTTPError` after `raise_for_status`, so it carries its response; `ConnectionError`; `Timeout`). An answer that is
  not JSON raises `ValueError` with a fixed message.
- Reason: contract `destination-adapter.md` lists the exceptions that Sync classifies, and `failure-types.md` says that
  the adapter retries a 429 and Sync classifies what is left. `requests.RequestException` is an `OSError`, which
  `verify` catches (`service/flow.py:1504`). The `ValueError` of an answer that is not JSON, or of a `next` chain
  that loops, is not caught there and reaches Sync as a defect, with a fixed message (critique E3).
- The schema-read method turns every failure into `DestinationSchemaReadError`, including a `TypeError`,
  `KeyError` or `AttributeError` that a document with unexpected member types causes (critique E2).

## R5. Request and response components

- Decision: the endpoint of a mapping entry is the path of the document that ends with `/<mapping>/` and holds no
  `{`. The request component is the schema of the path's POST request body; the response component is the item
  schema of `results` in the GET answer, or the POST answer when there is no GET. Wrappers are removed in this
  order: `$ref` (local `#/components/schemas/` only), `oneOf` or `anyOf` (the first branch that is not null; an array
  branch is skipped for a request body), `allOf` with one item.
- Reason: names differ by endpoint: Peering Manager uses `WritableConnectionRequest` and also `CommunityRequest`;
  NetBox wraps the request body in `oneOf` with an array branch.

## R6. Attribute kinds

| OpenAPI property | Kind |
|---|---|
| `string` with `enum` | `Dropdown`, choices are the text values (null is left out and makes the attribute optional) |
| `string`, format `email` | `Email` |
| `string`, format `uri` | `URL` |
| `string`, format `date-time` | `DateTime` |
| `string`, format `ipv4`, `ipv6` | `IPHost` |
| other `string` (including formats `date`, `uuid`, `decimal`) | `Text` |
| `integer` (with or without `enum`) | `Number` |
| `boolean` | `Boolean` |
| `array` of a scalar | `List` |
| `number` | `Float`, outside `ATTRIBUTE_TYPE_DOMAIN` |
| object, or no type (JSON) | `JSON`, outside `ATTRIBUTE_TYPE_DOMAIN` |

- Reason: `ATTRIBUTE_TYPE_DOMAIN` (`runtime_schema/models.py:36-54`) has no decimal number and no JSON object. Sync
  refuses a mapped attribute whose kind is outside the table (`_attribute_field`), with its own message, so the reader
  does not need to refuse it. `_choices` refuses a non-text choice (`runtime_schema/domain.py`), so integer enums are
  numbers without choices.
- A dotted mapping (`status.value`) is written to its first segment. Its kind comes from the response property at the
  full path, which is the value that Sync reads back and compares, and from the request property of the first
  segment when the response does not describe the full path (critique E9).
- `optional` is true when the request component does not require the property, or when it is nullable, or when it is
  read-only. `default_value` is the request property's `default` when it is JSON text, number or boolean.

## R7. Identity

- Decision: `human_friendly_id` lists the mapping's `identifiers`: `<field>__value` for an attribute, and
  `<field>__<component>` for each component of the peer kind's human-friendly ID for a relationship (bare `<field>`
  when the peer has none). `uniqueness_constraints` is empty and no attribute is unique.
- Reason: Sync reads identity paths in the Infrahub form in several places: `plan/keying.py:152-200`,
  `plan/destination_only_peer.py:155` (`f"{identifier_field}__value"`). `get_identifiers` takes the mapping's
  `identifiers` first (`generator/__init__.py:58-66`). OpenAPI does not describe uniqueness, and a false `unique` would
  make Sync add collision rules that the tool does not enforce.

## R8. The schema-read class method

- Decision: one mixin, `OpenApiSchemaReadMixin`, gives `read_destination_schema(package, branch)`. Each adapter sets
  the schema address and its default settings as class attributes: `schema/?format=json` under `/api` for Peering
  Manager. With a stored credential the token comes from the context variable `_DESTINATION_TOKEN` of
  `infrahub_sync/configuration/capabilities.py`; not given gives the reason `credentials`, and `None` reads without a
  token; `auth_method: basic` gives the reason `credentials` before any request (critique E11, decided by the lead).
  Without a stored credential, the address and the token (or the username and password of `basic`) are resolved
  as the runtime client resolves them, with `select_runtime_credential` and the adapter's `*_env_vars` (review
  finding 2): the settings only in a registered run. `verify_ssl` may be the path of a CA bundle (review finding 6).
- Reason: contract FR-003; `_resolved_client_settings` (`capabilities.py:229-263`) shows the same rules for Infrahub.
  Sync has no public reader of the variable: reported to the lead. The read marks its settings as registered
  (`_infrahub_sync_registered_context`), because the package always comes from a registered configuration: the
  address and the credentials come from the settings only, never from the worker's environment (research R19,
  finding 2).
- Error reasons: `unconfigured` (no `url`), `credentials`, `timeout`, `unreachable` (connection failure, or a status
  other than 401 and 403), `unauthorized` (401), `forbidden` (403), `invalid` (not JSON, not OpenAPI 3).

## R9. Peer lookup

- Decision: the resolver sends a GET to the peer kind's endpoint with one query parameter for each identity component
  that is a direct value on a one-segment mapping, named by the API property. It leaves out the names that Django REST
  Framework reserves (`limit`, `offset`, `ordering`, `format`, `fields`, `exclude`, `brief`, `q`). It reads every page,
  and keeps only the records whose values equal every identity component, comparing with Sync's `comparable_value`. A
  component that refers to a peer is resolved first, and compared with the id of the record's peer. With no
  component to filter or compare, it refuses with `PeerNotFoundError` before any request.
- Reason: the document is not read at apply time, so the adapter cannot know which filters an endpoint accepts.
  Django filter backends ignore an unknown parameter and return the whole list, so the comparison decides.

## R10. Convergent write

- Decision: a create looks its node up with the resolver's lookup. One match: PATCH that node. None: POST. Several:
  `PeerAmbiguousError` naming the kind. An update sends a PATCH to `destination_id`. A delete raises
  `SkippedDeleteOperation`. After the write, the resolver remembers the node id. Ids are text everywhere; an id made
  of digits is sent as an integer.
- Reason: a resume sends the uncertain operation again (`potenda/__init__.py:1318`), so a create that succeeded
  before an interruption must not create a second node. Only the adapter calls `remember`
  (`adapters/infrahub.py:2129`).

## R11. Node reader

- Decision: `read_planned_nodes` reads an update's node with a GET on `destination_id` (404 gives no node) and a
  create's node with the lookup of R10. `DestinationNode.attributes` holds each planned attribute read at its full
  mapping path; `peers` holds each relationship as the text ids of its peers. `planned_peers` resolves each planned
  peer with a new resolver; a peer not found or ambiguous gives `None`.
- Reason: `compare_planned_operation` (`plan/destination_check.py:104-137`).

## R12. Reading a list of ids

- Decision: the reference conversion of the Generic REST adapter reads each item of a many-peer field as a peer id when
  it is not a mapping.
- Reason: Peering Manager 1.11.1 answers `communities`, `import_routing_policies` and `export_routing_policies` as
  lists of integers. The current code calls `.get` on each item and fails.

## R13. Versions

- Decision: `genericrestapi` 1.1.0, `djangorestapi` 1.0.0 (new), `peeringmanager` 1.2.0, `webex` 1.1.1 (lock only),
  each with a changelog fragment. NetBox and Nautobot keep the versions of PR #1. `sync_versions` stays
  `>=3.0.0a1,<4`.
- Reason: spec 001 research R9: Sync keeps one checksum for each adapter name and version, and the checksum covers
  the lock and the package. A higher lower bound would refuse the install on the spec 036 checkout that the lead uses,
  since no Sync release holds spec 036 yet.

## R14. Fixtures and the fake API

- Decision: `development/trim_openapi.py` cuts a document down to the given paths and every component they refer to,
  and writes the source address, version and paths into `info.x-recorded`. The Peering Manager fixture keeps the
  endpoints of the example. The reader's tests in `djangorestapi` also read the NetBox 4.7.6 document (sites, prefixes,
  tenants) and a Nautobot document written by hand. The answers of the tests come from
  `infrahub_sync_djangorestapi/testing.py`, an in-memory API that answers GET (list with pages and filters, detail,
  and fixed documents such as the OpenAPI document), POST and PATCH like Django REST Framework, and records each
  request.
- Reason: the lead allowed only the download of the demo's OpenAPI document. Nautobot publishes no document.
- Limit (critique E9, deferred): the fake applies a filter on any property that its records hold, so it cannot show a
  tool filter that leaves out the matching node.

## R15. The example

- Decision: `examples/infrahub_to_peering-manager/config.yml` maps autonomous systems, BGP communities, routing
  policies, BGP groups and internet exchanges to the 1.11.1 endpoints (`bgp/communities`, `bgp/routing-policies`),
  maps the required `slug` and `value` fields, and leaves connections out.
- Reason: in 1.11.1, `Connection.name` is read-only and no writable property identifies a connection, so a create
  could never be keyed.

## R16. Process notes

- The context-mode tool failed (database version mismatch), so outputs were bounded with shell commands.
- Hivemind failed to connect (certificate error), so no project memory was read or written.
- The `before_specify` git hook was skipped (the branch existed). The agent-context hook was skipped because
  `CLAUDE.md` is hand-written.

## R17. Findings of the critique applied after the product owner's decision

- E1: the base's `list_records` lets the `requests` exception through unchanged; a test refuses page 2 with 401.
- E3: every reader failure of the schema read becomes the reason `invalid` (also critique E2 of the in-process run).
- P1 and E10, required by the lead: research R18.
- E4: `MissingDestinationIdError` and `StaleDestinationIdError` are used; the empty-identity refusal keeps
  `PeerNotFoundError` with a next action that forbids a create.
- E7: the client no longer offers `bearer`, which only the NetBox schema read used.
- E2: two copies of one adapter package in one process is a known open gap of spec 031 T281; recorded as a limit.
- E5 (a write answer that is not JSON is a defect for Sync), E6 (a rename of the private token variable raises an
  import error), E8 (whole-list reads when a filter is missing) and E9: deferred, listed in the implementation report.

## R18. Empty text and null

- Decision: every read takes `""` as `null`: the destination load before a plan (`record_to_data` drops it), the node
  read of `verify` and the comparison of the peer lookup. A write of `null` reads the tool's OpenAPI document once for
  the adapter instance, and sends `""` for a text property that the request component does not mark nullable, `null`
  otherwise.
- Reason: Peering Manager answers an empty text as `""`, where Infrahub holds `null`. Without the rule, every such
  field would be an update in every plan and `differs` in `verify`, which breaks the design's goal of a repeatable
  plan. Django REST Framework refuses `null` for a text field that does not allow it.
- Test: after an apply, the destination loaded with Sync's runtime models diffs empty against the planned data, and
  the same test fails when the rule is turned off.

## R19. Findings of the medium review of 3e32008..4d597a2, carried into `djangorestapi`

1. Basic authentication: supported from the settings; refused with a stored credential (reason `credentials`).
2. The schema read resolves `url` and the credentials with `select_runtime_credential` and the adapter's variables,
   as a registered run does: a configuration package carries no registered-run mark (Sync sets it only on a run's
   settings, `configuration/runtime.py:145-149`), so the read sets it, and the environment is not read. Reading the
   environment there would send a stored credential's token to an address taken from the worker's environment.
3. and 4. `_planned_record`: a peer of the identity that is ambiguous gives `(None, True)`, an identity without a
   component gives `(None, False)`. A create whose identity peer is missing raises `PeerNotFoundError` from the
   relationship write before any POST.
5. Lazy imports, chosen over a higher `sync_versions` (checked: Peering Manager loads on the locked 3.0.0a6 wheel): 3.0.0a7 is published without the spec 036 contract and the
   Sync checkout still reports 3.0.0a7, so the next pre-release (3.0.0a8) can neither be locked nor installed on the
   checkout. `infrahub_sync.plan.*` and `infrahub_sync.configuration.capabilities` are imported inside the methods,
   so `djangorestapi` loads as a source on an older Sync. Peering Manager's declaration (`destination_schema_read`)
   already needs a Sync with spec 036. Raise `sync_versions` of both once that Sync release is published (tasks W5).
6. A CA bundle path in `verify_ssl` reaches the schema read.
7. An update without a destination id raises `MissingDestinationIdError` before any request.
8. A `next` address without the path prefix of a proxy gets the prefix back (the part of the base path before its
   longest tail that starts the path of `next`).

## R20. Findings of the final review (`/code-review medium 3e32008..1f04e13`)

- Fixed, important: a choice that allows the empty text but not null (`oneOf` with `BlankEnum`, no `NullEnum`) is not
  nullable, so clearing it writes `""`; the source read honours `response_key_pattern`; an identifier that holds the
  empty text keeps its value.
- Fixed, nits: basic authentication without a username or a password is refused with the reason `credentials`; a
  single-value relationship that resolves to several peers is refused before the write; a misplaced docstring of the
  fake API.
- Kept as it is, against the review's suggestion: a failed read raises the `requests` exception, not the
  `ValueError` of the Generic REST adapter, because critique E1 (required by the lead) asks for it.
- Fixed later, under the rule that no review finding is deferred (R21): when the OpenAPI document cannot be read
  during an apply, a `null` is sent as `null` and the write itself decides, so a failed fetch is never reported as a
  refused write; a peer id of 0 in a list is kept as a peer (only `None`, `""` and `{}` are blank entries), and the
  test that pinned 0 as blank now checks an empty object instead.

## R21. The nine findings of the last review, and the version range

All nine are fixed; none is deferred (rule of the product owner). Each fix has a test, and each test was seen to fail
with its fix reverted (a scripted check that reverts one fix at a time):

1. Blank-only choices: "allows blank" and "allows null" are tracked apart (`_filler`); clearing such a choice sends `""`.
2. Lookups send only the filters that the list operation declares as query parameters (read from the OpenAPI document,
   once for each adapter instance); a 400 on a filtered lookup reads the whole list; without the document, no filter
   is sent.
3. `_planned_record` catches `PeerAmbiguousError` (gives `(None, True)`) and `PeerNotFoundError` (gives `(None, False)`).
4. `record_to_data` never drops an identifier that holds `""`.
5. A `next` address without the path prefix of a proxy gets it back.
6. `response_key_pattern` is honoured by every list read; a failed read still raises the `requests` exception (E1).
7. Documented in the README and the example: the destination needs `url`, and a stored credential or `token`, in its
   settings. The environment is not resolved for the schema read, against the lead's preferred option, because a
   configuration package carries no registered-run mark: resolving the environment would send a stored credential's
   token to an address from the worker's environment, which a registered run never does (R19, finding 2).
8. `ty check` is clean in `djangorestapi` and `peeringmanager` with the locked 3.0.0a6 wheel, without `PYTHONPATH`:
   the base types the resolver with its own `PeerResolver` Protocol of the same two members, and the tests import
   the spec 036 modules at run time. `sync_versions` stays `>=3.0.0a1,<4` in `djangorestapi` and `peeringmanager`:
   no published Sync release holds the spec 036 contract (3.0.0a7 is published without it, and 3.0.0a8 does not exist
   yet), so no lower bound can name it. `djangorestapi` loads on any of these versions (lazy imports); Peering
   Manager's declaration field `destination_schema_read` is refused by any Sync without spec 036, which is the
   real gate. Raise the bound when Sync publishes spec 036 (tasks W5).
9. The misplaced docstring of `testing.py` is fixed (no test: it is text only).

The eight findings of the first review (R19) are all fixed, each with a test.

## R22. The deferred findings, fixed (rule of the product owner: none deferred)

Each fix has a test, seen to fail with its fix reverted.

- A failed download of the OpenAPI document during an apply (needed to write a `null`) raises Sync's
  `DestinationSchemaReadError` before any write, with the reason of the schema read (`unreachable`, `unauthorized`,
  `forbidden`, `timeout`, `invalid`) and no HTTP error in its cause chain, so it is never a refused write. This
  replaces the fallback of R20.
- A peer id of 0 is a peer; the test that pinned 0 as a blank entry now checks an empty object, with a note.
- E5: a POST or PATCH answer that is not JSON raises `requests.HTTPError` with the response; a GET keeps the
  `ValueError` with its fixed message.
- E6: the private names (`_DESTINATION_TOKEN`, `_NoDestinationToken`) are read in one function; an import or
  attribute error gives the reason `credentials`; a test pins that the names exist in Sync.
- E8: a kind whose lookup has no declared filter is listed once for the apply, with `limit=1000`, and the nodes that
  the apply writes join that list. When the OpenAPI document cannot be read, that is remembered for the adapter
  instance, so the lookups do not ask for it again.
- E9: `FakeDjangoRestApi.from_document` applies only the filters that the recorded document lists for each endpoint,
  and answers a choice outside the document's enums with 400. The Peering Manager apply tests run against it.

