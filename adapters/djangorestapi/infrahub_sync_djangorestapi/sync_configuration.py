"""The Sync names of a sync configuration, under their names before and after the rename in Sync 3.0.

Sync renamed `ConfigurationPackage` to `SyncConfiguration` and `parse_configuration_package` to
`parse_sync_configuration`, with no alias for the old names. This module imports the new names and falls back to the
old ones, so that the adapter and its tests run with a Sync version from before or after the rename.

Each Sync version has only one of the two pairs of names, so the type check reports the other pair as unresolved.
`pyproject.toml` turns off the rule `unresolved-import` for this module alone.
"""

from __future__ import annotations

try:
    from infrahub_sync.configuration.models import SyncConfiguration, parse_sync_configuration
except ImportError:
    from infrahub_sync.configuration.models import ConfigurationPackage as SyncConfiguration
    from infrahub_sync.configuration.models import parse_configuration_package as parse_sync_configuration

__all__ = ["SyncConfiguration", "parse_sync_configuration"]
