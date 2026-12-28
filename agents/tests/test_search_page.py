"""The /agents/ list filter, run in node against the page the real builder writes (search_page.test.mjs)."""
import os, re, shutil, subprocess, sys, tempfile, unittest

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
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".html", delete=False) as f:
            f.write(html)
        try:
            r = subprocess.run(["node", "--test", os.path.join(HERE, "search_page.test.mjs")], capture_output=True, text=True,
                               env=dict(os.environ, AGENTS_PAGE=f.name))
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        finally:
            os.remove(f.name)

    def test_static_pages_and_filter_cover_the_same_agents(self):
        import json
        from pathlib import Path
        rows = [P(f"agent{i}.test",f"https://agent{i}.test/path/card.json",f"Agent {i}") for i in range(205)]
        with tempfile.TemporaryDirectory() as folder:
            B.write_lists(folder, rows, 205)
            paths = [Path(folder,B.list_path(n),"index.html") for n in range(1,4)]
            data = [p.read_text(encoding="utf8") for p in paths]
            self.assertEqual([html.count("<tr data-q=") for html in data],[100,100,5])
            self.assertTrue(all(p.stat().st_size < 300000 for p in paths))
            self.assertEqual([s for h in data for s in re.findall(r'data-url="([^"]+)"',h)],[p["url"] for p in rows])
            self.assertIn("agents/page/2/#alist",data[0])
            self.assertIn("agents/page/3/#alist",data[1])
            index = json.loads(Path(folder,"agents/api/filter.json").read_text(encoding="utf8"))
            self.assertEqual([a[0] for a in index],[p["id"] for p in rows])
            self.assertEqual([a[3] for a in index],[p["url"] for p in rows])

    def test_the_page_has_one_row_of_agent_examples_and_no_way_in_for_developers(self):
        rows = [P("long.example.org", "https://long.example.org/c.json", "A name far too long for one line")]
        rows += [P(f"{x}.example.org", f"https://{x}.example.org/c.json", x.upper()) for x in "abcd"]
        html = B.index_page(rows, "../", 5)
        hero = html.split('class="mhero"')[1].split("</section>")[0]
        self.assertEqual(hero.count('class="qtry"'), 1)
        examples = hero.split('id="examples"')[1].split("</div>")[0]
        self.assertEqual(re.findall(r'agents/a/([^"]+)/">', examples), ["a.example.org", "b.example.org", "c.example.org"])
        for tool in ("Stripe", "Notion", "Playwright", "agents/verify/"):
            self.assertNotIn(tool, hero)
        self.assertIn("agents/verify/", html.split("<footer")[1])
        # The card address form waits until a check finds nothing. / 名片地址表单只在没查到时出现。
        with open(os.path.join(HERE, "..", "agents.css"), encoding="utf-8") as f:
            self.assertIn(".js details#who:not(.on){display:none}", f.read())


if __name__ == "__main__":
    unittest.main()
