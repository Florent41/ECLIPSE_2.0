"""Plan step g: tradespace study (S24/tradespace), on ISRU_Mission with the library's models.

The library holds the 15 fictional DoE models since Dec 28 (examples/submissions/doe/), so
the counts below follow from them: 6 x 4 x 4 x 4 x 3 = 1,152 combinations, 216 after the
models that break a static requirement are left out.
"""

import hashlib
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

import jsonschema

from S24.sysml.requirements import read_requirements
from S24.tradespace import FullFactorial, RandomSample, build_factors, pareto, run_study
from S24.tradespace.request import run_request
from S24.tradespace.study import Criterion, scenario_of

ROOT = Path(__file__).resolve().parents[1]
INPUTS = json.loads((ROOT / "outputs/scenarios/ISRU_Mission/des_results.json").read_text(encoding="utf-8"))["inputs"]
SYSML = ROOT / "clean_database/sysml/ISRU_Mission.sysml"
SCHEMA = json.loads((ROOT / "schemas/tradespace/study.schema.json").read_text(encoding="utf-8"))


def digest(paths):
    sha = hashlib.sha256()
    for path in sorted(p for base in paths for p in ([base] if base.is_file() else base.rglob("*")) if p.is_file()):
        sha.update(str(path).encode())
        sha.update(path.read_bytes())
    return sha.hexdigest()


class FactorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.factors = build_factors(INPUTS["sysml_active_nodes"], read_requirements(SYSML))

    def test_counts(self):
        sizes = {t: (len(f.candidates), len(f.pruned)) for t, f in self.factors.items()}
        self.assertEqual(math.prod(a + b for a, b in sizes.values()), 1152)
        self.assertEqual(math.prod(a for a, _ in sizes.values()), 216)

    def test_models_that_break_a_static_requirement_are_left_out_with_the_reason(self):
        pruned = {item["ref"].split("@")[0]: item["reasons"] for f in self.factors.values() for item in f.pruned}
        expected = {
            "selene-rovers-sr-light-3": ["LSP1_2_1", "LSP1_2_4"],
            "lunar-mobility-lab-lml-hauler-r-35": ["LSP1_2_1"],
            "mare-logistics-ml-cryo-light-3": ["LSP1_3_1", "LSP1_3_2"],
            "ilmenox-ix-1200-compact": ["LSP1_1_1"],
            "helio-lunar-hl-80": ["LSP1_6_1", "LSP1_6_2"],
            "regolith-dwellings-rd-8": ["LSP1_8_1"],
        }
        self.assertEqual({m: [r.split()[0] for r in reasons] for m, reasons in pruned.items()}, expected)

    def test_selection_and_exclusion(self):
        factors = build_factors(["SolarPowerSystem"], read_requirements(SYSML),
                                selected={"SolarPowerSystem": ["helio-lunar-hl-150", "helio-lunar-hl-80"]})
        solar = factors["SolarPowerSystem"]
        self.assertEqual(solar.candidates, ["helio-lunar-hl-150@v1"])
        reasons = {item["ref"]: item["reasons"][0] for item in solar.pruned}
        self.assertEqual(reasons["photon-basin-pb-300@v1"], "not selected for this study")
        self.assertTrue(reasons["helio-lunar-hl-80@v1"].startswith("LSP1_6_1"))
        excluded = build_factors(["SolarPowerSystem"], read_requirements(SYSML), exclude=["photon-basin-pb-300"])
        self.assertNotIn("photon-basin-pb-300@v1", excluded["SolarPowerSystem"].candidates)


class EnumerationTests(unittest.TestCase):
    LEVELS = {"A": ["a1", "a2", "a3"], "B": ["b1", "b2"], "C": ["c1", "c2", "c3", "c4"]}

    def test_full_factorial(self):
        combos = list(FullFactorial().combinations(self.LEVELS))
        self.assertEqual(len(combos), 24)
        self.assertEqual(len({tuple(c.values()) for c in combos}), 24)
        self.assertEqual(combos[1], {"A": "a1", "B": "b1", "C": "c2"})  # last type fastest

    def test_random_sample_is_reproducible_and_inside_the_full_plan(self):
        full = [tuple(c.values()) for c in FullFactorial().combinations(self.LEVELS)]
        sample = [tuple(c.values()) for c in RandomSample(10, seed=3).combinations(self.LEVELS)]
        self.assertEqual(len(set(sample)), 10)
        self.assertTrue(set(sample) <= set(full))
        self.assertEqual(sample, sorted(sample, key=full.index))
        self.assertEqual(sample, [tuple(c.values()) for c in RandomSample(10, seed=3).combinations(self.LEVELS)])
        self.assertNotEqual(sample, [tuple(c.values()) for c in RandomSample(10, seed=4).combinations(self.LEVELS)])


class ParetoTests(unittest.TestCase):
    def test_front(self):
        points = {"a": [10, 5], "b": [8, 3], "c": [7, 6], "d": [10, 5], "e": [12, 9], "f": [6, 3]}
        # max on the first, min on the second: c is beaten by a, f by b; a and d tie
        self.assertEqual(pareto(points, ["max", "min"]), ["e", "a", "d", "b"])
        self.assertEqual(pareto(points, ["max", "max"]), ["e"])

    def test_criterion_parse(self):
        c = Criterion.parse("Total_LOX_Produced_kg:max")
        self.assertEqual((c.moe, c.unit, c.goal), ("Total_LOX_Produced_kg", "kg", "max"))
        with self.assertRaises(ValueError):
            Criterion.parse("Total_LOX_Produced_kg:more")


class SmallStudyTests(unittest.TestCase):
    """A real study of 6 combinations: 2 regolith rovers x 3 solar arrays, the IX-2400 plant."""

    SELECTED = {
        "RegolithRover": ["regolith-haulage-inc-rhi-mule-m-50", "mare-logistics-ml-titan-9"],
        "SolarPowerSystem": ["eclipse-baseline-isru-mission-solar-power-system-baseline", "helio-lunar-hl-150",
                             "photon-basin-pb-300"],
        "ISRUPlant": ["ilmenox-ix-2400"],
        "LOXRover": ["eclipse-baseline-isru-mission-lox-rover-baseline"],
        "HabitationModule": ["habitat-systems-co-hsc-surface-habitat-h-4"],
    }

    @classmethod
    def setUpClass(cls):
        scenario_files = [ROOT / "clean_database/json/ISRU_Mission", SYSML, ROOT / "clean_database/library/log.jsonl"]
        before = digest(scenario_files)
        cls.cache = {}
        cls.first = run_study(INPUTS, selected=cls.SELECTED, cache=cls.cache)
        cls.second = run_study(INPUTS, selected=cls.SELECTED, cache=cls.cache)
        cls.unchanged = before == digest(scenario_files)

    def test_scenario(self):
        self.assertEqual(scenario_of(INPUTS), "ISRU_Mission")
        self.assertEqual(self.first["scenario"]["sysml_file"], "clean_database/sysml/ISRU_Mission.sysml")

    def test_conforms_to_the_schema(self):
        jsonschema.validate(self.first, SCHEMA)
        jsonschema.validate(self.second, SCHEMA)

    def test_counts_and_blocking(self):
        counts = self.first["counts"]
        self.assertEqual((counts["after_static"], counts["blocked"], counts["run"], counts["from_cache"]), (6, 2, 4, 0))
        blocked = [r for r in self.first["runs"] if r["status"] == "blocked"]
        self.assertEqual({r["models"]["SolarPowerSystem"] for r in blocked}, {"photon-basin-pb-300@v1"})
        self.assertTrue(all("do not overlap" in r["compatibility"]["blocking"][0] for r in blocked))
        self.assertEqual(self.first["fixed"]["ISRUPlant"], "ilmenox-ix-2400@v1")  # one model kept,
        self.assertEqual(self.first["factors"]["ISRUPlant"]["candidates"], ["ilmenox-ix-2400@v1"])  # others listed
        self.assertIn({"ref": "oxyflow-of-3200-high-yield@v1", "reasons": ["not selected for this study"]},
                      self.first["factors"]["ISRUPlant"]["pruned"])
        self.assertIn("ISRUExcavation", self.first["fixed"])

    def test_runs_have_outputs_and_verdicts(self):
        for run in self.first["runs"]:
            if run["status"] == "success":
                self.assertIn("Total_LOX_Delivered_kg", run["moes"])
                self.assertEqual(set(run["criteria"]), {"lox_produced", "energy"})
                self.assertEqual(run["feasible"], run["requirements"]["not_met"] == 0)
            elif run["status"] == "error":
                self.assertTrue(run["errors"])
        ran = [r for r in self.first["runs"] if r["status"] == "success"]
        self.assertTrue(ran)
        self.assertTrue(all(r["pareto"] == (r["id"] in self.first["pareto"]) for r in ran))

    def test_models_change_the_results(self):
        # With IX-2400, the baseline array and the Mule M-50 run out of power at different hours;
        # Titan 9 with HL-150 completes the mission.
        outcomes = {(r["models"]["RegolithRover"], r["models"]["SolarPowerSystem"]):
                    r["errors"][0].split("]")[0] if r["status"] == "error" else r["status"]
                    for r in self.first["runs"] if r["status"] != "blocked"}
        self.assertEqual(len(outcomes), 4)
        self.assertEqual(len(set(outcomes.values())), 4, outcomes)
        self.assertTrue(any(r["status"] == "error" and "POWER FAILURE" in r["errors"][0] for r in self.first["runs"]))

    def test_second_pass_comes_from_the_cache_with_the_same_results(self):
        self.assertEqual(self.second["counts"]["from_cache"], self.second["counts"]["run"])
        strip = lambda study: [{k: v for k, v in r.items() if k != "seconds"} for r in study["runs"]]
        self.assertEqual(strip(self.first), strip(self.second))

    def test_scenario_files_and_library_log_are_not_written(self):
        self.assertTrue(self.unchanged)


class RequestTests(unittest.TestCase):
    """A study asked by the page (outputs/tradespace/inbox/<id>.json), answered as run_tradespace.yml does."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        for rel in ("clean_database/sysml/ISRU_Mission.sysml", "outputs/scenarios/ISRU_Mission/des_results.json"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, self.root / rel)
        shutil.copytree(ROOT / "clean_database/json/ISRU_Mission", self.root / "clean_database/json/ISRU_Mission")
        self.inbox = self.root / "outputs/tradespace/inbox"
        self.inbox.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def ask(self, request_id, request):
        (self.inbox / f"{request_id}.json").write_text(json.dumps(request), encoding="utf-8")
        answer = run_request(request_id, self.root)
        self.assertFalse((self.inbox / f"{request_id}.json").exists())  # the request is removed
        written = json.loads((self.inbox / f"{request_id}.result.json").read_text(encoding="utf-8"))
        self.assertEqual(written, answer)
        return answer

    def test_study_from_the_last_run_des(self):
        answer = self.ask("req-1", {
            "scenario": "ISRU_Mission",
            "selected": {**SmallStudyTests.SELECTED, "SolarPowerSystem": ["helio-lunar-hl-150", "photon-basin-pb-300"],
                         "RegolithRover": ["mare-logistics-ml-titan-9"]},
            "criteria": [{"moe": "Total_LOX_Produced_kg", "goal": "max"}, {"moe": "Total_System_Demand_kWh", "goal": "min"}],
        })
        self.assertEqual(answer["status"], "success", answer["messages"])
        self.assertEqual((answer["counts"]["run"], answer["counts"]["blocked"]), (1, 1))
        study = json.loads((self.root / answer["study"]).read_text(encoding="utf-8"))
        jsonschema.validate(study, SCHEMA)
        self.assertEqual(study["request_id"], "req-1")
        self.assertEqual([c["key"] for c in study["criteria"]], ["lox_produced", "energy"])  # the default keys
        self.assertTrue(answer["study"].startswith("outputs/tradespace/ISRU_Mission/"))
        self.assertTrue((self.root / "outputs/tradespace/ISRU_Mission/cache.json").is_file())

    def test_a_scenario_without_placed_modules_is_studied_with_a_warning(self):
        path = self.root / "clean_database/json/ISRU_Mission/ISRU_Mission.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.pop("scenario_logic", None)
        path.write_text(json.dumps(data), encoding="utf-8")
        answer = self.ask("req-6", {"scenario": "ISRU_Mission", "selected": {
            **SmallStudyTests.SELECTED, "SolarPowerSystem": ["photon-basin-pb-300"],
            "RegolithRover": ["mare-logistics-ml-titan-9"]}})
        self.assertEqual(answer["status"], "success")
        self.assertEqual((answer["counts"]["blocked"], answer["counts"]["run"]), (0, 1))  # PB-300 is run
        self.assertIn("Compatibility not checked", answer["messages"][0])

    def test_bad_requests_get_an_answer(self):
        cases = {
            "req-2": ({"scenario": "../etc"}, "invalid scenario"),
            "req-3": ({"scenario": "NoSuchScenario"}, "no Run DES yet"),
            "req-4": ({"scenario": "ISRU_Mission", "max_runs": 999999}, "max_runs"),
            "req-5": ({"scenario": "ISRU_Mission", "criteria": [{"moe": "x;y"}]}, "criteria"),
        }
        for request_id, (request, text) in cases.items():
            answer = self.ask(request_id, request)
            self.assertEqual(answer["status"], "error")
            self.assertIn(text, answer["messages"][0])
        self.assertIn("no request file", run_request("req-missing", self.root)["messages"][0])
        self.assertIn("invalid request id", run_request("../x", self.root)["messages"][0])


if __name__ == "__main__":
    unittest.main()
