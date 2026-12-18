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
        for p in (("index.html",), ("zh", "index.html"), ("404.html",)):
            self.assertIn('document.documentElement.classList.add("js")', read(*p))
        # the mark comes first, so a blocked localStorage can never stop it
        head = read("mcp-score", "build.py")
        i = head.find('<script>document.documentElement.classList.add("js");')
        self.assertGreater(i, 0)
        self.assertLess(i, head.find("localStorage.getItem", i))
        self.assertIn("try{{s=localStorage.getItem", head)

    def test_404_is_built_from_the_page_frame(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "mcp-score"))
        import build
        self.assertEqual(read("404.html"), build.not_found_page())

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
        # before the script runs only; once paging starts the script decides (page 2 and search hits must show)
        self.assertIn(".js #alist:not(.paged) tbody tr:nth-child(n+51){display:none}", css)
        self.assertNotRegex(css, r"(?m)^#alist tbody tr:nth-child\(n\+51\)")
        self.assertIn("overflow-wrap:anywhere", css)


class CurrentWording(unittest.TestCase):
    FILES = ("README.md", "README.zh.md", "llms.txt", os.path.join("mcp-server", "llms.txt"),
             os.path.join("mcp-server", "README.md"), os.path.join("mcp-server", "README.zh-CN.md"), os.path.join("mcp-server", "src", "tools.ts"), os.path.join("mcp-score", "README.md"),
             os.path.join("mcp-score", "README.zh.md"), "index.html", os.path.join("zh", "index.html"))

    def test_no_old_names_or_badge(self):
        for f in self.FILES:
            t = read(f)
            for w in ("First Projects", "首批项目", "README badge", "README 徽章", "verified in the daily scan", "每日扫描核验"):
                self.assertNotIn(w, t, f)

    def test_tool_text_says_owner(self):
        t = read("mcp-server", "src", "tools.ts")
        strings = re.findall(r'"[^"\n]*"|`[^`]*`', t)
        self.assertFalse([s for s in strings if "maintainer" in s])

    def test_no_promise_of_a_card_for_every_server(self):
        for f in self.FILES:
            t = read(f)
            for w in ("Each scored server gets a shareable score card", "Every scored server also gets a shareable score card",
                      "每个已出分的服务器还有一张可分享的分数卡", "with its tier medal and a score card.",
                      "还有等级奖章和分数卡", "also show a tier medal and score card.", "as a score card image with a short summary"):
                self.assertNotIn(w, t, f)

    def test_early_number_only_when_it_qualifies(self):
        for f in self.FILES + (os.path.join("mcp-score", "build.py"),):
            t = read(f)
            for w in ("place number come back at once", "结果和早期认领编号当场返回", "and an Early Claim place while places last",
                      "get an Early Claim label", "早期认领”标识"):
                self.assertNotIn(w, t, f)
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
            # a GitHub or GitLab namespace has no domain to put a DNS record on
            if re.match(r"io\.(github|gitlab)\.", body["name"]):
                self.assertNotEqual(body["method"], "dns")
        for f in ("index.html", os.path.join("zh", "index.html")):
            t = read(f).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
            m = re.search(r'claim/verify[^{]*(\{"name":"<[^>]+>","method":"file"\})', t)
            self.assertTrue(m, f)
            json.loads(m.group(1))
        self.assertNotIn('{\\"name\\",\\"method\\",\\"gist\\"}', read("mcp-score", "static", "mcp.js"))


if __name__ == "__main__":
    unittest.main()


class FeedbackSendsOnce(unittest.TestCase):
    def test_home_box_ignores_a_second_send_while_one_is_on_its_way(self):
        for f in ("index.html", os.path.join("zh", "index.html")):
            self.assertIn("if(m.length<3||b.disabled)return;b.disabled=true;", read(f))

    def test_inner_pages_open_one_box_per_link(self):
        js = read("mcp-score", "static", "mcp.js")
        self.assertNotIn('nextElementSibling.classList.contains("fbline")', js)
        self.assertEqual(js.count('parentNode.querySelector(".fbline"))return;'), 2)
        self.assertIn('n.classList.contains("fbwrap")', js)


class ClaimExampleMatchesTheServer(unittest.TestCase):
    """The server page's verify example uses DNS only where the namespace is a domain, as claim.ts namespaceDomain."""
    def test_rule(self):
        js = read("mcp-score", "static", "mcp.js")
        m = re.search(r'\(/(\^io.*?)/i\.test\(name\)\?"file":"dns"\)', js)
        self.assertTrue(m)
        rx = re.compile(m.group(1).replace("\\/", "/"), re.I)
        for name, want in (("io.github.a/b", "file"), ("io.gitlab.a/b", "file"), ("solo/x", "file"), ("com.stripe/mcp", "dns")):
            self.assertEqual("file" if rx.search(name) else "dns", want, name)


class SecondRound(unittest.TestCase):
    def setUp(self):
        import sys
        for d in ("mcp-score", "agents"):
            p = os.path.join(ROOT, d)
            if p not in sys.path:
                sys.path.insert(0, p)

    def test_early_list_holds_only_numbered_places(self):
        import claims as C
        import time
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base = {"active": True, "last_verified": now, "early": True, "early_awarded": True}
        ledger = {"a/one": dict(base, early_no=2, early_owner="x", owner="github:x"),
                  "b/two": dict(base, early_no=None, early_owner="y", owner="github:y")}
        rows = C.early_status(ledger)["servers"]
        self.assertEqual([r["name"] for r in rows], ["a/one"])
        self.assertTrue(all(r["no"] for r in rows))

    def test_language_is_always_one_the_css_knows(self):
        self.assertIn('l=/^zh/i.test(l)?"zh-CN":"en";', read("mcp-score", "build.py"))
        self.assertIn('l=/^zh/i.test(l)?"zh-CN":"en";', read("404.html"))

    def test_search_recovers_and_follows_the_language_switch(self):
        js = read("mcp-score", "static", "mcp.js")
        self.assertIn(".catch(function(e){loading=null;throw e})", js)
        self.assertIn('Search did not load', js)
        self.assertNotIn('qs.textContent=total', js)

    def test_search_promises_only_what_it_matches(self):
        b = read("mcp-score", "build.py")
        self.assertNotIn("project name or repository", b)
        self.assertNotIn("项目名或仓库", b)
        self.assertIn("<noscript>", b)

    def test_score_threshold_is_in_points(self):
        for f in ("README.md", "README.zh.md", "index.html", os.path.join("zh", "index.html")):
            t = read(f)
            for w in ("80% of the applicable checks are complete", "80% of the checks complete", "适用检查完成"):
                self.assertNotIn(w, t, f)

    def test_agent_evidence_reads_in_both_languages(self):
        import agent_build as AB
        self.assertIn('<span lang="zh-CN">已核实</span>', AB.evidence_text("verified", "signature"))
        self.assertIn("签名未通过核验", AB.evidence_text("kid not found in JWKS", "signature"))
