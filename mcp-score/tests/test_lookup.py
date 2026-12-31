"""lookup.py: the same normalisation as mcp-server/src/lookup.ts (shared vectors), and every Registry server findable."""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lookup as L  # noqa: E402

VECTORS = json.load(
    open(os.path.join(HERE, "..", "..", "mcp-server", "test", "fixtures", "lookup_vectors.json"), encoding="utf-8")
)


def srv(name, title="", desc="", repo=None, packages=(), remotes=(), status="active"):
    s = {"name": name, "title": title, "description": desc, "version": "1.0.0"}
    if repo:
        s["repository"] = {"url": repo}
    if packages:
        s["packages"] = [{"registryType": t, "identifier": i} for t, i in packages]
    if remotes:
        s["remotes"] = [{"type": "streamable-http", "url": u} for u in remotes]
    return {"server": s, "_meta": {"io.modelcontextprotocol.registry/official": {"status": status, "isLatest": True}}}


REG = [
    srv(
        "io.github.github/github-mcp-server",
        "GitHub",
        "Connect AI assistants to GitHub",
        "https://github.com/github/github-mcp-server",
        [("oci", "ghcr.io/github/github-mcp-server:2.3.0")],
    ),
    srv("com.notion/mcp", "", "Notion's official MCP server", remotes=["https://mcp.notion.com/mcp"]),
    srv(
        "io.github.alice/pg",
        "Postgres tools",
        "Query a postgres database",
        "https://github.com/alice/pg",
        [("npm", "@alice/pg")],
    ),
    srv("io.github.bob/old", "", "old", packages=[("pypi", "Bob_Old")], status="deprecated"),
    srv("com.demo/Foo", "Upper"),
    srv("com.demo/foo", "Lower"),
    srv("io.github.many/words", "", "alpha beta gamma delta epsilon zeta theta kappa"),
    srv("io.github.npmside/fetch", "", "npm fetch", packages=[("npm", "fetch")]),
    srv("io.github.pyside/fetch", "", "pypi fetch", packages=[("pypi", "fetch")]),
] + [srv(f"com.host/s{i}", "", "hosted", remotes=[f"https://server.host.com/s{i}/mcp"]) for i in range(25)]


class Vectors(unittest.TestCase):
    def test_norm(self):
        for kind, raw, want in VECTORS["norm"]:
            with self.subTest(kind=kind, raw=raw):
                self.assertEqual(L.norm(kind, raw), want)

    def test_npm_aliases_add_no_package_keys(self):
        for kind, raw, want in VECTORS["norm"]:
            if kind == "npm" and "@npm:" in raw.lower():
                with self.subTest(raw=raw):
                    self.assertIsNone(want)
                    server = srv("org.test/tool", packages=[(kind, raw)])["server"]
                    self.assertEqual(L.keys_of(server), ["name:org.test/tool"])

    def test_shard(self):
        for key, want in VECTORS["shard"]:
            self.assertEqual(L.shard(key), want, key)

    def test_words_and_publisher(self):
        for t, want in VECTORS["words"]:
            self.assertEqual(L.words(t), want)
        for n, want in VECTORS["publisher"]:
            self.assertEqual(L.publisher(n), want)


class SecondReview(unittest.TestCase):
    """Counterexamples for the pre-launch checks."""

    def test_an_exact_name_is_never_cut_from_its_key_even_among_21_case_twins(self):
        names = ["com.x/" + "".join(c.upper() if i >> j & 1 else c for j, c in enumerate("abcde")) for i in range(21)]
        find, _ = L.build([srv(n) for n in names], {})
        self.assertEqual(sorted(find[L.shard("name:com.x/abcde")]["k"]["name:com.x/abcde"]), sorted(names))

    def test_a_hyphenated_publisher_counts_for_each_of_its_words(self):
        _, words = L.build([srv("io.github.acme-labs/tool"), srv("io.github.other/acme-thing")], {})
        self.assertEqual(words[L.shard("w:acme")]["acme"][0][:2], ["io.github.acme-labs/tool", 4])
        self.assertEqual(words[L.shard("w:labs")]["labs"][0][:2], ["io.github.acme-labs/tool", 4])

    def test_word_hits_carry_the_title(self):
        _, words = L.build([srv("io.github.a/pg", "Postgres tools")], {})
        self.assertEqual(words[L.shard("w:pg")]["pg"][0], ["io.github.a/pg", 3, None, "Postgres tools"])


class SameConstants(unittest.TestCase):
    def test_filler_words_and_shard_count_match_lookup_ts(self):
        """Hidden rule found in the pre-launch check: the two copies of these constants must never drift apart."""
        import re

        ts = open(os.path.join(HERE, "..", "..", "mcp-server", "src", "lookup.ts"), encoding="utf-8").read()
        stop = re.search(r"STOP = new Set\(\[(.*?)\]\)", ts, re.S).group(1)
        self.assertEqual(set(re.findall(r'"([^"]+)"', stop)), L.STOP)
        self.assertEqual(int(re.search(r"SHARDS = (\d+)", ts).group(1)), L.SHARDS)


class Build(unittest.TestCase):
    def setUp(self):
        self.find, self.words = L.build(REG, {"com.notion/mcp": 75, "io.github.alice/pg": None})

    def names(self, key):
        return self.find[L.shard(key)]["k"].get(key)

    def test_every_server_findable_by_name_scored_or_not(self):
        for e in REG:
            n = e["server"]["name"]
            self.assertIn(
                n, self.names(L.norm("name", n))
            )  # case-only twins share one key; the reader picks the exact spelling
            facts = self.find[L.shard(L.norm("name", n))]["s"][n]
            self.assertEqual(len(facts), 7)
        f = self.find[L.shard("name:io.github.github/github-mcp-server")]["s"]["io.github.github/github-mcp-server"]
        self.assertEqual(f[1:3], [None, False])  # not scored: score null, scored false
        self.assertEqual(self.find[L.shard("name:com.notion/mcp")]["s"]["com.notion/mcp"][1:3], [75, True])
        self.assertEqual(self.find[L.shard("name:io.github.bob/old")]["s"]["io.github.bob/old"][4], "deprecated")
        self.assertEqual(self.names("name:com.demo/foo"), ["com.demo/Foo", "com.demo/foo"])

    def test_packages_repos_and_urls(self):
        self.assertEqual(self.names("gh:github/github-mcp-server"), ["io.github.github/github-mcp-server"])
        self.assertEqual(self.names("oci:ghcr.io/github/github-mcp-server"), ["io.github.github/github-mcp-server"])
        self.assertEqual(self.names("url:mcp.notion.com/mcp"), ["com.notion/mcp"])
        self.assertEqual(self.names("npm:@alice/pg"), ["io.github.alice/pg"])
        self.assertEqual(self.names("pypi:bob-old"), ["io.github.bob/old"])

    def test_shared_host_is_cut_and_counted(self):
        v = self.names("host:server.host.com")
        self.assertEqual(len(v), L.MAX_NAMES + 1)
        self.assertEqual(v[-1], 25)

    def test_words_rank_publisher_then_name_then_title_then_description(self):
        gh = self.words[L.shard("w:github")]["github"]
        self.assertEqual(gh[0][:2], ["io.github.github/github-mcp-server", 4])
        pg = {n: w for n, w, *_ in self.words[L.shard("w:postgres")]["postgres"]}
        self.assertEqual(pg["io.github.alice/pg"], 2)
        self.assertEqual(self.words[L.shard("w:database")]["database"][0][:2], ["io.github.alice/pg", 1])

    def test_written_shards_all_exist(self):
        with tempfile.TemporaryDirectory() as d:
            L.write_all(d, self.find, self.words)
            for sub in ("find", "words"):
                self.assertEqual(len(os.listdir(os.path.join(d, sub))), L.SHARDS)


def small_fixture():
    """The lookup files the mcp-server tests read: this test data plus every scored fixture server."""
    idx = json.load(
        open(os.path.join(HERE, "..", "..", "mcp-server", "test", "fixtures", "api", "index.json"), encoding="utf-8")
    )
    f = idx["fields"]
    scored = {r[f.index("name")]: r[f.index("score")] for r in idx["servers"]}
    names = {e["server"]["name"] for e in REG}
    find, words = L.build(REG + [srv(n, "", "fixture server") for n in scored if n not in names], scored)
    return {"find": find, "words": words}


class Stars(unittest.TestCase):
    def test_reads_repository_stars_from_the_signals_file(self):
        """signals.json keeps GitHub data under "github" (a first draft read "gh" and silently got no stars)."""
        with tempfile.TemporaryDirectory() as d:
            reg, idx, sig = (os.path.join(d, n) for n in ("r.json", "i.json", "s.json"))
            json.dump([srv("io.github.a/x", "", "postgres"), srv("io.github.b/y", "", "postgres")], open(reg, "w"))
            json.dump({"fields": ["name", "title", "score", "passed", "total"], "servers": []}, open(idx, "w"))
            json.dump({"io.github.b/y": {"github": {"stars": 50}}}, open(sig, "w"))
            L.main(reg, idx, os.path.join(d, "out"), sig)
            words = json.load(open(os.path.join(d, "out", "words", L.shard("w:postgres") + ".json")))
            self.assertEqual([p[0] for p in words["postgres"]], ["io.github.b/y", "io.github.a/x"])


class SharedFixture(unittest.TestCase):
    def test_mcp_server_fixture_is_current(self):
        """Regenerate with: python -c "import json,tests.test_lookup as t; json.dump(t.small_fixture(), open('../mcp-server/test/fixtures/lookup_small.json','w'), ensure_ascii=False, separators=(',',':'))" """
        path = os.path.join(HERE, "..", "..", "mcp-server", "test", "fixtures", "lookup_small.json")
        self.assertEqual(json.load(open(path, encoding="utf-8")), json.loads(json.dumps(small_fixture())))


class SixthReview(unittest.TestCase):
    def test_missing_registry_status_is_unknown_not_active(self):
        f = L.facts({"server": {"name": "a/b"}}, {}, {})
        self.assertEqual(f[4], "")
        f = L.facts(
            {
                "server": {"name": "a/b"},
                "_meta": {"io.modelcontextprotocol.registry/official": {"status": "deprecated"}},
            },
            {},
            {},
        )
        self.assertEqual(f[4], "deprecated")


if __name__ == "__main__":
    unittest.main()
