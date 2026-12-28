"""Library model choice in the web page and in the Run DES workflow (Match model to module, first version)."""

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml

from S24.library.store import build_index, store_file

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "ScenarioIndex.html").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "run_des.yml").read_text(encoding="utf-8")
EXAMPLES = ROOT / "examples" / "submissions"


class LibraryIndexTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        schema = self.root / "clean_database" / "library" / "schema"
        schema.mkdir(parents=True)
        for file in (ROOT / "clean_database" / "library" / "schema").glob("*.json"):
            (schema / file.name).write_bytes(file.read_bytes())

    def tearDown(self):
        self._tmp.cleanup()

    def test_store_writes_the_index_with_every_version_and_value(self):
        store_file(EXAMPLES / "lunar_mobility_lab_rover_exact.csv", received_at="2026-12-14T10:00:00Z", root=self.root)
        updated = self.root / "v2.csv"
        text = (EXAMPLES / "lunar_mobility_lab_rover_exact.csv").read_text(encoding="utf-8")
        updated.write_text(text.replace("maxCapacity,kg,3500", "maxCapacity,kg,3900"), encoding="utf-8")
        store_file(updated, received_at="2026-12-15T10:00:00Z", root=self.root)
        index = json.loads((self.root / "clean_database" / "library" / "index.json").read_text(encoding="utf-8"))
        [model] = index["models"]
        self.assertEqual((model["module_type"], model["latest_version"]), ("RegolithRover", "v2"))
        values = {v["version"]: v["values"]["maxCapacity"]["value"] for v in model["versions"]}
        self.assertEqual(values, {"v1": 3500, "v2": 3900})
        self.assertEqual(model["versions"][0]["values"]["maxCapacity"]["category"], "performances")
        self.assertEqual(index, build_index(self.root))

    def test_repository_index_is_up_to_date(self):
        stored = json.loads((ROOT / "clean_database" / "library" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, build_index(ROOT), "run: python -m S24.library.store --index")


class PageTests(unittest.TestCase):
    def test_page_reads_the_index_and_overlays_the_chosen_model(self):
        self.assertIn("const LIBRARY_INDEX_PATH = 'clean_database/library/index.json';", PAGE)
        overlay = re.search(r"function getSysmlPartData\(nodeId\) \{(.*?)\n  \}", PAGE, re.S).group(1)
        self.assertIn("getSelectedLibraryModel(nodeId)", overlay)
        self.assertIn("libraryModel: selected.ref", overlay)

    def test_models_are_chosen_in_the_scenario_builder(self):
        # 4.2 Mission Scenario Builder, Phase 0: one card per active module with the picker.
        self.assertIn('id="up42Phase0" onclick="setPlacementPhase(\'models\')"', PAGE)
        self.assertIn('id="up42ModelPanel"', PAGE)
        panel = re.search(r"function renderLibraryModelSelectionPanel\(\) \{(.*?)\n  \}", PAGE, re.S).group(1)
        self.assertIn("renderLibraryModelPicker(sys.id)", panel)
        self.assertIn("filter(sys => sys.active)", panel)
        phases = re.search(r"function setPlacementPhase\(phase\) \{(.*?)\n\}", PAGE, re.S).group(1)
        self.assertIn("models: 'up42Phase0'", phases)
        self.assertIn("renderLibraryModelSelectionPanel()", phases)
        self.assertIn("setLibraryModelSelection('${jsString(moduleType)}',this.value)", PAGE)
        self.assertIn("up42Scenario.libraryModelSelections", PAGE)

    def test_network_activation_cards_only_show_the_model(self):
        cards = re.search(r"function renderSystems\(\) \{(.*?)\n  \}", PAGE, re.S).group(1)
        self.assertIn("renderLibraryModelSummary(sys.id)", cards)
        self.assertNotIn("renderLibraryModelPicker", cards)
        summary = re.search(r"function renderLibraryModelSummary\(moduleType\) \{(.*?)\n  \}", PAGE, re.S).group(1)
        self.assertNotIn("<select", summary)
        self.assertIn("openModelSelectionPhase()", summary)

    def test_phase_zero_opens_first_and_keeps_the_map_laid_out(self):
        self.assertIn("let up42Phase         = 'models';", PAGE)
        self.assertIn('<div id="up42Workspace" class="is-parked"', PAGE)
        self.assertIn("workspace.classList.toggle('is-parked', phase === 'models')", PAGE)
        # Hidden with visibility, not display: the map canvas keeps its size.
        self.assertIn("#up42Workspace.is-parked { visibility: hidden;", PAGE)

    def test_run_des_sends_the_choice(self):
        self.assertIn("const libraryModelsForRun = getLibraryModelsForRun(activeNodes);", PAGE)
        self.assertIn("library_models: JSON.stringify(libraryModelsForRun)", PAGE)

    def test_module_values_come_from_library_models_only(self):
        # No "SysML values" choice; a type with a single model uses it.
        self.assertNotIn('<option value="">SysML values', PAGE)
        self.assertIn("return models.length === 1 ? findLibraryModelVersion(models[0].model_id) : null;", PAGE)
        # Run DES is refused for a module without a model, or with a model lacking a required value.
        self.assertIn("getLibraryModelChoiceErrors().forEach(message => errors.push(message));", PAGE)
        self.assertIn("libraryIndex?.required_values?.[moduleType]", PAGE)
        # Controls fed by a model value are locked to it.
        locks = re.search(r"const LIBRARY_LOCKED_CONTROLS = \{(.*?)\n  \};", PAGE, re.S).group(1)
        for control in ("desRoverEnergy", "desRoverTravel", "desProcessRate", "desConversionEfficiency",
                        "desSolarPowerOutput", "desSolarBatteryCapacity", "desSolarInitialCharge",
                        "desRoverSlopeSpeed", "desPlantBatch", "desPlantInputCapacity", "desLoxStorageCoeff"):
            self.assertIn(control + ":", locks)
        self.assertIn("input.disabled = locked;", PAGE)
        self.assertIn("const locked = !!getSelectedLibraryModel(definition.roverType)", PAGE)
        # A module with a library model takes its power from the model: no editable power profile.
        self.assertIn("if (libraryModel) return renderLibraryPowerCard(moduleId, libraryModel);", PAGE)
        self.assertIn("module_models: ignorePower ? {} : getPowerModelsForRun(),", PAGE)

    def test_index_lists_the_values_each_type_requires(self):
        index = json.loads((ROOT / "clean_database" / "library" / "index.json").read_text(encoding="utf-8"))
        names = {spec["name"] for spec in index["required_values"]["RegolithRover"]}
        self.assertEqual(names, {"batteryCapacity", "maxCapacity", "energyPerKmPerKg", "hoursPerKm",
                                 "slopeSpeedPenaltyPerDeg"})
        self.assertEqual(index["required_values"]["PropellantDepot"], [])


class WorkflowTests(unittest.TestCase):
    def test_workflow_accepts_and_writes_library_models(self):
        inputs = yaml.safe_load(WORKFLOW)[True]["workflow_dispatch"]["inputs"]
        self.assertIn("library_models", inputs)
        self.assertLessEqual(len(inputs), 25)  # GitHub limit for workflow_dispatch inputs
        self.assertIn("LIBRARY_MODELS_JSON:        ${{ github.event.inputs.library_models }}", WORKFLOW)
        self.assertIn("check_library_models(sysml_active_nodes, library_requested)", WORKFLOW)
        self.assertIn("write_model_to_scenario(scenario_slug, model.ref, part=part)", WORKFLOW)
        self.assertIn("apply_library_values(\n                  slider_value_dict, chosen_models, asset_root=str(scenario_assets_dir))", WORKFLOW)
        self.assertIn('result["library_values_replaced"] = library_replaced', WORKFLOW)
        self.assertIn('result["library_models"] = library_models', WORKFLOW)
        self.assertIn("errors   = library_errors +", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
