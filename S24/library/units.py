"""Unit conversion for the library (ports plan, step 3).

The units the library knows are in clean_database/library/units.json: each atom
(kg, t, kW, kWh, h, %, ...) has a factor to the base units and a dimension. A
unit is a product or quotient of atoms with optional powers:

    kg/h   kWh/kg/h  (read as kWh/(kg·h))   kWh/(kg·km)   m²   m^3   1/°

Two units convert when they have the same dimension. A unit that cannot be read
(kWh/kg O₂, distance (unspecified), —) converts to nothing: it only matches
itself. The page has a JS copy of this parser (ScenarioIndex.html, "units").

    python -m S24.library.units 3.5 t kg
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional, Tuple

from S24.library.layout import library_root

UNITS_FILE = "units.json"
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_TOKEN_RE = re.compile(r"\s*([/·*()]|\^-?\d+|[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+|[^/·*()^⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)")


class UnitError(ValueError):
    """Raised when two units cannot be converted."""


@dataclass(frozen=True)
class Unit:
    factor: float  # value in base units of 1 of this unit
    dims: Tuple[Tuple[str, int], ...]  # sorted (base unit, exponent), zero exponents left out


@lru_cache(maxsize=None)
def _load(root_key: str) -> Dict[str, Unit]:
    path = Path(root_key) / UNITS_FILE
    if not path.is_file():
        return {}
    atoms = json.loads(path.read_text(encoding="utf-8")).get("atoms", {})
    return {name: Unit(float(factor), _dims(dims)) for name, (factor, dims) in atoms.items()}


def load_units(root: Optional[Path] = None) -> Dict[str, Unit]:
    return _load(str(library_root(root)))


def units_table(root: Optional[Path] = None) -> dict:
    """The raw units.json content, for the library index (page)."""
    path = library_root(root) / UNITS_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"atoms": {}}


def _dims(mapping: dict) -> Tuple[Tuple[str, int], ...]:
    return tuple(sorted((base, int(exp)) for base, exp in mapping.items() if int(exp)))


def _combine(a: Unit, b: Unit, sign: int) -> Unit:
    dims = dict(a.dims)
    for base, exp in b.dims:
        dims[base] = dims.get(base, 0) + sign * exp
    return Unit(a.factor * b.factor ** sign, _dims(dims))


def _power(unit: Unit, exp: int) -> Unit:
    return Unit(unit.factor ** exp, _dims({base: e * exp for base, e in unit.dims}))


def parse_unit(text: str, root: Optional[Path] = None) -> Optional[Unit]:
    """The unit of ``text``, or None when it cannot be read."""
    atoms = load_units(root)
    text = str(text or "").strip()
    if not text:
        return None
    if text in atoms:
        return atoms[text]
    tokens = _TOKEN_RE.findall(text)
    if "".join(tokens).replace(" ", "") != text.replace(" ", ""):
        return None
    tokens = [token.strip() for token in tokens if token.strip()]
    pos = 0

    def term() -> Optional[Unit]:
        nonlocal pos
        if pos >= len(tokens):
            return None
        token = tokens[pos]
        pos += 1
        if token == "(":
            unit = expression()
            if unit is None or pos >= len(tokens) or tokens[pos] != ")":
                return None
            pos += 1
        else:
            unit = atoms.get(token)
            if unit is None:
                return None
        if pos < len(tokens) and re.fullmatch(r"\^-?\d+|[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+", tokens[pos]):
            exp_text = tokens[pos].lstrip("^").translate(_SUPERSCRIPTS)
            pos += 1
            try:
                unit = _power(unit, int(exp_text))
            except ValueError:
                return None
        return unit

    def expression() -> Optional[Unit]:
        nonlocal pos
        unit = term()
        while unit is not None and pos < len(tokens) and tokens[pos] in "/·*":
            sign = -1 if tokens[pos] == "/" else 1
            pos += 1
            right = term()
            if right is None:
                return None
            unit = _combine(unit, right, sign)
        return unit

    unit = expression()
    return unit if unit is not None and pos == len(tokens) else None


def same_text(a: str, b: str) -> bool:
    return str(a or "").strip() == str(b or "").strip()


def convertible(from_unit: str, to_unit: str, root: Optional[Path] = None) -> bool:
    if same_text(from_unit, to_unit):
        return True
    a, b = parse_unit(from_unit, root), parse_unit(to_unit, root)
    return a is not None and b is not None and a.dims == b.dims


def factor(from_unit: str, to_unit: str, root: Optional[Path] = None) -> float:
    """Multiply a value in ``from_unit`` by this to get it in ``to_unit``."""
    if same_text(from_unit, to_unit):
        return 1.0
    a, b = parse_unit(from_unit, root), parse_unit(to_unit, root)
    if a is None or b is None:
        unread = [u for u, p in ((from_unit, a), (to_unit, b)) if p is None]
        raise UnitError(f"unknown unit {unread[0]!r}")
    if a.dims != b.dims:
        raise UnitError(f"{from_unit} cannot be converted to {to_unit}")
    return a.factor / b.factor


def convert(value: float, from_unit: str, to_unit: str, root: Optional[Path] = None) -> float:
    """``value`` in ``from_unit``, expressed in ``to_unit`` (12 significant digits)."""
    if same_text(from_unit, to_unit):
        return value
    result = float(f"{value * factor(from_unit, to_unit, root):.12g}")
    return int(result) if result.is_integer() and abs(result) < 1e15 else result


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3:
        print("usage: python -m S24.library.units VALUE FROM_UNIT TO_UNIT")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(f"{args[0]} {args[1]} = {convert(float(args[0]), args[1], args[2])} {args[2]}")
    except UnitError as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
