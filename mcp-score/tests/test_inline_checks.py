"""Compare the actual browser renderer with the HTML shipped before fetch."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_server_page import BD, server
import check_sample
import sitemap

INLINE = "io.github.example/demo373"
CONTROL = "io.github.example/demo77"
OTHER = "io.github.example/demo"

# Run the server IIFE with the normal empty shell, stopping before live services.
DRIVER = r"""
const {js, cases} = JSON.parse(require("fs").readFileSync(0,"utf8"));
async function draw(data) {
  const checks = {querySelector:()=>null}, sec = {getAttribute:()=>""};
  const document = {documentElement:{}, querySelectorAll:()=>[],
    querySelector:s=>s===".srv"?sec:null, getElementById:id=>id==="checks"?checks:{}};
  const fetch = async()=>({ok:true,json:async()=>data});
  new Function("document","window","fetch","location","setTimeout",js.slice(0,js.indexOf("// Claim:")))(
    document,{},fetch,{hash:""},()=>{});
  await new Promise(resolve=>setImmediate(resolve));
  return checks.innerHTML;
}
Promise.all(cases.map(draw)).then(values=>process.stdout.write(JSON.stringify(values)));
"""


class InlineChecks(unittest.TestCase):
    def test_browser_matches_static(self):
        attack = """<script>alert("x")</script>&'"""
        mixed = server(
            score=63,
            evidence={
                "docs": "javascript:alert(1)",
                "license": "http://example.org",
                "source_link": 'https://example.org/" onclick="x&y',
                "active": {"en": attack, "zh": "已归档" + attack},
                "setup": "a" * 89 + "😀" + "x" * 10000,
                "namespace": attack,
                "ownership": "https://example.org/" + "b" * 200,
            },
            tips=[dict(id="docs", gain=4, en="Docs", zh="文档")],
        )
        mixed["status"].update(active="miss", docs="miss", setup="na", recent="partial:4")
        cases = [
            server(),
            mixed,
            server(score=None, tier=None, pending=12, status={}, evidence={}),
            server(status={"active": "na", "recent": "unknown"}, score=None, tier=None),
        ]
        expected = []
        for r in cases:
            r["name"] = INLINE
            html = BD.server_page(r, "../../../../")
            table = BD.checks_html(r)
            self.assertIn('id="checks">' + table + "</div>", html)
            self.assertEqual(table.count("data-check="), 12)
            expected.append(table)
        table = expected[1]
        for unsafe in ("<script>", 'href="javascript:', '" onclick=', "x" * 91):
            self.assertNotIn(unsafe, table)
        self.assertIn("&lt;script&gt;", table)
        self.assertIn('<a href="http://example.org" rel="nofollow noopener">example.org</a>', table)
        self.assertIn("&quot; onclick=&quot;x&amp;y", table)
        self.assertNotIn(attack, BD.server_page(server(name=attack, title=attack), "../../../../"))
        self.assertNotIn("Object.hasOwn(", BD.dawn_js())  # missing in browsers from before 2021
        output = subprocess.run(
            ["node", "-e", DRIVER],
            check=True,
            capture_output=True,
            input=json.dumps(dict(js=BD.dawn_js(), cases=cases)),
            encoding="utf8",
        )
        self.assertEqual(json.loads(output.stdout), expected)

    def test_partition_and_sitemaps(self):
        names = [INLINE, CONTROL, OTHER]
        self.assertEqual(list(map(check_sample.shard, names)), [901, 902, None])
        for name in names[1:]:
            self.assertIn('id="checks"><noscript>', BD.server_page(server(name=name), "../../../../"))
        urls = [sitemap.SITE + "/mcp/s/" + n + "/" for n in names] + [sitemap.SITE + "/agents/" + INLINE + "/"]
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertEqual(sitemap.write(root, urls, "2026-12-01"), 3)

        def locations(file):
            return [x.text for x in ET.parse(root / file).findall(".//{*}loc")]

        files = [u.split("/")[-1] for u in locations("sitemap.xml")]
        self.assertEqual(
            {f: locations(f) for f in files},
            {"sitemap-901.xml": urls[:1], "sitemap-902.xml": urls[1:2], "sitemap-1.xml": urls[2:]},
        )
        for f in files:
            self.assertFalse(ET.parse(root / f).findall(".//{*}lastmod"))
