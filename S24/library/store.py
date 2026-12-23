"""Store accepted submissions in the model library: additive and versioned.

A submission that passed the gatekeeper becomes a version of a library model:

    clean_database/library/modules/<model_id>/
        model.json                          model record: versions, submissions received
        versions/v1/performances.json ...   one file per category that has values
        versions/v2/...                     a full copy of the model after the next change
        submissions/<time>_<file>           copy of each stored file, as received

Nothing is overwritten. A later submission for the same model (same provider
and model name) creates the next version: the values it gives replace those of
the same name, the others are carried over from the previous version. A
submission that changes nothing creates no version; it is recorded against
the current one. A scenario refers to a model as ``<model_id>@<version>``.
Every write is appended to ``clean_database/library/log.jsonl``, and
``clean_database/library/index.json`` (every model, version and value, read by
the web page) is rewritten.

Usage from the repository root:

    python -m S24.library.store examples/submissions/lunar_mobility_lab_rover_exact.csv
    python -m S24.library.store --list
    python -m S24.library.store --index
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from S24.library.gatekeeper import GatekeeperReport, check_submission, format_report
from S24.library.layout import (
    category_path,
    library_root,
    list_model_ids,
    model_dir,
    model_record_path,
    version_dir,
)
from S24.library.readers import SubmissionReadError, read_submission
from S24.library.records import (
    CATEGORIES,
    LibraryFormatError,
    ModelRecord,
    ModelVersion,
    Submission,
    Value,
    category_document,
    format_model_ref,
    make_model_id,
    parse_model_ref,
    version_label,
)
from S24.library.schema import STATUS_CATEGORY

LOG_FILE = "log.jsonl"
INDEX_FILE = "index.json"
SUBMISSIONS_DIR = "submissions"


class StoreError(ValueError):
    """Raised when a submission cannot be stored."""


@dataclass
class LibraryModel:
    """One version of a stored model: its record and its values per category."""

    record: ModelRecord
    version: Optional[str] = None
    values: Dict[str, List[Value]] = field(default_factory=dict)

    @property
    def ref(self) -> str:
        return format_model_ref(self.record.model_id, self.version)

    def value(self, name: str) -> Optional[Value]:
        for values in self.values.values():
            for value in values:
                if value.name == name:
                    return value
        return None

    def all_values(self) -> List[Value]:
        return [value for category in CATEGORIES for value in self.values.get(category, [])]


@dataclass
class StoreResult:
    model_id: str
    created: bool
    version: str
    new_version: bool
    added: List[str] = field(default_factory=list)
    changed: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    written: List[Path] = field(default_factory=list)

    @property
    def ref(self) -> str:
        return format_model_ref(self.model_id, self.version)


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_record(model_id: str, root: Optional[Path] = None) -> ModelRecord:
    path = model_record_path(model_id, root)
    if not path.is_file():
        raise StoreError(f"no model {model_id!r} in the library")
    return ModelRecord.from_dict(_read_json(path))


def load_model(ref: str, root: Optional[Path] = None) -> LibraryModel:
    """Read a stored model: ``"<model_id>"`` for its latest version, ``"<model_id>@v2"`` for a given one."""
    model_id, version = parse_model_ref(ref)
    record = load_record(model_id, root)
    version = version or record.latest_version
    if version is None or record.version_entry(version) is None:
        known = ", ".join(entry.version for entry in record.versions) or "none"
        raise StoreError(f"model {model_id!r} has no version {version!r} (versions: {known})")
    values: Dict[str, List[Value]] = {}
    for category in CATEGORIES:
        file = category_path(model_id, category, root, version=version)
        if not file.is_file():
            continue
        document = _read_json(file)
        if (document.get("model_id"), document.get("category"), document.get("version")) != (model_id, category, version):
            raise LibraryFormatError(f"{file}: model_id, version or category does not match its folder")
        values[category] = [Value.from_dict(item) for item in document.get("values", [])]
    return LibraryModel(record, version, values)


def list_models(root: Optional[Path] = None) -> List[ModelRecord]:
    return [load_record(model_id, root) for model_id in list_model_ids(root)]


def store_submission(
    report: GatekeeperReport,
    *,
    source_path: Optional[Path] = None,
    vocabulary: str = "library",
    received_at: Optional[str] = None,
    root: Optional[Path] = None,
) -> StoreResult:
    """Add the values of a passed gatekeeper report to the library as a new model version."""
    if not report.passed:
        raise StoreError(
            f"{report.source_file} did not pass the gatekeeper ({len(report.errors)} errors); nothing stored")
    if not report.accepted:
        raise StoreError(f"{report.source_file}: no values to store")

    received_at = received_at or now_utc()
    model_id = make_model_id(report.provider, report.model_name)
    created = not model_record_path(model_id, root).is_file()

    if created:
        previous = LibraryModel(ModelRecord(
            model_id=model_id,
            module_type=report.module_type,
            model_name=report.model_name,
            provider=report.provider,
            created_at=received_at,
            updated_at=received_at,
            status="accepted",
        ))
    else:
        previous = load_model(model_id, root)
        if previous.record.module_type != report.module_type:
            raise StoreError(
                f"model {model_id!r} is a {previous.record.module_type}, "
                f"not a {report.module_type}; use another model name")

    record = previous.record
    # Carry the previous version over; a submitted value replaces the value of the same name.
    by_category: Dict[str, Dict[str, Value]] = {
        category: {value.name: value for value in values} for category, values in previous.values.items()
    }
    added, changed, unchanged = [], [], []
    for value in report.accepted:
        category = STATUS_CATEGORY.get(value.status)
        if category is None:
            raise StoreError(f"{value.name}: status {value.status!r} is not stored in a model")
        slot = by_category.setdefault(category, {})
        old = slot.get(value.name)
        if old is None:
            added.append(value.name)
        elif _same_content(old, value):
            unchanged.append(value.name)
            continue  # keep the original provenance
        else:
            changed.append(value.name)
        slot[value.name] = value

    new_version = bool(added or changed)
    version = version_label(len(record.versions) + 1) if new_version else previous.version
    result = StoreResult(model_id=model_id, created=created, version=version, new_version=new_version,
                         added=added, changed=changed, unchanged=unchanged)

    stored_name = None
    if source_path is not None:
        stamp = received_at.replace(":", "").replace("-", "")
        stored_name = f"{SUBMISSIONS_DIR}/{stamp}_{Path(source_path).name}"
    submission_file = stored_name or report.source_file

    if new_version:
        record.versions.append(ModelVersion(
            version=version,
            created_at=received_at,
            submission=submission_file,
            based_on=previous.version,
            added=added,
            changed=changed,
        ))
        record.latest_version = version
    record.updated_at = received_at
    record.submissions.append(Submission(
        file=submission_file,
        received_at=received_at,
        vocabulary=vocabulary,
        gatekeeper="passed",
        version=version,
    ))
    record.validate()

    folder = model_dir(model_id, root)
    folder.mkdir(parents=True, exist_ok=True)
    if source_path is not None:
        target = folder / stored_name
        if target.exists():
            raise StoreError(f"{target} already exists; the library never overwrites a file")
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source_path, target)
        result.written.append(target)
    if new_version:
        target_dir = version_dir(model_id, version, root)
        if target_dir.exists():
            raise StoreError(f"{target_dir} already exists; the library never overwrites a version")
        for category, slot in by_category.items():
            if not slot:
                continue
            path = category_path(model_id, category, root, version=version)
            _write_json(path, category_document(record, category, list(slot.values()), version=version))
            result.written.append(path)
    _write_json(model_record_path(model_id, root), record.to_dict())
    result.written.append(model_record_path(model_id, root))

    _append_log(root, {
        "time": received_at,
        "action": "create" if created else ("new_version" if new_version else "resubmission_unchanged"),
        "model_id": model_id,
        "version": version,
        "module_type": record.module_type,
        "file": report.source_file,
        "added": added,
        "changed": changed,
        "unchanged": unchanged,
        "warnings": [issue.to_dict() for issue in report.warnings],
    })
    write_index(root)
    return result


def store_file(
    path,
    *,
    cad_file_supplied: bool = False,
    received_at: Optional[str] = None,
    root: Optional[Path] = None,
    **metadata,
):
    """Read a file, run the gatekeeper and store it if it passes.

    Returns ``(report, result)``; ``result`` is None when the file failed.
    """
    path = Path(path)
    submission = read_submission(path, **metadata)
    received_at = received_at or now_utc()
    report = check_submission(submission, cad_file_supplied=cad_file_supplied,
                              recorded_at=received_at, root=root)
    if not report.passed:
        return report, None
    return report, store_submission(report, source_path=path, received_at=received_at, root=root)


def read_log(root: Optional[Path] = None) -> List[dict]:
    path = library_root(root) / LOG_FILE
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def migrate_unversioned(root: Optional[Path] = None) -> List[str]:
    """Move models stored before versioning (category files next to model.json) into versions/v1."""
    migrated = []
    for model_id in list_model_ids(root):
        record_path = model_record_path(model_id, root)
        data = _read_json(record_path)
        if data.get("versions"):
            continue
        folder = model_dir(model_id, root)
        data.update(latest_version="v1", versions=[])
        for submission in data.get("submissions", []):
            submission.setdefault("version", "v1")
        record = ModelRecord.from_dict({**data, "latest_version": None})
        names = []
        for category, file_name in CATEGORIES.items():
            old = folder / file_name
            if not old.is_file():
                continue
            document = _read_json(old)
            values = [Value.from_dict(item) for item in document.get("values", [])]
            names.extend(value.name for value in values)
            _write_json(category_path(model_id, category, root, version="v1"),
                        category_document(record, category, values, version="v1"))
            old.unlink()
        first = record.submissions[0].file if record.submissions else "unknown"
        record.versions = [ModelVersion("v1", record.created_at, first, added=names)]
        record.latest_version = "v1"
        record.validate()
        _write_json(record_path, record.to_dict())
        _append_log(root, {"time": now_utc(), "action": "migrate_to_versions", "model_id": model_id,
                           "version": "v1"})
        migrated.append(model_id)
    if migrated:
        write_index(root)
    return migrated


def build_index(root: Optional[Path] = None) -> dict:
    """Every accepted model with each version's values, in one document for the web page."""
    models = []
    for record in list_models(root):
        if record.status != "accepted":
            continue
        versions = []
        for entry in record.versions:
            model = load_model(format_model_ref(record.model_id, entry.version), root)
            values = {}
            for category in CATEGORIES:
                for value in model.values.get(category, []):
                    values[value.name] = {
                        "value": value.value,
                        "value_min": value.value_min,
                        "value_max": value.value_max,
                        "unit": value.unit,
                        "category": category,
                    }
            versions.append({"version": entry.version, "created_at": entry.created_at, "values": values})
        models.append({
            "model_id": record.model_id,
            "module_type": record.module_type,
            "model_name": record.model_name,
            "provider": record.provider,
            "latest_version": record.latest_version,
            "versions": versions,
        })
    models.sort(key=lambda item: (item["module_type"], item["model_name"], item["model_id"]))
    # Values each module type requires, so the page can refuse a model that lacks one.
    from S24.library.schema import list_module_types, load_module_schema
    required = {}
    for module_type in list_module_types(root):
        required[module_type] = [
            {"name": spec.name, "unit": spec.unit} for spec in load_module_schema(module_type, root).required()]
    from S24.library.compatibility import page_compatibility_data
    return {"schema_version": 1, "description": "Generated by S24/library/store.py; do not edit.",
            "required_values": required, "compatibility": page_compatibility_data(root), "models": models}


def write_index(root: Optional[Path] = None) -> Path:
    path = library_root(root) / INDEX_FILE
    _write_json(path, build_index(root))
    return path


# --------------------------------------------------------------------------

def _same_content(a: Value, b: Value) -> bool:
    return (a.value, a.value_min, a.value_max, a.unit) == (b.value, b.value_min, b.value_max, b.unit)


def _read_json(path: Path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, data) -> None:
    """Write through a temporary file so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise


def _append_log(root: Optional[Path], entry: dict) -> None:
    path = library_root(root) / LOG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Store submission files that pass the gatekeeper in the model library.")
    parser.add_argument("files", nargs="*", help="CSV, Excel, JSON or YAML submission files")
    parser.add_argument("--cad", action="store_true", help="a CAD file is supplied with the submission")
    parser.add_argument("--list", action="store_true", help="list the models in the library")
    parser.add_argument("--migrate", action="store_true", help="move models stored before versioning into versions/v1")
    parser.add_argument("--index", action="store_true", help="rewrite clean_database/library/index.json")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.index:
        print(f"index written: {write_index()}")
        return 0
    if args.migrate:
        migrated = migrate_unversioned()
        print(f"migrated to versions/v1: {', '.join(migrated) or 'nothing'}")
        return 0
    if args.list or not args.files:
        for record in list_models():
            print(f"{record.model_id}@{record.latest_version}  {record.module_type}  {record.model_name} "
                  f"({record.provider}), {len(record.versions)} version(s), "
                  f"{len(record.submissions)} submission(s), {record.status}")
        return 0

    all_stored = True
    for path in args.files:
        try:
            report, result = store_file(path, cad_file_supplied=args.cad)
        except (SubmissionReadError, StoreError) as error:
            print(f"{Path(path).name}: NOT STORED\n  {error}")
            all_stored = False
            continue
        print(format_report(report))
        if result is None:
            print("  NOT STORED")
            all_stored = False
            continue
        counts = f"{len(result.added)} added, {len(result.changed)} changed, {len(result.unchanged)} unchanged"
        if result.new_version:
            print(f"  STORED: {result.ref} ({'new model' if result.created else 'new version'}; {counts})")
        else:
            print(f"  RECORDED: nothing changed, still {result.ref} ({counts})")
    return 0 if all_stored else 1


if __name__ == "__main__":
    raise SystemExit(main())
