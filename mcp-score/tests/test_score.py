import json, os, re, sys, tempfile, unittest
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import score as S  # noqa: E402
import build  # noqa: E402

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def entry(name="io.github.alice/tool", repo="https://github.com/alice/tool", packages=None, remotes=None,
          website=None, status="active", updated="2026-12-01T00:00:00Z", version="1.0.0", title="Tool"):
    s = {"name": name, "title": title, "description": "d", "version": version}
    if repo:
        s["repository"] = {"url": repo, "source": "github"}
    if packages is not None:
        s["packages"] = packages
    if remotes is not None:
        s["remotes"] = remotes
    if website:
        s["websiteUrl"] = website
    return {"server": s, "_meta": {"io.modelcontextprotocol.registry/official": {"status": status, "updatedAt": updated, "publishedAt": updated}}}


def gh(**kw):
    g = {"owner": "alice", "repo": "tool", "subfolder": None, "readme": "README.md", "readme_bytes": 4000,
         "readme_has_setup": True, "license_file": "LICENSE", "security_file": "SECURITY.md",
         "changelog_file": "CHANGELOG.md", "claim": None, "archived": False, "pushed_at": "2026-12-01T00:00:00Z"}
    g.update(kw)
    return g


NPM = [{"registryType": "npm", "identifier": "tool", "version": "1.0.0"}]


def npm_sig(**kw):
    p = {"type": "npm", "identifier": "tool", "version": "1.0.0", "exists": True, "version_found": True,
         "versions": 3, "license": "MIT", "repository": "git+https://github.com/alice/tool.git",
         "last_release": "2026-12-01T00:00:00Z"}
    p.update(kw)
    return p


class Rules(unittest.TestCase):
    def ev(self, e, sig):
        return S.evaluate(e, sig, now=NOW)

    def test_complete_open_source_package_scores_100(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["score"], 100)
        self.assertEqual(r["tips"], [])

    def test_points_sum_to_100(self):
        self.assertEqual(sum(c[2] for c in S.CHECKS), 100)

    def test_ownership_required_above_80(self):
        e = entry(name="io.github.mallory/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig(repository="https://github.com/other/x")], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "miss")
        self.assertEqual(r["score"], 80)
        self.assertTrue(r["capped"])
        self.assertEqual(r["status"]["source_link"], "pass")

    def test_ownership_via_package_backlink(self):
        e = entry(name="io.github.someone-else/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "pass")

    def test_ownership_case_insensitive(self):
        e = entry(name="io.github.Alice/tool", repo="https://github.com/ALICE/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "pass")

    def test_closed_source_remote_can_reach_100(self):
        e = entry(name="com.example/mcp", repo=None, packages=[], website="https://docs.example.com/mcp",
                  remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}])
        sig = {"packages": [], "site": {"docs_ok": True, "security_txt": "https://example.com/.well-known/security.txt"}}
        r = self.ev(e, sig)
        self.assertEqual(r["kind"], "remote")
        self.assertEqual(r["status"]["license"], "na")
        self.assertEqual(r["status"]["versions"], "na")
        self.assertEqual(r["score"], 100)

    def test_unknown_is_not_a_failure(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown")})
        self.assertEqual(r["status"]["security"], "unknown")
        self.assertEqual(r["score"], 100)
        self.assertLess(r["coverage"], 1)

    def test_low_coverage_publishes_no_number(self):
        e = entry(packages=NPM)
        r = self.ev(e, None)
        self.assertIsNone(r["score"])

    def test_deprecated_and_archived(self):
        r = self.ev(entry(packages=NPM, status="deprecated"), {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["status"]["active"], "miss")
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(archived=True)})
        self.assertEqual(r["status"]["active"], "miss")

    def test_maintenance_tiers(self):
        for days, want in ((30, "pass"), (300, "partial:7"), (600, "partial:4"), (1200, "partial:2")):
            d = (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            r = self.ev(entry(packages=NPM, updated=d), {"packages": [npm_sig(last_release=d)], "github": gh(pushed_at=d)})
            self.assertEqual(r["status"]["recent"], want, days)

    def test_new_project_gets_full_maintenance(self):
        d = (NOW - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = self.ev(entry(packages=NPM, updated=d), {"packages": [npm_sig(versions=1, last_release=d)], "github": gh(changelog_file=None)})
        self.assertEqual(r["status"]["recent"], "pass")

    def test_repository_from_package_metadata(self):
        e = entry(name="io.github.alice/tool", repo=None, packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh(via="npm")})
        self.assertEqual(r["status"]["source_link"], "pass")
        self.assertEqual(r["status"]["ownership"], "pass")
        self.assertIn("npm", r["evidence"]["source_link"]["en"])

    def test_domain_namespace_matches_github_org(self):
        e = entry(name="com.alice/mcp", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig(repository=None)], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "pass")
        e = entry(name="com.mallory/mcp", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig(repository=None)], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "miss")

    def test_unreachable_repository(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(public=False, readme=None, license_file=None,
                                          security_file=None, changelog_file=None, readme_has_setup=None)})
        self.assertEqual(r["status"]["source_link"], "miss")
        self.assertIn("not publicly readable", r["evidence"]["source_link"]["en"])
        self.assertEqual(r["status"]["ownership"], "miss")

    def test_short_readme_explains_itself(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(readme_bytes=120)})
        self.assertEqual(r["status"]["docs"], "miss")
        self.assertIn("300", r["evidence"]["docs"]["en"])

    def test_missing_package_is_not_detected(self):
        r = self.ev(entry(packages=NPM), {"packages": [{"type": "npm", "identifier": "tool", "exists": False}], "github": gh()})
        self.assertEqual(r["status"]["distribution"], "miss")

    def test_unchecked_package_types_are_unknown(self):
        p = [{"registryType": "mcpb", "identifier": "https://x/y.mcpb", "version": "1"}]
        r = self.ev(entry(packages=p), {"packages": [{"type": "mcpb", "identifier": "x", "exists": "unknown"}], "github": gh()})
        self.assertEqual(r["status"]["distribution"], "unknown")
        self.assertEqual(r["status"]["version_match"], "unknown")

    def test_claim_requires_matching_name(self):
        e = entry(packages=NPM)
        self.assertTrue(self.ev(e, {"packages": [npm_sig()], "github": gh(claim={"server": "io.github.alice/tool"})})["claim"])
        self.assertFalse(self.ev(e, {"packages": [npm_sig()], "github": gh(claim={"server": "io.github.bob/x"})})["claim"])

    def test_stars_never_change_the_score(self):
        a = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=0, security_file=None)})
        b = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=99999, security_file=None)})
        self.assertEqual(a["score"], b["score"])

    def test_tips_never_exceed_100(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig(license=None, versions=1)], "github": gh(security_file=None, license_file=None, changelog_file=None)})
        self.assertLessEqual(r["score"] + sum(t["gain"] for t in r["tips"]), 101)
        self.assertTrue(all(t["en"] and t["zh"] for t in r["tips"]))


# Words that judge a project instead of describing a check result.
BANNED = re.compile(r"\b(unsafe|insecure|untrusted|untrustworthy|abandoned|dead|scam|malicious|dangerous|risky|"
                    r"bad|poor|failed|fails|failure|warning|suspicious|fake|broken)\b|不安全|不可信|已废弃|废弃|失败|危险|风险高|"
                    r"可疑|虚假|骗|差劲|劣质", re.I)


class Wording(unittest.TestCase):
    def test_labels_and_tips_are_neutral(self):
        for c in S.CHECKS:
            for text in c[3:]:
                self.assertIsNone(BANNED.search(text), text)

    def test_built_pages_are_neutral_and_bilingual(self):
        reg = [entry(packages=NPM), entry(name="io.github.bob/thin", repo="https://github.com/bob/thin", packages=NPM)]
        sig = {"io.github.alice/tool": {"packages": [npm_sig()], "github": gh()},
               "io.github.bob/thin": {"packages": [npm_sig(exists=False)], "github": gh(owner="bob", repo="thin", readme=None,
                                      license_file=None, security_file=None, changelog_file=None, readme_has_setup=None)}}
        with tempfile.TemporaryDirectory() as d:
            rp, sp = os.path.join(d, "r.json"), os.path.join(d, "s.json")
            json.dump(reg, open(rp, "w"))
            json.dump(sig, open(sp, "w"))
            build.main(rp, sp, d, True)
            texts = []
            for root, _, files in os.walk(os.path.join(d, "mcp")):
                for f in files:
                    if f.endswith((".html", ".js", ".svg")):
                        with open(os.path.join(root, f), encoding="utf-8") as fh:
                            texts.append(fh.read())
            for t in texts:
                m = BANNED.search(re.sub(r"<[^>]+>", " ", t))
                self.assertIsNone(m, m and m.group(0))
            with open(os.path.join(d, "mcp", "s", "io.github.bob/thin", "index.html"), encoding="utf-8") as fh:
                page = fh.read()
            self.assertEqual(page.count('<span lang="en">'), page.count('<span lang="zh-CN">'))
            self.assertIn("not a security audit", page)
            self.assertIn("不是安全审计", page)


if __name__ == "__main__":
    unittest.main()
