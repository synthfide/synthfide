"""User reviews on the server page: the card is in both languages, says it is not part of the score, uses class names
no other rule styles, and the page and the Worker agree on the ratings. Each test pins a bug found while building it."""

import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "mcp-score"))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class ReviewCard(unittest.TestCase):
    def test_card_is_bilingual_and_apart_from_the_score(self):
        import build

        html = build.review_card("io.github.alice/tool")
        self.assertIn('data-subject="server:io.github.alice/tool"', html)
        for en, zh in (
            ("User reviews", "用户评价"),
            ("Reviews do not affect the Transparency Score.", "不计入透明度分"),
        ):
            self.assertRegex(html, r'<span lang="en">[^<]*' + re.escape(en))
            self.assertRegex(html, r'<span lang="zh-CN">[^<]*' + re.escape(zh))

    def test_card_classes_are_not_styled_by_other_rules(self):
        # the card first used .rv, which is the score column's class (right-aligned, no wrapping)
        css = read("mcp-score", "static", "mcp.css") + read("assets", "site.css")
        mine = css[css.index("/* user reviews") :]
        others = css.replace(mine, "")
        js = read("mcp-score", "static", "mcp.js")
        block = js[js.index("// User reviews:") :]
        import build

        classes = set(re.search(r'class="card ([a-z]+)"', build.review_card("a/b")).group(1).split()) | {
            c for m in re.findall(r'class="([a-z ]+)"', block) for c in m.split() if c.startswith("rv") or c == "urv"
        }
        self.assertIn("urv", classes)
        for c in classes:
            self.assertNotRegex(others, r"\." + c + r"(?![A-Za-z0-9_-])", c)

    def test_page_ratings_match_the_worker(self):
        ts = read("mcp-server", "src", "review.ts")
        worker = re.search(r"RATINGS = \[([^\]]+)\]", ts).group(1)
        js = read("mcp-score", "static", "mcp.js")
        block = js[js.index("// User reviews:") :]
        self.assertEqual(
            re.findall(r'"(\w+)"', worker), re.findall(r'"(\w+)"', re.search(r'\["good","ok","\w+"\]', block).group(0))
        )
        sql = read("mcp-server", "worker", "reviews.sql")
        self.assertIn("rating IN (" + ", ".join("'%s'" % r for r in re.findall(r'"(\w+)"', worker)) + ")", sql)


if __name__ == "__main__":
    unittest.main()
