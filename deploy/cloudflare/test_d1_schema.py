"""The D1 schema is applied statement by statement: the statements are exactly what SQLite runs from the file."""
import io, json, os, sqlite3, sys, unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))
import d1_schema as D  # noqa: E402

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql")


class Schema(unittest.TestCase):
    def test_deploy_upgrades_existing_reports_and_resumes_after_one_column(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE outcomes (ticket_id TEXT PRIMARY KEY, subject TEXT, source TEXT, asn INTEGER,
                   outcome TEXT, stage TEXT, problem TEXT, evidence TEXT, created TEXT, experience_source TEXT)""")
        db.execute("INSERT INTO outcomes (ticket_id, outcome, created) VALUES ('old', 'worked', '2026-12-01')")

        def send(req, timeout):
            rows = db.execute(json.loads(req.data)["sql"])
            return io.BytesIO(json.dumps({"success": True, "result": [
                {"success": True, "results": [dict(row) for row in rows]}]}).encode())

        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="test"), patch.object(D.urllib.request, "urlopen", send):
            for _ in range(2):
                D.main("https://example.org/query", SCHEMA)
        self.assertEqual(tuple(db.execute("SELECT ticket_id, outcome, experience_source, instead_of, used_with, decision FROM outcomes").fetchone()),
                         ("old", "worked", None, None, None, None))
        db.execute("UPDATE outcomes SET decision = 'installed'")
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE outcomes SET decision = 'notes'")
        self.assertEqual(db.execute("SELECT count(*) FROM budget").fetchone()[0], 0)

    def test_split_statements_build_the_same_database_as_the_file(self):
        sql = open(SCHEMA, encoding="utf-8").read()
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
