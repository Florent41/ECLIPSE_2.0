"""Ports plan, step 7: the DoE test models with port values, stored and checked on ISRU_Mission.

The 15 DoE submissions (examples/submissions/doe/, written by tools/make_doe_submissions.py) are
stored in a temporary copy of the library. Each combination of solar array, ISRU plant and habitat
is then checked on the ISRU_Mission scenario logic, as the page and Run DES do: voltages are
compared, the plants' declared power is counted, and the PB-300 array (270-290 V bus, incompatible
on purpose) blocks every combination it is in. The page's JS engine gives the same checks.
"""

import copy
import importlib.util
import itertools
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from S24.library.compatibility import BLOCKING, check_network, network_from_scenario_logic
from S24.library.gatekeeper import check_file
from S24.library.store import build_index, store_file

ROOT = Path(__file__).resolve().parents[1]
DOE = ROOT / "examples/submissions/doe"
MISSION_JSON = ROOT / "clean_database/json/ISRU_Mission/ISRU_Mission.json"
BASE_MODELS = {
    "HabitationModule": "habitat-systems-co-hsc-surface-habitat-h-4@v1",
    "ISRUExcavation": "eclipse-baseline-isru-mission-isru-excavation-baseline@v1",
    "ISRUPlant": "eclipse-baseline-isru-mission-isru-plant-baseline@v2",
    "LOXRover": "eclipse-baseline-isru-mission-lox-rover-baseline@v2",
    "LaunchLandingZone": "eclipse-baseline-isru-mission-launch-and-landing-zone-baseline@v1",
    "PropellantDepot": "eclipse-baseline-isru-mission-propellant-depot-baseline@v1",
    "RegolithRover": "lunar-mobility-lab-lml-hauler-r-35@v2",
    "SolarPowerSystem": "eclipse-baseline-isru-mission-solar-power-system-baseline@v1",
}
SOLARS = ["helio_lunar_hl_80", "helio_lunar_hl_150", "photon_basin_pb_300"]
PLANTS = ["ilmenox_ix_1200_compact", "ilmenox_ix_2400", "oxyflow_of_3200_high_yield"]
HABITATS = ["habitat_systems_co_h_2_compact", "regolith_dwellings_rd_8"]


def load_page_checks():
    spec = importlib.util.spec_from_file_location("page_checks", Path(__file__).with_name("test_library_page_checks.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


page_checks = load_page_checks()


class DoeSubmissionTests(unittest.TestCase):
    def test_all_doe_models_pass_with_their_port_values(self):
        counts = {}
        for path in sorted(DOE.glob("*.csv")):
            report = check_file(path)
            self.assertTrue(report.passed, (path.name, [i.message for i in report.errors]))
            counts[path.stem] = sum(1 for v in report.accepted if v.status == "port")
        self.assertEqual(len(counts), 15)
        self.assertEqual({s: counts[s] for s in SOLARS}, {s: 5 for s in SOLARS})  # one voltage per out port
        self.assertEqual({p: counts[p] for p in PLANTS}, {p: 2 for p in PLANTS})  # voltage and power drawn
        self.assertEqual({h: counts[h] for h in HABITATS}, {h: 1 for h in HABITATS})


class DoeCombinationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        shutil.copytree(ROOT / "clean_database/library", cls.root / "clean_database/library")
        cls.refs = {}
        for path in sorted(DOE.glob("*.csv")):
            report, result = store_file(path, received_at="2026-12-28T00:00:00Z", root=cls.root)
            assert result is not None, (path.name, [i.message for i in report.errors])
            cls.refs[path.stem] = result.ref
        data = json.loads(MISSION_JSON.read_text(encoding="utf-8"))
        cls.logic = data["scenario_logic"]
        cls.parts = {p["name"]: p for p in data["parts"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def models(self, solar, plant, habitat):
        return {**BASE_MODELS, "SolarPowerSystem": self.refs[solar], "ISRUPlant": self.refs[plant],
                "HabitationModule": self.refs[habitat]}

    def report(self, solar, plant, habitat):
        network = network_from_scenario_logic(copy.deepcopy(self.logic), self.models(solar, plant, habitat),
                                              parts=self.parts, root=self.root)
        return check_network(network, root=self.root)

    def voltages(self, report):
        return {c.title.split("→ ")[1]: c.status for c in report.checks if c.kind == "property"}

    def test_voltages_of_each_pair(self):
        fits = self.voltages(self.report("helio_lunar_hl_80", "oxyflow_of_3200_high_yield", "regolith_dwellings_rd_8"))
        self.assertEqual(fits, {"ISRUPlant_1": "compatible", "ISRUPlant_2": "compatible", "HabitationModule": "compatible"})
        narrow = self.voltages(self.report("helio_lunar_hl_150", "oxyflow_of_3200_high_yield", "habitat_systems_co_h_2_compact"))
        self.assertEqual(narrow["ISRUPlant_1"], "uncertain")  # 115-125 V bus, plant accepts 117-123 V
        self.assertEqual(narrow["HabitationModule"], "compatible")
        blocked = self.voltages(self.report("photon_basin_pb_300", "ilmenox_ix_2400", "habitat_systems_co_h_2_compact"))
        self.assertEqual(set(blocked.values()), {"mismatch"})

    def test_declared_plant_power_is_counted_in_the_power_supply(self):
        report = self.report("helio_lunar_hl_150", "ilmenox_ix_2400", "habitat_systems_co_h_2_compact")
        supply = next(c for c in report.checks if c.title.startswith("Power supply: SolarPowerSystem"))
        self.assertIn("ISRUPlant_1", supply.notes[0])  # needs counted
        self.assertTrue(any("declared on ISRU_PowerPortIn" in n for n in supply.notes), supply.notes)

    def test_the_incompatible_array_is_pruned_from_the_doe(self):
        blocked, uncertain = [], []
        for combo in itertools.product(SOLARS, PLANTS, HABITATS):
            report = self.report(*combo)
            if any(c.status in BLOCKING for c in report.checks):
                blocked.append(combo)
            if "uncertain" in self.voltages(report).values():
                uncertain.append(combo)
        self.assertEqual(len(blocked), 6)
        self.assertTrue(all(combo[0] == "photon_basin_pb_300" for combo in blocked))
        self.assertEqual(uncertain, [("helio_lunar_hl_150", "oxyflow_of_3200_high_yield", h) for h in HABITATS])

    @unittest.skipUnless(page_checks.find_edge(), "needs Edge or Chromium to run the page's JavaScript")
    def test_the_page_engine_gives_the_same_checks(self):
        index = build_index(self.root)
        index["compatibility"] = json.loads(json.dumps(index["compatibility"]))
        for combo in [("helio_lunar_hl_150", "oxyflow_of_3200_high_yield", "habitat_systems_co_h_2_compact"),
                      ("photon_basin_pb_300", "ilmenox_ix_1200_compact", "regolith_dwellings_rd_8")]:
            models = self.models(*combo)
            out = page_checks.PageEngineMatchesPythonTests.run_engine(
                self, copy.deepcopy(self.logic), self.parts, models, [], list(models), index=index)
            key = lambda c: (c["kind"], c["title"], tuple(c["links"]))
            expected = sorted((c.to_dict() for c in self.report(*combo).checks), key=key)
            actual = sorted(out["report"]["checks"], key=key)
            self.assertEqual([(c["title"], c["status"], c["reason"]) for c in actual],
                             [(c["title"], c["status"], c["reason"]) for c in expected], combo)


if __name__ == "__main__":
    unittest.main()
