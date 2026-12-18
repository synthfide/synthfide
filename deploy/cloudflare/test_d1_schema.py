"""The D1 schema is applied statement by statement: the statements are exactly what SQLite runs from the file."""
import os, sqlite3, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
import d1_schema as D  # noqa: E402

SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "worker", "schema.sql")


class Schema(unittest.TestCase):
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
