"""The /agents/ list filter, run in node against the page the real builder writes (search_page.test.mjs)."""

import os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
import agent_build as B  # noqa: E402


def P(i, u, n):
    return {
        "id": i,
        "url": u,
        "name": n,
        "provider": "",
        "transparency": {"score": 50},
        "identity": {"domain_claim": "unknown", "card_signature": "unsigned"},
        "continuity": {"first_seen": None},
    }


class SearchPage(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is needed to run the page script")
    def test_list_filter_and_who(self):
        profiles = [
            P("alpha.example.org", "https://alpha.example.org/.well-known/agent-card.json", "Alpha"),
            P("notalpha.example.org", "https://notalpha.example.org/.well-known/agent-card.json", "Not Alpha"),
            P("alpha.example.org/b", "https://alpha.example.org/b/.well-known/agent-card.json", "Alpha B"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            B.write_lists(folder, profiles, 3)
            from pathlib import Path

            html = Path(folder, "agents/index.html").read_text(encoding="utf8")
            records = Path(folder, "agents/api/filter.json").read_text(encoding="utf8")
        examples = html.split('id="examples"')[1].split("</div>")[0]
        self.assertIn('agents/a/alpha.example.org/">Alpha</a>', examples)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".html", delete=False) as f:
            f.write(html)
        try:
            r = subprocess.run(
                ["node", "--test", os.path.join(HERE, "search_page.test.mjs")],
                capture_output=True,
                text=True,
                env=dict(os.environ, AGENTS_PAGE=f.name, AGENTS_FILTER=records),
            )
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
        finally:
            os.remove(f.name)

    def test_static_pages_and_filter_cover_the_same_agents(self):
        import json
        from pathlib import Path

        rows = [P(f"agent{i}.test", f"https://agent{i}.test/path/card.json", f"Agent {i}") for i in range(205)]
        with tempfile.TemporaryDirectory() as folder:
            B.write_lists(folder, rows, 205)
            paths = [Path(folder, B.list_path(n), "index.html") for n in range(1, 4)]
            data = [p.read_text(encoding="utf8") for p in paths]
            self.assertEqual(
                [html.split('id="alist"')[1].split("</tbody>")[0].count("<tr><td>") for html in data], [100, 100, 5]
            )
            self.assertTrue(all(p.stat().st_size < 300000 for p in paths))
            self.assertEqual(
                [s for h in data for s in re.findall(r'<tr><td><a href="[^"]*agents/a/([^"]+)/">', h)],
                [p["id"] for p in rows],
            )
            self.assertIn("agents/page/2/#alist", data[0])
            self.assertIn("agents/page/3/#alist", data[1])
            index = json.loads(Path(folder, "agents/api/filter.json").read_text(encoding="utf8"))
            self.assertEqual([a[0] for a in index], [p["id"] for p in rows])
            self.assertEqual([a[3] for a in index], [p["url"] for p in rows])

    def test_the_page_has_one_row_of_agent_examples_and_no_way_in_for_developers(self):
        rows = [P("long.example.org", "https://long.example.org/c.json", "A name far too long for one line")]
        rows += [P(f"{x}.example.org", f"https://{x}.example.org/c.json", x.upper()) for x in "abcd"]
        html = B.index_page(rows, "../", 5)
        hero = html.split('class="mhero"')[1].split("</section>")[0]
        self.assertEqual(hero.count('class="qtry"'), 1)
        examples = hero.split('id="examples"')[1].split("</div>")[0]
        self.assertEqual(
            re.findall(r'agents/a/([^"]+)/">', examples), ["a.example.org", "b.example.org", "c.example.org"]
        )
        for tool in ("Stripe", "Notion", "Playwright", "agents/verify/"):
            self.assertNotIn(tool, hero)
        self.assertIn("agents/verify/", html.split("<footer")[1])
        # The card address form waits until a check finds nothing. / 名片地址表单只在没查到时出现。
        with open(os.path.join(HERE, "..", "agents.css"), encoding="utf-8") as f:
            self.assertIn(".js details#who:not(.on){display:none}", f.read())

    def test_full_provider(self):
        self.assertEqual(B.evidence_text("&" * 200, "provider"), "&amp;" * 200)

    def test_escaped(self):
        import json
        from pathlib import Path

        for count in (100, 101):
            rows = [
                dict(P(f"a{i}.test" + "/abc" * 120, "https://a.test/card.json", '"' * 200), provider="&" * 1024)
                for i in range(count)
            ]
            with tempfile.TemporaryDirectory() as folder:
                B.write_lists(folder, rows, count)
                data = Path(folder, "agents/index.html").read_bytes()
                self.assertLess(len(data), 300000)
                self.assertNotIn(b"data-q=", data)
                self.assertEqual(
                    json.loads(Path(folder, "agents/api/filter.json").read_bytes())[0][1:3], ['"' * 200, "&" * 1024]
                )

    def test_integrity(self):
        import json, site_check
        from pathlib import Path

        rows = [P(f"a{i}.test", None, "Agent") for i in range(101)]
        with tempfile.TemporaryDirectory() as folder:
            B.write_lists(folder, rows, 101)
            base = Path(folder, "agents")

            def save(path, text):
                dest = base / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(text, encoding="utf8")

            doc = "<!doctype html></html>"
            for path in ("verify/index.html", "delegation/index.html", "agents.css", "dawn.css"):
                save(path, doc)
            save("dawn.css", Path(HERE, "../dawn.css").read_text(encoding="utf8"))
            ids = [[p["id"], p["name"]] for p in rows]
            for i, _ in ids:
                save(f"a/{i}/index.html", doc)
                save(f"api/{i}.json", json.dumps(dict(id=i)))
            for file in ("suggest", "index"):
                save(f"api/{file}.json", json.dumps(dict(agents=ids)))
            self.assertEqual(site_check.check(folder), [])
            raw = (base / "api/filter.json").read_text(encoding="utf8")
            for path, bad in [
                ("dawn.css", None),
                ("dawn.css", ""),
                ("dawn.css", "body{"),
                ("api/filter.json", ""),
                ("api/filter.json", raw[:-1]),
                ("api/filter.json", "[]"),
                ("api/filter.json", json.dumps(json.loads(raw)[::-1])),
                ("page/2/index.html", doc),
                ("index.html", (base / "index.html").read_text(encoding="utf8").replace("page/2/", "page/3/")),
            ]:
                orig = (base / path).read_bytes()
                if bad is None:
                    (base / path).unlink()
                else:
                    save(path, bad)
                with self.subTest(path=path):
                    self.assertTrue(site_check.check(folder))
                (base / path).write_bytes(orig)
            for path in ("dawn.css", "api/filter.json", "page/2/index.html"):
                (base / path).unlink()
            save("index.html", doc)
            self.assertEqual(site_check.check(folder), [])


if __name__ == "__main__":
    unittest.main()
