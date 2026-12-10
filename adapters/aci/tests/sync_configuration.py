"""The Sync names of a sync configuration, under their names before and after the rename in Sync 3.0.

Sync renamed `ConfigurationPackage` to `SyncConfiguration` and `parse_configuration_package` to
`parse_sync_configuration`, with no alias for the old names. The tests take each name from the Sync version that runs
them, so that they run with a Sync version from before or after the rename. The names are looked up in the members of
the module, because each Sync version has only one of the two names and the type check would report an import of the
other as unresolved.
"""

from __future__ import annotations

from typing import Any

from infrahub_sync.configuration import models

_MEMBERS: dict[str, Any] = vars(models)

SyncConfiguration: Any = _MEMBERS.get("SyncConfiguration") or _MEMBERS["ConfigurationPackage"]
parse_sync_configuration: Any = _MEMBERS.get("parse_sync_configuration") or _MEMBERS["parse_configuration_package"]
