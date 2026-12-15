# Webex adapter project

This project is the source of the `webex` source adapter, which reads locations, workspaces,
devices and other JSON resources from the Webex API with GET requests. The recipe for an adapter project
is [Build an adapter](https://github.com/opsmill/infrahub-sync/blob/feature/v3-develop/docs/docs/automate/build-an-adapter.mdx). The page for a user of the adapter is
[`integrations/webex.mdx`](https://github.com/opsmill/infrahub-sync/blob/feature/v3-develop/docs/docs/integrations/webex.mdx).

```bash
infrahub-sync adapters install adapters/webex --reason "Install the Webex source adapter"   # from the repository root
cd adapters/webex && uv run pytest                                                     # the unit tests
```

## How this project differs from the recipe

- **The adapter depends on the `genericrestapi` adapter of this repository.** The adapter subclasses
  `GenericrestapiAdapter` and `GenericrestapiModel` of `infrahub_sync_genericrestapi.adapter`. The project
  declares `infrahub-sync-genericrestapi` as a dependency and names its directory, `../genericrestapi`, in
  `[tool.uv.sources]`; the lock records it as a `directory` source. See "Dependencies between adapters" in
  the [README of the repository](../../README.md#dependencies-between-adapters).
- **Two modules moved.** `infrahub_sync_webex/adapter.py` came from `infrahub_sync/adapters/webex.py`,
  and `infrahub_sync_webex/client.py` came from `infrahub_sync/adapters/webex_client.py`. Both modules
  left the Sync package with task T069 of specification 031, so this project is the only source of the
  Webex adapter. The client subclasses `RestApiClient` of `infrahub_sync.adapters.rest_api_client`, and
  the adapter imports `get_value` of `infrahub_sync.adapters.utils`. Both helpers stay in the Sync package.
- **No packaged declaration.** The Sync package never had a declaration for this adapter, so
  `infrahub-sync-adapter.json` is its first declaration. Each fact is justified in
  [Declaration facts](#declaration-facts).
- **The client was not an exact copy.** `client.py` takes its credentials from the settings only, and
  reads no environment variable. See [Credentials](#credentials). Until the modules left the Sync
  package, the test `tests/adapters_parity/test_webex_project.py` compared the two copies line for line.
  It now asserts the plan fingerprint, the plan rows, the requests and the client settings that the
  modules of the Sync package gave, recorded before they were removed.
- **The logger names change.** Each module names its logger after itself, so the names are
  `infrahub_sync_webex.adapter` and `infrahub_sync_webex.client`, and no longer start with
  `infrahub_sync.`.

## Credentials

Before this project, the client read its credentials from the environment only: the settings
`token_env`, `client_id_env`, `client_secret_env` and `refresh_token_env` named the variables, and
`org_id` and each query parameter could also be an `{env: NAME}` reference. `WebexSettings` refuses an
unknown setting, so it also refused the marker that Sync adds to the settings of a registered run: a
registered run could not build the adapter.

The client of this project reads its address and its credentials from the settings only, in a registered
run and in direct use. A registered run (`is_registered_context` of `infrahub_sync.configuration.credentials`)
and direct use take the same path (`settings_token`, `client.py:67-105`). The client:

- Takes the access token from the setting `token` (`client.py:98` and `client.py:133`). In a registered
  run, Sync fills this setting from the field `token` of the stored credential that the source block
  names. In direct use, the sync configuration states the token in the source settings.
- Refuses an `auth_method` other than `token` before any request (`client.py:91-97`). The service app
  sign-in, with a client ID, a client secret and a refresh token, was removed with the environment reads
  and is not available. The declaration does not allow the setting `auth_method`, so validation of a
  registered package refuses it first; the check in the client is the second barrier.
- Reads no environment variable. It refuses the four settings that named an environment variable
  (`client.py:77-84`) and an `{env: NAME}` reference in `org_id`, `params` or `resources`
  (`client.py:85-90`). A variable that is set in the environment, `WEBEX_TOKEN` included, is ignored.
- Names the setting that has no value, and never a value, when the token is absent
  (`client.py:99-104`).
- Adds the token to the values that it removes from messages (`_credentials`, `client.py:135`).

The module `infrahub_sync/adapters/webex_client.py` of the Sync package had none of this. It left the
Sync package with T069.

## Declaration facts

The line numbers are those of `infrahub_sync_webex/client.py`, unless the cell names `adapter.py`.

| Fact | Value | Justification |
|---|---|---|
| `roles` | `source` | The constructor refuses any other target (`adapter.py:34-36`). The client sends GET requests only (lines 216-218 and 315-317). |
| `allowed_settings` | `max_retry_delay`, `org_id`, `page_size`, `params`, `resources`, `retries`, `timeout`, `token`, `url` | The fields of `WebexSettings` (lines 39-47) other than `auth_method`, and `token`, which the client takes its credential from (line 51). `auth_method` is left out on purpose: see below. |
| `credential_setting_paths` | `token` | The only setting that holds a secret (line 51). The client keeps the value out of its messages (line 135). |
| `credential_fields` | `fixed`: `token` filled by the stored field `token` | The client authenticates with one access token (line 133). `by_setting` is not used: see below. |
| `incremental_extraction` | `false` | Neither module defines `cursor_tier_for` or `list_changed_since`. Every run reads the full resources (`model_loader`, `adapter.py:163`). The parity test applies the rule of `tests/configuration/test_adapter_setting_conformance.py` to the project. |
| `rules` | `relative-mapping-endpoints` | `mapping` is a request path, as it is for `genericrestapi` and `peeringmanager`, and the request carries the credential. The rule refuses a `mapping` with a scheme, a host, a query or a fragment when the package is validated. See below for the query. |
| `request_error_modules` | none | Sync uses a prefix to read the HTTP status of a class named `RequestError` that holds the response as `req` (`infrahub_sync/service/failure_cause.py`). The client raises `WebexHTTPError`, which has `status` and no `req` (line 108). |
| `entry` | `infrahub_sync_webex.adapter:WebexAdapter`, `:WebexModel` | The two classes of `adapter.py`. |
| `version`, `sync_versions` | `1.1.0`, `>=3.0.0a1,<4` | Equal to `pyproject.toml`. |

Facts that are a choice, and the other option:

- **The client accepts `auth_method: token` only. The service app sign-in is not available.** It read
  the client ID, the client secret and the refresh token from the environment, so it was removed with the
  environment reads, in a registered run and in direct use. A service app sign-in that takes the three
  values from the settings is not decided. The specification of the adapter names the service app as the
  credential type for scheduled runs (`dev/specs/001-webex-adapter/spec.md`, User Story 3 and FR-004).
  Until it is decided, a run needs an access token that an administrator renews in the stored credential
  or in the settings. A stored credential holds `token`, or `username` and `password`, or `username` and
  `token`; every other set is refused, all three fields together included ([`integrations/credentials.mdx`](https://github.com/opsmill/infrahub-sync/blob/feature/v3-develop/docs/docs/integrations/credentials.mdx), and the allowed sets in
  `infrahub_sync/product_store/models.py`). So no stored credential can fill the three values. The options
  that were not taken for a registered run:
    - Map `client_id` to `username`, `client_secret` to `password` and `refresh_token` to `token`. The
      credential store refuses that set of fields.
    - State `client_id` as a plain setting of the source block, and fill two secrets from one stored
      credential. The only sets with two fields hold `username`, which Sync does not treat as a secret:
      it does not remove a released `username` from messages and logs (`collect_secret_values`).
    - A second consequence would also need a decision: Webex can return a new refresh token, and the
      client keeps it for the run only.
- **`fixed`, not `by_setting` on `auth_method`, and `auth_method` is not an allowed setting, although
  the code reads it (line 40).** A `by_setting` map with the one value `token` was tried: validation
  gives no finding for `auth_method: service_app` with it, so the refusal would come only when the run
  starts. With `auth_method` left out of the allowed settings, validation refuses a package that states
  it, with either value. A registered package always runs with the default, `token`. The declaration of
  `msgraphsync` leaves out its setting `auth` in the same way.
- **The four `*_env` settings are not allowed settings.** They named environment variables, which the
  client no longer reads. Validation refuses a package that states one, and the client refuses them in
  direct use too (lines 77-84).
- **The rule `relative-mapping-endpoints` refuses a query in `mapping`.** Outside a registered run the
  client accepts `mapping: /v1/example?type=desk` and merges the query with the parameters (line 322). A
  registered package states the same parameter in `resources.<kind>.params`. The other option is no rule:
  the client itself refuses a request outside the HTTPS origin of `url` (lines 156-167) and follows no
  redirect (line 228), but only when the run starts, not when the package is validated. The rule does not
  read `resources.<kind>.details`; the client checks that path when the run starts.
- **An `{env: NAME}` reference is refused, in a registered run and in direct use.** `org_id` and the query
  parameters are not credentials, but the client reads no environment variable, and the settings are its
  whole authority. The sync configuration states the value itself.

## Tests

`tests/` holds the tests that were `tests/adapters/test_webex.py` and `tests/adapters/test_webex_client.py`
of the repository root, with the names of the two modules changed, and `test_webex_registered_credentials.py`.
The tests set Webex variables in the environment and assert that the client ignores them or refuses the
reference.
The root copies were removed with the modules (T069). The
recorded Webex pages under `tests/fixtures/webex/` are not copied: the parity test
`tests/adapters_parity/test_webex_project.py` of the repository root reads them.
