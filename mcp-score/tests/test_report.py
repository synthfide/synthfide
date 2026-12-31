"""MCP Ecosystem Transparency Report (report.py): every published number is computed, consistent and checkable."""

import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import build  # noqa: E402
import report as RP  # noqa: E402
import score as S  # noqa: E402

ALL_PASS = {c: "pass" for c in RP.CHECK_IDS}


def rec(name, score, kind="package", packages=(("npm", "x"),), **status):
    st = dict(ALL_PASS)
    st.update(status)
    return {
        "name": name,
        "title": name,
        "score": score,
        "passed": 9,
        "total": 9,
        "kind": kind,
        "status": st,
        "tier": S.tier(score),
        "packages": [{"type": t, "id": i} for t, i in packages],
    }


def sample():
    return [
        rec("a", 100),
        rec("b", 95, security="miss"),
        rec("c", 90, kind="remote", packages=(), security="miss", versions="na", license="na", version_match="na"),
        rec("d", 85, packages=(("npm", "d"), ("pypi", "d")), recent="partial:7", security="unknown"),
        rec(
            "e",
            62,
            kind="remote",
            packages=(),
            docs="miss",
            security="miss",
            versions="na",
            license="na",
            version_match="na",
        ),
        rec("f", 40, kind="other", packages=(), setup="miss", security="miss"),
        dict(rec("g", None), tier=None),  # page without a published score: counted as a page, not in any number
    ]


class Stats(unittest.TestCase):
    def test_counts_and_shares(self):
        d = RP.stats(sample(), 10, "2026-12-18")
        self.assertEqual((d["registry_servers"], d["pages"], d["scored"]), (10, 7, 6))
        self.assertEqual(d["coverage_of_registry"], 60.0)
        self.assertEqual(d["median"], 87.5)
        self.assertEqual(d["mean"], round((100 + 95 + 90 + 85 + 62 + 40) / 6, 1))
        self.assertEqual((d["full_marks"], d["full_marks_share"]), (1, 16.7))
        self.assertEqual(d["tiers"], {"diamond": 0, "platinum": 1, "gold": 2, "silver": 1, "bronze": 1, "starter": 1})
        self.assertEqual((d["gold_or_above"], d["gold_or_above_share"], d["silver_or_above_share"]), (3, 50.0, 66.7))
        self.assertEqual(d["histogram"], [0, 0, 0, 0, 1, 0, 1, 0, 1, 3])
        self.assertEqual(sum(d["histogram"]), d["scored"])
        self.assertEqual(sum(d["tiers"].values()), d["scored"])

    def test_checks_leave_out_na_and_pending(self):
        c = RP.stats(sample(), 10, "x")["checks"]
        self.assertEqual(
            c["security"],
            {"pass": 1, "partial": 0, "miss": 4, "na": 0, "pending": 1, "applies": 6, "checked": 5, "pass_rate": 20.0},
        )
        self.assertEqual((c["versions"]["na"], c["versions"]["checked"], c["versions"]["pass_rate"]), (2, 4, 100.0))
        self.assertEqual((c["recent"]["pass"], c["recent"]["partial"], c["recent"]["pass_rate"]), (5, 1, 83.3))
        for cid, x in c.items():  # every scored server is in exactly one bucket of every check
            self.assertEqual(x["pass"] + x["partial"] + x["miss"] + x["na"] + x["pending"], 6, cid)

    def test_kinds_packages_and_gaps(self):
        d = RP.stats(sample(), 10, "x")
        self.assertEqual({k: v["servers"] for k, v in d["kinds"].items()}, {"remote": 2, "package": 3, "other": 1})
        self.assertEqual(d["kinds"]["remote"]["full_marks"], 0)
        self.assertEqual(d["package_types"], {"npm": 3, "pypi": 1})
        self.assertEqual(d["top_gaps"][0], "security")

    def test_percent_rounding_is_half_up(self):
        self.assertEqual(RP.pct(1, 8), 12.5)
        self.assertEqual(RP.pct(1, 3), 33.3)
        self.assertEqual(RP.pct(2, 3), 66.7)
        self.assertEqual(RP.pct(1, 2000), 0.1)  # 0.05 rounds up, never to even
        self.assertEqual(RP.pct(5, 0), 0.0)

    def test_empty_build_does_not_break(self):
        d = RP.stats([], 0, "x")
        self.assertEqual((d["scored"], d["median"], d["mean"]), (0, None, None))


class Verify(unittest.TestCase):
    def test_index_recompute_matches_the_report(self):
        rs = sample()
        d = json.loads(json.dumps(RP.stats(rs, 10, "x")))  # as published
        idx = [[r["name"], r["title"], r["score"], r["passed"], r["total"]] for r in rs]
        self.assertEqual(RP.compare(d, RP.headline(idx)), [])

    def test_a_changed_number_is_reported(self):
        rs = sample()
        d = json.loads(json.dumps(RP.stats(rs, 10, "x")))
        d["median"] = 99
        d["tiers"]["gold"] += 1
        idx = [[r["name"], r["title"], r["score"], r["passed"], r["total"]] for r in rs]
        diffs = RP.compare(d, RP.headline(idx))
        self.assertEqual(len(diffs), 2, diffs)

    def test_servers_from_other_directories_are_left_out_like_in_the_report(self):
        rs = sample()
        d = json.loads(json.dumps(RP.stats(rs, 10, "x")))
        idx = [[r["name"], r["title"], r["score"], r["passed"], r["total"], True] for r in rs]
        idx += [["github.com/bob/thing%d" % i, "", 5, 1, 20, False] for i in range(3)]
        self.assertEqual(RP.compare(d, RP.headline(idx)), [])
        idx[-1][5] = True  # counted once it is in the Registry
        self.assertTrue(RP.compare(d, RP.headline(idx)))


class Page(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.data = RP.write_report(sample(), 10, self.d.name, build.page, "2026-12-18")
        with open(os.path.join(self.d.name, "mcp", "report", "index.html"), encoding="utf-8") as fh:
            self.html = fh.read()

    def tearDown(self):
        self.d.cleanup()

    def test_data_file_is_what_the_page_was_built_from(self):
        with open(os.path.join(self.d.name, "mcp", "report", "data.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), json.loads(json.dumps(self.data)))

    def test_bilingual_and_neutral(self):
        self.assertEqual(self.html.count('<span lang="en">'), self.html.count('<span lang="zh-CN">'))
        text = re.sub(r"<[^>]+>", " ", self.html)
        m = S.BANNED.search(text)
        self.assertIsNone(m, m and m.group(0))
        for s in ("not a security audit", "不是安全审计", "MCP Ecosystem", "MCP 生态", 'data-set-lang="zh-CN"'):
            self.assertIn(s, self.html)

    def test_every_number_shown_comes_from_the_data(self):
        """Each number in the visible text is one of the computed values (or a fixed rule: 12 checks, 80%, ...)."""
        d = self.data
        allowed = set()

        def add(v):
            if isinstance(v, dict):
                for x in v.values():
                    add(x)
            elif isinstance(v, list):
                for x in v:
                    add(x)
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                allowed.add(RP.f(v))
                if isinstance(v, float):
                    allowed.add(f"{v:.1f}")

        add({k: v for k, v in d.items() if k != "definitions"})
        fixed = {
            "12",
            "100",
            "80",
            "6",
            "30",
            "90",
            "60",
            "98",
            "97",
            "89",
            "79",
            "59",
            "0",
            "1.1",
            "2026",
            "12",
            "18",
            "v1.1",
            "9",
            "10",
            "19",
            "20",
            "29",
            "39",
            "40",
            "49",
            "50",
            "69",
            "70",
            "99",
            "7",
            "24",
            "30d",
            "01",
            "02",
            "03",
            "04",
            "05",
            "06",
        }
        body = self.html[self.html.index("<main") : self.html.index("</main>")]
        text = re.sub(r"<[^>]+>|https?://\S+|&[a-z]+;", " ", body)
        for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text):
            self.assertTrue(n in allowed or n in fixed, n)

    def test_share_text_fits_on_x_at_real_scale(self):
        big = json.loads(json.dumps(self.data))
        big.update(scored=999999, median=99.5, gold_or_above_share=99.9, full_marks=999999)
        big["checks"]["recent"]["pass_rate"] = 99.9
        for lang in ("en", "zh"):
            self.assertLessEqual(RP.x_length(RP.share_text(big, lang)), 280, lang)

    def test_share_text_fits_a_post_and_links_the_report(self):
        for lang in ("en", "zh"):
            t = RP.share_text(self.data, lang)
            self.assertIn(RP.URL, t)
            self.assertLessEqual(RP.x_length(t), 280, t)

    def test_copy_blocks_exist_in_both_languages(self):
        for base in ("report-agent", "report-share", "report-cite"):
            self.assertIn(f'data-copy-lang="{base}"', self.html)
            self.assertIn(f'id="{base}-en"', self.html)
            self.assertIn(f'id="{base}-zh-CN"', self.html)


if __name__ == "__main__":
    unittest.main()
