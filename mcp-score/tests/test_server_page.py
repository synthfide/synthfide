"""The server page: what shows for whom, and that the page, its embedded data and the JSON agree."""

import json, os, re, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import build as BD  # noqa: E402
import score as S  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
JS = open(os.path.join(ROOT, "mcp-score/static/mcp.js"), encoding="utf-8").read()


def server(**kw):
    r = {
        "name": "io.github.example/demo",
        "title": "demo",
        "description": "A demo server.",
        "version": "1.0.0",
        "websiteUrl": None,
        "repository": "https://github.com/example/demo",
        "packages": [{"type": "npm", "id": "demo"}],
        "listed_in": None,
        "status": {c[0]: "pass" for c in S.CHECKS},
        "evidence": {},
        "score": 100,
        "passed": 12,
        "total": 12,
        "pending": 0,
        "coverage": 1.0,
        "tips": [],
        "claim": False,
        "early_claim": False,
        "early_no": None,
        "tier": "platinum",
        "percentile": 82,
        "checked_at": "2026-12-17T14:25:37Z",
        "rules": S.RULES_VERSION,
        "history": [],
        "usage_30d": None,
    }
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
            body = html[
                html.index('<section class="srv"') : html.index("</section>")
            ]  # the site menu links the Early Claim page
            self.assertNotIn("早期认领", body, kw)
            self.assertIsNone(ld(html)["additionalProperty"][4]["value"], kw)

    def test_place_shows_gold_mark_with_its_number(self):
        html = BD.server_page(server(claim=True, early_claim=True, early_no=3), "../../../../")
        self.assertIn('class="early"', html)
        self.assertIn("早期认领 #3", html)
        self.assertIn("与评分无关", html)
        self.assertEqual(ld(html)["additionalProperty"][4]["value"], 3)

    def test_live_status_without_a_number_removes_the_mark(self):
        mark = JS[JS.index("function mark(st)") : JS.index("function sec_root()")]
        self.assertIn("else if(b)", mark)
        self.assertIn("b.remove()", mark)


class Page(unittest.TestCase):
    def test_tier_medal_and_ladder(self):
        html = BD.server_page(server(), "../../../../")
        self.assertIn("mcp/medals/platinum.webp", html)
        for t in BD.TIER_ORDER:
            self.assertTrue(os.path.exists(os.path.join(ROOT, "mcp-score/static/medals", t + ".webp")), t)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "mcp-score/static/medals/pending.webp")))

    def test_pending_score_has_no_number_and_no_ladder(self):
        html = BD.server_page(server(score=None, tier=None), "../../../../")
        self.assertIn("assets/planets/pending.webp", html)
        self.assertNotIn('class="ladder"', html)
        self.assertIsNone(ld(html)["ratingValue"])

    def test_share_actions_in_one_panel_and_no_useful_vote(self):
        html = BD.server_page(server(), "../../../../")
        self.assertIn('<aside id="side">', html)
        panel = JS[JS.index("var share=r.score==null") : JS.index("  // an owner who has claimed")]
        for label in (
            "Copy README badge",
            "复制 README 徽章",
            "Copy share text",
            "复制分享文字",
            "Copy link",
            "复制链接",
        ):
            self.assertIn(label, panel)
        self.assertNotIn("r.claim", panel)
        self.assertEqual(panel.count('class="card share"'), 1)
        page_part = JS[JS.index("function serverPage") : JS.index("var DONE=")]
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
        self.assertIn("铂金 · 星云等级", d["abstract"])
        self.assertIn("not security", d["description"])

        self.assertIn("no public exercise results for actual tool calls yet", d["description"].split(".")[0])
        self.assertIn("实际调用还没有公开练习结果", d["abstract"].split("。")[0])

    def test_missing_exercise_field_does_not_mean_a_first_result_is_pending(self):
        r = server(name="com.microsoft/microsoft-learn-mcp")
        for missing in (True, False):
            if not missing:
                r["trial"] = None
            html = BD.server_page(r, "../../../../")
            for lang, unknown, waiting, no_calls in [
                (
                    "en",
                    "Public exercise results could not be confirmed right now",
                    "first results are not out yet",
                    "no public exercise results",
                ),
                ("zh", "暂时无法确认公开练习结果", "首次结果还没出来", "实际调用还没有公开练习结果"),
            ]:
                self.assertEqual(unknown in html, missing)
                self.assertEqual(waiting in html, not missing)
                self.assertEqual(no_calls in BD.one_line(r, lang), not missing)
                self.assertEqual(no_calls in html, not missing)

    def test_exercise_clause_uses_score_even_for_inactive_servers(self):
        for score in (89, 90, 95):
            r = server(score=score, status={"active": "miss"})
            for lang, text in [
                ("zh", "实际调用还没有公开练习结果"),
                ("en", "no public exercise results for actual tool calls yet"),
            ]:
                self.assertEqual(text in BD.one_line(r, lang), score >= 90)
                self.assertEqual(text in BD.call_clause(r, lang), score >= 90)

    def test_missing_checks_use_the_same_words_on_page_and_in_summary(self):
        self.assertEqual(set(BD.MISSING), {c[0] for c in S.CHECKS})
        rules = json.loads(BD.js_labels().split("=", 1)[1].rstrip(";\n"))
        for cid, _, _, en, zh, missing_en, missing_zh in rules["checks"]:
            r = server(score=90, passed=11, status={cid: "miss"})
            data = json.loads(BD.agent_data(r, "https://example.com"))
            self.assertNotEqual([en, zh], [missing_en, missing_zh])
            self.assertIn(missing_en, data["description"])
            self.assertIn(missing_zh, data["abstract"])
            self.assertEqual(data["additionalProperty"][-1]["value"][0]["check"], missing_en)

    def test_embedded_data_cannot_close_the_script(self):
        bad = "</script><!--<script>x"
        html = BD.server_page(server(title=bad, evidence={"docs": bad}), "../../../../")
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
        self.assertNotIn("<", block)
        d = json.loads(block)
        self.assertEqual(d["itemReviewed"]["name"], bad)

    def test_only_web_addresses_become_links(self):
        html = BD.server_page(
            server(repository="javascript:alert(1)", websiteUrl="https://example.com/x"), "../../../../"
        )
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
