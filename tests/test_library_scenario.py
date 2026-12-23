import json
import shutil
import tempfile
import unittest
from pathlib import Path

from S24.library.scenario_overrides import apply_library_values, find_overrides
from S24.library.scenario_writer import apply_model_to_sysml, write_model_to_scenario
from S24.library.store import load_model, read_log

ROOT = Path(__file__).resolve().parents[1]
ROVER_ID = "lunar-mobility-lab-lml-hauler-r-35"
HABITAT_ID = "habitat-systems-co-hsc-surface-habitat-h-4"

SYSML = """package Test {
    part LSP1 {
        part RegolithRover {
            part RegolithRover_dims {
                attribute length = 5;
                attribute width = 3;
                attribute height = 3;
                attribute metersPerUnit = 1;
                attribute upAxis = "Z";
            }
            attribute batteryCapacity = 100;
            attribute maxCapacity = 5000;
            attribute energyPerKmPerKg = 3.4E-4;
            attribute hoursPerKm = 5;
            attribute batteryCharge = 100;

            // BEGIN AUTO CAD METADATA: RegolithRover
            attribute cadFormat = "STEP";
            attribute cadVolumeM3 = 29.6;
            // END AUTO CAD METADATA: RegolithRover

        }
    }
}
"""

DES_INPUTS = {
    "Rover_Energy_Consumption": 0.00034,
    "Rover_Travel_Time": 0.5,
    "scenario_config": json.dumps({
        "rovers": {
            "regolith": {"count": 2, "max_capacity_kg": 4000},
            "lox": {"count": 2, "max_capacity_kg": 4000},
            "capacity_by_flow_kg": {"regolith": 4000, "lox": 4000},
            "energy_kwh_per_km_per_kg": 0.00034,
            "flat_speed_kph": 2,
            "travel_time_hr_per_km": 0.5,
            "max_capacity_kg": 4000,
        },
        "regolith": {"rover_load_kg": 4000},
        "power": {
            "continuous_load_kw": {"habitation": None},
            "module_models": {"HabitationModule": {"mode": "average", "average_kw": 5}},
        },
    }),
}


class SysmlWriterTests(unittest.TestCase):
    def setUp(self):
        self.rover = load_model(ROVER_ID)

    def test_values_go_to_the_part_and_its_dims(self):
        text, report = apply_model_to_sysml(SYSML, self.rover, "RegolithRover")
        self.assertIn("attribute maxCapacity = 3500;", text)
        self.assertIn("attribute energyPerKmPerKg = 0.00028;", text)
        self.assertIn("attribute hoursPerKm = 3.3333;", text)
        self.assertIn("attribute length = 4.2;", text)
        self.assertIn("attribute batteryCharge = 100;", text)  # counters are not library values
        changes = {change.attribute: (change.old, change.new) for change in report.changes}
        self.assertEqual(changes["maxCapacity"], (5000, 3500))
        self.assertEqual(changes["RegolithRover_dims.length"], (5, 4.2))

    def test_cad_block_is_replaced_by_the_model_values(self):
        text, report = apply_model_to_sysml(SYSML, self.rover, "RegolithRover")
        self.assertNotIn('cadFormat = "STEP"', text)
        self.assertIn("attribute cadVolumeM3 = 9.8;", text)
        self.assertEqual(text.count("BEGIN AUTO CAD METADATA: RegolithRover"), 1)
        self.assertEqual(report.removed_cad, ["cadFormat"])

    def test_part_is_marked_and_writing_twice_changes_nothing(self):
        once, _ = apply_model_to_sysml(SYSML, self.rover, "RegolithRover")
        twice, report = apply_model_to_sysml(once, self.rover, "RegolithRover")
        self.assertIn(f"// LIBRARY MODEL: {ROVER_ID}@v1", once)
        self.assertIn(f'attribute libraryModel = "{ROVER_ID}@v1";', once)
        self.assertEqual(once, twice)
        self.assertTrue(all(change.old == change.new for change in report.changes))

    def test_output_still_parses(self):
        from S24.sysml.main_api import sysml_to_json_transformer
        text, _ = apply_model_to_sysml(SYSML, self.rover, "RegolithRover")
        data = sysml_to_json_transformer(verbose=0, sysml_text=text)
        rover = next(part for part in data["parts"] if part["name"] == "RegolithRover")
        self.assertEqual(rover["attributes"]["maxCapacity"], 3500)
        self.assertEqual(rover["dimensions"]["size_m"]["length"], 4.2)


class ScenarioFilesTests(unittest.TestCase):
    """Writes into a temporary copy of ISRU_Mission and of the library."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for relative in ("clean_database/sysml/ISRU_Mission.sysml",
                         "outputs/scenarios/ISRU_Mission/graph.json"):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        shutil.copytree(ROOT / "clean_database/json/ISRU_Mission", self.root / "clean_database/json/ISRU_Mission")
        shutil.copytree(ROOT / "clean_database/library", self.root / "clean_database/library",
                        ignore=shutil.ignore_patterns("log.jsonl"))

    def tearDown(self):
        self._tmp.cleanup()

    def _part(self, relative, name):
        document = json.loads((self.root / relative).read_text(encoding="utf-8"))
        parts = document.get("parts", document)
        if isinstance(parts, list):
            return next(part for part in parts if part.get("name") == name)
        return parts[name]

    def test_rover_values_reach_every_scenario_file(self):
        before = self._part("clean_database/json/ISRU_Mission/ISRU_Mission.json", "RegolithRover")
        write_model_to_scenario("ISRU_Mission", ROVER_ID, root=self.root)
        for relative in ("clean_database/json/ISRU_Mission/ISRU_Mission.json",
                         "outputs/scenarios/ISRU_Mission/graph.json"):
            part = self._part(relative, "RegolithRover")
            self.assertEqual(part["attributes"]["maxCapacity"], 3500)
            self.assertEqual(part["dimensions"]["size_m"]["length"], 4.2)
        asset = json.loads((self.root / "clean_database/json/ISRU_Mission/assets/RegolithRover.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(asset["attributes"]["hoursPerKm"], 3.3333)
        after = self._part("clean_database/json/ISRU_Mission/ISRU_Mission.json", "RegolithRover")
        self.assertEqual(after["transform"], before["transform"])  # placement kept
        self.assertEqual(read_log(self.root)[-1]["action"], "write_to_scenario")

    def test_other_parts_are_untouched(self):
        path = self.root / "clean_database/json/ISRU_Mission/assets/ISRUPlant.json"
        before = path.read_bytes()
        write_model_to_scenario("ISRU_Mission", HABITAT_ID, root=self.root)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self._part("clean_database/json/ISRU_Mission/ISRU_Mission.json",
                                    "HabitationModule")["attributes"]["constantPowerRate"], 4.2)


class OverrideTests(unittest.TestCase):
    def setUp(self):
        self.models = {"RegolithRover": load_model(ROVER_ID), "HabitationModule": load_model(HABITAT_ID)}

    def test_scenario_settings_that_replace_library_values(self):
        found = {(item.attribute, item.severity): item for item in find_overrides(DES_INPUTS, self.models)}
        self.assertEqual(set(found), {
            ("maxCapacity", "override"), ("maxCapacity", "conflict"), ("energyPerKmPerKg", "override"),
            ("hoursPerKm", "override"), ("constantPowerRate", "override")})
        self.assertEqual(found[("hoursPerKm", "override")].scenario_value, 0.5)
        self.assertEqual(found[("constantPowerRate", "override")].scenario_value, 5)

    def test_library_values_applied_leave_no_override(self):
        inputs = apply_library_values(DES_INPUTS, self.models)
        self.assertEqual(find_overrides(inputs, self.models), [])
        config = json.loads(inputs["scenario_config"])
        self.assertEqual(config["rovers"]["regolith"]["max_capacity_kg"], 3500)
        self.assertEqual(config["regolith"]["rover_load_kg"], 3500)
        self.assertAlmostEqual(config["rovers"]["flat_speed_kph"], 0.3, places=4)
        self.assertEqual(config["power"]["continuous_load_kw"]["habitation"], 4.2)
        self.assertNotIn("HabitationModule", config["power"]["module_models"])
        self.assertEqual(json.loads(DES_INPUTS["scenario_config"])["rovers"]["flat_speed_kph"], 2)  # input kept


if __name__ == "__main__":
    unittest.main()
