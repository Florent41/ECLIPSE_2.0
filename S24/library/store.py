"""Store accepted submissions in the model library (step 3).

A submission that passed the gatekeeper becomes one library entry:

    clean_database/library/modules/<model_id>/
        model.json                       model record, with every submission received
        performances.json, cad_part.json ...   one file per category that has values
        submissions/<time>_<file>        copy of each stored file, as received

A later submission for the same model (same provider and model name) updates
it: values it gives replace the stored ones of the same name, the others are
kept. Every write is appended to ``clean_database/library/log.jsonl``.

Usage from the repository root:

    python -m S24.library.store examples/submissions/lunar_mobility_lab_rover_exact.csv
    python -m S24.library.store --list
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
)
from S24.library.readers import SubmissionReadError, read_submission
from S24.library.records import (
    CATEGORIES,
    LibraryFormatError,
    ModelRecord,
    Submission,
    Value,
    category_document,
    make_model_id,
)
from S24.library.schema import STATUS_CATEGORY

LOG_FILE = "log.jsonl"
SUBMISSIONS_DIR = "submissions"


class StoreError(ValueError):
    """Raised when a submission cannot be stored."""


@dataclass
class LibraryModel:
    """One stored model: its record and its values per category."""

    record: ModelRecord
    values: Dict[str, List[Value]] = field(default_factory=dict)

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
    added: List[str] = field(default_factory=list)
    changed: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    written: List[Path] = field(default_factory=list)


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_model(model_id: str, root: Optional[Path] = None) -> LibraryModel:
    """Read a stored model and its category files."""
    path = model_record_path(model_id, root)
    if not path.is_file():
        raise StoreError(f"no model {model_id!r} in the library")
    record = ModelRecord.from_dict(_read_json(path))
    values: Dict[str, List[Value]] = {}
    for category in CATEGORIES:
        file = category_path(model_id, category, root)
        if not file.is_file():
            continue
        document = _read_json(file)
        if document.get("model_id") != model_id or document.get("category") != category:
            raise LibraryFormatError(f"{file}: model_id or category does not match its folder")
        values[category] = [Value.from_dict(item) for item in document.get("values", [])]
    return LibraryModel(record, values)


def list_models(root: Optional[Path] = None) -> List[ModelRecord]:
    return [load_model(model_id, root).record for model_id in list_model_ids(root)]


def store_submission(
    report: GatekeeperReport,
    *,
    source_path: Optional[Path] = None,
    vocabulary: str = "library",
    received_at: Optional[str] = None,
    root: Optional[Path] = None,
) -> StoreResult:
    """Write the values of a passed gatekeeper report into the library."""
    if not report.passed:
        raise StoreError(
            f"{report.source_file} did not pass the gatekeeper ({len(report.errors)} errors); nothing stored")
    if not report.accepted:
        raise StoreError(f"{report.source_file}: no values to store")

    received_at = received_at or now_utc()
    model_id = make_model_id(report.provider, report.model_name)
    record_file = model_record_path(model_id, root)
    created = not record_file.is_file()

    if created:
        stored = LibraryModel(ModelRecord(
            model_id=model_id,
            module_type=report.module_type,
            model_name=report.model_name,
            provider=report.provider,
            created_at=received_at,
            updated_at=received_at,
            status="accepted",
        ))
    else:
        stored = load_model(model_id, root)
        if stored.record.module_type != report.module_type:
            raise StoreError(
                f"model {model_id!r} is a {stored.record.module_type}, "
                f"not a {report.module_type}; use another model name")

    result = StoreResult(model_id=model_id, created=created)

    # Merge: a submitted value replaces the stored value of the same name.
    by_category: Dict[str, Dict[str, Value]] = {
        category: {value.name: value for value in values} for category, values in stored.values.items()
    }
    for value in report.accepted:
        category = STATUS_CATEGORY.get(value.status)
        if category is None:
            raise StoreError(f"{value.name}: status {value.status!r} is not stored in a model")
        slot = by_category.setdefault(category, {})
        previous = slot.get(value.name)
        if previous is None:
            result.added.append(value.name)
        elif _same_content(previous, value):
            result.unchanged.append(value.name)
            continue  # keep the original provenance
        else:
            result.changed.append(value.name)
        slot[value.name] = value

    record = stored.record
    record.updated_at = received_at
    stored_name = None
    if source_path is not None:
        stored_name = f"{SUBMISSIONS_DIR}/{received_at.replace(':', '').replace('-', '')}_{Path(source_path).name}"
    record.submissions.append(Submission(
        file=stored_name or report.source_file,
        received_at=received_at,
        vocabulary=vocabulary,
        gatekeeper="passed",
    ))
    record.validate()

    folder = model_dir(model_id, root)
    folder.mkdir(parents=True, exist_ok=True)
    if source_path is not None:
        target = folder / stored_name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source_path, target)
        result.written.append(target)
    for category, slot in by_category.items():
        if not slot:
            continue
        path = category_path(model_id, category, root)
        _write_json(path, category_document(record, category, list(slot.values())))
        result.written.append(path)
    _write_json(record_file, record.to_dict())
    result.written.append(record_file)

    _append_log(root, {
        "time": received_at,
        "action": "create" if created else "update",
        "model_id": model_id,
        "module_type": record.module_type,
        "file": report.source_file,
        "added": result.added,
        "changed": result.changed,
        "unchanged": result.unchanged,
        "warnings": [issue.to_dict() for issue in report.warnings],
    })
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
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.list or not args.files:
        for record in list_models():
            print(f"{record.model_id}  {record.module_type}  {record.model_name} ({record.provider}), "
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
        verb = "created" if result.created else "updated"
        print(f"  STORED: model {result.model_id} {verb} "
              f"({len(result.added)} added, {len(result.changed)} changed, {len(result.unchanged)} unchanged)")
    return 0 if all_stored else 1


if __name__ == "__main__":
    raise SystemExit(main())
