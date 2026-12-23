"""Query the library for rover models, then run the generic DES engine once per model.

Plan step d demo: the same haul line (Excavator -> Silo, one rover) is simulated
with each library model that meets the constraints, and the results are
printed side by side. Only the model assignment changes between runs.

    python -X utf8 tools/compare_rover_models.py RegolithRover "maxCapacity >= 3000"
    python -X utf8 tools/compare_rover_models.py RegolithRover --hours 48 --distance 2.5
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from S24.DES_pipeline_version.generic_scenario import run_generic_scenario  # noqa: E402
from S24.library.query import query  # noqa: E402

ROVER_EQUATIONS = (
    "{flow}Out = min({flow}In, RoverCapacity)\n"
    "TravelTime = Distance * hoursPerKm\n"
    "EnergyConsumed = Distance * CargoMass * energyPerKmPerKg"
)


def haul_scenario(rover_type: str, model_ref: str, hours: float, distance_km: float, flow: str):
    """One source that always has cargo, one silo, one rover with the given library model."""
    return {
        "active_nodes": [],
        "scenario_config": {
            "engine": {"mode": "generic", "schema_version": 1},
            "scenario": {"library_repo_root": str(ROOT)},
            "simulation": {"duration_hr": hours},
            "power": {"ignore_power": True},
            "scenario_builder": {
                "instances": [{"id": "Source_1", "type": "Source"}, {"id": "Silo_1", "type": "Silo"}],
                "resource_routes": [{
                    "id": "haul", "flow": flow, "unit": "kg", "rover_type": rover_type,
                    "rover_id": "Rover_1", "from": "Source_1", "to": "Silo_1", "distance_km": distance_km,
                }],
                "module_equations": {
                    "Source": f"{flow}Out = Requested{flow}\nProcessingTime = 0",
                    "Silo": f"{flow}Stored = {flow}Stored + {flow}In",
                    rover_type: ROVER_EQUATIONS.format(flow=flow),
                },
                "model_assignments": {"Rover_1": model_ref},
            },
        },
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("rover_type", help="e.g. RegolithRover")
    parser.add_argument("constraints", nargs="*", help='e.g. "maxCapacity >= 3000"')
    parser.add_argument("--hours", type=float, default=48.0, help="simulated duration (default 48 h)")
    parser.add_argument("--distance", type=float, default=1.0, help="one-way distance in km (default 1)")
    parser.add_argument("--flow", default="Regolith", help="carried resource (default Regolith)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    candidates = query(args.rover_type, args.constraints)
    if not candidates:
        print(f"No {args.rover_type} model meets: {', '.join(args.constraints) or '(no constraint)'}")
        return 1
    print(f"Haul line: {args.distance:g} km one way, {args.hours:g} h, power ignored. "
          f"{len(candidates)} model(s) meet the constraints.\n")
    header = f"{'rank':<5}{'model':<42}{'capacity kg':>12}{'h/km':>8}{'trips':>7}{'delivered kg':>14}{'energy kWh':>12}{'kWh/t':>8}"
    print(header)
    print("-" * len(header))
    with tempfile.TemporaryDirectory() as tmp:
        for rank, candidate in enumerate(candidates, start=1):
            options = haul_scenario(args.rover_type, candidate.ref, args.hours, args.distance, args.flow)
            results = run_generic_scenario(options, asset_root=Path(tmp),
                                           results_path=Path(tmp) / "results.json",
                                           log_path=Path(tmp) / "log.json")
            rover = results["Rovers"]["Rover_1"]
            delivered = rover["Delivered"].get(args.flow, 0.0)
            energy = rover["Energy_Consumed_kWh"]
            per_tonne = energy / (delivered / 1000.0) if delivered else float("nan")
            capacity = candidate.model.value("maxCapacity")
            speed = candidate.model.value("hoursPerKm")
            print(f"{rank:<5}{rover['Model']:<42}{capacity.value if capacity else '-':>12}"
                  f"{speed.value if speed else '-':>8}{rover['Trips']:>7}{delivered:>14,.0f}"
                  f"{energy:>12.2f}{per_tonne:>8.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
