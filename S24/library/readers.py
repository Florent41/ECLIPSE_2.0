"""Read a model submission file into one common form.

Every format gives the same result: who submitted it (provider, module type,
model name) and a list of attributes, each with the four library fields
name, unit, value and description.

Supported formats
-----------------
CSV (.csv)
    Optional ``# key: value`` comment lines first (provider, module_type,
    model_name), then a header row ``Attribute name, Unit, Value, Description``.
YAML (.yaml, .yml) and JSON (.json)
    ``provider``, ``module_type``, ``model_name`` and an ``attributes`` list of
    ``{name, unit, value, description}``.
Excel (.xlsx)
    A sheet named ``attributes`` (or the first sheet) with the same header row
    as the CSV. Optional sheet ``metadata`` with key/value rows.

Header names are matched without regard to case; ``Name`` or ``Attribute``
work as well as ``Attribute name``. Metadata given to ``read_submission``
overrides what the file says (the web form will supply it).
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

METADATA_KEYS = ("provider", "module_type", "model_name")

_HEADER_ALIASES = {
    "name": ("attribute name", "attribute", "name"),
    "unit": ("unit", "units"),
    "value": ("value",),
    "description": ("description",),
}


class SubmissionReadError(ValueError):
    """Raised when a submission file cannot be read."""


@dataclass
class RawAttribute:
    """One attribute as written by the provider, before any check."""

    name: str
    unit: str
    value: Any
    description: str
    location: str  # e.g. "row 7" or "attributes[2]", for error messages


@dataclass
class RawSubmission:
    source_file: str
    provider: str
    module_type: str
    model_name: str
    attributes: List[RawAttribute] = field(default_factory=list)


def read_submission(
    path: str | Path,
    *,
    provider: Optional[str] = None,
    module_type: Optional[str] = None,
    model_name: Optional[str] = None,
) -> RawSubmission:
    path = Path(path)
    if not path.is_file():
        raise SubmissionReadError(f"file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        metadata, attributes = _read_csv(path)
    elif suffix in (".yaml", ".yml"):
        metadata, attributes = _read_mapping(_load_yaml(path), path.name)
    elif suffix == ".json":
        metadata, attributes = _read_mapping(_load_json(path), path.name)
    elif suffix == ".xlsx":
        metadata, attributes = _read_xlsx(path)
    else:
        raise SubmissionReadError(
            f"{path.name}: unsupported format {suffix or '(none)'}; use CSV, Excel (.xlsx), JSON or YAML")

    overrides = {"provider": provider, "module_type": module_type, "model_name": model_name}
    for key, value in overrides.items():
        if value:
            metadata[key] = value
    missing = [key for key in METADATA_KEYS if not str(metadata.get(key) or "").strip()]
    if missing:
        raise SubmissionReadError(f"{path.name}: missing {', '.join(missing)}")

    return RawSubmission(
        source_file=path.name,
        provider=str(metadata["provider"]).strip(),
        module_type=str(metadata["module_type"]).strip(),
        model_name=str(metadata["model_name"]).strip(),
        attributes=attributes,
    )


# --------------------------------------------------------------------------
# Formats

def _read_csv(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    metadata: Dict[str, str] = {}
    body_lines = []
    first_body_line = None
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("#"):
            key, sep, value = line.lstrip()[1:].partition(":")
            if sep and key.strip().lower() in METADATA_KEYS:
                metadata[key.strip().lower()] = value.strip()
            continue
        if first_body_line is None and line.strip():
            first_body_line = number
        body_lines.append(line)
    if first_body_line is None:
        raise SubmissionReadError(f"{path.name}: no header row")
    rows = list(csv.reader(io.StringIO("\n".join(body_lines))))
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    attributes = _rows_to_attributes(rows, path.name, first_row_number=first_body_line)
    return metadata, attributes


def _read_xlsx(path: Path):
    try:
        from openpyxl import load_workbook
    except ImportError as error:  # pragma: no cover
        raise SubmissionReadError("reading Excel files needs the openpyxl package") from error
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        names = {name.lower(): name for name in workbook.sheetnames}
        sheet = workbook[names.get("attributes", workbook.sheetnames[0])]
        rows = [["" if cell is None else cell for cell in row] for row in sheet.iter_rows(values_only=True)]
        rows = [row for row in rows if any(str(cell).strip() for cell in row)]
        metadata: Dict[str, str] = {}
        if "metadata" in names:
            for row in workbook[names["metadata"]].iter_rows(values_only=True):
                if len(row) >= 2 and row[0] and str(row[0]).strip().lower() in METADATA_KEYS:
                    metadata[str(row[0]).strip().lower()] = "" if row[1] is None else str(row[1])
    finally:
        workbook.close()
    return metadata, _rows_to_attributes(rows, path.name, first_row_number=1)


def _load_yaml(path: Path):
    try:
        import yaml
    except ImportError as error:  # pragma: no cover
        raise SubmissionReadError("reading YAML files needs the pyyaml package") from error
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise SubmissionReadError(f"{path.name}: not valid YAML ({error})") from error


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SubmissionReadError(f"{path.name}: not valid JSON ({error})") from error


def _read_mapping(data: Any, file_name: str):
    if not isinstance(data, dict):
        raise SubmissionReadError(f"{file_name}: expected provider, module_type, model_name and attributes")
    items = data.get("attributes")
    if not isinstance(items, list):
        raise SubmissionReadError(f"{file_name}: 'attributes' must be a list")
    metadata = {key: data.get(key) for key in METADATA_KEYS if data.get(key) is not None}
    attributes = []
    for index, item in enumerate(items):
        location = f"attributes[{index}]"
        if not isinstance(item, dict):
            raise SubmissionReadError(f"{file_name}, {location}: expected name, unit, value, description")
        attributes.append(RawAttribute(
            name=_text(item.get("name")),
            unit=_text(item.get("unit")),
            value=item.get("value"),
            description=_text(item.get("description")),
            location=location,
        ))
    return metadata, attributes


# --------------------------------------------------------------------------
# Helpers

def _rows_to_attributes(rows: List[List[Any]], file_name: str, *, first_row_number: int) -> List[RawAttribute]:
    if not rows:
        raise SubmissionReadError(f"{file_name}: no header row")
    columns = _header_columns(rows[0], file_name)
    attributes = []
    for offset, row in enumerate(rows[1:], start=1):
        cells = list(row) + [""] * (len(rows[0]) - len(row))
        attributes.append(RawAttribute(
            name=_text(cells[columns["name"]]),
            unit=_text(cells[columns["unit"]]),
            value=_parse_cell(cells[columns["value"]]),
            description=_text(cells[columns["description"]]) if "description" in columns else "",
            location=f"row {first_row_number + offset}",
        ))
    return attributes


def _header_columns(header: Iterable[Any], file_name: str) -> Dict[str, int]:
    labels = [_text(cell).lower() for cell in header]
    columns = {}
    for key, aliases in _HEADER_ALIASES.items():
        for index, label in enumerate(labels):
            if label in aliases:
                columns[key] = index
                break
    missing = [key for key in ("name", "unit", "value") if key not in columns]
    if missing:
        raise SubmissionReadError(
            f"{file_name}: header row needs Attribute name, Unit, Value (and Description); missing {', '.join(missing)}")
    return columns


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _parse_cell(value: Any) -> Any:
    """Turn a text cell into a number or true/false when it is one."""
    if value is None:
        return None
    if isinstance(value, (int, float, bool)):
        return value
    text = str(value).strip()
    if text == "":
        return None
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    try:
        number = float(text)
    except ValueError:
        return text
    return int(number) if number.is_integer() and "." not in text and "e" not in lowered else number
