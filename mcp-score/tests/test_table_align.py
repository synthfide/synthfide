"""Every table header lines up with the cells under it: a column's heading uses the same text alignment as its cells.

Once broke on the agent list: headings sat on the left while the numbers and labels under them were centred.
Runs only where Node and Playwright are installed; skipped elsewhere."""

import json, os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_claim_live import has_node_playwright  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
CSS = [os.path.join(ROOT, p) for p in ("assets/dawn.css", "mcp-score/static/dawn.css", "agents/dawn.css")]

# The table shapes the site builds (agents/agent_build.py, mcp-score/build.py, mcp-score/report.py), with the same classes.
TABLES = """
<table class="rules" id="alist"><thead><tr><th>Agent</th><th>Transparency</th><th>Belongs to its website</th><th>Signed card</th><th>First seen</th></tr></thead>
<tbody><tr><td><a href="#">CometCloud AI</a><br><code>looloomi.ai</code></td><td>93</td><td>no info yet</td><td>verified</td><td>2026-12-18</td></tr></tbody></table>
<table class="rules"><thead><tr><th>Check</th><th class="c">Points</th><th class="c">Status</th><th class="ev">Evidence</th></tr></thead>
<tbody><tr><td>Card served over HTTPS</td><td class="c">10</td><td class="c"><span class="pill2 ok">pass</span></td><td class="ev">https://example.com/.well-known/agent-card.json</td></tr></tbody></table>
<table class="rules"><thead><tr><th>Check</th><th>Points</th></tr></thead><tbody><tr><td>Card served over HTTPS</td><td>10</td></tr></tbody></table>
<table class="rules"><thead><tr><th>Group</th><th>Check</th><th>Points</th></tr></thead><tbody><tr><td>Registry</td><td>Listed</td><td>10</td></tr></tbody></table>
<table class="rules elist"><thead><tr><th>No.</th><th>Server</th><th>Owner</th></tr></thead><tbody><tr><td>1</td><td>io.github.a/b</td><td>a</td></tr></tbody></table>
<table class="rules rtable"><thead><tr><th>Check</th><th>Checked</th><th>Passed</th></tr></thead><tbody><tr><td>Listed</td><td>100</td><td>90</td></tr></tbody></table>
"""

SCAN = r"""
const {chromium} = require("playwright");
(async () => {
  const b = await chromium.launch(process.platform==="win32"?{channel:"msedge"}:{}), p = await b.newPage({viewport: {width: 1280, height: 900}});
  await p.goto("file://" + process.argv.at(-1));
  const bad = await p.evaluate(() => {
    const out = [];
    document.querySelectorAll("table").forEach((t, n) => {
      const th = [...t.querySelectorAll("thead th")], td = [...t.querySelector("tbody tr").children];
      th.forEach((h, i) => {
        const a = getComputedStyle(h).textAlign, c = getComputedStyle(td[i]).textAlign;
        const norm = (x) => (x == "start" ? "left" : x == "end" ? "right" : x);
        if (norm(a) != norm(c)) out.push(`table ${n + 1}, column "${h.textContent}": heading ${a}, cells ${c}`);
      });
    });
    return out;
  });
  await b.close(); console.log(JSON.stringify(bad));
})();
"""


@unittest.skipUnless(has_node_playwright(), "needs Node and Playwright")
class HeadersLineUp(unittest.TestCase):
    def test_every_heading_aligns_with_its_cells(self):
        css = ""
        for p in CSS:
            with open(p, encoding="utf-8") as f:
                css += f.read()
        with tempfile.TemporaryDirectory() as tmp:
            page = os.path.join(tmp, "t.html")
            with open(page, "w", encoding="utf-8") as f:
                f.write(
                    f'<!DOCTYPE html><html class="js"><head><style>{css}</style></head><body>{TABLES}</body></html>'
                )
            js = os.path.join(tmp, "scan.js")
            with open(js, "w", encoding="utf-8") as f:
                f.write(SCAN)
            r = subprocess.run(
                ["node", js, page],
                capture_output=True,
                text=True,
                timeout=120,
                cwd=tmp,
                env={**os.environ, "NODE_PATH": os.environ.get("NODE_PATH", "")},
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), [])


if __name__ == "__main__":
    unittest.main()
