"""Check that connected modules fit together (plan step e).

A mission is a network: modules (each with a library model or the scenario's
values) and links that carry a flow from one module to another, directly
(power) or by rover (regolith, LOX). Two checks run on every link:

ports   the source has an out port for the flow, the destination an in port,
        the rover an in/out port (port names from the library schemas, or the
        part's own ports in a mission JSON). A port's flow is its type (typed
        item in the SysML, ``flow`` in the mission JSON), otherwise it is read
        from the port name (``ISRU_LOXPortOut``). Flow types: flows.json.
rates   what can arrive is compared with what is needed, from the rules in
        clean_database/library/flow_rates.json:
          - shared links (one solar array feeding several modules): the sum
            of supplies against the sum of needs;
          - rover routes: rover throughput against the source's production,
            and what arrives against the destination's need.

Each check gets a status, worst first:
    missing_port   a port is missing for the flow
    mismatch       the link cannot exist: a port carries another flow or goes the
                   wrong way, or the range a supplier's port gives for a shared
                   property (voltage, flows.json) does not overlap the range the
                   consumer's port accepts
    insufficient   even the best supply is below the lowest need
    unconnected    a module has an in port of a flow and no link brings that flow
                   to it; the check lists the modules that could supply it
    uncertain      supply and need ranges overlap
    unrated        not enough values to compute a rate
    surplus        supply is more than twice the need (oversized)
    compatible     supply covers the need

Rates in different units are converted before they are compared or added
(kW and W, kg/h and kg/day...; S24/library/units.py); units that do not convert
leave the check unrated.

Rates propagate along rover routes (ports plan, step 5): a supply rule with
``limited_by`` is capped by what the module receives of another flow, e.g. a plant
short of regolith makes less LOX, and its LOX route is checked against that.

    python -X utf8 -m S24.library.compatibility ISRU_Mission
    python -X utf8 -m S24.library.compatibility ISRU_Mission --assign RegolithRover_1=regolith-haulage-inc-rhi-mule-m-50
    python -X utf8 -m S24.library.compatibility ISRU_Mission --candidates RegolithRover_1
"""

from __future__ import annotations

import argparse
import ast
import itertools
import json
import operator
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from S24.library.layout import library_root
from S24.library.records import LibraryFormatError
from S24.library.schema import load_module_schema
from S24.library.units import convertible, factor

RULES_FILE = "flow_rates.json"
FLOWS_FILE = "flows.json"
STATUSES = ("missing_port", "mismatch", "insufficient", "unconnected", "uncertain", "unrated", "surplus", "compatible")
FAILING = {"missing_port", "mismatch", "insufficient"}  # the command line fails on these (exit code 2)
# Target pipeline, design point 2: block only when the link cannot physically exist; a rate
# gap is flagged, since the DES measures it. The web page and Run DES block on these.
BLOCKING = {"missing_port", "mismatch"}
SURPLUS_RATIO = 2.0  # supply at least this many times the need counts as surplus
_PORT_RE = re.compile(r"_(?P<flow>[A-Za-z0-9]+?)Port(?P<dir>InOut|In|Out)(?:To(?P<to>\w+))?$")


# --------------------------------------------------------------------------- values


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float

    @classmethod
    def point(cls, value: float) -> "Interval":
        return cls(float(value), float(value))

    def __add__(self, other: "Interval") -> "Interval":
        return Interval(self.lo + other.lo, self.hi + other.hi)

    def fmt(self, unit: str = "") -> str:
        unit = f" {unit}" if unit else ""
        if self.lo == self.hi:
            return f"{_num(self.lo)}{unit}"
        return f"{_num(self.lo)}–{_num(self.hi)}{unit}"


def _num(value: float) -> str:
    if value == 0 or 0.01 <= abs(value) < 1e6:
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:.3g}"


def _interval_min(intervals: Sequence[Interval]) -> Interval:
    return Interval(min(i.lo for i in intervals), min(i.hi for i in intervals))


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_FUNCS = {"min": min, "max": max}


def _expression_names(expression: str) -> List[str]:
    tree = ast.parse(expression, mode="eval")
    return sorted({node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id not in _FUNCS})


def _evaluate(node, values: Dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _evaluate(node.body, values)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_evaluate(node.left, values), _evaluate(node.right, values))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_evaluate(node.operand, values)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*(_evaluate(arg, values) for arg in node.args))
    raise LibraryFormatError(f"unsupported expression element: {ast.dump(node)}")


def evaluate_interval(expression: str, values: Dict[str, Interval]) -> Interval:
    """Evaluate at every corner of the input ranges (exact for monotonic expressions)."""
    tree = ast.parse(expression, mode="eval")
    names = _expression_names(expression)
    ranged = [name for name in names if values[name].lo != values[name].hi]
    if len(ranged) > 10:
        raise LibraryFormatError(f"too many ranged inputs in {expression!r}")
    results = []
    for corner in itertools.product((0, 1), repeat=len(ranged)):
        point = {name: values[name].lo for name in names}
        for name, side in zip(ranged, corner):
            point[name] = values[name].hi if side else values[name].lo
        results.append(_evaluate(tree, point))
    return Interval(min(results), max(results))


# --------------------------------------------------------------------------- rules


@dataclass(frozen=True)
class Rate:
    interval: Interval
    unit: str
    note: str = ""


def in_unit(rate: Optional[Rate], unit: str) -> Optional[Rate]:
    """``rate`` expressed in ``unit``; None when it cannot be converted."""
    if rate is None or not convertible(rate.unit, unit):
        return None
    if rate.unit == unit:
        return rate
    k = factor(rate.unit, unit)
    return Rate(Interval(rate.interval.lo * k, rate.interval.hi * k), unit, rate.note)


def load_rules(root: Optional[Path] = None) -> dict:
    path = library_root(root) / RULES_FILE
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("rules", {})


def _rule(rules: dict, module_type: str, flow: str, role: str) -> Optional[dict]:
    by_flow = rules.get(module_type, {})
    for name, roles in by_flow.items():
        if name.lower() == flow.lower():
            return roles.get(role)
    return None


def declared_rate(node: "Node", flow: str, role: str, flows: dict) -> Optional[Rate]:
    """Rate declared on the node's ports (``<Port>.rate``, ports plan step 2), or None.

    Supplies: the out ports of the flow; needs: its in ports (in/out rover ports are left
    to the carry rule). Several ports are summed. Used only when every such port has a
    declared rate; otherwise the rule of flow_rates.json applies.
    """
    if role not in ("supplies", "needs") or not node.ports:
        return None
    direction = "out" if role == "supplies" else "in"
    ports = [p for p in node.ports if p.flow.lower() == flow.lower()
             and direction in p.directions and not {"in", "out"} <= p.directions]
    rates = [node.values.get(f"{p.name}.rate") for p in ports]
    flow_type = next((spec for name, spec in flows.items() if name.lower() == flow.lower()), None)
    if not ports or any(rate is None for rate in rates) or not flow_type:
        return None
    total = rates[0]
    for rate in rates[1:]:
        total = total + rate
    return Rate(total, flow_type["rate_unit"], f"declared on {', '.join(p.name for p in ports)}")


def compute_rate(rules: dict, node: "Node", flow: str, role: str,
                 extra: Optional[Dict[str, float]] = None, flows: Optional[dict] = None) -> Tuple[Optional[Rate], str]:
    """Rate of ``flow`` for ``node`` in ``role``; (None, reason) when it cannot be computed.

    A rate declared on the node's ports wins over the rule (``declared_rate``).
    """
    declared = declared_rate(node, flow, role, flows or {})
    if declared is not None:
        return declared, ""
    rule = _rule(rules, node.module_type, flow, role)
    if rule is None:
        return None, f"no {role} rule for {node.module_type} {flow}"
    values = {name: Interval.point(value) for name, value in (rule.get("defaults") or {}).items()}
    values.update(node.values)
    for name, value in (extra or {}).items():
        values[name] = Interval.point(value)
    expressions = [rule["value"]] if "value" in rule else [rule["min"], rule["max"]]
    missing = sorted({name for expr in expressions for name in _expression_names(expr)} - set(values))
    if missing:
        return None, f"{node.node_id} gives no {', '.join(missing)}"
    try:
        if "value" in rule:
            interval = evaluate_interval(rule["value"], values)
        else:
            low, high = evaluate_interval(rule["min"], values), evaluate_interval(rule["max"], values)
            interval = Interval(min(low.lo, high.lo), max(low.hi, high.hi))
    except ZeroDivisionError:
        return None, f"{node.node_id}: division by zero in the {role} rule"
    return Rate(interval, rule.get("unit", ""), rule.get("note", "")), ""


# --------------------------------------------------------------------------- network


@dataclass(frozen=True)
class Port:
    name: str
    flow: str
    directions: frozenset  # {"in"}, {"out"} or both
    to_type: str = ""


def parse_port(name: str, directions: Optional[Iterable[str]] = None, flow: str = "") -> Optional[Port]:
    """A port from its name, its item directions and its type (flow).

    The type wins over the flow in the name; without a type, the name must follow
    ``<Module>_<Flow>Port<In|Out|InOut>[To<Type>]``.
    """
    match = _PORT_RE.search(name)
    given = {str(d).lower() for d in (directions or ())} & {"in", "out"}
    if not match:
        if not (flow and given):
            return None
        return Port(name, flow, frozenset(given))
    named = {"InOut": {"in", "out"}, "In": {"in"}, "Out": {"out"}}[match.group("dir")]
    return Port(name, flow or match.group("flow"), frozenset(given or named), match.group("to") or "")


def load_flows(root: Optional[Path] = None) -> dict:
    """Flow types (flows.json): name -> {rate_unit, properties, description}."""
    path = library_root(root) / FLOWS_FILE
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("flows", {})


def schema_ports(module_type: str, root: Optional[Path] = None) -> Optional[List[Port]]:
    """Ports of a module type from its library schema; None when the type has no schema."""
    try:
        schema = load_module_schema(module_type, root)
    except LibraryFormatError:
        return None
    ports = [parse_port(spec.name) for spec in schema.with_status("port")]
    return [port for port in ports if port is not None]


@dataclass
class Node:
    node_id: str
    module_type: str
    values: Dict[str, Interval] = field(default_factory=dict)
    model_ref: str = ""
    ports: Optional[List[Port]] = None  # None: unknown

    @property
    def source(self) -> str:
        return self.model_ref or "scenario values"


@dataclass(frozen=True)
class Link:
    link_id: str
    flow: str
    source: str
    destination: str
    carrier: str = ""
    distance_km: Optional[float] = None
    source_port: str = ""       # port names at the two ends, when the link names them (SysML interface)
    destination_port: str = ""


@dataclass
class Network:
    name: str
    nodes: Dict[str, Node]
    links: List[Link]


def _numeric(values: dict) -> Dict[str, Interval]:
    return {
        name: Interval.point(value)
        for name, value in (values or {}).items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }


def model_values(ref: str, root: Optional[Path] = None) -> Tuple[str, str, Dict[str, Interval]]:
    """(resolved ref, module type, numeric values) of a library model; ranges are kept."""
    from S24.library.store import load_model

    model = load_model(ref, root)
    values = {}
    for value in model.all_values():
        if "." in value.name and value.status != "port":  # port values: <Port>.rate, <Port>.voltage
            continue
        if value.is_range:
            values[value.name] = Interval(float(value.value_min), float(value.value_max))
        elif isinstance(value.value, (int, float)) and not isinstance(value.value, bool):
            values[value.name] = Interval.point(value.value)
    return model.ref, model.record.module_type, values


def assign_model(network: Network, node_id: str, ref: str, root: Optional[Path] = None) -> Network:
    """Copy of the network where ``node_id`` uses library model ``ref`` (its values over the node's)."""
    if node_id not in network.nodes:
        raise ValueError(f"no module or rover {node_id!r} in {network.name}")
    node = network.nodes[node_id]
    resolved, module_type, values = model_values(ref, root)
    if module_type != node.module_type:
        raise ValueError(f"model {resolved} is a {module_type}, it cannot be used for {node_id} ({node.module_type})")
    nodes = dict(network.nodes)
    nodes[node_id] = replace(node, values={**node.values, **values}, model_ref=resolved)
    return Network(network.name, nodes, list(network.links))


# --------------------------------------------------------------------------- checks


@dataclass
class Check:
    kind: str  # "ports" or "rate"
    flow: str
    links: List[str]
    nodes: List[str]
    status: str
    title: str
    reason: str
    supply: Optional[Interval] = None
    need: Optional[Interval] = None
    unit: str = ""
    notes: List[str] = field(default_factory=list)

    def to_dict(self):
        data = {
            "kind": self.kind, "flow": self.flow, "links": self.links, "nodes": self.nodes,
            "status": self.status, "title": self.title, "reason": self.reason, "unit": self.unit,
            "notes": self.notes,
        }
        for name in ("supply", "need"):
            interval = getattr(self, name)
            data[name] = None if interval is None else {"min": interval.lo, "max": interval.hi}
        return data


@dataclass
class CompatibilityReport:
    network: str
    checks: List[Check]
    models: Dict[str, str]

    @property
    def passed(self) -> bool:
        return not any(check.status in FAILING for check in self.checks)

    @property
    def status(self) -> str:
        return min((check.status for check in self.checks), key=STATUSES.index, default="compatible")

    def involving(self, node_id: str) -> List[Check]:
        return [check for check in self.checks if node_id in check.nodes]

    def counts(self) -> Dict[str, int]:
        return {status: sum(c.status == status for c in self.checks) for status in STATUSES}

    def to_dict(self):
        return {"network": self.network, "passed": self.passed, "status": self.status,
                "counts": self.counts(), "models": self.models,
                "checks": [check.to_dict() for check in self.checks]}


def compare(supply: Interval, need: Interval, surplus_ratio: float = SURPLUS_RATIO) -> str:
    if supply.hi < need.lo:
        return "insufficient"
    if supply.lo < need.hi:
        return "uncertain"
    if supply.lo >= need.hi * surplus_ratio and supply.lo > need.hi:
        return "surplus"
    return "compatible"


# Position of a range A against a range B (ports plan, step 4).
RELATION_TEXT = {
    "below": "entirely below",
    "above": "entirely above",
    "overlaps_low": "overlapping the low end of",
    "overlaps_high": "overlapping the high end of",
    "contains": "wider than",
    "inside": "inside",
}


def relation(a: Interval, b: Interval) -> str:
    """Where range ``a`` sits against range ``b``: below, above, overlaps_low,
    overlaps_high, contains (a covers b, equal ranges included) or inside (a within b)."""
    if a.hi < b.lo:
        return "below"
    if a.lo > b.hi:
        return "above"
    if a.lo <= b.lo and a.hi >= b.hi:
        return "contains"
    if a.lo >= b.lo and a.hi <= b.hi:
        return "inside"
    return "overlaps_low" if a.lo < b.lo else "overlaps_high"


def _margin_text(status: str, supply: Interval, need: Interval, unit: str) -> str:
    if status == "insufficient":
        gap = need.lo - supply.hi
        share = f" ({supply.hi / need.lo:.0%} of the need)" if need.lo else ""
        return f"short by {_num(gap)} {unit}{share}"
    if status == "uncertain":
        return (f"enough for part of the need range only (supply range "
                f"{RELATION_TEXT[relation(supply, need)]} the need range)")
    margin = supply.lo - need.hi
    share = f", {supply.lo / need.hi:.1f}× the need" if need.hi else ""
    return f"margin {_num(margin)} {unit}{share}"


def _direction_word(directions) -> str:
    return "in and out" if {"in", "out"} <= set(directions) else f"{next(iter(directions))} only"


def _port_check(network: Network, link: Link) -> Check:
    problems, mismatches, notes = [], [], []
    roles = [(link.source, "out", "source"), (link.destination, "in", "destination")]
    if link.carrier:
        roles.append((link.carrier, "inout", "rover"))
    for node_id, direction, role in roles:
        node = network.nodes.get(node_id)
        if node is None:
            problems.append(f"{role} {node_id} is not in the mission")
            continue
        if node.ports is None:
            notes.append(f"no port list for {node.module_type}")
            continue
        needed = {"in", "out"} if direction == "inout" else {direction}
        word = "in and out" if direction == "inout" else direction
        named_name = {"source": link.source_port, "destination": link.destination_port}.get(role, "")
        named = next((p for p in node.ports if p.name == named_name), None) if named_name else None
        if named is not None:  # the link names this end's port: it must carry the flow, the right way
            if named.flow.lower() != link.flow.lower():
                mismatches.append(f"{node_id}.{named.name} carries {named.flow}, the link carries {link.flow}")
                continue
            if not needed <= named.directions:
                mismatches.append(f"{node_id}.{named.name} is {_direction_word(named.directions)}, "
                                  f"the link needs {word}")
                continue
        ports = [p for p in node.ports if p.flow.lower() == link.flow.lower()]
        if not any(needed <= p.directions for p in ports):
            if ports:
                names = ", ".join(f"{p.name} ({_direction_word(p.directions)})" for p in ports)
                mismatches.append(f"{node_id} ({node.module_type}) has {link.flow} ports but none {word}: {names}")
                continue
            have = ", ".join(p.name for p in node.ports) or "none"
            problems.append(f"{node_id} ({node.module_type}) has no {word} port for {link.flow} (ports: {have})")
            continue
        if direction == "out" and not link.carrier:
            destination = network.nodes.get(link.destination)
            targeted = [p for p in ports if "out" in p.directions and p.to_type]
            if destination and targeted and len(targeted) == len([p for p in ports if "out" in p.directions]) \
                    and destination.module_type not in {p.to_type for p in targeted}:
                problems.append(f"{node_id} has no {link.flow} out port to {destination.module_type}")
    involved = [n for n in (link.source, link.carrier, link.destination) if n]
    title = f"{link.flow} ports: {' → '.join(involved)}"
    if problems:
        return Check("ports", link.flow, [link.link_id], involved, "missing_port", title,
                     "; ".join(problems + mismatches), notes=notes)
    if mismatches:
        return Check("ports", link.flow, [link.link_id], involved, "mismatch", title, "; ".join(mismatches), notes=notes)
    if notes and len(notes) == len(roles):
        return Check("ports", link.flow, [link.link_id], involved, "unrated", title, "no port list for these types", notes=notes)
    return Check("ports", link.flow, [link.link_id], involved, "compatible", title, "ports match", notes=notes)


def _port_property(node: "Node", link: Link, direction: str, prop: str, other_type: str):
    """(port name, range) of ``prop`` on the node's port for this link, or None when not declared."""
    if not node.ports:
        return None
    named_name = link.source_port if direction == "out" else link.destination_port
    named = [p for p in node.ports if p.name == named_name]
    if named:
        candidates = named
    else:
        candidates = [p for p in node.ports if p.flow.lower() == link.flow.lower() and direction in p.directions]
        targeted = [p for p in candidates if p.to_type == other_type]
        candidates = targeted or [p for p in candidates if not p.to_type] or candidates
    for port in sorted(candidates, key=lambda p: p.name):
        value = node.values.get(f"{port.name}.{prop}")
        if value is not None:
            return port.name, value
    return None


def _property_checks(network: Network, link: Link, flows: dict) -> List[Check]:
    """Shared properties of the link's flow (voltage...): the range the supplier's port gives must stay
    within the range the consumer's port accepts (decision of Dec 28, 2026: interface convention)."""
    flow_type = next((spec for name, spec in flows.items() if name.lower() == link.flow.lower()), None)
    source, sink = network.nodes.get(link.source), network.nodes.get(link.destination)
    if link.carrier or not flow_type or source is None or sink is None:
        return []
    checks = []
    for prop, spec in sorted((flow_type.get("properties") or {}).items()):
        supplied = _port_property(source, link, "out", prop, sink.module_type)
        needed = _port_property(sink, link, "in", prop, source.module_type)
        if supplied is None or needed is None:
            continue
        (s_port, supply), (n_port, need), unit = supplied, needed, spec.get("unit", "")
        position = relation(supply, need)
        if need.lo <= supply.lo and supply.hi <= need.hi:  # inside, or equal
            status, verdict = "compatible", "the supply stays within the accepted range"
        elif position in ("below", "above"):
            status, verdict = "mismatch", f"the ranges do not overlap (supply {RELATION_TEXT[position]} the accepted range)"
        else:
            status, verdict = "uncertain", (f"the supply may leave the accepted range (supply range "
                                            f"{RELATION_TEXT[position]} the accepted range)")
        reason = (f"{link.source}.{s_port} gives {supply.fmt(unit)}, {link.destination}.{n_port} accepts "
                  f"{need.fmt(unit)}: {verdict}")
        checks.append(Check("property", link.flow, [link.link_id], [link.source, link.destination], status,
                            f"{link.flow} {prop}: {link.source} → {link.destination}", reason, supply, need, unit))
    return checks


def _unconnected_checks(network: Network) -> List[Check]:
    """In ports no link feeds (ports plan, step 6): flagged, with the modules that could supply the flow.

    Only in-only ports count (in/out rover ports are carriers). A flow is fed when a link of that
    flow ends at the module (direct link or rover route). Possible suppliers: the other modules
    with an out port of the flow, aimed at this module's type or at no type. Nothing is added to
    the network: the user draws the link.
    """
    fed = {(link.destination, link.flow.lower()) for link in network.links}
    checks = []
    for node_id, node in sorted(network.nodes.items()):
        needs: Dict[str, List[str]] = {}
        for port in node.ports or []:
            if port.directions == frozenset({"in"}):
                needs.setdefault(port.flow, []).append(port.name)
        for flow, names in sorted(needs.items()):
            if (node_id, flow.lower()) in fed:
                continue
            same = lambda other, direction: [q for q in other.ports or []
                                             if q.flow.lower() == flow.lower() and q.directions == direction]
            suppliers = sorted(other_id for other_id, other in network.nodes.items() if other_id != node_id
                               and any(not q.to_type or q.to_type == node.module_type
                                       for q in same(other, frozenset({"out"}))))
            carriers = sorted({other.module_type for other in network.nodes.values()
                               if same(other, frozenset({"in", "out"}))})
            reason = (f"{node_id} ({node.module_type}) has a {flow} in port ({', '.join(sorted(names))}) "
                      f"and no link brings {flow} to it; "
                      + (f"possible suppliers: {', '.join(suppliers)}" if suppliers
                         else f"no placed module supplies {flow}"))
            if carriers:
                reason += f" (carried by {', '.join(carriers)})"
            checks.append(Check("link", flow, [], [node_id], "unconnected",
                                f"{flow} need: {node_id} is not connected", reason,
                                notes=[f"possible supplier: {s}" for s in suppliers]))
    return checks


def _rate_check(kind_title, flow, links, nodes, supply: Optional[Rate], need: Optional[Rate],
                missing: List[str], notes: List[str], surplus_ratio: float) -> Check:
    if supply is None or need is None:
        return Check("rate", flow, links, nodes, "unrated", kind_title, "; ".join(missing) or "no rate", notes=notes)
    if in_unit(need, supply.unit) is None:
        return Check("rate", flow, links, nodes, "unrated", kind_title,
                     f"units differ: {supply.unit} against {need.unit}", notes=notes)
    if need.unit != supply.unit:
        notes = notes + [f"need converted from {need.interval.fmt(need.unit)}"]
        need = in_unit(need, supply.unit)
    status = compare(supply.interval, need.interval, surplus_ratio)
    reason = (f"supply {supply.interval.fmt(supply.unit)} against need {need.interval.fmt(need.unit)}: "
              f"{_margin_text(status, supply.interval, need.interval, supply.unit)}")
    notes = notes + [n for n in (supply.note, need.note) if n] + [f"not counted: {m}" for m in missing]
    return Check("rate", flow, links, nodes, status, kind_title, reason, supply.interval, need.interval,
                 supply.unit, notes)


def _sum_rates(rates: List[Rate]) -> Optional[Rate]:
    if not rates:
        return None
    unit = rates[0].unit
    converted = [in_unit(rate, unit) for rate in rates]
    if any(rate is None for rate in converted):
        return None
    total = converted[0].interval
    for rate in converted[1:]:
        total = total + rate.interval
    notes = "; ".join(sorted({rate.note for rate in rates if rate.note}))
    return Rate(total, unit, notes)


def _shared_groups(links: List[Link]) -> List[List[Link]]:
    """Direct links of one flow grouped by connected sources and destinations."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for link in links:
        parent[find(("s", link.source))] = find(("d", link.destination))
    groups: Dict[object, List[Link]] = {}
    for link in links:
        groups.setdefault(find(("d", link.destination)), []).append(link)
    return list(groups.values())


def _carried(rules: dict, nodes: Dict[str, "Node"], link: Link, flows: dict) -> Tuple[Optional[Rate], str]:
    extra = {"distance_km": link.distance_km} if link.distance_km else {}
    carried, why = compute_rate(rules, nodes[link.carrier], link.flow, "carries", extra, flows=flows)
    if carried is None and not link.distance_km:
        why = f"route {link.link_id} has no distance"
    return carried, why


def _arriving(carried: Optional[Rate], produced: Optional[Rate]) -> Optional[Rate]:
    """What a route delivers: the lower of what the rover carries and what its source supplies."""
    produced_here = in_unit(produced, carried.unit) if carried is not None else None
    if produced_here is None:
        return carried
    return Rate(_interval_min([carried.interval, produced_here.interval]), carried.unit, carried.note)


def _received(rules: dict, nodes: Dict[str, "Node"], routes: List[Link], node_id: str, flow: str, flows: dict,
              stack: Tuple = ()) -> Optional[Rate]:
    """Sum of what arrives at ``node_id`` by rover route for ``flow``; None when not known (no route,
    or a route without a carried rate)."""
    incoming = [link for link in routes if link.destination == node_id and link.flow.lower() == flow.lower()]
    rates = []
    for link in incoming:
        carried, _ = _carried(rules, nodes, link, flows)
        if carried is None:
            return None
        produced, _ = (_supplied(rules, nodes, routes, link.source, link.flow, flows, stack)
                       if link.source in nodes else (None, ""))
        rates.append(_arriving(carried, produced))
    return _sum_rates(rates) if rates else None


def _supplied(rules: dict, nodes: Dict[str, "Node"], routes: List[Link], node_id: str, flow: str, flows: dict,
              stack: Tuple = ()) -> Tuple[Optional[Rate], str]:
    """Supply of ``flow`` by ``node_id``, capped by its rule's ``limited_by`` (ports plan, step 5)."""
    node = nodes[node_id]
    rate, why = compute_rate(rules, node, flow, "supplies", flows=flows)
    rule = _rule(rules, node.module_type, flow, "supplies") or {}
    limit = rule.get("limited_by")
    key = (node_id, flow.lower())
    if rate is None or not limit or key in stack:
        return rate, why
    got = _received(rules, nodes, routes, node_id, limit["flow"], flows, stack + (key,))
    if got is None:
        return rate, why
    values = {name: Interval.point(value) for name, value in (rule.get("defaults") or {}).items()}
    values.update(node.values)
    values["received"] = got.interval
    try:
        cap = evaluate_interval(limit["value"], values)
    except (KeyError, ZeroDivisionError, LibraryFormatError):
        return rate, why
    capped = _interval_min([rate.interval, cap])
    if capped == rate.interval:
        return rate, why
    note = (f"limited by the {limit['flow']} received ({got.interval.fmt(got.unit)}): "
            f"{capped.fmt(rate.unit)} instead of {rate.interval.fmt(rate.unit)}")
    return Rate(capped, rate.unit, "; ".join(n for n in (rate.note, note) if n)), why


def check_network(network: Network, *, rules: Optional[dict] = None, root: Optional[Path] = None,
                  surplus_ratio: float = SURPLUS_RATIO) -> CompatibilityReport:
    rules = load_rules(root) if rules is None else rules
    flows = load_flows(root)
    checks = [_port_check(network, link) for link in network.links]
    for link in network.links:
        checks.extend(_property_checks(network, link, flows))
    checks.extend(_unconnected_checks(network))
    nodes = network.nodes

    # Shared (direct) links: sum of supplies against sum of needs.
    direct = [link for link in network.links if not link.carrier]
    for flow in sorted({link.flow for link in direct}):
        for group in _shared_groups([link for link in direct if link.flow == flow]):
            sources = sorted({link.source for link in group if link.source in nodes})
            sinks = sorted({link.destination for link in group if link.destination in nodes})
            supplies, needs, counted, missing = [], [], [], []
            for node_id in sources:
                rate, why = compute_rate(rules, nodes[node_id], flow, "supplies", flows=flows)
                supplies.append(rate) if rate else missing.append(why)
            for node_id in sinks:
                rate, why = compute_rate(rules, nodes[node_id], flow, "needs", flows=flows)
                if rate:
                    needs.append(rate)
                    counted.append(node_id)
                else:
                    missing.append(why)
            missing = list(dict.fromkeys(missing))
            title = f"{flow} supply: {', '.join(sources)} → {len(sinks)} module(s)"
            notes = [f"needs counted: {', '.join(counted) or 'none'}"]
            check = _rate_check(title, flow, [l.link_id for l in group], sources + sinks,
                                _sum_rates(supplies) if len(supplies) == len(sources) else None,
                                _sum_rates(needs), missing, notes, surplus_ratio)
            unrated_sinks = len(sinks) - len(counted)
            if unrated_sinks and check.status in ("compatible", "surplus"):
                check.status = "uncertain"
                check.reason += f"; {unrated_sinks} of {len(sinks)} module(s) have no rate, so the need is a lower bound"
            checks.append(check)

    # Rover routes: throughput against production, and arrivals against need. Supplies are
    # capped by what their module receives (limited_by), so shortages propagate down the routes.
    routes = [link for link in network.links if link.carrier and link.carrier in nodes]
    for link in routes:
        source, sink = nodes.get(link.source), nodes.get(link.destination)
        involved = [n for n in (link.source, link.carrier, link.destination) if n in nodes]
        carried, why_carry = _carried(rules, nodes, link, flows)
        produced, why_prod = _supplied(rules, nodes, routes, link.source, link.flow, flows) if source else (None, "")
        needed, why_need = compute_rate(rules, sink, link.flow, "needs", flows=flows) if sink else (None, "")
        note = [f"{link.distance_km:g} km one way"] if link.distance_km else []
        if produced is not None:
            checks.append(_rate_check(
                f"{link.flow} transport: {link.carrier} keeps up with {link.source}", link.flow, [link.link_id],
                involved, carried, produced, [why_carry] if carried is None else [], note, surplus_ratio))
        if needed is not None or produced is None:
            arriving = _arriving(carried, produced)
            missing = [w for w in (why_carry if carried is None else "", why_need if needed is None else "") if w]
            checks.append(_rate_check(
                f"{link.flow} delivery: {link.carrier} feeds {link.destination}", link.flow, [link.link_id],
                involved, arriving, needed, missing, note, surplus_ratio))

    models = {node_id: node.model_ref for node_id, node in nodes.items() if node.model_ref}
    return CompatibilityReport(network.name, checks, models)


def check_candidates(network: Network, node_id: str, constraints: Iterable[str] = (), *,
                     root: Optional[Path] = None, rules: Optional[dict] = None):
    """Each library model of ``node_id``'s type that meets ``constraints``, checked in place.

    Returns ``[(candidate, report)]``: models that pass all checks first, then by
    how well they cover the tightest rate (lowest supply / need) around the node.
    """
    from S24.library.query import query

    node = network.nodes[node_id]
    rules = load_rules(root) if rules is None else rules
    results = []
    for candidate in query(node.module_type, list(constraints), root=root):
        report = check_network(assign_model(network, node_id, candidate.ref, root), rules=rules, root=root)
        results.append((candidate, report))
    results.sort(key=lambda item: (not item[1].passed, -coverage(item[1], node_id), -item[0].score))
    return results


def coverage(report: CompatibilityReport, node_id: str) -> float:
    """Lowest supply / need over the rate checks around ``node_id`` (inf when none is rated)."""
    ratios = [
        check.supply.hi / check.need.lo if check.need.lo > 0 else float("inf")
        for check in report.involving(node_id)
        if check.kind == "rate" and check.supply is not None and check.need is not None
    ]
    return min(ratios, default=float("inf"))


# --------------------------------------------------------------------------- sources


def network_from_mission(path, *, assignments: Optional[Dict[str, str]] = None,
                         root: Optional[Path] = None) -> Network:
    """Read a mission JSON (clean_database/json/<scenario>/<scenario>.json).

    Instances (``ISRUPlant_1``) take the values, ports and library model of their
    type's part. Power-like links come from the SysML interfaces between parts;
    rover links from the operational routes (with their distance).
    """
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    parts = {part.get("name"): part for part in data.get("parts", []) if part.get("name")}
    logic = data.get("scenario_logic") or {}
    instance_types = {
        str(item.get("id")): str(item.get("type") or _base_type(item.get("id")))
        for item in logic.get("instances", []) if item.get("placed", True)
    }
    if not instance_types:
        # No scenario logic (e.g. right after Run Graph): one instance per part with ports.
        instance_types = {name: name for name, part in parts.items() if part.get("ports")}
    routes = [c for c in data.get("connections", []) if c.get("type") == "OperationalRoute"]
    for route in routes:
        if route.get("rover_id"):
            instance_types.setdefault(str(route["rover_id"]), _base_type(route["rover_id"]))
    carrier_types = {instance_types[str(r["rover_id"])] for r in routes if r.get("rover_id")}

    def make_node(node_id, module_type):
        part = parts.get(module_type) or parts.get(node_id) or {}
        ports = None
        if part.get("ports"):
            parsed = [parse_port(p.get("name", ""), p.get("direction"), p.get("flow") or "") for p in part["ports"]]
            ports = [p for p in parsed if p]
        else:
            ports = schema_ports(module_type, root)
        node = Node(node_id, module_type, _numeric(part.get("attributes")), "", ports)
        ref = (part.get("metadata") or {}).get("libraryModel")
        if ref:
            resolved, _, values = model_values(ref, root)
            node = replace(node, values={**node.values, **values}, model_ref=resolved)
        return node

    nodes = {node_id: make_node(node_id, module_type) for node_id, module_type in instance_types.items()}
    links = []
    for index, connection in enumerate(data.get("connections", []), start=1):
        if connection.get("type") == "OperationalRoute":
            distance = (connection.get("path") or {}).get("distance_km", connection.get("distance_km"))
            links.append(Link(str(connection.get("name") or f"route_{index}"), str(connection.get("flow")),
                              str(connection["from"]["part"]), str(connection["to"]["part"]),
                              str(connection.get("rover_id") or ""),
                              float(distance) if distance is not None else None))
            continue
        ends = [connection.get("from") or {}, connection.get("to") or {}]
        if any(parts.get(end.get("part"), {}).get("name") in carrier_types for end in ends):
            continue  # rover interfaces: covered by the operational routes
        # The SysML connect order is not the flow direction: the end with an out port supplies.
        def is_out(end):
            port = parse_port(str(end.get("port") or ""))
            return bool(port and "out" in port.directions and "in" not in port.directions)
        source, sink = (ends[0], ends[1]) if is_out(ends[0]) or not is_out(ends[1]) else (ends[1], ends[0])
        for src in _instances_of(source.get("part"), instance_types):
            for dst in _instances_of(sink.get("part"), instance_types):
                links.append(Link(str(connection.get("name") or f"link_{index}"), str(connection.get("flow")), src, dst,
                                  source_port=str(source.get("port") or ""), destination_port=str(sink.get("port") or "")))
    network = Network(path.stem, nodes, links)
    for node_id, ref in (assignments or {}).items():
        network = assign_model(network, node_id, ref, root)
    return network


def network_from_scenario_logic(logic: dict, models: Dict[str, str], *, parts: Optional[Dict[str, dict]] = None,
                                root: Optional[Path] = None) -> Network:
    """Network of the web page's scenario logic (Urban Planning payload ``scenario_logic``).

    Same data as the page's compatibility badges (ScenarioIndex.html, "Compatibility engine"):
    placed ``instances``, ``sysml_interfaces`` (direct links, expanded to instances) and
    ``resource_routes`` (rover links with their drawn distance). Module values come from the
    chosen library model of each type only (``models``: module type -> model ref); ports from
    the scenario part (``parts``) when it lists them, otherwise from the library schema.
    """
    parts = parts or {}
    instance_types = {
        str(item.get("id")): str(item.get("type") or _base_type(item.get("id")))
        for item in logic.get("instances") or [] if item.get("placed", True) and item.get("id")
    }
    routes = [route for route in logic.get("resource_routes") or [] if route.get("from") and route.get("to")]
    for route in routes:
        if route.get("rover_id"):
            instance_types.setdefault(str(route["rover_id"]), str(route.get("rover_type") or _base_type(route["rover_id"])))
    resolved = {module_type: model_values(ref, root) for module_type, ref in (models or {}).items() if ref}

    def make_node(node_id, module_type):
        part = parts.get(module_type) or {}
        if part.get("ports"):
            parsed = [parse_port(p.get("name", ""), p.get("direction"), p.get("flow") or "") for p in part["ports"]]
            ports = [p for p in parsed if p]
        else:
            ports = schema_ports(module_type, root)
        ref, _, values = resolved.get(module_type, ("", "", {}))
        return Node(node_id, module_type, dict(values), ref, ports)

    nodes = {node_id: make_node(node_id, module_type) for node_id, module_type in instance_types.items()}
    links = []
    for index, interface in enumerate(logic.get("sysml_interfaces") or [], start=1):
        flow = str(interface.get("flow") or "")
        ends = [(interface.get("from_port"), interface.get("from_instances") or []),
                (interface.get("to_port"), interface.get("to_instances") or [])]

        def is_out(port_name):
            port = parse_port(str(port_name or ""))
            return bool(port and "out" in port.directions and "in" not in port.directions)
        if is_out(ends[1][0]) and not is_out(ends[0][0]):
            ends.reverse()  # the end with an out port supplies
        link_id = str(interface.get("id") or f"interface_{index}")
        for src in ends[0][1]:
            for dst in ends[1][1]:
                links.append(Link(link_id, flow, str(src), str(dst), source_port=str(ends[0][0] or ""),
                                  destination_port=str(ends[1][0] or "")))
    for index, route in enumerate(routes, start=1):
        distance = route.get("distance_km")
        links.append(Link(str(route.get("id") or f"route_{index}"), str(route.get("flow") or ""),
                          str(route["from"]), str(route["to"]), str(route.get("rover_id") or ""),
                          float(distance) if distance else None))
    return Network("scenario", nodes, links)


def page_compatibility_data(root: Optional[Path] = None) -> dict:
    """Rate rules and ports per module type, for the page (written into the library index)."""
    from S24.library.schema import list_module_types

    ports = {}
    for module_type in list_module_types(root):
        ports[module_type] = [
            {"name": port.name, "flow": port.flow, "directions": sorted(port.directions), "to_type": port.to_type}
            for port in schema_ports(module_type, root) or []
        ]
    from S24.library.units import units_table

    return {"surplus_ratio": SURPLUS_RATIO, "blocking": sorted(BLOCKING), "rules": load_rules(root), "ports": ports,
            "units": units_table(root).get("atoms", {}), "flows": load_flows(root)}


def _base_type(instance_id) -> str:
    return re.sub(r"_\d+$", "", str(instance_id or ""))


def _instances_of(part_name, instance_types: Dict[str, str]) -> List[str]:
    if part_name in instance_types:
        return [part_name]
    return sorted(i for i, t in instance_types.items() if t == part_name)


def network_from_blueprint(blueprint, *, root: Optional[Path] = None) -> Network:
    """Network of a compiled generic scenario, with the values the generic engine will use."""
    nodes = {
        spec.instance_id: Node(spec.instance_id, spec.module_type, _numeric(spec.attributes), spec.model_ref,
                               schema_ports(spec.module_type, root))
        for spec in blueprint.modules.values()
    }
    for route in blueprint.routes:
        if route.rover_id in nodes:
            continue
        flow_capacity = blueprint.rover_capacity_by_flow_kg.get(route.flow, blueprint.rover_capacity_kg)
        values = {
            **blueprint.rover_attributes.get(route.rover_type, {}),
            "maxCapacity": flow_capacity,
            "hoursPerKm": blueprint.travel_time_hr_per_km,
            "energyPerKmPerKg": blueprint.energy_kwh_per_km_per_kg,
        }
        model = blueprint.rover_models.get(route.rover_id, {})
        values.update(model.get("attributes", {}))
        nodes[route.rover_id] = Node(route.rover_id, route.rover_type, _numeric(values), model.get("ref", ""),
                                     schema_ports(route.rover_type, root))
    links = [Link(r.route_id, r.flow, r.source_id, r.destination_id, r.rover_id, r.distance_km)
             for r in blueprint.routes]
    for index, interface in enumerate(blueprint.power_links, start=1):
        for src in interface.get("from_instances") or ():
            for dst in interface.get("to_instances") or ():
                links.append(Link(f"interface_{index}", str(interface.get("flow") or "Power"), src, dst))
    return Network("generic scenario", nodes, links)


# --------------------------------------------------------------------------- CLI


_MARK = {"missing_port": "✗", "mismatch": "✗", "insufficient": "✗", "unconnected": "○", "uncertain": "?", "unrated": "·",
         "surplus": "+", "compatible": "✓"}


def format_report(report: CompatibilityReport, *, show_ports: bool = False) -> List[str]:
    counts = ", ".join(f"{n} {s}" for s, n in report.counts().items() if n)
    lines = [f"{report.network}: {'PASSED' if report.passed else 'FAILED'} ({counts})"]
    for node_id, ref in sorted(report.models.items()):
        lines.append(f"  model  {node_id} = {ref}")
    for check in sorted(report.checks, key=lambda c: (STATUSES.index(c.status), c.kind, c.title)):
        if check.kind == "ports" and check.status == "compatible" and not show_ports:
            continue
        lines.append(f"  {_MARK[check.status]} {check.status:<12} {check.title}")
        lines.append(f"      {check.reason}")
        for note in check.notes:
            lines.append(f"      · {note}")
    return lines


def _mission_path(name: str) -> Path:
    path = Path(name)
    if path.suffix == ".json":
        return path
    return library_root().parent / "json" / name / f"{name}.json"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check that connected modules fit together.")
    parser.add_argument("mission", help="scenario name (e.g. ISRU_Mission) or path to a mission JSON")
    parser.add_argument("--assign", action="append", default=[], metavar="NODE=MODEL[@vN]",
                        help="use a library model for a module or rover (repeatable)")
    parser.add_argument("--candidates", metavar="NODE", help="check every library model of NODE's type in place")
    parser.add_argument("--constraint", action="append", default=[], help='with --candidates, e.g. "maxCapacity >= 4000"')
    parser.add_argument("--ports", action="store_true", help="also list port checks that pass")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    assignments = {}
    for item in args.assign:
        node_id, _, ref = item.partition("=")
        if not ref:
            parser.error(f"--assign needs NODE=MODEL, got {item!r}")
        assignments[node_id.strip()] = ref.strip()
    try:
        network = network_from_mission(_mission_path(args.mission), assignments=assignments)
        if args.candidates and args.candidates not in network.nodes:
            raise ValueError(f"no module or rover {args.candidates!r} in {network.name}; "
                             f"known: {', '.join(sorted(network.nodes))}")
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if args.candidates:
        results = check_candidates(network, args.candidates, args.constraint)
        if not results:
            print(f"No library model for {args.candidates} ({network.nodes[args.candidates].module_type}).")
            return 1
        for rank, (candidate, report) in enumerate(results, start=1):
            verdict = "fits" if report.passed else "does not fit"
            ratio = coverage(report, args.candidates)
            covered = f", tightest rate covered at {ratio:.0%}" if ratio != float("inf") else ""
            print(f"{rank}. {candidate.ref}: {verdict}{covered}")
            for check in report.involving(args.candidates):
                if check.kind == "rate":
                    print(f"     {_MARK[check.status]} {check.status:<12} {check.title}: {check.reason}")
        return 0

    report = check_network(network)
    if not any(link.carrier for link in network.links):
        print(f"note: {network.name} has no rover routes (OperationalRoute connections); they are written by "
              "Urban Planning + Run DES, and removed by Run Graph. Only the direct links are checked.",
              file=sys.stderr)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print("\n".join(format_report(report, show_ports=args.ports)))
    return 0 if report.passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
