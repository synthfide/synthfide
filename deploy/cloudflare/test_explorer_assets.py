from pathlib import Path
import unittest
import re

import static


class ExplorerAssets(unittest.TestCase):
    def test_art_is_published_unchanged(self):
        published = static.files()
        expected = {"faces.webp", *(f"lead{i}.webp" for i in range(12)), *(f"b{i}.webp" for i in range(8))}
        self.assertEqual(expected, {p.split("/")[-1] for p in published if p.startswith("assets/art/")})
        css = published["assets/dawn.css"].decode()
        for page in ("index.html", "zh/index.html"):
            html = published[page].decode()
            block = html.split('<div id="getid"', 1)[1].split('<section id="how">', 1)[0]
            self.assertEqual(expected, set(re.findall(r'art/([\w.]+)', block + css)))
            initial = set(re.findall(r'url\((?:/assets/)?art/([\w.]+)\)', block + css))
            self.assertEqual({"lead3.webp", "b5.webp", "faces.webp"}, initial)
            size = sum(len(published["assets/art/" + name]) for name in initial)
            self.assertLessEqual(size + len(block.encode()) + len(css.encode()), 350_000)
        for name in expected:
            path = "assets/art/" + name
            self.assertEqual(published[path], (Path(static.REPO) / path).read_bytes())
