"""ScenarioIndex.html reads the team repository by default; ?branch= (or ?ref=), ?owner= and ?repo= can point it at a branch or a fork."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "ScenarioIndex.html").read_text(encoding="utf-8")


class RepositoryTargetTests(unittest.TestCase):
    def test_defaults_are_the_team_repository(self):
        match = re.search(r'const defaults = \{owner: "([^"]+)", repo: "([^"]+)", ref: "([^"]+)"\};', PAGE)
        self.assertIsNotNone(match)
        self.assertEqual(match.groups(), ("arthur12-ux", "ECLIPSE_2.0", "main"))

    def test_constants_come_from_the_target(self):
        for name, key in (("GH_OWNER", "owner"), ("GH_REPO", "repo"), ("GH_REF", "ref")):
            self.assertRegex(PAGE, rf"const {name}\s*= GH_TARGET\.{key};")
        self.assertEqual(len(re.findall(r"const GH_OWNER\s*=", PAGE)), 1)

    def test_parameters_are_validated_and_flagged(self):
        for name in ("owner", "repo", "ref"):
            self.assertRegex(PAGE, rf"{name}: \(v\) => ")
        self.assertIn("params.get('branch') || params.get('ref')", PAGE)
        self.assertIn("badge.id = 'ghBranchBadge'", PAGE)

    def test_index_lists_every_scenario_file(self):
        index = json.loads((ROOT / "clean_database" / "scenarios" / "index.json").read_text(encoding="utf-8"))
        listed = {entry["id"] for entry in index["scenarios"]}
        self.assertIn("ISRU_Mission", listed)
        for entry in index["scenarios"]:
            self.assertTrue((ROOT / entry["path"]).is_file(), entry["path"])


if __name__ == "__main__":
    unittest.main()
