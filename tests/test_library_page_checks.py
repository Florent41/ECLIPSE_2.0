"""Step 3 checks: compatibility badges and static requirements (page, Python, Run DES)."""

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from S24.library.compatibility import BLOCKING, check_network, network_from_scenario_logic
from S24.library.scenario_overrides import check_before_run, check_library_models
from S24.sysml.requirements import check_static, parse_requirements, read_requirements

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "ScenarioIndex.html"
MISSION_JSON = ROOT / "clean_database/json/ISRU_Mission/ISRU_Mission.json"
MISSION_SYSML = ROOT / "clean_database/sysml/ISRU_Mission.sysml"
INDEX = ROOT / "clean_database/library/index.json"
MODELS = {
    "HabitationModule": "habitat-systems-co-hsc-surface-habitat-h-4@v1",
    "ISRUExcavation": "eclipse-baseline-isru-mission-isru-excavation-baseline@v1",
    "ISRUPlant": "eclipse-baseline-isru-mission-isru-plant-baseline@v2",
    "LOXRover": "eclipse-baseline-isru-mission-lox-rover-baseline@v2",
    "LaunchLandingZone": "eclipse-baseline-isru-mission-launch-and-landing-zone-baseline@v1",
    "PropellantDepot": "eclipse-baseline-isru-mission-propellant-depot-baseline@v1",
    "RegolithRover": "lunar-mobility-lab-lml-hauler-r-35@v2",
    "SolarPowerSystem": "eclipse-baseline-isru-mission-solar-power-system-baseline@v1",
}


UNIT_CASES = [["t", "kg"], ["kg/day", "kg/h"], ["W", "kW"], ["kWh/km/kg", "kWh/(kg·km)"], ["m^3", "liters"],
              ["cm²", "m²"], ["1/°", "1/rad"], ["%", "fraction"], ["J/kWh", "%"], ["kg", "m"],
              ["kWh/kg O₂", "kWh/kg"], ["kWh/kg O₂", "kWh/kg O₂"], ["—", "—"], ["(0 to 1)", "%"]]


def mission():
    return json.loads(MISSION_JSON.read_text(encoding="utf-8"))


class RequirementParserTests(unittest.TestCase):
    def test_isru_mission_requirements_are_sorted_by_kind(self):
        requirements = read_requirements(MISSION_SYSML)
        kinds = {req.id: req.kind for req in requirements}
        self.assertEqual(len(requirements), 29)
        self.assertEqual(sum(k == "static" for k in kinds.values()), 11)
        self.assertEqual(sum(k == "result" for k in kinds.values()), 7)
        self.assertEqual(sum(k == "unchecked" for k in kinds.values()), 11)
        self.assertEqual(kinds["LSP1_2_1"], "static")      # maxCapacity: a model value
        self.assertEqual(kinds["LSP1_1_3"], "result")      # LOXStored: a simulation counter
        self.assertEqual(kinds["LSP1_1_2"], "unchecked")   # text only
        self.assertNotIn("LSP1_1", kinds)                  # container of requirements only

    def test_subject_is_inherited_and_resolved_to_the_module_type(self):
        req = {r.id: r for r in read_requirements(MISSION_SYSML)}
        self.assertEqual((req["LSP1_2_1"].module_type, req["LSP1_2_1"].attribute), ("RegolithRover", "maxCapacity"))
        self.assertEqual((req["LSP1_2_1"].operator, req["LSP1_2_1"].value, req["LSP1_2_1"].unit), (">=", 5000.0, "kg"))
        self.assertEqual(req["LSP1_1_1"].module_type, "ISRUPlant")
        self.assertEqual(req["LSP1_5_2"].value, 6.5e-6)
        self.assertIn("whole architecture", req["M_LSP1_001"].reason)
        self.assertIn("not of the form", req["M_LSP1_004"].reason)

    def test_braces_in_comments_and_packages_without_requirement_are_ignored(self):
        text = """
        package Parts { part def X { attribute a = 1; } }
        package MyRequirements {
            requirement <R1> 'One' {
                doc /* a { strange } doc */
                subject x :> Top.Widget;
                require constraint { x.mass <= 3.5 }
            }
        }"""
        reqs = parse_requirements(text)
        self.assertEqual([(r.id, r.module_type, r.attribute, r.operator, r.value, r.doc) for r in reqs],
                         [("R1", "Widget", "mass", "<=", 3.5, "a { strange } doc")])

    def test_static_check_flags_a_model_below_the_requirement(self):
        values = {"RegolithRover": ("m@v1", {"maxCapacity": 3500, "batteryCapacity": {"value": 120}})}
        checks = {c.requirement: c for c in check_static(read_requirements(MISSION_SYSML), values)}
        self.assertEqual(checks["LSP1_2_1"].status, "not_met")
        self.assertEqual(checks["LSP1_2_4"].status, "met")
        self.assertEqual(set(c.module_type for c in checks.values()), {"RegolithRover"})

    def test_run_graph_writes_the_requirements_next_to_the_scenario_json(self):
        source = (ROOT / "S24/pipeline/sysml_pipeline_runner.py").read_text(encoding="utf-8")
        self.assertIn("write_requirements_json(SYSML_FILE", source)
        stored = json.loads((ROOT / "clean_database/json/ISRU_Mission/requirements.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["counts"], {"static": 11, "result": 7, "unchecked": 11})


class ScenarioLogicNetworkTests(unittest.TestCase):
    def test_page_logic_of_isru_mission_gives_rate_flags_and_no_blocking_link(self):
        data = mission()
        parts = {p["name"]: p for p in data["parts"]}
        report = check_network(network_from_scenario_logic(data["scenario_logic"], MODELS, parts=parts))
        statuses = {c.title: c.status for c in report.checks}
        self.assertEqual(statuses["Regolith delivery: RegolithRover_1 feeds ISRUPlant_1"], "insufficient")
        self.assertEqual(statuses["LOX transport: LOXRover_1 keeps up with ISRUPlant_1"], "surplus")
        self.assertFalse(any(c.status in BLOCKING for c in report.checks))
        self.assertEqual(report.models["RegolithRover_2"], MODELS["RegolithRover"])

    def test_a_link_without_matching_ports_blocks_the_run(self):
        data = mission()
        data["scenario_logic"]["sysml_interfaces"].append({
            "id": "bad", "flow": "LOX", "from_port": "Power_PowerPortOutToHabitationModule",
            "to_port": "Habitation_PowerPortIn", "from_instances": ["SolarPowerSystem"],
            "to_instances": ["HabitationModule"]})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ISRU_Mission.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            models, errors = check_library_models(list(MODELS), MODELS)
            self.assertEqual(errors, [])
            out = check_before_run(path, MISSION_SYSML, models)
        self.assertEqual(len(out["errors"]), 1)
        # The interface names Power ports for a LOX link: a mismatch (ports plan, step 4), which blocks too.
        self.assertIn("mismatch", out["errors"][0])
        self.assertIn("Habitation_PowerPortIn carries Power, the link carries LOX", out["errors"][0])
        self.assertTrue(any("Requirement not met: LSP1_2_1" in w for w in out["warnings"]))

    def test_check_before_run_on_isru_mission(self):
        models, _ = check_library_models(list(MODELS), MODELS)
        out = check_before_run(MISSION_JSON, MISSION_SYSML, models)
        self.assertEqual(out["errors"], [])
        self.assertEqual(sum(w.startswith("[WARNING] Compatibility (insufficient)") for w in out["warnings"]), 2)
        not_met = [c["requirement"] for c in out["static_requirements"] if c["status"] == "not_met"]
        self.assertEqual(not_met, ["LSP1_2_1"])


class PageAndWorkflowTextTests(unittest.TestCase):
    page = PAGE.read_text(encoding="utf-8")

    def test_page_shows_badges_and_feeds_the_validation(self):
        self.assertIn("${renderLibraryChecks(moduleType)}", self.page)
        self.assertIn("const checks = getLibraryCheckMessages();", self.page)
        self.assertIn("const COMPAT_BLOCKING = new Set(['missing_port', 'mismatch']);", self.page)
        self.assertIn("loadScenarioRequirements(slug);", self.page)
        self.assertIn("requirements.json", self.page)

    def test_index_carries_rules_and_ports(self):
        data = json.loads(INDEX.read_text(encoding="utf-8"))["compatibility"]
        self.assertEqual(data["blocking"], sorted(BLOCKING))
        self.assertIn("RegolithRover", data["rules"])
        self.assertIn("ISRU_RegolithPortIn", [p["name"] for p in data["ports"]["ISRUPlant"]])

    def test_run_des_checks_again_and_records_the_results(self):
        workflow = (ROOT / ".github/workflows/run_des.yml").read_text(encoding="utf-8")
        self.assertIn("check_before_run(scenario_json_path, sysml_file, chosen_models)", workflow)
        self.assertIn('result["compatibility"] = step3_checks["compatibility"]', workflow)
        self.assertIn('result["static_requirements"] = step3_checks["static_requirements"]', workflow)


def find_edge():
    candidates = [os.environ.get("EDGE_PATH", ""),
                  r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                  r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                  shutil.which("msedge") or "", shutil.which("chromium") or "", shutil.which("google-chrome") or ""]
    return next((c for c in candidates if c and Path(c).is_file()), None)


@unittest.skipUnless(find_edge(), "needs Edge or Chromium to run the page's JavaScript")
class PageEngineMatchesPythonTests(unittest.TestCase):
    """The page's compatibility engine gives the same checks as the Python on ISRU_Mission."""

    def run_engine(self, logic, parts, models_js, requirements, types, index=None):
        page = PAGE.read_text(encoding="utf-8")
        start = page.index("  // ── Compatibility engine (pure functions) ──")
        end = page.index("  // ── end compatibility engine ──")
        index = index or json.loads(INDEX.read_text(encoding="utf-8"))
        payload = {"logic": logic, "parts": parts, "models": models_js, "index": index,
                   "requirements": requirements, "types": types, "unitCases": UNIT_CASES}
        script = page[start:end] + """
  const input = JSON.parse(document.getElementById('in').textContent);
  const models = {};
  Object.entries(input.models).forEach(([type, ref]) => {
    const [id, version] = ref.split('@');
    const model = input.index.models.find(m => m.model_id === id);
    const entry = model.versions.find(v => v.version === version);
    models[type] = {ref, values: compatModelValues(entry), raw: entry.values};
  });
  const network = compatBuildNetwork(input.logic, models, input.parts, input.index.compatibility.ports);
  const report = compatCheckNetwork(network, input.index.compatibility.rules, input.index.compatibility.surplus_ratio,
    input.index.compatibility.units, input.index.compatibility.flows);
  const unitCases = input.unitCases.map(([from, to]) => compatUnitFactor(from, to, input.index.compatibility.units));
  const raw = {};
  Object.entries(models).forEach(([type, m]) => { raw[type] = {ref: m.ref, values: m.raw}; });
  const requirements = compatCheckStaticRequirements(input.requirements, raw, input.types);
  document.getElementById('out').textContent = JSON.stringify({report, requirements, unitCases});
"""
        html = ("<html><body><script type='application/json' id='in'>"
                + json.dumps(payload).replace("</", "<\\/") + "</script><pre id='out'></pre><script>"
                + script + "</script></body></html>")
        folder = Path(tempfile.mkdtemp(prefix="eclipse-edge-"))
        try:
            file = folder / "engine.html"
            file.write_text(html, encoding="utf-8")
            result = subprocess.run(
                [find_edge(), "--headless=new", "--disable-gpu", f"--user-data-dir={folder / 'profile'}",
                 "--dump-dom", file.as_uri()],
                capture_output=True, text=True, encoding="utf-8", timeout=120)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        match = re.search(r"<pre id=\"out\">(.*?)</pre>", result.stdout, re.S)
        self.assertTrue(match and match.group(1), result.stdout[-1500:] + result.stderr[-1500:])
        import html as html_lib
        return json.loads(html_lib.unescape(match.group(1)))

    def test_same_checks_with_port_values(self):
        """Ports plan steps 2 and 4: declared rates win over the rules; voltages and port flows are
        compared; both engines give the same checks."""
        from S24.library.compatibility import Interval
        declared = {
            "ISRUPlant": {"ISRU_RegolithPortIn.rate": (1200, 1500), "ISRU_PowerPortIn.rate": (40, 60),
                          "ISRU_LOXPortOut.rate": (90, 90), "ISRU_PowerPortIn.voltage": (90, 150)},  # within: fits
            "SolarPowerSystem": {"Power_PowerPortOutToISRUPlant.voltage": (100, 140),
                                 "Power_PowerPortOutToHabitationModule.voltage": (100, 140),
                                 "Power_PowerPortOutToLaunchLandingZone.voltage": (100, 140)},
            "HabitationModule": {"Habitation_PowerPortIn.voltage": (200, 240)},       # no overlap: mismatch
            "LaunchLandingZone": {"LaunchZone_PowerPortIn.voltage": (120, 160)},      # part overlap: uncertain
        }
        index = json.loads(INDEX.read_text(encoding="utf-8"))
        for module_type, values in declared.items():
            model_id, version = MODELS[module_type].split("@")
            entry = next(v for m in index["models"] if m["model_id"] == model_id for v in m["versions"]
                         if v["version"] == version)
            for name, (lo, hi) in values.items():
                entry["values"][name] = ({"value": lo, "value_min": None, "value_max": None} if lo == hi else
                                         {"value": None, "value_min": lo, "value_max": hi}) | {"unit": "", "category": "ports_flows"}
        data = mission()
        logic = copy.deepcopy(data["scenario_logic"])
        logic["sysml_interfaces"].append({   # a LOX link between Power ports: mismatch
            "id": "bad", "flow": "LOX", "from_port": "Power_PowerPortOutToHabitationModule",
            "to_port": "Habitation_PowerPortIn", "from_instances": ["SolarPowerSystem"],
            "to_instances": ["HabitationModule"]})
        parts = {p["name"]: p for p in data["parts"]}
        out = self.run_engine(logic, parts, MODELS, [], list(MODELS), index=index)

        network = network_from_scenario_logic(logic, MODELS, parts=parts)
        for node in network.nodes.values():
            node.values.update({name: Interval(lo, hi) for name, (lo, hi) in declared.get(node.module_type, {}).items()})
        python = check_network(network)
        key = lambda c: (c["kind"], c["title"], tuple(c["links"]))
        expected = sorted((c.to_dict() for c in python.checks), key=key)
        actual = sorted(out["report"]["checks"], key=key)
        self.assertEqual([(c["title"], c["status"], c["reason"]) for c in actual],
                         [(c["title"], c["status"], c["reason"]) for c in expected])
        self.assertTrue(any("declared on ISRU_RegolithPortIn" in note for c in expected for note in c["notes"]))
        statuses = {(c["kind"], c["title"]): c["status"] for c in expected}
        self.assertEqual(statuses[("property", "Power voltage: SolarPowerSystem → ISRUPlant_1")], "compatible")
        self.assertEqual(statuses[("property", "Power voltage: SolarPowerSystem → HabitationModule")], "mismatch")
        self.assertEqual(statuses[("property", "Power voltage: SolarPowerSystem → LaunchLandingZone")], "uncertain")
        self.assertEqual(statuses[("ports", "LOX ports: SolarPowerSystem → HabitationModule")], "mismatch")

    def test_same_unconnected_checks(self):
        """Ports plan step 6: in ports no link feeds are flagged with their possible suppliers, in both engines."""
        data = mission()
        logic = copy.deepcopy(data["scenario_logic"])
        logic["sysml_interfaces"] = [i for i in logic["sysml_interfaces"] if i["id"] != "sysml_interface_5"]
        logic["resource_routes"] = [r for r in logic["resource_routes"]
                                    if not (r.get("to") == "ISRUPlant_2" and r.get("flow") == "Regolith")]
        parts = {p["name"]: p for p in data["parts"]}
        out = self.run_engine(logic, parts, MODELS, [], list(MODELS))
        python = check_network(network_from_scenario_logic(logic, MODELS, parts=parts))
        key = lambda c: (c["kind"], c["title"], tuple(c["links"]))
        expected = sorted((c.to_dict() for c in python.checks), key=key)
        actual = sorted(out["report"]["checks"], key=key)
        self.assertEqual([(c["title"], c["status"], c["reason"], c["notes"]) for c in actual],
                         [(c["title"], c["status"], c["reason"], c["notes"]) for c in expected])
        unconnected = {c["title"]: c["reason"] for c in expected if c["status"] == "unconnected"}
        self.assertIn("Regolith need: ISRUPlant_2 is not connected", unconnected)
        self.assertIn("carried by RegolithRover", unconnected["Regolith need: ISRUPlant_2 is not connected"])
        power = [r for t, r in unconnected.items() if t.startswith("Power need: ISRUExcavation")]
        self.assertTrue(power and all("possible suppliers: SolarPowerSystem" in r for r in power))

    def test_same_checks_and_requirement_results(self):
        data = mission()
        logic = copy.deepcopy(data["scenario_logic"])
        parts = {p["name"]: p for p in data["parts"]}
        requirements = [r.to_dict() for r in read_requirements(MISSION_SYSML)]
        out = self.run_engine(logic, parts, MODELS, requirements, list(MODELS))

        python = check_network(network_from_scenario_logic(logic, MODELS, parts=parts))
        key = lambda c: (c["kind"], c["title"], tuple(c["links"]))
        expected = sorted((c.to_dict() for c in python.checks), key=key)
        actual = sorted(out["report"]["checks"], key=key)
        self.assertEqual([(c["kind"], c["title"], c["status"]) for c in actual],
                         [(c["kind"], c["title"], c["status"]) for c in expected])
        for js, py in zip(actual, expected):
            for side in ("supply", "need"):
                if py[side] is None:
                    self.assertIsNone(js[side])
                else:
                    self.assertAlmostEqual(js[side]["lo"], py[side]["min"], places=6)
                    self.assertAlmostEqual(js[side]["hi"], py[side]["max"], places=6)
            self.assertEqual(js["reason"], py["reason"])

        values = {}
        from S24.library.store import load_model
        for module_type, ref in MODELS.items():
            model = load_model(ref)
            values[module_type] = (model.ref, {v.name: v.value for v in model.all_values()})
        py_req = [(c.requirement, c.status, c.value) for c in check_static(read_requirements(MISSION_SYSML), values)]
        js_req = [(c["requirement"], c["status"], c["value"]) for c in out["requirements"]]
        self.assertEqual(js_req, py_req)

        from S24.library.units import convertible, factor
        for (source, target), js in zip(UNIT_CASES, out["unitCases"]):
            if convertible(source, target):
                self.assertAlmostEqual(js, factor(source, target), places=9, msg=f"{source} -> {target}")
            else:
                self.assertIsNone(js, f"{source} -> {target}")


if __name__ == "__main__":
    unittest.main()
