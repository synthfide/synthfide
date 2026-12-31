import contextlib
import datetime as dt
import io
import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import rescue

SCHEMA = rescue.KEYS / "schema.sql"  # there only once the space code is laid in / 放入空间代码后才有


def at(hour, version):
    return {"created_on": f"2026-12-30T{hour:02}:00:00.5Z", "versions": [{"version_id": version, "percentage": 100}]}


HISTORY = {
    "a": [at(12, "a3"), at(9, "a2"), at(3, "a1")],
    "b": [at(11, "b2"), at(2, "b1")],
    "c": [at(1, "c1")],
}


class Account:
    """Cloudflare as far as this needs it. / 够用的 Cloudflare 替身。"""

    def __init__(self, *fails):
        self.put, self.fails = [], fails
        self.history = {s: list(h) for s, h in HISTORY.items()}

    def __call__(self, path, body=None, method=None):
        service = path.split("/")[3]
        if body is None:
            return {"deployments": self.history[service]}
        version = body["versions"][0]["version_id"]
        if version in self.fails:
            raise SystemExit("refused")
        self.put.append((service, version))
        self.history[service].append({"created_on": dt.datetime.now(dt.UTC).isoformat(), "versions": body["versions"]})


def database():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    return db, lambda sql, params=(): [dict(r) for r in db.execute(sql, params).fetchall()]


class Code(unittest.TestCase):
    def setUp(self):
        p = patch.object(rescue.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def back(self, hour, account):
        when = rescue.moment(f"2026-12-30T{hour:02}:30:00Z")
        with patch.object(rescue, "api", account), contextlib.redirect_stdout(io.StringIO()):
            rescue.code(list(HISTORY), when)

    def test_every_service_runs_what_was_live_at_that_moment(self):
        account = Account()
        self.back(9, account)
        self.assertEqual(account.put, [("a", "a2"), ("b", "b1")])  # c has not changed since

    def test_a_time_before_the_first_version_changes_nothing(self):
        account = Account()
        with self.assertRaises(SystemExit):
            self.back(2, account)
        self.assertEqual(account.put, [])

    def test_when_one_is_refused_all_are_put_back(self):
        account = Account("b1")
        with self.assertRaises(SystemExit):
            self.back(9, account)
        self.assertEqual(account.put, [("a", "a2"), ("a", "a3")])  # b never changed

    def test_one_that_cannot_be_put_back_is_named_and_the_others_still_are(self):
        account, out = Account("b1", "a3"), io.StringIO()
        when = rescue.moment("2026-12-30T09:30:00Z")
        with patch.object(rescue, "api", account), contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            rescue.code(list(HISTORY), when)
        self.assertIn("NOT back as they were: a ", out.getvalue())
        self.assertEqual(account.put, [("a", "a2")])  # b never changed

    def test_putting_back_counts_once_it_is_read_back_also_at_the_last_try(self):
        tries = []

        def put_live(service, versions):
            tries.append(versions)
            raise TimeoutError("the answer got lost")

        with (
            patch.object(rescue, "runs", lambda service: "old" if len(tries) == 4 else "new"),
            patch.object(rescue, "put_live", put_live),
        ):
            self.assertTrue(rescue.put_back("a", "old"))
        with patch.object(rescue, "runs", lambda service: "new"), patch.object(rescue, "put_live"):
            self.assertFalse(rescue.put_back("a", "old"))

    def test_tidying_goes_on_past_whatever_fails(self):
        asked = []

        def api(path, body=None, method=None):
            asked.append(path)
            raise ValueError("anything")

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(rescue, "NOTE", pathlib.Path(folder) / "note"),
            patch.object(rescue, "api", api),
            patch.dict("sys.modules", {"backup": None}),
            self.assertRaises(SystemExit) as said,
        ):
            rescue.NOTE.write_text('[{"cut o')
            rescue.tidy()
        self.assertIn("site, worker, data, bucket", str(said.exception))
        self.assertEqual({p.split("?")[0] for p in asked}, {"/workers/scripts", "/d1/database", "/r2/buckets"})

    def test_a_time_in_another_zone_is_the_same_moment(self):
        self.assertEqual(f"{rescue.moment('2026-12-30T16:00:00+08:00'):%H:%M}", "08:00")

    def test_a_time_needs_its_zone_and_has_to_be_over(self):
        ahead = f"{dt.datetime.now(dt.UTC) + dt.timedelta(hours=1):%Y-%m-%dT%H:%M:%SZ}"
        for wrong in ("2026-12-30T08:00:00", ahead):
            with self.assertRaises(SystemExit):
                rescue.moment(wrong)

    def test_the_test_site_is_never_named_by_hand(self):
        with patch.object(rescue, "api", side_effect=AssertionError), self.assertRaises(SystemExit):
            rescue.main("code", "test", "2026-12-30T08:00:00Z")


class Accounts(unittest.TestCase):
    def test_what_cloudflare_said_stays_on_one_line(self):
        self.assertNotIn("\n", str(rescue.Refused("/d1?x=1", 400, [7400], "a\n::set-output::b")))

    def test_another_refusal_is_not_asked_again(self):
        with (
            patch.object(rescue, "api", side_effect=rescue.Refused("/d1", 403, [10000])) as api,
            patch.object(rescue, "short_lived", lambda: []),
            self.assertRaises(rescue.Refused),
        ):
            rescue.rewind("d", rescue.moment("2026-12-30T08:00:00Z"))
        self.assertEqual(api.call_count, 1)

    def test_sign_ins_end_when_the_accounts_go_back(self):
        db, run = database()
        db.executescript(
            "CREATE TABLE owners(a);CREATE TABLE grants(a);INSERT INTO owners VALUES(1);INSERT INTO grants VALUES(1)"
        )
        asked = []

        def api(path, body=None, method=None):
            asked.append(path)
            if len(asked) == 1:
                raise rescue.Refused(path, 400, [7400], "not on record\nyet")
            return [{"results": run(body["sql"])}] if body else {"bookmark": "then", "previous_bookmark": "before"}

        with (
            patch.object(rescue, "api", api),
            patch.object(rescue.time, "sleep"),
            patch.object(rescue, "short_lived", lambda: ["grants", "not_made_yet"]),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            rescue.rewind("d", rescue.moment("2026-12-30T08:00:00Z"))
        self.assertEqual(
            asked[:3],
            [
                "/d1/database/d/time_travel/bookmark?timestamp=2026-12-30T08:00:00Z",
                "/d1/database/d/time_travel/bookmark?timestamp=2026-12-30T08:00:00Z",
                "/d1/database/d/time_travel/restore?bookmark=then",
            ],
        )
        self.assertEqual([len(run("SELECT * FROM owners")), len(run("SELECT * FROM grants"))], [1, 0])
        self.assertIn("before", out.getvalue())

    @unittest.skipUnless(SCHEMA.exists(), "the space code is not laid in")
    def test_the_practice_fills_every_table_and_a_missing_row_shows(self):
        db, run = database()
        db.executescript(SCHEMA.read_text(encoding="utf-8"))
        rescue.fill(run, 1, 6)
        whole = rescue.everything(run)
        empty = [t for t, rows in whole.items() if not rows]
        self.assertEqual(empty, [])
        self.assertEqual(len(whole["owners"]), 5)
        short = rescue.short_lived()
        self.assertTrue({"page_sessions", "grants", "refresh_tokens"} <= set(short))
        self.assertLessEqual(set(short), set(whole))
        run("DELETE FROM owners WHERE rowid=1")
        self.assertNotEqual(rescue.everything(run), whole)


if __name__ == "__main__":
    unittest.main()
