"""Delegation statements ledger: D1 state and the day's changes, hash-chained and verifiable."""
import io, json, os, sqlite3, sys, tempfile, unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import delegations as G  # noqa: E402
import history as H  # noqa: E402

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql")


class SqliteD1:
    """The D1 REST calls over the real schema in SQLite (D1 is SQLite)."""
    def __init__(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(open(SCHEMA, encoding="utf-8").read())

    def query(self, sql, *p):
        return [dict(r) for r in self.c.execute(sql, p).fetchall()]


def seeded():
    db = SqliteD1()
    e = json.dumps({"https://a.com/card": {"declared_actions": ["quote"], "expires_at": None}})
    for i in range(7):
        db.c.execute("INSERT INTO principals (principal, entries, digest, list_first_at, list_seen_at, state, state_at, tok) VALUES (?, ?, 'd', 't', ?, 'list', 't', 'x')",
                     (f"p{i}.com", e, "2026-12-17T08:00:00.000Z"))
    db.c.execute("INSERT INTO principals (principal, state, state_at, tok) VALUES ('gone.com', 'missing', 't', 'x')")
    for day, typ in (("2026-12-16T23:59:59.000Z", "first_observed"), ("2026-12-17T00:00:00.000Z", "added"), ("2026-12-17T10:00:00.000Z", "removed"), ("2026-12-18T00:00:00.000Z", "modified")):
        db.c.execute("INSERT INTO delegation_events (principal, agent, type, detected_at, previous_at, before, after) VALUES ('p0.com', 'https://a.com/card', ?, ?, NULL, NULL, ?)",
                     (typ, day, json.dumps({"declared_actions": [], "expires_at": None})))
    return db


class Ledger(unittest.TestCase):
    def test_day_holds_state_and_only_that_days_changes_and_verifies(self):
        db, d, out = seeded(), tempfile.mkdtemp(), io.StringIO()
        old, G.PAGE = G.PAGE, 3  # many pages
        try:
            line = G.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=out)
            again = G.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=out)
        finally:
            G.PAGE = old
        self.assertEqual((line["date"], line["servers"], line["events"]), ("2026-12-17", 7, 2))
        self.assertTrue(again["skipped"])
        self.assertEqual(H.verify(d), [])
        ev = [json.loads(x) for x in open(os.path.join(d, "events.jsonl"), encoding="utf-8")]
        self.assertEqual([e["event"] for e in ev], ["added", "removed"])
        self.assertNotIn("gone.com", json.dumps(H._read_gz(os.path.join(d, "latest.json.gz"))))
        self.assertFalse(any(c.isdigit() for c in out.getvalue().replace("2026-12-17", "")))

    def test_a_changed_ledger_does_not_verify(self):
        d = tempfile.mkdtemp()
        G.run(seeded(), d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=io.StringIO())
        with open(os.path.join(d, "events.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"event": "added"}\n')
        self.assertTrue(H.verify(d))


if __name__ == "__main__":
    unittest.main()
