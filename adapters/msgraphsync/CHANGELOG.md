# Changelog of the `msgraphsync` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `msgraphsync/v<version>`.

<!-- towncrier release notes start -->

## [msgraphsync - v1.0.1](https://github.com/opsmill/infrahub-sync-adapters/tree/msgraphsync/v1.0.1) - 2026-12-16

### Removed

- The adapter no longer reads `MSGRAPH_TENANT_ID`, `MSGRAPH_CLIENT_ID` or `MSGRAPH_CLIENT_SECRET` from the environment when it runs outside a registered sync, and refuses `auth: default`, which built `DefaultAzureCredential` from the Azure credentials of the computer. Declare `tenant_id`, `client_id` and `client_secret` in the settings; a registered sync fills `client_secret` from the stored credential.

### Changed

- The Microsoft Graph module left the Sync package, so this project is the only source of the Microsoft Graph adapter. The adapter still imports `utils` of `infrahub_sync.adapters`, which stays in the Sync package. The tests of the module in the Sync repository were copies of the tests of this project and are removed. The adapter and the tests no longer mark the imports of `msgraph-sdk`, `azure-identity` and the libraries that they require as optional, because this project installs them.
