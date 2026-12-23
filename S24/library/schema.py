"""Content rules per module type (clean_database/library/schema/<ModuleType>.json).

A module-type schema lists every attribute a model of that type has: its
exact name, unit, status, library category, whether a provider must supply
it, and its description. The gatekeeper reads it to decide whether a
submission holds the minimum set; the store reads it to file each value in
the right category.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from S24.library import layout
from S24.library.records import STATUSES, LibraryFormatError

# Where a value of each status is stored in a model (None: not stored per model).
STATUS_CATEGORY = {
    "to_provide": "performances",
    "auto_cad": "cad_part",
    "reference": "cad_part",
    "port": "ports_flows",
    "requirement": "requirements",
    "counter": None,
    "computed": None,
    "placement": None,
    "physical_constant": None,
}
assert set(STATUS_CATEGORY) == set(STATUSES)


@dataclass(frozen=True)
class AttributeSpec:
    name: str
    unit: str
    status: str
    category: Optional[str]
    required: bool
    description: str
    condition: Optional[str] = None
    issue: Optional[str] = None

    @property
    def stored_per_model(self) -> bool:
        return self.category is not None


@dataclass
class ModuleSchema:
    module_type: str
    title: str
    source: str
    attributes: List[AttributeSpec] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._by_name: Dict[str, AttributeSpec] = {}
        for spec in self.attributes:
            if spec.name in self._by_name:
                raise LibraryFormatError(f"{self.module_type}: attribute {spec.name!r} listed twice")
            if spec.status not in STATUS_CATEGORY:
                raise LibraryFormatError(f"{self.module_type}.{spec.name}: unknown status {spec.status!r}")
            if spec.category != STATUS_CATEGORY[spec.status]:
                raise LibraryFormatError(
                    f"{self.module_type}.{spec.name}: status {spec.status!r} belongs in "
                    f"{STATUS_CATEGORY[spec.status]!r}, not {spec.category!r}")
            if spec.required != (spec.status == "to_provide"):
                raise LibraryFormatError(
                    f"{self.module_type}.{spec.name}: only 'to_provide' attributes are required")
            self._by_name[spec.name] = spec

    def attribute(self, name: str) -> Optional[AttributeSpec]:
        return self._by_name.get(name)

    def required(self) -> List[AttributeSpec]:
        return [spec for spec in self.attributes if spec.required]

    def with_status(self, status: str) -> List[AttributeSpec]:
        return [spec for spec in self.attributes if spec.status == status]

    def status_counts(self) -> Dict[str, int]:
        counts = {status: 0 for status in STATUSES}
        for spec in self.attributes:
            counts[spec.status] += 1
        return counts

    @classmethod
    def from_dict(cls, data: dict) -> "ModuleSchema":
        try:
            specs = [AttributeSpec(**item) for item in data["attributes"]]
            return cls(module_type=data["module_type"], title=data["title"],
                       source=data["source"], attributes=specs)
        except (KeyError, TypeError) as error:
            raise LibraryFormatError(f"invalid module schema: {error}") from error


def load_module_schema(module_type: str, root: Optional[Path] = None) -> ModuleSchema:
    path = layout.module_schema_dir(root) / f"{module_type}.json"
    if not path.is_file():
        raise LibraryFormatError(f"no library schema for module type {module_type!r} ({path})")
    schema = ModuleSchema.from_dict(json.loads(path.read_text(encoding="utf-8")))
    if schema.module_type != module_type:
        raise LibraryFormatError(f"{path.name} describes {schema.module_type!r}, not {module_type!r}")
    return schema


def list_module_types(root: Optional[Path] = None) -> List[str]:
    folder = layout.module_schema_dir(root)
    return sorted(path.stem for path in folder.glob("*.json")) if folder.is_dir() else []
