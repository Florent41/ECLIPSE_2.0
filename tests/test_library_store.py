import json
import shutil
import tempfile
import unittest
from pathlib import Path

from S24.library.gatekeeper import check_file
from S24.library.layout import category_path, list_model_ids, model_dir, model_record_path, version_dir
from S24.library.store import (
    StoreError,
    load_model,
    migrate_unversioned,
    read_log,
    store_file,
    store_submission,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "submissions"
ROVER_EXACT = EXAMPLES / "lunar_mobility_lab_rover_exact.csv"
ROVER_OWN = EXAMPLES / "lunar_mobility_lab_rover_own_terms.csv"
HABITAT_EXACT = EXAMPLES / "habitat_systems_co_habitat_exact.yaml"
ROVER_ID = "lunar-mobility-lab-lml-hauler-r-35"
HABITAT_ID = "habitat-systems-co-hsc-surface-habitat-h-4"
T1 = "2026-12-14T10:00:00Z"
T2 = "2026-12-15T10:00:00Z"
T3 = "2026-12-16T10:00:00Z"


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

    def _rover_v2(self, capacity="3800"):
        updated = self.root / "rover_v2.csv"
        text = ROVER_EXACT.read_text(encoding="utf-8").replace("maxCapacity,kg,3500", f"maxCapacity,kg,{capacity}")
        self.assertIn(capacity, text)
        updated.write_text(text, encoding="utf-8")
        return updated

    def test_rover_creates_version_1_with_two_categories(self):
        report, result = store_file(ROVER_EXACT, received_at=T1, root=self.root)
        self.assertIsNotNone(result)
        self.assertTrue(result.created)
        self.assertEqual(result.ref, f"{ROVER_ID}@v1")
        self.assertEqual(len(result.added), 14)
        self.assertEqual(list_model_ids(self.root), [ROVER_ID])

        model = load_model(ROVER_ID, self.root)
        self.assertEqual(model.version, "v1")
        self.assertEqual(model.record.latest_version, "v1")
        self.assertEqual(model.record.module_type, "RegolithRover")
        self.assertEqual(sorted(model.values), ["cad_part", "performances"])
        self.assertEqual(len(model.values["performances"]), 4)
        self.assertEqual(len(model.values["cad_part"]), 10)
        capacity = model.value("maxCapacity")
        self.assertEqual((capacity.value, capacity.unit), (3500, "kg"))
        self.assertEqual(capacity.provenance.kind, "declared")
        self.assertFalse(category_path(ROVER_ID, "ports_flows", self.root, version="v1").exists())

    def test_files_follow_the_published_schemas(self):
        try:
            from jsonschema import Draft202012Validator
            from referencing import Registry, Resource
        except ImportError:
            self.skipTest("jsonschema not installed")
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        store_file(self._rover_v2(), received_at=T2, root=self.root)
        schema_dir = ROOT / "schemas" / "library"
        schemas = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in schema_dir.glob("*.schema.json")}
        registry = Registry().with_resources(
            (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values())

        def validate(schema_name, path):
            validator = Draft202012Validator(schemas[schema_name], registry=registry)
            validator.validate(json.loads(Path(path).read_text(encoding="utf-8")))

        validate("model.schema.json", model_record_path(ROVER_ID, self.root))
        for version in ("v1", "v2"):
            validate("category.schema.json", category_path(ROVER_ID, "performances", self.root, version=version))
            validate("category.schema.json", category_path(ROVER_ID, "cad_part", self.root, version=version))

    def test_submitted_file_is_kept_and_recorded(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        record = load_model(ROVER_ID, self.root).record
        self.assertEqual(len(record.submissions), 1)
        submission = record.submissions[0]
        self.assertEqual((submission.gatekeeper, submission.vocabulary, submission.version), ("passed", "library", "v1"))
        copy = model_dir(ROVER_ID, self.root) / submission.file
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

    def test_a_change_creates_a_new_version_and_keeps_the_old_one(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        v1_files = {path.name: path.read_bytes() for path in version_dir(ROVER_ID, "v1", self.root).iterdir()}

        _, result = store_file(self._rover_v2(), received_at=T2, root=self.root)
        self.assertFalse(result.created)
        self.assertTrue(result.new_version)
        self.assertEqual(result.ref, f"{ROVER_ID}@v2")
        self.assertEqual(result.changed, ["maxCapacity"])
        self.assertEqual(len(result.unchanged), 13)

        # v1 is untouched, byte for byte.
        self.assertEqual({path.name: path.read_bytes() for path in version_dir(ROVER_ID, "v1", self.root).iterdir()},
                         v1_files)
        old, new = load_model(f"{ROVER_ID}@v1", self.root), load_model(ROVER_ID, self.root)
        self.assertEqual((old.version, old.value("maxCapacity").value), ("v1", 3500))
        self.assertEqual((new.version, new.value("maxCapacity").value), ("v2", 3800))
        # v2 is a full copy: unchanged values keep their original provenance.
        self.assertEqual(len(new.all_values()), 14)
        self.assertEqual(new.value("batteryCapacity").provenance.source_file, ROVER_EXACT.name)
        self.assertEqual(new.value("maxCapacity").provenance.source_file, "rover_v2.csv")

        record = new.record
        self.assertEqual(record.latest_version, "v2")
        self.assertEqual([entry.version for entry in record.versions], ["v1", "v2"])
        self.assertEqual(record.versions[1].based_on, "v1")
        self.assertEqual(record.versions[1].changed, ["maxCapacity"])
        self.assertEqual((record.created_at, record.updated_at), (T1, T2))

    def test_an_identical_submission_creates_no_version(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        _, result = store_file(ROVER_EXACT, received_at=T2, root=self.root)
        self.assertFalse(result.new_version)
        self.assertEqual(result.ref, f"{ROVER_ID}@v1")
        record = load_model(ROVER_ID, self.root).record
        self.assertEqual(len(record.versions), 1)
        self.assertEqual([s.version for s in record.submissions], ["v1", "v1"])
        self.assertFalse(version_dir(ROVER_ID, "v2", self.root).exists())

    def test_going_back_to_an_old_value_is_a_new_version(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        store_file(self._rover_v2(), received_at=T2, root=self.root)
        _, result = store_file(ROVER_EXACT, received_at=T3, root=self.root)
        self.assertEqual(result.ref, f"{ROVER_ID}@v3")
        self.assertEqual(load_model(ROVER_ID, self.root).value("maxCapacity").value, 3500)
        self.assertEqual(load_model(f"{ROVER_ID}@v2", self.root).value("maxCapacity").value, 3800)

    def test_unknown_version_is_refused(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        with self.assertRaises(StoreError):
            load_model(f"{ROVER_ID}@v7", self.root)

    def test_every_write_is_logged(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        store_file(ROVER_EXACT, received_at=T2, root=self.root)
        store_file(self._rover_v2(), received_at=T3, root=self.root)
        log = read_log(self.root)
        self.assertEqual([entry["action"] for entry in log], ["create", "resubmission_unchanged", "new_version"])
        self.assertEqual([entry["version"] for entry in log], ["v1", "v1", "v2"])
        self.assertEqual(len(log[0]["added"]), 14)
        self.assertTrue(any(w["code"] == "open_question" for w in log[0]["warnings"]))

    def test_same_name_with_another_module_type_is_refused(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        report = check_file(HABITAT_EXACT)
        report.provider, report.model_name = "Lunar Mobility Lab", "LML Hauler R-35"
        with self.assertRaises(StoreError):
            store_submission(report, received_at=T2, root=self.root)

    def test_models_stored_before_versioning_are_migrated(self):
        store_file(ROVER_EXACT, received_at=T1, root=self.root)
        folder = model_dir(ROVER_ID, self.root)
        # Rebuild the old layout: category files next to model.json, no versions.
        record = json.loads((folder / "model.json").read_text(encoding="utf-8"))
        for name in ("performances.json", "cad_part.json"):
            document = json.loads((folder / "versions" / "v1" / name).read_text(encoding="utf-8"))
            document.pop("version")
            (folder / name).write_text(json.dumps(document), encoding="utf-8")
        shutil.rmtree(folder / "versions")
        for key in ("latest_version", "versions"):
            record.pop(key)
        for submission in record["submissions"]:
            submission.pop("version")
        (folder / "model.json").write_text(json.dumps(record), encoding="utf-8")

        self.assertEqual(migrate_unversioned(self.root), [ROVER_ID])
        model = load_model(ROVER_ID, self.root)
        self.assertEqual(model.version, "v1")
        self.assertEqual(len(model.all_values()), 14)
        self.assertFalse((folder / "performances.json").exists())
        self.assertEqual(migrate_unversioned(self.root), [])  # nothing left to migrate


if __name__ == "__main__":
    unittest.main()
