"""Port values in the library (ports plan, step 2): submission, storage, declared rates."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from S24.library.compatibility import (Interval, Node, check_network, compute_rate, declared_rate, load_flows,
                                       load_rules, model_values, network_from_scenario_logic, parse_port)
from S24.library.gatekeeper import check_file
from S24.library.store import load_model, store_file

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "clean_database/library"
PLANT = "eclipse-baseline-isru-mission-isru-plant-baseline@v2"


def plant_csv(extra_rows: str) -> str:
    """A submission with the baseline ISRU plant's required values, plus ``extra_rows``."""
    model = load_model(PLANT)
    rows = "".join(f"{v.name},{v.unit},{v.value},\n" for v in model.values["performances"])
    return ("# provider: Test Provider\n# module_type: ISRUPlant\n# model_name: Port Plant\n"
            "Attribute name,Unit,Value,Description\n" + rows + extra_rows)


class GatekeeperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, extra_rows):
        path = self.dir / "plant.csv"
        path.write_text(plant_csv(extra_rows), encoding="utf-8")
        return check_file(path)

    def port_values(self, report):
        return {v.name: v for v in report.accepted if v.status == "port"}

    def test_rate_and_voltage_as_number_and_ranges(self):
        report = self.check("ISRU_PowerPortIn.rate,kW,40..60,\nISRU_PowerPortIn.voltage,V,110 to 130,\n"
                            "ISRU_LOXPortOut.rate,kg/h,96,\n")
        self.assertTrue(report.passed, [i.message for i in report.errors])
        values = self.port_values(report)
        self.assertEqual((values["ISRU_PowerPortIn.rate"].value_min, values["ISRU_PowerPortIn.rate"].value_max), (40, 60))
        self.assertEqual(values["ISRU_PowerPortIn.voltage"].unit, "V")
        self.assertEqual((values["ISRU_LOXPortOut.rate"].value, values["ISRU_LOXPortOut.rate"].unit), (96, "kg/h"))

    def test_port_values_are_converted_to_the_flow_unit(self):
        values = self.port_values(self.check("ISRU_RegolithPortIn.rate,t/h,1.2..1.6,\nISRU_PowerPortIn.rate,W,50000,\n"))
        regolith = values["ISRU_RegolithPortIn.rate"]
        self.assertEqual((regolith.value_min, regolith.value_max, regolith.unit), (1200, 1600, "kg/h"))
        self.assertEqual(regolith.provenance.source_unit, "t/h")
        self.assertEqual((values["ISRU_PowerPortIn.rate"].value, values["ISRU_PowerPortIn.rate"].unit), (50, "kW"))

    def test_wrong_port_values_are_refused(self):
        report = self.check("ISRU_LOXPortOut.voltage,V,120,\n"      # LOX has no voltage
                            "ISRU_PowerPortIn.rate,kg/h,3,\n"       # not a power unit
                            "ISRU_RegolithPortIn.rate,kg/h,9..2,\n"  # min above max
                            "ISRU_LOXPortOut.rate,kg/h,lots,\n"      # not a number
                            "ISRU_NoSuchPortIn.rate,kW,3,\n")        # not a port of the type
        self.assertEqual(sorted(report.codes()), ["unit_mismatch", "unknown_attribute", "unknown_attribute",
                                                  "wrong_value_type", "wrong_value_type"])

    def test_json_list_range(self):
        path = self.dir / "plant.json"
        model = load_model(PLANT)
        attributes = [{"name": v.name, "unit": v.unit, "value": v.value} for v in model.values["performances"]]
        attributes.append({"name": "ISRU_PowerPortIn.voltage", "unit": "V", "value": [110, 130]})
        path.write_text(json.dumps({"provider": "P", "module_type": "ISRUPlant", "model_name": "J",
                                    "attributes": attributes}), encoding="utf-8")
        value = self.port_values(check_file(path))["ISRU_PowerPortIn.voltage"]
        self.assertEqual((value.value_min, value.value_max), (110, 130))


class StoreTests(unittest.TestCase):
    """Writes go to a temporary library that reuses the real schemas, flows and rules."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        library = self.root / "clean_database/library"
        (library / "schema").mkdir(parents=True)
        for file in (LIBRARY / "schema").glob("*.json"):
            (library / "schema" / file.name).write_bytes(file.read_bytes())
        for name in ("flows.json", "flow_rates.json", "units.json"):
            (library / name).write_bytes((LIBRARY / name).read_bytes())

    def tearDown(self):
        self.tmp.cleanup()

    def test_port_values_are_stored_in_ports_flows_and_read_as_rates(self):
        path = self.root / "plant.csv"
        path.write_text(plant_csv("ISRU_PowerPortIn.rate,kW,40..60,\nISRU_RegolithPortIn.rate,kg/h,1500,\n"),
                        encoding="utf-8")
        report, result = store_file(path, root=self.root)
        self.assertIsNotNone(result, [i.message for i in report.errors])
        model = load_model(result.ref, self.root)
        self.assertEqual(sorted(v.name for v in model.values["ports_flows"]),
                         ["ISRU_PowerPortIn.rate", "ISRU_RegolithPortIn.rate"])
        _, _, values = model_values(result.ref, self.root)
        self.assertEqual(values["ISRU_PowerPortIn.rate"], Interval(40, 60))
        self.assertIn("processingRate", values)


class DeclaredRateTests(unittest.TestCase):
    def setUp(self):
        self.flows = load_flows()
        self.rules = load_rules()
        ports = [parse_port(n) for n in ("ISRU_PowerPortIn", "ISRU_RegolithPortIn", "ISRU_LOXPortOut")]
        self.plant = Node("ISRUPlant_1", "ISRUPlant", {"processingRate": Interval.point(1600),
                                                       "conversionEfficiency": Interval.point(0.1)}, "", ports)

    def test_rule_without_declared_rate(self):
        rate, _ = compute_rate(self.rules, self.plant, "Regolith", "needs", flows=self.flows)
        self.assertEqual(rate.interval, Interval.point(1600))
        self.assertIsNone(declared_rate(self.plant, "Regolith", "needs", self.flows))

    def test_declared_rate_wins_over_the_rule(self):
        self.plant.values["ISRU_RegolithPortIn.rate"] = Interval(1200, 1500)
        rate, _ = compute_rate(self.rules, self.plant, "Regolith", "needs", flows=self.flows)
        self.assertEqual((rate.interval, rate.unit), (Interval(1200, 1500), "kg/h"))
        self.assertIn("declared on ISRU_RegolithPortIn", rate.note)

    def test_declared_power_need_gives_a_rate_where_no_rule_exists(self):
        rate, why = compute_rate(self.rules, self.plant, "Power", "needs", flows=self.flows)
        self.assertIsNone(rate)
        self.plant.values["ISRU_PowerPortIn.rate"] = Interval(40, 60)
        rate, _ = compute_rate(self.rules, self.plant, "Power", "needs", flows=self.flows)
        self.assertEqual((rate.interval, rate.unit), (Interval(40, 60), "kW"))

    def test_several_out_ports_are_summed_only_when_all_are_declared(self):
        names = ["Power_PowerPortOutToISRUPlant", "Power_PowerPortOutToHabitationModule"]
        solar = Node("SolarPowerSystem_1", "SolarPowerSystem", {"Power_PowerPortOutToISRUPlant.rate": Interval.point(30)},
                     "", [parse_port(n) for n in names])
        self.assertIsNone(declared_rate(solar, "Power", "supplies", self.flows))
        solar.values["Power_PowerPortOutToHabitationModule.rate"] = Interval(5, 10)
        self.assertEqual(declared_rate(solar, "Power", "supplies", self.flows).interval, Interval(35, 40))

    def test_rover_ports_keep_the_carry_rule(self):
        rover = Node("RegolithRover_1", "RegolithRover", {"RegolithRover_RegolithPortInOut.rate": Interval.point(5)},
                     "", [parse_port("RegolithRover_RegolithPortInOut")])
        for role in ("supplies", "needs", "carries"):
            self.assertIsNone(declared_rate(rover, "Regolith", role, self.flows))


if __name__ == "__main__":
    unittest.main()
