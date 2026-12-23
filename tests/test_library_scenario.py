import json
import shutil
import tempfile
import unittest
from pathlib import Path

from S24.library.scenario_overrides import apply_library_values, check_library_models, find_overrides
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
        self.assertIn(f"// LIBRARY MODEL: {self.rover.ref}", once)
        self.assertIn(f'attribute libraryModel = "{self.rover.ref}";', once)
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

    def test_the_scenario_sysml_is_not_changed(self):
        # User decision, Dec 23, 2026: each run updates the JSON, not the SysML.
        sysml = self.root / "clean_database/sysml/ISRU_Mission.sysml"
        before = sysml.read_bytes()
        report = write_model_to_scenario("ISRU_Mission", ROVER_ID, root=self.root)
        self.assertEqual(sysml.read_bytes(), before)
        self.assertNotIn(sysml, report.files)
        part = self._part("clean_database/json/ISRU_Mission/ISRU_Mission.json", "RegolithRover")
        self.assertEqual(part["metadata"]["libraryModel"], load_model(ROVER_ID).ref)
        # the SysML formula still gives the volume of the model's dimensions
        dims = part["dimensions"]["size_m"]
        self.assertAlmostEqual(part["attributes"]["RegolithRover_volume_m3"],
                               dims["length"] * dims["width"] * dims["height"], places=6)
        self.assertFalse(read_log(self.root)[-1]["sysml_written"])

    def test_write_sysml_also_writes_the_sysml_file(self):
        sysml = self.root / "clean_database/sysml/ISRU_Mission.sysml"
        write_model_to_scenario("ISRU_Mission", ROVER_ID, root=self.root, write_sysml=True)
        self.assertIn(f'libraryModel = "{load_model(ROVER_ID).ref}"', sysml.read_text(encoding="utf-8"))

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


BASELINE = "eclipse-baseline-isru-mission-{}-baseline"  # latest version
ISRU_MISSION_MODELS = {
    "ISRUPlant": BASELINE.format("isru-plant"),
    "ISRUExcavation": BASELINE.format("isru-excavation"),
    "LOXRover": BASELINE.format("lox-rover"),
    "SolarPowerSystem": BASELINE.format("solar-power-system"),
    "LaunchLandingZone": BASELINE.format("launch-and-landing-zone"),
    "PropellantDepot": BASELINE.format("propellant-depot"),
    "HabitationModule": HABITAT_ID,
    "RegolithRover": ROVER_ID,
}


class LibraryOnlyTests(unittest.TestCase):
    """Module values of a run come from the chosen library models only."""

    def test_every_isru_mission_part_has_a_complete_model(self):
        models, errors = check_library_models(list(ISRU_MISSION_MODELS), ISRU_MISSION_MODELS)
        self.assertEqual(errors, [])
        self.assertEqual(set(models), set(ISRU_MISSION_MODELS))

    def test_a_part_without_a_model_stops_the_run(self):
        chosen = {k: v for k, v in ISRU_MISSION_MODELS.items() if k != "LOXRover"}
        models, errors = check_library_models(list(ISRU_MISSION_MODELS), chosen)
        self.assertEqual(errors, ["LOXRover: no library model chosen."])
        self.assertNotIn("LOXRover", models)

    def test_a_model_of_another_type_or_unknown_part_is_refused(self):
        _, errors = check_library_models(["ISRUPlant", "Teleporter"], {"ISRUPlant": HABITAT_ID})
        self.assertTrue(errors[0].startswith("ISRUPlant: library model habitat-systems-co"))
        self.assertIn("is a HabitationModule", errors[0])
        self.assertTrue(errors[1].startswith("Teleporter: no library module type"))

    def test_a_model_missing_a_required_value_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "clean_database/library", root / "clean_database/library",
                            ignore=shutil.ignore_patterns("log.jsonl"))
            schema_path = root / "clean_database/library/schema/HabitationModule.json"
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            schema["attributes"].append({"name": "crewSize", "unit": "persons", "status": "to_provide",
                                         "category": "performances", "required": True,
                                         "description": "Crew housed."})
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            _, errors = check_library_models(["HabitationModule"], {"HabitationModule": HABITAT_ID}, root=root)
        self.assertEqual(len(errors), 1)
        self.assertIn("has no value for crewSize (persons)", errors[0])

    def test_every_model_value_replaces_the_page_setting(self):
        models, _ = check_library_models(list(ISRU_MISSION_MODELS), ISRU_MISSION_MODELS)
        page = {"scenario_config": json.dumps({
            "scenario": {"json_asset_root": "clean_database/json/ECLIPSE_Project/assets"},
            "rovers": {"regolith": {"max_capacity_kg": 4000}, "lox": {"max_capacity_kg": 4000},
                       "energy_kwh_per_km_per_kg": 0.001, "flat_speed_kph": 9, "slope_speed_penalty_per_deg": 0.9},
            "regolith": {"rover_load_kg": 1000, "plant_batch_kg": 10, "plant_input_capacity_kg": 10},
            "isru": {"processing_rate_kg_hr": 1, "conversion_efficiency": 0.5, "lox_storage_energy_kwh_per_kg_hr": 9},
            "power": {"supply": {"power_output_kw": 1, "battery_capacity_kwh": 1, "initial_battery_charge_kwh": 1},
                      "continuous_load_kw": {"habitation": 99, "landing_zone_utilities": 99},
                      "landing_zone_chilling_kw_per_kg": 9,
                      "module_models": {"LaunchLandingZone": {"mode": "average", "average_kw": 7},
                                        "ISRUPlant": {"mode": "average", "average_kw": 2},
                                        "RegolithRover_2": {"mode": "average", "average_kw": 1}}},
        })}
        self.assertTrue(find_overrides(page, models))
        inputs = apply_library_values(page, models, asset_root="clean_database/json/ISRU_Mission/assets")
        self.assertEqual(find_overrides(inputs, models), [])
        config = json.loads(inputs["scenario_config"])
        self.assertEqual(config["scenario"]["json_asset_root"], "clean_database/json/ISRU_Mission/assets")
        self.assertEqual(config["regolith"]["rover_load_kg"], 3500)  # payload = model capacity
        self.assertEqual(config["rovers"]["regolith"]["energy_kwh_per_km_per_kg"], 0.00028)
        self.assertEqual(config["rovers"]["lox"]["energy_kwh_per_km_per_kg"], 0.00034)
        self.assertAlmostEqual(config["rovers"]["lox"]["flat_speed_kph"], 0.2)
        self.assertEqual(config["rovers"]["lox"]["max_capacity_kg"], 5000)
        self.assertEqual(config["isru"]["processing_rate_kg_hr"], 1600)
        self.assertEqual(config["isru"]["conversion_efficiency"], 0.002527902017)
        self.assertEqual(config["power"]["supply"], {
            "power_output_kw": 100, "battery_capacity_kwh": 500, "initial_battery_charge_kwh": 500})
        self.assertEqual(config["power"]["continuous_load_kw"]["landing_zone_utilities"], 3)
        self.assertEqual(config["power"]["landing_zone_chilling_kw_per_kg"], 0.31)
        self.assertEqual(config["power"]["module_models"], {})  # power from the models only
        self.assertEqual(config["rovers"]["regolith"]["slope_speed_penalty_per_deg"], 0.05)
        self.assertEqual(config["rovers"]["lox"]["slope_speed_penalty_per_deg"], 0.05)
        self.assertEqual(config["regolith"]["plant_batch_kg"], 4000)
        self.assertEqual(config["regolith"]["plant_input_capacity_kg"], 20000)
        self.assertEqual(config["isru"]["lox_storage_energy_kwh_per_kg_hr"], 0.31)

    def test_an_old_version_without_a_new_required_value_is_refused(self):
        _, errors = check_library_models(["RegolithRover"], {"RegolithRover": ROVER_ID + "@v1"})
        self.assertEqual(len(errors), 1)
        self.assertIn("has no value for slopeSpeedPenaltyPerDeg", errors[0])


class RoverSettingTests(unittest.TestCase):
    def test_a_flow_setting_comes_before_the_shared_one(self):
        from S24.DES_pipeline_version.ISRU_DES_Model_V5_2_PV import _rover_setting
        config = {"rovers": {"lox": {"energy_kwh_per_km_per_kg": 2}, "energy_kwh_per_km_per_kg": 1,
                             "flat_speed_kph": 0.5}}
        self.assertEqual(_rover_setting(config, "lox", "energy_kwh_per_km_per_kg"), 2)
        self.assertEqual(_rover_setting(config, "regolith", "energy_kwh_per_km_per_kg"), 1)
        self.assertEqual(_rover_setting(config, "lox", "flat_speed_kph", 0.0), 0.5)
        self.assertEqual(_rover_setting(config, "lox", "travel_time_hr_per_km", 5), 5)


if __name__ == "__main__":
    unittest.main()
