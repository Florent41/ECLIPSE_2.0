"""Read the requirement packages of a SysML file and check the static ones.

The SysML holds requirements on module *types* (target pipeline, point 1).
This module reads every package whose name contains "Requirement" (the
model parser skips them, S24/sysml/parser.py) and sorts each requirement:

static     a constraint "<type>.<attribute> <op> <number>" on a value a
           library model gives (schema status to_provide or auto_cad):
           checked against the chosen model at step 3, before Run DES.
result     the same form on a simulation counter (schema status counter or
           computed): checked on the DES outputs after Run DES (check_results),
           on the fleet total of the type (user decision, Dec 25), through the
           mapping clean_database/library/requirements/result_outputs.json.
unchecked  anything else, with the reason: no constraint, a constraint on
           the whole architecture, a variable with no subject, a form other
           than "path operator number", an attribute the type does not have.

A static requirement a model breaks is flagged, not blocked (decision 4 of
docs/TARGET_PIPELINE_STATUS.md, recommended option).

    python -X utf8 -m S24.sysml.requirements ISRU_Mission          # list
    python -X utf8 -m S24.sysml.requirements ISRU_Mission --write  # clean_database/json/<scenario>/requirements.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

STATIC_STATUSES = {"to_provide", "auto_cad"}
RESULT_STATUSES = {"counter", "computed"}
OPERATORS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}
REQUIREMENTS_FILE = "requirements.json"
RESULT_OUTPUTS_FILE = Path("clean_database/library/requirements/result_outputs.json")

_HEADER_RE = re.compile(r"requirement\s*(?:<(?P<id>[^>]+)>)?\s*(?:'(?P<qname>[^']*)'|(?P<name>\w+))?\s*$")
_PACKAGE_RE = re.compile(r"package\s+(?:'(?P<qname>[^']*)'|(?P<name>\w+))\s*$")
_SUBJECT_RE = re.compile(r"\bsubject\s+(?P<var>\w+)\s*:>\s*(?P<path>[\w.:]+)")
_DOC_RE = re.compile(r"\bdoc\s*/\*(?P<doc>.*?)\*/", re.S)
_CONSTRAINT_RE = re.compile(
    r"^(?P<path>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*(?P<op>>=|<=|==|!=|>|<)\s*"
    r"(?P<value>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)$")


@dataclass
class Requirement:
    id: str
    name: str
    package: str
    parent: str = ""
    doc: str = ""
    constraint: str = ""
    module_type: str = ""
    attribute: str = ""
    operator: str = ""
    value: Optional[float] = None
    unit: str = ""
    kind: str = "unchecked"  # static | result | unchecked
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StaticCheck:
    requirement: str
    name: str
    module_type: str
    attribute: str
    operator: str
    required: float
    unit: str
    status: str  # met | not_met | no_value | no_model
    value: Optional[float] = None
    model: str = ""
    message: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ResultCheck:
    """Verdict of a result requirement on the DES outputs (fleet total of the type)."""
    requirement: str
    name: str
    module_type: str
    attribute: str
    operator: str
    required: float
    unit: str
    status: str  # met | not_met | no_output | unit_mismatch
    value: Optional[float] = None
    output: str = ""
    note: str = ""
    message: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- scanning


def _blocks(text: str) -> Iterator[Tuple[str, str, int, int]]:
    """Top-level ``header { body }`` blocks of ``text``: (header, body, start, end).

    The header is the text since the previous statement end (``;``, ``{`` or ``}``)
    at the same depth. Braces inside comments and quoted names are ignored.
    """
    depth, i, n = 0, 0, len(text)
    statement_start, open_at, header = 0, -1, ""
    while i < n:
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
            continue
        char = text[i]
        if char in "'\"":
            end = text.find(char, i + 1)
            i = n if end < 0 else end + 1
            continue
        if char == "{":
            if depth == 0:
                header, open_at = text[statement_start:i], i
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and open_at >= 0:
                yield header, text[open_at + 1:i], statement_start, i + 1
                statement_start, open_at = i + 1, -1
        elif char == ";" and depth == 0:
            statement_start = i + 1
        i += 1


def _without_comments_and_blocks(text: str) -> str:
    """Statements of ``text`` at its own level: nested blocks and comments removed."""
    pieces, last = [], 0
    for _, _, start, end in _blocks(text):
        pieces.append(text[last:start])
        pieces.append(" ")
        last = end
    pieces.append(text[last:])
    flat = "".join(pieces)
    flat = re.sub(r"/\*.*?\*/", " ", flat, flags=re.S)
    return re.sub(r"//[^\n]*", " ", flat)


def _clean_header(header: str) -> str:
    header = re.sub(r"/\*.*?\*/", " ", header, flags=re.S)
    header = re.sub(r"//[^\n]*", " ", header)
    return " ".join(header.split())


def _own_doc(body: str) -> str:
    pieces, last = [], 0
    for _, _, start, end in _blocks(body):
        pieces.append(body[last:start])
        last = end
    pieces.append(body[last:])
    match = _DOC_RE.search("".join(pieces))
    return " ".join(match.group("doc").split()) if match else ""


# --------------------------------------------------------------------------- parsing


def parse_requirements(sysml_text: str) -> List[Requirement]:
    """Every requirement of the packages whose name contains "Requirement", unsorted."""
    found: List[Requirement] = []
    for header, body, _, _ in _blocks(sysml_text):
        match = _PACKAGE_RE.search(_clean_header(header))
        if not match:
            continue
        package = match.group("qname") or match.group("name")
        if "requirement" not in package.lower():
            continue
        _read_requirements(body, package, "", {}, found)
    return found


def _read_requirements(text: str, package: str, parent: str, subjects: Dict[str, List[str]],
                       found: List[Requirement]) -> None:
    for header, body, _, _ in _blocks(text):
        clean = _clean_header(header)
        match = _HEADER_RE.search(clean)
        if not match or not re.search(r"(^|\s)requirement\s", clean + " "):
            continue
        if re.search(r"\b(satisfy|verify|view|def)\b", clean):
            continue
        req_id = match.group("id") or match.group("qname") or match.group("name") or ""
        name = match.group("qname") or match.group("name") or req_id
        own = _without_comments_and_blocks(body)
        scope = dict(subjects)
        for subject in _SUBJECT_RE.finditer(own):
            scope[subject.group("var")] = _path_segments(subject.group("path"))
        constraints = [" ".join(inner.split()) for head, inner, _, _ in _blocks(body)
                       if re.search(r"\brequire\s+constraint\b", _clean_header(head))]
        children = [head for head, _, _, _ in _blocks(body) if re.search(r"(^|\s)requirement\s", _clean_header(head) + " ")]
        if constraints or not children:
            found.append(_make_requirement(req_id, name, package, parent, _own_doc(body), constraints, scope))
        _read_requirements(body, package, req_id, scope, found)


def _path_segments(path: str) -> List[str]:
    return [part for part in re.split(r"::|\.", path) if part]


def _make_requirement(req_id, name, package, parent, doc, constraints, subjects) -> Requirement:
    req = Requirement(req_id, name, package, parent, doc)
    if not constraints:
        req.reason = "no constraint written (text only)"
        return req
    if len(constraints) > 1:
        req.constraint = " and ".join(constraints)
        req.reason = "several constraints"
        return req
    req.constraint = constraints[0]
    match = _CONSTRAINT_RE.match(req.constraint)
    if not match:
        req.reason = "the constraint is not of the form 'attribute operator number'"
        return req
    path = match.group("path").split(".")
    req.operator, req.value = match.group("op"), float(match.group("value"))
    if path[0] not in subjects:
        req.attribute = path[-1]
        req.reason = f"'{path[0]}' is not a subject of the requirement"
        return req
    full = subjects[path[0]] + path[1:-1]
    req.attribute = path[-1]
    if len(full) < 2:
        req.reason = f"the subject is the whole architecture ({full[0]}), not a module type"
        return req
    req.module_type = full[-1]
    return req


def classify(requirements: List[Requirement], root: Optional[Path] = None) -> List[Requirement]:
    """Set kind, unit and reason from the library schema of each requirement's module type."""
    from S24.library.records import LibraryFormatError
    from S24.library.schema import load_module_schema

    schemas = {}
    for req in requirements:
        if req.reason or not req.module_type:
            req.kind = "unchecked"
            continue
        if req.module_type not in schemas:
            try:
                schemas[req.module_type] = load_module_schema(req.module_type, root)
            except LibraryFormatError:
                schemas[req.module_type] = None
        schema = schemas[req.module_type]
        if schema is None:
            req.kind, req.reason = "unchecked", f"no library schema for {req.module_type}"
            continue
        spec = schema.attribute(req.attribute)
        if spec is None:
            req.kind, req.reason = "unchecked", f"{req.attribute} is not an attribute of {req.module_type}"
            continue
        req.unit = spec.unit
        if spec.status in STATIC_STATUSES:
            req.kind = "static"
        elif spec.status in RESULT_STATUSES:
            req.kind = "result"
        else:
            req.kind, req.reason = "unchecked", f"{req.attribute} is a '{spec.status}' attribute of {req.module_type}"
    return requirements


def read_requirements(sysml_file, root: Optional[Path] = None) -> List[Requirement]:
    return classify(parse_requirements(Path(sysml_file).read_text(encoding="utf-8")), root)


def requirements_document(sysml_file, root: Optional[Path] = None) -> dict:
    requirements = read_requirements(sysml_file, root)
    counts = {kind: sum(r.kind == kind for r in requirements) for kind in ("static", "result", "unchecked")}
    return {
        "description": "Requirements of the SysML file, sorted by S24/sysml/requirements.py. static: checked "
                       "against the chosen library model before Run DES; result: to check on the DES outputs; "
                       "unchecked: see reason. Do not edit: rewritten by Run Graph.",
        "sysml_file": Path(sysml_file).as_posix(),
        "counts": counts,
        "requirements": [r.to_dict() for r in requirements],
    }


def write_requirements_json(sysml_file, output_path, root: Optional[Path] = None) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(requirements_document(sysml_file, root), indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    return output_path


# --------------------------------------------------------------------------- checks


def _number(item) -> Optional[float]:
    value = item.get("value") if isinstance(item, dict) else item
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def check_static(requirements, models: Dict[str, Tuple[str, Dict[str, object]]],
                 module_types: Optional[List[str]] = None) -> List[StaticCheck]:
    """Static requirements against the chosen models.

    ``models`` maps a module type to ``(model ref, {attribute: value or {"value": ...}})``.
    Only requirements on ``module_types`` (default: the types of ``models``) are checked.
    """
    wanted = set(models if module_types is None else module_types)
    checks = []
    for req in requirements:
        req = req if isinstance(req, Requirement) else Requirement(**req)
        if req.kind != "static" or req.module_type not in wanted:
            continue
        unit = f" {req.unit}" if req.unit else ""
        base = dict(requirement=req.id, name=req.name, module_type=req.module_type, attribute=req.attribute,
                    operator=req.operator, required=req.value, unit=req.unit)
        if req.module_type not in models:
            checks.append(StaticCheck(**base, status="no_model",
                                      message=f"{req.id}: no library model chosen for {req.module_type}"))
            continue
        ref, values = models[req.module_type]
        value = _number(values.get(req.attribute)) if req.attribute in values else None
        if value is None:
            checks.append(StaticCheck(**base, status="no_value", model=ref,
                                      message=f"{req.id}: {ref} gives no {req.attribute}"))
            continue
        met = OPERATORS[req.operator](value, req.value)
        text = (f"{req.id} {req.name}: {req.module_type}.{req.attribute} = {value:g}{unit}, "
                f"required {req.operator} {req.value:g}{unit}")
        checks.append(StaticCheck(**base, status="met" if met else "not_met", value=value, model=ref,
                                  message=text + ("" if met else f" ({ref})")))
    return checks


def load_result_outputs(root: Optional[Path] = None) -> dict:
    """The requirement variable -> DES output mapping (``result_outputs.json``)."""
    path = (Path(root) if root is not None else _repo_root()) / RESULT_OUTPUTS_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _output_value(results: dict, path: str) -> Optional[float]:
    node = results
    for key in path.split("/"):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return _number(node)


def engine_of(results: dict) -> str:
    """Engine that produced ``results`` (des_results.json "results")."""
    if not isinstance(results, dict):
        return ""
    if results.get("Engine") == "GenericScenario":
        return "generic"
    engine = (results.get("Scenario_Config") or {}).get("engine") or {}
    return str(engine.get("mode") or "isru")


def check_results(requirements, results: dict, mapping: Optional[dict] = None, *,
                  root: Optional[Path] = None) -> List[ResultCheck]:
    """Result requirements against the DES outputs, on the fleet total of each module type.

    ``results`` is the "results" object of des_results.json. ``mapping`` defaults to
    ``result_outputs.json``.
    """
    mapping = mapping if mapping is not None else load_result_outputs(root)
    engine = engine_of(results)
    outputs = (mapping.get("engines") or {}).get(engine) or {}
    checks = []
    for req in requirements:
        req = req if isinstance(req, Requirement) else Requirement(**req)
        if req.kind != "result":
            continue
        unit = f" {req.unit}" if req.unit else ""
        base = dict(requirement=req.id, name=req.name, module_type=req.module_type, attribute=req.attribute,
                    operator=req.operator, required=req.value, unit=req.unit)
        variable = f"{req.module_type}.{req.attribute}"
        entry = outputs.get(variable)
        if not entry:
            why = f"no DES output mapped for {variable}" + (f" ({engine} engine)" if engine else "")
            checks.append(ResultCheck(**base, status="no_output", message=f"{req.id}: {why}"))
            continue
        note = entry.get("note", "")
        out_unit = entry.get("unit") or ""
        from S24.library.units import convert, convertible

        if req.unit and out_unit and not convertible(out_unit, req.unit):
            checks.append(ResultCheck(**base, status="unit_mismatch", output=entry["output"], note=note,
                                      message=f"{req.id}: requirement in {req.unit}, output in {out_unit}"))
            continue
        value = _output_value(results, entry["output"])
        if value is None:
            checks.append(ResultCheck(**base, status="no_output", output=entry["output"], note=note,
                                      message=f"{req.id}: the run has no {entry['output']} "
                                              f"(is {req.module_type} active?)"))
            continue
        if req.unit and out_unit and out_unit.strip() != req.unit.strip():
            note = "; ".join(filter(None, [note, f"output converted from {value:g} {out_unit}"]))
            value = convert(value, out_unit, req.unit)
        met = OPERATORS[req.operator](value, req.value)
        text = (f"{req.id} {req.name}: {req.module_type} fleet total {req.attribute} = {value:g}{unit}, "
                f"required {req.operator} {req.value:g}{unit}")
        checks.append(ResultCheck(**base, status="met" if met else "not_met", value=value,
                                  output=entry["output"], note=note, message=text))
    return checks


# --------------------------------------------------------------------------- CLI


def _sysml_path(name: str) -> Path:
    path = Path(name)
    return path if path.suffix == ".sysml" else Path("clean_database/sysml") / f"{name}.sysml"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="List the requirements of a SysML file, sorted by kind.")
    parser.add_argument("scenario", help="scenario name (e.g. ISRU_Mission) or path to a .sysml file")
    parser.add_argument("--write", action="store_true", help="write clean_database/json/<scenario>/requirements.json")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    path = _sysml_path(args.scenario)
    if args.write:
        out = Path("clean_database/json") / path.stem / REQUIREMENTS_FILE
        print(f"wrote {write_requirements_json(path, out)}")
        return 0
    for req in read_requirements(path):
        where = f"{req.module_type}.{req.attribute}" if req.module_type else req.attribute or "-"
        rule = f"{req.operator} {req.value:g} {req.unit}".strip() if req.operator else ""
        print(f"{req.kind:<9} {req.id:<10} {where:<36} {rule:<18} {req.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
