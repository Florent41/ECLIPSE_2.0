"""Gatekeeper: is the minimum metadata set present? (iteration 1)

Iteration 1 assumes the provider uses the library's exact attribute names. A
submission passes when:

- its module type has a library schema;
- every required ("to provide") attribute is present, with a value, in the
  library unit or in a unit that converts to it (t for kg, W for kW, % for a
  fraction...; see S24/library/units.py). A converted value is stored in the
  library unit; its provenance keeps the value and unit as submitted;
- every other attribute is known to the schema and may come from a provider:
  counters, formulas, scenario placement and physical constants are refused;
- CAD-derived values are accepted as "declared" only when no CAD file is
  supplied (otherwise the CAD pipeline computes them);
- port values (ports plan, step 2) are optional: ``<Port>.rate`` or
  ``<Port>.<property>`` for a port of the module type, where the property is one
  of the port's flow (flows.json, e.g. ``voltage`` for Power). Unit: the flow's
  rate unit or the property's unit, or one that converts to it. Value: a number
  or a range (``110..130``, ``110 to 130``, or a list ``[110, 130]`` in JSON/YAML).

Usage from the repository root:

    python -m S24.library.gatekeeper examples/submissions/lunar_mobility_lab_rover_exact.csv
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from S24.library.readers import RawSubmission, SubmissionReadError, read_submission
from S24.library.records import NO_UNIT, LibraryFormatError, Provenance, Value
from S24.library.schema import ModuleSchema, load_module_schema
from S24.library.units import convert, convertible, parse_unit

_RANGE_RE = re.compile(r"^\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s*(?:\.\.|to)\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s*$")

# Statuses whose values never come from a provider.
NOT_FROM_PROVIDER = {
    "counter": "a counter, set by the simulation",
    "computed": "computed by a SysML formula",
    "placement": "a placement, set in each scenario",
    "physical_constant": "a physical constant, common to all models",
}
_NO_UNIT_SPELLINGS = {"", NO_UNIT, "-", "–", "none", "n/a"}


@dataclass
class Issue:
    severity: str  # "error" blocks the submission; "warning" and "info" do not
    code: str
    message: str
    attribute: Optional[str] = None
    location: Optional[str] = None

    def to_dict(self):
        return {key: value for key, value in self.__dict__.items() if value is not None}


@dataclass
class GatekeeperReport:
    source_file: str
    provider: str
    module_type: str
    model_name: str
    accepted: List[Value] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)

    @property
    def errors(self) -> List[Issue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> List[Issue]:
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def passed(self) -> bool:
        return not self.errors

    def codes(self) -> List[str]:
        return [issue.code for issue in self.errors]

    def to_dict(self):
        return {
            "source_file": self.source_file,
            "provider": self.provider,
            "module_type": self.module_type,
            "model_name": self.model_name,
            "result": "passed" if self.passed else "failed",
            "accepted": [value.to_dict() for value in self.accepted],
            "issues": [issue.to_dict() for issue in self.issues],
        }


def check_submission(
    submission: RawSubmission,
    *,
    schema: Optional[ModuleSchema] = None,
    cad_file_supplied: bool = False,
    recorded_at: Optional[str] = None,
    root: Optional[Path] = None,
) -> GatekeeperReport:
    report = GatekeeperReport(
        source_file=submission.source_file,
        provider=submission.provider,
        module_type=submission.module_type,
        model_name=submission.model_name,
    )
    if schema is None:
        try:
            schema = load_module_schema(submission.module_type, root)
        except LibraryFormatError:
            report.issues.append(Issue(
                "error", "unknown_module_type",
                f"no library schema for module type {submission.module_type!r}"))
            return report

    recorded_at = recorded_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    seen = set()

    for raw in submission.attributes:
        def error(code, message):
            report.issues.append(Issue("error", code, message, raw.name or None, raw.location))

        if not raw.name:
            error("missing_name", "attribute without a name")
            continue
        if raw.name in seen:
            error("duplicate_attribute", f"{raw.name} is given more than once")
            continue
        seen.add(raw.name)

        spec = schema.attribute(raw.name)
        if spec is None and "." in raw.name:
            port_spec = schema.attribute(raw.name.rsplit(".", 1)[0])
            if port_spec is not None and port_spec.status == "port":
                value = _port_value(raw, port_spec, submission.source_file, recorded_at, report, root)
                if value is not None:
                    report.accepted.append(value)
                continue
        if spec is None:
            error("unknown_attribute",
                  f"{raw.name} is not a {schema.module_type} attribute in the library")
            continue
        if spec.status in NOT_FROM_PROVIDER:
            error("not_from_provider", f"{raw.name} is {NOT_FROM_PROVIDER[spec.status]}")
            continue
        if spec.status == "auto_cad" and cad_file_supplied:
            error("derived_from_cad", f"{raw.name} is computed from the CAD file; do not supply it")
            continue
        same_unit = _same_unit(raw.unit, spec.unit)
        if not same_unit and not convertible(raw.unit, spec.unit):
            why = ("cannot be converted" if parse_unit(raw.unit) and parse_unit(spec.unit)
                   else "no conversion known")
            error("unit_mismatch",
                  f"{raw.name} must be in {spec.unit or 'the library unit'}, got {raw.unit or 'no unit'} ({why})")
            continue
        if raw.value is None or raw.value == "":
            error("missing_value", f"{raw.name} has no value")
            continue
        if not _value_fits(raw.value, spec.unit):
            kind = "true or false" if spec.unit == "boolean" else "a number"
            error("wrong_value_type", f"{raw.name} must be {kind}, got {raw.value!r}")
            continue

        if spec.issue:
            report.issues.append(Issue("warning", "open_question", spec.issue, raw.name, raw.location))

        stored, note = raw.value, None
        if not same_unit:
            stored = convert(raw.value, raw.unit, spec.unit)
            note = f"converted from {raw.value:g} {raw.unit.strip()}"
            report.issues.append(Issue("info", "unit_converted",
                                       f"{raw.value:g} {raw.unit.strip()} stored as {stored:g} {spec.unit}",
                                       raw.name, raw.location))

        value = Value(
            name=spec.name,
            unit=spec.unit or NO_UNIT,
            value=stored,
            description=raw.description or spec.description,
            status=spec.status,
            provenance=Provenance(
                kind="declared",
                source_file=submission.source_file,
                source_field=raw.name,
                source_value=raw.value,
                source_unit=raw.unit or None,
                recorded_at=recorded_at,
                note=note,
            ),
        )
        value.validate()
        report.accepted.append(value)

    for spec in schema.required():
        if spec.name not in seen:
            report.issues.append(Issue(
                "error", "missing_required", f"{spec.name} ({spec.unit}) is required: {spec.description}",
                spec.name))

    if not report.passed:
        report.accepted = []
    return report


def _port_value(raw, port_spec, source_file: str, recorded_at: str, report: GatekeeperReport,
                root: Optional[Path]) -> Optional[Value]:
    """A port value (``ISRU_PowerPortIn.rate``, ``..voltage``) in its flow's unit, or None after an error."""
    from S24.library.compatibility import load_flows, parse_port

    def error(code, message):
        report.issues.append(Issue("error", code, message, raw.name, raw.location))

    prop = raw.name.rsplit(".", 1)[1]
    port = parse_port(port_spec.name)
    flow = load_flows(root).get(port.flow) if port else None
    if flow is None:
        error("unknown_flow", f"{port_spec.name} carries no known flow type (flows.json)")
        return None
    properties = flow.get("properties", {})
    if prop == "rate":
        unit, description = flow["rate_unit"], f"{port.flow} rate at {port_spec.name}"
    elif prop in properties:
        unit, description = properties[prop]["unit"], properties[prop].get("description", "")
    else:
        allowed = ", ".join(["rate", *properties])
        error("unknown_attribute", f"{prop!r} is not a property of a {port.flow} port (use {allowed})")
        return None
    if not convertible(raw.unit, unit):
        error("unit_mismatch", f"{raw.name} must be in {unit}, got {raw.unit or 'no unit'}")
        return None
    bounds = _value_range(raw.value)
    if bounds is None:
        error("wrong_value_type", f"{raw.name} must be a number or a range (110..130), got {raw.value!r}")
        return None
    lo, hi = bounds
    if lo > hi:
        error("wrong_value_type", f"{raw.name}: the range minimum {lo:g} is above its maximum {hi:g}")
        return None
    note = None
    if not _same_unit(raw.unit, unit):
        lo, hi = convert(lo, raw.unit, unit), convert(hi, raw.unit, unit)
        note = f"converted from {raw.value} {raw.unit.strip()}"
        report.issues.append(Issue("info", "unit_converted", f"{raw.value} {raw.unit.strip()} stored in {unit}",
                                   raw.name, raw.location))
    value = Value(
        name=raw.name, unit=unit, description=raw.description or description, status="port",
        value=lo if lo == hi else None, value_min=None if lo == hi else lo, value_max=None if lo == hi else hi,
        provenance=Provenance(kind="declared", source_file=source_file, source_field=raw.name,
                              source_value=raw.value if not isinstance(raw.value, list) else str(raw.value),
                              source_unit=raw.unit or None, recorded_at=recorded_at, note=note),
    )
    value.validate()
    return value


def _value_range(value):
    """(min, max) of a number, a "110..130" / "110 to 130" text or a two-number list; None otherwise."""
    def number(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    if number(value):
        return value, value
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(number(x) for x in value):
        return value[0], value[1]
    if isinstance(value, str):
        match = _RANGE_RE.match(value)
        if match:
            try:
                lo, hi = (float(g) for g in match.groups())
            except ValueError:
                return None
            as_int = lambda x: int(x) if x.is_integer() else x
            return as_int(lo), as_int(hi)
    return None


def check_file(path, *, cad_file_supplied: bool = False, **metadata) -> GatekeeperReport:
    return check_submission(read_submission(path, **metadata), cad_file_supplied=cad_file_supplied)


def format_report(report: GatekeeperReport) -> str:
    lines = [
        f"{report.source_file}: {'PASSED' if report.passed else 'FAILED'}",
        f"  {report.provider} · {report.model_name} · module type {report.module_type}",
    ]
    if report.passed:
        lines.append(f"  {len(report.accepted)} values accepted")
    for issue in report.issues:
        where = f" ({issue.location})" if issue.location else ""
        subject = f"{issue.attribute}: " if issue.severity in ("warning", "info") and issue.attribute else ""
        lines.append(f"  {issue.severity.upper():7} {issue.code}{where}: {subject}{issue.message}")
    return "\n".join(lines)


def _same_unit(given: str, expected: str) -> bool:
    if expected.strip().lower() in _NO_UNIT_SPELLINGS:
        return given.strip().lower() in _NO_UNIT_SPELLINGS
    return given.strip() == expected.strip()


def _value_fits(value, unit: str) -> bool:
    if unit == "boolean":
        return isinstance(value, bool)
    if unit.strip().lower() in _NO_UNIT_SPELLINGS:
        return True  # text values such as an axis name or a file name
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check model submission files against the library schemas.")
    parser.add_argument("files", nargs="+", help="CSV, Excel, JSON or YAML submission files")
    parser.add_argument("--cad", action="store_true", help="a CAD file is supplied with the submission")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    all_passed = True
    for path in args.files:
        try:
            report = check_file(path, cad_file_supplied=args.cad)
        except SubmissionReadError as error:
            print(f"{Path(path).name}: UNREADABLE\n  {error}")
            all_passed = False
            continue
        print(format_report(report))
        all_passed &= report.passed
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
