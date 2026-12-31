from html import unescape
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-score"))
import build
import check_first as guide
import daily
import site_search
import sitemap


class CheckFirst(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(TemporaryDirectory(dir=ROOT)))
        self.path = self.out / "cases.json"
        self.agent = site_search.agent_example(self.out, site_search.SNAPSHOT)

    def render(self, *rows):
        self.path.write_text(json.dumps({"cases": rows}), encoding="utf8")
        return guide.check_first_page(self.agent, self.path)

    def test_bilingual_search_and_copy(self):
        html = self.render()
        self.assertNotIn('id="cases"', html)
        self.assertIn(build.T(*guide.TITLE), html)
        self.assertEqual(html.count('class="card"'), 3)
        for tag in ("h1", "h2", "p"):
            for text in re.findall(f"<{tag}[^>]*>(.*?)</{tag}>", html.split("</form>")[-1], re.S):
                self.assertIn('lang="en"', text)
                self.assertIn('lang="zh-CN"', text)
        for lang, message in guide.MESSAGE.items():
            self.assertIn(f'data-set-lang="{lang}"', html)
            self.assertIn(f'id="use-prompt-{lang}" lang="{lang}">{message}</blockquote>', html)
            steps = unescape(html.split(f'id="use-prompt-{lang}-steps"')[1].split("</blockquote>")[0].split(">", 1)[1])
            self.assertEqual(steps, daily.STEPS[lang])
            for term in ("check_mcp", "check_agent", '"connect"', '"share_data"', '"pay"', "expected_payee", "network"):
                self.assertIn(term, steps)
        self.assertIn('data-copy-lang="use-prompt"', html)
        self.assertIn(site_search.search_box("../", build.T, agents=[self.agent]), html)
        self.assertIn('<div id="examples"><p class="qtry">', html)
        for file, root, lang in (("index.html", "./", 0), ("zh/index.html", "../", 1)):
            home = (ROOT / file).read_text("utf8")
            self.assertIn(site_search.search_box(root, lambda *pair: pair[lang], self.agent, home=True), home)
            for part in home.split("<footer"):
                # Exact routes miss an address with a query. / 精确路由不认带问号的网址。
                self.assertIn("check-first/" + ("#zh-CN" if lang else "") + '"', part)
                self.assertNotIn("check-first/?", part)
        self.assertIn('location.hash==="#zh-CN"', html)
        script = '<script data-part="search">' + site_search.SEARCH_JS
        self.assertIn(script, html)
        self.assertIn(script, (ROOT / "index.html").read_text("utf8"))

    def row(self):
        # Use the snapshot month for test markup only.
        month = json.loads(site_search.SNAPSHOT.read_text("utf8"))["generated_at"][:7]
        return dict(
            date=month,
            kind="who",
            source=dict(name="<script>", url="https://example.org/?a=1&b=2"),
            **{k: dict(en=k + "<script>", zh="测试<script>") for k in ("title", "what", "check")},
        )

    def test_cases_and_escaping(self):
        row = self.row()
        section = self.render(row).split('<section id="cases">')[1].split("</section>")[0]
        self.assertIn(row["date"], section)
        self.assertIn("动手前先看什么", section)
        self.assertEqual(section.count("&lt;script&gt;"), 7)
        self.assertIn("a=1&amp;b=2", section)
        self.assertNotIn("<script>", section)

    def test_invalid_cases_stop_generation(self):
        for key in self.row():
            row = self.row()
            del row[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.render(self.row(), row)
        for key in ("title", "what", "check"):
            for lang in ("en", "zh"):
                row = self.row()
                del row[key][lang]
                with self.assertRaises(ValueError):
                    self.render(row)
        for url in ("http://example.org", "https://", "https://bad host", "javascript:void(0)"):
            row = self.row()
            row["source"]["url"] = url
            with self.assertRaises(ValueError):
                self.render(row)
        for patch in (dict(kind="other"), dict(date=""), dict(source={"name": " ", "url": "https://example.org"})):
            with self.assertRaises(ValueError):
                self.render(self.row() | patch)

    def test_rebuild_and_sitemap(self):
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                "site/build.py",
                self.out,
                "--agents",
                site_search.SNAPSHOT,
                "--notion",
                "site/notion.json",
            ],
            cwd=ROOT,
            check=True,
        )
        for path in ("index.html", "zh/index.html", "check-first/index.html"):
            self.assertEqual((self.out / path).read_text("utf8"), (ROOT / path).read_text("utf8"))
        self.assertIn(build.SITE + "/check-first/", sitemap.pages(self.out))
        self.assertIn("check-first", (ROOT / "deploy/public-files.txt").read_text().splitlines())

    def test_local_links_in_small_build(self):
        import agent_build

        registry = self.out / "registry.json"
        registry.write_text(
            json.dumps(
                [{"server": {"name": name, "version": "1.0.0"}} for name, _ in site_search.EXAMPLES if " " not in name]
            )
        )
        build.main(str(registry), str(self.out / "missing.json"), str(self.out), False)
        signals = self.out / "signals.json"
        aid, name = self.agent
        signals.write_text(json.dumps({"test": {"url": f"https://{aid}/", "card": {"name": name}}}))
        # Only the paths matter here. The unsigned fixture has a single string field.
        with patch.object(agent_build.A, "jcs", lambda obj: json.dumps(obj, separators=(",", ":"))):
            agent_build.main(str(signals), str(self.out))
        html = (ROOT / "check-first/index.html").read_text("utf8")
        for href in re.findall(r'<a [^>]*href="([^"]+)"', html):
            url = urlsplit(urljoin(build.SITE + "/check-first/", href))
            if url.hostname != "synthfide.com":
                continue
            path = url.path.lstrip("/") + "index.html"
            if path == "mcp/archive/index.html":
                page = ROOT / "mcp-score/archive.html"
            else:
                page = (self.out if (self.out / path).is_file() else ROOT) / path
            self.assertTrue(page.is_file(), href)
            if url.fragment:
                self.assertIn(f'id="{url.fragment}"', page.read_text("utf8"), href)
