"""Range comparison and blocking (ports plan, step 4)."""

import unittest

from S24.library.compatibility import (BLOCKING, Interval, Link, Network, Node, check_network, compare,
                                       parse_port, relation)


def node(node_id, module_type, ports, values=None):
    return Node(node_id, module_type, dict(values or {}), "", [parse_port(p) for p in ports])


class RelationTests(unittest.TestCase):
    def test_the_six_positions(self):
        need = Interval(10, 20)
        cases = {
            "below": Interval(2, 8), "above": Interval(25, 30),
            "overlaps_low": Interval(5, 15), "overlaps_high": Interval(15, 25),
            "contains": Interval(5, 25), "inside": Interval(12, 18),
        }
        for expected, supply in cases.items():
            self.assertEqual(relation(supply, need), expected, expected)

    def test_edges(self):
        self.assertEqual(relation(Interval(10, 20), Interval(10, 20)), "contains")  # equal ranges
        self.assertEqual(relation(Interval(5, 10), Interval(10, 20)), "overlaps_low")  # touching
        self.assertEqual(relation(Interval.point(15), Interval(10, 20)), "inside")
        self.assertEqual(relation(Interval(10, 20), Interval.point(15)), "contains")

    def test_rate_statuses_follow_the_positions(self):
        need = Interval(10, 20)
        self.assertEqual(compare(Interval(2, 8), need), "insufficient")
        for supply in (Interval(5, 15), Interval(15, 25), Interval(5, 25), Interval(12, 18)):
            self.assertEqual(compare(supply, need), "uncertain")
        self.assertEqual(compare(Interval(20, 30), need), "compatible")
        self.assertEqual(compare(Interval(45, 50), need), "surplus")


class PortMismatchTests(unittest.TestCase):
    def check(self, link, *nodes):
        report = check_network(Network("t", {n.node_id: n for n in nodes}, [link]), rules={})
        return [c for c in report.checks if c.kind == "ports"][0]

    def test_named_port_of_another_flow(self):
        solar = node("Solar", "SolarPowerSystem", ["Power_PowerPortOutToHabitationModule"])
        habitat = node("Hab", "HabitationModule", ["Habitation_PowerPortIn"])
        check = self.check(Link("l", "LOX", "Solar", "Hab", source_port="Power_PowerPortOutToHabitationModule",
                                destination_port="Habitation_PowerPortIn"), solar, habitat)
        self.assertEqual(check.status, "mismatch")
        self.assertIn("Habitation_PowerPortIn carries Power, the link carries LOX", check.reason)
        self.assertIn("mismatch", BLOCKING)

    def test_port_of_the_flow_going_the_wrong_way(self):
        plant = node("Plant", "ISRUPlant", ["ISRU_LOXPortOut"])
        depot = node("Depot", "PropellantDepot", ["Propellant_LOXPortIn"])
        check = self.check(Link("l", "LOX", "Depot", "Plant"), plant, depot)
        self.assertEqual(check.status, "mismatch")
        self.assertIn("has LOX ports but none out", check.reason)

    def test_no_port_of_the_flow_is_still_missing_port(self):
        plant = node("Plant", "ISRUPlant", ["ISRU_LOXPortOut"])
        habitat = node("Hab", "HabitationModule", ["Habitation_PowerPortIn"])
        self.assertEqual(self.check(Link("l", "LOX", "Plant", "Hab"), plant, habitat).status, "missing_port")

    def test_matching_ports_pass(self):
        plant = node("Plant", "ISRUPlant", ["ISRU_LOXPortOut"])
        depot = node("Depot", "PropellantDepot", ["Propellant_LOXPortIn"])
        check = self.check(Link("l", "LOX", "Plant", "Depot", source_port="ISRU_LOXPortOut",
                                destination_port="Propellant_LOXPortIn"), plant, depot)
        self.assertEqual(check.status, "compatible")


class VoltageTests(unittest.TestCase):
    def voltage(self, supply, need, link=None):
        solar = node("Solar", "SolarPowerSystem", ["Power_PowerPortOutToISRUPlant", "Power_PowerPortOutToHabitationModule"],
                     {"Power_PowerPortOutToISRUPlant.voltage": Interval(*supply),
                      "Power_PowerPortOutToHabitationModule.voltage": Interval(900, 1000)} if supply else {})
        plant = node("Plant", "ISRUPlant", ["ISRU_PowerPortIn"], {"ISRU_PowerPortIn.voltage": Interval(*need)} if need else {})
        report = check_network(Network("t", {"Solar": solar, "Plant": plant},
                                       [link or Link("l", "Power", "Solar", "Plant")]), rules={})
        return [c for c in report.checks if c.kind == "property"]

    def test_supply_within_the_accepted_range_fits(self):
        [check] = self.voltage((115, 125), (110, 130))
        self.assertEqual(check.status, "compatible")
        [equal] = self.voltage((110, 130), (110, 130))
        self.assertEqual(equal.status, "compatible")
        self.assertEqual((check.unit, check.title), ("V", "Power voltage: Solar → Plant"))
        self.assertIn("Power_PowerPortOutToISRUPlant", check.reason)  # the port to the plant, not to the habitat

    def test_a_supply_that_may_leave_the_accepted_range_is_uncertain(self):
        for supply in ((100, 140), (90, 120), (120, 150)):  # wider, overlapping low, overlapping high
            [check] = self.voltage(supply, (110, 130))
            self.assertEqual(check.status, "uncertain", supply)

    def test_disjoint_ranges_block(self):
        for supply in ((24, 28), (200, 240)):
            [check] = self.voltage(supply, (110, 130))
            self.assertEqual(check.status, "mismatch", supply)
            self.assertIn("do not overlap", check.reason)

    def test_no_check_when_a_side_declares_nothing(self):
        self.assertEqual(self.voltage(None, (110, 130)), [])
        self.assertEqual(self.voltage((100, 140), None), [])

    def test_named_port_is_used(self):
        link = Link("l", "Power", "Solar", "Plant", source_port="Power_PowerPortOutToHabitationModule",
                    destination_port="ISRU_PowerPortIn")
        [check] = self.voltage((115, 125), (110, 130), link)
        self.assertEqual(check.status, "mismatch")  # the named port gives 900–1000 V

    def test_rover_links_have_no_property_check(self):
        rover = node("Rover", "RegolithRover", ["RegolithRover_RegolithPortInOut"])
        exc = node("Exc", "ISRUExcavation", ["Excavation_RegolithPortOut"])
        plant = node("Plant", "ISRUPlant", ["ISRU_RegolithPortIn"])
        report = check_network(Network("t", {"Rover": rover, "Exc": exc, "Plant": plant},
                                       [Link("r", "Regolith", "Exc", "Plant", carrier="Rover", distance_km=2)]), rules={})
        self.assertFalse([c for c in report.checks if c.kind == "property"])


if __name__ == "__main__":
    unittest.main()
