"""Step 1: submit a system (attribute file + CAD) to the library."""

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from S24.library.store import load_model, read_log
from S24.library.submit import submit_system

ROOT = Path(__file__).resolve().parents[1]
HAS_CAD_TOOLS = all(importlib.util.find_spec(name) for name in ("pxr", "trimesh"))

ROVER_CSV = """# provider: Test Labs
# module_type: RegolithRover
# model_name: Box Rover B-1
Attribute name,Unit,Value,Description
batteryCapacity,kWh,150,Battery.
maxCapacity,kg,6000,Cargo.
energyPerKmPerKg,kWh/km/kg,0.0003,Energy.
hoursPerKm,h/km,4,Speed.
slopeSpeedPenaltyPerDeg,1/°,0.05,Slope.
"""


class SubmitTestCase(unittest.TestCase):
    """A temporary copy of the library and of the ISRU_Mission scenario files."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(ROOT / "clean_database/library", self.root / "clean_database/library",
                        ignore=shutil.ignore_patterns("log.jsonl", "inbox"))
        shutil.copytree(ROOT / "clean_database/json/ISRU_Mission", self.root / "clean_database/json/ISRU_Mission")
        (self.root / "clean_database/sysml").mkdir(parents=True)
        shutil.copyfile(ROOT / "clean_database/sysml/ISRU_Mission.sysml",
                        self.root / "clean_database/sysml/ISRU_Mission.sysml")
        (self.root / "outputs/scenarios/ISRU_Mission").mkdir(parents=True)
        shutil.copyfile(ROOT / "outputs/scenarios/ISRU_Mission/graph.json",
                        self.root / "outputs/scenarios/ISRU_Mission/graph.json")
        self.csv = self.root / "rover.csv"
        self.csv.write_text(ROVER_CSV, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def cad_folders(self):
        return list((self.root / "clean_database/library/modules").glob("test-labs-box-rover-b-1/cad/*"))


class SubmitWithoutCadTests(SubmitTestCase):
    def test_attribute_file_alone_is_stored_as_a_new_model(self):
        # Two submissions in the same second would share a timestamp; the store refuses to
        # overwrite a submission file, so each call gets its own time.
        result = submit_system(self.csv, root=self.root, received_at="2026-12-23T10:00:00Z")
        self.assertEqual((result.status, result.model_ref), ("stored", "test-labs-box-rover-b-1@v1"))
        self.assertEqual(load_model(result.model_ref, self.root).value("maxCapacity").value, 6000)
        index = json.loads((self.root / "clean_database/library/index.json").read_text(encoding="utf-8"))
        self.assertIn("test-labs-box-rover-b-1", [m["model_id"] for m in index["models"]])
        again = submit_system(self.csv, root=self.root, received_at="2026-12-23T10:00:05Z")
        self.assertEqual(again.status, "unchanged")

    def test_auto_cad_values_with_a_cad_file_are_refused_before_any_conversion(self):
        self.csv.write_text(ROVER_CSV + "RegolithRover_dims.length,m,4,Length.\n", encoding="utf-8")
        cad = self.root / "Rover.stl"
        cad.write_text("solid x\nendsolid x\n", encoding="utf-8")
        result = submit_system(self.csv, cad, root=self.root)
        self.assertEqual(result.status, "rejected")
        self.assertTrue(any("derived_from_cad" in message for message in result.messages))
        self.assertEqual(self.cad_folders(), [])

    def test_unsupported_cad_format_stores_nothing(self):
        cad = self.root / "Rover.dwg"
        cad.write_bytes(b"not a cad")
        result = submit_system(self.csv, cad, root=self.root)
        self.assertEqual(result.status, "error")
        self.assertIn("not supported", " ".join(result.messages))
        self.assertEqual(self.cad_folders(), [])
        self.assertFalse((self.root / "clean_database/library/modules/test-labs-box-rover-b-1/model.json").exists())

    def test_wrong_axis_is_refused(self):
        self.assertEqual(submit_system(self.csv, up_axis="W", root=self.root).status, "error")


@unittest.skipUnless(HAS_CAD_TOOLS, "needs usd-core (pxr) and trimesh, installed by library_submit.yml")
class SubmitWithCadTests(SubmitTestCase):
    def submit_box(self):
        import trimesh

        cad = self.root / "Rover.stl"
        trimesh.creation.box(extents=[4.0, 2.0, 1.5]).export(cad)
        result = submit_system(self.csv, cad, root=self.root, repo_root=self.root)
        self.assertEqual(result.status, "stored", result.messages)
        return result

    def test_cad_values_are_computed_once_for_the_model(self):
        result = self.submit_box()
        model = load_model(result.model_ref, self.root)
        self.assertEqual([model.value(f"RegolithRover_dims.{k}").value for k in ("length", "width", "height")],
                         [4.0, 2.0, 1.5])
        self.assertAlmostEqual(model.value("cadVolumeM3").value, 12.0, places=6)
        self.assertAlmostEqual(model.value("cadSurfaceAreaM2").value, 34.0, places=6)
        self.assertAlmostEqual(model.value("cadCenterOfMassZM").value, 0.75, places=6)
        self.assertEqual(model.value("cadLengthScaleFactor").value, 1.0)
        self.assertEqual(model.value("cadSourceFile").value, "Rover.stl")
        self.assertEqual(model.value("cadVolumeM3").provenance.kind, "computed")
        geometry = model.value("geometry").value
        self.assertTrue(geometry.startswith("clean_database/library/modules/test-labs-box-rover-b-1/cad/"))
        self.assertTrue((self.root / geometry).is_file())
        self.assertTrue((self.root / geometry).with_name("Rover.stl").is_file())

    def test_a_y_up_cad_is_measured_upright_with_its_centre_of_mass(self):
        # A Y-up box: 1.5 m tall along Y, base at y = 0. Seen on GitHub Actions with a
        # Y-up STEP: the centre of mass was left in the source frame while the USD was turned.
        import trimesh

        box = trimesh.creation.box(extents=[4.0, 1.5, 2.0])
        box.apply_translation([0.0, 0.75, 0.0])
        cad = self.root / "Rover.stl"
        box.export(cad)
        result = submit_system(self.csv, cad, up_axis="Y", root=self.root, repo_root=self.root)
        self.assertEqual(result.status, "stored", result.messages)
        model = load_model(result.model_ref, self.root)
        self.assertEqual(model.value("RegolithRover_dims.height").value, 1.5)
        self.assertAlmostEqual(model.value("cadSourceCenterOfMassYM").value, 0.75, places=6)
        self.assertAlmostEqual(model.value("cadCenterOfMassZM").value, 0.75, places=6)
        self.assertAlmostEqual(model.value("cadCenterOfMassYM").value, 0.0, places=6)

    def test_choosing_the_model_puts_its_cad_in_the_scenario_json_and_the_scene(self):
        from S24.library.scenario_writer import write_model_to_scenario
        from S24.usd import model_submission

        result = self.submit_box()
        sysml = self.root / "clean_database/sysml/ISRU_Mission.sysml"
        before = sysml.read_bytes()
        write_model_to_scenario("ISRU_Mission", result.model_ref, root=self.root)
        self.assertEqual(sysml.read_bytes(), before)
        asset_path = self.root / "clean_database/json/ISRU_Mission/assets/RegolithRover.json"
        asset = json.loads(asset_path.read_text(encoding="utf-8"))
        geometry = load_model(result.model_ref, self.root).value("geometry").value
        self.assertEqual(asset["metadata"]["libraryCad"], result.model_ref)
        self.assertEqual(asset["metadata"]["geometryRef"], geometry)
        self.assertEqual(asset["dimensions"]["size_m"], {"length": 4.0, "width": 2.0, "height": 1.5})
        self.assertAlmostEqual(asset["attributes"]["cadVolumeM3"], 12.0, places=6)

        # A CAD uploaded for the scenario module does not win over the model's CAD.
        scenario_cad = self.root / "clean_database/cad_models/ISRU_Mission/RegolithRover"
        scenario_cad.mkdir(parents=True)
        (scenario_cad / "RegolithRover.usdc").write_bytes(b"")
        original = model_submission._find_project_root
        model_submission._find_project_root = lambda: self.root
        try:
            manifest = model_submission.build_submission_manifest([str(asset_path)], verbose=0)
        finally:
            model_submission._find_project_root = original
        self.assertEqual(manifest["parts"][0]["cad_path"], geometry)

    def test_scenario_cad_step_leaves_the_model_cad_values(self):
        from S24.library.scenario_writer import write_model_to_scenario
        from S24.sysml.cad_metadata_updater import update_cad_metadata_from_previews

        result = self.submit_box()
        write_model_to_scenario("ISRU_Mission", result.model_ref, root=self.root)
        previews = self.root / "outputs/cad_previews/ISRU_Mission"
        previews.mkdir(parents=True)
        (previews / "RegolithRover_meta.json").write_text(json.dumps({"source_metadata": {}}), encoding="utf-8")
        asset_path = self.root / "clean_database/json/ISRU_Mission/assets/RegolithRover.json"
        before = asset_path.read_bytes()
        updated = update_cad_metadata_from_previews(
            sysml_path=self.root / "clean_database/sysml/ISRU_Mission.sysml",
            assets_dir=asset_path.parent, previews_dir=previews, repo_root=self.root)
        self.assertEqual(updated, 0)
        self.assertEqual(asset_path.read_bytes(), before)


class PageAndWorkflowTests(unittest.TestCase):
    def test_page_submits_attributes_and_cad_before_the_scenario(self):
        page = (ROOT / "ScenarioIndex.html").read_text(encoding="utf-8")
        section = page[page.index('id="MBSE"'):page.index('id="activation"')]
        self.assertIn("Submit a system to the library", section)
        self.assertIn('id="libSubmitAttributes"', section)
        self.assertIn('id="libSubmitCad"', section)
        self.assertIn("const LIBRARY_SUBMIT_WORKFLOW = 'library_submit.yml';", section)
        self.assertIn("clean_database/library/inbox/${requestId}", section)

    def test_workflow_runs_submit_and_commits_the_library(self):
        workflow = (ROOT / ".github/workflows/library_submit.yml").read_text(encoding="utf-8")
        for name in ("request_id", "attribute_file", "cad_file", "cad_up_axis", "cad_front_axis", "mesh_unit"):
            self.assertIn(f"      {name}:", workflow)
        self.assertIn("from S24.library.submit import submit_system", workflow)
        self.assertIn("pythonocc-core", workflow)
        self.assertIn('result_path = inbox / "result.json"', workflow)
        self.assertIn("git add -A clean_database/library/", workflow)
        self.assertNotIn("${{ github.event.inputs.request_id }} [skip ci]", workflow)


if __name__ == "__main__":
    unittest.main()
