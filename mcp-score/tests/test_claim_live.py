"""The claim panel in a real browser: what the live claim status does to the page.

Runs only where Node and Playwright are installed; skipped elsewhere."""

import functools, http.server, json, os, shutil, subprocess, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as BD  # noqa: E402
from test_server_page import server  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
NAME = "io.github.example/demo"

# For each case: the daily snapshot, the live answers (path prefix -> [http status, body]), the query string.
# The browser script prints what the page shows afterwards.
DRIVER = r"""
const {chromium} = require("playwright");
const a = process.argv.slice(-2), url = a[0], cases = JSON.parse(a[1]);
(async () => {
  const b = await chromium.launch(process.platform==="win32"?{channel:"msedge"}:{}), out = {};
  for (const [id, c] of Object.entries(cases)) {
    const p = await b.newPage(); p.on("pageerror", (e) => console.error(id, e.message));
    await p.route("**/mcp/api/**", (rt) => c.data === null ? rt.fulfill({status: 500, body: ""}) : rt.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(c.data)}));
    await p.route("https://mcp.synthfide.com/**", (rt) => {
      const u = new URL(rt.request().url()), hit = Object.keys(c.api).find((k) => u.pathname.startsWith(k));
      if (!hit) return rt.fulfill({status: 404, headers: {"access-control-allow-origin": "*"}, body: "{}"});
      rt.fulfill({status: c.api[hit][0], contentType: "application/json", headers: {"access-control-allow-origin": "*"}, body: JSON.stringify(c.api[hit][1])});
    });
    await p.goto(url + id + "/index.html?lang=zh-CN" + (c.query || ""));
    await p.waitForFunction(() => document.querySelector(".srv[data-claim-ready]"));
    await p.waitForTimeout(150);
    const progress = p.locator('[data-copy-lang="progress"]'), copied = [];
    if (await progress.isVisible()) {
      await p.evaluate(() => Object.defineProperty(navigator, "clipboard", {configurable: true, value: {writeText: async t => window.clip = t}}));
      for (const lang of ["zh-CN", "en"]) {
        await p.evaluate(l => document.documentElement.setAttribute("data-lang", l), lang);
        await progress.click();
        copied.push(await p.evaluate(() => window.clip));
      }
      await p.evaluate(() => document.documentElement.setAttribute("data-lang", "zh-CN"));
    }
    // the README badge offered right after a claim, copied in both languages
    const badges = [];
    if (await p.locator("[data-badge]").count()) {
      await p.evaluate(() => Object.defineProperty(navigator, "clipboard", {configurable: true, value: {writeText: async t => window.clip = t}}));
      for (const lang of ["zh-CN", "en"]) for (const kind of ["line", "ask"]) {
        await p.evaluate(l => document.documentElement.setAttribute("data-lang", l), lang);
        await p.click(`[data-badge="${kind}"]`);
        badges.push(await p.evaluate(() => window.clip));
      }
      await p.evaluate(() => document.documentElement.setAttribute("data-lang", "zh-CN"));
    }
    out[id] = await p.evaluate(() => ({
      srv: document.querySelector(".srv").innerText,
      mark: !!document.querySelector(".srv .hid .early"),
      chip: !!document.querySelector(".srv .links .claimed-chip"),
      toclaim: !!document.querySelector(".srv .links .toclaim"),
      form: !!document.querySelector("#claimbox .cl-act .btn"),
      box: document.querySelector("#claimbox") ? document.querySelector("#claimbox").innerText : "",
      band: !!document.querySelector(".srv .hrest #claim"),
      inSide: !!document.querySelector("#side #claim"),
      claims: document.querySelectorAll("#claim").length,
      retry: !!document.querySelector("#checks [data-retry]"),
      // empty space between the last check and the cards below it, at 1280 wide
      gap: document.querySelector(".lower").getBoundingClientRect().top - document.querySelector("#checks").getBoundingClientRect().bottom,
      // and between the claim card and the checks right under it
      bandGap: document.querySelector(".hrest #claim") ? document.querySelector("#checks").getBoundingClientRect().top - document.querySelector(".hrest #claim").getBoundingClientRect().bottom : 0,
    }));
    out[id].copied = copied; out[id].badges = badges;
    await p.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})();
"""

CASES = {
    # unclaimed, no place can be won: no Early Claim words anywhere on the page body
    "unclaimed-ineligible": (
        {},
        {"/claim/status": [200, {"claimed": False, "early_no": None, "remaining": 16, "early_eligible": False}]},
    ),
    # unclaimed and still eligible: the places line shows (the owner asked for it), but no mark
    "unclaimed-eligible": (
        {},
        {"/claim/status": [200, {"claimed": False, "early_no": None, "remaining": 16, "early_eligible": True}]},
    ),
    # snapshot had #7, the place is gone now: mark removed, still claimed
    "place-lost": (
        {"claim": True, "early_claim": True, "early_no": 7},
        {"/claim/status": [200, {"claimed": True, "early_no": None}]},
    ),
    # snapshot had #7, the claim is gone now: mark and chip removed, the claim link is back
    "claim-lost": (
        {"claim": True, "early_claim": True, "early_no": 7},
        {"/claim/status": [200, {"claimed": False, "early_no": None}]},
    ),
    # back from GitHub with #3, then the status call fails: the verified claim wins, no claim form
    "github-ok-status-down": (
        {},
        {
            "/claim/result": [
                200,
                {
                    "n": NAME,
                    "s": "verified",
                    "early_no": 3,
                    "note": {"en": "Verified. Early Claim No. 3", "zh": "已核实，早期认领第 3 号"},
                },
            ],
            "/claim/status": [503, {"error": "busy"}],
        },
        "&claim=abc",
    ),
    # back from GitHub, verified past the first 500: the note about places is not shown
    "github-ok-no-place": (
        {},
        {
            "/claim/result": [
                200,
                {
                    "n": NAME,
                    "s": "verified",
                    "early_no": None,
                    "note": {"en": "All Early Claim places are taken.", "zh": "早期认领名额已全部发完。"},
                },
            ],
            "/claim/status": [200, {"claimed": True, "early_no": None}],
        },
        "&claim=abc",
    ),
    # a result signed for another server: ignored, this server's own status decides
    "result-for-another-server": (
        {},
        {
            "/claim/result": [
                200,
                {"n": "io.github.other/x", "s": "verified", "early_no": 3, "note": {"en": "x", "zh": "x"}},
            ],
            "/claim/status": [200, {"claimed": False, "early_no": None, "remaining": 16, "early_eligible": False}],
        },
        "&claim=abc",
    ),
    # the server's details do not load: a retry shows, and the claim card still works
    "api-down": (
        {},
        {"/claim/status": [200, {"claimed": False, "early_no": None, "remaining": 16, "early_eligible": False}]},
        "",
        "nodata",
    ),
    # details and live status both down: the Early Claim number already on the page stays
    "api-down-status-down-early": (
        {"claim": True, "early_claim": True, "early_no": 7},
        {"/claim/status": [503, {"error": "busy"}]},
        "",
        "nodata",
    ),
    # details down, live status says claimed: the card never shows
    "api-down-live-claimed": ({}, {"/claim/status": [200, {"claimed": True, "early_no": None}]}, "", "nodata"),
    # the verified result decides the number, whatever an older status says
    "verified-3-status-none": (
        {},
        {
            "/claim/result": [200, {"n": NAME, "s": "verified", "early_no": 3}],
            "/claim/status": [200, {"claimed": True, "early_no": None}],
        },
        "&claim=abc",
    ),
    "verified-none-status-7": (
        {},
        {
            "/claim/result": [200, {"n": NAME, "s": "verified", "early_no": None}],
            "/claim/status": [200, {"claimed": True, "early_no": 7}],
        },
        "&claim=abc",
    ),
}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def has_node_playwright():
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@unittest.skipUnless(has_node_playwright(), "needs Node and Playwright")
class LiveClaim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        m = os.path.join(cls.tmp, "mcp")
        shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(cls.tmp, "assets"))
        os.makedirs(m)
        shutil.copy(os.path.join(ROOT, "mcp-score/static/dawn.css"), os.path.join(m, "dawn.css"))
        BD.write(
            os.path.join(m, "dawn.js"),
            BD.js_labels() + open(os.path.join(ROOT, "mcp-score/static/dawn.js"), encoding="utf-8").read(),
        )
        cases = {}
        for cid, case in CASES.items():
            snap, api = case[0], case[1]
            r = server(
                **snap,
                improvements=[
                    {
                        "date": "2026-12-18",
                        "checks": ["security"],
                        "improved": [],
                        "from": 95,
                        "to": 100,
                        "tier_from": "gold",
                        "tier_to": "platinum",
                    }
                ],
            )
            if not r.get("early_claim"):
                r["early_no"] = None
            r["summary"] = {"en": BD.one_line(r, "en"), "zh": BD.one_line(r, "zh")}
            # one page per case, at the depth a real server page has
            BD.write(os.path.join(cls.tmp, "c", "x", "y", cid, "index.html"), BD.server_page(r, "../../../../"))
            cases[cid] = {
                "api": api,
                "data": None if case[3:] == ("nodata",) else r,
                "query": case[2] if len(case) > 2 else "",
            }
        os.makedirs(os.path.join(cls.tmp, "c", "x", "y"), exist_ok=True)
        handler = functools.partial(Quiet, directory=cls.tmp)
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.httpd.server_address[1]}/c/x/y/"
        # pages sit at c/x/y/<case>/ so "../../../../" is the site root
        p = subprocess.run(
            ["node", "-e", DRIVER, url, json.dumps(cases)],
            capture_output=True,
            text=True,
            timeout=120,
            env={
                **os.environ,
                "NODE_PATH": os.environ.get("NODE_PATH", "")
                + os.pathsep
                + subprocess.run(
                    [shutil.which("npm.cmd" if os.name == "nt" else "npm"), "root", "-g"],
                    capture_output=True,
                    text=True,
                ).stdout.strip(),
            },
        )
        if p.returncode:
            raise RuntimeError(p.stderr[-2000:])
        cls.out = json.loads(p.stdout.strip().splitlines()[-1])

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_no_number_no_mark_no_words(self):
        o = self.out["unclaimed-ineligible"]
        self.assertFalse(o["mark"])
        self.assertNotIn("早期认领", o["srv"])

    def test_readme_copy_tracks_claim_and_language(self):
        for cid in ("unclaimed-ineligible", "claim-lost"):
            self.assertEqual(self.out[cid]["copied"], [])
        for cid in ("place-lost", "github-ok-status-down", "api-down-live-claimed"):
            zh, en = self.out[cid]["copied"]
            for text, lang, label in (
                (zh, "zh-CN", "黄金 · 太阳 → 铂金 · 星云"),
                (en, "en", "Gold · Sun → Platinum · Nebula"),
            ):
                self.assertIn("2026-12-18", text)
                self.assertIn("95 → 100", text)
                self.assertIn(label, text)
                self.assertTrue(text.endswith(f"](https://synthfide.com/mcp/s/{NAME}/?lang={lang}#improvements)"))

    def test_places_line_only_where_a_place_can_be_won(self):
        o = self.out["unclaimed-eligible"]
        self.assertFalse(o["mark"])
        self.assertIn("早期认领名额还剩 16 / 500 个", o["box"])

    def test_details_that_do_not_load_offer_a_retry_and_keep_the_claim_card(self):
        o = self.out["api-down"]
        self.assertTrue(o["retry"])
        self.assertTrue(o["band"])
        self.assertTrue(o["form"])

    def test_details_down_keep_what_the_page_shows(self):
        o = self.out["api-down-status-down-early"]
        self.assertTrue(o["mark"])
        self.assertIn("早期认领 #7", o["srv"])
        self.assertEqual(o["claims"], 0)
        self.assertEqual(self.out["api-down-live-claimed"]["claims"], 0)

    def test_lost_place_removes_the_mark(self):
        o = self.out["place-lost"]
        self.assertFalse(o["mark"])
        self.assertTrue(o["chip"])
        self.assertNotIn("早期认领", o["srv"])

    def test_lost_claim_brings_back_the_claim_form(self):
        o = self.out["claim-lost"]
        self.assertFalse(o["mark"])
        self.assertFalse(o["chip"])
        self.assertTrue(o["form"])

    def test_no_jump_link_to_the_claim_card(self):
        for cid, o in self.out.items():
            self.assertFalse(o["toclaim"], cid)
            self.assertLessEqual(o["claims"], 1, cid)

    def test_card_follows_the_live_status(self):
        # unclaimed now, whatever the daily data said: the card is under the group scores
        for cid in ("unclaimed-ineligible", "unclaimed-eligible", "result-for-another-server", "claim-lost"):
            self.assertTrue(self.out[cid]["band"], cid)
            self.assertFalse(self.out[cid]["inSide"], cid)
        # claimed, and not on this visit: no card at all
        self.assertEqual(self.out["place-lost"]["claims"], 0)
        # verified on this visit: the result stays where the owner clicked
        for cid in ("github-ok-status-down", "github-ok-no-place", "verified-3-status-none", "verified-none-status-7"):
            self.assertTrue(self.out[cid]["band"], cid)

    def test_no_empty_band_between_checks_and_lower_cards(self):
        for cid, o in self.out.items():
            self.assertLess(o["gap"], 60, cid)
            self.assertLess(o["bandGap"], 72, cid)

    def test_verified_claim_wins_when_status_is_down(self):
        o = self.out["github-ok-status-down"]
        self.assertTrue(o["mark"])
        self.assertTrue(o["chip"])
        self.assertFalse(o["form"])
        self.assertIn("早期认领第 3 号", o["box"])

    def test_verified_without_a_place_says_only_verified(self):
        o = self.out["github-ok-no-place"]
        self.assertFalse(o["mark"])
        self.assertIn("认领已核实", o["box"])
        self.assertNotIn("早期认领", o["srv"])

    def test_a_claim_made_now_offers_the_readme_badge(self):
        site = "https://synthfide.com/mcp"
        zh = f"[![Synthfide MCP 透明度分]({site}/badge/zh/{NAME}.svg)]({site}/s/{NAME}/?from=badge)"
        en = f"[![Synthfide MCP Transparency Score]({site}/badge/{NAME}.svg)]({site}/s/{NAME}/?from=badge)"
        fresh = {"github-ok-status-down", "github-ok-no-place", "verified-3-status-none", "verified-none-status-7"}
        for cid, o in self.out.items():
            if cid not in fresh:  # unclaimed, or claimed before this visit
                self.assertEqual(o["badges"], [], cid)
                continue
            line_zh, ask_zh, line_en, ask_en = o["badges"]
            self.assertEqual((line_zh, line_en), (zh, en), cid)
            self.assertTrue(ask_zh.startswith("请把下面这行徽章") and ask_zh.endswith("\n" + zh), cid)
            self.assertTrue(ask_en.startswith("Add this badge") and ask_en.endswith("\n" + en), cid)
            self.assertIn("把分数放进你的 README", o["box"], cid)

    def test_a_result_for_another_server_is_ignored(self):
        o = self.out["result-for-another-server"]
        self.assertFalse(o["mark"])
        self.assertFalse(o["chip"])
        self.assertTrue(o["form"])

    def test_the_verified_result_decides_the_number(self):
        self.assertTrue(self.out["verified-3-status-none"]["mark"])
        self.assertIn("早期认领 #3", self.out["verified-3-status-none"]["srv"])
        self.assertFalse(self.out["verified-none-status-7"]["mark"])
        self.assertNotIn("早期认领", self.out["verified-none-status-7"]["srv"])


if __name__ == "__main__":
    unittest.main()
