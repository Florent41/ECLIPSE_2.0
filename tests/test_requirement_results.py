"""Step 5: result requirements of the SysML checked on the DES outputs, fleet total per module type."""

import html as html_lib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from S24.sysml.requirements import check_results, engine_of, load_result_outputs, read_requirements

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "ScenarioIndex.html"
WORKFLOW = ROOT / ".github/workflows/run_des.yml"


def isru_results(**overrides):
    """A small ISRU-engine "results" object (des_results.json), shaped like run 51336763391."""
    results = {
        "Scenario_Config": {"engine": {"mode": "isru", "schema_version": 1}},
        "ISRU_Plants": {"Fleet_Totals": {"LOX_Stored_kg": 10.11, "Energy_Consumed_kWh": 262.32}},
        "Regolith_Cargo_Rovers": {
            "Regolith Cargo Rover 1": {"Energy_Consumed_kWh": 3.0, "Total_Distance_km": 1.5},
            "Regolith Cargo Rover 2": {"Energy_Consumed_kWh": 3.5, "Total_Distance_km": 1.0},
            "Fleet_Totals": {"Num_Rovers": 2, "Energy_Consumed_kWh": 6.5, "Total_Distance_km": 2.5},
        },
        "LOX_Cargo_Rovers": {"Fleet_Totals": {"Energy_Consumed_kWh": 0.0}},
        "Solar_Power_System": {"Total_Generated_kWh": 5900.0},
        "Habitat": {"Energy_Consumed_kWh": 267.8},
    }
    results.update(overrides)
    return results


class CheckResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.requirements = read_requirements(ROOT / "clean_database/sysml/ISRU_Mission.sysml")
        cls.mapping = load_result_outputs()

    def verdicts(self, results, mapping=None):
        return {c.requirement: c for c in check_results(self.requirements, results, mapping or self.mapping)}

    def test_every_result_requirement_of_isru_mission_has_an_output(self):
        checks = self.verdicts(isru_results())
        self.assertEqual(len(checks), 7)
        self.assertEqual({c.status for c in checks.values()}, {"met", "not_met"})

    def test_a_fleet_requirement_uses_the_fleet_total_not_each_rover(self):
        # Each rover is under 5 kWh, the fleet (6.5 kWh) is not: decision of Dec 25, fleet total.
        rover = self.verdicts(isru_results())["LSP1_2_3"]
        self.assertEqual((rover.status, rover.value), ("not_met", 6.5))
        self.assertEqual(rover.output, "Regolith_Cargo_Rovers/Fleet_Totals/Energy_Consumed_kWh")
        distance = self.verdicts(isru_results())["LSP1_2_5"]
        self.assertEqual((distance.status, distance.value), ("met", 2.5))

    def test_verdicts_of_the_github_actions_run(self):
        checks = self.verdicts(isru_results())
        self.assertEqual(checks["LSP1_1_3"].status, "met")      # 10.11 kg >= 10
        self.assertEqual(checks["LSP1_8_2"].status, "not_met")  # habitat 267.8 kWh > 50
        self.assertIn("produce", checks["LSP1_1_3"].note)       # the mapping says what is uncertain

    def test_an_inactive_module_gives_no_output(self):
        results = isru_results()
        del results["Habitat"]
        habitat = self.verdicts(results)["LSP1_8_2"]
        self.assertEqual(habitat.status, "no_output")
        self.assertIn("active", habitat.message)

    def test_an_engine_without_mapping_gives_no_output(self):
        results = {"Engine": "GenericScenario", "MoEs": {}}
        self.assertEqual(engine_of(results), "generic")
        self.assertEqual({c.status for c in self.verdicts(results).values()}, {"no_output"})

    def test_a_unit_that_does_not_convert_is_not_compared(self):
        mapping = json.loads(json.dumps(self.mapping))
        mapping["engines"]["isru"]["HabitationModule.totalEnergyConsumed"]["unit"] = "kg"
        self.assertEqual(self.verdicts(isru_results(), mapping)["LSP1_8_2"].status, "unit_mismatch")

    def test_a_unit_that_converts_is_compared_in_the_requirement_unit(self):
        mapping = json.loads(json.dumps(self.mapping))
        mapping["engines"]["isru"]["HabitationModule.totalEnergyConsumed"]["unit"] = "MJ"
        habitat = self.verdicts(isru_results(), mapping)["LSP1_8_2"]
        plain = self.verdicts(isru_results())["LSP1_8_2"]
        self.assertEqual(habitat.status, "not_met")
        self.assertAlmostEqual(habitat.value, plain.value / 3.6, places=6)  # the output read as MJ, shown in kWh
        self.assertIn("converted from", habitat.note)


class RunDesRecordsTheVerdictsTests(unittest.TestCase):
    def test_workflow_checks_the_results_after_a_successful_run(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('result["requirement_results"]', text)
        self.assertIn("check_results(read_requirements(sysml_file)", text)


def find_edge():
    from tests.test_library_page_checks import find_edge as find

    return find()


def extract_function(text, name):
    start = text.index(f"function {name}(")
    depth, i = 0, text.index("{", start)
    while True:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i + 1]
        i += 1


@unittest.skipUnless(find_edge(), "needs Edge or Chromium to run the page's JavaScript")
class PageShowsTheVerdictsTests(unittest.TestCase):
    def test_requirements_block_lists_results_and_models(self):
        page = PAGE.read_text(encoding="utf-8")
        start = page.index("  // ── Requirement verdicts of a run")
        end = page.index("  function renderDesResults(data) {")
        requirements = read_requirements(ROOT / "clean_database/sysml/ISRU_Mission.sysml")
        data = {"requirement_results": [c.to_dict() for c in check_results(requirements, isru_results())],
                "static_requirements": [{"requirement": "LSP1_2_1", "name": "Rover capacity", "module_type": "RegolithRover",
                                         "attribute": "maxCapacity", "operator": ">=", "required": 5000, "unit": "kg",
                                         "status": "not_met", "value": 3500, "model": "m@v1", "message": ""}]}
        script = "\n".join([extract_function(page, "escapeHtml"), extract_function(page, "compatFormatG"),
                            page[start:end],
                            "renderDesRequirements(JSON.parse(document.getElementById('in').textContent));"])
        html = ("<html><body><script type='application/json' id='in'>" + json.dumps(data).replace("</", "<\\/")
                + "</script><div id='desRequirementsSection' style='display:none'><div id='desRequirementsWrap'></div>"
                + "</div><script>" + script + "</script></body></html>")
        folder = Path(tempfile.mkdtemp(prefix="eclipse-edge-"))
        try:
            file = folder / "page.html"
            file.write_text(html, encoding="utf-8")
            result = subprocess.run([find_edge(), "--headless=new", "--disable-gpu",
                                     f"--user-data-dir={folder / 'profile'}", "--dump-dom", file.as_uri()],
                                    capture_output=True, text=True, encoding="utf-8", timeout=120)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        dom = html_lib.unescape(result.stdout)
        self.assertIn('id="desRequirementsSection" style="display: block;"', dom, result.stderr[-1500:])
        text = re.sub(r"<[^>]+>", " ", dom)
        self.assertIn("Results (DES outputs, fleet totals)", text)
        self.assertIn("5 met · 2 not met", text)
        self.assertIn("LSP1_2_3", text)
        self.assertIn("Models (before the run)", text)
        self.assertIn("LSP1_2_1", text)


if __name__ == "__main__":
    unittest.main()
