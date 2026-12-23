import json
import re
import unittest
from pathlib import Path

from S24.library.records import LibraryFormatError
from S24.library.schema import (
    STATUS_CATEGORY,
    ModuleSchema,
    list_module_types,
    load_module_schema,
)
from S24.sysml.cad_metadata_updater import _find_part_block
from S24.sysml.parser import parse_sysml

try:
    import jsonschema
except ImportError:
    jsonschema = None

ROOT = Path(__file__).resolve().parents[1]
SYSML = ROOT / "clean_database" / "sysml" / "ECLIPSE_Project.sysml"

# Summary table of the attribute workbook (page 1): counts per status.
# Columns: to_provide, auto_cad, counter, computed, placement,
#          physical_constant, reference, port, requirement, total.
WORKBOOK_SUMMARY = {
    "RegolithRover":     (4, 25, 3, 1, 3, 0, 2, 1, 4, 43),
    "LOXRover":          (4, 24, 3, 1, 3, 0, 2, 1, 3, 41),
    "HabitationModule":  (1, 24, 1, 1, 3, 0, 2, 1, 2, 35),
    "SolarPowerSystem":  (5, 24, 2, 1, 3, 0, 2, 5, 3, 45),
    "LaunchLandingZone": (3, 24, 2, 1, 3, 0, 2, 1, 1, 37),
    "ISRUPlant":         (14, 24, 2, 1, 3, 5, 2, 3, 4, 58),
    "ISRUExcavation":    (1, 24, 0, 1, 6, 0, 6, 2, 1, 41),
    "PropellantDepot":   (0, 24, 0, 1, 6, 0, 6, 2, 0, 39),
}
# Added after the workbook (Dec 23, 2026, user decision: module values come from
# library models only). Not in the workbook nor in the reference SysML yet.
ADDED_AFTER_WORKBOOK = {
    "RegolithRover": {"slopeSpeedPenaltyPerDeg"},
    "LOXRover": {"slopeSpeedPenaltyPerDeg"},
    "ISRUPlant": {"processingBatch", "inputStorageCapacity", "loxStorageEnergyCoeff"},
}


def workbook_attributes(module_type):
    added = ADDED_AFTER_WORKBOOK.get(module_type, set())
    return [spec for spec in load_module_schema(module_type).attributes if spec.name not in added]


COLUMNS = ("to_provide", "auto_cad", "counter", "computed", "placement",
           "physical_constant", "reference", "port", "requirement")


class WorkbookTranscriptionTests(unittest.TestCase):
    def test_every_module_type_has_a_schema(self):
        self.assertEqual(sorted(list_module_types()), sorted(WORKBOOK_SUMMARY))

    def test_counts_match_workbook_summary(self):
        for module_type, expected in WORKBOOK_SUMMARY.items():
            with self.subTest(module_type=module_type):
                attributes = workbook_attributes(module_type)
                counts = {c: sum(1 for spec in attributes if spec.status == c) for c in COLUMNS}
                self.assertEqual(tuple(counts[c] for c in COLUMNS), expected[:-1])
                self.assertEqual(len(attributes), expected[-1])

    def test_total_is_339(self):
        total = sum(len(workbook_attributes(m)) for m in WORKBOOK_SUMMARY)
        self.assertEqual(total, 339)

    def test_minimum_set_is_32_values(self):
        required = sum(1 for m in WORKBOOK_SUMMARY for spec in workbook_attributes(m) if spec.required)
        self.assertEqual(required, 32)

    def test_added_attributes_are_required_values_to_provide(self):
        for module_type, names in ADDED_AFTER_WORKBOOK.items():
            for name in names:
                spec = load_module_schema(module_type).attribute(name)
                self.assertEqual((spec.status, spec.required), ("to_provide", True), name)

    def test_categories_follow_status(self):
        for module_type in WORKBOOK_SUMMARY:
            for spec in load_module_schema(module_type).attributes:
                self.assertEqual(spec.category, STATUS_CATEGORY[spec.status], spec.name)

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_files_follow_published_format(self):
        format_schema = json.loads(
            (ROOT / "schemas" / "library" / "module_type.schema.json").read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(format_schema)
        for module_type in WORKBOOK_SUMMARY:
            path = ROOT / "clean_database" / "library" / "schema" / f"{module_type}.json"
            validator.validate(json.loads(path.read_text(encoding="utf-8")))


class SysmlAgreementTests(unittest.TestCase):
    """Every schema name exists in the reference SysML model, and the reverse."""

    @classmethod
    def setUpClass(cls):
        cls.text = SYSML.read_text(encoding="utf-8")
        cls.parts = parse_sysml(cls.text).parts["LSP1"].children

    def _sysml_names(self, module_type):
        part = self.parts[module_type]
        dims = part.children[f"{module_type}_dims"]
        start, end, _ = _find_part_block(self.text, module_type)
        satisfied = re.findall(r"satisfy\s+requirement\s+(\w+)", self.text[start:end])
        return {
            "attributes": set(part.attributes_raw),
            "dims": {f"{module_type}_dims.{name}" for name in dims.attributes_raw},
            "ports": set(part.ports),
            "requirements": set(satisfied),
        }

    def test_schema_names_exist_in_sysml(self):
        for module_type in WORKBOOK_SUMMARY:
            names = self._sysml_names(module_type)
            known = set().union(*names.values())
            for spec in workbook_attributes(module_type):
                if spec.condition:  # e.g. only for watertight CAD meshes
                    continue
                with self.subTest(module_type=module_type, attribute=spec.name):
                    self.assertIn(spec.name, known)

    def test_sysml_names_exist_in_schema(self):
        for module_type in WORKBOOK_SUMMARY:
            schema = load_module_schema(module_type)
            names = self._sysml_names(module_type)
            for name in set().union(*names.values()):
                with self.subTest(module_type=module_type, attribute=name):
                    self.assertIsNotNone(schema.attribute(name))

    def test_ports_and_requirements_have_the_right_status(self):
        for module_type in WORKBOOK_SUMMARY:
            schema = load_module_schema(module_type)
            names = self._sysml_names(module_type)
            self.assertEqual({s.name for s in schema.with_status("port")}, names["ports"])
            self.assertEqual({s.name for s in schema.with_status("requirement")}, names["requirements"])


class ModuleSchemaRuleTests(unittest.TestCase):
    def _data(self, **overrides):
        item = {"name": "maxCapacity", "unit": "kg", "status": "to_provide",
                "category": "performances", "required": True, "description": "x"}
        item.update(overrides)
        return {"module_type": "RegolithRover", "title": "t", "source": "s", "attributes": [item]}

    def test_valid(self):
        schema = ModuleSchema.from_dict(self._data())
        self.assertEqual([s.name for s in schema.required()], ["maxCapacity"])

    def test_rejects_wrong_category_or_required_flag(self):
        with self.assertRaises(LibraryFormatError):
            ModuleSchema.from_dict(self._data(category="cad_part"))
        with self.assertRaises(LibraryFormatError):
            ModuleSchema.from_dict(self._data(required=False))

    def test_rejects_duplicates_and_unknown_module(self):
        data = self._data()
        data["attributes"] *= 2
        with self.assertRaises(LibraryFormatError):
            ModuleSchema.from_dict(data)
        with self.assertRaises(LibraryFormatError):
            load_module_schema("CommunicationModule")


if __name__ == "__main__":
    unittest.main()
