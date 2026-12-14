import json
import tempfile
import unittest
from pathlib import Path

from S24.library.gatekeeper import check_file
from S24.library.layout import category_path, list_model_ids, model_dir, model_record_path
from S24.library.store import StoreError, load_model, read_log, store_file, store_submission

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "submissions"
ROVER_EXACT = EXAMPLES / "lunar_mobility_lab_rover_exact.csv"
ROVER_OWN = EXAMPLES / "lunar_mobility_lab_rover_own_terms.csv"
HABITAT_EXACT = EXAMPLES / "habitat_systems_co_habitat_exact.yaml"
ROVER_ID = "lunar-mobility-lab-lml-hauler-r-35"
HABITAT_ID = "habitat-systems-co-hsc-surface-habitat-h-4"
T1 = "2026-12-14T10:00:00Z"
T2 = "2026-12-15T10:00:00Z"


class StoreTests(unittest.TestCase):
    """Writes go to a temporary library that reuses the real schemas."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        schema_src = ROOT / "clean_database" / "library" / "schema"
        schema_dst = self.root / "clean_database" / "library" / "schema"
        schema_dst.mkdir(parents=True)
        for file in schema_src.glob("*.json"):
            (schema_dst / file.name).write_bytes(file.read_bytes())

    def tearDown(self):
        self._tmp.cleanup()

    def test_rover_creates_a_model_with_two_categories(self):
        report, result = store_file(ROVER_EXACT, received_at=T1, root=self.root)
        self.assertIsNotNone(result)
        self.assertTrue(result.created)
        self.assertEqual(result.model_id, ROVER_ID)
        self.assertEqual(len(result.added), 14)
        self.assertEqual(list_model_ids(self.root), [ROVER_ID])

        model = load_model(ROVER_ID, self.root)
        self.assertEqual(model.record.module_type, "RegolithRover")
        self.assertEqual(model.record.status, "accepted")
        self.assertEqual(sorted(model.values), ["cad_part", "performances"])
        self.assertEqual(len(model.values["performances"]), 4)
        self.assertEqual(len(model.values["cad_part"]), 10)
        capacity = model.value("maxCapacity")
        self.assertEqual((capacity.value, capacity.unit), (3500, "kg"))
        self.assertEqual(capacity.provenance.kind, "declared")
        self.assertEqual(capacity.provenance.source_file, ROVER_EXACT.name)
        self.assertFalse(category_path(ROVER_ID, "ports_flows", self.root).exists())

    def test_files_follow_the_published_schemas(self):
        try:
            from jsonschema import Draft202012Validator
            from referencing import Registry, Resource
        except ImportError:
            self.skipTest("jsonschema not installed")
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        schema_dir = ROOT / "schemas" / "library"
        schemas = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in schema_dir.glob("*.schema.json")}
        registry = Registry().with_resources(
            (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values())

        def validate(schema_name, path):
            validator = Draft202012Validator(schemas[schema_name], registry=registry)
            validator.validate(json.loads(Path(path).read_text(encoding="utf-8")))

        validate("model.schema.json", model_record_path(ROVER_ID, self.root))
        validate("category.schema.json", category_path(ROVER_ID, "performances", self.root))
        validate("category.schema.json", category_path(ROVER_ID, "cad_part", self.root))

    def test_submitted_file_is_kept_and_recorded(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        record = load_model(ROVER_ID, self.root).record
        self.assertEqual(len(record.submissions), 1)
        submission = record.submissions[0]
        self.assertEqual(submission.gatekeeper, "passed")
        self.assertEqual(submission.vocabulary, "library")
        copy = model_dir(ROVER_ID, self.root) / submission.file
        self.assertTrue(copy.is_file())
        self.assertEqual(copy.read_bytes(), ROVER_EXACT.read_bytes())

    def test_two_stakeholders_give_two_models(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        store_file(HABITAT_EXACT, received_at=T1, root=self.root)
        self.assertEqual(list_model_ids(self.root), sorted([ROVER_ID, HABITAT_ID]))
        habitat = load_model(HABITAT_ID, self.root)
        self.assertEqual(habitat.record.module_type, "HabitationModule")
        self.assertEqual(habitat.value("constantPowerRate").value, 4.2)
        self.assertEqual(len(habitat.all_values()), 8)

    def test_failed_submission_stores_nothing(self):
        report, result = store_file(ROVER_OWN, received_at=T1, root=self.root)
        self.assertFalse(report.passed)
        self.assertIsNone(result)
        self.assertEqual(list_model_ids(self.root), [])
        self.assertEqual(read_log(self.root), [])
        with self.assertRaises(StoreError):
            store_submission(report, root=self.root)

    def test_resubmission_updates_changed_values_only(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        updated = self.root / "rover_v2.csv"
        text = ROVER_EXACT.read_text(encoding="utf-8").replace("maxCapacity,kg,3500", "maxCapacity,kg,3800")
        self.assertIn("3800", text)
        updated.write_text(text, encoding="utf-8")

        _, result = store_file(updated, received_at=T2, root=self.root)
        self.assertFalse(result.created)
        self.assertEqual(result.changed, ["maxCapacity"])
        self.assertEqual(len(result.unchanged), 13)

        model = load_model(ROVER_ID, self.root)
        self.assertEqual(model.value("maxCapacity").value, 3800)
        self.assertEqual(model.value("maxCapacity").provenance.source_file, "rover_v2.csv")
        self.assertEqual(model.value("batteryCapacity").provenance.source_file, ROVER_EXACT.name)
        self.assertEqual(model.record.created_at, T1)
        self.assertEqual(model.record.updated_at, T2)
        self.assertEqual(len(model.record.submissions), 2)

    def test_every_write_is_logged(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        store_file(ROVER_EXACT, received_at=T2, root=self.root)
        log = read_log(self.root)
        self.assertEqual([entry["action"] for entry in log], ["create", "update"])
        self.assertEqual(len(log[0]["added"]), 14)
        self.assertEqual(log[1]["added"], [])
        self.assertEqual(len(log[1]["unchanged"]), 14)
        self.assertTrue(all(entry["model_id"] == ROVER_ID for entry in log))
        self.assertTrue(any(w["code"] == "open_question" for w in log[0]["warnings"]))

    def test_same_name_with_another_module_type_is_refused(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        report = check_file(HABITAT_EXACT)
        report.provider, report.model_name = "Lunar Mobility Lab", "LML Hauler R-35"
        with self.assertRaises(StoreError):
            store_submission(report, received_at=T2, root=self.root)


if __name__ == "__main__":
    unittest.main()
