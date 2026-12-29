"""Command line: run a tradespace study on the scenario of a saved Run DES.

    python -X utf8 -m S24.tradespace outputs/scenarios/ISRU_Mission/des_results.json
    python -X utf8 -m S24.tradespace inputs.json --select SolarPowerSystem=helio-lunar-hl-150,photon-basin-pb-300 \
        --x Total_LOX_Produced_kg:max --y Total_System_Demand_kWh:min --max-runs 500

The first argument is a des_results.json (its "inputs" are used) or a plain inputs file. The
study is written to outputs/tradespace/<scenario>/<study_id>/study.json, with the run cache of
the scenario next to it (outputs/tradespace/<scenario>/cache.json).
"""

import argparse
import json
import sys
from pathlib import Path

from S24.tradespace.study import DEFAULT_CRITERIA, Criterion, load_cache, run_study, scenario_of, write_study


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m S24.tradespace", description=__doc__.split("\n\n")[0])
    parser.add_argument("inputs", help="des_results.json of a Run DES, or a DES inputs file")
    parser.add_argument("--select", action="append", default=[], metavar="TYPE=MODEL[,MODEL...]",
                        help="models kept for a module type (model_id or model_id@vN); repeatable")
    parser.add_argument("--exclude", action="append", default=[], metavar="MODEL", help="model left out; repeatable")
    parser.add_argument("--max-runs", type=int, default=2000, help="above this, a random sample (default 2000)")
    parser.add_argument("--seed", type=int, default=0, help="seed of the sample")
    parser.add_argument("--x", help="first criterion, MoE:max|min (default Total_LOX_Delivered_kg:max)")
    parser.add_argument("--y", help="second criterion (default Total_System_Demand_kWh:min)")
    parser.add_argument("--no-cache", action="store_true", help="run every combination again")
    parser.add_argument("--out", help="write the study here instead of outputs/tradespace/...")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    data = json.loads(Path(args.inputs).read_text(encoding="utf-8"))
    inputs = data.get("inputs", data)
    selected = {}
    for item in args.select:
        module_type, _, models = item.partition("=")
        selected[module_type] = [m for m in models.split(",") if m]
    criteria = list(DEFAULT_CRITERIA)
    if args.x:
        criteria[0] = Criterion.parse(args.x)
    if args.y:
        criteria[1] = Criterion.parse(args.y)
    scenario = scenario_of(inputs)
    cache = {} if args.no_cache else load_cache(scenario)

    def progress(done, total):
        if done % 25 == 0 or done == total:
            print(f"  {done}/{total}", flush=True)

    study = run_study(inputs, selected=selected or None, exclude=args.exclude, max_runs=args.max_runs,
                      seed=args.seed, criteria=criteria, cache=cache, progress=progress)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(study, indent=2), encoding="utf-8")
    else:
        path = write_study(study, cache)
    counts = study["counts"]
    print(f"{study['study_id']}: {counts['all']} combinations, {counts['after_static']} after static requirements, "
          f"{counts['blocked']} blocked, {counts['run']} run ({counts['from_cache']} from cache, "
          f"{counts['failed']} failed) in {study['duration_s']} s")
    for message in study["errors"]:
        print(f"  ERROR {message}")
    for message in study["warnings"]:
        print(f"  WARNING {message}")
    for t, factor in study["factors"].items():
        for item in factor["pruned"]:
            print(f"  left out {item['ref']}: {'; '.join(item['reasons'])}")
    runs = {r["id"]: r for r in study["runs"]}
    keys = [c["key"] for c in study["criteria"]]
    for label, ids in (("Pareto front", study["pareto"]), ("Pareto front, feasible", study["pareto_feasible"])):
        print(f"{label} ({', '.join(keys)}):")
        for pid in ids:
            run = runs[pid]
            models = ", ".join(ref.split("@")[0] for t, ref in run["models"].items() if t in study["factors"])
            print(f"  {pid} {[run['criteria'][k] for k in keys]} feasible={run['feasible']}: {models}")
    print(f"written: {path}")
    return 0 if not study["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
