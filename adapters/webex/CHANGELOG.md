# Changelog of the `webex` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `webex/v<version>`.

<!-- towncrier release notes start -->

## [webex - v1.1.1](https://github.com/opsmill/infrahub-sync-adapters/tree/webex/v1.1.1) - 2026-12-16

### Removed

- The adapter no longer reads `WEBEX_TOKEN`, `WEBEX_CLIENT_ID`, `WEBEX_CLIENT_SECRET`, `WEBEX_REFRESH_TOKEN` or any other variable from the environment when it runs outside a registered sync. It refuses the settings `token_env`, `client_id_env`, `client_secret_env` and `refresh_token_env`, an `{env: NAME}` reference in `org_id`, `params` or `resources`, and `auth_method: service_app`: the service app sign-in, which renewed the access token with a client ID, a client secret and a refresh token, is removed. Declare the access token in the setting `token`, and state the values of `org_id` and of the query parameters in the settings.

### Changed

- The Webex adapter and client modules left the Sync package, so this project is the only source of the Webex adapter. The client still imports `rest_api_client` and the adapter still imports `utils` of `infrahub_sync.adapters`, which stay in the Sync package. The tests of the two modules in the Sync repository were copies of the tests of this project and are removed.
- The Webex adapter now depends on the `genericrestapi` adapter of this repository instead of carrying a copy of its code. Installing this version needs a Sync version that accepts a dependency on another adapter of this repository.
- Webex depends on version 1.1.0 of the `genericrestapi` adapter, which reads a many-peer field given as a list of ids. The Webex adapter itself does not change.

### Housekeeping

- Depends on `genericrestapi` 1.1.0.
