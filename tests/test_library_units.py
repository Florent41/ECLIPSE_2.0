"""Unit conversion (ports plan, step 3): parser, gatekeeper units, rate comparison."""

import json
import unittest
from pathlib import Path

from S24.library.compatibility import Interval, Rate, _rate_check, _sum_rates, in_unit
from S24.library.schema import list_module_types, load_module_schema
from S24.library.units import UnitError, convert, convertible, parse_unit

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "clean_database/library/units.json"


class ParserTests(unittest.TestCase):
    def test_simple_conversions(self):
        self.assertEqual(convert(3.5, "t", "kg"), 3500)
        self.assertEqual(convert(2500, "W", "kW"), 2.5)
        self.assertEqual(convert(1, "MWh", "kWh"), 1000)
        self.assertEqual(convert(48, "kg/day", "kg/h"), 2)
        self.assertEqual(convert(95, "%", "fraction"), 0.95)
        self.assertEqual(convert(1, "m^3", "liters"), 1000)
        self.assertEqual(convert(10000, "cm²", "m²"), 1)
        self.assertEqual(convert(60, "min/km", "h/km"), 1)

    def test_compound_units_read_left_to_right(self):
        self.assertTrue(convertible("kWh/km/kg", "kWh/(kg·km)"))
        self.assertTrue(convertible("kWh/kg/h", "kW/kg"))
        self.assertEqual(convert(1, "1/°", "1/rad"), convert(1, "rad", "°"))

    def test_different_dimensions_do_not_convert(self):
        self.assertFalse(convertible("kg", "m"))
        self.assertFalse(convertible("kW", "kWh"))
        self.assertFalse(convertible("J/kWh", "%"))  # a dimensionless ratio is not a percentage
        with self.assertRaises(UnitError):
            convert(1, "kg", "m")

    def test_unreadable_units_only_match_themselves(self):
        for unit in ("kWh/kg O₂", "distance (unspecified)", "kg LOX / kg regolith", "—", "boolean", "×"):
            self.assertIsNone(parse_unit(unit), unit)
            self.assertTrue(convertible(unit, unit), unit)
        self.assertFalse(convertible("kWh/kg O₂", "kWh/kg"))

    def test_every_atom_is_readable(self):
        atoms = json.loads(UNITS.read_text(encoding="utf-8"))["atoms"]
        for name in atoms:
            self.assertIsNotNone(parse_unit(name), name)

    def test_schema_units_that_should_convert_are_readable(self):
        units = {spec.unit for module_type in list_module_types()
                 for spec in load_module_schema(module_type).attributes}
        for unit in ("kg", "kW", "kWh", "kg/h", "km", "m", "m²", "m³", "h/km", "kW/kg", "kWh/kg",
                     "kWh/km/kg", "1/°", "°", "liters", "g/mol", "m/s²", "kWh/kg/h", "J/kWh", "fraction"):
            if unit in units:
                self.assertIsNotNone(parse_unit(unit), unit)


class RateTests(unittest.TestCase):
    def test_rate_in_another_unit(self):
        rate = in_unit(Rate(Interval(24, 48), "kg/day"), "kg/h")
        self.assertEqual((rate.interval.lo, rate.interval.hi, rate.unit), (1, 2, "kg/h"))
        self.assertIsNone(in_unit(Rate(Interval.point(1), "kg/h"), "kW"))

    def test_rates_in_convertible_units_are_compared(self):
        check = _rate_check("Power supply", "Power", ["l1"], ["a", "b"],
                            Rate(Interval.point(100), "kW"), Rate(Interval.point(60000), "W"), [], [], 2.0)
        self.assertEqual(check.status, "compatible")
        self.assertEqual((check.need.lo, check.unit), (60, "kW"))
        self.assertTrue(any("converted" in note for note in check.notes))

    def test_rates_in_other_dimensions_stay_unrated(self):
        check = _rate_check("x", "Power", ["l1"], ["a", "b"],
                            Rate(Interval.point(100), "kW"), Rate(Interval.point(1), "kg/h"), [], [], 2.0)
        self.assertEqual(check.status, "unrated")
        self.assertIn("units differ", check.reason)

    def test_sum_of_rates_in_mixed_units(self):
        total = _sum_rates([Rate(Interval.point(1), "kW"), Rate(Interval(500, 1500), "W")])
        self.assertEqual((total.interval.lo, total.interval.hi, total.unit), (1.5, 2.5, "kW"))
        self.assertIsNone(_sum_rates([Rate(Interval.point(1), "kW"), Rate(Interval.point(1), "kg")]))


if __name__ == "__main__":
    unittest.main()
