"""What a scenario's JSON files hold that its SysML does not.

Under the target pipeline the SysML holds no values of specific systems or
scenarios. The scenario JSON files (``clean_database/json/<scenario>/``) carry
them instead:

- top-level sections written by the web page and Run DES: ``urban_planning``,
  ``scenario_logic``…, and the rover routes Run DES adds to ``connections``;
- per part: the placement (``transform``), the chosen library model
  (``metadata.libraryModel``, its values, and ``libraryCad`` / ``cadUsdPath`` /
  ``geometryRef`` / ``sourceCadPath`` when it was submitted with a CAD), and the
  values the scenario CAD step measured (``cad*`` attributes, CAD metadata).

Run Graph rebuilds the JSON from the SysML; it uses this module so that state is
kept. ``write_model_to_scenario`` uses it so that writing a model does not drop
the scenario's CAD values.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LIBRARY_MODEL_KEY = "libraryModel"
LIBRARY_CAD_KEY = "libraryCad"
# Metadata that points at a library model's CAD (see scenario_writer.library_cad_metadata).
LIBRARY_CAD_METADATA = ("cadUsdPath", "geometryRef", "sourceCadPath")


def is_cad_attribute(name: str) -> bool:
    """Numeric values of the CAD step (``cadVolumeM3``, ``cadCenterOfMassZM``…)."""
    return name.startswith("cad")


def carry_part_state(fresh: Dict[str, Any], previous: Optional[Dict[str, Any]], *,
                     drop_library: bool = False, keep_transform: bool = True,
                     cad_from_previous: bool = False) -> List[str]:
    """Put into ``fresh`` (a part parsed from the SysML) what only ``previous`` (the same part in the JSON) holds.

    Values parsed from the SysML (with any library model overlaid) win. Kept:
    metadata keys missing from ``fresh``, ``cad*`` attributes missing from it and,
    with ``keep_transform``, the placement. With ``drop_library`` (a model is being
    written now), the previous model's reference and its CAD are not kept. With
    ``cad_from_previous`` (Run Graph), the previous CAD values also replace those
    parsed from the SysML (old AUTO CAD blocks), unless the part's library model
    brings its own CAD.
    Returns the names of what was kept.
    """
    if not previous:
        return []
    kept: List[str] = []
    old_meta = dict(previous.get("metadata") or {})
    old_attrs = previous.get("attributes") or {}
    old_cad_from_library = bool(old_meta.get(LIBRARY_CAD_KEY))
    if drop_library:
        old_meta.pop(LIBRARY_MODEL_KEY, None)
        old_meta.pop(LIBRARY_CAD_KEY, None)
        if old_cad_from_library:
            # The CAD values (cadFormat, cadSourceFile…) and paths came with the previous model.
            for key in list(old_meta):
                if key in LIBRARY_CAD_METADATA or key == "geometry" or is_cad_attribute(key):
                    old_meta.pop(key)

    metadata = fresh.get("metadata")
    if not isinstance(metadata, dict):
        metadata = fresh["metadata"] = {}
    json_owns_cad = cad_from_previous and not metadata.get(LIBRARY_CAD_KEY)
    for key, value in old_meta.items():
        if key not in metadata or (json_owns_cad and is_cad_attribute(key) and metadata[key] != value):
            metadata[key] = copy.deepcopy(value)
            kept.append(f"metadata.{key}")

    if not (drop_library and old_cad_from_library):
        attributes = fresh.get("attributes")
        if not isinstance(attributes, dict):
            attributes = fresh["attributes"] = {}
        for key, value in old_attrs.items():
            if is_cad_attribute(key) and (key not in attributes or (json_owns_cad and attributes[key] != value)):
                attributes[key] = copy.deepcopy(value)
                kept.append(f"attributes.{key}")

    if keep_transform and isinstance(previous.get("transform"), dict) and previous["transform"] != fresh.get("transform"):
        fresh["transform"] = copy.deepcopy(previous["transform"])
        kept.append("transform")
    return kept


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_previous_state(json_path: Path, assets_dir: Path) -> Tuple[Dict[str, Any], Dict[str, List[Dict[str, Any]]]]:
    """The scenario JSON as it is on disk, and for each part its previous versions (scenario JSON part, then asset)."""
    document = _read_json(Path(json_path)) or {}
    previous: Dict[str, List[Dict[str, Any]]] = {}
    for part in document.get("parts") or []:
        if isinstance(part, dict) and part.get("name"):
            previous.setdefault(part["name"], []).append(part)
    assets_dir = Path(assets_dir)
    if assets_dir.is_dir():
        for path in sorted(assets_dir.glob("*.json")):
            asset = _read_json(path)
            if asset is not None:
                previous.setdefault(asset.get("name") or path.stem, []).append(asset)
    return document, previous


def chosen_models(previous: Dict[str, List[Dict[str, Any]]]) -> Dict[str, str]:
    """``{part: model_ref}`` of the library models written into the scenario JSON."""
    models = {}
    for name, versions in previous.items():
        for version in versions:
            ref = (version.get("metadata") or {}).get(LIBRARY_MODEL_KEY)
            if ref:
                models[name] = str(ref)
                break
    return models


OPERATIONAL_ROUTE = "OperationalRoute"


def keep_operational_connections(data: Dict[str, Any], document: Dict[str, Any]) -> List[str]:
    """Keep the connections Run DES added from Urban Planning: rover routes and their paths.

    Connections of type ``OperationalRoute`` are JSON-only and are kept as they are;
    a SysML connection keeps its ``path`` when it has the same name as before.
    (Run DES also renames some ISRU connections before giving them a path; those
    paths come back at the next Run DES.)
    """
    previous = [c for c in document.get("connections") or [] if isinstance(c, dict)]
    if not previous:
        return []
    connections = data.setdefault("connections", [])
    by_name = {c.get("name"): c for c in previous}
    kept = []
    for connection in connections:
        old = by_name.get(connection.get("name"))
        if old and "path" in old and "path" not in connection:
            connection["path"] = copy.deepcopy(old["path"])
            kept.append(f"{connection['name']}.path")
    names = {c.get("name") for c in connections}
    for old in previous:
        if old.get("type") == OPERATIONAL_ROUTE and old.get("name") not in names:
            connections.append(copy.deepcopy(old))
            names.add(old.get("name"))
            kept.append(old.get("name"))
    return kept


def keep_previous_state(data: Dict[str, Any], document: Dict[str, Any],
                        previous: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Carry the JSON-only state into ``data`` (fresh parser output). Returns what was kept."""
    report: Dict[str, Any] = {"sections": [], "parts": {}, "connections": []}
    for key, value in document.items():
        if key not in data:
            data[key] = copy.deepcopy(value)
            report["sections"].append(key)
    report["connections"] = keep_operational_connections(data, document)
    for part in data.get("parts") or []:
        kept: List[str] = []
        # The scenario JSON part comes first: Urban Planning writes the placement there only.
        for index, version in enumerate(previous.get(part.get("name"), [])):
            carried = carry_part_state(part, version, keep_transform=index == 0, cad_from_previous=True)
            kept += [item for item in carried if item not in kept]
        if kept:
            report["parts"][part["name"]] = kept
    return report
