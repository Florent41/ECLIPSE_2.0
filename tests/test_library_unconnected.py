"""Inferred links (ports plan, step 6): in ports that no link feeds."""

import unittest

from S24.library.compatibility import BLOCKING, Link, Network, Node, check_network, parse_port


def node(node_id, module_type, ports):
    return Node(node_id, module_type, {}, "", [parse_port(p) for p in ports])


def unconnected(network):
    return {c.title: c for c in check_network(network, rules={}).checks if c.status == "unconnected"}


class UnconnectedTests(unittest.TestCase):
    def setUp(self):
        self.nodes = {
            "Solar": node("Solar", "SolarPowerSystem", ["Power_PowerPortOutToISRUPlant", "Power_PowerPortOutToHabitationModule"]),
            "Plant": node("Plant", "ISRUPlant", ["ISRU_PowerPortIn", "ISRU_RegolithPortIn", "ISRU_LOXPortOut"]),
            "Exc": node("Exc", "ISRUExcavation", ["Excavation_PowerPortIn", "Excavation_RegolithPortOut"]),
            "Rover": node("Rover", "RegolithRover", ["RegolithRover_RegolithPortInOut"]),
        }

    def test_an_in_port_without_link_is_flagged_with_its_suppliers(self):
        checks = unconnected(Network("t", self.nodes, []))
        plant_power = checks["Power need: Plant is not connected"]
        self.assertIn("possible suppliers: Solar", plant_power.reason)
        self.assertEqual(plant_power.notes, ["possible supplier: Solar"])
        regolith = checks["Regolith need: Plant is not connected"]
        self.assertIn("possible suppliers: Exc", regolith.reason)
        self.assertIn("carried by RegolithRover", regolith.reason)

    def test_a_supplier_aimed_at_another_type_is_not_proposed(self):
        checks = unconnected(Network("t", self.nodes, []))
        self.assertIn("no placed module supplies Power", checks["Power need: Exc is not connected"].reason)

    def test_direct_links_and_rover_routes_feed_their_destination(self):
        links = [Link("p", "Power", "Solar", "Plant"),
                 Link("r", "Regolith", "Exc", "Plant", carrier="Rover", distance_km=2)]
        checks = unconnected(Network("t", self.nodes, links))
        self.assertEqual(sorted(checks), ["Power need: Exc is not connected"])

    def test_out_ports_and_rover_ports_are_not_needs(self):
        checks = unconnected(Network("t", self.nodes, []))
        self.assertFalse(any(t.startswith(("LOX need", "Regolith need: Rover", "Regolith need: Exc")) for t in checks))

    def test_unconnected_is_a_flag_not_a_block(self):
        self.assertNotIn("unconnected", BLOCKING)


if __name__ == "__main__":
    unittest.main()
