"""The page's "Library" panel: a read-only tree of clean_database/library."""

import html as html_lib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "ScenarioIndex.html"
INDEX = ROOT / "clean_database/library/index.json"


def find_edge():
    from tests.test_library_page_checks import find_edge as find

    return find()


def extract_function(text, name):
    start = text.index(f"function {name}(")
    depth, i = 0, text.index("{", start)
    while True:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i + 1]
        i += 1


def browser_parts(page):
    markup = page[page.index("<!-- Library browser:"):page.index("<!-- /Library browser markup -->")]
    start = page.index("  // ── Library browser ──")
    script = page[start:page.index("  // ── /Library browser ──", start)]
    return markup, script


def value(v, unit, category, **extra):
    return {"value": v, "value_min": None, "value_max": None, "unit": unit, "category": category, **extra}


TEST_INDEX = {"models": [
    {"model_id": "acme-rover", "module_type": "RegolithRover", "model_name": "Acme Rover R-1",
     "provider": "Acme Lab (fictional)", "latest_version": "v2", "versions": [
         {"version": "v1", "created_at": "2026-12-01T00:00:00Z",
          "values": {"maxCapacity": value(3000, "kg", "performances")}},
         {"version": "v2", "created_at": "2026-12-02T00:00:00Z",
          "values": {"maxCapacity": value(3500, "kg", "performances"),
                     "RegolithRover_dims.length": value(4.2, "m", "cad_part")}}]},
    {"model_id": "hab-one", "module_type": "HabitationModule", "model_name": "Hab One",
     "provider": "Hab Co (fictional)", "latest_version": "v1", "versions": [
         {"version": "v1", "values": {"constantPowerRate": value(4.2, "kW", "performances")}}]},
]}

PERFORMANCES_V2 = {"values": [{
    "name": "maxCapacity", "unit": "kg", "value": 3500, "description": "Cargo mass carried per trip.",
    "status": "to_provide",
    "provenance": {"kind": "declared", "source_file": "acme_rover.csv", "source_field": "maxCapacity",
                   "recorded_at": "2026-12-02T00:00:00Z"}}]}


def render(actions):
    """Runs the panel's code on a test library, then the given JavaScript, and returns the DOM."""
    page = PAGE.read_text(encoding="utf-8")
    markup, script = browser_parts(page)
    files = {"clean_database/library/modules/acme-rover/versions/v2/performances.json": PERFORMANCES_V2}
    setup = f"""
      var libraryIndex = {json.dumps(TEST_INDEX)};
      var libraryIndexStatus = 'ready';
      var READS = [];
      const FILES = {json.dumps(files)};
      async function loadLibraryIndex() {{}}
      function githubContentToText(meta) {{ return meta.content; }}
      async function getGithubContent(path) {{
        READS.push(path);
        return FILES[path] ? {{content: JSON.stringify(FILES[path])}} : null;
      }}
      window.fetch = async () => ({{ok: false}});
    """
    body = (markup + "<script>" + setup + extract_function(page, "escapeHtml") + "\n" + script + "</script>"
            + "<script>(async () => {" + actions + "\n const out = document.createElement('pre'); out.id = 'reads';"
            + " out.textContent = JSON.stringify(READS); document.body.appendChild(out);"
            + " document.body.dataset.done = 'yes'; })();</script>")
    html = "<html><body>" + body + "</body></html>"
    folder = Path(tempfile.mkdtemp(prefix="eclipse-edge-"))
    try:
        file = folder / "page.html"
        file.write_text(html, encoding="utf-8")
        result = subprocess.run([find_edge(), "--headless=new", "--disable-gpu", "--virtual-time-budget=5000",
                                 f"--user-data-dir={folder / 'profile'}", "--dump-dom", file.as_uri()],
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    dom = result.stdout
    assert 'data-done="yes"' in dom, result.stderr[-1500:]
    reads = json.loads(html_lib.unescape(re.search(r'<pre id="reads">(.*?)</pre>', dom).group(1)))
    panel = html_lib.unescape(dom[dom.index('<div class="lib-browser"'):dom.index("<script>", dom.index('<div class="lib-browser"'))])
    return panel, reads


def text_of(dom):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", dom))


CLICK = """
  const click = sel => { document.querySelector(sel).click(); };
  const tick = () => new Promise(resolve => setTimeout(resolve, 0));
"""


class LibraryBrowserIsWiredTests(unittest.TestCase):
    def test_the_top_bar_has_a_library_button_that_opens_the_panel(self):
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn('id="libraryNavButton"', page)
        self.assertIn("getElementById('libraryNavButton')?.addEventListener('click', openLibraryBrowser)", page)
        # A loaded or reloaded index redraws the panel.
        refresh = extract_function(page, "refreshAfterLibraryModelChange")
        self.assertIn("renderLibraryBrowser()", refresh)

    def test_no_model_is_written_in_the_page(self):
        _, script = browser_parts(PAGE.read_text(encoding="utf-8"))
        for model in json.loads(INDEX.read_text(encoding="utf-8"))["models"]:
            self.assertNotIn(model["model_id"], script)


@unittest.skipUnless(find_edge(), "needs Edge or Chromium to run the page's JavaScript")
class LibraryBrowserRenderTests(unittest.TestCase):
    def test_tree_follows_types_models_categories_and_shows_provider_and_version(self):
        dom, reads = render(CLICK + """
          openLibraryBrowser();
          click('[data-lib-node="type:RegolithRover"]');
          click('[data-lib-node="model:acme-rover"]');
        """)
        text = text_of(dom)
        self.assertIn("2 models · 2 module types", text)
        self.assertIn("HabitationModule", text)
        self.assertIn("Acme Rover R-1", text)
        self.assertIn("Acme Lab (fictional)", text)
        self.assertIn("v2 (latest)", text)
        for title in ("Performances", "CAD / Part", "Ports / Flows", "Requirements"):
            self.assertIn(title, text)
        # The closed habitat type does not list its model.
        self.assertNotIn("Hab One", text)

    def test_attribute_shows_its_metadata_from_the_category_file(self):
        dom, reads = render(CLICK + """
          openLibraryBrowser();
          click('[data-lib-node="type:RegolithRover"]');
          click('[data-lib-node="model:acme-rover"]');
          click('[data-lib-node="cat:acme-rover@v2:performances"]');
          await tick();
          click('[data-lib-attr*="maxCapacity"]');
          await tick();
        """)
        detail = dom[dom.index('id="libraryBrowserDetail"'):]
        text = text_of(detail)
        for expected in ("maxCapacity", "kg", "3500 kg", "Cargo mass carried per trip.", "To provide",
                         "acme_rover.csv", "acme-rover@v2", "Acme Lab (fictional)"):
            self.assertIn(expected, text)
        self.assertEqual(reads, ["clean_database/library/modules/acme-rover/versions/v2/performances.json"])

    def test_empty_categories_say_so_and_nothing_can_be_edited(self):
        dom, reads = render(CLICK + """
          openLibraryBrowser();
          click('[data-lib-node="type:RegolithRover"]');
          click('[data-lib-node="model:acme-rover"]');
          click('[data-lib-node="cat:acme-rover@v2:ports_flows"]');
        """)
        self.assertIn("No values stored for this model yet.", text_of(dom))
        panel = dom[dom.index('id="libraryBrowser"'):]
        for tag in ("<input", "<textarea", "contenteditable"):
            self.assertNotIn(tag, panel)

    def test_choosing_an_older_version_shows_its_values(self):
        dom, reads = render(CLICK + """
          openLibraryBrowser();
          click('[data-lib-node="type:RegolithRover"]');
          click('[data-lib-node="model:acme-rover"]');
          click('[data-lib-node="cat:acme-rover@v2:performances"]');
          const select = document.querySelector('select[data-lib-version="acme-rover"]');
          select.value = 'v1';
          select.dispatchEvent(new Event('change', {bubbles: true}));
          await tick();
        """)
        tree = text_of(dom[dom.index('id="libraryBrowserTree"'):dom.index('id="libraryBrowserDetail"')])
        self.assertIn("3000 kg", tree)
        self.assertNotIn("3500 kg", tree)

    def test_a_node_closes_again(self):
        dom, reads = render(CLICK + """
          openLibraryBrowser();
          click('[data-lib-node="type:RegolithRover"]');
          click('[data-lib-node="type:RegolithRover"]');
        """)
        self.assertNotIn("Acme Rover R-1", text_of(dom))


if __name__ == "__main__":
    unittest.main()
