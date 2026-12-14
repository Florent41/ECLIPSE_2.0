"""The DES settings that describe a module start from the module's values.

Behaviour checked in a browser (headless Edge, ISRU_Mission): rover payload,
energy and speed and the habitat power follow the active modules; a user edit
is saved as an override, flagged and resettable; a payload above the module
capacity blocks the run. These tests guard the wiring in the page.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = ROOT / "ScenarioIndex.html"


class ModuleDefaultsUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = INDEX_PATH.read_text(encoding="utf-8")

    def test_rover_sliders_follow_the_module_and_record_user_edits(self):
        for slider in ("desRoverEnergy", "desRoverTravel"):
            tag = re.search(rf'<input id="{slider}"[^>]*>', self.html, re.S).group(0)
            self.assertIn("onDesModuleSettingInput(this,event)", tag)
            self.assertIn('step="any"', tag)  # module values are not snapped to the slider grid
            self.assertIn(f'id="{slider}ModuleNote"', self.html)
        self.assertIn("attribute: 'energyPerKmPerKg'", self.html)
        self.assertIn("attribute: 'hoursPerKm'", self.html)
        self.assertIn("event.isTrusted", self.html)  # restored form values are not overrides

    def test_module_values_are_applied_when_a_scenario_or_graph_loads(self):
        self.assertGreaterEqual(self.html.count("syncDesModuleDefaultsFromSysML();"), 4)  # graph load, preset, saved scenario, reset
        sync = self.html[self.html.index("function syncDesPowerDefaultsFromSysML"):]
        self.assertIn("syncDesModuleDefaultsFromSysML();", sync[:800])

    def test_payload_starts_from_capacity_and_is_checked_against_it(self):
        render = self.html[self.html.index("function renderRoverPayloadControls"):]
        self.assertIn("getRoverModuleCapacity(key)", render[:1500])
        self.assertIn("getRoverPayloadCapacityErrors().forEach", self.html)
        self.assertIn("max_capacity_kg: Number.isFinite(getRoverModuleCapacity('regolith'))", self.html)

    def test_average_power_follows_the_module_unless_overridden(self):
        ensure = self.html[self.html.index("function ensurePowerModel"):]
        self.assertIn("model.mode === 'average' && modulePower", ensure[:1500])
        self.assertIn("setModuleValueOverride(`power.${moduleId}`", self.html)

    def test_overrides_are_saved_with_the_scenario(self):
        # up42Scenario is saved as scenario_logic, so the overrides travel with it.
        self.assertIn("up42Scenario.moduleValueOverrides", self.html)
        self.assertIn("scenario_logic: cloneScenarioValue(up42Scenario)", self.html)


if __name__ == "__main__":
    unittest.main()
