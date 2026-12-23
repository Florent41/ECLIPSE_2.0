import json
import tempfile
import unittest
from pathlib import Path

from S24.library import (
    CATEGORIES,
    MODEL_STATUSES,
    PROVENANCE_KINDS,
    STATUSES,
    LibraryFormatError,
    ModelRecord,
    ModelVersion,
    Provenance,
    Submission,
    Value,
    category_document,
    make_model_id,
    parse_model_ref,
)
from S24.library import layout

try:
    import jsonschema
    from referencing import Registry, Resource
except ImportError:  # optional: the library itself does not need it
    jsonschema = None

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas" / "library"


def _schema(name):
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def _rover_value(**overrides):
    data = {
        "name": "maxCapacity",
        "unit": "kg",
        "value": 3500,
        "description": "Cargo mass carried per trip.",
        "status": "to_provide",
        "provenance": {
            "kind": "declared",
            "source_file": "lunar_mobility_lab_rover_exact.csv",
            "source_field": "maxCapacity",
            "recorded_at": "2026-12-13T21:00:00Z",
        },
    }
    data.update(overrides)
    return data


def _rover_record():
    return ModelRecord(
        model_id=make_model_id("Lunar Mobility Lab (fictional stakeholder A)", "LML Hauler R-35"),
        module_type="RegolithRover",
        model_name="LML Hauler R-35",
        provider="Lunar Mobility Lab",
        created_at="2026-12-13T21:00:00Z",
        updated_at="2026-12-13T21:00:00Z",
        submissions=[Submission(
            file="lunar_mobility_lab_rover_exact.csv",
            received_at="2026-12-13T21:00:00Z",
            vocabulary="library",
            gatekeeper="passed",
            version="v1",
        )],
        latest_version="v1",
        versions=[ModelVersion("v1", "2026-12-13T21:00:00Z", "lunar_mobility_lab_rover_exact.csv",
                               added=["maxCapacity"])],
    )


class ValueTests(unittest.TestCase):
    def test_round_trip(self):
        data = _rover_value()
        self.assertEqual(Value.from_dict(data).to_dict(), data)

    def test_range_round_trip(self):
        data = _rover_value(value_min=15.0, value_max=40.0, unit="kW", name="powerNominal")
        del data["value"]
        value = Value.from_dict(data)
        self.assertTrue(value.is_range)
        self.assertEqual(value.to_dict(), data)

    def test_rejects_unknown_status(self):
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(_rover_value(status="provided"))

    def test_rejects_unknown_provenance_kind(self):
        data = _rover_value()
        data["provenance"]["kind"] = "guessed"
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(data)

    def test_rejects_missing_value(self):
        data = _rover_value()
        del data["value"]
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(data)

    def test_rejects_value_and_range(self):
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(_rover_value(value_min=1.0, value_max=2.0))

    def test_rejects_inverted_range(self):
        data = _rover_value(value_min=40.0, value_max=15.0)
        del data["value"]
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(data)

    def test_rejects_empty_unit_and_unknown_field(self):
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(_rover_value(unit=""))
        with self.assertRaises(LibraryFormatError):
            Value.from_dict(_rover_value(colour="red"))

    def test_accepts_dotted_names_and_text_values(self):
        Value.from_dict(_rover_value(name="RegolithRover_dims.length", unit="m", value=4.2))
        Value.from_dict(_rover_value(name="RegolithRover_dims.upAxis", unit="—",
                                     value="Z", status="auto_cad"))


class ModelRecordTests(unittest.TestCase):
    def test_model_id_from_names(self):
        self.assertEqual(
            make_model_id("Lunar Mobility Lab (fictional stakeholder A)", "LML Hauler R-35"),
            "lunar-mobility-lab-lml-hauler-r-35",
        )
        self.assertEqual(
            make_model_id("Habitat Systems Co.", "HSC Surface Habitat H-4"),
            "habitat-systems-co-hsc-surface-habitat-h-4",
        )

    def test_round_trip(self):
        data = _rover_record().to_dict()
        self.assertEqual(ModelRecord.from_dict(data).to_dict(), data)

    def test_rejects_bad_id_and_status(self):
        data = _rover_record().to_dict()
        with self.assertRaises(LibraryFormatError):
            ModelRecord.from_dict({**data, "model_id": "LML Hauler"})
        with self.assertRaises(LibraryFormatError):
            ModelRecord.from_dict({**data, "status": "rejected"})

    def test_versions_must_follow_each_other(self):
        data = _rover_record().to_dict()
        with self.assertRaises(LibraryFormatError):
            ModelRecord.from_dict({**data, "latest_version": "v2"})
        with self.assertRaises(LibraryFormatError):
            ModelRecord.from_dict({**data, "versions": [{**data["versions"][0], "version": "v2"}],
                                   "latest_version": "v2"})

    def test_model_references(self):
        self.assertEqual(parse_model_ref("lml-hauler"), ("lml-hauler", None))
        self.assertEqual(parse_model_ref("lml-hauler@v12"), ("lml-hauler", "v12"))
        for bad in ("lml-hauler@2", "lml-hauler@v0", "LML@v1", ""):
            with self.assertRaises(LibraryFormatError):
                parse_model_ref(bad)

    def test_category_document(self):
        doc = category_document(_rover_record(), "performances", [Value.from_dict(_rover_value())], version="v1")
        self.assertEqual(doc["category"], "performances")
        self.assertEqual(doc["version"], "v1")
        self.assertEqual(doc["values"][0]["name"], "maxCapacity")
        with self.assertRaises(LibraryFormatError):
            category_document(_rover_record(), "other", [], version="v1")


class SchemaAgreementTests(unittest.TestCase):
    """The JSON Schemas and the Python types must describe the same format."""

    def test_enumerations_match(self):
        value = _schema("value.schema.json")
        self.assertEqual(tuple(value["properties"]["status"]["enum"]), STATUSES)
        self.assertEqual(tuple(value["$defs"]["provenance"]["properties"]["kind"]["enum"]),
                         PROVENANCE_KINDS)
        category = _schema("category.schema.json")
        self.assertEqual(set(category["properties"]["category"]["enum"]), set(CATEGORIES))
        model = _schema("model.schema.json")
        self.assertEqual(tuple(model["properties"]["status"]["enum"]), MODEL_STATUSES)

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_python_output_validates_against_json_schemas(self):
        schemas = {name: _schema(name) for name in
                   ("value.schema.json", "category.schema.json", "model.schema.json")}
        registry = Registry().with_resources(
            (name, Resource.from_contents(schema)) for name, schema in schemas.items()
        )

        def validator(name):
            return jsonschema.Draft202012Validator(schemas[name], registry=registry)

        record = _rover_record()
        validator("model.schema.json").validate(record.to_dict())
        value = Value.from_dict(_rover_value())
        validator("value.schema.json").validate(value.to_dict())
        validator("category.schema.json").validate(
            category_document(record, "performances", [value], version="v1"))

        bad = _rover_value(value_min=1.0, value_max=2.0)  # value and range together
        self.assertFalse(validator("value.schema.json").is_valid(bad))


class LayoutTests(unittest.TestCase):
    def test_paths(self):
        root = Path("/repo")
        self.assertEqual(layout.library_root(root), root / "clean_database" / "library")
        self.assertEqual(
            layout.category_path("lml-hauler", "cad_part", root, version="v2"),
            root / "clean_database" / "library" / "modules" / "lml-hauler" / "versions" / "v2" / "cad_part.json",
        )
        with self.assertRaises(LibraryFormatError):
            layout.category_path("lml-hauler", "other", root, version="v1")
        with self.assertRaises(LibraryFormatError):
            layout.category_path("lml-hauler", "cad_part", root, version="2")

    def test_list_model_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(layout.list_model_ids(root), [])
            for model_id in ("b-model", "a-model"):
                path = layout.model_record_path(model_id, root)
                path.parent.mkdir(parents=True)
                path.write_text("{}", encoding="utf-8")
            self.assertEqual(layout.list_model_ids(root), ["a-model", "b-model"])

    def test_repository_library_exists(self):
        self.assertTrue(layout.modules_dir().is_dir())
        self.assertTrue(layout.requirements_dir().is_dir())


if __name__ == "__main__":
    unittest.main()
