"""Put a library model into an existing scenario (step 4).

The scenario JSON files take the model's values; the scenario SysML file is
not changed (user decision, Dec 23, 2026: the SysML holds no values of a
chosen system, so each run updates the JSON instead). The values are laid
over the part's SysML text in memory only, and the part is parsed again, so
the formulas of the SysML (for example ``<Type>_volume`` from the dimensions)
give the values of the model. The result goes into the part's asset, the
scenario JSON and ``graph.json``. Only that part changes; module placements,
routes and the other parts are kept. ``write_sysml=True`` (``--sysml``) also
writes the SysML file, as before.

What is laid over the part, for a model stored in the library:

- ``performances`` values: ``attribute <name> = <value>;`` in the part;
- ``<Type>_dims.*`` values: in the nested ``part <Type>_dims`` block;
- other CAD values: the part's ``AUTO CAD METADATA`` block is replaced by the
  model's values. The CAD pipeline owns that block and rewrites it when a CAD
  file is processed, so values computed from a CAD file later replace the
  declared ones, as the library rules say.

- the ``geometry`` reference, when the model was submitted with its CAD
  (S24/library/submit.py): the part's JSON then points to the model's USD and
  its metadata says so (``libraryCad``, ``cadUsdPath``, ``sourceCadPath``), so
  the 3D scene uses the model's CAD and the scenario CAD step leaves its CAD
  values alone.

A comment ``// LIBRARY MODEL: <model_id>@<version>`` and an attribute
``libraryModel = "<model_id>@<version>"`` mark the part, so the scenario names
the exact version it uses (the web page shows the latter
next to the DES settings that come from the module), and the write is
appended to the library log.

Usage from the repository root:

    python -m S24.library.scenario_writer ISRU_Mission lunar-mobility-lab-lml-hauler-r-35
    python -m S24.library.scenario_writer ISRU_Mission lunar-mobility-lab-lml-hauler-r-35@v1
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from S24.library.records import NO_UNIT, Value
from S24.library.store import LibraryModel, _append_log, _write_json, load_model, now_utc
from S24.sysml.cad_metadata_updater import AUTO_BLOCK_RE, _find_part_block, _render_block
from S24.utils.setup_paths import _find_project_root

MARKER = "// LIBRARY MODEL:"
LIBRARY_ATTRIBUTE = "libraryModel"


class ScenarioWriteError(ValueError):
    """Raised when a model cannot be written into a scenario."""


@dataclass
class Change:
    attribute: str
    old: Any
    new: Any
    unit: str

    def to_dict(self):
        return {"attribute": self.attribute, "old": self.old, "new": self.new, "unit": self.unit}


@dataclass
class WriteReport:
    scenario: str
    part: str
    model_id: str
    changes: List[Change] = field(default_factory=list)
    removed_cad: List[str] = field(default_factory=list)
    files: List[Path] = field(default_factory=list)


def scenario_paths(scenario: str, root: Optional[Path] = None) -> Dict[str, Path]:
    base = Path(root) if root is not None else _find_project_root()
    return {
        "sysml": base / "clean_database" / "sysml" / f"{scenario}.sysml",
        "json": base / "clean_database" / "json" / scenario / f"{scenario}.json",
        "assets": base / "clean_database" / "json" / scenario / "assets",
        "graph": base / "outputs" / "scenarios" / scenario / "graph.json",
    }


def write_model_to_scenario(
    scenario: str,
    model_ref: str,
    *,
    part: Optional[str] = None,
    root: Optional[Path] = None,
    library_root: Optional[Path] = None,
    write_sysml: bool = False,
    log: bool = True,
) -> WriteReport:
    """Write a stored model (``model_id`` for its latest version, or ``model_id@vN``) into a scenario part.

    ``part`` defaults to the model's module type. The scenario JSON files are written;
    the SysML file only when ``write_sysml`` is true. ``log=False`` leaves the library log alone
    (a tradespace study writes models into a throwaway copy of the scenario).
    """
    model = load_model(model_ref, library_root if library_root is not None else root)
    part = part or model.record.module_type
    paths = scenario_paths(scenario, root)
    if not paths["sysml"].is_file():
        raise ScenarioWriteError(f"no SysML file for scenario {scenario!r}: {paths['sysml']}")

    text = paths["sysml"].read_text(encoding="utf-8")
    new_text, report = apply_model_to_sysml(text, model, part)
    report.scenario = scenario
    if write_sysml:
        paths["sysml"].write_text(new_text, encoding="utf-8")
        report.files.append(paths["sysml"])

    report.files.extend(_refresh_part_json(new_text, part, paths, extra_metadata=library_cad_metadata(model)))

    if not log:
        return report
    _append_log(library_root if library_root is not None else root, {
        "time": now_utc(),
        "action": "write_to_scenario",
        "model_id": model.record.model_id,
        "version": model.version,
        "scenario": scenario,
        "part": part,
        "changes": [change.to_dict() for change in report.changes],
        "removed_cad": report.removed_cad,
        "sysml_written": write_sysml,
    })
    return report


# --------------------------------------------------------------------------
# SysML text

def apply_model_to_sysml(text: str, model: LibraryModel, part: str):
    """Return the SysML text with the model's values in ``part``, and the list of changes."""
    found = _find_part_block(text, part)
    if not found:
        raise ScenarioWriteError(f"part {part!r} not found in the SysML")
    start, end, indent = found
    block = text[start:end]
    report = WriteReport(scenario="", part=part, model_id=model.ref)
    module_type = model.record.module_type

    performance = model.values.get("performances", [])
    cad = model.values.get("cad_part", [])
    dims_prefix = f"{module_type}_dims."
    dims = [value for value in cad if value.name.startswith(dims_prefix)]
    cad_block_values = [value for value in cad if "." not in value.name and value.status == "auto_cad"]

    for value in performance:
        block, old = _set_attribute(block, value.name, _render_value(value), depth=1, indent=indent + "    ")
        report.changes.append(Change(value.name, old, value.value, value.unit))

    if dims:
        dims_part = f"{part}_dims" if part != module_type else f"{module_type}_dims"
        inner = _find_part_block(block, dims_part)
        if not inner:
            raise ScenarioWriteError(f"part {dims_part!r} not found inside {part!r}")
        d_start, d_end, d_indent = inner
        dims_block = block[d_start:d_end]
        for value in dims:
            name = value.name[len(dims_prefix):]
            dims_block, old = _set_attribute(dims_block, name, _render_value(value), depth=1,
                                             indent=d_indent + "    ")
            report.changes.append(Change(value.name, old, value.value, value.unit))
        block = block[:d_start] + dims_block + block[d_end:]

    if cad_block_values:
        existing = AUTO_BLOCK_RE.search(block)
        if existing:
            report.removed_cad = sorted(
                set(re.findall(r"attribute\s+(\w+)\s*=", existing.group(0)))
                - {value.name for value in cad_block_values})
            old_values = dict(re.findall(r"attribute\s+(\w+)\s*=\s*([^;]*);", existing.group(0)))
        else:
            old_values = {}
        for value in cad_block_values:
            report.changes.append(Change(value.name, _parse_literal(old_values.get(value.name)), value.value, value.unit))
        block = AUTO_BLOCK_RE.sub("\n", block)
        insert_at = block.rfind("\n" + indent + "}")
        attrs = {value.name: value.value for value in cad_block_values}
        block = block[:insert_at] + "\n" + _render_block(part, attrs, indent=indent) + block[insert_at:]

    geometry = model.value("geometry")
    if geometry is not None and geometry.value:
        block, _ = _set_attribute(block, "geometry", _render_value(geometry), depth=1, indent=indent + "    ")

    # Read by the web page, which names the library model next to the values it supplies.
    block, _ = _set_attribute(block, LIBRARY_ATTRIBUTE, f'"{model.ref}"', depth=1,
                              indent=indent + "    ")
    block = _set_marker(block, model, indent + "    ")
    return text[:start] + block + text[end:], report


def _render_value(value: Value) -> str:
    raw = value.value
    if isinstance(raw, bool):
        return str(raw).lower()
    if isinstance(raw, (int, float)):
        return f"{raw:.12g}" if isinstance(raw, float) else str(raw)
    escaped = str(raw).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _parse_literal(text: Optional[str]):
    if text is None:
        return None
    text = text.strip()
    if text.startswith('"') and text.endswith('"'):
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    try:
        number = float(text)
    except ValueError:
        return text  # a formula
    return int(number) if number.is_integer() and "." not in text and "e" not in text.lower() else number


def _depth_at(block: str, position: int) -> int:
    return block.count("{", 0, position) - block.count("}", 0, position)


def _set_attribute(block: str, name: str, rendered: str, *, depth: int, indent: str):
    """Replace ``attribute name = ...;`` at the given brace depth, or add it after the opening line."""
    pattern = re.compile(rf"(?m)^(?P<indent>[ \t]*)attribute\s+{re.escape(name)}\s*=\s*(?P<old>[^;]*);")
    for match in pattern.finditer(block):
        if _depth_at(block, match.start()) == depth:
            old = _parse_literal(match.group("old"))
            line = f"{match.group('indent')}attribute {name} = {rendered};"
            return block[:match.start()] + line + block[match.end():], old
    opening = block.index("{") + 1
    line = f"\n{indent}attribute {name} = {rendered};"
    return block[:opening] + line + block[opening:], None


def _set_marker(block: str, model: LibraryModel, indent: str) -> str:
    record = model.record
    line = f"{indent}{MARKER} {model.ref} ({record.model_name}, {record.provider})"
    block = re.sub(rf"(?m)^[ \t]*{re.escape(MARKER)}.*\n", "", block)
    opening = block.index("{") + 1
    return block[:opening] + "\n" + line + block[opening:]


# --------------------------------------------------------------------------
# JSON files derived from the SysML

_REFRESHED_KEYS = ("dimensions", "attributes", "metadata")


def library_cad_metadata(model: LibraryModel) -> Dict[str, Any]:
    """Metadata of a model submitted with its CAD (empty otherwise): which CAD the scene must use."""
    geometry = model.value("geometry")
    source = model.value("cadSourceFile")
    if geometry is None or not str(geometry.value or "").startswith("clean_database/library/"):
        return {}
    usd = str(geometry.value)
    metadata = {"libraryCad": model.ref, "cadUsdPath": usd, "geometryRef": usd}
    if source is not None and source.value:
        metadata["sourceCadPath"] = f"{usd.rsplit('/', 1)[0]}/{source.value}"
    return metadata


def _refresh_part_json(sysml_text: str, part: str, paths: Dict[str, Path],
                       extra_metadata: Optional[Dict[str, Any]] = None) -> List[Path]:
    """Rebuild the part's attributes from the SysML and put them in the scenario JSON files."""
    from S24.sysml.main_api import sysml_to_json_transformer

    data = sysml_to_json_transformer(verbose=0, sysml_text=sysml_text, namespace="S24_PIPELINE")
    fresh = next((item for item in data["parts"] if item.get("name") == part), None)
    if fresh is None:
        raise ScenarioWriteError(f"part {part!r} missing from the parsed SysML")
    if extra_metadata:
        fresh["metadata"] = {**(fresh.get("metadata") or {}), **extra_metadata}

    written = []
    asset_path = paths["assets"] / f"{part}.json"
    if asset_path.is_file():
        asset = json.loads(asset_path.read_text(encoding="utf-8"))
        _copy_keys(fresh, asset)
        _write_json(asset_path, asset)
        written.append(asset_path)

    for key, path in (("json", paths["json"]), ("graph", paths["graph"])):
        if not path.is_file():
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        parts = document.get("parts")
        target = None
        if isinstance(parts, list):
            target = next((item for item in parts if item.get("name") == part), None)
        elif isinstance(parts, dict):
            target = parts.get(part)
        if target is None:
            continue
        _copy_keys(fresh, target)
        _write_json(path, document)
        written.append(path)
    return written


def _copy_keys(source: Dict[str, Any], target: Dict[str, Any]) -> None:
    """Refresh ``target`` from ``source``, keeping what only the JSON holds (scenario CAD values, CAD metadata).

    The JSON's scenario CAD values win over an old AUTO CAD block of the SysML. The previous
    model's reference and library CAD are dropped: ``source`` carries the new model.
    """
    from S24.pipeline.scenario_state import carry_part_state

    fresh = copy.deepcopy({key: source[key] for key in _REFRESHED_KEYS if key in source})
    carry_part_state(fresh, target, drop_library=True, keep_transform=False, cad_from_previous=True)
    for key in _REFRESHED_KEYS:
        if key in fresh:
            target[key] = fresh[key]


def format_report(report: WriteReport) -> str:
    lines = [f"{report.scenario}: part {report.part} <- library model {report.model_id}"]
    for change in report.changes:
        unit = "" if change.unit == NO_UNIT else f" {change.unit}"
        if change.old == change.new:
            lines.append(f"  = {change.attribute}: {change.new}{unit}")
        else:
            lines.append(f"  ~ {change.attribute}: {change.old} -> {change.new}{unit}")
    if report.removed_cad:
        lines.append(f"  - CAD values of the previous model removed: {', '.join(report.removed_cad)}")
    for path in report.files:
        lines.append(f"  wrote {path}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write a library model into a scenario's JSON files.")
    parser.add_argument("scenario", help="scenario name, e.g. ISRU_Mission")
    parser.add_argument("model_refs", nargs="+", help="library models: <model_id> (latest version) or <model_id>@vN")
    parser.add_argument("--part", help="part to fill (default: the model's module type)")
    parser.add_argument("--sysml", action="store_true", help="also write the values into the scenario SysML file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for model_ref in args.model_refs:
        print(format_report(write_model_to_scenario(args.scenario, model_ref, part=args.part, write_sysml=args.sysml)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
