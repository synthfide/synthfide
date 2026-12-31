"""Usage reports: the publication rules, the signed ledger, the site and the rule that reports never change a score."""

import gzip, json, os, re, sys, tempfile, unittest
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from html import escape

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import outcomes as O  # noqa: E402
import history as H  # noqa: E402

DAY = "2026-12-17"


def rows(
    subject="server:io.github.a/b",
    n=12,
    days=4,
    outcome="worked",
    asns=None,
    problem=None,
    stage=None,
    start=0,
    prefix="s",
):
    """n reports from n networks, spread over `days` days ending on DAY."""
    end = date.fromisoformat(DAY)
    return [
        {
            "subject": subject,
            "source": f"{prefix}{start + i}",
            "asn": (asns or (lambda i: 1000 + i))(i),
            "outcome": outcome,
            "stage": stage,
            "problem": problem,
            "created": f"{(end - timedelta(days=i % days)).isoformat()}T10:{i % 60:02d}:00.000Z",
        }
        for i in range(n)
    ]


def S(rows, day=DAY, judged=None):
    return O.summarize(rows, day, judged)


class Rules(unittest.TestCase):
    def test_nothing_is_published_below_the_bar(self):
        out, why, _ = S(rows(n=O.MIN_SOURCES - 1))
        self.assertEqual(out, {})
        self.assertEqual(why, {"server:io.github.a/b": "not_enough_reports"})
        self.assertEqual(S(rows(n=20, days=O.MIN_DAYS - 1))[0], {})  # enough networks, too few days

    def test_below_30_networks_only_how_many_and_which_problems(self):
        out, _, _ = S(rows(n=12) + rows(n=5, outcome="failed", problem="timeout", stage="call", start=100))
        s = out["server:io.github.a/b"]
        self.assertEqual(s["sources_at_least"], 15)
        self.assertEqual(s["problems"], ["timeout"])
        self.assertFalse({"shares", "mostly", "worked", "partly", "failed", "sources"} & set(s))
        self.assertEqual(s["evidence"], "L1")
        out, _, _ = S(rows(n=27, days=10) + rows(n=6, outcome="failed", start=100, days=3))
        self.assertEqual(out["server:io.github.a/b"]["shares"], {"worked": 0.8, "did_not_work": 0.2})
        self.assertEqual(out["server:io.github.a/b"]["mostly"], "worked")

    def test_no_summary_can_be_read_back_to_fewer_than_k_reports(self):
        # with shares per outcome in steps of 5%, (30, 1, 1) could be read back exactly.
        # Every split of 30 to 80 networks into worked / did not work: for each published summary, each side is
        # either K or more in every split that gives it, or at least two counts are possible.
        seen = defaultdict(set)
        for n in range(30, 81):
            for nw in range(0, n + 1):
                for failed in (0, nw):
                    rs = (
                        rows(n=n - nw, days=10)
                        + rows(n=nw - failed, outcome="partly", start=1000, days=10)
                        + rows(n=failed, outcome="failed", start=2000, days=10)
                    )
                    out = S(rs)[0].get("server:io.github.a/b")
                    if out:
                        seen[json.dumps(out, sort_keys=True)].add((n - nw, nw))
        self.assertTrue(seen)
        for summary, splits in seen.items():
            for side in (0, 1):
                values = {x[side] for x in splits}
                self.assertTrue(min(values) >= O.K or len(values) >= 2, (summary, sorted(values)))
                if "shares" in summary:
                    self.assertGreaterEqual(min(values), O.K, summary)

    def test_shares_add_up_to_100_and_counts_are_steps(self):
        for n in range(30, 60):
            s = S(rows(n=n - 10, days=10) + rows(n=10, outcome="failed", start=500, days=10))[0]["server:io.github.a/b"]
            self.assertEqual(s["sources_at_least"] % O.STEP, 0)
            self.assertAlmostEqual(sum(s["shares"].values()), 1.0)

    def test_a_problem_is_named_only_from_k_sources(self):
        self.assertEqual(
            S(rows(n=12) + rows(n=O.K - 1, outcome="failed", problem="auth_error", start=100))[0][
                "server:io.github.a/b"
            ]["problems"],
            [],
        )

    def test_one_network_is_one_source_and_its_first_report_counts(self):
        many = rows(n=31, days=10)
        flood = [
            dict(r, outcome="failed", created=r["created"].replace("T10", "T11")) for r in many
        ]  # same networks again, later
        s = S(many + flood)[0]["server:io.github.a/b"]
        self.assertEqual(s["mostly"], "worked")
        self.assertNotIn("shares", s)  # nothing did not work: no share is shown

    def test_safety_reports_never_count_in_public(self):
        out, _, _ = S(rows(n=12) + rows(n=50, outcome="failed", problem="unexpected_action", start=100, days=10))
        self.assertEqual(out["server:io.github.a/b"]["sources_at_least"], 10)
        self.assertNotIn("unexpected_action", json.dumps(out))
        self.assertEqual(S(rows(n=50, outcome="failed", problem="unexpected_action"))[0], {})

    def test_a_burst_day_is_held_and_stays_held(self):
        # 1, 1, 10, 10 a day. The third day is held; the fourth must not bring it back.
        end = date.fromisoformat(DAY)
        mk = lambda k, n, s0: [
            dict(r, created=f"{(end - timedelta(days=3 - k)).isoformat()}T10:00:00.000Z")
            for r in rows(n=n, start=s0, outcome="failed" if k == 2 else "worked")
        ]  # noqa: E731
        days = [mk(0, 1, 0), mk(1, 1, 10), mk(2, 10, 20), mk(3, 10, 40)]
        judged = {}
        for k in range(4):  # one run a day, each keeping what the earlier runs judged
            d = (end - timedelta(days=3 - k)).isoformat()
            out, _, new = S(sum(days[: k + 1], []), d, judged)
            self.assertEqual(set(new), {("server:io.github.a/b", d)})  # only the new day is judged
            judged.update(new)
        self.assertEqual(
            [judged["server:io.github.a/b", (end - timedelta(days=3 - k)).isoformat()] for k in range(4)],
            [False, False, True, False],
        )
        self.assertEqual(out["server:io.github.a/b"]["sources_at_least"], 10)  # 1 + 1 + 10: the held day stays out

    def test_a_judged_day_keeps_its_decision_as_the_window_moves(self):
        # 9, 10, 1, 1 a day, then nothing. When the first day leaves the window, the second
        # (judged normal) must stay normal, so 12 networks on 3 days are still published.
        first = date.fromisoformat(DAY) - timedelta(days=29)
        rs, i = [], 0
        for k, n in enumerate([9, 10, 1, 1]):
            for _ in range(n):
                rs.append(
                    {
                        "subject": "server:io.github.a/b",
                        "source": f"s{i}",
                        "asn": 1000 + i,
                        "outcome": "worked",
                        "stage": None,
                        "problem": None,
                        "created": f"{(first + timedelta(days=k)).isoformat()}T10:00:00.000Z",
                    }
                )
                i += 1
        judged = {}
        for k in range(32):  # a run every day for 32 days
            day = (first + timedelta(days=k)).isoformat()
            out, _, new = S([r for r in rs if r["created"][:10] <= day], day, judged)
            judged.update(new)
            if k == 29:
                self.assertEqual(out["server:io.github.a/b"]["sources_at_least"], 20)
            if k == 30:  # the 9 have left the window
                self.assertEqual(out["server:io.github.a/b"]["sources_at_least"], 10)
        self.assertFalse(any(judged.values()))

    def test_a_steadily_used_subject_is_not_held(self):
        judged = {}
        end = date.fromisoformat(DAY)
        all_rows = rows(n=300, days=20)  # 15 a day for 20 days, a run every day
        for k in range(19, -1, -1):
            d = (end - timedelta(days=k)).isoformat()
            out, _, new = S([r for r in all_rows if r["created"][:10] <= d], d, judged)
            judged.update(new)
        self.assertEqual(
            out["server:io.github.a/b"]["sources_at_least"], 285
        )  # only the first day (no earlier day) is held
        self.assertEqual(sum(judged.values()), 1)

    def test_one_network_operator_cannot_carry_a_subject(self):
        out, why, _ = S(rows(n=20, asns=lambda i: 64500 if i < 10 else 1000 + i))  # exactly half
        self.assertEqual(out, {})
        self.assertEqual(why["server:io.github.a/b"], "review")
        out, _, _ = S(rows(n=20, asns=lambda i: None))  # unknown operators are not one operator
        self.assertIn("server:io.github.a/b", out)

    def test_reports_outside_the_window_or_malformed_are_ignored(self):
        old = [dict(r, created="2026-10-01T00:00:00.000Z") for r in rows(n=40, start=500)]
        junk = [dict(r, outcome="great") for r in rows(n=40, start=900)]
        self.assertEqual(S(rows(n=12) + old + junk)[0]["server:io.github.a/b"]["sources_at_least"], 10)


class Ledger(unittest.TestCase):
    def test_daily_append_is_chained_verified_and_holds_only_published_summaries(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        small = rows(subject="server:io.github.small/one", n=3, prefix="x")
        O.update(d, rows(n=12) + small, DAY)
        self.assertEqual(H.verify(d), [])
        with gzip.open(os.path.join(d, "snapshots", f"{DAY}.json.gz")) as f:
            snap = json.loads(f.read())
        self.assertEqual(list(snap["servers"]), ["server:io.github.a/b"])
        self.assertNotIn(
            "small", open(os.path.join(d, "events.jsonl")).read()
        )  # a small sample never reaches the ledger
        self.assertEqual(O.update(d, [], DAY)[0], {"date": DAY, "skipped": True})
        O.update(d, [], "2026-12-18")
        self.assertEqual(H.verify(d), [])
        ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
        self.assertEqual([e["event"] for e in ev], ["published", "not_published"])
        self.assertEqual(O.latest(d), {})
        with open(os.path.join(d, "manifest.jsonl"), "a") as f:  # a tampered ledger is never published
            f.write("{}\n")
        self.assertEqual(O.latest(d), {})  # the site still builds, without usage
        self.assertNotIn("source", open(os.path.join(d, "events.jsonl")).read())

    def test_run_pages_through_d1_records_judged_days_and_deletes_nothing(self):
        test = self

        class FakeD1:
            def __init__(s, data):
                s.data, s.sql, s.judged = sorted(data, key=lambda r: (r["created"], r["ticket_id"])), [], {}

            def query(s, sql, *p):
                s.sql.append((sql, p))
                if sql.startswith("SELECT ticket_id"):
                    start, stop, after_c, after_t = p
                    page = [
                        r
                        for r in s.data
                        if start <= r["created"] < stop and (r["created"], r["ticket_id"]) > (after_c, after_t)
                    ]
                    return page[: int(re.search(r"LIMIT (\d+)", sql).group(1))]
                if sql.startswith("SELECT subject, day, held FROM judged"):
                    start, after_d, after_s = p
                    page = sorted(
                        ((b, a), h) for (a, b), h in s.judged.items() if b >= start and (b, a) > (after_d, after_s)
                    )
                    return [{"subject": a, "day": b, "held": h} for (b, a), h in page][
                        : int(re.search(r"LIMIT (\d+)", sql).group(1))
                    ]
                if sql.startswith("INSERT OR IGNORE INTO judged"):
                    test.assertLessEqual(len(p), 100)
                    for j in range(0, len(p), 3):
                        s.judged.setdefault((p[j], p[j + 1]), p[j + 2])
                return []

        data = [dict(r, ticket_id=f"t{i:04d}") for i, r in enumerate(rows(n=12) + rows(n=12, start=100))]
        data += [
            dict(r, ticket_id=f"u{i:04d}", subject=f"server:io.github.s{i}/x") for i, r in enumerate(rows(n=40, days=1))
        ]  # 40 more subjects
        db, out = FakeD1(data), []

        class W:
            write = staticmethod(out.append)

        old, O.PAGE = O.PAGE, 5
        try:
            d = self.enterContext(tempfile.TemporaryDirectory())
            line = O.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=W)
            judged_after_one = dict(db.judged)
            inserts = sum(1 for q, _ in db.sql if q.startswith("INSERT OR IGNORE"))
            O.run(
                db,
                self.enterContext(tempfile.TemporaryDirectory()),
                now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc),
                out=W,
            )  # a rerun judges nothing again
        finally:
            O.PAGE = old
        self.assertEqual(line["date"], DAY)
        self.assertEqual(O.latest(d)["server:io.github.a/b"]["sources_at_least"], 20)  # all rows read over many pages
        self.assertGreater(sum(1 for q, _ in db.sql if q.startswith("SELECT ticket_id")), 4)
        self.assertEqual(len(judged_after_one), 4 + 40)
        self.assertEqual(inserts, 2)  # 44 days judged, 30 a statement
        self.assertEqual(db.judged, judged_after_one)
        self.assertEqual(sum(1 for q, _ in db.sql if q.startswith("INSERT OR IGNORE")), 2)
        self.assertFalse([q for q, _ in db.sql if q.startswith("DELETE")])
        self.assertGreater(
            sum(1 for q, _ in db.sql if q.startswith("SELECT subject, day, held")), 8
        )  # judged read in pages too
        log = "".join(out)
        self.assertNotIn("io.github", log)
        self.assertNotIn("safety", log.lower())
        self.assertFalse(re.search(r"\d", log.replace(DAY, "")), log)  # the public log carries no counts at all

    def test_a_ledger_under_other_rules_is_not_shown(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        O.update(d, rows(n=12), DAY)
        self.assertTrue(O.latest(d))
        old, O.RULES = O.RULES, "outcomes-9"
        try:
            self.assertEqual(O.latest(d), {})
        finally:
            O.RULES = old

    def test_experience_stays_out_of_public_input_and_expires_with_its_ticket(self):
        import sqlite3

        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        with open(
            os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql"), encoding="utf-8"
        ) as f:
            con.executescript(f.read())
        con.execute("""INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created, experience_source, instead_of, used_with)
            VALUES ('t', 'server:com.demo/new', 'subject-hash', 'worked', 'L1', '2026-11-17T23:59:59Z',
                    'private-hash', 'com.demo/old', '["com.demo/other"]')""")
        con.execute("UPDATE outcomes SET decision = 'switched'")
        con.execute("""INSERT INTO decisions (ticket_id, subject, created, experience_source, decision)
            VALUES ('d', 'server:com.demo/new', '2026-11-17T23:59:59Z', 'private-hash', 'abandoned')""")

        class DB:
            @staticmethod
            def query(sql, *args):
                return [dict(r) for r in con.execute(sql, args)]

        (row,) = O.read(DB, "2026-11-17", "2026-11-18")
        self.assertEqual(row["source"], "subject-hash")
        self.assertTrue({"experience_source", "instead_of", "used_with", "decision"}.isdisjoint(row))
        O.prune(DB, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc))
        self.assertEqual(DB.query("SELECT * FROM outcomes"), [])
        self.assertEqual(DB.query("SELECT * FROM decisions"), [])
        con.close()

    def test_prune_deletes_only_what_left_the_window(self):
        class FakeD1:
            sql = []

            def query(s, sql, *p):
                s.sql.append((sql, p))
                return []

        db = FakeD1()
        O.prune(db, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc))
        self.assertEqual(
            db.sql,
            [
                (f"DELETE FROM {t} WHERE {c} < ?1", ("2026-11-18",))
                for t, c in (("outcomes", "created"), ("judged", "day"), ("decisions", "created"))
            ],
        )

    def test_a_failed_d1_answer_is_never_read_as_no_reports(self):
        class R:
            def __init__(s, body):
                s.body = body

            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def read(s):
                return json.dumps(s.body).encode()

        answers = iter(
            [
                {"success": True, "result": [{"uuid": "u", "name": "synthfide-outcomes"}]},
                {"success": True, "result": [{"success": False}]},
            ]
        )
        db = O.D1("t", "a", opener=lambda req, timeout: R(next(answers)))
        with self.assertRaises(RuntimeError):
            db.query("SELECT 1")


class NeverAScore(unittest.TestCase):
    """Reports sit beside the score. Whatever they say, the score, tier, checks and every other field are the same."""

    def test_site_build_gives_the_same_score_with_any_reports(self):
        import build as B
        from test_score import entry, gh, npm_sig, NPM

        reg = [entry(packages=NPM), entry(name="io.github.bob/thin", repo="https://github.com/bob/thin", packages=NPM)]
        sig = {
            "io.github.alice/tool": {"packages": [npm_sig()], "github": gh()},
            "io.github.bob/thin": {
                "packages": [npm_sig(exists=False)],
                "github": gh(owner="bob", repo="thin", readme=None, license_file=None),
            },
        }
        names = list(sig)
        builds = []
        for usage in (
            {},
            {
                f"server:{n}": {
                    "sources_at_least": 995,
                    "mostly": "worked",
                    "shares": {"worked": 0.9, "did_not_work": 0.1},
                    "problems": [],
                    "window": [DAY, DAY],
                    "rules": O.RULES,
                }
                for n in names
            },
            {
                f"server:{n}": {
                    "sources_at_least": 995,
                    "mostly": "did_not_work",
                    "shares": {"worked": 0.1, "did_not_work": 0.9},
                    "problems": ["timeout"],
                    "window": [DAY, DAY],
                    "rules": O.RULES,
                }
                for n in names
            },
        ):
            with tempfile.TemporaryDirectory() as d:
                rp, sp = os.path.join(d, "r.json"), os.path.join(d, "s.json")
                with open(rp, "w") as f:
                    json.dump(reg, f)
                with open(sp, "w") as f:
                    json.dump(sig, f)
                hdir = os.path.join(d, "ledger")
                if usage:  # a real ledger, written the way the daily run writes it
                    os.makedirs(os.path.join(hdir, "snapshots"))
                    H.commit(hdir, DAY, O.RULES, usage, [], None)
                B.main(rp, sp, d, True, outcomes_dir=hdir)
                res = {}
                for n in names:
                    with open(os.path.join(d, "mcp", "api", n + ".json"), encoding="utf-8") as f:
                        r = json.load(f)
                    self.assertEqual(r.pop("usage_30d"), usage.get("server:" + n))
                    with open(os.path.join(d, "mcp", "badge", n + ".svg"), encoding="utf-8") as f:
                        r["badge"] = f.read()
                    res[n] = r
                builds.append(res)
        self.assertIsNotNone(builds[0]["io.github.alice/tool"]["score"])
        self.assertEqual(builds[0], builds[1])
        self.assertEqual(builds[0], builds[2])

    def test_no_scoring_code_reads_reports(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        for f in ("mcp-score/score.py", "agents/agent_score.py", "mcp-score/card.py"):
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                self.assertNotRegex(fh.read(), r"usage_30d|outcomes?\b(?!_)", f)


class Copy(unittest.TestCase):
    def test_card_is_bilingual_and_escapes(self):
        T = lambda en, zh: f'<span lang="en">{en}</span><span lang="zh">{zh}</span>'  # noqa: E731
        empty = O.card_html(None, T, escape)
        # people read the page; tool names stay in the tool descriptions agents read
        self.assertNotIn("report_outcome", empty)
        self.assertIn("暂无足够样本", empty)
        full = O.card_html(
            {
                "sources_at_least": 30,
                "mostly": "worked",
                "shares": {"worked": 0.8, "did_not_work": 0.2},
                "problems": ["<b>"],
                "window": ["2026-11-18", DAY],
            },
            T,
            escape,
        )
        self.assertIn("80%", full)
        self.assertIn(
            "多数回报：可用",
            O.card_html({"sources_at_least": 30, "mostly": "worked", "problems": [], "window": [DAY, DAY]}, T, escape),
        )
        self.assertNotIn("<b>:", full)
        self.assertIn("&lt;b&gt;", full)
        self.assertIn("永远不计入分数", full)
        few = O.card_html({"sources_at_least": 10, "problems": [], "window": ["2026-11-18", DAY]}, T, escape)
        self.assertIn("满 30 个网络后展示结果", few)


if __name__ == "__main__":
    unittest.main()


class UsagePrune(unittest.TestCase):
    """The second clean-up of the private usage page's network hashes, on the real schema."""

    def test_clears_records_older_than_9_days_in_one_statement_and_says_how_many(self):
        import sqlite3
        from datetime import datetime, timezone

        con = sqlite3.connect(":memory:")
        con.executescript(
            open(
                os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql"),
                encoding="utf-8",
            ).read()
        )
        con.executemany(
            "INSERT INTO usage_nets VALUES (?, 'k', ?)", [("2031-03-01", "a"), ("2031-03-02", "b"), ("2031-03-03", "c")]
        )

        class DB:
            def query(s, sql, *p):
                cur = con.execute(sql, p)
                cols = [c[0] for c in cur.description or []]
                return [dict(zip(cols, r)) for r in cur.fetchall()]

        con.execute("INSERT INTO usage_nets VALUES ('2031-03-02', 'k', 'a')")  # a came back the day after
        now = datetime(2031, 3, 11, 6, tzinfo=timezone.utc)  # 9 days before: 03-02, kept; older ones cleared
        self.assertEqual(O.usage_prune(DB(), now), (1, True))
        self.assertEqual(
            con.execute("SELECT day FROM usage_nets ORDER BY day").fetchall(),
            [("2031-03-02",), ("2031-03-02",), ("2031-03-03",)],
        )
        # the summaries were kept first, so clearing loses no day's numbers
        self.assertEqual(
            con.execute("SELECT day, networks, back FROM usage_days ORDER BY day").fetchall(),
            [("2031-03-01", 1, 1), ("2031-03-02", 2, 0), ("2031-03-03", 1, 0)],
        )
        self.assertEqual(O.usage_prune(DB(), now), (0, True))

    def test_call_records_expire_after_thirty_days_to_the_second(self):
        import sqlite3

        con = sqlite3.connect(":memory:")
        root = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server")
        with open(os.path.join(root, "worker", "schema.sql"), encoding="utf-8") as f:
            schema = f.read()
        con.executescript(schema)
        con.executescript(schema)
        self.assertEqual(con.execute("SELECT count(*) FROM usage_event_start").fetchone(), (1,))
        columns = [row[1] for row in con.execute("PRAGMA table_info(usage_events)")]
        self.assertEqual(columns, ["ts", "client", "tool", "outcome", "subject", "via", "m"])

        now = datetime(2031, 3, 11, 6, 35, 12, tzinfo=timezone.utc)
        cut = int(now.timestamp()) - 30 * 86400
        con.executemany(
            "INSERT INTO usage_events(ts,client,tool,outcome) VALUES (?,'script','http_check','ok')",
            [(cut - 1,), (cut,), (cut + 1,)],
        )
        con.execute("INSERT INTO usage VALUES ('2031-02-01','script','http_check','ok',3)")
        con.execute("""INSERT INTO usage_marks(event,daily,back_day,weekly,channel)
                       SELECT rowid,1,NULL,0,0 FROM usage_events""")
        con.executemany(
            "INSERT INTO usage_denied(slot,ts,tool) VALUES (?,?,'http_feedback')",
            [(1, cut - 1), (2, cut), (3, cut + 1)],
        )
        marks = [row[1] for row in con.execute("PRAGMA table_info(usage_marks)")]
        self.assertEqual(marks, ["event", "daily", "back_day", "weekly", "channel"])
        denied = [row[1] for row in con.execute("PRAGMA table_info(usage_denied)")]
        self.assertEqual(denied, ["slot", "ts", "tool"])
        for column in marks + denied:
            self.assertNotIn(column, {"hash", "kid", "ip", "asn", "ticket_id", "source", "query"})

        class DB:
            def query(self, sql, *params):
                return con.execute(sql, params).fetchall()

        self.assertEqual(O.usage_prune(DB(), now), (0, True))
        self.assertEqual(con.execute("SELECT ts FROM usage_events ORDER BY ts").fetchall(), [(cut,), (cut + 1,)])
        self.assertEqual(con.execute("SELECT sum(n) FROM usage").fetchone(), (3,))
        self.assertEqual(con.execute("SELECT count(*) FROM usage_marks").fetchone(), (2,))
        self.assertEqual(con.execute("SELECT ts FROM usage_denied ORDER BY ts").fetchall(), [(cut,), (cut + 1,)])
        self.assertEqual(
            con.execute("""SELECT count(*) FROM usage_marks m
                         LEFT JOIN usage_events e ON e.rowid=m.event WHERE e.rowid IS NULL""").fetchone(),
            (0,),
        )
        self.assertEqual(O.usage_prune(DB(), now), (0, True))
        self.assertEqual(con.execute("SELECT count(*) FROM usage_events").fetchone(), (2,))

        with open(os.path.join(root, "src", "usage.ts"), encoding="utf-8") as f:
            ts = f.read()
        statement = re.search(r'export const EVENT_PRUNE = "([^"]+)"', ts)
        self.assertIsNotNone(statement)
        self.assertEqual(statement.group(1), O.EVENT_PRUNE)
        self.assertIn("Math.floor(now / 1000) - DAYS * 86400", ts)
        self.assertRegex(ts, r"export const DAYS = 30;")
        self.assertEqual(O.WINDOW, 30)

    def test_the_summary_is_the_endpoints_own(self):
        ts = open(
            os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "src", "usage.ts"), encoding="utf-8"
        ).read()
        norm = lambda x: " ".join(x.replace("${NEXT7}", O._NEXT7).split())  # noqa: E731
        start = ts.index("export const ROLLUP = `") + len("export const ROLLUP = `")
        self.assertEqual(
            norm(ts[start : ts.index("`;", start)]),
            norm(O.USAGE_ROLLUP.replace("({" + "_NEXT7})", "(" + O._NEXT7 + ")")),
        )


class ChanPrune(unittest.TestCase):
    """The second clean-up of channel records (chan_nets): last week kept while all its days are there, hashes gone."""

    def db(self):
        import sqlite3

        con = sqlite3.connect(":memory:")
        con.executescript(
            open(
                os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql"),
                encoding="utf-8",
            ).read()
        )

        class DB:
            fail = None

            def query(s, sql, *p):
                if s.fail and s.fail in sql:
                    raise RuntimeError("down")
                cur = con.execute(sql, p)
                cols = [c[0] for c in cur.description or []]
                return [dict(zip(cols, r)) for r in cur.fetchall()]

        return con, DB()

    def test_keeps_last_week_each_network_once_then_clears_old_days(self):
        from datetime import datetime, timezone

        con, db = self.db()
        con.execute("INSERT INTO chan_start VALUES (1, '2031-02-01')")
        con.executemany(
            "INSERT INTO chan_nets VALUES (?, ?, 'prompt', 'k', ?)",
            [
                ("2031-03-03", "badge", "a"),
                ("2031-03-09", "badge", "a"),
                ("2031-03-05", "share", "a"),
                ("2031-03-04", "badge", "b"),
            ],
        )
        O.usage_prune(
            db, datetime(2031, 3, 10, 6, tzinfo=timezone.utc)
        )  # Monday: last week is kept, nothing old enough to clear
        self.assertEqual(
            con.execute("SELECT via, m, networks FROM chan_weeks WHERE week = '2031-03-03' ORDER BY via").fetchall(),
            [("*", "*", 2), ("badge", "prompt", 2), ("share", "prompt", 1)],
        )
        self.assertEqual(con.execute("SELECT count(*) FROM chan_nets").fetchone(), (4,))
        O.usage_prune(db, datetime(2031, 3, 13, 6, tzinfo=timezone.utc))  # days before 03-04 go
        self.assertEqual(con.execute("SELECT min(day) FROM chan_nets").fetchone(), ("2031-03-04",))

    def test_weeks_left_over_after_days_without_a_run_are_kept_before_they_are_cleared(self):
        from datetime import datetime, timezone

        con, db = self.db()
        con.execute("INSERT INTO chan_start VALUES (1, '2031-02-01')")
        con.executemany(
            "INSERT INTO chan_nets VALUES (?, 'badge', 'prompt', 'k', 'a')",
            [("2031-02-24",), ("2031-03-03",), ("2031-03-08",)],
        )
        O.usage_prune(db, datetime(2031, 3, 13, 6, tzinfo=timezone.utc))
        self.assertEqual(
            con.execute("SELECT week, networks FROM chan_weeks WHERE via = '*' ORDER BY week").fetchall(),
            [("2031-02-24", 1), ("2031-03-03", 1)],
        )
        self.assertEqual(con.execute("SELECT day FROM chan_nets").fetchall(), [("2031-03-08",)])

    def test_clears_the_hashes_when_the_week_cannot_be_kept(self):
        from datetime import datetime, timezone

        con, db = self.db()
        con.execute("INSERT INTO chan_nets VALUES ('2031-03-01', 'badge', 'prompt', 'k', 'a')")
        db.fail = "INSERT INTO chan_weeks"
        O.usage_prune(db, datetime(2031, 3, 11, 6, tzinfo=timezone.utc))
        self.assertEqual(con.execute("SELECT count(*) FROM chan_nets").fetchone(), (0,))
        self.assertEqual(
            con.execute("SELECT day FROM chan_paused").fetchall(), [("2031-03-01",)]
        )  # the page says the week may be low

    def test_the_statement_is_the_endpoints_own(self):
        ts = open(
            os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "src", "usage.ts"), encoding="utf-8"
        ).read()
        start = ts.index("export const CHAN_ROLLUP = `") + len("export const CHAN_ROLLUP = `")
        keep = re.search(r'const KEEP =\s*"(.+?)";', ts).group(1)
        self.assertEqual(
            " ".join(ts[start : ts.index("`;", start)].replace("${KEEP}", keep).split()),
            " ".join(O.CHAN_ROLLUP.split()),
        )
