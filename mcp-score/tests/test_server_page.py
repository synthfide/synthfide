"""The server page: what shows for whom, and that the page, its embedded data and the JSON agree."""
import json, os, re, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import build as BD  # noqa: E402
import score as S  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
JS = open(os.path.join(ROOT, "mcp-score/static/mcp.js"), encoding="utf-8").read()


def server(**kw):
    r = {"name": "io.github.example/demo", "title": "demo", "description": "A demo server.", "version": "1.0.0",
         "websiteUrl": None, "repository": "https://github.com/example/demo", "packages": [{"type": "npm", "id": "demo"}],
         "listed_in": None, "status": {c[0]: "pass" for c in S.CHECKS}, "evidence": {}, "score": 100, "passed": 12, "total": 12,
         "pending": 0, "coverage": 1.0, "tips": [], "claim": False, "early_claim": False, "early_no": None, "tier": "platinum",
         "percentile": 82, "checked_at": "2026-12-17T14:25:37Z", "rules": S.RULES_VERSION, "history": [], "usage_30d": None}
    r.update(kw)
    return r


def ld(html):
    return json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))


class EarlyClaim(unittest.TestCase):
    def test_no_place_no_mark_and_no_words(self):
        # unclaimed, and claimed without an Early Claim place (past the first 500, or a place lost)
        for kw in ({}, {"claim": True}, {"claim": True, "early_no": 7}):
            html = BD.server_page(server(**kw), "../../../../")
            self.assertNotIn('class="early"', html, kw)
            self.assertNotIn("Early Claim #", html, kw)
            body = html[html.index('<section class="srv"'):html.index("</section>")]  # the site menu links the Early Claim page
            self.assertNotIn("早期认领", body, kw)
            self.assertIsNone(ld(html)["additionalProperty"][4]["value"], kw)

    def test_place_shows_gold_mark_with_its_number(self):
        html = BD.server_page(server(claim=True, early_claim=True, early_no=3), "../../../../")
        self.assertIn('class="early"', html)
        self.assertIn("早期认领 #3", html)
        self.assertIn("与评分无关", html)
        self.assertEqual(ld(html)["additionalProperty"][4]["value"], 3)

    def test_live_status_without_a_number_removes_the_mark(self):
        mark = JS[JS.index("function mark(st)"):JS.index("function sec_root()")]
        self.assertIn("else if(b)", mark)
        self.assertIn("b.remove()", mark)


class Page(unittest.TestCase):
    def test_tier_medal_and_ladder(self):
        html = BD.server_page(server(), "../../../../")
        self.assertIn("mcp/medals/platinum.jpg", html)
        for t in BD.TIER_ORDER:
            self.assertTrue(os.path.exists(os.path.join(ROOT, "mcp-score/static/medals", t + ".jpg")), t)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "mcp-score/static/medals/pending.jpg")))

    def test_pending_score_has_no_number_and_no_ladder(self):
        html = BD.server_page(server(score=None, tier=None), "../../../../")
        self.assertIn("medals/pending.jpg", html)
        self.assertNotIn('class="ladder"', html)
        self.assertIsNone(ld(html)["ratingValue"])

    def test_share_actions_in_one_panel_and_no_useful_vote(self):
        html = BD.server_page(server(), "../../../../")
        self.assertIn('<aside id="side">', html)
        panel = JS[JS.index('var share=r.score==null'):JS.index("  // an owner who has claimed")]
        for label in ("Copy README badge", "复制 README 徽章", "Copy share text", "复制分享文字",
                      "Copy link", "复制链接"):
            self.assertIn(label, panel)
        self.assertNotIn("r.claim", panel)
        self.assertEqual(panel.count('class="card share"'), 1)
        page_part = JS[JS.index("function serverPage"):JS.index("var DONE=")]
        self.assertNotIn("voteBar(", page_part)
        self.assertIn("data-fb-wrong", html)

    def test_page_data_and_sentence_agree(self):
        r = server(claim=True, early_claim=True, early_no=3)
        d = ld(BD.server_page(r, "../../../../"))
        self.assertEqual(d["ratingValue"], 100)
        props = {p["name"]: p["value"] for p in d["additionalProperty"]}
        self.assertEqual((props["tier"], props["checks_passed"], props["claimed"]), ("platinum", 12, True))
        self.assertEqual(d["description"], BD.one_line(r, "en"))
        self.assertIn("100/100", d["description"])
        self.assertIn("铂金等级", d["abstract"])
        self.assertIn("not security", d["description"])

    def test_embedded_data_cannot_close_the_script(self):
        bad = "</script><!--<script>x"
        html = BD.server_page(server(title=bad, evidence={"docs": bad}), "../../../../")
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
        self.assertNotIn("<", block)
        d = json.loads(block)
        self.assertEqual(d["itemReviewed"]["name"], bad)

    def test_only_web_addresses_become_links(self):
        html = BD.server_page(server(repository="javascript:alert(1)", websiteUrl="https://example.com/x"), "../../../../")
        self.assertNotIn("javascript:", html)
        self.assertIn('href="https://example.com/x"', html)

    def test_group_summary_counts_points(self):
        st = {c[0]: "pass" for c in S.CHECKS}
        st["license"] = "miss"
        html = BD.group_summary(server(status=st))
        self.assertIn("20 <small>/ 25</small>", html)
        self.assertIn("1 项可改进", html)


if __name__ == "__main__":
    unittest.main()
