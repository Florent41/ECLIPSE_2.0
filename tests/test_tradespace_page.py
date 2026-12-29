"""Plan step g, part 3: the page's "Tradespace Study (DoE)" block in section 5, run in headless Edge.

The block's markup and script are taken from ScenarioIndex.html and run on the real library
index, the ISRU_Mission requirements and the study committed in outputs/tradespace/ISRU_Mission,
with GitHub stubbed.
"""

import html as html_lib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from S24.sysml.requirements import read_requirements
from S24.tradespace import build_factors
from tests.test_library_browser import extract_function
from tests.test_library_page_checks import find_edge

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "ScenarioIndex.html"
INDEX = json.loads((ROOT / "clean_database/library/index.json").read_text(encoding="utf-8"))
REQUIREMENTS = json.loads((ROOT / "clean_database/json/ISRU_Mission/requirements.json").read_text(encoding="utf-8"))
INPUTS = json.loads((ROOT / "outputs/scenarios/ISRU_Mission/des_results.json").read_text(encoding="utf-8"))["inputs"]
STUDY_DIR = sorted(p for p in (ROOT / "outputs/tradespace/ISRU_Mission").iterdir() if p.is_dir())[-1]  # the latest
STUDY = json.loads((STUDY_DIR / "study.json").read_text(encoding="utf-8"))


def block_parts(page):
    start = page.index("    <!-- Tradespace study:")
    markup = page[start:page.index("    <!-- /Tradespace study markup -->", start)]
    script = page[page.index("  // ── Tradespace study ──"):page.index("  // ── /Tradespace study ──")]
    engine = page[page.index("  // ── Compatibility engine (pure functions) ──"):page.index("  // ── end compatibility engine ──")]
    return markup, script, engine


def run(actions):
    """Runs the block on ISRU_Mission, then ``actions`` (JavaScript, may await); returns what ``out`` holds."""
    page = PAGE.read_text(encoding="utf-8")
    markup, script, engine = block_parts(page)
    answer = {"request_id": "x", "status": "success", "study": f"outputs/tradespace/ISRU_Mission/{STUDY_DIR.name}/study.json",
              "study_id": STUDY_DIR.name, "counts": STUDY["counts"], "messages": []}
    setup = f"""
      var libraryIndex = {json.dumps(INDEX)};
      var libraryIndexStatus = 'ready';
      var currentScenarioSlug = 'ISRU_Mission';
      var scenarioRequirements = {{slug: 'ISRU_Mission', status: 'ready', requirements: {json.dumps(REQUIREMENTS["requirements"])}}};
      const ACTIVE = {json.dumps(INPUTS["sysml_active_nodes"])};
      const STUDY = {json.dumps(STUDY)};
      const ANSWER = {json.dumps(answer)};
      const GH_OWNER = 'o', GH_REPO = 'r', GH_REF = 'page-test';
      var LOG = {{puts: [], dispatches: [], applied: [], reads: []}};
      sessionStorage.setItem('gh_pat', 'test-token');
      function getDesActiveNodes() {{ return ACTIVE.slice(); }}
      function getLibraryModelsForType(type) {{ return libraryIndex.models.filter(m => m.module_type === type); }}
      function githubHeaders() {{ return {{}}; }}
      function githubContentToText(meta) {{ return meta.content; }}
      function setLibraryModelSelection(type, ref) {{ LOG.applied.push([type, ref]); }}
      async function putGithubText(path, text) {{ LOG.puts.push([path, JSON.parse(text)]); }}
      async function getGithubContent(path) {{
        LOG.reads.push(path);
        if (path === 'outputs/tradespace/ISRU_Mission') return [{{type: 'dir', name: '{STUDY_DIR.name}'}}, {{type: 'file', name: 'cache.json'}}];
        if (path.endsWith('.result.json')) return LOG.dispatches.length ? {{content: JSON.stringify(ANSWER)}} : null;
        return null;
      }}
      window.fetch = async (url, options) => {{
        if (String(url).endsWith('/dispatches')) {{ LOG.dispatches.push(JSON.parse(options.body)); return {{status: 204}}; }}
        if (String(url).includes('/study.json')) return {{ok: true, json: async () => STUDY}};
        return {{ok: false}};
      }};
    """
    html = ("<html><body>" + markup + "<script>" + setup + engine + extract_function(page, "escapeHtml") + "\n" + script
            + "</script><pre id='out'></pre><script>(async () => { const out = {}; try {" + actions
            + "} catch (e) { out.error = String(e.stack || e); } document.getElementById('out').textContent = JSON.stringify(out);"
            + " document.body.dataset.done = 'yes'; })();</script></body></html>")
    folder = Path(tempfile.mkdtemp(prefix="eclipse-edge-"))
    try:
        file = folder / "page.html"
        file.write_text(html, encoding="utf-8")
        result = subprocess.run([find_edge(), "--headless=new", "--disable-gpu", "--virtual-time-budget=60000",
                                 f"--user-data-dir={folder / 'profile'}", "--dump-dom", file.as_uri()],
                                capture_output=True, text=True, encoding="utf-8", timeout=180)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    match = re.search(r'<pre id="out">(.*?)</pre>', result.stdout, re.S)
    assert match and match.group(1), result.stdout[-1500:] + result.stderr[-1500:]
    out = json.loads(html_lib.unescape(match.group(1)))
    assert "error" not in out, out.get("error")
    return out


def text(selector_html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_lib.unescape(selector_html))).strip()


class TradespaceBlockIsWiredTests(unittest.TestCase):
    def test_the_block_is_in_section_5_and_redrawn_with_the_library(self):
        page = PAGE.read_text(encoding="utf-8")
        section = page[page.index('<section class="section" id="des">'):page.index("</section>", page.index('<section class="section" id="des">'))]
        self.assertIn('id="tradespaceStudy"', section)
        self.assertLess(section.index('id="tradespaceStudy"'), section.index("Saved Scenario Comparison"))
        self.assertIn("renderTradespaceStudy()", extract_function(page, "refreshAfterLibraryModelChange"))

    def test_no_model_is_written_in_the_block(self):
        _, script, _ = block_parts(PAGE.read_text(encoding="utf-8"))
        for model in INDEX["models"]:
            self.assertNotIn(model["model_id"], script)


@unittest.skipUnless(find_edge(), "needs Edge or Chromium to run the page's JavaScript")
class TradespaceBlockRenderTests(unittest.TestCase):
    def test_models_are_prechecked_as_the_study_does_and_counted(self):
        out = run("""
          renderTradespaceStudy();
          await new Promise(r => setTimeout(r, 50));
          out.selection = tsSelection();
          out.count = document.getElementById('tsCount').innerHTML;
          out.disabled = [...document.querySelectorAll('#tsModels input:disabled')].map(i => [i.dataset.tsRef, i.closest('label').title]);
          const box = document.querySelector('#tsModels input[data-ts-ref^="helio-lunar-hl-150"]');
          box.checked = false; box.dispatchEvent(new Event('change'));
          out.countAfter = document.getElementById('tsCount').innerHTML;
          out.runDisabled = document.getElementById('tsRunBtn').disabled;
        """)
        factors = build_factors(INPUTS["sysml_active_nodes"], read_requirements(ROOT / "clean_database/sysml/ISRU_Mission.sysml"))
        self.assertEqual(out["selection"], {t: f.candidates for t, f in factors.items()})  # same as the Python
        self.assertIn("2 × 3 × 3 × 3 × 4 = 216 runs", text(out["count"]))
        self.assertIn("2 × 3 × 3 × 2 × 4 = 144 runs", text(out["countAfter"]))
        self.assertEqual({ref.split("@")[0] for ref, _ in out["disabled"]},
                         {item["ref"].split("@")[0] for f in factors.values() for item in f.pruned})
        self.assertTrue(all(title.startswith("Left out: ") for _, title in out["disabled"]))
        self.assertFalse(out["runDisabled"])

    def test_the_last_study_is_shown_with_its_pareto_front_and_can_be_applied(self):
        out = run("""
          renderTradespaceStudy();
          await new Promise(r => setTimeout(r, 200));
          out.list = [...document.querySelectorAll('#tsStudyList option')].map(o => o.value);
          out.results = document.getElementById('tsResults').innerHTML;
          out.points = [...document.querySelectorAll('#tsScatter [data-ts-point]')].map(g => [Number(g.dataset.tsPoint), g.dataset.tsPareto === 'true']);
          out.steps = document.querySelector('#tsScatter polyline')?.getAttribute('points').trim().split(/\\s+/).length || 0;
          out.rows = [...document.querySelectorAll('#tsTable tbody tr')].map(r => r.dataset.tsRow);
          document.querySelector('#tsTable tbody tr button').click();
          out.applied = LOG.applied;
          out.status = document.getElementById('tsStatus').innerHTML;
        """)
        completed = [r for r in STUDY["runs"] if r["status"] == "success"]
        self.assertEqual(out["list"], [STUDY_DIR.name])
        keys = [c["key"] for c in STUDY["criteria"]]
        values = lambda r: tuple(r["criteria"][k] for k in keys)
        distinct = {values(r) for r in completed}
        front = {values(r) for r in completed if r["pareto"]}
        self.assertEqual(len(out["points"]), len(distinct))  # one point per distinct pair of values
        self.assertEqual(sum(n for n, _ in out["points"]), len(completed))  # with the count of its runs
        self.assertEqual(sum(1 for _, pareto in out["points"] if pareto), len(front))
        self.assertEqual(out["steps"], 2 * len(front) - 1)  # steps: one corner between two points of the front
        self.assertEqual(len(out["rows"]), min(25, len(completed)))
        self.assertEqual(set(out["rows"][:len(STUDY["pareto"])]), set(STUDY["pareto"]))  # the front first
        summary = text(out["results"])
        counts = STUDY["counts"]
        self.assertIn(f"{counts['all']:,} combinations, {counts['after_static']} after static requirements, "
                      f"{counts['blocked']} blocked", summary)
        self.assertIn("0 feasible", summary)
        self.assertIn("Models left out before the study", summary)
        first = next(r for r in STUDY["runs"] if r["id"] == out["rows"][0])
        self.assertEqual(out["applied"], [[t, ref] for t, ref in first["models"].items()])
        self.assertIn("4.2 Phase 0", text(out["status"]))

    def test_run_study_writes_the_request_starts_the_workflow_and_shows_the_answer(self):
        out = run("""
          renderTradespaceStudy();
          await new Promise(r => setTimeout(r, 50));
          out.defaultX = document.getElementById('tsCritXMoe').value;
          document.getElementById('tsCritXMoe').value = 'Total_LOX_Delivered_kg';
          await runTradespaceStudy();
          out.log = LOG;
          out.status = document.getElementById('tsStatus').innerHTML;
          out.rows = document.querySelectorAll('#tsTable tbody tr').length;
        """)
        [(path, request)] = out["log"]["puts"]
        self.assertRegex(path, r"^outputs/tradespace/inbox/ISRU_Mission-\d+-[a-z0-9]+\.json$")
        self.assertEqual(request["scenario"], "ISRU_Mission")
        self.assertEqual(out["defaultX"], "Total_LOX_Produced_kg")
        self.assertEqual(request["criteria"], [{"moe": "Total_LOX_Delivered_kg", "goal": "max"},
                                               {"moe": "Total_System_Demand_kWh", "goal": "min"}])
        self.assertEqual(request["max_runs"], 2000)
        self.assertEqual(len(request["selected"]["SolarPowerSystem"]), 3)
        [dispatch] = out["log"]["dispatches"]
        self.assertEqual(dispatch, {"ref": "page-test", "inputs": {"request_id": request["request_id"]}})
        self.assertIn(f"Study done: {STUDY_DIR.name}", text(out["status"]))
        self.assertGreater(out["rows"], 0)


if __name__ == "__main__":
    unittest.main()
