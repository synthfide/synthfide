"""The /agents/ list filter, run in node against the page the real builder writes (search_page.test.mjs)."""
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
    def test_list_filter_and_who(self):
        html = B.index_page([P("alpha.example.org", "https://alpha.example.org/.well-known/agent-card.json", "Alpha"),
                             P("notalpha.example.org", "https://notalpha.example.org/.well-known/agent-card.json", "Not Alpha"),
                             P("alpha.example.org/b", "https://alpha.example.org/b/.well-known/agent-card.json", "Alpha B")], "../", 3)
        examples = html.split('id="examples"')[1].split("</div>")[0]
        self.assertIn('agents/a/alpha.example.org/">Alpha</a>', examples)
        self.assertIn('agents/a/alpha.example.org/">alpha.example.org</a>', examples)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".html", delete=False) as f:
            f.write(html)
        try:
            r = subprocess.run(["node", "--test", os.path.join(HERE, "search_page.test.mjs")], capture_output=True, text=True,
                               env=dict(os.environ, AGENTS_PAGE=f.name))
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        finally:
            os.remove(f.name)

    def test_top_rated_agents_under_the_search_box(self):
        html = B.index_page([P("a.example.org", "https://a.example.org/c.json", "A"), P("b.example.org", "https://b.example.org/c.json", "B")], "../", 2)
        top = html.split("Top rated:")[1].split("</p>")[0]
        self.assertIn("分数最高：", top)
        self.assertIn('agents/a/a.example.org/">A</a>', top)
        self.assertLess(html.index('class="hsearch"'), html.index("Top rated:"))


if __name__ == "__main__":
    unittest.main()
