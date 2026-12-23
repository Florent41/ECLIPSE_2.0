"""Plan step d: query the library, and choose a library model per module in the generic engine.

Everything runs against a temporary library filled from examples/submissions:
  A  lunar-mobility-lab-lml-hauler-r-35   RegolithRover  3500 kg, 3.3333 h/km, 0.00028 kWh/km/kg
  C  regolith-haulage-inc-rhi-mule-m-50   RegolithRover  5000 kg, 1 h/km,      0.00035 kWh/km/kg
  B  habitat-systems-co-hsc-surface-habitat-h-4  HabitationModule  4.2 kW
"""

import tempfile
import unittest
from pathlib import Path

from S24.DES_pipeline_version.generic_scenario import (
    compile_scenario,
    run_generic_scenario,
    validate_generic_scenario,
)
from S24.library.query import Constraint, ConstraintRanker, query
from S24.library.records import LibraryFormatError
from S24.library.store import store_file

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "submissions"
ROVER_A = "lunar-mobility-lab-lml-hauler-r-35"
ROVER_C = "regolith-haulage-inc-rhi-mule-m-50"
HABITAT = "habitat-systems-co-hsc-surface-habitat-h-4"
T1 = "2026-12-14T10:00:00Z"
T2 = "2026-12-15T10:00:00Z"


class _LibraryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        schema_src = ROOT / "clean_database" / "library" / "schema"
        schema_dst = self.root / "clean_database" / "library" / "schema"
        schema_dst.mkdir(parents=True)
        for file in schema_src.glob("*.json"):
            (schema_dst / file.name).write_bytes(file.read_bytes())
        for name in ("lunar_mobility_lab_rover_exact.csv",
                     "regolith_haulage_inc_rover_exact.csv",
                     "habitat_systems_co_habitat_exact.yaml"):
            _, result = store_file(EXAMPLES / name, received_at=T1, root=self.root)
            self.assertIsNotNone(result, name)

    def tearDown(self):
        self._tmp.cleanup()


class QueryTests(_LibraryCase):
    def test_constraint_parsing(self):
        c = Constraint.parse("maxCapacity >= 4000 kg")
        self.assertEqual((c.attribute, c.op, c.value, c.unit), ("maxCapacity", ">=", 4000.0, "kg"))
        self.assertEqual(Constraint.parse("hoursPerKm<=2").op, "<=")
        with self.assertRaises(LibraryFormatError):
            Constraint.parse("maxCapacity about 4000")

    def test_filters_by_module_type(self):
        rovers = [c.ref for c in query("RegolithRover", root=self.root)]
        self.assertEqual(sorted(rovers), [f"{ROVER_A}@v1", f"{ROVER_C}@v1"])
        self.assertEqual([c.ref for c in query("HabitationModule", root=self.root)], [f"{HABITAT}@v1"])
        self.assertEqual(query("SolarArray", root=self.root), [])

    def test_constraints_keep_only_matching_models(self):
        result = query("RegolithRover", ["maxCapacity >= 5000"], root=self.root)
        self.assertEqual([c.ref for c in result], [f"{ROVER_C}@v1"])
        result = query("RegolithRover", ["maxCapacity >= 3000", "hoursPerKm <= 4"], root=self.root)
        self.assertEqual(len(result), 2)
        self.assertEqual(query("RegolithRover", ["maxCapacity > 6000"], root=self.root), [])

    def test_failing_models_are_ranked_below_with_reasons(self):
        result = query("RegolithRover", ["maxCapacity >= 5000", "batteryCapacity >= 100"],
                       include_failing=True, root=self.root)
        self.assertEqual([c.ref for c in result], [f"{ROVER_C}@v1", f"{ROVER_A}@v1"])
        self.assertEqual([c.score for c in result], [1.0, 0.5])
        self.assertTrue(result[0].satisfied)
        self.assertFalse(result[1].satisfied)
        self.assertIn("✗ maxCapacity = 3500 kg", result[1].reasons[0])
        self.assertIn("margin 50 kWh", result[0].reasons[1])

    def test_missing_attribute_and_wrong_unit_fail(self):
        result = query("RegolithRover", ["topSpeed >= 1"], include_failing=True, root=self.root)
        self.assertTrue(all("not given by this model" in c.reasons[0] for c in result))
        result = query("RegolithRover", ["maxCapacity >= 3 t"], include_failing=True, root=self.root)
        self.assertTrue(all(not c.satisfied for c in result))

    def test_latest_version_by_default_all_versions_on_request(self):
        updated = self.root / "rover_v2.csv"
        text = (EXAMPLES / "lunar_mobility_lab_rover_exact.csv").read_text(encoding="utf-8")
        updated.write_text(text.replace("maxCapacity,kg,3500", "maxCapacity,kg,5200"), encoding="utf-8")
        store_file(updated, received_at=T2, root=self.root)
        latest = query("RegolithRover", ["maxCapacity >= 5000"], root=self.root)
        self.assertEqual(sorted(c.ref for c in latest), [f"{ROVER_A}@v2", f"{ROVER_C}@v1"])
        every = query("RegolithRover", all_versions=True, root=self.root)
        self.assertEqual(sorted(c.ref for c in every), [f"{ROVER_A}@v1", f"{ROVER_A}@v2", f"{ROVER_C}@v1"])

    def test_custom_ranker_replaces_default(self):
        class FastestFirst(ConstraintRanker):
            name = "fastest"

            def rank(self, module_type, constraints, candidates):
                candidates = super().rank(module_type, constraints, candidates)
                return sorted(candidates, key=lambda c: c.model.value("hoursPerKm").value)

        result = query("RegolithRover", ranker=FastestFirst(), root=self.root)
        self.assertEqual(result[0].ref, f"{ROVER_C}@v1")


ROVER_EQUATIONS = (
    "RegolithOut = min(RegolithIn, RoverCapacity)\n"
    "TravelTime = Distance * hoursPerKm\n"
    "EnergyConsumed = Distance * CargoMass * energyPerKmPerKg"
)


class GenericEngineModelTests(_LibraryCase):
    """Two identical lines, each served by its own RegolithRover; only the model differs."""

    def setUp(self):
        super().setUp()
        self.assets = self.root / "assets"
        self.assets.mkdir()

    def _options(self, assignments=None, *, ignore_power=True, habitat_model=None):
        instances = [
            {"id": "Excavator_1", "type": "Excavator"},
            {"id": "Excavator_2", "type": "Excavator"},
            {"id": "Silo_1", "type": "Silo"},
            {"id": "Silo_2", "type": "Silo"},
        ]
        if habitat_model is not None:
            instances += [
                {"id": "Habitat_1", "type": "HabitationModule", "model": habitat_model},
                {"id": "SolarArray_1", "type": "SolarArray"},
            ]
        routes = [
            {"id": f"line_{n}", "flow": "Regolith", "unit": "kg", "rover_type": "RegolithRover",
             "rover_id": f"Rover_{n}", "from": f"Excavator_{n}", "to": f"Silo_{n}", "distance_km": 1.0}
            for n in (1, 2)
        ]
        builder = {
            "instances": instances,
            "resource_routes": routes,
            "sysml_interfaces": [
                {"flow": "Power", "from_instances": ["SolarArray_1"], "to_instances": ["Habitat_1"]}
            ] if habitat_model is not None else [],
            "module_equations": {
                "Excavator": "RegolithOut = RequestedRegolith\nProcessingTime = 0",
                "Silo": "RegolithStored = RegolithStored + RegolithIn",
                "SolarArray": "PowerOut = powerOutput",
                "HabitationModule": "",
                "RegolithRover": ROVER_EQUATIONS,
            },
        }
        if assignments is not None:
            builder["model_assignments"] = assignments
        scenario = {
            "engine": {"mode": "generic", "schema_version": 1},
            "scenario": {"library_repo_root": str(self.root)},
            "simulation": {"duration_hr": 21.0},  # one hour past the 10th 2-h round trip
            "rovers": {"max_capacity_kg": 10.0, "capacity_by_flow_kg": {"Regolith": 10.0},
                       "travel_time_hr_per_km": 0.5, "energy_kwh_per_km_per_kg": 0.01},
            "power": {"ignore_power": ignore_power, "management_dt_hr": 0.5, "module_models": {},
                      "supply": {"power_output_kw": 50.0, "battery_capacity_kwh": 100.0,
                                 "initial_battery_charge_kwh": 50.0}},
            "scenario_builder": builder,
        }
        return {"active_nodes": [], "scenario_config": scenario}

    def _run(self, options):
        return run_generic_scenario(options, asset_root=self.assets,
                                    results_path=self.root / "results.json",
                                    log_path=self.root / "log.json")

    def test_without_assignment_rovers_use_shared_settings(self):
        rovers = self._run(self._options())["Rovers"]
        for rover in rovers.values():
            self.assertEqual(rover["Model"], "")
            self.assertAlmostEqual(rover["Delivered"]["Regolith"] / rover["Trips"], 10.0)
        self.assertEqual(rovers["Rover_1"]["Trips"], rovers["Rover_2"]["Trips"])

    def test_each_rover_runs_with_its_model_values(self):
        results = self._run(self._options({"Rover_1": f"{ROVER_A}@v1", "Rover_2": ROVER_C}))
        a, c = results["Rovers"]["Rover_1"], results["Rovers"]["Rover_2"]
        self.assertEqual(a["Model"], f"{ROVER_A}@v1")
        self.assertEqual(c["Model"], f"{ROVER_C}@v1")  # a bare id resolves to the latest version
        self.assertEqual(results["Library_Models"], {"Rover_1": f"{ROVER_A}@v1", "Rover_2": f"{ROVER_C}@v1"})
        # Payload per trip = the model's maxCapacity, not the shared 10 kg.
        self.assertAlmostEqual(a["Delivered"]["Regolith"] / a["Trips"], 3500.0)
        self.assertAlmostEqual(c["Delivered"]["Regolith"] / c["Trips"], 5000.0)
        # Round trip of 2 km: 6.67 h at 3.3333 h/km, 2 h at 1 h/km, over 21 h.
        self.assertEqual(a["Trips"], 3)
        self.assertEqual(c["Trips"], 10)
        # Energy per trip = 1 km x cargo x the model's energyPerKmPerKg (return trip empty).
        self.assertAlmostEqual(a["Energy_Consumed_kWh"] / a["Trips"], 3500 * 0.00028)
        self.assertAlmostEqual(c["Energy_Consumed_kWh"] / c["Trips"], 5000 * 0.00035)

    def test_swapping_models_swaps_results(self):
        first = self._run(self._options({"Rover_1": ROVER_A, "Rover_2": ROVER_C}))["Rovers"]
        swapped = self._run(self._options({"Rover_1": ROVER_C, "Rover_2": ROVER_A}))["Rovers"]
        self.assertEqual(first["Rover_1"]["Delivered"], swapped["Rover_2"]["Delivered"])
        self.assertEqual(first["Rover_2"]["Trips"], swapped["Rover_1"]["Trips"])

    def test_query_result_feeds_the_engine(self):
        best = query("RegolithRover", ["maxCapacity >= 4000"], root=self.root)[0]
        results = self._run(self._options({"Rover_1": best.ref, "Rover_2": best.ref}))
        self.assertEqual({r["Model"] for r in results["Rovers"].values()}, {f"{ROVER_C}@v1"})

    def test_module_instance_model_sets_attributes_and_power(self):
        options = self._options(ignore_power=False, habitat_model=f"{HABITAT}@v1")
        blueprint = compile_scenario(options, asset_root=self.assets)
        habitat = blueprint.modules["Habitat_1"]
        self.assertEqual(habitat.model_ref, f"{HABITAT}@v1")
        self.assertAlmostEqual(habitat.attributes["constantPowerRate"], 4.2)
        self.assertNotIn("HabitationModule_dims.length", habitat.attributes)
        results = self._run(options)
        self.assertEqual(results["Modules"]["Habitat_1"]["Model"], f"{HABITAT}@v1")
        self.assertAlmostEqual(results["Modules"]["Habitat_1"]["Energy_Consumed_kWh"], 4.2 * 21.0)

    def test_wrong_type_unknown_target_and_unknown_model_are_reported(self):
        cases = {
            "is a HabitationModule": {"Rover_1": HABITAT},
            "unknown module or rover": {"Rover_9": ROVER_A},
            "no model": {"Rover_1": "no-such-model"},
            "no version": {"Rover_1": f"{ROVER_A}@v7"},
        }
        for expected, assignments in cases.items():
            with self.subTest(expected):
                messages = validate_generic_scenario(self._options(assignments), raise_error=False,
                                                     asset_root=self.assets)
                errors = [m for m in messages if m.startswith("[ERROR]")]
                self.assertEqual(len(errors), 1, messages)
                self.assertIn(expected, errors[0])


if __name__ == "__main__":
    unittest.main()
