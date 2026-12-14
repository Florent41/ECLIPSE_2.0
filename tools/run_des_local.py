"""Run the DES locally with the inputs of a saved run, as the Run DES workflow does.

    python tools/run_des_local.py outputs/scenarios/ISRU_Mission/des_results.json out.json
    python tools/run_des_local.py outputs/scenarios/ISRU_Mission/des_results.json out.json \
        --library RegolithRover=lunar-mobility-lab-lml-hauler-r-35 \
        --library HabitationModule=habitat-systems-co-hsc-surface-habitat-h-4 [--use-library-values]

The first argument is a des_results.json (its "inputs" are reused) or a plain
inputs file. With --library, the scenario settings that replace the library
values are listed; with --use-library-values, the library values are used
instead. The module files are read from clean_database/json/<scenario>/assets
as they are now. Results are written to the second argument only; the
workflow's output files are not touched.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("inputs", help="des_results.json of a previous run, or a DES inputs file")
    parser.add_argument("output", help="where to write the results")
    parser.add_argument("--library", action="append", default=[], metavar="PART=MODEL_ID",
                        help="library model placed in a part of the scenario (repeatable)")
    parser.add_argument("--use-library-values", action="store_true",
                        help="use the library values instead of the scenario settings that replace them")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    import os
    os.chdir(ROOT)
    from S24.DES_pipeline_version.scenario_runner import check_scenario_validity, run_scenario
    from S24.library.scenario_overrides import apply_library_values, find_overrides, format_overrides
    from S24.library.store import load_model

    data = json.loads(Path(args.inputs).read_text(encoding="utf-8"))
    inputs = data.get("inputs", data)

    models = {}
    for item in args.library:
        part, _, model_id = item.partition("=")
        models[part] = load_model(model_id)
    overrides = find_overrides(inputs, models) if models else []
    if models:
        print(format_overrides(overrides))
    if args.use_library_values:
        inputs = apply_library_values(inputs, models)

    messages = check_scenario_validity(inputs, raiseError=False)
    errors = [message for message in messages if message.startswith("[ERROR]")]
    result = {
        "written_at": int(time.time() * 1000),
        "inputs": inputs,
        "library_models": {part: model.record.model_id for part, model in models.items()},
        "library_values_used": args.use_library_values,
        "overrides": [item.to_dict() for item in overrides],
        "warnings": [message for message in messages if not message.startswith("[ERROR]")],
    }
    if errors:
        result.update(status="error", errors=errors)
    else:
        try:
            run_scenario(inputs)
        except Exception as exc:  # reported like the workflow does
            result.update(status="error", errors=[str(exc)], error_type=type(exc).__name__)
        else:
            result.update(status="success",
                          results=json.loads(Path("lunar_spaceport_results.json").read_text()),
                          log=json.loads(Path("lunar_spaceport_log.json").read_text()))
    for name in ("lunar_spaceport_results.json", "lunar_spaceport_log.json"):
        Path(name).unlink(missing_ok=True)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"{result['status']}: {output}")
    if result["status"] == "success":
        for key, value in result["results"]["MoEs"].items():
            print(f"  {key}: {value}")
    else:
        print("  " + "\n  ".join(result["errors"]))
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
