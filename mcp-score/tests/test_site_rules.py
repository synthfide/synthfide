"""Site-wide rules that once broke: pages work without JavaScript, wording stays current, examples stay valid."""

from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "mcp-score"))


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

    def test_the_way_to_an_id_shows_only_while_the_one_switch_is_on(self):
        import tools_nav as N

        en, zh = (lambda e, z: e), (lambda e, z: z)
        off, on = {"opened": None, "last": "2027-03-31"}, {"opened": "2027-01-05", "last": "2027-03-31"}
        for tr in (en, zh):
            self.assertEqual("", N.id_jump("/", tr, off))
            self.assertIn('href="#getid"', N.id_jump("/", tr, on))
            block = N.get_id("/", tr, on)
            self.assertEqual(1, block.count('id="getid"'))
            self.assertIn('class="portraits" hidden', block)
            self.assertEqual(12, block.count('data-hero="'))
            self.assertEqual(1, block.count('aria-pressed="true"'))
            self.assertNotIn("<img", block)
            for i in range(12):
                self.assertIn(
                    f'aria-label="{tr("Character", "角色")} {i + 1}" aria-pressed="{str(i == 3).lower()}" '
                    f'data-hero="/{N.image_url(f"art/lead{i}.webp")}"',
                    block,
                )
            self.assertIn(
                f"--hero:url(/{N.image_url('art/lead3.webp')});--scene:url(/{N.image_url('art/b5.webp')})", block
            )
            self.assertIn(tr("12 characters, 10 colors", "12 个角色，10 种颜色"), block)
            self.assertEqual("", N.sign_in(tr, off) + N.get_id("/", tr, off) + N.get_id_line(tr, off))
            self.assertIn('data-until="2027-04-01T00:00:00-12:00"', N.get_id("/", tr, on))
            for part in (N.sign_in(tr, on), N.get_id("/", tr, on), N.get_id_line(tr, on)):
                self.assertIn('href="https://id.synthfide.com/', part)
        self.assertIn("给智能体领一个编号", N.get_id("/", zh, on))
        self.assertIn("2027 年 3 月 31 日前领取，", N.get_id("/", zh, on))
        self.assertIn("by March 31, 2027 ", N.get_id("/", en, on))
        self.assertIn(">我的智能体</a>", N.sign_in(zh, on))
        self.assertIn(">My agent</a>", N.sign_in(en, on))
        self.assertIn("想让别人也能查到你？", N.get_id_line(zh, on))
        self.assertEqual("", N.no_website("/", zh, off))
        for tr, words in ((zh, ("没有网站？", "去领一个编号")), (en, ("No website?", "Get an ID"))):
            for part in (*words, 'href="https://id.synthfide.com/explorer"'):
                self.assertIn(part, N.no_website("/", tr, on))

    def test_the_website_way_says_whom_it_is_for_and_opens_with_the_way_to_an_id(self):
        import tools_nav as N

        path, en, zh = N.VERIFY
        for p in (("index.html",), ("zh", "index.html"), ("404.html",), ("privacy", "index.html")):
            page = read(*p)
            self.assertIn(path, page)
            self.assertIn(zh if p[0] == "zh" else en, page)
            for old in ("Show an agent is yours", "证明智能体", "Verify an agent with"):
                self.assertNotIn(old, page, p)
        self.assertIn(
            '<section class="mhero">{no_website(root, T)}<div class="tag">{T(*VERIFY[1:])}</div>',
            read("agents", "agent_build.py"),
        )
        home = read("site", "build.py")
        self.assertIn('</div>{stage(r, tr)}</section>\n{get_id(r, tr)}\n<section id="how">', home)
        self.assertRegex(home, r'<div class="free">[^\n]*</div>\n<div class="owner" id="claim">[^\n]*\n  <a id="early"')
        self.assertIn('<section id="daily"', home)
        self.assertNotIn("id_jump(", home)
        # The links here show as soon as a day is filled in, and the ID site opens on that day: so it is never a later day.
        today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
        self.assertLessEqual(N.PLAN["opened"] or "", today)
        for p in (("index.html",), ("zh", "index.html"), ("404.html",), ("privacy", "index.html")):
            self.assertEqual(bool(N.PLAN["opened"]), 'id="signin"' in read(*p), p)

    def test_404_is_built_from_the_page_frame(self):
        import sys

        sys.path.insert(0, os.path.join(ROOT, "mcp-score"))
        import build

        self.assertEqual(read("404.html"), build.not_found_page())

    def test_privacy_page_is_built_from_the_page_frame(self):
        import sys

        sys.path.insert(0, os.path.join(ROOT, "mcp-score"))
        import build

        self.assertEqual(read("privacy", "index.html"), build.privacy_page())
        for p in (("index.html",), ("zh", "index.html"), ("404.html",)):
            self.assertIn("privacy/", read(*p))
        for p in (("404.html",), ("privacy", "index.html")):  # every page frame links the signed daily records
            self.assertIn("mcp/archive/", read(*p))

    def test_explorers_page_is_built_from_the_page_frame_and_linked_from_home(self):
        import build

        page = read("explorers", "index.html")
        self.assertEqual(page, build.explorers_page())
        self.assertIn("2027 年 3 月 31 日前", page)
        self.assertIn("March 31, 2027", page)
        self.assertIn('href="./explorers/"', read("index.html"))
        self.assertIn('href="../explorers/?lang=zh-CN"', read("zh", "index.html"))
        flow = read(".github", "workflows", "site-cloudflare.yml")
        self.assertIn("explorers/index.html _site/explorers/", flow)
        for v in ("v1", "v2"):  # v1: pages opened before the pictures changed still ask for it
            self.assertIn(f"explorers/{v}/*.webp _site/assets/explorers/{v}/", flow)
        self.assertIn('"/assets/explorers/v2/"', page)
        self.assertEqual(page.count('id="now"></script>'), 1)  # mcp-server/owner fills it
        self.assertIn('"explorers/index.html"', read(".github", "workflows", "keys-worker.yml"))

    def test_a_pull_request_never_publishes_its_own_pages(
        self,
    ):  # its run writes to the live Workers, so a new page once went out before it was merged
        flow = read(".github", "workflows", "site-cloudflare.yml")
        pages = re.search(r"= pull_request \]; then.*?for f in ([^;]+); do", flow, re.S)
        self.assertLess(pages.end(), flow.index("cp -n 404.html _site/"))
        self.assertEqual(set(pages[1].split()), {"404.html"} | set(re.findall(r"cp ([\w-]+/index\.html) _site/", flow)))
        branch = flow[pages.end() :].split("else", 1)[1].split("\n          fi", 1)[0]
        self.assertIn("cp -n check-first/index.html _site/check-first/", branch)

    def test_terms_page_is_built_in_both_languages_and_every_footer_links_it(self):
        import sys

        sys.path.insert(0, os.path.join(ROOT, "mcp-score"))
        import build

        self.assertEqual(read("terms", "index.html"), build.terms_page())
        for p in (
            ("index.html",),
            ("zh", "index.html"),
            ("404.html",),
            ("privacy", "index.html"),
            ("terms", "index.html"),
        ):
            self.assertIn("terms/", read(*p), p)
        for (en, zh), items in build.TERMS_SECTIONS:
            for a, b in ((en, zh), *items):
                self.assertNotRegex(a, r"[\u4e00-\u9fff]")
                self.assertRegex(b, r"[\u4e00-\u9fff]")

    def test_every_line_of_the_privacy_page_is_in_both_languages_and_the_contents_lead_to_it(self):
        import build

        page = build.privacy_page()
        pairs = []

        def walk(x):
            if isinstance(x, tuple) and len(x) == 2 and all(isinstance(t, str) for t in x):
                pairs.append(x)
            elif isinstance(x, tuple):
                for y in x:
                    walk(y)

        for i, title, blocks in build.privacy.SECTIONS:
            self.assertEqual((page.count(f'href="#{i}"'), page.count(f'id="{i}"')), (1, 1), i)
            for y in (title, *(b[1:] for b in blocks)):
                walk(y)
        self.assertGreater(len(pairs), 100)
        for en, zh in (*pairs, *build.privacy.SUMMARY):
            self.assertNotRegex(en, r"[\u4e00-\u9fff]")
            self.assertTrue(re.search(r"[\u4e00-\u9fff]", zh) or en == zh, zh)  # a company's name is the same in both

    def test_free_time_and_locking_are_written_exactly_while_they_are_in_use(self):
        import json
        import build

        plans = json.loads(read("mcp-server", "keys", "plans.json"))
        p, terms = build.privacy, build.SPACE_TERMS
        for page, words in (
            (build.privacy_page(), (p.TIME_KEPT[1], p.REMINDED[1], p.TIME_FOR[1], p.ITEMS_LOCKED)),
            (build.terms_page(), terms[1]),
        ):
            for en, zh in words:
                self.assertEqual((en in page, zh in page), (plans["count"], plans["count"]), en)
        for en, zh in (*p.TIME_KEPT, *p.REMINDED, *p.TIME_FOR, p.ITEMS_KEPT, p.ITEMS_LOCKED, terms[0], *terms[1]):
            self.assertNotRegex(en, r"[\u4e00-\u9fff]")
            self.assertRegex(zh, r"[\u4e00-\u9fff]")
        # the days that are written are the days the service goes by
        for en, zh in (p.ITEMS_LOCKED, terms[1][1]):
            self.assertRegex(en, rf"for {plans['lock']['days']} days.*Everything in it is kept")
            self.assertRegex(zh, rf"{plans['lock']['days']} 天没有打开.*里面的物品都会保留")

    def test_privacy_names_the_visit_statistics_and_sign_in_keeps_them_out(self):
        import build

        page = build.privacy_page()
        self.assertIn("Cloudflare Web Analytics records", page)
        self.assertIn("Cloudflare 的访问统计会记录", page)

    def test_privacy_explains_individual_calls_in_both_languages(self):
        import build

        page = build.privacy_page()
        self.assertGreater(build.privacy.UPDATED, "2026-12-24")
        self.assertEqual(read("privacy", "index.html"), page)
        for phrase in (
            "Anonymous marks",
            "first returns within seven days",
            "up to 100 a day",
            "even if cleanup is delayed",
            "七天内的首次回访",
            "每天最多记录 100 次",
            "即使清理延迟",
            "不包含网络标识、运营商编号或回报票据",
        ):
            self.assertIn(phrase, page)
        for filename, phrase in (
            ("README.md", "Anonymous marks"),
            ("README.zh-CN.md", "不含身份信息的标记"),
        ):
            doc = read("mcp-server", filename)
            self.assertIn(phrase, doc)
            self.assertIn("next_cursor", doc)
            self.assertIn("https://synthfide.com/privacy/", doc)
        discovery = read("mcp-server", "src", "discovery.ts")
        self.assertNotIn("只统计原因", discovery)
        self.assertNotIn("only the reason is counted", discovery)
        self.assertIn("CALL_PRIVACY", discovery)
        self.assertIn("https://synthfide.com/privacy/", discovery)
        for phrase in (
            "Records of single calls are kept for 30 days",
            "The time to the second",
            "the domain of the agent’s public card",
            "the setup channel",
            "no query text, network address, network identifier, access token or report ticket",
            "read-only access code",
            "每次调用的明细保留 30 天",
            "精确到秒",
            "智能体公开名片的域名",
            "接入渠道",
            "不包含查询原文、网络地址、网络标识、访问令牌或回报票据",
            "只读口令",
            "对象留空",
        ):
            self.assertIn(phrase, page)
        self.assertNotIn("keeps no record of what you looked up", page)
        self.assertNotIn("普通查询不会留下你查了什么的记录", page)

        for filename, words in (
            ("README.md", ("30 days", "query text", "network address", "public card")),
            ("README.zh-CN.md", ("30 天", "查询原文", "网络地址", "公开名片")),
        ):
            doc = read("mcp-server", filename)
            for word in words:
                self.assertIn(word, doc)
        tools = read("mcp-server", "src", "tools.ts")
        self.assertNotIn("The intent is counted with nothing about you or the user", tools)
        self.assertNotIn("nothing else is kept", tools)
        self.assertIn("调用明细不保存查询原文和网络地址", tools)

    def test_phone_menu_hides_links_only_with_js(self):
        css = read("assets", "site.css")
        self.assertNotRegex(css, r"(?m)^\s*header nav\{display:none\}")
        self.assertIn(".js header nav{display:none}", css)

    def test_phone_table_cards_only_with_js(self):
        css = read("mcp-score", "static", "mcp.css")
        block = css[css.find("@media(max-width:640px){\n  html:not(.js) .rules") :]
        block = block[: block.find("\n}")]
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
    FILES = (
        "README.md",
        "README.zh.md",
        "llms.txt",
        os.path.join("mcp-server", "llms.txt"),
        os.path.join("mcp-server", "README.md"),
        os.path.join("mcp-server", "README.zh-CN.md"),
        os.path.join("mcp-server", "src", "tools.ts"),
        os.path.join("mcp-score", "README.md"),
        os.path.join("mcp-score", "README.zh.md"),
        "index.html",
        os.path.join("zh", "index.html"),
    )

    def test_no_old_names_or_badge_on_home_and_in_docs(self):
        for f in self.FILES:
            t = read(f)
            for w in (
                "First Projects",
                "首批项目",
                "README badge",
                "README 徽章",
                "verified in the daily scan",
                "每日扫描核验",
            ):
                self.assertNotIn(w, t, f)

    def test_score_badges_keep_english_and_support_chinese(self):
        import badge
        from xml.etree import ElementTree as ET

        for score in (None, 0, 87, 100):
            r = {"score": score}
            en = "MCP score pending" if score is None else f"MCP transparency {score}/100"
            zh = "MCP 分数待定" if score is None else f"MCP 透明度分 {score}/100"
            original = badge.svg("synthfide", en, badge.color(score))
            self.assertEqual(badge.score_badge(r), original)
            self.assertEqual(badge.score_badge(r, "en"), original)
            for lang, value in (("en", en), ("zh", zh)):
                svg = ET.fromstring(badge.score_badge(r, lang))
                self.assertEqual(svg.get("aria-label"), "synthfide: " + value)
                self.assertIn(value, list(svg.itertext()))
                self.assertEqual(svg.get("role"), "img")
        self.assertEqual(badge.text_width("透明度分"), 44.0)

    def test_build_writes_both_badges_without_claim_or_card(self):
        import badge
        import build
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as out:
            root = Path(out)
            names = ("io.github.demo/tool", "io.github.demo/tool.zh", "io.github.demo/team/tool")
            registry = root / "registry.json"
            registry.write_text(
                json.dumps([{"server": {"name": name, "version": "1.0.0"}} for name in names]), encoding="utf-8"
            )
            build.main(str(registry), str(root / "missing.json"), out, False)
            for name in names:
                r = json.loads((root / "mcp/api" / (name + ".json")).read_text(encoding="utf-8"))
                self.assertFalse(r.get("claim"))
                self.assertFalse(r.get("card"))
                for lang, folder in (("en", "mcp/badge"), ("zh", "mcp/badge/zh")):
                    path = root / folder / (name + ".svg")
                    self.assertEqual(path.read_text(encoding="utf-8"), badge.score_badge(r, lang))
            self.assertEqual(len(list((root / "mcp/badge").rglob("*.svg"))), 2 * len(names))

    def test_tool_text_says_owner(self):
        t = read("mcp-server", "src", "tools.ts")
        strings = re.findall(r'"[^"\n]*"|`[^`]*`', t)
        self.assertFalse([s for s in strings if "maintainer" in s])

    def test_no_promise_of_a_card_for_every_server(self):
        for f in self.FILES:
            t = read(f)
            for w in (
                "Each scored server gets a shareable score card",
                "Every scored server also gets a shareable score card",
                "每个已出分的服务器还有一张可分享的分数卡",
                "with its tier medal and a score card.",
                "还有等级奖章和分数卡",
                "also show a tier medal and score card.",
                "as a score card image with a short summary",
            ):
                self.assertNotIn(w, t, f)

    def test_early_number_only_when_it_qualifies(self):
        for f in self.FILES + (os.path.join("mcp-score", "build.py"),):
            t = read(f)
            for w in (
                "place number come back at once",
                "结果和早期认领编号当场返回",
                "and an Early Claim place while places last",
                "get an Early Claim label",
                "早期认领”标识",
            ):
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
    """Verify examples are valid JSON and never name a method on their own: the method is the one claim/start
    lists for the step that was done (a GitHub namespace has no domain for DNS; a repository-less one has no file)."""

    def test_claim_verify_examples_are_json(self):
        import project_guides

        for t in (read("llms.txt"), read("mcp-server", "llms.txt"), *project_guides.CLAIM):
            t = t.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">")
            m = re.search(r'claim/verify[^{]*(\{"name":"<[^>]+>","method":"<[^>]+>"\})', t)
            self.assertTrue(m, t[:80])
            json.loads(m.group(1))
        js = read("mcp-score", "static", "mcp.js")
        self.assertNotIn('{\\"name\\",\\"method\\",\\"gist\\"}', js)
        self.assertNotIn('"file":"dns"', js)
        self.assertIn('\\"method\\":\\"<METHOD>\\"}', js)


class FeedbackSendsOnce(unittest.TestCase):
    def test_home_box_ignores_a_second_send_while_one_is_on_its_way(self):
        for f in ("index.html", os.path.join("zh", "index.html")):
            self.assertIn("if(m.length<3||b.disabled)return;b.disabled=no.disabled=true;", read(f))

    def test_inner_pages_open_one_box_per_link(self):
        js = read("mcp-score", "static", "mcp.js")
        self.assertNotIn('nextElementSibling.classList.contains("fbline")', js)
        self.assertIn('n.classList.contains("fbwrap")', js)


class SecondRound(unittest.TestCase):
    def setUp(self):
        import sys

        for d in ("mcp-score",):
            p = os.path.join(ROOT, d)
            if p not in sys.path:
                sys.path.insert(0, p)

    def test_early_list_holds_only_numbered_places(self):
        import claims as C
        import time

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base = {"active": True, "last_verified": now, "early": True, "early_awarded": True}
        ledger = {
            "a/one": dict(base, early_no=2, early_owner="x", owner="github:x"),
            "b/two": dict(base, early_no=None, early_owner="y", owner="github:y"),
        }
        rows = C.early_status(ledger)["servers"]
        self.assertEqual([r["name"] for r in rows], ["a/one"])
        self.assertTrue(all(r["no"] for r in rows))

    def test_language_is_always_one_the_css_knows(self):
        self.assertIn('l=/^zh/i.test(l)?"zh-CN":"en";', read("mcp-score", "build.py"))
        self.assertIn('l=/^zh/i.test(l)?"zh-CN":"en";', read("404.html"))

    def test_search_recovers_and_follows_the_language_switch(self):
        js = read("assets", "search.js")
        self.assertIn("delete indexes[key]", js)
        self.assertIn("One list could not load", js)
        self.assertIn("q.placeholder=q.dataset[lang]", js)

    def test_search_promises_only_what_it_matches(self):
        b = read("mcp-score", "build.py")
        self.assertNotIn("project name or repository", b)
        self.assertNotIn("项目名或仓库", b)
        self.assertIn("<noscript>", read("mcp-score", "site_search.py"))

    def test_score_threshold_is_in_points(self):
        for f in ("README.md", "README.zh.md", "index.html", os.path.join("zh", "index.html")):
            t = read(f)
            for w in ("80% of the applicable checks are complete", "80% of the checks complete", "适用检查完成"):
                self.assertNotIn(w, t, f)


class ThirdRound(unittest.TestCase):
    def test_tool_summary_threshold_in_points(self):
        t = read("mcp-server", "src", "tools.ts")
        self.assertNotIn("80% of the checks", t)
        self.assertNotIn("完成 80% 的检查", t)

    def test_feedback_box_opens_again_after_a_send(self):
        js = read("mcp-score", "static", "mcp.js")
        self.assertIn("var line=el.lastElementChild", js)
        self.assertEqual(js.count("if(isOpen("), 3)

    def test_noscript_note_shows_both_languages(self):
        b = read("mcp-score", "site_search.py")
        i = b.index("<noscript>")
        self.assertNotIn("{T(", b[i : b.find("</noscript>", i)])


class ExampleCards(unittest.TestCase):
    """The /mcp/ example cards: a readable bold line, and no two lines in the same grid cell."""

    def test_short_title(self):
        import sys

        sys.path.insert(0, os.path.join(ROOT, "mcp-score"))
        import build

        st = build.short_title
        self.assertEqual(st({"name": "com.notion/mcp", "title": "com.notion/mcp"}), "Notion")
        self.assertEqual(st({"name": "com.stripe/mcp", "title": ""}), "Stripe")
        self.assertEqual(st({"name": "io.github.github/github-mcp-server", "title": "GitHub"}), "GitHub")
        self.assertEqual(st({"name": "com.cloudflare.mcp/mcp", "title": "com.cloudflare.mcp/mcp"}), "Cloudflare")
        self.assertEqual(
            st({"name": "io.github.synthfide/synthfide-mcp", "title": "io.github.synthfide/synthfide-mcp"}),
            "synthfide-mcp",
        )

    def test_cards_without_a_medal_keep_name_id_and_score_apart(self):
        # pages built before the medal, served with a newer stylesheet, must not stack text in one cell
        css = read("mcp-score", "static", "mcp.css")
        self.assertIn(".excard:not(:has(img)){grid-template-columns:minmax(0,1fr) auto", css)
        for sel, place in (
            (">b", "grid-column:1;grid-row:1"),
            (">code", "grid-column:1;grid-row:2"),
            (">span", "grid-column:2;grid-row:1/3"),
        ):
            self.assertIn(f".excard:not(:has(img)){sel}{{{place}", css)


class NoLearningNeeded(unittest.TestCase):
    """Search boxes ask for a name people know; terms like "Registry name" or "repository address" stay out of them."""

    def test_search_labels_use_plain_words(self):
        for f in ("index.html", os.path.join("zh", "index.html"), "404.html"):
            t = read(f)
            i = t.find('<form class="')
            form = t[i : t.find("</form>", i)]
            for w in ("Registry", "仓库", "repository", "io.github.you"):
                self.assertNotIn(w, form, f)

    def test_aliases_include_hosts_and_unscoped_packages_without_private_parameters(self):
        import build

        report = dict(
            websiteUrl="https://www.brand.example/docs",
            remotes=["https://api.brand.example/path?key=redacted"],
            packages=[{"id": "brand-cli"}, {"id": "https://example.org/no"}],
        )
        self.assertEqual(build.search_aliases(report), ["api.brand.example", "brand-cli", "brand.example"])

    def test_daily_delegation_uses_the_known_domain_and_full_card(self):
        import daily

        for lang, domain, records in (("en", "<domain>", "my own records"), ("zh-CN", "<域名>", "我自己掌握")):
            step = daily.STEPS[lang].split("\n3. ")[1]
            self.assertNotIn("check_mcp", step)
            for part in (
                records,
                "example.com",
                "check_delegation_statement",
                "agent_card_url",
                "/delegation?principal=" + domain + "&agent=",
            ):
                self.assertIn(part, step)

    def test_preparation_matches_the_three_ownership_checks(self):
        import project_guides

        for text, terms in zip(
            project_guides.PREPARE,
            [
                ("public, readable", "owner", "exact registered name", "subdomain"),
                ("公开可读", "所有者", "完全一致的登记名", "子域名"),
            ],
        ):
            step = text.split("\n3. ")[1].split("\n")[0]
            for term in ("io.github", "server.json", "mcpName", "mcp-name", *terms):
                self.assertIn(term, step)
            self.assertNotIn('"repository"', step)
            self.assertNotIn("pyproject", step)

    def test_daily_heading_matches_navigation(self):
        import build
        from tools_nav import NAV

        _, en, zh = NAV[-1]
        self.assertIn(f"<h2>{en}</h2>", read("index.html"))
        self.assertIn(f"<h2>{zh}</h2>", read("zh/index.html"))
        self.assertIn("<h1>" + build.T(en, zh) + "</h1>", build.use_page("../../"))
        self.assertIn("<h3>" + build.T(en, zh) + "</h3>", build.index_page([], "../", 0))

    def test_disabled_search_keeps_examples_without_scripts(self):
        import build

        for page in (read("index.html"), read("zh/index.html"), read("404.html"), build.index_page([], "../", 0)):
            form = page.split('<form class="hsearch"')[1].split("</form>")[0]
            self.assertRegex(form, r'<input id="hq"[^>]* disabled')
            self.assertRegex(form, r'<button type="submit"[^>]* disabled')
            self.assertRegex(form, r"<noscript>.*JavaScript.*开启.*</noscript>")
            self.assertNotIn(" name=", form)
            self.assertIn('id="examples"', form)
            self.assertIn(">Stripe</a>", form)

    def test_tools_page_shows_the_day_of_the_latest_checks_not_of_the_build(self):
        import build

        rows = [
            {"score": 80, "checked_at": "2020-01-02T03:04:05Z"},
            {"score": 70, "checked_at": "2020-01-01T00:00:00Z"},
            {"score": 60, "checked_at": None},
            {"score": None, "checked_at": "2020-01-09T00:00:00Z"},
        ]
        base = {"name": "a.b/c", "title": "C", "tier": "Gold", "passed": 1, "total": 2, "checks": [], "description": ""}
        page = build.index_page([base | r for r in rows], "../", 4)
        self.assertIn("latest checks 2020-01-02", page)
        self.assertIn("最近检查于 2020-01-02", page)
        tag = build.index_page([], "../", 0).split('<div class="tag">')[1].split("</div>")[0]
        self.assertNotRegex(tag, r"\d{4}-|None")

    def test_an_agent_named_after_its_website_is_one_example(self):
        from site_search import examples

        for agent, shown in (
            (("vibeanalysis.live", "VibeAnalysis.live"), ["VibeAnalysis.live"]),
            (("looloomi.ai", "CometCloud AI"), ["CometCloud AI", "looloomi.ai"]),
        ):
            self.assertEqual(
                re.findall(r'agents/a/[^"]+">([^<]+)</a>', examples("./", agent, ("Tools", "AI agents"))), shown
            )

    def test_home_tool_examples_are_available_on_mcp(self):
        import build

        for f in ("index.html", "zh/index.html"):
            examples = re.findall(r'data-n="([^"]+)"', read(f))
            self.assertEqual(examples, ["com.stripe/mcp", "com.notion/mcp", "npx @playwright/mcp"])
            self.assertEqual(examples, re.findall(r'data-n="([^"]+)"', build.index_page([], "../", 0)))

    def test_moved_content_and_shared_instructions(self):
        import build

        tools = build.index_page([], "../", 0)
        for anchor in ("how", "tiers", "developers", "prepare", "claim-guide", "agent"):
            self.assertEqual(tools.count(f'id="{anchor}"'), 1)
        for prompt in ("claim-prompt", "prepare-prompt"):
            for lang in ("en", "zh-CN"):
                self.assertIn(f'id="{prompt}-{lang}"', tools)
        medals = re.findall(r'<div class="tier t\d"><img src="[^"]*medals/(\w+).webp"', tools)
        self.assertEqual(medals, ["diamond", "platinum", "gold", "silver", "bronze", "starter"])
        for medal in medals:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "mcp-score", "static", "medals", medal + ".webp")))
        for label in ("100 for 30 days in a row", "连续 30 天 100 分", "98–100", "90–97", "80–89", "60–79", "0–59"):
            self.assertIn(label, build.tiers("../"))
        use = build.use_page("../../")
        for lang, file in (("en", "index.html"), ("zh-CN", "zh/index.html")):
            for suffix in ("", "-steps"):
                block = re.search(f'<blockquote id="use-prompt-{lang}{suffix}".*?</blockquote>', read(file), re.S)[0]
                self.assertIn(block, use)
                self.assertNotIn("风险", block)
                if suffix:
                    for detail in ("check_agent", "share_data", "check_delegation_statement", "/check?target="):
                        self.assertIn(detail, block)

    def test_home_uses_the_same_ranking_as_mcp(self):
        import build
        import hashlib
        from pathlib import Path

        search = Path(ROOT, "assets/search.js").read_bytes()
        bundle = build.mcp_js().encode()
        self.assertEqual(bundle.count(search.replace(b"\r\n", b"\n")), 1)
        self.assertEqual(build.ver("mcp/mcp.js"), "mcp/mcp.js?v=" + hashlib.sha256(bundle).hexdigest()[:10])
        for html in (read("index.html"), read("zh/index.html")):
            self.assertNotIn("mcp/mcp.js", html)
        for html in (read("404.html"), build.index_page([], "../", 0)):
            self.assertEqual(html.count(build.ver("mcp/dawn.js")), 1)
        for html in (read("index.html"), read("zh/index.html"), read("404.html"), build.index_page([], "../", 0)):
            self.assertNotIn("assets/search.js", html)
            self.assertEqual(html.count(search.decode().replace("\r\n", "\n")), 1)
        self.assertNotIn("function SF_rank(", read("mcp-score", "static", "mcp.js"))


class PlainWordsForPeople(unittest.TestCase):
    """What people read says what to do in everyday words; codes and technical names stay in data for agents."""

    def test_nav_names_what_you_get(self):
        for f in ("index.html", os.path.join("zh", "index.html"), "404.html"):
            t = read(f)
            nav = t[t.find("<nav") : t.find("</nav>")]
            self.assertNotIn("Developers", nav, f)
            self.assertNotIn("开发者接入", nav, f)
            self.assertIn("mcp/use/", nav, f)

    def test_claim_texts_skip_jargon(self):
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import build as BD

        early = BD.early_page(
            {"limit": 500, "remaining": 499, "full": False, "awarded_total": 1, "active_total": 1, "servers": []},
            "../../",
        )
        # the text people read stays plain; the copy-ready prompt is written for their AI assistant
        people = re.sub(r'<div class="prompt">.*?</div></div>', "", early, flags=re.S)
        people = re.sub(r'<blockquote id="early-prompt-[^"]+"[^>]*>.*?</blockquote>', "", people, flags=re.S)
        for w in ("claim_server", "MCP Registry 中", "official MCP Registry when", "DNS"):
            self.assertNotIn(w, people)

    def test_early_page_hands_the_agent_prompt_over_itself(self):
        # Early Claim used to say "on the server page, expand ..." and people could not find it: the prompt is on the page, with a copy button
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import build as BD

        early = BD.early_page(
            {"limit": 500, "remaining": 499, "full": False, "awarded_total": 1, "active_total": 1, "servers": []},
            "../../",
        )
        self.assertIn('data-copy-lang="early-prompt"', early)
        for l in ("en", "zh-CN"):
            self.assertRegex(
                early, rf'<blockquote id="early-prompt-{l}" lang="{l}">[^<]*claim_server[^<]*/claim/verify'
            )
        # the assistant stops on a server already claimed, asks when the project names more than one, and verifies with every field the tool needs
        for w in (
            "already claimed",
            "ask me which one",
            "If you find no name",
            "same name, action &quot;verify&quot;",
            "已经认领过",
            "先问我认领哪一个",
            "找不到名称",
            "name 不变",
            "发给 AI 助手",
            "For your AI assistant",
        ):
            self.assertIn(w, early)
        self.assertNotIn("<b>prompt</b>", early)
        for w in ("On your server's page, open", "在服务器页面展开"):
            self.assertNotIn(w, early)
        full = BD.early_page(
            {"limit": 500, "remaining": 0, "full": True, "awarded_total": 500, "active_total": 500, "servers": []},
            "../../",
        )
        self.assertNotIn("early-prompt", full)
        src = open(os.path.join(os.path.dirname(__file__), "..", "build.py"), encoding="utf-8").read()
        sec = src[src.find('<section id="claim">') : src.find("</section>", src.find('<section id="claim">'))]
        for w in ("DNS", "claim_server", "io.github", "TXT"):
            self.assertNotIn(w, sec)

    def test_use_page_puts_the_text_to_copy_first(self):
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import build as BD

        t = BD.use_page("../../")
        self.assertLess(t.find('data-copy-lang="use-prompt"'), t.find('<ol class="steps">'))
        self.assertIn("use-prompt-zh-CN", t)

    def test_team_packages_hold_the_same_address_and_only_the_check(self):
        import tomllib
        import build as BD

        address = "https://mcp.synthfide.com/mcp?via=direct&m=package"
        for key, _, files in BD.PACKAGES:
            for path, dest, _ in files:
                text = read("integrations", path)
                for doc in ("README.md", "README.zh.md"):
                    self.assertIn("(" + path + ")", read("integrations", doc))
                    self.assertIn(dest, read("integrations", doc))
                # every Synthfide address in a package is the committed one, nothing else
                self.assertLessEqual(
                    set(re.findall(r"https://mcp\.synthfide\.com/mcp[^\s\"'`)]*", text)), {address}, path
                )
                # reports stay off: the only mention of report_outcome is the instruction not to call it without agreement
                for line in text.splitlines():
                    if "report_outcome" in line:
                        self.assertRegex(
                            line,
                            r"(Do not call `report_outcome` unless the user has agreed|用户同意回报之前，不调用 `report_outcome`|only after the user agrees|用户同意回报后才调用)",
                            path,
                        )
                if path.endswith(".json"):
                    self.assertEqual(json.loads(text)["mcpServers"]["synthfide"]["url"], address)
                if path.endswith(".toml"):
                    self.assertEqual(tomllib.loads(text), {"mcp_servers": {"synthfide": {"url": address}}})
        self.assertEqual(
            json.loads(read("integrations", "claude-code", "mcp.json"))["mcpServers"]["synthfide"]["type"], "http"
        )
        self.assertRegex(
            read("integrations", "claude-code/synthfide-check/SKILL.md"),
            r"^---\nname: synthfide-check\ndescription: .+\n---\n",
        )
        self.assertRegex(
            read("integrations", "cursor/synthfide-check.mdc"), r"^---\ndescription: .+\nalwaysApply: true\n---\n"
        )
        reports = read("integrations", "reports.md")
        for word in (
            "report_outcome",
            "report.ticket",
            "outcome",
            "decision",
            "30",
            "24",
            "stage and kind of problem",
            "one shared by all reports from your network",
            "出错环节和问题类型",
            "由你这个网络的所有回报共用",
        ):
            self.assertIn(word, reports)

    def test_setup_commands_pass_the_same_address_in_every_shell(self):
        import shutil, subprocess

        address = "https://mcp.synthfide.com/mcp?via=direct&m=package"
        cmd = re.search(
            r"^claude mcp add .+$", read("integrations", "claude-code/synthfide-check/SKILL.md"), re.M
        ).group(0)
        self.assertIn(f'"{address}"', cmd)  # quoted: zsh would read "?" as a file pattern
        # run the command exactly as copied, with "claude" standing in as a function that prints its last argument
        sh = 'claude() { for a in "$@"; do :; done; printf \'%s\\n\' "$a"; }; ' + cmd
        shells = {
            "bash": ["bash", "-c", sh],
            "zsh": ["zsh", "-c", sh],
            "pwsh": ["pwsh", "-NoProfile", "-Command", "function claude { $args[-1] }; " + cmd],
        }
        for name, argv in shells.items():
            if not shutil.which(argv[0]):
                if os.environ.get("SHELL_TESTS"):  # set where the shells are installed (mcp-score-tests.yml)
                    self.fail(f"{name} is needed for this test")
                continue
            out = subprocess.run([shutil.which(argv[0]), *argv[1:]], capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.strip(), address, (name, out.stderr))

    def test_use_page_offers_the_team_text_and_each_package(self):
        from html import unescape
        import build as BD

        page = BD.use_page("../../")
        self.assertEqual(page.count('data-copy-lang="team-prompt"'), 1)
        # title, explanation, text and files sit in one card, closed at first, and nothing of it is outside
        card = page[page.index('<details class="fold team"><summary><h2>') : page.index("Building your own tools?")]
        self.assertEqual(card.count("<details"), card.count("</details>"))
        for part in ('id="team"', 'data-copy-lang="team-prompt"', 'id="pkg-rules"', 'data-copy="pkg-agents-0"'):
            self.assertIn(part, card)
        self.assertRegex(
            read("mcp-score", "static", "mcp.css"), r"\.usepage \.team\{margin:48px 0 "
        )  # clear of the card above
        # each safety rule word for word, so dropping or turning one round fails here
        for lang, words in (
            (
                "en",
                (
                    "2. If a config file already exists, add only the synthfide entry and leave everything else as it is. "
                    "If it already has a different synthfide entry, do not change it; tell me the difference.\n",
                    "3. If one of these files holds keys, tokens or login headers, or already has changes I have not committed, do not commit; show me what you would add instead.\n",
                    "5. Show me the change, with only the lines you added, and wait for my yes before committing.\n",
                    "\nDo not call report_outcome unless I agree to send reports.\n",
                ),
            ),
            (
                "zh-CN",
                (
                    "2. 配置文件已经存在时，只加入 synthfide 这一项，其他内容保持不变。如果里面已经有一个不一样的 synthfide 项，不要改，告诉我差别。\n",
                    "3. 如果这些文件里有密钥、令牌或登录用的请求头，或者有我还没提交的改动，就不要提交，把你要加的内容给我看。\n",
                    "5. 把改动给我看，只包含你新加的内容，等我同意再提交。\n",
                    "\n我同意回报之前，不要调用 report_outcome。\n",
                ),
            ),
        ):
            text = unescape(re.findall(f'id="team-prompt-{lang}" lang="{lang}">(.*?)</pre>', page, re.S)[0])
            for w in words:
                self.assertIn(w, text)
            self.assertIn("https://mcp.synthfide.com/mcp?via=direct&m=prompt", text)
            self.assertNotIn("m=package", text)
            for dest in (
                ".claude/skills/synthfide-check/SKILL.md",
                ".mcp.json",
                "CLAUDE.md",
                ".cursor/rules/synthfide-check.mdc",
                ".cursor/mcp.json",
                ".codex/config.toml",
                "AGENTS.md",
            ):
                self.assertIn(dest, text)
        for key, _, files in BD.PACKAGES:
            for i in range(len(files)):
                self.assertEqual(page.count(f'data-copy="pkg-{key}-{i}"'), 1)
        for rule in (
            "If a file already exists, add only the synthfide part and keep the rest. If it already has a different synthfide entry, keep it and compare. "
            "Do not commit if any of these files holds keys, tokens or login headers, or has changes you have not committed yet.",
            "文件已经存在时，只加入 synthfide 那部分，其他内容保持不变；里面已经有一个不一样的 synthfide 项时，保留原样，自己对比。"
            "如果这些文件里有密钥、令牌或登录用的请求头，或者有还没提交的改动，先不要提交。",
        ):
            self.assertIn(rule, page)
        self.assertIn(
            "When a config file already exists, add only the `synthfide` entry and keep everything else. If it already has a different `synthfide` entry, keep it and compare the two yourself. "
            "Do not commit if any of these files holds keys, tokens or login headers, or already has changes you have not committed.",
            read("integrations", "README.md"),
        )
        self.assertIn(
            "配置文件已经存在时，只加入 `synthfide` 这一项，其他内容保持不变。如果里面已经有一个不一样的 `synthfide` 项，保留原样，自己对比一下。"
            "如果这些文件里有密钥、令牌或登录用的请求头，或者有还没提交的改动，先不要提交。",
            read("integrations", "README.zh.md"),
        )

    def test_every_box_on_the_use_page_keeps_its_text_off_the_edge(self):
        import build as BD

        page, css = BD.use_page("../../"), read("mcp-score", "static", "mcp.css")
        # text straight inside a box is a kind the page gives side padding to; a bare <pre> there touched the border
        self.assertNotRegex(page, r'</button></div>\s*<pre class="rpre"')
        for rule in (
            ".usepage .prompt>p{padding:0 var(--pad)",
            ".usepage .prompt>details{padding:0 var(--pad)",
            ".usepage .prompt blockquote{padding:20px var(--pad)",
            ".usepage .team details.prompt>summary{padding:14px var(--pad)}",
            ".usepage .file{margin:0 var(--pad)",
        ):
            self.assertIn(rule, css)
        # the words people read for finding a tool hold no parameters; those are copied along from the folded part
        for lang in ("en", "zh-CN"):
            seen = re.search(f'<blockquote id="find-task-{lang}" lang="{lang}">(.*?)</blockquote>', page)[1]
            self.assertNotRegex(seen, r"find_tool|=")
            self.assertIn(
                "find_tool",
                re.search(f'<blockquote id="find-task-{lang}-steps" lang="{lang}">(.*?)</blockquote>', page)[1],
            )

    def test_copied_setup_names_where_the_visit_came_from(self):
        import shutil, subprocess

        if not shutil.which("node"):
            self.skipTest("needs node")
        js = read("mcp-score", "static", "mcp.js")
        start = js.index("  var FROM=(function(){")
        end = js.index("  function copy(text,btn){")
        script = (
            "var out=[];for(const [q,stored] of [['?from=badge',null],['?from=evil',null],['',null],['','share'],['?from=share','badge']]){"
            "var store=new Map(stored?[['sf-from',stored]]:[]);var location={search:q};"
            "var sessionStorage={getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,v)};var window={};"
            + js[start:end]
            + "out.push(window.SF_via('a https://mcp.synthfide.com/mcp?via=direct&m=package b https://mcp.synthfide.com/mcp?via=direct&m=prompt c https://mcp.synthfide.com/mcp'))}"
            "console.log(JSON.stringify(out))"
        )
        got = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
        u = lambda v: (
            f"a https://mcp.synthfide.com/mcp?via={v}&m=package b https://mcp.synthfide.com/mcp?via={v}&m=prompt c https://mcp.synthfide.com/mcp"
        )
        # first page decides; later pages never overwrite it; a word not on the list is "unknown"
        self.assertEqual(got, [u("badge"), u("unknown"), u("direct"), u("share"), u("badge")])

    def test_agent_page_prompt_and_table_have_no_codes(self):
        src = open(
            os.path.join(os.path.dirname(__file__), "..", "..", "agents", "agent_build.py"), encoding="utf-8"
        ).read()
        prompts = src[src.find("AGENT_PROMPT_EN") : src.find("CLAIM_PROMPT_EN")]
        for w in ("no_known_issue", "mismatch", "unknown)"):
            self.assertNotIn(w, prompts)
        self.assertNotIn('placeholder="example.com"', src)
        self.assertNotIn('("unknown", "未知")', src)


class FixedAfterReview(unittest.TestCase):
    """Rules from bugs fixed on these pages; each one stays fixed."""

    def setUp(self):
        import sys

        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        import build as BD

        self.BD = BD

    def test_project_picture_only_from_an_owner_that_was_checked(self):
        g = self.BD.gh_owner
        self.assertEqual(g({"name": "io.github.acme/tool", "repository": ""}), "acme")
        fake = {
            "name": "com.example/mcp",
            "repository": "https://github.com/stripe/agent-toolkit",
            "status": {"ownership": "miss"},
        }
        self.assertIsNone(g(fake))
        # an endpoint on the namespace's own domain passes the ownership check, but says nothing about the repository
        ep = dict(
            fake,
            status={"ownership": "pass"},
            evidence={"ownership": {"en": "The endpoint is served from the namespace domain example.com"}},
        )
        self.assertIsNone(g(ep))
        decl = dict(
            fake,
            status={"ownership": "pass"},
            evidence={"ownership": {"en": "The repository declares this Registry name (com.example/mcp)"}},
        )
        self.assertEqual(g(decl), "stripe")

    def test_text_to_send_encodes_the_lookup_and_uses_the_full_card_address(self):
        for p in (self.BD.USE_PROMPT_EN, self.BD.USE_PROMPT_ZH):
            self.assertTrue("URL-encode" in p or "URL 编码" in p)
            self.assertIn("check_agent", p)
            self.assertNotIn("agents/api/<", p)

    def test_style_script_and_icon_addresses_change_with_the_files(self):
        t = self.BD.page("t", "d", "", "/", "https://synthfide.com/")
        self.assertRegex(t, r'href="/assets/dawn\.css\?v=[0-9a-f]{10}"')
        self.assertRegex(t, r'href="/mcp/dawn\.css\?v=[0-9a-f]{10}"')
        self.assertRegex(t, r'src="/mcp/dawn\.js\?v=[0-9a-f]{10}"')
        self.assertRegex(
            t, r'<link rel="icon"[^>]* href="/assets/favicon\.ico\?v=[0-9a-f]{10}"'
        )  # browsers keep an icon for weeks

    def test_agent_search_hint_follows_the_language_switch(self):
        src = open(
            os.path.join(os.path.dirname(__file__), "..", "..", "agents", "agent_build.py"), encoding="utf-8"
        ).read()
        self.assertIn('data-en="Filter this list" data-zh="在名单里筛选"', src)
        self.assertIn("MutationObserver(ph)", src)

    def test_no_promise_beyond_what_the_text_asks(self):
        t = self.BD.use_page("../../")
        for w in ("会先告诉你分数", "it tells you the score first", "它会完成认领"):
            self.assertNotIn(w, t)


class EveryToolIsReachable(unittest.TestCase):
    """Any tool page is one step from the home pages and from every page's footer."""

    def test_home_pages_link_every_tool(self):
        from tools_nav import TOOLS

        root = os.path.join(os.path.dirname(__file__), "..", "..")
        for f, r in (("index.html", "./"), ("zh/index.html", "../")):
            html = open(os.path.join(root, f), encoding="utf-8").read()
            for u, _, _ in TOOLS:
                self.assertIn(f'href="{r}{u}"', html, (f, u))

    def test_home_offers_both_checks(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        html = open(os.path.join(root, "index.html"), encoding="utf-8").read()
        cta = html[html.index('<section id="coverage">') :]
        cta = cta[: cta.index("</section>")]
        for u in ("mcp/", "agents/"):
            self.assertIn(f'href="./{u}"', cta)

    def test_page_frame_footer_links_every_tool(self):
        import build as MB
        from tools_nav import TOOLS

        html = MB.page("t", "d", "<p>x</p>", "../../", "https://synthfide.com/x/")
        foot = html[html.index('<footer class="mfoot">') :]
        for u, _, _ in TOOLS:
            self.assertIn(f'href="../../{u}"', foot, u)


class OneTopBar(unittest.TestCase):
    """Every page shows the same top bar: the same links, in the same order, with the same words."""

    @staticmethod
    def bar(html):
        import re

        i = html.index('<nav id="mainnav"')
        nav = html[i : html.index("</nav>", i)]
        return [
            (re.sub(r"^(\.\./)+|^\./|^/", "", h), re.sub(r"\|+", "|", re.sub(r"<[^>]+>", "|", t)).strip("|"))
            for h, t in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', nav)
        ]

    def test_every_page_has_the_same_bar(self):
        import build as MB
        from tools_nav import NAV

        root = os.path.join(os.path.dirname(__file__), "..", "..")
        self.assertEqual(
            NAV,
            (
                ("", "Home", "首页"),
                ("mcp/", "MCP scores", "MCP透明分"),
                ("agents/", "Check another agent", "查对方"),
                ("mcp/use/", "Let your AI check", "让AI去查"),
            ),
        )
        want_en = [(u, en) for u, en, _ in NAV]
        want_zh = [(u, zh) for u, _, zh in NAV]
        want_both = [(u, f"{en}|{zh}") for u, en, zh in NAV]
        self.assertEqual(self.bar(open(os.path.join(root, "index.html"), encoding="utf-8").read()), want_en)
        self.assertEqual(self.bar(open(os.path.join(root, "zh/index.html"), encoding="utf-8").read()), want_zh)
        self.assertEqual(self.bar(open(os.path.join(root, "404.html"), encoding="utf-8").read()), want_both)
        self.assertEqual(self.bar(MB.page("t", "d", "<p>x</p>", "../../", "https://synthfide.com/x/")), want_both)

    def test_generated_pages_keep_the_four_links_and_both_footer_entries(self):
        import build
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as out:
            registry = Path(out, "registry.json")
            registry.write_text(json.dumps([{"server": {"name": "io.github.demo/tool", "version": "1.0.0"}}]))
            build.main(str(registry), os.path.join(out, "missing.json"), out, False)
            files = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in Path(out).rglob("*.html")}
        self.assertTrue(
            {
                "mcp/index.html",
                "mcp/report/index.html",
                "mcp/early/index.html",
                "mcp/use/index.html",
                "mcp/improved/index.html",
                "mcp/s/io.github.demo/tool/index.html",
                "privacy/index.html",
                "terms/index.html",
                "404.html",
            }
            <= files.keys()
        )
        for path, html in files.items():
            self.assertEqual(self.bar(html), self.bar(read("404.html")), path)
            if path.startswith("mcp/browse/"):
                self.assertEqual(html.count('role="search"'), 1)
            elif path not in ("mcp/index.html", "404.html"):
                self.assertNotIn('role="search"', html, path)
        for html in [read("index.html"), read("zh/index.html"), *files.values()]:
            foot = html.split("<footer")[1].split("</footer>")[0]
            for dest in ("mcp/report/", "mcp/early/"):
                self.assertIn(dest, foot)


class StageNames(unittest.TestCase):
    def test_the_picture_on_the_stage_never_moves_a_paragraph_on_another_page(
        self,
    ):  # both were once named "lead", and an opening paragraph left its place
        css = re.sub(r"/\*.*?\*/", "", read("assets", "dawn.css"), flags=re.S)
        self.assertIn('class="herofig"', read("index.html"))
        for rule, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"\.lead\b", rule):
                self.assertNotIn("position:absolute", body.replace(" ", ""), rule)
