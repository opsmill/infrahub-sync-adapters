"""Cut a recorded OpenAPI document down to some paths and every component they refer to.

The adapter tests read recorded OpenAPI documents, which are large: 2 MB for Peering Manager and 15 MB for NetBox.
This script keeps the given paths, the components that they refer to (followed through every `$ref`), and the
document's `openapi` and `info`. It records where the document came from in `info.x-recorded`.

Run it with the standard library only, outside any project:

    python3 -I development/trim_openapi.py SOURCE.json OUTPUT.json \
        --source-url https://demo.peering-manager.net/api/schema/?format=json \
        --recorded-on 2026-12-08 \
        /api/peering/autonomous-systems/ /api/bgp/communities/
"""

# ruff: noqa: INP001 - a standalone script that runs with `python3 -I`, not a module of a package

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

_PREFIX = "#/components/schemas/"


def _references(value: Any) -> set[str]:  # noqa: ANN401 - any JSON value
    """Return the names of the components that `value` refers to directly or in a nested value."""
    found: set[str] = set()
    if isinstance(value, dict):
        reference = value.get("$ref")
        if isinstance(reference, str) and reference.startswith(_PREFIX):
            found.add(reference.removeprefix(_PREFIX))
        for item in value.values():
            found |= _references(item)
    elif isinstance(value, list):
        for item in value:
            found |= _references(item)
    return found


def trim(document: dict[str, Any], paths: list[str], *, source_url: str, recorded_on: str) -> dict[str, Any]:
    """Return the cut-down document."""
    missing = [path for path in paths if path not in document["paths"]]
    if missing:
        msg = f"the document holds no path {missing!r}"
        raise SystemExit(msg)
    kept_paths = {path: document["paths"][path] for path in paths}
    schemas = document.get("components", {}).get("schemas", {})
    pending = _references(kept_paths)
    kept: dict[str, Any] = {}
    while pending:
        name = pending.pop()
        if name in kept or name not in schemas:
            continue
        kept[name] = schemas[name]
        pending |= _references(schemas[name]) - set(kept)
    info = dict(document.get("info", {}))
    info["x-recorded"] = {
        "source": source_url,
        "recorded_on": recorded_on,
        "paths_kept": paths,
        "note": "Cut down by development/trim_openapi.py: only these paths and the components they refer to.",
    }
    components: dict[str, Any] = {"schemas": {name: kept[name] for name in sorted(kept)}}
    if "securitySchemes" in document.get("components", {}):
        components["securitySchemes"] = document["components"]["securitySchemes"]
    return {"openapi": document["openapi"], "info": info, "paths": kept_paths, "components": components}


def main() -> None:
    """Read the arguments, cut the document and write it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--recorded-on", required=True)
    arguments = parser.parse_args()
    document = json.loads(arguments.source.read_text(encoding="utf-8"))
    result = trim(document, arguments.paths, source_url=arguments.source_url, recorded_on=arguments.recorded_on)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(result, indent=1, sort_keys=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
