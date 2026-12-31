from pathlib import Path
import unittest
import re

import static


class ExplorerAssets(unittest.TestCase):
    def test_art_is_published_unchanged(self):
        published = static.files()
        expected = {
            "faces.webp",
            *(f"{k}{i}{size}.webp" for k, n in (("lead", 12), ("b", 8)) for i in range(n) for size in ("", "-sm")),
        }
        self.assertEqual(expected, {p.split("/")[-1] for p in published if p.startswith("assets/art/")})
        css = published["assets/dawn.css"].decode()
        for page in ("index.html", "zh/index.html"):
            html = published[page].decode()
            block = html.split('<div id="getid"', 1)[1].split('<section id="how">', 1)[0]
            self.assertEqual(expected, set(re.findall(r"art/([\w.-]+)", block + css)))
            initial = set(re.findall(r"url\((?:/assets/(?:gallery/[0-9a-f]{10}/)?)?art/([\w.-]+)\)", block + css))
            self.assertEqual({"lead3.webp", "b5.webp", "lead3-sm.webp", "b5-sm.webp", "faces.webp"}, initial)
            for suffix in ("", "-sm"):  # a computer loads one set, a phone the other
                first = ("faces.webp", f"lead3{suffix}.webp", f"b5{suffix}.webp")
                size = sum(len(published["assets/art/" + name]) for name in first)
                self.assertLessEqual(size + len(block.encode()) + len(css.encode()), 350_000)
        for name in expected:
            path = "assets/art/" + name
            self.assertEqual(published[path], (Path(static.REPO) / path).read_bytes())
