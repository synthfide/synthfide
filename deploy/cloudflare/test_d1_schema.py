"""The D1 schema is applied statement by statement: the statements are exactly what SQLite runs from the file."""

import hashlib, io, json, os, sqlite3, sys, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))
import d1_schema as D  # noqa: E402

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql")


class Schema(unittest.TestCase):
    def test_link_hashes_resume_and_include_writes_during_rollout(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE sf_links(card TEXT, version INTEGER, id TEXT, signing TEXT,
                   started_at TEXT, ended_at TEXT, statement TEXT, ending TEXT, PRIMARY KEY(card,version))""")
        insert = "INSERT INTO sf_links(card,version,id,signing,started_at,ended_at,statement) VALUES(?,?,'owner','key','a',?,'{}')"
        card = "https://example.com/Team/Agent.json/"
        cards = [card, card.lower(), card[:-1]] + [f"https://example.com/{i}" for i in range(201)]
        db.executemany(insert, [(url, 1, None) for url in cards])
        db.execute(insert, (card, 0, "ended"))
        writes = 0

        def send(req, timeout):
            nonlocal writes
            data = json.loads(req.data)
            if data["sql"].startswith("UPDATE sf_links SET card_hash"):
                writes += 1
                if writes == 2:
                    raise TimeoutError()
            rows = db.execute(data["sql"], data.get("params", []))
            return io.BytesIO(
                json.dumps(
                    {"success": True, "result": [{"success": True, "results": [dict(row) for row in rows]}]}
                ).encode()
            )

        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="test"), patch.object(D.urllib.request, "urlopen", send):
            url = "https://example.org/query"
            with self.assertRaises(TimeoutError):
                D.main(url, SCHEMA)
            self.assertEqual(
                db.execute("SELECT count(DISTINCT card) FROM sf_links WHERE card_hash IS NOT NULL").fetchone()[0], 200
            )
            D.main(url, SCHEMA)
            self.assertEqual(writes, 3)
            cards.append("https://example.com/After/")
            db.execute(insert, (cards[-1], 1, None))
            D.main(url, "--finish-links")
            D.main(url, SCHEMA)
            self.assertEqual(writes, 4)

        expected = {c: hashlib.sha256(c.encode()).hexdigest() for c in cards}
        self.assertEqual(expected[card], "8e47db29a9d4fbb1d2024f61a707c571b960ef494cffbd61c80f63d47b0edbf9")
        self.assertEqual(dict(db.execute("SELECT card,card_hash FROM sf_links WHERE ended_at IS NULL")), expected)
        self.assertEqual(
            tuple(db.execute("SELECT card,card_hash,ended_at FROM sf_links WHERE version=0").fetchone()),
            (card, expected[card], "ended"),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO sf_links(card,version,id,card_hash) VALUES('other',1,'owner',?)", (expected[card],))

    def test_old_write_after_final_fill_leaves_the_address_and_version_free_for_retry(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript(Path(SCHEMA).read_text(encoding="utf-8"))
        card = "https://example.com/Agent/"
        db.execute("INSERT INTO sf_sites(card,declared,observed_at,observation) VALUES(?,'owner','a','seen')", (card,))
        old = "INSERT INTO sf_links(id,card,version,signing,started_at,statement) VALUES('owner',?,1,'key','a','{}')"

        def send(req, timeout):
            data = json.loads(req.data)
            if data["sql"].startswith("SELECT"):
                # The guard must already be in place when the final scan starts.
                with self.assertRaisesRegex(sqlite3.IntegrityError, "Try again in a minute.*请一分钟后重试"):
                    db.execute(old, (card,))
            rows = db.execute(data["sql"], data.get("params", []))
            return io.BytesIO(
                json.dumps(
                    {"success": True, "result": [{"success": True, "results": [dict(row) for row in rows]}]}
                ).encode()
            )

        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="test"), patch.object(D.urllib.request, "urlopen", send):
            D.main("https://example.org/query", "--finish-links")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(old, (card,))
            self.assertEqual(db.execute("SELECT version FROM sf_sites").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM sf_links").fetchone()[0], 0)
            D.main("https://example.org/query", "--finish-links")

        digest = hashlib.sha256(card.encode()).hexdigest()
        db.execute(
            """INSERT INTO sf_links(id,card,version,signing,started_at,statement,card_hash)
                      VALUES('owner',?,1,'key','a','{}',?)""",
            (card, digest),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE sf_links SET card_hash=NULL")
        self.assertEqual(
            db.execute(
                """SELECT s.version FROM sf_links l JOIN sf_sites s
            ON s.card=l.card AND s.version=l.version AND s.declared=l.id
            WHERE l.id='owner' AND l.card_hash=? AND l.ended_at IS NULL""",
                (digest,),
            ).fetchone()[0],
            1,
        )
        db.execute("UPDATE sf_links SET ended_at='b', ending='{}'")
        self.assertEqual(db.execute("SELECT version FROM sf_sites").fetchone()[0], 2)

    def test_link_upgrade_accepts_a_new_version_at_the_same_address_between_batches(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript(Path(SCHEMA).read_text(encoding="utf-8"))
        card = "https://example.com/Agent/"
        insert = "INSERT INTO sf_links(card,version,id,signing,started_at,statement) VALUES(?,?,'owner','key','a','{}')"
        db.execute(insert, (card, 1))

        def query(sql, params=None):
            rows = [dict(row) for row in db.execute(sql, params or [])]
            if params and db.execute("SELECT count(*) FROM sf_links").fetchone()[0] == 1:
                db.execute("UPDATE sf_links SET ended_at='b'")
                db.execute(insert, (card, 2))
            return {"results": rows}

        D.fill_link_hashes(query)
        digest = hashlib.sha256(card.encode()).hexdigest()
        self.assertEqual(dict(db.execute("SELECT version,card_hash FROM sf_links")), {1: digest, 2: digest})

    def test_link_upgrade_stops_if_a_batch_left_the_same_address_unfilled(self):
        calls = []

        def stalled(sql, params=None):
            calls.append(sql)
            self.assertLessEqual(len(calls), 3)
            return {"results": [{"card": "https://example.com/Agent/", "version": 1}]}

        with self.assertRaisesRegex(RuntimeError, "no progress"):
            D.fill_link_hashes(stalled)

    def test_deploy_fills_link_hashes_before_and_after_switching_services(self):
        workflow = (Path(SCHEMA).resolve().parents[2] / ".github/workflows/mcp-worker.yml").read_text(encoding="utf-8")
        before, after = workflow.split('"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler" deploy')
        self.assertIn('d1_schema.py "$d1/$db/query" schema.sql', before)
        self.assertIn('d1_schema.py "$d1/$db/query" --finish-links', after)

    def test_deploy_upgrades_existing_reports_and_resumes_after_one_column(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE outcomes (ticket_id TEXT PRIMARY KEY, subject TEXT, source TEXT, asn INTEGER,
                   outcome TEXT, stage TEXT, problem TEXT, evidence TEXT, created TEXT, experience_source TEXT)""")
        db.execute("INSERT INTO outcomes (ticket_id, outcome, created) VALUES ('old', 'worked', '2026-12-01')")

        def send(req, timeout):
            rows = db.execute(json.loads(req.data)["sql"])
            return io.BytesIO(
                json.dumps(
                    {"success": True, "result": [{"success": True, "results": [dict(row) for row in rows]}]}
                ).encode()
            )

        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="test"), patch.object(D.urllib.request, "urlopen", send):
            for _ in range(2):
                D.main("https://example.org/query", SCHEMA)
        self.assertEqual(
            tuple(
                db.execute(
                    "SELECT ticket_id, outcome, experience_source, instead_of, used_with, decision FROM outcomes"
                ).fetchone()
            ),
            ("old", "worked", None, None, None, None),
        )
        db.execute("UPDATE outcomes SET decision = 'installed'")
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE outcomes SET decision = 'notes'")
        self.assertEqual(db.execute("SELECT count(*) FROM budget").fetchone()[0], 0)

    def test_split_statements_build_the_same_database_as_the_file(self):
        sql = Path(SCHEMA).read_text(encoding="utf-8")
        a, b = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
        a.executescript(sql)
        stmts = D.statements(sql)
        self.assertTrue(any(s.upper().startswith("CREATE TRIGGER") and s.upper().endswith("END") for s in stmts))
        for s in stmts + stmts:  # applied twice: every deploy re-applies it
            b.execute(s)
        q = "SELECT type, name, sql FROM sqlite_master ORDER BY name"
        self.assertEqual(a.execute(q).fetchall(), b.execute(q).fetchall())

    def test_an_unfinished_statement_is_an_error(self):
        with self.assertRaises(ValueError):
            D.statements("CREATE TABLE x (a TEXT)")


if __name__ == "__main__":
    unittest.main()
