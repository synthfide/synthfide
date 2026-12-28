from pathlib import Path
import unittest

import static


class ExplorerAssets(unittest.TestCase):
    def test_art_is_published_unchanged(self):
        published = static.files()
        for name in ["mist.svg", *(f"c{i:02}.webp" for i in range(12))]:
            path = "assets/art/" + name
            self.assertEqual(published[path], (Path(static.REPO) / path).read_bytes())
