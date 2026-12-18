"""The /agents/ search box, run in node against the page the real builder writes (search_page.test.mjs)."""
import os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
import agent_build as B  # noqa: E402


def P(i, u, n):
    return {"id": i, "url": u, "name": n, "provider": "", "transparency": {"score": 50},
            "identity": {"domain_claim": "unknown", "card_signature": "unsigned"}, "continuity": {"first_seen": None}}


class SearchPage(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is needed to run the page script")
    def test_search_box(self):
        html = B.index_page([P("alpha.example.org", "https://alpha.example.org/.well-known/agent-card.json", "Alpha"),
                             P("notalpha.example.org", "https://notalpha.example.org/.well-known/agent-card.json", "Not Alpha"),
                             P("alpha.example.org/b", "https://alpha.example.org/b/.well-known/agent-card.json", "Alpha B")], "../", 3)
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
            f.write(html)
        try:
            r = subprocess.run(["node", "--test", os.path.join(HERE, "search_page.test.mjs")], capture_output=True, text=True,
                               env=dict(os.environ, AGENTS_PAGE=f.name))
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        finally:
            os.remove(f.name)


if __name__ == "__main__":
    unittest.main()
