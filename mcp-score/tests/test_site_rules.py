"""Site-wide rules that once broke: pages work without JavaScript, wording stays current, examples stay valid."""
import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class WorksWithoutJavaScript(unittest.TestCase):
    def test_pages_mark_js_before_hiding_anything(self):
        for p in (("index.html",), ("zh", "index.html")):
            self.assertIn('document.documentElement.classList.add("js")', read(*p))
        self.assertIn('classList.add("js")', read("mcp-score", "build.py"))

    def test_phone_menu_hides_links_only_with_js(self):
        css = read("assets", "site.css")
        self.assertNotRegex(css, r"(?m)^\s*header nav\{display:none\}")
        self.assertIn(".js header nav{display:none}", css)

    def test_phone_table_cards_only_with_js(self):
        css = read("mcp-score", "static", "mcp.css")
        block = css[css.find("@media(max-width:640px){\n  html:not(.js) .rules"):]
        block = block[:block.find("\n}")]
        for line in block.splitlines()[2:]:
            if ".rules" in line:
                self.assertTrue(line.strip().startswith(".js "), line)

    def test_agent_list_hides_rows_only_with_js(self):
        css = read("agents", "agents.css")
        self.assertIn(".js #alist tbody tr:nth-child(n+51){display:none}", css)
        self.assertNotRegex(css, r"(?m)^#alist tbody tr:nth-child\(n\+51\)")
        self.assertIn("overflow-wrap:anywhere", css)


class CurrentWording(unittest.TestCase):
    FILES = ("README.md", "README.zh.md", "llms.txt", os.path.join("mcp-server", "llms.txt"),
             os.path.join("mcp-server", "README.md"), os.path.join("mcp-score", "README.md"),
             os.path.join("mcp-score", "README.zh.md"), "index.html", os.path.join("zh", "index.html"))

    def test_no_old_names_or_badge(self):
        for f in self.FILES:
            t = read(f)
            for w in ("First Projects", "首批项目", "README badge", "verified in the daily scan", "每日扫描核验"):
                self.assertNotIn(w, t, f)

    def test_tool_text_says_owner(self):
        t = read("mcp-server", "src", "tools.ts")
        strings = re.findall(r'"[^"\n]*"|`[^`]*`', t)
        self.assertFalse([s for s in strings if "maintainer" in s])

    def test_no_promise_of_a_card_for_every_server(self):
        for f in self.FILES:
            t = read(f)
            for w in ("Each scored server gets a shareable score card", "Every scored server also gets a shareable score card",
                      "每个已出分的服务器还有一张可分享的分数卡", "with its tier medal and a score card."):
                self.assertNotIn(w, t, f)

    def test_early_number_only_when_it_qualifies(self):
        for f in ("index.html", os.path.join("zh", "index.html")):
            t = read(f)
            self.assertNotIn("名额未满时，你的页面会立即显示", t)
            self.assertNotIn("While places are open, your page shows its Early Claim number right away", t)

    def test_feedback_receipt_makes_no_promise(self):
        t = read("mcp-server", "src", "feedback.ts")
        self.assertNotIn("reviewed every day", t)
        self.assertNotIn("每天处理", t)


class ValidExamples(unittest.TestCase):
    def test_claim_verify_examples_are_json(self):
        for f in ("llms.txt", os.path.join("mcp-server", "llms.txt")):
            t = read(f)
            m = re.search(r'claim/verify with JSON such as (\{.*?\})', t)
            self.assertTrue(m, f)
            body = json.loads(m.group(1))
            self.assertEqual(set(body), {"name", "method"})
            self.assertIn(body["method"], ("file", "dns", "gist"))
        for f in ("index.html", os.path.join("zh", "index.html")):
            t = read(f).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
            m = re.search(r'claim/verify[^{]*(\{"name":"<[^>]+>","method":"dns"\})', t)
            self.assertTrue(m, f)
            json.loads(m.group(1))
        self.assertNotIn('{\\"name\\",\\"method\\",\\"gist\\"}', read("mcp-score", "static", "mcp.js"))


if __name__ == "__main__":
    unittest.main()
