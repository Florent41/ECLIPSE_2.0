"""Find library models for a module: by module type and constraints (plan step d).

    query("RegolithRover", ["maxCapacity >= 4000", "hoursPerKm <= 2"])

returns the accepted models of that type, each with a score and the reason
for it, best first. Constraints use the library's attribute names and units;
a constraint may give a unit ("maxCapacity >= 4000 kg"), which must then be the
library unit (no conversion yet).

Ranking goes through a ``Ranker``. The default ``ConstraintRanker`` scores the
share of constraints a model meets. A semantic ranker (library search task)
can replace it behind the same interface: it receives the module type, the
constraints and the candidates, and returns them ordered with scores and
reasons.

Usage from the repository root:

    python -m S24.library.query RegolithRover "maxCapacity >= 4000"
    python -m S24.library.query RegolithRover "maxCapacity >= 4000" --all
"""

from __future__ import annotations

import argparse
import operator
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Protocol, Sequence, Union

from S24.library.records import NO_UNIT, LibraryFormatError
from S24.library.store import LibraryModel, list_models, load_model

OPERATORS = {
    ">=": (operator.ge, "≥"),
    "<=": (operator.le, "≤"),
    ">": (operator.gt, ">"),
    "<": (operator.lt, "<"),
    "==": (operator.eq, "="),
    "!=": (operator.ne, "≠"),
}
_CONSTRAINT_RE = re.compile(
    r"^\s*(?P<attribute>[A-Za-z_][\w.]*)\s*(?P<op>>=|<=|==|!=|>|<)\s*(?P<value>[^\s]+)\s*(?P<unit>.*?)\s*$"
)


@dataclass(frozen=True)
class Constraint:
    attribute: str
    op: str
    value: Union[float, str, bool]
    unit: Optional[str] = None

    def __post_init__(self):
        if self.op not in OPERATORS:
            raise LibraryFormatError(f"unknown operator {self.op!r}; use {', '.join(OPERATORS)}")

    @classmethod
    def parse(cls, text: str) -> "Constraint":
        """Read "maxCapacity >= 4000" or "maxCapacity >= 4000 kg"."""
        match = _CONSTRAINT_RE.match(text or "")
        if not match:
            raise LibraryFormatError(f"cannot read constraint {text!r}; write e.g. 'maxCapacity >= 4000'")
        raw = match.group("value")
        try:
            value: Union[float, str, bool] = float(raw)
        except ValueError:
            value = {"true": True, "false": False}.get(raw.lower(), raw.strip('"'))
        return cls(match.group("attribute"), match.group("op"), value, match.group("unit") or None)

    def __str__(self):
        unit = f" {self.unit}" if self.unit else ""
        return f"{self.attribute} {OPERATORS[self.op][1]} {_fmt(self.value)}{unit}"


@dataclass
class ConstraintResult:
    constraint: Constraint
    satisfied: bool
    reason: str


@dataclass
class Candidate:
    model: LibraryModel
    results: List[ConstraintResult] = field(default_factory=list)
    score: float = 0.0
    reasons: List[str] = field(default_factory=list)

    @property
    def ref(self) -> str:
        return self.model.ref

    @property
    def satisfied(self) -> bool:
        return all(result.satisfied for result in self.results)

    def to_dict(self):
        record = self.model.record
        return {
            "model": self.ref,
            "model_name": record.model_name,
            "provider": record.provider,
            "module_type": record.module_type,
            "score": round(self.score, 4),
            "meets_all_constraints": self.satisfied,
            "reasons": list(self.reasons),
        }


class Ranker(Protocol):
    """Orders candidates for a module. Implementations set ``score`` and ``reasons``."""

    name: str

    def rank(self, module_type: str, constraints: Sequence[Constraint],
             candidates: List[Candidate]) -> List[Candidate]:
        ...


class ConstraintRanker:
    """Score = share of constraints met; ties broken by model name, then newest version."""

    name = "constraints"

    def rank(self, module_type, constraints, candidates):
        for candidate in candidates:
            met = sum(result.satisfied for result in candidate.results)
            candidate.score = met / len(constraints) if constraints else 1.0
            candidate.reasons = [result.reason for result in candidate.results] or ["no constraint given"]
        return sorted(candidates, key=lambda c: (-c.score, c.model.record.model_name, c.ref))


def check_constraint(model: LibraryModel, constraint: Constraint) -> ConstraintResult:
    value = model.value(constraint.attribute)
    label = str(constraint)
    if value is None:
        return ConstraintResult(constraint, False, f"✗ {label}: {constraint.attribute} not given by this model")
    unit = "" if value.unit == NO_UNIT else value.unit
    if constraint.unit and constraint.unit != value.unit:
        return ConstraintResult(constraint, False,
                                f"✗ {label}: the model gives {constraint.attribute} in {value.unit or 'no unit'}")
    compare = OPERATORS[constraint.op][0]
    shown_unit = f" {unit}" if unit else ""
    try:
        if value.is_range:
            ok = compare(value.value_min, constraint.value) and compare(value.value_max, constraint.value)
            shown = f"{_fmt(value.value_min)}–{_fmt(value.value_max)}{shown_unit}"
            note = "" if ok else " (not over the whole range)"
        else:
            ok = compare(value.value, constraint.value)
            shown = f"{_fmt(value.value)}{shown_unit}"
            note = ""
    except TypeError:
        return ConstraintResult(constraint, False,
                                f"✗ {label}: cannot compare {value.value!r} with {constraint.value!r}")
    margin = ""
    if ok and not value.is_range and constraint.op in (">=", ">", "<=", "<") \
            and isinstance(value.value, (int, float)) and isinstance(constraint.value, (int, float)):
        margin = f", margin {_fmt(abs(value.value - constraint.value))}{shown_unit}"
    mark = "✓" if ok else "✗"
    return ConstraintResult(constraint, ok, f"{mark} {constraint.attribute} = {shown}{note} (needs {label}{margin})")


def query(
    module_type: str,
    constraints: Iterable[Union[Constraint, str]] = (),
    *,
    ranker: Optional[Ranker] = None,
    include_failing: bool = False,
    all_versions: bool = False,
    root: Optional[Path] = None,
) -> List[Candidate]:
    """Accepted library models of ``module_type``, ranked, best first.

    By default only the latest version of each model is considered, and models
    that miss a constraint are left out (``include_failing=True`` keeps them,
    with the reason).
    """
    parsed = [c if isinstance(c, Constraint) else Constraint.parse(c) for c in constraints]
    candidates = []
    for record in list_models(root):
        if record.module_type != module_type or record.status != "accepted":
            continue
        versions = [entry.version for entry in record.versions] if all_versions else [record.latest_version]
        for version in versions:
            model = load_model(f"{record.model_id}@{version}", root)
            candidate = Candidate(model, [check_constraint(model, c) for c in parsed])
            if include_failing or candidate.satisfied:
                candidates.append(candidate)
    return (ranker or ConstraintRanker()).rank(module_type, parsed, candidates)


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Find library models by module type and constraints.")
    parser.add_argument("module_type", help="e.g. RegolithRover")
    parser.add_argument("constraints", nargs="*", help='e.g. "maxCapacity >= 4000" "hoursPerKm <= 2"')
    parser.add_argument("--all", action="store_true", help="also list models that miss a constraint")
    parser.add_argument("--all-versions", action="store_true", help="consider every version, not only the latest")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    results = query(args.module_type, args.constraints, include_failing=args.all, all_versions=args.all_versions)
    if not results:
        print(f"No {args.module_type} model in the library meets: {', '.join(args.constraints) or '(no constraint)'}")
        return 1
    for rank, candidate in enumerate(results, start=1):
        record = candidate.model.record
        print(f"{rank}. {candidate.ref}  score {candidate.score:.0%}  {record.model_name} ({record.provider})")
        for reason in candidate.reasons:
            print(f"     {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
