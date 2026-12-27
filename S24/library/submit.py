"""Submit a system to the library: its attribute file and, when it exists, its CAD (step 1).

Target pipeline, step 1 (user direction, Dec 23, 2026): a provider puts their
system in the library before any scenario is built, in one submission: the
values of its SysML attributes (CSV, Excel, JSON or YAML) and its CAD file.

What happens:

1. The attribute file is read and checked by the gatekeeper. With a CAD file,
   the "Auto (CAD)" attributes must not be in the file: they are computed.
2. The CAD file (STEP, STL, OBJ or USD) is copied into the model folder,
   ``modules/<model_id>/cad/<time>/``, and converted to USD there (Z up,
   meters), with the converters of the scenario CAD step (S24/cad).
3. The "Auto (CAD)" values are computed once, for the model, from that USD, as
   the scenario CAD step does (S24/sysml/cad_metadata_updater.py): dimensions
   (oriented bounding box), volume, surface area, center of mass, scale
   factors (1: the CAD keeps its own size), source file, format and axes. The
   ``geometry`` reference points to the USD.
4. Everything is stored as one new version of the model (store.py), and the
   index is rewritten.

A result document (``--result``) tells the web page what happened.

    python -m S24.library.submit rover.csv
    python -m S24.library.submit rover.csv --cad Rover.step --up-axis Y --front-axis +X --result result.json

STEP needs pythonocc-core, STL/OBJ need trimesh, all CAD needs usd-core (pxr):
the workflow library_submit.yml installs them.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from S24.library.gatekeeper import check_submission
from S24.library.layout import library_root, model_dir
from S24.library.readers import SubmissionReadError, read_submission
from S24.library.records import NO_UNIT, Provenance, Value, make_model_id
from S24.library.schema import load_module_schema
from S24.library.store import StoreError, now_utc, store_submission

CAD_EXTENSIONS = {".step", ".stp", ".stl", ".obj", ".usd", ".usda", ".usdc", ".usdz"}
UP_AXES = ("X", "Y", "Z")
FRONT_AXES = ("+X", "-X", "+Y", "-Y")
MESH_UNITS = ("m", "cm", "mm")


class CadError(ValueError):
    """Raised when a CAD file cannot be converted or measured."""


@dataclass
class SubmitResult:
    status: str  # stored | unchanged | rejected | error
    attribute_file: str
    cad_file: str = ""
    model_ref: str = ""
    module_type: str = ""
    model_name: str = ""
    provider: str = ""
    messages: List[str] = field(default_factory=list)
    gatekeeper: Optional[dict] = None
    cad_values: Dict[str, Any] = field(default_factory=dict)
    cad_values_not_in_schema: List[str] = field(default_factory=list)
    files: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return dict(self.__dict__)


# --------------------------------------------------------------------------- CAD


def convert_cad(source: Path, folder: Path, *, base_name: str, up_axis: str = "Z",
                mesh_unit: str = "m") -> Dict[str, Any]:
    """Convert ``source`` to a USD in ``folder``; return ``{usd_path, source_metadata}``.

    A USD is used as it is. STEP, STL and OBJ are converted with the chosen up
    axis baked in (the USD is Z up), as in S24/cad/convert_workflow.py.
    """
    suffix = source.suffix.lower()
    if suffix not in CAD_EXTENSIONS:
        raise CadError(f"{source.name}: CAD format {suffix or '(none)'} is not supported "
                       f"({', '.join(sorted(CAD_EXTENSIONS))})")
    if suffix in {".usd", ".usda", ".usdc", ".usdz"}:
        return {"usd_path": source, "source_metadata": None}
    usd_path = folder / f"{base_name}.usdc"
    if suffix in {".step", ".stp"}:
        try:
            from S24.cad.step_to_usd import convert_step_to_usd
        except ImportError as error:
            raise CadError(f"STEP conversion needs pythonocc-core and usd-core: {error}") from error
        metadata = convert_step_to_usd(str(source), str(usd_path), source_up_axis=up_axis)
    else:
        try:
            from S24.cad.mesh_to_usd import convert_mesh_to_usd
        except ImportError as error:
            raise CadError(f"STL/OBJ conversion needs trimesh and usd-core: {error}") from error
        metadata = convert_mesh_to_usd(str(source), str(usd_path), source_unit=mesh_unit, source_up_axis=up_axis)
    return {"usd_path": usd_path, "source_metadata": metadata}


def measure_cad(usd_path: Path, *, source_path: Path, source_metadata: Optional[dict], up_axis: str,
                front_axis: str, repo_root: Path) -> Dict[str, Any]:
    """The "Auto (CAD)" values of a converted CAD, at its own size (scale factors 1).

    Same computation as the scenario CAD step (``_build_sysml_attributes``), with
    no target dimensions: the dimensions are the CAD's oriented bounding box.
    """
    try:
        from S24.sysml.cad_metadata_updater import _build_sysml_attributes
        from S24.usd.scene_builder import _cad_normalization
    except ImportError as error:
        raise CadError(f"measuring a CAD needs usd-core: {error}") from error

    metadata = {"cadSourceUpAxis": up_axis, "cadSourceFrontAxis": front_axis,
                "sourceCadPath": source_path.as_posix()}
    normalization = _cad_normalization(str(usd_path), repo_root=repo_root, dimensions=None, metadata=metadata)
    preview = {"source_metadata": source_metadata or {"file_name": source_path.name,
                                                      "cad_format": source_path.suffix.lstrip(".").upper()},
               "source_cad_path": source_path.as_posix()}
    attrs = _build_sysml_attributes(module_name=usd_path.stem, asset={"metadata": metadata}, preview_meta=preview,
                                    normalization=normalization, cad_path=str(usd_path))
    if not attrs:
        raise CadError(f"{source_path.name}: no geometry could be measured (empty or unreadable mesh)")
    size = normalization.get("fitted_bbox_size") or normalization.get("oriented_bbox_size") or [0, 0, 0]
    if not all(float(v) > 0 for v in size):
        raise CadError(f"{source_path.name}: the CAD has no size (bounding box {size})")
    attrs["_dims"] = {"length": round(float(size[0]), 6), "width": round(float(size[1]), 6),
                      "height": round(float(size[2]), 6), "metersPerUnit": 1, "upAxis": "Z"}
    return attrs


def cad_values(module_type: str, measured: Dict[str, Any], *, geometry: str, cad_file: str,
               recorded_at: str, root: Optional[Path] = None):
    """Library values of the measured CAD for ``module_type``: (values, names not in the schema)."""
    schema = load_module_schema(module_type, root)
    flat = {name: value for name, value in measured.items() if name != "_dims"}
    for name, value in measured.get("_dims", {}).items():
        flat[f"{module_type}_dims.{name}"] = value
    flat["geometry"] = geometry
    values, unknown = [], []
    for name, value in sorted(flat.items()):
        spec = schema.attribute(name)
        if spec is None or spec.status not in ("auto_cad", "reference"):
            unknown.append(name)
            continue
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        value = Value(
            name=spec.name,
            unit=spec.unit or NO_UNIT,
            value=float(value) if number else value,
            description=spec.description,
            status=spec.status,
            provenance=Provenance(kind="computed", source_file=cad_file, source_field=name,
                                  source_value=value, source_unit=spec.unit or None, recorded_at=recorded_at),
        )
        value.validate()
        values.append(value)
    return values, unknown


# --------------------------------------------------------------------------- submission


def submit_system(attribute_file, cad_file=None, *, up_axis: str = "Z", front_axis: str = "+X",
                  mesh_unit: str = "m", root: Optional[Path] = None, repo_root: Optional[Path] = None,
                  received_at: Optional[str] = None) -> SubmitResult:
    """Check, measure and store one system. Nothing is stored unless everything passes."""
    attribute_file = Path(attribute_file)
    cad_path = Path(cad_file) if cad_file else None
    result = SubmitResult(status="error", attribute_file=attribute_file.name, cad_file=cad_path.name if cad_path else "")
    if up_axis not in UP_AXES or front_axis not in FRONT_AXES or mesh_unit not in MESH_UNITS:
        result.messages.append(f"CAD axes or unit not supported: up {up_axis!r}, front {front_axis!r}, unit {mesh_unit!r}")
        return result
    received_at = received_at or now_utc()
    try:
        submission = read_submission(attribute_file)
    except SubmissionReadError as error:
        result.messages.append(str(error))
        return result
    result.module_type, result.model_name, result.provider = (
        submission.module_type, submission.model_name, submission.provider)

    report = check_submission(submission, cad_file_supplied=cad_path is not None, recorded_at=received_at, root=root)
    result.gatekeeper = report.to_dict()
    if not report.passed:
        result.status = "rejected"
        result.messages.extend(f"{issue.code}: {issue.message}" for issue in report.errors)
        return result

    cad_folder = None
    if cad_path is not None:
        model_id = make_model_id(submission.provider, submission.model_name)
        stamp = received_at.replace(":", "").replace("-", "")
        cad_folder = model_dir(model_id, root) / "cad" / stamp
        if cad_folder.exists():
            result.messages.append(f"{cad_folder} already exists; the library never overwrites a file")
            return result
        repo_root = Path(repo_root) if repo_root else library_root(root).parent.parent
        try:
            cad_folder.mkdir(parents=True)
            source = cad_folder / cad_path.name
            shutil.copyfile(cad_path, source)
            converted = convert_cad(source, cad_folder, base_name=submission.module_type, up_axis=up_axis,
                                    mesh_unit=mesh_unit)
            measured = measure_cad(Path(converted["usd_path"]), source_path=source,
                                   source_metadata=converted["source_metadata"], up_axis=up_axis,
                                   front_axis=front_axis, repo_root=repo_root)
            geometry = _repo_relative(Path(converted["usd_path"]), repo_root)
            values, unknown = cad_values(submission.module_type, measured, geometry=geometry,
                                         cad_file=cad_path.name, recorded_at=received_at, root=root)
        except Exception as error:  # nothing is stored when the CAD fails
            shutil.rmtree(cad_folder, ignore_errors=True)
            result.messages.append(f"CAD {cad_path.name}: {error}")
            return result
        report.accepted.extend(values)
        result.cad_values = {value.name: value.value for value in values}
        result.cad_values_not_in_schema = unknown
        result.files.extend(_repo_relative(path, repo_root) for path in sorted(cad_folder.iterdir()))

    try:
        stored = store_submission(report, source_path=attribute_file, received_at=received_at, root=root)
    except StoreError as error:
        if cad_folder is not None:
            shutil.rmtree(cad_folder, ignore_errors=True)
        result.messages.append(str(error))
        return result
    result.model_ref = stored.ref
    result.status = "stored" if stored.new_version else "unchanged"
    counts = f"{len(stored.added)} added, {len(stored.changed)} changed, {len(stored.unchanged)} unchanged"
    result.messages.append(
        f"{'Stored' if stored.new_version else 'Nothing changed, still'} {stored.ref} ({counts}).")
    result.messages.extend(f"warning: {issue.message}" for issue in report.warnings)
    result.messages.extend(f"{issue.attribute}: {issue.message}" for issue in report.issues
                           if issue.code == "unit_converted")
    return result


def _repo_relative(path: Path, repo_root: Optional[Path]) -> str:
    try:
        return Path(path).resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except (ValueError, TypeError):
        return Path(path).as_posix()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Submit a system (attribute file and optional CAD) to the library.")
    parser.add_argument("attribute_file", help="CSV, Excel, JSON or YAML file with the system's attribute values")
    parser.add_argument("--cad", help="CAD file of the system (STEP, STL, OBJ or USD)")
    parser.add_argument("--up-axis", default="Z", choices=UP_AXES, help="up axis of the CAD file (default Z)")
    parser.add_argument("--front-axis", default="+X", choices=FRONT_AXES, help="front axis of the CAD file (default +X)")
    parser.add_argument("--mesh-unit", default="m", choices=MESH_UNITS, help="length unit of an STL/OBJ file (default m)")
    parser.add_argument("--result", help="write the result document (JSON) to this path")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = submit_system(args.attribute_file, args.cad, up_axis=args.up_axis, front_axis=args.front_axis,
                           mesh_unit=args.mesh_unit)
    if args.result:
        Path(args.result).parent.mkdir(parents=True, exist_ok=True)
        Path(args.result).write_text(json.dumps(result.to_dict(), indent=2, ensure_ascii=False, default=str) + "\n",
                                     encoding="utf-8")
    print(f"{result.status.upper()}: {result.attribute_file}" + (f" + {result.cad_file}" if result.cad_file else ""))
    for message in result.messages:
        print(f"  {message}")
    for name, value in result.cad_values.items():
        print(f"  CAD {name} = {value}")
    return 0 if result.status in ("stored", "unchanged") else 1


if __name__ == "__main__":
    raise SystemExit(main())
