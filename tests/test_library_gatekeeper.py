import json
import tempfile
import unittest
from pathlib import Path

from S24.library.gatekeeper import check_file, check_submission, format_report, main
from S24.library.readers import SubmissionReadError, read_submission

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "submissions"
ROVER_EXACT = EXAMPLES / "lunar_mobility_lab_rover_exact.csv"
ROVER_OWN = EXAMPLES / "lunar_mobility_lab_rover_own_terms.csv"
HABITAT_EXACT = EXAMPLES / "habitat_systems_co_habitat_exact.yaml"
HABITAT_OWN = EXAMPLES / "habitat_systems_co_habitat_own_terms.yaml"

ROVER_HEADER = (
    "# provider: Test Provider\n# module_type: RegolithRover\n# model_name: Test Rover\n"
    "Attribute name,Unit,Value,Description\n"
)
ROVER_REQUIRED = (
    "maxCapacity,kg,3500,Cargo.\n"
    "batteryCapacity,kWh,120,Battery.\n"
    "energyPerKmPerKg,kWh/km/kg,0.00028,Energy.\n"
    "hoursPerKm,h/km,3.3333,Time.\n"
    "slopeSpeedPenaltyPerDeg,1/°,0.05,Slope.\n"
)


class ExampleSubmissionTests(unittest.TestCase):
    """The four fictional stakeholder files (examples/submissions)."""

    def test_rover_in_library_vocabulary_passes(self):
        report = check_file(ROVER_EXACT)
        self.assertTrue(report.passed, format_report(report))
        self.assertEqual(report.module_type, "RegolithRover")
        self.assertEqual(report.model_name, "LML Hauler R-35")
        values = {value.name: value for value in report.accepted}
        self.assertEqual(len(values), 15)
        self.assertEqual(values["maxCapacity"].value, 3500)
        self.assertEqual(values["hoursPerKm"].value, 3.3333)
        self.assertEqual(values["RegolithRover_dims.upAxis"].value, "Z")
        self.assertEqual(sum(v.status == "to_provide" for v in values.values()), 5)
        self.assertEqual(sum(v.status == "auto_cad" for v in values.values()), 10)
        provenance = values["maxCapacity"].provenance
        self.assertEqual(provenance.kind, "declared")
        self.assertEqual(provenance.source_file, ROVER_EXACT.name)
        self.assertEqual(provenance.source_field, "maxCapacity")

    def test_habitat_in_library_vocabulary_passes(self):
        report = check_file(HABITAT_EXACT)
        self.assertTrue(report.passed, format_report(report))
        values = {value.name: value.value for value in report.accepted}
        self.assertEqual(len(values), 8)
        self.assertEqual(values["constantPowerRate"], 4.2)
        self.assertEqual(values["HabitationModule_dims.length"], 12)

    def test_open_workbook_questions_are_warnings(self):
        report = check_file(ROVER_EXACT)
        warned = {issue.attribute for issue in report.warnings}
        self.assertEqual(warned, {"RegolithRover_dims.length", "RegolithRover_dims.width",
                                  "RegolithRover_dims.height",
                                  "slopeSpeedPenaltyPerDeg"})  # the last one: added after the workbook

    def test_rover_in_own_terms_is_rejected_with_a_report(self):
        report = check_file(ROVER_OWN)
        self.assertFalse(report.passed)
        self.assertEqual(report.accepted, [])
        unknown = {i.attribute for i in report.errors if i.code == "unknown_attribute"}
        self.assertIn("Payload capacity", unknown)
        self.assertIn("Speed", unknown)
        self.assertEqual(len(unknown), 10)
        missing = {i.attribute for i in report.errors if i.code == "missing_required"}
        self.assertEqual(missing, {"maxCapacity", "batteryCapacity", "energyPerKmPerKg", "hoursPerKm",
                                   "slopeSpeedPenaltyPerDeg"})

    def test_habitat_in_own_terms_is_rejected_with_a_report(self):
        report = check_file(HABITAT_OWN)
        self.assertFalse(report.passed)
        self.assertEqual(report.codes().count("unknown_attribute"), 8)
        missing = [i.attribute for i in report.errors if i.code == "missing_required"]
        self.assertEqual(missing, ["constantPowerRate"])

    def test_cad_values_are_refused_when_a_cad_file_is_supplied(self):
        report = check_file(ROVER_EXACT, cad_file_supplied=True)
        self.assertFalse(report.passed)
        self.assertEqual(report.codes().count("derived_from_cad"), 10)

    def test_command_line(self):
        self.assertEqual(main([str(ROVER_EXACT), str(HABITAT_EXACT)]), 0)
        self.assertEqual(main([str(ROVER_OWN)]), 1)


class GatekeeperRuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _csv(self, extra_rows="", required=ROVER_REQUIRED):
        path = self.dir / "rover.csv"
        path.write_text(ROVER_HEADER + required + extra_rows, encoding="utf-8")
        return check_file(path)

    def test_minimal_rover_passes(self):
        report = self._csv()
        self.assertTrue(report.passed, format_report(report))
        self.assertEqual(len(report.accepted), 5)

    def test_wrong_unit(self):
        report = self._csv(required=ROVER_REQUIRED.replace("maxCapacity,kg,3500", "maxCapacity,m,3.5"))
        self.assertEqual(report.codes(), ["unit_mismatch"])
        self.assertIn("cannot be converted", report.errors[0].message)

    def test_unknown_unit(self):
        report = self._csv(required=ROVER_REQUIRED.replace("maxCapacity,kg,3500", "maxCapacity,sacks,3.5"))
        self.assertEqual(report.codes(), ["unit_mismatch"])
        self.assertIn("no conversion known", report.errors[0].message)

    def test_convertible_unit_is_stored_in_the_library_unit(self):
        report = self._csv(required=ROVER_REQUIRED.replace("maxCapacity,kg,3500", "maxCapacity,t,3.5"))
        self.assertTrue(report.passed, format_report(report))
        value = next(v for v in report.accepted if v.name == "maxCapacity")
        self.assertEqual((value.value, value.unit), (3500, "kg"))
        self.assertEqual((value.provenance.source_value, value.provenance.source_unit), (3.5, "t"))
        self.assertEqual(value.provenance.note, "converted from 3.5 t")
        self.assertEqual([i.code for i in report.issues if i.severity == "info"], ["unit_converted"])

    def test_counter_and_placement_are_refused(self):
        report = self._csv("totalEnergyConsumed,kWh,0,Counter.\nRegolithRover_dims.X,m,10,Placement.\n")
        self.assertEqual(report.codes(), ["not_from_provider", "not_from_provider"])

    def test_missing_value_and_text_instead_of_number(self):
        report = self._csv(required=ROVER_REQUIRED.replace("3500", "").replace("120", "large"))
        self.assertEqual(sorted(report.codes()), ["missing_value", "wrong_value_type"])

    def test_duplicate_attribute(self):
        report = self._csv("maxCapacity,kg,4000,Again.\n")
        self.assertEqual(report.codes(), ["duplicate_attribute"])

    def test_unknown_module_type(self):
        path = self.dir / "comms.csv"
        path.write_text(ROVER_HEADER.replace("RegolithRover", "CommunicationModule") + ROVER_REQUIRED,
                        encoding="utf-8")
        self.assertEqual(check_file(path).codes(), ["unknown_module_type"])


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_json_reads_like_yaml(self):
        yaml_submission = read_submission(HABITAT_EXACT)
        data = {
            "provider": yaml_submission.provider,
            "module_type": yaml_submission.module_type,
            "model_name": yaml_submission.model_name,
            "attributes": [
                {"name": a.name, "unit": a.unit, "value": a.value, "description": a.description}
                for a in yaml_submission.attributes
            ],
        }
        path = self.dir / "habitat.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        report = check_file(path)
        self.assertTrue(report.passed, format_report(report))
        self.assertEqual(len(report.accepted), 8)

    def test_excel_reads_like_csv(self):
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "attributes"
        sheet.append(["Attribute name", "Unit", "Value", "Description"])
        for line in ROVER_REQUIRED.strip().splitlines():
            name, unit, value, description = line.split(",")
            sheet.append([name, unit, float(value), description])
        metadata = workbook.create_sheet("metadata")
        for row in (("provider", "Test Provider"), ("module_type", "RegolithRover"),
                    ("model_name", "Test Rover")):
            metadata.append(row)
        path = self.dir / "rover.xlsx"
        workbook.save(path)

        report = check_file(path)
        self.assertTrue(report.passed, format_report(report))
        self.assertEqual({v.name: v.value for v in report.accepted}["maxCapacity"], 3500)

    def test_metadata_from_the_form_overrides_the_file(self):
        submission = read_submission(ROVER_EXACT, provider="Form Provider")
        self.assertEqual(submission.provider, "Form Provider")

    def test_missing_metadata_and_bad_header(self):
        path = self.dir / "rover.csv"
        path.write_text("Attribute name,Unit,Value\nmaxCapacity,kg,1\n", encoding="utf-8")
        with self.assertRaises(SubmissionReadError):
            read_submission(path)
        submission = read_submission(path, provider="P", module_type="RegolithRover", model_name="M")
        self.assertEqual(submission.attributes[0].value, 1)
        path.write_text("Name,Value\nmaxCapacity,1\n", encoding="utf-8")
        with self.assertRaises(SubmissionReadError):
            read_submission(path, provider="P", module_type="RegolithRover", model_name="M")

    def test_unsupported_format(self):
        path = self.dir / "rover.txt"
        path.write_text("x", encoding="utf-8")
        with self.assertRaises(SubmissionReadError):
            read_submission(path)


if __name__ == "__main__":
    unittest.main()
