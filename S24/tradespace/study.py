"""A tradespace study: every combination of library models on one scenario, run and compared.

1. candidates per module type, models that break a static requirement left out (factors.py);
2. combinations: full factorial, or a sample above ``max_runs`` (enumerate.py);
3. a combination whose links cannot exist (compatibility status in ``BLOCKING``) is not run;
   rate gaps are kept as flags, as in a single run (decision 4, Dec 23);
4. the others are run (runner.py) and their result requirements checked;
5. two criteria (default: LOX produced, max; total energy demand, min), feasibility (no
   result requirement broken) and the Pareto front, over all runs and over feasible runs.

The result is ``study.json`` (schemas/tradespace/study.schema.json).
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from S24.tradespace.enumerate import choose
from S24.tradespace.factors import build_factors, count_all, count_kept
from S24.tradespace.runner import ROOT, ScenarioRunner

SCHEMA_VERSION = 1
FLAGGED = ("insufficient", "unconnected", "uncertain", "unrated")


@dataclass
class Criterion:
    key: str
    label: str
    moe: str  # key in the engine's MoEs
    unit: str
    goal: str  # max | min

    @classmethod
    def parse(cls, text: str) -> "Criterion":
        """``Total_LOX_Produced_kg:max`` (the unit is read from the name's suffix)."""
        moe, _, goal = text.partition(":")
        goal = goal or "max"
        if goal not in ("max", "min"):
            raise ValueError(f"criterion goal must be max or min: {text!r}")
        unit = moe.rsplit("_", 1)[-1] if "_" in moe else ""
        return cls(moe, moe.replace("_", " ").strip(), moe, unit, goal)

    def to_dict(self) -> dict:
        return {"key": self.key, "label": self.label, "path": f"MoEs.{self.moe}", "unit": self.unit, "goal": self.goal}


DEFAULT_CRITERIA = (
    # LOX produced rather than delivered (decision of Dec 29): delivered LOX is 0 until a plant reaches
    # the transport threshold, so on ISRU_Mission it takes two values only and ranks almost nothing.
    Criterion("lox_produced", "LOX produced", "Total_LOX_Produced_kg", "kg", "max"),
    Criterion("energy", "Total energy demand", "Total_System_Demand_kWh", "kWh", "min"),
)


def scenario_of(inputs: Mapping[str, Any]) -> str:
    config = inputs.get("scenario_config") or {}
    config = json.loads(config) if isinstance(config, str) else config
    slug = (config.get("scenario") or {}).get("slug")
    if slug:
        return slug
    path = inputs.get("sysml_json_path") or ""
    return Path(path).stem


def pareto(points: Mapping[str, Sequence[float]], goals: Sequence[str]) -> List[str]:
    """Ids of the points no other point dominates (at least as good on every criterion, better on one)."""
    signs = [1 if goal == "max" else -1 for goal in goals]
    scored = {pid: [s * v for s, v in zip(signs, values)] for pid, values in points.items()}
    front = []
    for pid, a in scored.items():
        dominated = any(all(x >= y for x, y in zip(b, a)) and any(x > y for x, y in zip(b, a))
                        for other, b in scored.items() if other != pid)
        if not dominated:
            front.append(pid)
    return sorted(front, key=lambda pid: [-v for v in scored[pid]])


def _compatibility(logic, parts, refs, root):
    from S24.library.compatibility import BLOCKING, check_network, network_from_scenario_logic

    report = check_network(network_from_scenario_logic(json.loads(json.dumps(logic)), refs, parts=parts, root=root),
                           root=root)
    blocking = [f"{c.title}: {c.reason}" for c in report.checks if c.status in BLOCKING]
    flags = [f"{c.status}: {c.title}" for c in report.checks if c.status in FLAGGED]
    return blocking, flags


def run_study(inputs: Dict[str, Any], *, root: Optional[Path] = None, library_root: Optional[Path] = None,
              selected: Optional[Mapping[str, Sequence[str]]] = None, exclude: Sequence[str] = (),
              max_runs: int = 2000, seed: Optional[int] = 0, criteria: Sequence[Criterion] = DEFAULT_CRITERIA,
              cache: Optional[Dict[str, dict]] = None,
              progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, Any]:
    """Run a study on the scenario of ``inputs`` (the Run DES inputs, as in des_results.json)."""
    from S24.sysml.requirements import read_requirements

    root = Path(root) if root is not None else ROOT
    started = time.perf_counter()
    created = datetime.now(timezone.utc)
    scenario = scenario_of(inputs)
    sysml_file = root / "clean_database" / "sysml" / f"{scenario}.sysml"
    scenario_json = root / "clean_database" / "json" / scenario / f"{scenario}.json"
    parts = [str(p) for p in (inputs.get("sysml_active_nodes") or inputs.get("active_nodes") or [])]
    requirements = read_requirements(sysml_file)
    factors = build_factors(parts, requirements, root=library_root, selected=selected, exclude=exclude)
    levels = {t: f.candidates for t, f in factors.items()}
    enumerator, design = choose(levels, max_runs, seed)
    study: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "study_id": f"{created.strftime('%Y%m%dT%H%M%SZ')}-{scenario}",
        "scenario": {"name": scenario, "slug": scenario, "sysml_file": str(sysml_file.relative_to(root)).replace("\\", "/")},
        "engine": "isru",
        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "design": design,
        "factors": {t: f.to_dict() for t, f in factors.items() if len(f.candidates) + len(f.pruned) > 1},
        "fixed": {t: f.candidates[0] for t, f in factors.items() if len(f.candidates) == 1},
        "counts": {"all": count_all(factors), "after_static": count_kept(factors),
                   "blocked": 0, "run": 0, "from_cache": 0, "failed": 0},
        "criteria": [c.to_dict() for c in criteria],
        "runs": [],
        "pareto": [],
        "pareto_feasible": [],
        "errors": [],
        "warnings": [],
    }
    config = inputs.get("scenario_config") or {}
    config = json.loads(config) if isinstance(config, str) else config
    study["engine"] = (config.get("engine") or {}).get("mode", "isru")
    empty = [t for t, f in factors.items() if not f.candidates]
    if empty:
        study["errors"] = [f"{t}: no library model left for the study" for t in empty]
        study["duration_s"] = round(time.perf_counter() - started, 2)
        return study

    data = json.loads(scenario_json.read_text(encoding="utf-8")) if scenario_json.is_file() else {}
    logic = data.get("scenario_logic") or {}
    scenario_parts = {p.get("name"): p for p in data.get("parts", []) if p.get("name")}
    if not logic.get("instances"):
        # As Run DES (check_before_run): without placed modules, links are unknown.
        study["warnings"].append("Compatibility not checked: the scenario has no Urban Planning scenario logic "
                                 "(placed modules and routes), so no combination could be blocked.")
    total = min(study["counts"]["after_static"], max_runs)
    with ScenarioRunner(inputs, scenario, requirements, library_root=library_root,
                        scenario_root=root, cache=cache) as runner:
        for number, combination in enumerate(enumerator.combinations(levels), start=1):
            run: Dict[str, Any] = {"id": f"c{number:04d}", "models": combination}
            blocking, flags = (_compatibility(logic, scenario_parts, combination, library_root)
                               if logic.get("instances") else ([], []))
            run["compatibility"] = {"blocking": blocking, "flags": flags}
            if blocking:
                run["status"] = "blocked"
                study["counts"]["blocked"] += 1
            else:
                result = runner.run(combination)
                run.update(status=result.status, inputs_hash=result.inputs_hash, seconds=result.seconds,
                           moes=result.moes, requirements=result.requirements)
                if result.errors:
                    run["errors"] = result.errors
                study["counts"]["run"] += 1
                study["counts"]["from_cache"] += int(result.from_cache)
                study["counts"]["failed"] += int(result.status != "success")
                if result.status == "success":
                    run["criteria"] = {c.key: result.moes.get(c.moe) for c in criteria}
                    run["feasible"] = result.requirements.get("not_met", 0) == 0
            study["runs"].append(run)
            if progress:
                progress(number, total)

    scored = {r["id"]: [r["criteria"][c.key] for c in criteria] for r in study["runs"]
              if r["status"] == "success" and all(isinstance(r["criteria"].get(c.key), (int, float)) for c in criteria)}
    goals = [c.goal for c in criteria]
    study["pareto"] = pareto(scored, goals)
    feasible = {pid: v for pid, v in scored.items()
                if next(r for r in study["runs"] if r["id"] == pid).get("feasible")}
    study["pareto_feasible"] = pareto(feasible, goals)
    front, front_feasible = set(study["pareto"]), set(study["pareto_feasible"])
    for run in study["runs"]:
        if run["status"] == "success":
            run["pareto"] = run["id"] in front
            run["pareto_feasible"] = run["id"] in front_feasible
    study["duration_s"] = round(time.perf_counter() - started, 2)
    return study


def study_dir(scenario: str, root: Optional[Path] = None) -> Path:
    return (Path(root) if root is not None else ROOT) / "outputs" / "tradespace" / scenario


def load_cache(scenario: str, root: Optional[Path] = None) -> Dict[str, dict]:
    path = study_dir(scenario, root) / "cache.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write_study(study: Dict[str, Any], cache: Optional[Dict[str, dict]] = None,
                root: Optional[Path] = None) -> Path:
    """Write ``outputs/tradespace/<scenario>/<study_id>/study.json`` (and the scenario's run cache)."""
    folder = study_dir(study["scenario"]["slug"], root)
    path = folder / study["study_id"] / "study.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(study, indent=2), encoding="utf-8")
    if cache is not None:
        (folder / "cache.json").write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")
    return path
