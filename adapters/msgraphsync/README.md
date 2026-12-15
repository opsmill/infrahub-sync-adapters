# Microsoft Graph adapter project

This project is the source of the `msgraphsync` source adapter, which reads users, groups and
group membership from Microsoft Entra ID through Microsoft Graph. The recipe for an adapter project is
[Build an adapter](https://github.com/opsmill/infrahub-sync/blob/feature/v3-develop/docs/docs/automate/build-an-adapter.mdx). The page for a user of the adapter is
[`integrations/msgraph.mdx`](https://github.com/opsmill/infrahub-sync/blob/feature/v3-develop/docs/docs/integrations/msgraph.mdx).

```bash
infrahub-sync adapters install adapters/msgraphsync --reason "Install the msgraphsync source adapter"   # from the repository root
cd adapters/msgraphsync && uv run pytest                                                                 # the unit tests
```

## How this project differs from the recipe

- **No packaged declaration.** The Sync package never had a declaration for this adapter, so
  `infrahub-sync-adapter.json` is its first declaration. Each fact is justified in
  [Declaration facts](#declaration-facts).
- **This project is the only source of the adapter.** The module `infrahub_sync/adapters/msgraphsync.py`
  left the Sync package (spec 031, T071). Until then, `infrahub_sync_msgraphsync/adapter.py` was that
  module with one addition: how a registered run selects its credentials. See
  [Credentials](#credentials). The test
  `tests/adapters_parity/test_msgraphsync_project.py` asserts the plan fingerprint, the plan rows, the
  requests and the settings that the module gave.
- **The vendor clients are in no extra of Sync.** `msgraph-sdk` and `azure-identity` are the two
  distributions that the documentation of release 2.1.0 names. The lower bounds are the versions that the
  unit tests ran with (`dev/specs/001-entraid-source-adapter/research.md`): `msgraph-sdk>=1.65,<2` and
  `azure-identity>=1.27,<2`. The adapter also imports `msgraph_core`, `kiota_abstractions`, `kiota_http`,
  `kiota_authentication_azure` and `azure.core`, which these two distributions require.
- **The file holds compiled code.** `aiohttp`, `frozenlist`, `multidict`, `propcache` and `yarl` are
  compiled, so the file states `cp313` and one platform (`linux_x86_64` or `linux_aarch64`). Build one
  file for each platform with `--platform`. The adapter does not import these five libraries when it is
  loaded.
- **The file adds to the namespace `opentelemetry`.** It carries `opentelemetry-sdk` and
  `opentelemetry-semantic-conventions`, which install `opentelemetry/sdk` and `opentelemetry/semconv`.
  Sync provides `opentelemetry-api` under the same namespace
  (`dev/specs/031-registered-adapters/research.md`, R3 and R23).
- **The logger name changes.** The module names its logger after itself, so the name is
  `infrahub_sync_msgraphsync.adapter` and no longer starts with `infrahub_sync.`.

## Credentials

The adapter takes its credentials from the settings of the source block only, in a registered run and in
direct use (`MsgraphSettings.from_settings`):

- `tenant_id` and `client_id` come from the settings of the source block.
- The client secret comes from the setting `client_secret`. In a registered run, Sync fills it from the
  stored credential that the source block names. In direct use, the configuration states it.
- The adapter reads no environment variable in its own code. It no longer reads `MSGRAPH_TENANT_ID`,
  `MSGRAPH_CLIENT_ID` or `MSGRAPH_CLIENT_SECRET`, which earlier versions read before the settings outside a
  registered run. See the limit below for the vendor library.
- `auth: default` is refused before any credential is built. It built `DefaultAzureCredential`, which reads
  the Azure credentials of the computer (an Azure CLI login, a managed identity or `AZURE_*` variables), so
  the credentials were not declared. The declaration does not allow the setting `auth`, so validation of a
  registered package refuses it first; the check in the adapter also covers direct use.
- When one of the three values is absent, the message names the missing settings, and never a value.

The other adapters of this repository also read their address and credentials from their settings only.

**Limit: `azure-identity` reads the environment.** `ClientSecretCredential` is built without an
`authority` (`build_credential`), so the library reads `AZURE_AUTHORITY_HOST`, the address of the sign-in
service that receives the client secret, and `AZURE_REGIONAL_AUTHORITY_NAME` from the environment of the
worker (`azure/identity/_internal/utils.py`, `msal_credentials.py`). The IP Fabric adapter pins such
defaults of its client. This project does not: pinning the authority would need the settings to record the
context, and would remove the only way to select another Microsoft cloud. This is an open decision.

## Declaration facts

The line numbers are those of `infrahub_sync_msgraphsync/adapter.py`.

| Fact | Value | Justification |
|---|---|---|
| `roles` | `source` | The constructor refuses any other target (line 1012). The model refuses `create`, `update` and `delete` (lines 847-857). |
| `allowed_settings` | `client_id`, `client_secret`, `collections`, `graph_url`, `max_retries`, `membership`, `page_size`, `select`, `tenant_id`, `timeout` | The names of `ALLOWED_SETTINGS` (lines 131-142) other than `auth`, each read in `from_settings` (lines 250-251, 278-279 and 326-332), and `client_secret`. `auth` is left out on purpose: see below. |
| `credential_setting_paths` | `client_secret` | The only setting that holds a secret. The settings keep it out of their text form (`repr=False`, line 205). `tenant_id` and `client_id` are identifiers that the configuration file may state today (lines 250-251), so they are not credential settings. |
| `credential_fields` | `fixed`: `client_secret` filled by the stored field `token` | A stored credential has the fields `username`, `password` and `token` (`CredentialField` in `infrahub_sync/adapter_files/declaration.py`). The adapter needs one secret, as `slurpitsync` (`api_key`) and `ipfabricsync` (`auth`) do, and both declare `token`. `by_setting` is not used: see below. |
| `incremental_extraction` | `false` | The module defines neither `cursor_tier_for` nor `list_changed_since`. Every run reads the full collections. The rule that ties the flag to these two functions is `tests/configuration/test_adapter_setting_conformance.py`; the parity test of this project applies the same rule to the project. |
| `rules` | none | The only known rule, `relative-mapping-endpoints`, is for a `mapping` that is a request path. Here `mapping` is a collection name that `resolve_collection` checks against a closed list, and the adapter sends the token to the host of `graph_url` only (`allowed_hosts`). |
| `request_error_modules` | none | Sync uses a prefix to read the HTTP status of a class named `RequestError` that holds the response as `req` (`infrahub_sync/service/failure_cause.py`). The adapter raises `MsgraphRequestError`, which has `status` and no `req` (line 158), and wraps `httpx.RequestError` (line 665). |
| `entry` | `infrahub_sync_msgraphsync.adapter:MsgraphsyncAdapter`, `:MsgraphsyncModel` | The two classes of the module. |
| `version`, `sync_versions` | `1.0.1`, `>=3.0.0a1,<4` | Equal to `pyproject.toml`. |

Facts that are a choice, and the other option:

- **`client_secret` is filled by `token`, not by `password`.** The other option is `client_id` filled by
  `username` and `client_secret` filled by `password`, which would keep the application ID with its
  secret in one stored credential. It was not chosen because the adapter treats the client ID as an
  identifier, not as a secret.
- **`fixed`, not `by_setting` on `auth`.** A `by_setting` map needs its selecting setting to be an
  allowed setting, and the messages of Sync for an unknown value name the setting `auth_method`, which
  this adapter does not have.
- **`auth` is not an allowed setting, although the code reads it (`from_settings`).** Two reasons. A block
  that names a stored credential cannot state a setting called `auth`: the package format refuses it
  for every adapter (`CREDENTIAL_SETTING_NAMES` in `infrahub_sync/configuration/models.py`). A block that
  names no credential has no client secret, and its only other use of `auth` is the value `default`,
  which the adapter refuses. So a registered package always runs with the default,
  `client_secret`, and validation refuses a package that states `auth`. The declarations of
  `genericrestapi` and `prometheus` leave out settings in the same way
  (`tests/configuration/test_adapter_setting_conformance.py`). The other option is to allow `auth`: the
  refusal of `default` would then come from the adapter when the run starts, not from validation.

## Tests

`tests/` holds copies of `tests/adapters/test_msgraphsync_adapter.py`, `test_msgraphsync_graph.py`,
`test_msgraphsync_settings.py` and `msgraphsync_fakes.py`, with the name of the package changed, and
`test_msgraphsync_registered_credentials.py`, which is new. At the repository root these tests are skipped,
because the root environment does not have `msgraph-sdk`. In this project they run.
