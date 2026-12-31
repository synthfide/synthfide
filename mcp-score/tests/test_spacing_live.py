"""Every page, full length, at desktop and phone widths: no empty band taller than LIMIT between two pieces of content.

Runs only where Node and Playwright are installed; skipped elsewhere."""

import functools, http.server, json, os, shutil, subprocess, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as BD  # noqa: E402
from test_server_page import server  # noqa: E402
from test_claim_live import has_node_playwright, Quiet  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
LIMIT = 72  # px; sections sit 64px apart on desktop, 48px on phones

SCAN = r"""
const {chromium} = require("playwright");
const [url, pages, limit] = [process.argv.at(-3), JSON.parse(process.argv.at(-2)), +process.argv.at(-1)];
(async () => {
  const b = await chromium.launch(process.platform==="win32"?{channel:"msedge"}:{}), out = {};
  for (const w of [1280, 390]) for (const pg of pages) {
    const p = await b.newPage({viewport: {width: w, height: 900}});
    await p.route("https://mcp.synthfide.com/**", (rt) => rt.fulfill({status: 200, contentType: "application/json", headers: {"access-control-allow-origin": "*"}, body: JSON.stringify({claimed: false, early_no: null, remaining: 400, early_eligible: true})}));
    await p.goto(url + pg + "?lang=zh-CN"); await p.waitForTimeout(400);
    out[w + " " + pg] = await p.evaluate((limit) => {
      const H = document.documentElement.scrollHeight, occ = new Uint8Array(H + 1);
      for (const e of document.querySelectorAll("body *")) {
        const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
        if (!r.height || !r.width || cs.visibility == "hidden") continue;
        // something a reader sees: its own text, media, a control, or a drawn box
        const seen = [...e.childNodes].some((n) => n.nodeType == 3 && n.textContent.trim()) || /^(IMG|SVG|CANVAS|INPUT|BUTTON|PRE|BLOCKQUOTE|TABLE)$/i.test(e.tagName)
          || (cs.backgroundColor != "rgba(0, 0, 0, 0)" && r.height < H * 0.8) || cs.borderTopWidth != "0px" || cs.boxShadow != "none";
        if (!seen) continue;
        for (let y = Math.max(0, Math.floor(r.top + scrollY)); y < Math.min(H, Math.ceil(r.bottom + scrollY)); y++) occ[y] = 1;
      }
      const gaps = []; let s = -1;
      for (let y = 0; y <= H; y++) { if (!occ[y]) { if (s < 0) s = y } else { if (s >= 0 && y - s > limit) gaps.push([s, y - s]); s = -1 } }
      return gaps;
    }, limit);
    await p.close();
  }
  await b.close(); console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(has_node_playwright(), "needs Node and Playwright")
class NoEmptyBands(unittest.TestCase):
    def test_no_empty_band_on_any_page(self):
        tmp = tempfile.mkdtemp()
        try:
            shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(tmp, "assets"))
            m = os.path.join(tmp, "mcp")
            os.makedirs(m)
            shutil.copy(os.path.join(ROOT, "mcp-score/static/dawn.css"), m)
            shutil.copytree(os.path.join(ROOT, "mcp-score/static/medals"), os.path.join(m, "medals"))
            with open(os.path.join(ROOT, "mcp-score/static/dawn.js"), encoding="utf-8") as f:
                BD.write(os.path.join(m, "dawn.js"), BD.js_labels() + f.read())
            for p in ("index.html", "zh/index.html", "404.html"):
                os.makedirs(os.path.dirname(os.path.join(tmp, p)), exist_ok=True)
                shutil.copy(os.path.join(ROOT, p), os.path.join(tmp, p))
            BD.write(os.path.join(m, "use", "index.html"), BD.use_page("../../"))
            early = {
                "limit": 500,
                "remaining": 498,
                "full": False,
                "awarded_total": 2,
                "active_total": 2,
                "servers": [
                    {"no": 1, "name": "io.github.example/demo", "owner": "example"},
                    {"no": 2, "name": "com.example/x", "owner": "example.com"},
                ],
            }
            BD.write(os.path.join(m, "early", "index.html"), BD.early_page(early, "../../"))
            r = server()
            r["early_no"] = None
            r["summary"] = {"en": BD.one_line(r, "en"), "zh": BD.one_line(r, "zh")}
            BD.write(os.path.join(m, "s", "demo", "index.html"), BD.server_page(r, "../../../"))
            BD.write(os.path.join(m, "api", "io.github.example", "demo.json"), json.dumps(r))
            pages = [
                "index.html",
                "zh/index.html",
                "404.html",
                "mcp/use/index.html",
                "mcp/early/index.html",
                "mcp/s/demo/index.html",
            ]
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                env = {
                    **os.environ,
                    "NODE_PATH": os.environ.get("NODE_PATH", "")
                    + os.pathsep
                    + subprocess.run(
                        [shutil.which("npm.cmd" if os.name == "nt" else "npm"), "root", "-g"],
                        capture_output=True,
                        text=True,
                    ).stdout.strip(),
                }
                p = subprocess.run(
                    ["node", "-e", SCAN, f"http://127.0.0.1:{httpd.server_address[1]}/", json.dumps(pages), str(LIMIT)],
                    capture_output=True,
                    text=True,
                    timeout=180,
                    env=env,
                )
            finally:
                httpd.shutdown()
            if p.returncode:
                raise RuntimeError(p.stderr[-2000:])
            out = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertEqual({k: v for k, v in out.items() if v}, {})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
