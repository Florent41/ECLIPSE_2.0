"""One DES run per combination, on a throwaway copy of the scenario.

The scenario's SysML and JSON files are never written. Each chosen model is written into a
copy of the scenario's module assets, as Run DES does (``write_model_to_scenario``, without the
library log), and its values replace the scenario settings (``apply_library_values``). The
asset of a (part, model) pair is computed once per study and reused. Runs go one after the
other in one process: the engine writes ``lunar_spaceport_results.json`` in the working
directory, so parallel runs would overwrite each other.

Each run is identified by a hash of what it reads (DES inputs, module assets, requirements);
a run already in the cache is not run again.
"""

from __future__ import annotations

import contextlib
import copy
import gc
import hashlib
import io
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
RESULT_FILES = ("lunar_spaceport_results.json", "lunar_spaceport_log.json")
WORK_DIR = ROOT / "outputs" / "tradespace" / ".work"  # throwaway scenario copies (git-ignored)


@contextlib.contextmanager
def _in_repo(quiet: bool):
    """Run with the repository as working directory (the engine reads relative paths), output hidden if quiet."""
    previous = os.getcwd()
    os.chdir(ROOT)
    try:
        if quiet:  # the engine prints a lot, and its unfinished processes complain on stderr
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                yield
        else:
            yield
    finally:
        os.chdir(previous)


def run_des(inputs: Dict[str, Any], *, quiet: bool = False) -> Dict[str, Any]:
    """Check and run the DES on ``inputs`` (the page's Run DES inputs) as the workflow does.

    Returns ``{"status", "warnings", "results", "log"}`` on success, ``{"status": "error",
    "warnings", "errors"[, "error_type"]}`` otherwise. The engine's result files are removed.
    """
    from S24.DES_pipeline_version.scenario_runner import check_scenario_validity, run_scenario

    with _in_repo(quiet):
        messages = check_scenario_validity(inputs, raiseError=False)
        errors = [m for m in messages if m.startswith("[ERROR]")]
        out: Dict[str, Any] = {"warnings": [m for m in messages if not m.startswith("[ERROR]")]}
        if errors:
            out.update(status="error", errors=errors)
            return out
        try:
            run_scenario(inputs)
        except Exception as exc:  # reported like the workflow does
            out.update(status="error", errors=[str(exc)], error_type=type(exc).__name__)
        else:
            out.update(status="success",
                       results=json.loads(Path(RESULT_FILES[0]).read_text()),
                       log=json.loads(Path(RESULT_FILES[1]).read_text()))
        finally:
            for name in RESULT_FILES:
                Path(name).unlink(missing_ok=True)
            gc.collect()  # finish the engine's stopped processes while stderr is still hidden
    return out


def _hash(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


@dataclass
class RunResult:
    status: str  # success | error
    inputs_hash: str
    seconds: float = 0.0
    moes: Dict[str, Any] = field(default_factory=dict)
    requirements: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    from_cache: bool = False

    def to_cache(self) -> dict:
        return {"status": self.status, "seconds": self.seconds, "moes": self.moes,
                "requirements": self.requirements, "errors": self.errors}


def requirement_summary(checks) -> Dict[str, Any]:
    counts = {"met": 0, "not_met": 0, "no_output": 0}
    not_met = []
    for check in checks:
        status = check.status if check.status in counts else "no_output"  # unit_mismatch: no usable output
        counts[status] += 1
        if status == "not_met":
            not_met.append(check.requirement)
    return {**counts, "not_met_ids": not_met}


class ScenarioRunner:
    """Runs combinations of library models on one scenario (``inputs``: the Run DES inputs)."""

    def __init__(self, inputs: Dict[str, Any], scenario: str, requirements, *,
                 library_root: Optional[Path] = None, scenario_root: Optional[Path] = None,
                 cache: Optional[Dict[str, dict]] = None):
        from S24.library.scenario_writer import scenario_paths

        self.inputs = copy.deepcopy(inputs)
        self.scenario = scenario
        self.requirements = requirements
        self.library_root = Path(library_root) if library_root is not None else ROOT
        self.cache = cache if cache is not None else {}
        # Inside the repository: the engine refuses an asset folder outside it (ImportUtility).
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        self._tmp = tempfile.TemporaryDirectory(prefix="study-", dir=WORK_DIR, ignore_cleanup_errors=True)
        self.work = Path(self._tmp.name)
        source = scenario_paths(scenario, scenario_root or ROOT)
        copy_paths = scenario_paths(scenario, self.work)
        copy_paths["sysml"].parent.mkdir(parents=True)
        shutil.copy2(source["sysml"], copy_paths["sysml"])
        self.pristine = source["assets"]
        shutil.copytree(self.pristine, copy_paths["assets"])  # where each model is written, once
        self.model_assets = copy_paths["assets"]
        self.run_assets = self.work / "run_assets"  # what the engine reads, rewritten for each run
        shutil.copytree(self.pristine, self.run_assets)
        self._assets: Dict[tuple, dict] = {}
        self._models: Dict[str, Any] = {}
        self._requirements_hash = _hash([getattr(r, "to_dict", lambda: r)() for r in requirements])

    def close(self):
        self._tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def model(self, ref: str):
        from S24.library.store import load_model

        if ref not in self._models:
            self._models[ref] = load_model(ref, self.library_root)
        return self._models[ref]

    def asset(self, part: str, ref: str) -> dict:
        """The module asset of ``part`` with ``ref`` written into it (from the scenario's own asset)."""
        from S24.library.scenario_writer import write_model_to_scenario

        key = (part, ref)
        if key not in self._assets:
            target = self.model_assets / f"{part}.json"
            shutil.copy2(self.pristine / f"{part}.json", target)
            with contextlib.redirect_stdout(io.StringIO()):  # the SysML parser's warnings
                write_model_to_scenario(self.scenario, ref, part=part, root=self.work,
                                        library_root=self.library_root, log=False)
            self._assets[key] = json.loads(target.read_text(encoding="utf-8"))
        return self._assets[key]

    def _write_run_assets(self, combination: Dict[str, str]) -> Dict[str, Any]:
        assets = {}
        for path in self.pristine.glob("*.json"):
            name = path.stem
            data = (copy.deepcopy(self.asset(name, combination[name])) if name in combination
                    else json.loads(path.read_text(encoding="utf-8")))
            assets[name] = data
        # As run_des.yml (normalize_des_asset_attributes): the plant takes the excavation energy coefficient.
        plant, excavation = assets.get("ISRUPlant"), assets.get("ISRUExcavation")
        if plant is not None and excavation is not None:
            plant_attrs = plant.setdefault("attributes", {})
            coeff = (excavation.get("attributes") or {}).get("excavationEnergyCoeff")
            if "excavationEnergyCoeff" not in plant_attrs and coeff is not None:
                plant_attrs["excavationEnergyCoeff"] = coeff
        for name, data in assets.items():
            (self.run_assets / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        return assets

    def run(self, combination: Dict[str, str]) -> RunResult:
        from S24.library.scenario_overrides import apply_library_values
        from S24.sysml.requirements import check_results

        assets = self._write_run_assets(combination)
        models = {part: self.model(ref) for part, ref in combination.items()}
        inputs = apply_library_values(self.inputs, models, asset_root=str(self.run_assets))
        hashed = copy.deepcopy(inputs)
        config = json.loads(hashed["scenario_config"]) if isinstance(hashed.get("scenario_config"), str) \
            else hashed.get("scenario_config") or {}
        config.get("scenario", {}).pop("json_asset_root", None)  # a temporary path, different each study
        hashed["scenario_config"] = config
        key = _hash({"inputs": hashed, "assets": assets, "requirements": self._requirements_hash})
        if key in self.cache:
            cached = self.cache[key]
            return RunResult(inputs_hash=key, from_cache=True, **{k: cached.get(k) for k in
                             ("status", "seconds", "moes", "requirements")}, errors=cached.get("errors") or [])
        start = time.perf_counter()
        out = run_des(inputs, quiet=True)
        seconds = round(time.perf_counter() - start, 3)
        if out["status"] == "success":
            results = out["results"]
            result = RunResult("success", key, seconds, moes=dict(results.get("MoEs") or {}),
                               requirements=requirement_summary(check_results(self.requirements, results)))
        else:
            result = RunResult("error", key, seconds, errors=list(out.get("errors") or []))
        self.cache[key] = result.to_cache()
        return result
