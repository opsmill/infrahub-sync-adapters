# Changelog of the `genericrestapi` adapter

This adapter uses [towncrier](https://towncrier.readthedocs.io/): the changes of its next release are the
fragments in the folder `changelog/` of the adapter. Each release is tagged `genericrestapi/v<version>`.

<!-- towncrier release notes start -->

## [genericrestapi - v1.1.0](https://github.com/opsmill/infrahub-sync-adapters/tree/genericrestapi/v1.1.0) - 2026-12-16

### Removed

- The adapter no longer reads `GENERICRESTAPI_*` variables from the environment when it runs outside a registered sync, and refuses the settings `url_env_vars`, `token_env_vars`, `username_env_vars` and `password_env_vars`. Declare `url`, `token`, `username` and `password` in the settings.

### Fixed

- A many-peer field that a tool answers as a list of ids, instead of a list of nested objects, is now read as a list of peer ids. Before, the read failed with `'int' object has no attribute 'get'`.
