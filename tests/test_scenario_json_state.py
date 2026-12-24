"""Step 2 of the target pipeline: the scenario JSON keeps what the SysML does not hold.

Run Graph rebuilds the scenario JSON from the SysML; it must keep the placement,
the Urban Planning and scenario logic sections, the chosen library models and
the CAD values. The scenario CAD step writes into the JSON, not the SysML.
"""

import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from S24.pipeline.scenario_state import carry_part_state

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = "ISRU_Mission"
ROVER_MODEL = "lunar-mobility-lab-lml-hauler-r-35@v2"


class ScenarioCopy(unittest.TestCase):
    """A temporary copy of the library and of the ISRU_Mission scenario files."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(ROOT / "clean_database/library", self.root / "clean_database/library",
                        ignore=shutil.ignore_patterns("log.jsonl", "inbox"))
        shutil.copytree(ROOT / f"clean_database/json/{SCENARIO}", self.root / f"clean_database/json/{SCENARIO}")
        (self.root / "clean_database/sysml").mkdir(parents=True)
        shutil.copyfile(ROOT / f"clean_database/sysml/{SCENARIO}.sysml",
                        self.root / f"clean_database/sysml/{SCENARIO}.sysml")
        (self.root / f"outputs/scenarios/{SCENARIO}").mkdir(parents=True)
        shutil.copyfile(ROOT / f"outputs/scenarios/{SCENARIO}/graph.json",
                        self.root / f"outputs/scenarios/{SCENARIO}/graph.json")
        self.sysml = self.root / f"clean_database/sysml/{SCENARIO}.sysml"
        self.json_path = self.root / f"clean_database/json/{SCENARIO}/{SCENARIO}.json"
        self.assets = self.root / f"clean_database/json/{SCENARIO}/assets"

    def tearDown(self):
        self._tmp.cleanup()

    def read(self, path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def write(self, path, data):
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def part(self, name, document=None):
        document = document if document is not None else self.read(self.json_path)
        return next(item for item in document["parts"] if item["name"] == name)

    def run_graph(self):
        from S24.pipeline.sysml_pipeline_runner import run_sysml_to_json_pipeline

        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            return run_sysml_to_json_pipeline(f"{SCENARIO}.sysml", verbose=0, use_repo=False)
        finally:
            os.chdir(cwd)


class RunGraphKeepsTheScenarioJsonTests(ScenarioCopy):
    def setUp(self):
        super().setUp()
        from S24.library.scenario_writer import write_model_to_scenario

        # State the page and Run DES put in the JSON only.
        write_model_to_scenario(SCENARIO, ROVER_MODEL, root=self.root)
        document = self.read(self.json_path)
        self.part("HabitationModule", document)["transform"] = {"position_m": [-344.0, 246.0, 0.0],
                                                                 "rotation_deg": [0.0, 0.0, 90.0]}
        self.part("ISRUPlant", document)["attributes"]["cadVolumeM3"] = 123.0
        document["urban_planning"]["routes"] = [{"from": "ISRUExcavation", "to": "ISRUPlant"}]
        self.route = {"name": "TestExcavationToPlant_Regolith", "type": "OperationalRoute", "flow": "Regolith",
                      "from": {"part": "ISRUExcavation"}, "to": {"part": "ISRUPlant"}, "rover_id": "RegolithRover_1",
                      "stops": [], "path": {"waypoints_m": [[0, 0, 0], [10, 0, 0]], "distance_km": 0.01}}
        document["connections"].append(self.route)
        self.write(self.json_path, document)
        self.urban_planning = document["urban_planning"]
        self.scenario_logic = document["scenario_logic"]
        self.sysml_before = self.sysml.read_bytes()

    def test_sections_placement_models_and_cad_values_are_kept(self):
        result = self.run_graph()
        document = self.read(self.json_path)
        self.assertEqual(document["urban_planning"], self.urban_planning)
        self.assertEqual(document["scenario_logic"], self.scenario_logic)
        self.assertEqual(self.part("HabitationModule", document)["transform"]["position_m"], [-344.0, 246.0, 0.0])
        rover = self.part("RegolithRover", document)
        self.assertEqual(rover["metadata"]["libraryModel"], ROVER_MODEL)
        self.assertEqual(rover["attributes"]["maxCapacity"], 3500.0)  # the model's value, not the SysML's
        # The JSON's CAD value wins over the SysML's old AUTO CAD block.
        self.assertEqual(self.part("ISRUPlant", document)["attributes"]["cadVolumeM3"], 123.0)
        self.assertEqual(result["kept"]["library_models"], {"RegolithRover": ROVER_MODEL})
        self.assertIn("urban_planning", result["kept"]["sections"])
        self.assertIn(self.route, document["connections"])
        self.assertIn(self.route["name"], result["kept"]["connections"])

    def test_assets_and_graph_get_the_same_values_and_the_sysml_is_unchanged(self):
        result = self.run_graph()
        asset = self.read(self.assets / "RegolithRover.json")
        self.assertEqual(asset["metadata"]["libraryModel"], ROVER_MODEL)
        self.assertEqual(asset["attributes"]["maxCapacity"], 3500.0)
        parsed = next(p for p in result["data"]["parts"] if p["name"] == "RegolithRover")
        self.assertEqual(parsed["attributes"]["maxCapacity"], 3500.0)  # what run_graph.yml puts in graph.json
        self.assertEqual(self.sysml.read_bytes(), self.sysml_before)

    def test_a_model_missing_from_the_library_is_a_warning_not_a_failure(self):
        document = self.read(self.json_path)
        self.part("RegolithRover", document)["metadata"]["libraryModel"] = "no-such-model@v1"
        self.write(self.json_path, document)
        for path in self.assets.glob("RegolithRover.json"):
            asset = self.read(path)
            asset["metadata"]["libraryModel"] = "no-such-model@v1"
            self.write(path, asset)
        result = self.run_graph()
        self.assertEqual(result["kept"]["library_models"], {})
        self.assertTrue(any("no-such-model@v1" in w for w in result["kept"]["warnings"]))
        self.assertEqual(self.part("RegolithRover")["metadata"]["libraryModel"], "no-such-model@v1")


class WritingAModelKeepsTheScenarioCadTests(ScenarioCopy):
    def test_scenario_cad_values_survive_a_model_write(self):
        from S24.library.scenario_writer import write_model_to_scenario

        asset_path = self.assets / "RegolithRover.json"
        asset = self.read(asset_path)
        asset["attributes"]["cadVolumeM3"] = 42.0
        asset["metadata"]["cadFormat"] = "STEP"
        self.write(asset_path, asset)
        write_model_to_scenario(SCENARIO, ROVER_MODEL, root=self.root)
        asset = self.read(asset_path)
        self.assertEqual(asset["attributes"]["cadVolumeM3"], 42.0)
        self.assertEqual(asset["metadata"]["cadFormat"], "STEP")
        self.assertEqual(asset["metadata"]["libraryModel"], ROVER_MODEL)

    def test_the_previous_model_cad_is_dropped(self):
        previous = {"metadata": {"libraryModel": "a@v1", "libraryCad": "a@v1", "cadUsdPath": "x.usdc",
                                 "geometryRef": "x.usdc", "cadFormat": "STEP", "note": "kept"},
                    "attributes": {"cadVolumeM3": 9.0}}
        fresh = {"metadata": {"libraryModel": "b@v1"}, "attributes": {"maxCapacity": 1.0}}
        carry_part_state(fresh, previous, drop_library=True, keep_transform=False)
        self.assertEqual(fresh["metadata"], {"libraryModel": "b@v1", "note": "kept"})
        self.assertEqual(fresh["attributes"], {"maxCapacity": 1.0})


class ScenarioCadStepWritesTheJsonTests(ScenarioCopy):
    def test_cad_values_go_to_the_asset_and_the_scenario_json_not_the_sysml(self):
        from S24.sysml import cad_metadata_updater

        previews = self.root / f"outputs/cad_previews/{SCENARIO}"
        previews.mkdir(parents=True)
        (previews / "ISRUPlant_meta.json").write_text(json.dumps({"usd_path": "plant.usdc"}), encoding="utf-8")
        before = self.sysml.read_bytes()
        measured = {"cadVolumeM3": 77.0, "cadFormat": "STL"}
        scene_builder = types.ModuleType("S24.usd.scene_builder")  # needs usd-core; not used here
        scene_builder._cad_normalization = lambda *args, **kwargs: {}
        with mock.patch.dict(sys.modules, {"S24.usd.scene_builder": scene_builder}), \
                mock.patch.object(cad_metadata_updater, "_build_sysml_attributes", return_value=measured):
            count = cad_metadata_updater.update_cad_metadata_from_previews(
                assets_dir=self.assets, previews_dir=previews, repo_root=self.root)
        self.assertEqual(count, 1)
        self.assertEqual(self.sysml.read_bytes(), before)
        plant = self.part("ISRUPlant")
        self.assertEqual((plant["attributes"]["cadVolumeM3"], plant["metadata"]["cadFormat"]), (77.0, "STL"))
        asset = self.read(self.assets / "ISRUPlant.json")
        self.assertEqual(asset["attributes"]["cadVolumeM3"], 77.0)


if __name__ == "__main__":
    unittest.main()
