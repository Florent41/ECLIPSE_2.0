"""Plan step e: compatibility check between connected modules."""

import json
import tempfile
import unittest
from pathlib import Path

from S24.DES_pipeline_version.generic_scenario import validate_generic_scenario
from S24.library.compatibility import (
    Interval,
    Link,
    Network,
    Node,
    assign_model,
    check_candidates,
    check_network,
    compare,
    compute_rate,
    evaluate_interval,
    load_rules,
    network_from_mission,
    parse_port,
    schema_ports,
)
from S24.library.store import load_model, store_file

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "submissions"
# Frozen copy of the mission with its rover routes (the live file is rewritten by Run Graph and Run DES).
MISSION = ROOT / "tests" / "fixtures" / "ISRU_Mission_with_routes.json"
LIVE_MISSION = ROOT / "clean_database" / "json" / "ISRU_Mission" / "ISRU_Mission.json"
ROVER_A = "lunar-mobility-lab-lml-hauler-r-35"
ROVER_C = "regolith-haulage-inc-rhi-mule-m-50"
HABITAT = "habitat-systems-co-hsc-surface-habitat-h-4"
RULES = load_rules(ROOT)


def node(node_id, module_type, ports=True, **values):
    return Node(node_id, module_type, {k: Interval.point(v) for k, v in values.items()},
                ports=schema_ports(module_type, ROOT) if ports else None)


class BuildingBlockTests(unittest.TestCase):
    def test_interval_expression_uses_every_corner(self):
        values = {"a": Interval(1, 2), "b": Interval(4, 8)}
        self.assertEqual(evaluate_interval("a * b", values), Interval(4, 16))
        self.assertEqual(evaluate_interval("b / a", values), Interval(2, 8))
        self.assertEqual(evaluate_interval("max(a, 3) - 1", values), Interval(2, 2))

    def test_port_names_give_flow_direction_and_target(self):
        port = parse_port("Power_PowerPortOutToISRUPlant")
        self.assertEqual((port.flow, set(port.directions), port.to_type), ("Power", {"out"}, "ISRUPlant"))
        self.assertEqual(set(parse_port("RegolithRover_RegolithPortInOut").directions), {"in", "out"})
        self.assertEqual(set(parse_port("ISRU_LOXPortOut", ["out", "in"]).directions), {"in", "out"})
        self.assertIsNone(parse_port("notAPort"))
        self.assertIsNone(schema_ports("NoSuchType", ROOT))

    def test_compare_statuses(self):
        self.assertEqual(compare(Interval(5, 5), Interval(4, 4)), "compatible")
        self.assertEqual(compare(Interval(9, 9), Interval(4, 4)), "surplus")
        self.assertEqual(compare(Interval(3, 3), Interval(4, 4)), "insufficient")
        self.assertEqual(compare(Interval(5, 5), Interval(3, 7)), "uncertain")
        self.assertEqual(compare(Interval(5, 9), Interval(6, 6)), "uncertain")

    def test_rover_rate_from_rule(self):
        rover = node("R", "RegolithRover", maxCapacity=3500, hoursPerKm=3.3333)
        rate, _ = compute_rate(RULES, rover, "Regolith", "carries", {"distance_km": 5.0})
        self.assertAlmostEqual(rate.interval.lo, 3500 / (2 * 5.0 * 3.3333))
        self.assertEqual(rate.unit, "kg/h")
        rate, why = compute_rate(RULES, node("R", "RegolithRover", maxCapacity=3500), "Regolith", "carries",
                                 {"distance_km": 5.0})
        self.assertIsNone(rate)
        self.assertIn("hoursPerKm", why)

    def test_defaults_fill_missing_attributes(self):
        rate, _ = compute_rate(RULES, node("S", "SolarPowerSystem", powerOutput=50), "Power", "supplies")
        self.assertEqual(rate.interval, Interval(50, 50))


class NetworkCheckTests(unittest.TestCase):
    def power_network(self, solar_kw, *consumers):
        nodes = {"Solar": node("Solar", "SolarPowerSystem", powerOutput=solar_kw, powerDegradationFactor=1)}
        links = []
        for consumer in consumers:
            nodes[consumer.node_id] = consumer
            links.append(Link(f"to_{consumer.node_id}", "Power", "Solar", consumer.node_id))
        return Network("test", nodes, links)

    def rate_checks(self, report):
        return [check for check in report.checks if check.kind == "rate"]

    def test_shared_power_sums_the_needs(self):
        habitats = [node(f"Hab{i}", "HabitationModule", constantPowerRate=4.0) for i in (1, 2, 3)]
        report = check_network(self.power_network(10, *habitats), rules=RULES, root=ROOT)
        [check] = self.rate_checks(report)
        self.assertEqual((check.status, check.need, check.supply), ("insufficient", Interval(12, 12), Interval(10, 10)))
        self.assertFalse(report.passed)
        report = check_network(self.power_network(20, *habitats), rules=RULES, root=ROOT)
        self.assertEqual(self.rate_checks(report)[0].status, "compatible")
        report = check_network(self.power_network(30, *habitats), rules=RULES, root=ROOT)
        self.assertEqual(self.rate_checks(report)[0].status, "surplus")
        self.assertTrue(report.passed)

    def test_ranged_need_is_uncertain(self):
        zone = node("Zone", "LaunchLandingZone", utilitiesPowerRate=3, chillingPowerPerKgLox=0.001, loxCapacity=10000)
        [check] = self.rate_checks(check_network(self.power_network(8, zone), rules=RULES, root=ROOT))
        self.assertEqual(check.need, Interval(3, 13))
        self.assertEqual(check.status, "uncertain")

    def test_unrated_consumer_makes_the_total_a_lower_bound(self):
        hab = node("Hab", "HabitationModule", constantPowerRate=4.0)
        plant = node("Plant", "ISRUPlant", processingRate=100)
        [check] = self.rate_checks(check_network(self.power_network(100, hab, plant), rules=RULES, root=ROOT))
        self.assertEqual(check.status, "uncertain")
        self.assertIn("lower bound", check.reason)

    def test_rover_route_checks_transport_and_delivery(self):
        nodes = {
            "Pit": node("Pit", "ISRUExcavation"),
            "Rover": node("Rover", "RegolithRover", maxCapacity=1000, hoursPerKm=1),
            "Plant": node("Plant", "ISRUPlant", processingRate=400, conversionEfficiency=0.1),
            "LoxRover": node("LoxRover", "LOXRover", maxCapacity=100, hoursPerKm=1),
            "Depot": node("Depot", "PropellantDepot"),
        }
        links = [Link("regolith", "Regolith", "Pit", "Plant", "Rover", 1.0),
                 Link("lox", "LOX", "Plant", "Depot", "LoxRover", 10.0)]
        report = check_network(Network("t", nodes, links), rules=RULES, root=ROOT)
        by_title = {check.title: check for check in self.rate_checks(report)}
        delivery = by_title["Regolith delivery: Rover feeds Plant"]
        self.assertEqual((delivery.status, delivery.supply.lo), ("compatible", 500.0))  # 1000 kg / 2 h vs 400 kg/h: 1.25x
        transport = by_title["LOX transport: LoxRover keeps up with Plant"]
        self.assertEqual((transport.status, transport.supply.lo, transport.need.lo), ("insufficient", 5.0, 40.0))
        self.assertTrue(all(c.status == "compatible" for c in report.checks if c.kind == "ports"))

    def test_missing_port(self):
        nodes = {"Pit": node("Pit", "ISRUExcavation"), "Plant": node("Plant", "ISRUPlant", processingRate=1),
                 "Rover": node("Rover", "LOXRover", maxCapacity=1, hoursPerKm=1)}
        report = check_network(Network("t", nodes, [Link("r", "Regolith", "Pit", "Plant", "Rover", 1.0)]),
                               rules=RULES, root=ROOT)
        ports = [c for c in report.checks if c.kind == "ports"][0]
        self.assertEqual(ports.status, "missing_port")
        self.assertIn("Rover (LOXRover) has no in and out port for Regolith", ports.reason)
        solar_to_depot = self.power_network(10, node("Depot", "PropellantDepot"))
        solar_to_depot.nodes["Pit"] = node("Pit", "ISRUExcavation")
        solar_to_depot.links.append(Link("x", "Power", "Solar", "Pit"))
        self.assertTrue(check_network(solar_to_depot, rules=RULES, root=ROOT).passed)

    def test_unknown_types_are_not_failures(self):
        nodes = {"A": node("A", "Excavator", ports=False), "B": node("B", "Silo", ports=False)}
        report = check_network(Network("t", nodes, [Link("l", "Water", "A", "B")]), rules=RULES, root=ROOT)
        self.assertTrue(report.passed)
        self.assertEqual({c.status for c in report.checks}, {"unrated"})


class MissionTests(unittest.TestCase):
    """Reads ISRU_Mission and the stored library, without writing anything."""

    def setUp(self):
        self.mission = json.loads(MISSION.read_text(encoding="utf-8"))
        self.distances = {c["name"]: c["path"]["distance_km"] for c in self.mission["connections"]
                          if c.get("type") == "OperationalRoute"}

    def test_mission_network_shape(self):
        network = network_from_mission(MISSION, root=ROOT)
        self.assertIn("ISRUPlant_1", network.nodes)
        self.assertEqual(network.nodes["ISRUPlant_2"].module_type, "ISRUPlant")
        self.assertEqual(network.nodes["RegolithRover_1"].model_ref, f"{ROVER_A}@v1")
        power = [l for l in network.links if l.flow == "Power"]
        self.assertTrue(power and all(l.source == "SolarPowerSystem" for l in power))
        carried = [l for l in network.links if l.carrier]
        self.assertEqual(len(carried), len(self.distances))

    def test_regolith_routes_match_hand_calculation(self):
        report = check_network(network_from_mission(MISSION, root=ROOT), root=ROOT)
        rover = load_model(f"{ROVER_A}@v1", ROOT)
        capacity, hours = rover.value("maxCapacity").value, rover.value("hoursPerKm").value
        route = next(name for name in self.distances if "ISRUPlant_1" in name and "Regolith" in name)
        check = next(c for c in report.checks if c.title == "Regolith delivery: RegolithRover_1 feeds ISRUPlant_1")
        self.assertAlmostEqual(check.supply.lo, capacity / (2 * self.distances[route] * hours))
        self.assertEqual(check.status, "insufficient")
        self.assertFalse(report.passed)

    def test_assigning_a_model_changes_only_that_rover(self):
        base = network_from_mission(MISSION, root=ROOT)
        changed = assign_model(base, "RegolithRover_1", ROVER_C, ROOT)
        self.assertEqual(changed.nodes["RegolithRover_1"].model_ref, f"{ROVER_C}@v2")
        self.assertEqual(changed.nodes["RegolithRover_2"].model_ref, f"{ROVER_A}@v1")
        self.assertEqual(base.nodes["RegolithRover_1"].model_ref, f"{ROVER_A}@v1")
        with self.assertRaisesRegex(ValueError, "is a HabitationModule"):
            assign_model(base, "RegolithRover_1", HABITAT, ROOT)

    def test_live_mission_without_scenario_logic_still_reads(self):
        network = network_from_mission(LIVE_MISSION, root=ROOT)
        self.assertIn("SolarPowerSystem", network.nodes)
        self.assertTrue(any(link.flow == "Power" for link in network.links))

    def test_candidates_ranked_by_how_well_they_fit(self):
        results = check_candidates(network_from_mission(MISSION, root=ROOT), "RegolithRover_1", root=ROOT)
        refs = [c.ref for c, _ in results]  # the DoE rovers (stored Dec 28) rank among them
        self.assertEqual(refs[0], f"{ROVER_C}@v2")
        self.assertLess(refs.index(f"{ROVER_C}@v2"), refs.index(f"{ROVER_A}@v2"))


class GenericEngineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        library = self.root / "clean_database" / "library"
        (library / "schema").mkdir(parents=True)
        for file in (ROOT / "clean_database" / "library" / "schema").glob("*.json"):
            (library / "schema" / file.name).write_bytes(file.read_bytes())
        (library / "flow_rates.json").write_bytes((ROOT / "clean_database" / "library" / "flow_rates.json").read_bytes())
        for name in ("lunar_mobility_lab_rover_exact.csv", "regolith_haulage_inc_rover_exact.csv"):
            store_file(EXAMPLES / name, received_at="2026-12-14T10:00:00Z", root=self.root)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        (self.assets / "ISRUPlant.json").write_text(json.dumps(
            {"name": "ISRUPlant", "attributes": {"processingRate": 1000.0}, "ports": []}))

    def tearDown(self):
        self._tmp.cleanup()

    def options(self, assignments):
        return {"active_nodes": [], "scenario_config": {
            "engine": {"mode": "generic", "schema_version": 1},
            "scenario": {"library_repo_root": str(self.root)},
            "power": {"ignore_power": True},
            "scenario_builder": {
                "instances": [{"id": "ISRUExcavation", "type": "ISRUExcavation"},
                              {"id": "ISRUPlant", "type": "ISRUPlant"}],
                "resource_routes": [{"id": "haul", "flow": "Regolith", "rover_type": "RegolithRover",
                                     "rover_id": "Rover_1", "from": "ISRUExcavation", "to": "ISRUPlant",
                                     "distance_km": 1.0}],
                "module_equations": {"RegolithRover": "RegolithOut = min(RegolithIn, RoverCapacity)\nTravelTime = Distance * hoursPerKm"},
                "model_assignments": assignments,
            }}}

    def warnings(self, assignments):
        messages = validate_generic_scenario(self.options(assignments), raise_error=False, asset_root=self.assets)
        return [m for m in messages if m.startswith("[WARNING] Compatibility")]

    def test_validation_warns_when_an_assigned_model_cannot_feed_the_plant(self):
        # 3500 kg / (2 km x 3.3333 h/km) = 525 kg/h < 1000 kg/h; 5000 kg / 2 h = 2500 kg/h.
        [warning] = self.warnings({"Rover_1": ROVER_A})
        self.assertIn("insufficient", warning)
        self.assertIn("Regolith delivery: Rover_1 feeds ISRUPlant", warning)
        self.assertEqual(self.warnings({"Rover_1": ROVER_C}), [])

    def test_no_check_without_assigned_models(self):
        self.assertEqual(self.warnings({}), [])


if __name__ == "__main__":
    unittest.main()
