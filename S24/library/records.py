"""Record types of the ECLIPSE model library.

The library has four stores (see clean_database/library/README.md):

1. module types and the Requirements store,
2. one model per provider submission (``ModelRecord``),
3. one file per category of data for that model (``CATEGORIES``),
4. one record per attribute (``Value``): name, unit, value or range,
   description, status and provenance.

These classes mirror the JSON Schemas in ``schemas/library/``. They validate
with the standard library only, so the library stays usable without extra
packages.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


STATUSES = (
    "to_provide",
    "auto_cad",
    "counter",
    "computed",
    "placement",
    "physical_constant",
    "reference",
    "port",
    "requirement",
)

PROVENANCE_KINDS = ("sourced", "declared", "estimated", "computed", "inferred")

# Store 3: category name -> file name inside a model folder.
CATEGORIES = {
    "performances": "performances.json",
    "cad_part": "cad_part.json",
    "ports_flows": "ports_flows.json",
    "requirements": "requirements.json",
}

MODEL_STATUSES = ("accepted", "pending")
VOCABULARIES = ("library", "provider")
GATEKEEPER_RESULTS = ("passed", "failed")

NO_UNIT = "—"  # em dash, as in the attribute workbook

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MODEL_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class LibraryFormatError(ValueError):
    """Raised when a library record does not follow the library format."""


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise LibraryFormatError(message)


def _drop_none(data: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}


def make_model_id(provider: str, model_name: str) -> str:
    """Build a stable model identifier from provider and model names.

    >>> make_model_id("Lunar Mobility Lab", "LML Hauler R-35")
    'lunar-mobility-lab-lml-hauler-r-35'
    """
    text = f"{provider} {model_name}".lower()
    text = re.sub(r"\([^)]*\)", " ", text)  # drop notes such as "(fictional ...)"
    model_id = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    _check(bool(model_id), "provider and model name give an empty model id")
    return model_id


@dataclass
class Provenance:
    kind: str
    source_file: Optional[str] = None
    source_field: Optional[str] = None
    source_value: Any = None
    source_unit: Optional[str] = None
    recorded_at: Optional[str] = None
    note: Optional[str] = None

    def validate(self) -> None:
        _check(
            self.kind in PROVENANCE_KINDS,
            f"provenance kind {self.kind!r} is not one of {', '.join(PROVENANCE_KINDS)}",
        )

    def to_dict(self) -> Dict[str, Any]:
        return _drop_none({
            "kind": self.kind,
            "source_file": self.source_file,
            "source_field": self.source_field,
            "source_value": self.source_value,
            "source_unit": self.source_unit,
            "recorded_at": self.recorded_at,
            "note": self.note,
        })

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Provenance":
        _check(isinstance(data, dict), "provenance must be an object")
        unknown = set(data) - set(cls.__dataclass_fields__)
        _check(not unknown, f"unknown provenance fields: {sorted(unknown)}")
        provenance = cls(**data)
        provenance.validate()
        return provenance


@dataclass
class Value:
    """Store 4: one attribute of one model."""

    name: str
    unit: str
    description: str
    status: str
    provenance: Provenance
    value: Any = None
    value_min: Optional[float] = None
    value_max: Optional[float] = None
    flags: List[Dict[str, str]] = field(default_factory=list)

    @property
    def is_range(self) -> bool:
        return self.value_min is not None or self.value_max is not None

    def validate(self) -> None:
        label = f"value {self.name!r}"
        _check(isinstance(self.name, str) and bool(_NAME_RE.match(self.name)),
               f"{label}: invalid attribute name")
        _check(isinstance(self.unit, str) and bool(self.unit),
               f"{label}: unit must be a non-empty string (use {NO_UNIT!r} for no unit)")
        _check(isinstance(self.description, str), f"{label}: description must be a string")
        _check(self.status in STATUSES,
               f"{label}: status {self.status!r} is not one of {', '.join(STATUSES)}")
        _check(isinstance(self.provenance, Provenance), f"{label}: provenance is missing")
        self.provenance.validate()

        if self.is_range:
            _check(self.value is None, f"{label}: give a value or a range, not both")
            for bound in (self.value_min, self.value_max):
                _check(isinstance(bound, (int, float)) and not isinstance(bound, bool),
                       f"{label}: a range needs numeric value_min and value_max")
            _check(self.value_min <= self.value_max, f"{label}: value_min is above value_max")
        else:
            _check(self.value is not None, f"{label}: value is missing")
            _check(isinstance(self.value, (int, float, str, bool)),
                   f"{label}: value must be a number, text or true/false")

        for flag in self.flags:
            _check(isinstance(flag, dict) and set(flag) == {"code", "message"},
                   f"{label}: each flag needs exactly a code and a message")

    def to_dict(self) -> Dict[str, Any]:
        data = {
            "name": self.name,
            "unit": self.unit,
            "value": self.value,
            "value_min": self.value_min,
            "value_max": self.value_max,
            "description": self.description,
            "status": self.status,
            "provenance": self.provenance.to_dict(),
        }
        data = _drop_none(data)
        if self.flags:
            data["flags"] = [dict(flag) for flag in self.flags]
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Value":
        _check(isinstance(data, dict), "a value must be an object")
        unknown = set(data) - set(cls.__dataclass_fields__)
        _check(not unknown, f"value {data.get('name')!r}: unknown fields {sorted(unknown)}")
        for key in ("name", "unit", "description", "status", "provenance"):
            _check(key in data, f"value {data.get('name')!r}: missing {key!r}")
        fields = dict(data)
        fields["provenance"] = Provenance.from_dict(data["provenance"])
        fields["flags"] = list(data.get("flags", []))
        value = cls(**fields)
        value.validate()
        return value


@dataclass
class Submission:
    file: str
    received_at: str
    gatekeeper: str
    vocabulary: Optional[str] = None

    def validate(self) -> None:
        _check(bool(self.file), "submission file is missing")
        _check(bool(self.received_at), "submission time is missing")
        _check(self.gatekeeper in GATEKEEPER_RESULTS,
               f"gatekeeper result {self.gatekeeper!r} is not one of {', '.join(GATEKEEPER_RESULTS)}")
        _check(self.vocabulary is None or self.vocabulary in VOCABULARIES,
               f"vocabulary {self.vocabulary!r} is not one of {', '.join(VOCABULARIES)}")

    def to_dict(self) -> Dict[str, Any]:
        return _drop_none({
            "file": self.file,
            "received_at": self.received_at,
            "vocabulary": self.vocabulary,
            "gatekeeper": self.gatekeeper,
        })


@dataclass
class ModelRecord:
    """Store 2: one model from one provider (model.json)."""

    model_id: str
    module_type: str
    model_name: str
    provider: str
    created_at: str
    updated_at: str
    status: str = "accepted"
    description: Optional[str] = None
    submissions: List[Submission] = field(default_factory=list)

    def validate(self) -> None:
        _check(bool(_MODEL_ID_RE.match(self.model_id or "")),
               f"model id {self.model_id!r} must be lowercase words joined by hyphens")
        _check(bool(_IDENT_RE.match(self.module_type or "")),
               f"module type {self.module_type!r} is not a valid identifier")
        _check(bool(self.model_name), "model name is missing")
        _check(bool(self.provider), "provider is missing")
        _check(self.status in MODEL_STATUSES,
               f"model status {self.status!r} is not one of {', '.join(MODEL_STATUSES)}")
        for submission in self.submissions:
            submission.validate()

    def to_dict(self) -> Dict[str, Any]:
        return _drop_none({
            "model_id": self.model_id,
            "module_type": self.module_type,
            "model_name": self.model_name,
            "provider": self.provider,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "submissions": [submission.to_dict() for submission in self.submissions],
        })

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ModelRecord":
        _check(isinstance(data, dict), "a model record must be an object")
        unknown = set(data) - set(cls.__dataclass_fields__)
        _check(not unknown, f"model record: unknown fields {sorted(unknown)}")
        fields = dict(data)
        fields["submissions"] = [Submission(**item) for item in data.get("submissions", [])]
        record = cls(**fields)
        record.validate()
        return record


def category_document(record: ModelRecord, category: str, values: List[Value]) -> Dict[str, Any]:
    """Build the content of one category file (store 3) for a model."""
    _check(category in CATEGORIES,
           f"category {category!r} is not one of {', '.join(CATEGORIES)}")
    for value in values:
        value.validate()
    return {
        "model_id": record.model_id,
        "module_type": record.module_type,
        "category": category,
        "values": [value.to_dict() for value in values],
    }
