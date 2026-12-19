"""One-step fixes: each file settles the check it is offered for, opens on GitHub filled in, and never carries
an address we would hide."""
import json, os, sys, unittest
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fixes as FX  # noqa: E402
import score as S  # noqa: E402
import scan as SC  # noqa: E402
import build as BD  # noqa: E402


def entry(**kw):
    s = {"$schema": "https://static.modelcontextprotocol.io/schemas/2025-09-29/server.schema.json",
         "name": "com.example/demo", "description": "Look up demo records.", "version": "1.2.0",
         "repository": {"url": "https://github.com/example/demo", "source": "github"},
         "packages": [{"registryType": "npm", "identifier": "@example/demo", "version": "1.2.0", "transport": {"type": "stdio"},
                       "environmentVariables": [{"name": "DEMO_TOKEN", "isRequired": True, "isSecret": True}]}]}
    s.update(kw)
    return {"server": s, "_meta": {"io.modelcontextprotocol.registry/official": {"status": "active", "updatedAt": "2026-11-02T10:00:00Z"}}}


def sig(**gh):
    g = {"owner": "example", "repo": "demo", "public": True, "subfolder": None, "default_branch": "main", "readme": None,
         "readme_has_setup": None, "license_file": None, "security_file": None, "changelog_file": None, "declares": None,
         "releases": 0, "archived": False, "pushed_at": "2026-11-01T00:00:00Z"}
    g.update(gh)
    return {"github": g, "packages": [{"type": "npm", "identifier": "@example/demo", "exists": True, "version_found": True,
                                       "versions": 1, "license": None, "last_release": "2026-11-01T00:00:00Z"}],
            "checked_at": "2026-12-18T00:00:00Z"}


def run(e=None, s=None):
    e, s = e or entry(), s or sig()
    r = S.evaluate(e, s)
    return r, {f["id"]: f for f in FX.fixes(e, s, r)}


def value(url):
    return parse_qs(urlparse(url).query, keep_blank_values=True)


class WhatIsOffered(unittest.TestCase):
    def test_each_missing_file_is_offered_once(self):
        r, f = run()
        self.assertEqual(r["status"]["security"], "miss")
        self.assertEqual(set(f), {"security", "versions", "license", "readme", "ownership"})
        self.assertEqual(f["readme"]["checks"], ["docs", "setup"])

    def test_nothing_without_a_public_repository_the_scan_read(self):
        for s in (sig(public=False), sig(public="unknown"), {"packages": []}, sig(owner="ex ample"), sig(repo="../x")):
            e = entry()
            self.assertEqual(FX.fixes(e, s, S.evaluate(e, s)), [], s.get("github"))

    def test_nothing_for_checks_already_met(self):
        r, f = run(s=sig(security_file="SECURITY.md", changelog_file="CHANGELOG.md", license_file="LICENSE",
                         readme="README.md", readme_bytes=900, readme_has_setup=True, declares="server.json"))
        self.assertEqual(f, {})

    def test_pending_checks_get_no_file(self):
        r, f = run(s=sig(security_file="unknown", changelog_file="unknown"))
        self.assertNotIn("security", f)
        self.assertNotIn("versions", f)

    def test_highest_gain_first_and_gain_matches_the_tips(self):
        e, s = entry(), sig()
        r = S.evaluate(e, s)
        out = FX.fixes(e, s, r)
        self.assertEqual([x["gain"] for x in out], sorted((x["gain"] for x in out), reverse=True))
        tips = {t["id"]: t["gain"] for t in r["tips"]}
        for x in out:
            self.assertEqual(x["gain"], sum(tips.get(c, 0) for c in x["checks"]))


class FilesPassTheirChecks(unittest.TestCase):
    """Each file, once in the repository, is what the scan looks for."""

    def test_readme_is_long_enough_and_has_setup(self):
        _, f = run()
        text = f["readme"]["content"]
        self.assertGreaterEqual(len(text.encode()), 300)
        self.assertTrue(SC.DOC_HINTS.search(text))
        cfg = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
        self.assertEqual(cfg, {"mcpServers": {"demo": {"command": "npx", "args": ["-y", "@example/demo"], "env": {"DEMO_TOKEN": "<your DEMO_TOKEN>"}}}})

    def test_install_section_for_a_readme_without_steps(self):
        _, f = run(s=sig(readme="docs/README.md", readme_bytes=500, readme_has_setup=False))
        x = f["install"]
        self.assertEqual((x["mode"], x["path"], x["checks"]), ("section", "docs/README.md", ["setup"]))
        self.assertTrue(SC.DOC_HINTS.search(x["content"]))
        self.assertEqual(x["github"], "https://github.com/example/demo/edit/main/docs/README.md")

    def test_server_json_declares_this_exact_name(self):
        _, f = run()
        d = json.loads(f["ownership"]["content"])
        self.assertEqual(d["name"], "com.example/demo")
        self.assertNotIn("_meta", d)
        self.assertEqual(f["ownership"]["path"], "server.json")

    def test_files_go_where_the_scan_reads_them(self):
        _, f = run(s=sig(subfolder="servers/demo"))
        self.assertEqual(f["versions"]["path"], "servers/demo/CHANGELOG.md")
        self.assertEqual(f["readme"]["path"], "servers/demo/README.md")
        self.assertEqual(f["ownership"]["path"], "servers/demo/server.json")
        self.assertEqual(f["security"]["path"], "SECURITY.md")  # read at the root as well
        self.assertEqual(f["license"]["path"], "LICENSE")

    def test_security_points_to_private_reporting(self):
        _, f = run()
        self.assertIn("https://github.com/example/demo/security/advisories/new", f["security"]["content"])

    def test_changelog_starts_at_the_current_version(self):
        _, f = run()
        self.assertIn("## [1.2.0] - 2026-11-02", f["versions"]["content"])
        _, f = run(e=entry(version="1.0<script>"))
        self.assertNotIn("<script>", f["versions"]["content"])


class OpensOnGitHub(unittest.TestCase):
    def test_new_file_opens_filled_in(self):
        _, f = run()
        u = f["security"]["github"]
        self.assertTrue(u.startswith("https://github.com/example/demo/new/main?"))
        q = value(u)
        self.assertEqual(q["filename"], ["SECURITY.md"])
        self.assertEqual(q["value"], [f["security"]["content"]])

    def test_license_opens_the_picker_without_text(self):
        _, f = run()
        x = f["license"]
        self.assertIsNone(x["content"])
        self.assertEqual(x["mode"], "picker")
        self.assertEqual(value(x["github"]), {"filename": ["LICENSE"]})

    def test_unknown_branch_still_offers_the_text(self):
        for br in ("unknown", None, "", "a b", "../x"):
            _, f = run(s=sig(default_branch=br))
            self.assertIsNone(f["security"]["github"], br)
            self.assertTrue(f["security"]["content"])

    def test_branch_with_a_slash(self):
        _, f = run(s=sig(default_branch="release/v2"))
        self.assertTrue(f["security"]["github"].startswith("https://github.com/example/demo/new/release/v2?"))

    def test_too_long_for_an_address_is_copy_only(self):
        _, f = run(e=entry(description="x" * 9000))
        self.assertIsNone(f["readme"]["github"])
        self.assertTrue(f["readme"]["content"])


class NoHiddenAddress(unittest.TestCase):
    def test_server_json_left_out_when_an_address_would_be_hidden(self):
        e = entry(packages=[], remotes=[{"type": "streamable-http", "url": "https://x.example.com/mcp?api_key=abc"}])
        _, f = run(e=e)
        self.assertNotIn("ownership", f)
        self.assertNotIn("api_key", json.dumps(list(f.values())))

    def test_config_uses_a_package_or_a_shown_endpoint(self):
        self.assertEqual(FX.config({"name": "a/b", "packages": [{"registryType": "pypi", "identifier": "demo-mcp"}]}),
                         {"mcpServers": {"b": {"command": "uvx", "args": ["demo-mcp"]}}})
        self.assertEqual(FX.config({"name": "a/b", "packages": [{"registryType": "oci", "identifier": "ghcr.io/a/b:1"}]}),
                         {"mcpServers": {"b": {"command": "docker", "args": ["run", "-i", "--rm", "ghcr.io/a/b:1"]}}})
        self.assertEqual(FX.config({"name": "a/b", "remotes": [{"type": "streamable-http", "url": "https://api.example.com/mcp"}]}),
                         {"mcpServers": {"b": {"type": "http", "url": "https://api.example.com/mcp"}}})
        self.assertIsNone(FX.config({"name": "a/b", "remotes": [{"type": "sse", "url": "https://x.example.com/sse?token=1"}]}))
        self.assertIsNone(FX.config({"name": "a/b", "packages": [{"registryType": "npm", "identifier": "a; rm -rf /"}]}))


class Words(unittest.TestCase):
    def test_no_banned_words_and_both_languages(self):
        _, f = run()
        for x in f.values():
            self.assertFalse(S.BANNED.search(x["en"] + x["zh"] + (x["content"] or "")), x["id"])
            self.assertRegex(x["zh"], r"[\u4e00-\u9fff]")
        for l in ("en", "zh"):
            p = FX.prompt("com.example/demo", "https://github.com/example/demo", "https://synthfide.com/mcp/api/com.example/demo.json", l)
            self.assertFalse(S.BANNED.search(p))
            self.assertIn("https://synthfide.com/mcp/api/com.example/demo.json", p)

    def test_page_script_offers_every_way(self):
        js = open(os.path.join(os.path.dirname(__file__), "..", "static", "mcp.js"), encoding="utf-8").read()
        for w in ("一键补齐缺少的文件", "Add the missing files in one step", "在 GitHub 上添加", "data-fx-copy", "data-fx-dl", "让智能体一次加好"):
            self.assertIn(w, js)
        self.assertIn('^https:\\/\\/github\\.com\\/', js)  # only GitHub addresses become the button


class InTheBuild(unittest.TestCase):
    def test_json_carries_fixes_and_the_prompt(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            reg, sg = os.path.join(d, "r.json"), os.path.join(d, "s.json")
            json.dump([entry()], open(reg, "w"))
            json.dump({"com.example/demo": sig()}, open(sg, "w"))
            BD.main(reg, sg, os.path.join(d, "out"), True)
            r = json.load(open(os.path.join(d, "out", "mcp", "api", "com.example", "demo.json")))
            self.assertEqual({x["id"] for x in r["fixes"]}, {"security", "versions", "license", "readme", "ownership"})
            self.assertIn("https://synthfide.com/mcp/api/com.example/demo.json", r["fix_prompt"]["en"])
            self.assertTrue(os.path.exists(os.path.join(d, "out", "mcp", "improved", "index.html")))
            self.assertEqual(json.load(open(os.path.join(d, "out", "mcp", "api", "improved.json")))["servers"], [])


if __name__ == "__main__":
    unittest.main()
