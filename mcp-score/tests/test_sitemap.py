"""Sitemap (sitemap.py): every public page listed once, at its canonical address; hidden pages left out."""

import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sitemap as SM  # noqa: E402

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def put(site, rel, head):
    p = os.path.join(site, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(f"<!DOCTYPE html><html><head>{head}</head><body></body></html>")


class Sitemap(unittest.TestCase):
    def site(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        put(d, "index.html", '<link rel="canonical" href="https://synthfide.com/">')
        put(d, "zh/index.html", '<link rel="canonical" href="https://synthfide.com/zh/">')
        put(
            d,
            "mcp/s/io.github.a/b/index.html",
            '<link rel="canonical" href="https://synthfide.com/mcp/s/io.github.a/b/">',
        )
        put(d, "mcp/s/x&y/index.html", '<link rel="canonical" href="https://synthfide.com/mcp/s/x&amp;y/">')
        put(d, "mcp/s/q'z/index.html", '<link rel="canonical" href="https://synthfide.com/mcp/s/q&#x27;z/">')
        put(d, "mcp/s/中文/index.html", "")
        put(d, "404.html", '<meta name="robots" content="noindex">')
        put(d, "hidden/index.html", '<meta name="robots" content="noindex, follow">')
        put(d, "old/index.html", '<link rel="canonical" href="https://synthfide.com/mcp/">')
        # 2026-12-24: a template of id.synthfide.com was listed, because its canonical address is on another host
        put(d, "copy/page.html", '<link rel="canonical" href="https://id.synthfide.com/explorer">')
        open(os.path.join(d, "llms.txt"), "w").write("x")
        return d

    def test_pages(self):
        self.assertEqual(
            SM.pages(self.site()),
            [
                "https://synthfide.com/",
                "https://synthfide.com/mcp/s/io.github.a/b/",
                "https://synthfide.com/mcp/s/q'z/",
                "https://synthfide.com/mcp/s/x&y/",
                "https://synthfide.com/mcp/s/中文/",
                "https://synthfide.com/zh/",
            ],
        )

    def test_files_parse_and_split(self):
        d = self.site()
        urls = [f"https://synthfide.com/p{i}/" for i in range(5)]
        old = SM.PER_FILE
        SM.PER_FILE = 2
        try:
            self.assertEqual(SM.write(d, urls, "2026-12-18"), 3)
        finally:
            SM.PER_FILE = old
        idx = ET.parse(os.path.join(d, "sitemap.xml")).getroot()
        locs = [e.text for e in idx.iter(NS + "loc")]
        self.assertEqual(locs, [f"https://synthfide.com/sitemap-{i}.xml" for i in (1, 2, 3)])
        got = []
        for i in (1, 2, 3):
            got += [e.text for e in ET.parse(os.path.join(d, f"sitemap-{i}.xml")).getroot().iter(NS + "loc")]
        self.assertEqual(got, urls)

    def test_escaped(self):
        d = self.site()
        SM.write(d, SM.pages(d))
        locs = [e.text for e in ET.parse(os.path.join(d, "sitemap-1.xml")).getroot().iter(NS + "loc")]
        self.assertIn("https://synthfide.com/mcp/s/x&y/", locs)
        self.assertIn("https://synthfide.com/mcp/s/%E4%B8%AD%E6%96%87/", locs)
        self.assertTrue(all(u.isascii() for u in locs))

    def test_robots_points_here(self):
        robots = open(os.path.join(HERE, "..", "..", "robots.txt")).read()
        self.assertIn("Sitemap: https://synthfide.com/sitemap.xml", robots)


if __name__ == "__main__":
    unittest.main()
