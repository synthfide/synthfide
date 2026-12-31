import contextlib
import io
import json
import pathlib
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

import visits as V

NOW = datetime(2026, 12, 28, 9, tzinfo=timezone.utc)
SCHEMA = (pathlib.Path(V.__file__).resolve().parents[1] / "mcp-server/worker/schema.sql").read_text(encoding="utf-8")


def answer(**kinds):
    none = {k: [] for k in ("total", *V.KINDS)}
    return lambda req, timeout: io.BytesIO(json.dumps({"data": {"viewer": {"accounts": [none | kinds]}}}).encode())


def group(count, visits, **dim):
    return {"count": count, "sum": {"visits": visits}, "dimensions": dim}


REST = {k: [group(5, 3, **{V.KINDS[k]: ""})] for k in ("country", "device", "browser", "sys")}
EMPTY = [("2026-12-26", k, "none", 5, 3) for k in REST]


class Visits(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.query = lambda sql, *params: [dict(r) for r in self.db.execute(sql, params)]

    def test_a_day_is_read_as_totals_of_each_kind_by_itself(self):
        rows = V.read(
            "2026-12-26",
            "t",
            "a",
            answer(
                total=[group(5, 3)],
                **REST,
                page=[group(4, 2, requestPath="/mcp/")],
                **{"from": [group(5, 3, refererHost="")]},
            ),
        )
        self.assertEqual(
            rows,
            [
                ("2026-12-26", "all", "", 5, 3),
                ("2026-12-26", "page", "/mcp", 4, 2),
                ("2026-12-26", "page", "other", 1, 1),
                ("2026-12-26", "from", "none", 5, 3),
                *EMPTY,
            ],
        )
        self.assertEqual(V.read("2026-12-26", "t", "a", answer()), [("2026-12-26", "all", "", 0, 0)])

    def test_an_error_is_never_saved_as_a_day_without_visits(self):
        bad = lambda req, timeout: io.BytesIO(json.dumps({"data": None, "errors": [{"message": "no"}]}).encode())
        with self.assertRaises(RuntimeError):
            V.read("2026-12-26", "t", "a", bad)

    def test_only_names_on_the_lists_are_saved(self):
        for path, name in {
            "/": "/",
            "/mcp/": "/mcp",
            "/mcp/index.html": "/mcp",
            "/mcp/s/io.github.ann/x/": "/mcp/s/*",
            "/agents/a/abc": "/agents/a/*",
            "/invite/ann-123": "other",
            "/mcp/ann@example.com": "other",
            "": "/",
        }.items():
            self.assertEqual(V.page_of(path), name, path)
        for host, name in {
            "": "none",
            "synthfide.com": "own",
            "id.synthfide.com": "own",
            "www.google.com.hk": "google",
            "google.co.uk": "google",
            "gemini.google.com": "gemini.google.com",
            "github.com": "github.com",
            "ann.github.io": "other",
            "ann.example.com": "other",
            "google.ann.com": "other",
            "notgithub.com": "other",
            "m.baidu.com": "baidu",
            "t.co": "t.co",
            "about.co": "other",
        }.items():
            self.assertEqual(V.site_of(host), name, host)
        self.assertEqual(
            [V.name_of("browser", x) for x in ("Chrome", "", "ann@example.com")], ["Chrome", "none", "other"]
        )

    def test_pages_of_one_name_add_up_and_what_was_not_read_counts_as_other(self):
        pages = [group(2, 1, requestPath=f"/mcp/s/{i}") for i in range(V.LINES)]
        rows = V.read(
            "2026-12-26",
            "t",
            "a",
            answer(
                total=[group(10_050, 5_020)],
                **{k: [group(10_050, 5_020, **{V.KINDS[k]: ""})] for k in V.KINDS if k != "page"},
                page=pages,
            ),
        )
        self.assertEqual(
            rows[1:3], [("2026-12-26", "page", "/mcp/s/*", 10_000, 5_000), ("2026-12-26", "page", "other", 50, 20)]
        )

    def test_a_day_whose_parts_do_not_add_up_is_not_saved(self):
        whole = {k: [group(1000, 500, **{f: ""})] for k, f in V.KINDS.items()}
        for page, good in ((960, True), (1040, True), (900, False), (1100, False)):
            get = lambda: V.read(
                "2026-12-26",
                "t",
                "a",
                answer(total=[group(1000, 500)], **{**whole, "page": [group(page, 500, requestPath="/mcp")]}),
            )
            if good:
                self.assertEqual(sum(r[3] for r in get() if r[1] == "page"), max(page, 1000))
            else:
                with self.assertRaises(ValueError):
                    get()

    def test_missing_days_are_filled_in_once_and_never_deleted(self):
        asked = []

        def get(day):
            asked.append(day)
            return [(day, "all", "", 2, 1), (day, "page", "/mcp", 2, 1)]

        self.db.execute("INSERT INTO visit_days VALUES ('2020-01-01', 'all', '', 9, 9)")
        self.assertEqual(V.run(self.query, get, NOW), (12, 0))
        self.assertEqual(asked[:4], ["2026-12-26", "2026-12-25", "2026-12-24", "2026-12-15"])
        self.assertEqual(len(asked), len(set(asked)))
        self.assertEqual(V.run(self.query, get, NOW), (0, 0))
        self.assertEqual(V.run(self.query, get, NOW + timedelta(days=1)), (1, 0))
        self.assertEqual(asked[-1], "2026-12-27")
        self.assertEqual(
            self.query("SELECT what, views FROM visit_days WHERE day = '2026-12-26' AND kind = 'page'"),
            [{"what": "/mcp", "views": 2}],
        )
        self.assertEqual(self.query("SELECT views FROM visit_days WHERE day = '2020-01-01'"), [{"views": 9}])

    def test_a_day_that_fails_is_passed_over_and_tried_again(self):
        bad = {"2026-12-25", "2026-12-15"}

        def get(day):
            if day in bad:
                raise RuntimeError("secret words")
            return [(day, "all", "", 1, 1)]

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(V.run(self.query, get, NOW), (10, 2))
            self.assertEqual(
                V.run(self.query, get, NOW + timedelta(days=100)), (100, 2)
            )  # still asked for, however late
        self.assertNotIn("secret", out.getvalue())
        bad.clear()
        self.assertEqual(V.run(self.query, get, NOW + timedelta(days=101)), (3, 0))

    def test_a_day_that_fails_once_is_saved_on_the_same_run(self):
        tried = []

        def get(day):
            tried.append(day)
            if tried.count(day) == 1:
                raise RuntimeError("busy")
            return [(day, "all", "", 1, 1)]

        self.assertEqual(V.run(self.query, get, NOW), (12, 0))
