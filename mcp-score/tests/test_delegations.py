"""Delegation statements ledger: each day's lists as of the end of that day and that day's changes, hash-chained,
every missing day filled in order; and the page's copyable file is valid JSON."""
import io, json, os, re, sqlite3, sys, tempfile, unittest
from datetime import datetime, timezone
from html import unescape

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "agents"))
import delegations as G  # noqa: E402
import history as H  # noqa: E402

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql")
A, B = "https://a.com/card", "https://b.com/card"


class SqliteD1:
    """The D1 REST calls over the real schema in SQLite (D1 is SQLite)."""
    def __init__(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(open(SCHEMA, encoding="utf-8").read())

    def query(self, sql, *p):
        return [dict(r) for r in self.c.execute(sql, p).fetchall()]

    def seen(self, principal, at):
        self.c.execute("INSERT INTO delegation_seen VALUES (?, ?, ?, 'd') ON CONFLICT (principal, day) DO UPDATE SET seen_at = excluded.seen_at", (principal, at[:10], at))

    def ev(self, principal, agent, typ, at, actions=("quote",)):
        self.c.execute("INSERT INTO delegation_events (principal, agent, type, detected_at, previous_at, before, after) VALUES (?, ?, ?, ?, NULL, NULL, ?)",
                       (principal, agent, typ, at, None if typ == "removed" else json.dumps({"declared_actions": list(actions), "expires_at": None})))


def seeded():
    db = SqliteD1()
    db.ev("p.com", A, "first_observed", "2026-12-15T10:00:00.000Z")
    db.ev("p.com", B, "first_observed", "2026-12-15T10:00:00.000Z")
    db.ev("p.com", A, "modified", "2026-12-16T09:00:00.000Z", ("quote", "purchase"))
    db.ev("p.com", B, "removed", "2026-12-17T10:00:00.000Z")
    db.ev("p.com", A, "removed", "2026-12-18T00:20:00.000Z")  # after the 17th: never in its snapshot
    for at in ("2026-12-15T10:00:00.000Z", "2026-12-16T09:00:00.000Z", "2026-12-17T10:00:00.000Z", "2026-12-17T20:00:00.000Z", "2026-12-18T00:20:00.000Z"):
        db.seen("p.com", at)
    db.seen("empty.com", "2026-12-16T12:00:00.000Z")  # a valid, empty list: no events, still in the snapshot
    return db


def snap(d, day):
    return json.loads(H.gzip.open(os.path.join(d, "snapshots", f"{day}.json.gz")).read())["servers"]


class Ledger(unittest.TestCase):
    def test_every_day_is_written_in_order_with_the_lists_as_of_its_end(self):
        db, d = seeded(), tempfile.mkdtemp()
        old, G.PAGE = G.PAGE, 2  # many pages
        try:
            lines = G.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=io.StringIO())
        finally:
            G.PAGE = old
        self.assertEqual([x["date"] for x in lines], ["2026-12-15", "2026-12-16", "2026-12-17"])  # from the first event
        self.assertEqual(H.verify(d), [])
        q = {"declared_actions": ["quote"], "expires_at": None}
        self.assertEqual(snap(d, "2026-12-15"), {"p.com": {"agents": {A: q, B: q}, "list_seen_at": "2026-12-15T10:00:00.000Z"}})
        self.assertEqual(snap(d, "2026-12-17"), {"empty.com": {"agents": {}, "list_seen_at": "2026-12-16T12:00:00.000Z"},
                                                  "p.com": {"agents": {A: {"declared_actions": ["quote", "purchase"], "expires_at": None}}, "list_seen_at": "2026-12-17T20:00:00.000Z"}})  # the 18th is not in it
        ev = [json.loads(x) for x in open(os.path.join(d, "events.jsonl"), encoding="utf-8")]
        self.assertEqual([(e["date"], e["event"]) for e in ev], [("2026-12-15", "first_observed"), ("2026-12-15", "first_observed"), ("2026-12-16", "modified"), ("2026-12-17", "removed")])

    def test_a_domain_whose_last_agent_was_removed_stays_with_an_empty_list(self):
        db, d = seeded(), tempfile.mkdtemp()
        G.run(db, d, now=datetime(2026, 12, 19, 3, tzinfo=timezone.utc), out=io.StringIO())
        self.assertEqual(snap(d, "2026-12-18")["p.com"], {"agents": {}, "list_seen_at": "2026-12-18T00:20:00.000Z"})

    def test_a_missed_day_is_filled_by_the_next_run(self):
        db, d = seeded(), tempfile.mkdtemp()
        G.run(db, d, now=datetime(2026, 12, 16, 3, tzinfo=timezone.utc), out=io.StringIO())  # writes the 15th
        out = io.StringIO()
        lines = G.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=out)  # the run of the 17th failed
        self.assertEqual([x["date"] for x in lines], ["2026-12-16", "2026-12-17"])
        self.assertEqual(G.run(db, d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=io.StringIO()), [])
        self.assertEqual(H.verify(d), [])
        self.assertFalse(any(c.isdigit() for c in out.getvalue().replace("2026-12-17", "")))  # the public log has no counts

    def test_a_changed_ledger_does_not_verify(self):
        d = tempfile.mkdtemp()
        G.run(seeded(), d, now=datetime(2026, 12, 18, 3, tzinfo=timezone.utc), out=io.StringIO())
        with open(os.path.join(d, "events.jsonl"), "a", encoding="utf-8") as f:
            f.write('{"event": "added"}\n')
        self.assertTrue(H.verify(d))


class Page(unittest.TestCase):
    def test_the_copyable_file_is_valid_json_with_a_delegates_list(self):
        import agent_build as AB
        html = AB.delegation_page("../../")
        block = unescape(re.search(r'<pre class="codeblk" id="delegfile">(.*?)</pre>', html, re.S).group(1))
        doc = json.loads(block)
        self.assertEqual(sorted(doc["delegates"][0]), ["agent", "declared_actions", "expires_at"])


if __name__ == "__main__":
    unittest.main()
