# Data model: Peering Manager as a Sync destination

No data is stored. These are the values that pass between Sync and the adapter.

## Destination schema snapshot (returned by `read_destination_schema`)

| Level | Key | Value |
|---|---|---|
| root | kind name (mapping entry `name`) | kind entry |
| kind entry | `human_friendly_id` | list of identity paths (research R7) |
| kind entry | `uniqueness_constraints` | `[]` |
| kind entry | `attributes` | field `name` to attribute entry |
| kind entry | `relationships` | field `name` to relationship entry |
| attribute entry | `kind` | attribute kind (research R6) |
| attribute entry | `optional`, `unique`, `read_only` | booleans; `unique` is always false |
| attribute entry | `default_value` | JSON text, number, boolean or `null` |
| attribute entry | `choices` | text values, `Dropdown` only |
| relationship entry | `peer` | the field's `reference` |
| relationship entry | `cardinality` | `one` or `many` |
| relationship entry | `optional`, `read_only` | booleans |
| relationship entry | `kind` | `Generic` |

## Mapping entry (read from the configuration)

| Field | Use |
|---|---|
| `name` | kind name of the plan and of the snapshot |
| `mapping` | API endpoint, relative to the API path |
| `identifiers` | field names that identify a node |
| `fields[].name` | member name of the plan and of the snapshot |
| `fields[].mapping` | API property path; the first segment is written, the full path is read |
| `fields[].reference` | the peer kind |

## Planned operation (read from the saved plan, Sync `PlannedOperation`)

| Field | Use |
|---|---|
| `action` | `create`, `update`; `delete` is refused |
| `kind` | the mapping entry |
| `identity` | field name to value, or to `{peer_kind, identity}` for a peer |
| `payload` | field name to value for attributes |
| `relationships` | `field`, `peer_kind`, `cardinality`, `peers` (identities) |
| `destination_id` | the node id of an update |

## Node read for `verify` (Sync `PlannedNodeRead`)

| Field | Value |
|---|---|
| `node.attributes` | planned attribute name to the value read at its full API path |
| `node.peers` | planned relationship name to the set of peer ids as text |
| `planned_peers` | relationship name to the set of ids its planned peers resolve to, or `None` |
| `ambiguous` | true when several nodes match a create's identity |
