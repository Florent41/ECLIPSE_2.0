"""Flow types (ports plan, step 1): flows.json, typed ports in the SysML template, parser, engine."""

import json
import re
import unittest
from pathlib import Path

from S24.sysml.parser import parse_sysml  # before S24.jsonio: the two packages import each other
from S24.jsonio.json_parser import build_part_json_representation, validate_connections
from S24.library.compatibility import load_flows, load_rules, page_compatibility_data, parse_port
from S24.library.units import convertible, parse_unit

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "clean_database/sysml/ECLIPSE_Project.sysml"
PORT_NAME_RE = re.compile(r"_([A-Za-z0-9]+?)Port(?:InOut|In|Out)")


def all_parts(parts):
    for part in parts.values():
        yield part
        yield from all_parts(part.children)


class FlowFileTests(unittest.TestCase):
    def setUp(self):
        self.flows = load_flows()

    def test_the_three_flows_have_a_readable_rate_unit(self):
        self.assertEqual(sorted(self.flows), ["LOX", "Power", "Regolith"])
        for name, flow in self.flows.items():
            self.assertIsNotNone(parse_unit(flow["rate_unit"]), name)
            for prop, spec in flow.get("properties", {}).items():
                self.assertIsNotNone(parse_unit(spec["unit"]), f"{name}.{prop}")

    def test_power_shares_a_voltage(self):
        self.assertEqual(self.flows["Power"]["properties"]["voltage"]["unit"], "V")

    def test_every_rate_rule_is_in_its_flow_unit(self):
        for module_type, by_flow in load_rules().items():
            for flow, roles in by_flow.items():
                self.assertIn(flow, self.flows, f"{module_type}: unknown flow {flow}")
                for role, rule in roles.items():
                    self.assertTrue(convertible(rule["unit"], self.flows[flow]["rate_unit"]),
                                    f"{module_type} {flow} {role}: {rule['unit']}")

    def test_the_page_gets_the_flows(self):
        self.assertEqual(page_compatibility_data()["flows"], self.flows)
        index = json.loads((ROOT / "clean_database/library/index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["compatibility"]["flows"], self.flows)


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.model = parse_sysml(TEMPLATE.read_text(encoding="utf-8"))
        self.flows = load_flows()

    def test_item_defs_match_the_flow_file(self):
        self.assertEqual(sorted(self.model.item_defs), sorted(self.flows))
        for name, attributes in self.model.item_defs.items():
            self.assertIn("rate", attributes, name)
            for prop in self.flows[name].get("properties", {}):
                self.assertIn(prop, attributes, f"{name}.{prop}")

    def test_every_port_item_is_typed_by_the_flow_of_its_name(self):
        ports = [(part.name, name, port) for part in all_parts(self.model.parts) for name, port in part.ports.items()]
        self.assertEqual(len(ports), 16)
        for part, name, port in ports:
            types = set(port["item_types"])
            self.assertEqual(len(types), 1, f"{part}.{name}: {port['item_types']}")
            flow = types.pop()
            self.assertIn(flow, self.flows, f"{part}.{name}")
            self.assertEqual(PORT_NAME_RE.search(name).group(1), flow, f"{part}.{name}")

    def test_typing_the_ports_changes_nothing_else(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        untyped = parse_sysml(re.sub(r"(item \w+) : \w+;", r"\1;", text))
        self.assertEqual(validate_connections(self.model), validate_connections(untyped))
        self.assertEqual(self.model.interfaces, untyped.interfaces)
        self.assertEqual(len(self.model.interfaces), 9)
        for typed, plain in zip(all_parts(self.model.parts), all_parts(untyped.parts)):
            self.assertEqual(typed.attributes_raw, plain.attributes_raw, typed.name)
            self.assertEqual({n: (p["direction"], p["items"]) for n, p in typed.ports.items()},
                             {n: (p["direction"], p["items"]) for n, p in plain.ports.items()}, typed.name)


class ParserTests(unittest.TestCase):
    SYSML = """package P {
    item def Power { attribute rate : Real; attribute voltage : Real; }
    item def Water {
        attribute rate : Real;
    }
    part A {
        attribute x = 1;
        port A_PowerPortIn { in item PowerIn : Power; }
        port A_WaterSupply {
            out item WaterOut : Water;
        }
        port A_LOXPortInOut {
            out item LOXOut;
            in item LOXIn;
        }
    }
    part B { attribute y = 2; }
}"""

    def setUp(self):
        self.model = parse_sysml(self.SYSML)
        self.ports = self.model.parts["A"].ports

    def test_item_defs(self):
        self.assertEqual(self.model.item_defs, {"Power": ["rate", "voltage"], "Water": ["rate"]})

    def test_typed_untyped_and_one_line_ports(self):
        self.assertEqual(self.ports["A_PowerPortIn"],
                         {"name": "A_PowerPortIn", "direction": ["in"], "items": ["PowerIn"], "item_types": ["Power"]})
        self.assertEqual(self.ports["A_WaterSupply"]["item_types"], ["Water"])
        self.assertEqual(self.ports["A_LOXPortInOut"]["direction"], ["out", "in"])
        self.assertEqual(self.ports["A_LOXPortInOut"]["item_types"], ["", ""])
        self.assertEqual(self.model.parts["A"].attributes_raw, {"x": "1"})
        self.assertEqual(list(self.model.parts), ["A", "B"])  # one-line port and item def close their braces

    def test_json_port_carries_its_flow_when_typed(self):
        ports = {p["name"]: p for p in build_part_json_representation(self.model.parts["A"], namespace="P")["ports"]}
        self.assertEqual(ports["A_PowerPortIn"]["flow"], "Power")
        self.assertEqual(ports["A_WaterSupply"]["flow"], "Water")
        self.assertNotIn("flow", ports["A_LOXPortInOut"])


class PortTests(unittest.TestCase):
    def test_flow_from_the_name(self):
        port = parse_port("ISRU_LOXPortOut")
        self.assertEqual((port.flow, set(port.directions)), ("LOX", {"out"}))

    def test_type_wins_over_the_name(self):
        self.assertEqual(parse_port("ISRU_LOXPortOut", ["out"], "Regolith").flow, "Regolith")

    def test_a_typed_port_needs_no_naming_convention(self):
        port = parse_port("A_WaterSupply", ["out"], "Water")
        self.assertEqual((port.flow, set(port.directions)), ("Water", {"out"}))
        self.assertIsNone(parse_port("A_WaterSupply", ["out"]))
        self.assertIsNone(parse_port("A_WaterSupply", [], "Water"))


if __name__ == "__main__":
    unittest.main()
