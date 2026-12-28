"""Propagation along rover routes (ports plan, step 5): a plant short of regolith makes less LOX."""

import unittest

from S24.library.compatibility import Interval, Link, Network, Node, check_network, load_rules, parse_port


def node(node_id, module_type, ports, values):
    return Node(node_id, module_type, {k: Interval.point(v) if not isinstance(v, Interval) else v
                                       for k, v in values.items()}, "", [parse_port(p) for p in ports])


class PropagationTests(unittest.TestCase):
    def setUp(self):
        self.rules = load_rules()
        self.build_nodes()

    def build_nodes(self):
        self.nodes = {
            "Exc": node("Exc", "ISRUExcavation", ["Excavation_RegolithPortOut"], {}),
            "Plant": node("Plant", "ISRUPlant", ["ISRU_RegolithPortIn", "ISRU_LOXPortOut"],
                          {"processingRate": 1600, "conversionEfficiency": 0.1}),  # 160 kg/h LOX at full rate
            "RegRover": node("RegRover", "RegolithRover", ["RegolithRover_RegolithPortInOut"],
                             {"maxCapacity": 1000, "hoursPerKm": 1}),              # 1000 / (2 × 5 km) = 100 kg/h
            "LoxRover": node("LoxRover", "LOXRover", ["LOXRover_LOXPortInOut"],
                             {"maxCapacity": 100, "hoursPerKm": 1}),               # 100 / (2 × 1 km) = 50 kg/h
            "Depot": node("Depot", "PropellantDepot", ["Propellant_LOXPortIn"], {}),
        }
        self.regolith = Link("reg", "Regolith", "Exc", "Plant", carrier="RegRover", distance_km=5)
        self.lox = Link("lox", "LOX", "Plant", "Depot", carrier="LoxRover", distance_km=1)

    def transport(self, links):
        report = check_network(Network("t", self.nodes, links), rules=self.rules)
        return next(c for c in report.checks if c.title == "LOX transport: LoxRover keeps up with Plant")

    def test_lox_supply_is_capped_by_the_regolith_received(self):
        check = self.transport([self.regolith, self.lox])
        self.assertEqual(check.need, Interval.point(10))  # 100 kg/h regolith × 0.1
        self.assertEqual(check.supply, Interval.point(50))
        self.assertEqual(check.status, "surplus")
        self.assertTrue(any("limited by the Regolith received (100 kg/h): 10 kg/h instead of 160 kg/h" in n
                            for n in check.notes), check.notes)

    def test_without_a_regolith_route_the_supply_is_not_capped(self):
        check = self.transport([self.lox])
        self.assertEqual(check.need, Interval.point(160))
        self.assertEqual(check.status, "insufficient")

    def test_enough_regolith_leaves_the_supply_at_full_rate(self):
        self.nodes["RegRover"].values["maxCapacity"] = Interval.point(50000)  # 5000 kg/h, above 1600
        check = self.transport([self.regolith, self.lox])
        self.assertEqual(check.need, Interval.point(160))
        self.assertFalse(any("limited by" in n for n in check.notes))

    def test_several_routes_are_summed(self):
        second = Link("reg2", "Regolith", "Exc", "Plant", carrier="RegRover", distance_km=5)
        check = self.transport([self.regolith, second, self.lox])
        self.assertEqual(check.need, Interval.point(20))  # (100 + 100) × 0.1

    def test_a_range_propagates(self):
        self.nodes["RegRover"].values["hoursPerKm"] = Interval(1, 2)  # 50–100 kg/h of regolith
        check = self.transport([self.regolith, self.lox])
        self.assertEqual(check.need, Interval(5, 10))

    def test_a_declared_lox_rate_is_capped_too(self):
        self.nodes["Plant"].values["ISRU_LOXPortOut.rate"] = Interval.point(120)
        check = self.transport([self.regolith, self.lox])
        self.assertEqual(check.need, Interval.point(10))

    def test_delivery_uses_the_capped_supply(self):
        self.nodes["Depot"] = node("Depot", "HabitationModule", ["Propellant_LOXPortIn"], {})
        rules = dict(self.rules)
        rules["HabitationModule"] = {"LOX": {"needs": {"value": "8", "unit": "kg/h"}}}
        report = check_network(Network("t", self.nodes, [self.regolith, self.lox]), rules=rules)
        delivery = next(c for c in report.checks if c.title == "LOX delivery: LoxRover feeds Depot")
        self.assertEqual(delivery.supply, Interval.point(10))  # min(50 carried, 10 produced)
        self.assertEqual(delivery.status, "compatible")


if __name__ == "__main__":
    unittest.main()
