"""A study requested from the page: read the request, run the study, write the answer.

The page writes ``outputs/tradespace/inbox/<request_id>.json`` and starts run_tradespace.yml
with the request id only (a workflow_dispatch input is too small for the whole request):

    {
      "request_id": "ISRU_Mission-1798500000000-ab12",
      "scenario": "ISRU_Mission",
      "inputs": {...},                      # optional: Run DES inputs; default: the scenario's last Run DES
      "selected": {"SolarPowerSystem": ["helio-lunar-hl-150", "..."]},   # optional, per type
      "exclude": ["photon-basin-pb-300"],   # optional
      "criteria": [{"moe": "Total_LOX_Delivered_kg", "goal": "max"},
                   {"moe": "Total_System_Demand_kWh", "goal": "min"}],   # optional
      "max_runs": 2000, "seed": 0           # optional
    }

The study goes to ``outputs/tradespace/<scenario>/<study_id>/study.json`` (with the scenario's run
cache), and the answer to ``outputs/tradespace/inbox/<request_id>.result.json``, which the page
reads: ``{"request_id", "status": "success" | "error", "study", "counts", "messages"}``. The
request file is removed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from S24.tradespace.runner import ROOT
from S24.tradespace.study import DEFAULT_CRITERIA, Criterion, load_cache, run_study, write_study

REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
SCENARIO = re.compile(r"[A-Za-z0-9_-]{1,100}")
MAX_RUNS = 5000  # about 0.5 s a run: 40 min, within the workflow's time limit


class RequestError(ValueError):
    pass


def inbox_dir(root: Optional[Path] = None) -> Path:
    return (Path(root) if root is not None else ROOT) / "outputs" / "tradespace" / "inbox"


def _criteria(items) -> list:
    if not items:
        return list(DEFAULT_CRITERIA)
    if not isinstance(items, list) or len(items) != 2:
        raise RequestError("criteria: give two criteria, each {moe, goal}")
    out = []
    for item in items:
        if not isinstance(item, dict) or not re.fullmatch(r"[A-Za-z0-9_]+", str(item.get("moe", ""))):
            raise RequestError(f"criteria: invalid criterion {item!r}")
        try:
            out.append(Criterion.parse(f"{item['moe']}:{item.get('goal', 'max')}"))
        except ValueError as exc:
            raise RequestError(str(exc)) from exc
    keys = {c.key: c for c in DEFAULT_CRITERIA}
    # keep the short keys and labels of the default criteria when they are asked for
    return [next((d for d in keys.values() if d.moe == c.moe and d.goal == c.goal), c) for c in out]


def read_request(request_id: str, root: Optional[Path] = None) -> Dict[str, Any]:
    if not REQUEST_ID.fullmatch(request_id or ""):
        raise RequestError(f"invalid request id: {request_id!r}")
    path = inbox_dir(root) / f"{request_id}.json"
    if not path.is_file():
        raise RequestError(f"no request file {path.relative_to(Path(root) if root else ROOT)}")
    request = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(request, dict):
        raise RequestError("the request is not a JSON object")
    return request


def study_inputs(request: Dict[str, Any], root: Optional[Path] = None) -> Dict[str, Any]:
    """The Run DES inputs of the request, or of the scenario's last Run DES."""
    scenario = str(request.get("scenario") or "")
    if not SCENARIO.fullmatch(scenario):
        raise RequestError(f"invalid scenario: {scenario!r}")
    inputs = request.get("inputs")
    if not inputs:
        path = (Path(root) if root is not None else ROOT) / "outputs" / "scenarios" / scenario / "des_results.json"
        if not path.is_file():
            raise RequestError(f"{scenario}: no Run DES yet, run it once before a study (its settings are used)")
        inputs = json.loads(path.read_text(encoding="utf-8")).get("inputs") or {}
    if not isinstance(inputs, dict) or not (inputs.get("sysml_active_nodes") or inputs.get("active_nodes")):
        raise RequestError(f"{scenario}: the Run DES inputs have no active modules")
    return inputs


def run_request(request_id: str, root: Optional[Path] = None, *, progress=None) -> Dict[str, Any]:
    """Run the requested study and write the answer; always returns (and writes) an answer."""
    root = Path(root) if root is not None else ROOT
    answer: Dict[str, Any] = {"request_id": request_id, "status": "error", "study": None, "counts": None,
                              "messages": []}
    request_path = inbox_dir(root) / f"{request_id}.json"
    try:
        request = read_request(request_id, root)
        inputs = study_inputs(request, root)
        max_runs = int(request.get("max_runs") or 2000)
        if not 1 <= max_runs <= MAX_RUNS:
            raise RequestError(f"max_runs must be between 1 and {MAX_RUNS}")
        selected = request.get("selected") or None
        if selected is not None and not (isinstance(selected, dict)
                                         and all(isinstance(v, list) for v in selected.values())):
            raise RequestError("selected: give {module type: [model ids]}")
        exclude = request.get("exclude") or []
        cache = load_cache(request["scenario"], root)
        study = run_study(inputs, root=root, selected=selected, exclude=[str(x) for x in exclude],
                          max_runs=max_runs, seed=int(request.get("seed") or 0),
                          criteria=_criteria(request.get("criteria")), cache=cache, progress=progress)
        study["request_id"] = request_id
        path = write_study(study, cache, root)
        answer.update(status="error" if study["errors"] else "success",
                      study=str(path.relative_to(root)).replace("\\", "/"),
                      study_id=study["study_id"], counts=study["counts"],
                      messages=list(study["errors"]) + list(study["warnings"]))
    except RequestError as exc:
        answer["messages"].append(str(exc))
    except Exception as exc:  # the page must always get an answer
        answer["messages"].append(f"{type(exc).__name__}: {exc}")
    if REQUEST_ID.fullmatch(request_id or ""):
        result_path = inbox_dir(root) / f"{request_id}.result.json"
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps(answer, indent=2) + "\n", encoding="utf-8")
        request_path.unlink(missing_ok=True)
    return answer


def main(argv=None) -> int:
    import sys

    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m S24.tradespace.request <request_id>")
        return 2
    answer = run_request(args[0], progress=lambda done, total: done % 25 == 0 and print(f"  {done}/{total}",
                                                                                         flush=True))
    print(json.dumps(answer, indent=2))
    return 0 if answer["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
