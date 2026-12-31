import ast
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import posixpath
import re
import sys
import unittest
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-score"))
import build as b
import directory as d


def tool(i, title, desc=""):
    return dict(name=f"org.example/t{i:03}", title=title, score=90, tier="gold", description=desc)


class Directory(unittest.TestCase):
    def test_static_paths_and_coverage(self):
        rows = [tool(i, "Notion") for i in range(202)]
        rows += [tool(i + 202, t) for i, t in enumerate(["1Box", "工具", "A", "No", "nO", "N!", "7", "★", "AA"])]
        pages = dict(d.directory(rows[::-1], b.short_title, b.T, b.page, b.search_box, b.SITE, b.CARD.TIER_NAME))
        names = []
        for path, html in pages.items():
            self.assertIn(f'rel="canonical" href="{b.SITE}/{path}"', html)
            found = re.findall(r'class="drow" href="[^"]*mcp/s/(.+?)/"', html)
            self.assertEqual(len(re.findall(r'<a [^>]*href="[^"]*mcp/s/', html)), len(found))
            self.assertLessEqual(len(found), 100)
            names.extend(found)
        todo, seen = ["mcp/browse/"], set()
        while todo:
            path = todo.pop()
            if path in seen:
                continue
            seen.add(path)
            for ref in re.findall(r'<a [^>]*href="([^"]*mcp/browse/[^"]*)"', pages[path]):
                target = posixpath.normpath(path + ref) + "/"
                self.assertIn(target, pages)
                todo.append(target)
        self.assertEqual(seen, pages.keys())
        self.assertEqual(Counter(names), Counter(t["name"] for t in rows))
        self.assertNotIn("mcp/browse/z/", pages)
        self.assertIn("mcp/browse/n/o/page/3/", pages)
        self.assertIn("mcp/browse/other/other/", pages)
        self.assertIn("mcp/browse/digits/", pages)
        for pattern in [r"<title>(.*?)</title>", r'name="description" content="([^"]+)"']:
            self.assertEqual(len({re.search(pattern, h)[1] for h in pages.values()}), len(pages))

    def test_related(self):
        rows = [
            tool(0, "Lotus MCP", "flower notes"),
            tool(1, "Lotus server", "car"),
            tool(2, "Lotus API", "flower notes"),
            tool(3, "Lotus MCP"),
            tool(4, "MCP server"),
        ]
        answer = d.neighbours(rows, b.short_title)
        self.assertEqual(answer, d.neighbours(rows[::-1], b.short_title))
        self.assertEqual(answer[rows[0]["name"]], [rows[3], rows[2], rows[1]])
        self.assertNotIn(rows[4]["name"], answer)
        for name, items in answer.items():
            self.assertLessEqual(len(items), 4)
            self.assertNotIn(name, [t["name"] for t in items])

    def test_resources(self):
        hashes = {
            "assets/site.css": "fb88bfdc00b155894d0f43f512762a2fc54cf0ae6abace81cee46eb9571d5f8b",
            "mcp-score/static/mcp.css": "f6473ec4494f326960a5fb03db788e16da4a08329553ff7100e238b238c93300",
            "mcp-score/static/mcp.js": "7b659c4c18d9e6aad3910225e70306aecdc72c5029d87fe1ec00e28d58920696",
            "agents/agents.css": "36a41411ef20fc64310b7c35b157fa238dfe45f731462edce38bf4d8ad60ebfd",
            "assets/search.js": "9a2449b4c8c9f89cfe21f357de59c1b6f0eb5a03b3039d0dc507ee87742264fa",
        }
        for path, digest in hashes.items():
            self.assertEqual(sha256((ROOT / path).read_bytes()).hexdigest(), digest, path)
        for html in (
            b.page("", "", "", "/", b.SITE),
            *(
                (ROOT / p).read_text(encoding="utf8")
                for p in (
                    "index.html",
                    "zh/index.html",
                    "404.html",
                    "records/index.html",
                    "check-first/index.html",
                    "mcp-score/archive.html",
                    "terms/index.html",
                    "privacy/index.html",
                    "explorers/index.html",
                )
            ),
        ):
            self.assertNotRegex(html, r'(?:src|href)="[^"]*/(?:site\.css|agents\.css|mcp\.css|mcp\.js|search\.js)')
            self.assertIn("assets/dawn.css", html)
            self.assertEqual("mcp/browse/" in html, b.BROWSE)
            self.assertIn('mcp/"', html)
        self.assertIn(sha256(b.dawn_js().encode()).hexdigest()[:10], b.ver("mcp/dawn.js"))

    def test_translations(self):
        for filename in ("site/build.py", "mcp-score/directory.py", "mcp-score/tools_nav.py"):
            src = (ROOT / filename).read_text(encoding="utf8")
            self.assertNotIn("???", src)
            for node in ast.walk(ast.parse(src)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("T", "tr"):
                    if not any(isinstance(a, ast.Starred) for a in node.args):
                        self.assertEqual(len(node.args), 2)
                        a, z = map(ast.unparse, node.args)
                        if re.search(r"[\u4e00-\u9fff]", z):
                            self.assertRegex(a, "[a-zA-Z]")
                            self.assertNotRegex(a, r"[\u4e00-\u9fff]")

    def test_live_and_offline_example(self):
        spec = importlib.util.spec_from_file_location("home", ROOT / "site/build.py")
        home = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(home)
        row = json.loads(home.SNAPSHOT.read_text(encoding="utf8"))
        self.assertEqual(home.notion(ROOT, home.SNAPSHOT), row)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, "mcp/api/com.notion/mcp.json")
            source.parent.mkdir(parents=True)
            live = dict(row, score=91, tier="gold")
            source.write_text(json.dumps(live), encoding="utf8")
            self.assertEqual(home.notion(tmp), live)
        for lang, file in [("en", "index.html"), ("zh", "zh/index.html")]:
            html = (ROOT / file).read_text(encoding="utf8")
            self.assertIn(f'class="total"><b>{row["score"]}</b>', html)
            self.assertIn(row["checked_at"][:10], html)
            for value in (None, 93):
                alternate = dict(row, score=value, tier="gold" if value else None)
                page = home.page(lang, ("agent.test", "Example"), alternate)
                self.assertIn(f'class="total"><b>{value or "—"}</b>', page)

    def test_switch(self):
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("home", ROOT / "site/build.py")
        home = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(home)
        import sitemap

        for state in (False, True):
            with self.subTest(state=state), patch.object(b, "BROWSE", state):
                with tempfile.TemporaryDirectory() as out:
                    registry = Path(out, "registry.json")
                    registry.write_text(json.dumps([{"server": {"name": "io.github.demo/tool", "version": "1.0.0"}}]))
                    b.main(str(registry), str(Path(out, "missing.json")), out, False)
                    detail = Path(out, "mcp/s/io.github.demo/tool/index.html").read_text(encoding="utf8")
                    self.assertEqual("mcp/browse/" in detail.split('class="crumbs">')[1].split("</div>")[0], state)
                    self.assertIn(b.SITE + "/mcp/browse/", sitemap.pages(out))
                    self.assertIn("mcp/browse/", Path(out, "mcp/browse/t/index.html").read_text(encoding="utf8"))
                for html in [
                    home.page(lang, ("agent.test", "Example"), home.notion(ROOT, home.SNAPSHOT))
                    for lang in ("en", "zh")
                ] + [detail, b.index_page([], "../", 0), b.related_tools([tool(1, "Tree")], "../"), b.footer("/", b.T)]:
                    self.assertEqual("mcp/browse/" in html, state)
                    if not state:
                        self.assertNotRegex(html, "工具目录|Tool directory|Browse all tools|浏览所有工具")
                        self.assertIn('mcp/"', html)

    def test_exact_and_description(self):
        rows = [
            tool(i, t)
            for i, t in enumerate(
                [" 茶 ", "茶", "🎲", "🎲", "MCP", "mcp", "MCP Server", "mcp server", "server", "Server"]
            )
        ]
        rows += [tool(10, "Lotus", "silviculture"), tool(11, "Lotus agent"), tool(12, "Oak", "silviculture")]
        result = d.neighbours(rows, b.short_title)
        for i in range(4):
            self.assertEqual(result.get(rows[i]["name"]), [rows[i ^ 1]])
        for i in range(4, 10):
            self.assertNotIn(rows[i]["name"], result)
        self.assertEqual(result[rows[10]["name"]], rows[11:])
        self.assertEqual(result, d.neighbours(rows[::-1], b.short_title))

    def test_other_reads_as_a_link_and_comes_last(self):
        rows = [dict(tool(i, t), score=1, tier=None) for i, t in enumerate(["Ant", "Egg", "Pea", "7up", "茶"])]
        frame = lambda title, desc, body, root, url: body
        pages = dict(
            d.directory(rows, b.short_title, b.T, frame, lambda *a, **k: "", b.SITE, {"pending": ("Pending", "待定")})
        )
        listing = pages["mcp/browse/"].split('class="buckets"')[1]
        self.assertEqual(re.findall(r'mcp/browse/(\w+)/"', listing), ["a", "e", "p", "digits", "other"])
        css = (ROOT / "mcp-score/static/dawn.css").read_text(encoding="utf8")
        self.assertNotIn(
            "#letters span", css
        )  # the two languages of a link are spans too: only a letter with no tools is struck through
