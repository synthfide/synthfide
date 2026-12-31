import json, os, re, sys, tempfile, time, unittest
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import score as S  # noqa: E402
import build  # noqa: E402

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def entry(
    name="io.github.alice/tool",
    repo="https://github.com/alice/tool",
    packages=None,
    remotes=None,
    website=None,
    status="active",
    updated="2026-12-01T00:00:00Z",
    version="1.0.0",
    title="Tool",
):
    s = {"name": name, "title": title, "description": "d", "version": version}
    if repo:
        s["repository"] = {"url": repo, "source": "github"}
    if packages is not None:
        s["packages"] = packages
    if remotes is not None:
        s["remotes"] = remotes
    if website:
        s["websiteUrl"] = website
    return {
        "server": s,
        "_meta": {
            "io.modelcontextprotocol.registry/official": {
                "status": status,
                "updatedAt": updated,
                "publishedAt": updated,
            }
        },
    }


def gh(**kw):
    g = {
        "owner": "alice",
        "repo": "tool",
        "subfolder": None,
        "readme": "README.md",
        "readme_bytes": 4000,
        "readme_has_setup": True,
        "license_file": "LICENSE",
        "security_file": "SECURITY.md",
        "changelog_file": "CHANGELOG.md",
        "claim": None,
        "archived": False,
        "pushed_at": "2026-12-01T00:00:00Z",
    }
    g.update(kw)
    return g


NPM = [{"registryType": "npm", "identifier": "tool", "version": "1.0.0"}]


def npm_sig(**kw):
    p = {
        "type": "npm",
        "identifier": "tool",
        "version": "1.0.0",
        "exists": True,
        "version_found": True,
        "versions": 3,
        "license": "MIT",
        "repository": "git+https://github.com/alice/tool.git",
        "last_release": "2026-12-01T00:00:00Z",
    }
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

    def test_no_cap_when_ownership_not_verified(self):
        e = entry(name="io.github.mallory/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig(repository="https://github.com/other/x")], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "miss")
        self.assertEqual(r["score"], 85)  # loses the 15 ownership points, nothing more
        self.assertEqual(r["status"]["source_link"], "pass")

    def test_package_backlink_alone_is_not_ownership(self):
        e = entry(name="io.github.someone-else/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "miss")

    def test_repository_declaring_the_registry_name_is_ownership(self):
        e = entry(name="com.example/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh(declares="server.json")})
        self.assertEqual(r["status"]["ownership"], "pass")

    def test_ownership_case_insensitive(self):
        e = entry(name="io.github.Alice/tool", repo="https://github.com/ALICE/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "pass")

    def test_closed_source_remote_can_reach_100(self):
        e = entry(
            name="com.example/mcp",
            repo=None,
            packages=[],
            website="https://docs.example.com/mcp",
            remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}],
        )
        sig = {
            "packages": [],
            "site": {"docs_ok": True, "security_txt": "https://example.com/.well-known/security.txt"},
        }
        r = self.ev(e, sig)
        self.assertEqual(r["kind"], "remote")
        self.assertEqual(r["status"]["license"], "na")
        self.assertEqual(r["status"]["versions"], "na")
        self.assertEqual(r["score"], 100)

    def test_unknown_is_not_counted_against_and_blocks_100(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown")})
        self.assertEqual(r["status"]["security"], "unknown")
        self.assertEqual(r["score"], 99)  # all completed checks pass, but 100 needs every check
        r2 = self.ev(
            entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown", license_file=False)}
        )
        r3 = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(license_file=False)})
        self.assertGreaterEqual(r2["score"], r3["score"] - 1)  # pending never lowers a score
        self.assertEqual(r["pending"], 5)
        self.assertNotIn("security", [t["id"] for t in r["tips"]])

    def test_ownership_lookup_failure_is_pending_not_miss(self):  # S03
        e = entry(name="com.example/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh(declares="unknown")})
        self.assertEqual(r["status"]["ownership"], "unknown")

    def test_full_score_needs_every_check(self):  # S04
        e = entry(
            name="com.example/mcp",
            repo=None,
            packages=[],
            website="https://example.com/mcp",
            remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}],
        )
        r = self.ev(e, {"packages": [], "site": {"docs_ok": "unknown", "security_txt": "unknown"}})
        self.assertLess(r["score"], 100)
        self.assertGreater(r["pending"], 0)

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
            r = self.ev(
                entry(packages=NPM, updated=d), {"packages": [npm_sig(last_release=d)], "github": gh(pushed_at=d)}
            )
            self.assertEqual(r["status"]["recent"], want, days)

    def test_new_project_gets_full_maintenance(self):
        d = (NOW - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = self.ev(
            entry(packages=NPM, updated=d),
            {"packages": [npm_sig(versions=1, last_release=d)], "github": gh(changelog_file=None)},
        )
        self.assertEqual(r["status"]["recent"], "pass")

    def test_repository_from_package_metadata(self):
        e = entry(name="io.github.alice/tool", repo=None, packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh(via="npm", declares="package.json")})
        self.assertEqual(r["status"]["source_link"], "pass")
        self.assertEqual(r["status"]["ownership"], "pass")
        self.assertIn("npm", r["evidence"]["source_link"]["en"])

    def test_same_name_org_is_not_ownership(self):  # S01
        for ns in ("com.alice", "dev.alice", "xyz.alice"):
            r = self.ev(entry(name=ns + "/mcp", packages=NPM), {"packages": [npm_sig(repository=None)], "github": gh()})
            self.assertEqual(r["status"]["ownership"], "miss", ns)

    def test_domain_host_match_only_for_service_endpoint(self):
        e = entry(name="com.example/tool", packages=NPM, website="https://example.com")
        r = self.ev(e, {"packages": [npm_sig(repository=None)], "github": gh()})
        self.assertEqual(r["status"]["ownership"], "miss")  # a website does not prove the source repository

    def test_uncorroborated_package_repository_is_not_used(self):  # S02
        e = entry(name="io.github.x/tool", repo=None, packages=NPM)
        sig = {
            "packages": [npm_sig(repository="https://github.com/famous/project")],
            "github_candidate": {"owner": "famous", "repo": "project", "via": "npm", "declares": None},
        }
        r = self.ev(e, sig)
        self.assertEqual(r["status"]["source_link"], "miss")
        self.assertEqual(r["status"]["docs"], "miss")
        self.assertIn("does not yet declare", r["evidence"]["source_link"]["en"])

    def test_unreachable_repository(self):
        r = self.ev(
            entry(packages=NPM),
            {
                "packages": [npm_sig()],
                "github": gh(
                    public=False,
                    readme=None,
                    license_file=None,
                    security_file=None,
                    changelog_file=None,
                    readme_has_setup=None,
                ),
            },
        )
        self.assertEqual(r["status"]["source_link"], "miss")
        self.assertIn("not publicly readable", r["evidence"]["source_link"]["en"])
        self.assertEqual(r["status"]["ownership"], "miss")

    def test_short_readme_explains_itself(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(readme_bytes=100)})
        self.assertEqual(r["status"]["docs"], "miss")
        self.assertIn("300", r["evidence"]["docs"]["en"])

    def test_missing_package_is_not_detected(self):
        r = self.ev(
            entry(packages=NPM), {"packages": [{"type": "npm", "identifier": "tool", "exists": False}], "github": gh()}
        )
        self.assertEqual(r["status"]["distribution"], "miss")

    def test_unchecked_package_types_are_unknown(self):
        p = [{"registryType": "mcpb", "identifier": "https://x/y.mcpb", "version": "1"}]
        r = self.ev(
            entry(packages=p), {"packages": [{"type": "mcpb", "identifier": "x", "exists": "unknown"}], "github": gh()}
        )
        self.assertEqual(r["status"]["distribution"], "unknown")
        self.assertEqual(r["status"]["version_match"], "unknown")

    def test_claim_never_changes_score(self):
        a = self.ev(
            entry(packages=NPM), {"packages": [npm_sig()], "github": gh(claim={"server": "io.github.alice/tool"})}
        )
        b = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(a["score"], b["score"])

    def test_stars_never_change_the_score(self):
        a = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=0, security_file=None)})
        b = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=99999, security_file=None)})
        self.assertEqual(a["score"], b["score"])

    def test_tips_never_exceed_100(self):
        r = self.ev(
            entry(packages=NPM),
            {
                "packages": [npm_sig(license=None, versions=1)],
                "github": gh(security_file=None, license_file=None, changelog_file=None),
            },
        )
        self.assertLessEqual(r["score"] + sum(t["gain"] for t in r["tips"]), 101)
        self.assertTrue(all(t["en"] and t["zh"] for t in r["tips"]))


import claims as C  # noqa: E402


class Claims(unittest.TestCase):
    def sig(self, owner="alice", repo="tool", claim=None, fork=False, repo_id=1, owner_id=10, **kw):
        return {
            "packages": [],
            "github": gh(owner=owner, repo=repo, claim=claim, fork=fork, repo_id=repo_id, owner_id=owner_id, **kw),
        }

    def test_claim_needs_exact_name_in_listed_repo(self):  # C07
        L = C.update(
            {},
            ["io.github.alice/tool", "io.github.bob/x"],
            {
                "io.github.alice/tool": self.sig(claim={"server": "io.github.alice/tool"}),
                "io.github.bob/x": self.sig(owner="bob", repo="x", repo_id=2, owner_id=20),
            },
        )
        self.assertTrue(L["io.github.alice/tool"]["active"])
        self.assertNotIn("io.github.bob/x", L)

    def test_wrong_name_and_wildcard_do_not_claim(self):  # C08
        L = C.update(
            {},
            ["a/1", "a/2"],
            {"a/1": self.sig(claim={"server": "a/other"}), "a/2": self.sig(claim={"servers": ["a/*"]})},
        )
        self.assertEqual(L, {})

    def test_fork_and_missing_metadata_do_not_claim(self):  # C01, C02
        n = "io.github.alice/tool"
        self.assertEqual(C.update({}, [n], {n: self.sig(claim={"server": n}, fork=True)}), {})
        self.assertEqual(C.update({}, [n], {n: self.sig(claim={"server": n}, fork=None, repo_id=None)}), {})

    def test_package_metadata_repository_cannot_claim(self):  # C09
        n = "io.github.alice/tool"
        self.assertEqual(C.update({}, [n], {n: self.sig(claim={"server": n}, via="npm")}), {})

    def test_rename_keeps_claim_transfer_suspends(self):  # C03, C04, C05
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self.sig(claim={"server": n})}, now="2026-12-01T00:00:00Z")
        C.update(L, [n], {n: self.sig(repo="tool-renamed", claim={"server": n})}, now="2026-12-02T00:00:00Z")
        self.assertTrue(L[n]["active"])
        C.update(L, [n], {n: self.sig(claim={"server": n}, owner_id=99)}, now="2026-12-03T00:00:00Z")
        self.assertFalse(L[n]["active"])
        self.assertEqual(L[n]["ended_why"], "identity changed")
        L2 = C.update({}, [n], {n: self.sig(claim={"server": n})}, now="2026-12-01T00:00:00Z")
        C.update(
            L2, [n], {n: self.sig(claim={"server": n}, repo_id=777)}, now="2026-12-02T00:00:00Z"
        )  # deleted and re-created
        self.assertFalse(L2[n]["active"])

    def test_one_file_can_list_several_servers(self):
        doc = {"servers": ["io.github.alice/a", "io.github.alice/b"]}
        L = C.update(
            {},
            ["io.github.alice/a", "io.github.alice/b"],
            {"io.github.alice/a": self.sig(claim=doc), "io.github.alice/b": self.sig(claim=doc)},
        )
        self.assertEqual(sorted(n for n, r in L.items() if r["active"]), ["io.github.alice/a", "io.github.alice/b"])

    def test_lapse_after_two_missing_scans_and_renew(self):  # C11
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self.sig(claim={"server": n})}, now="2026-12-01T00:00:00Z")
        C.update(L, [n], {n: self.sig()}, now="2026-12-02T00:00:00Z")
        self.assertTrue(L[n]["active"])
        C.update(L, [n], {n: self.sig(claim="unknown")}, now="2026-12-03T00:00:00Z")
        self.assertTrue(L[n]["active"])  # network trouble never counts as missing
        C.update(L, [n], {n: self.sig()}, now="2026-12-04T00:00:00Z")
        self.assertFalse(L[n]["active"])
        C.update(L, [n], {n: self.sig(claim={"server": n})}, now="2026-12-05T00:00:00Z")
        self.assertTrue(L[n]["active"])
        self.assertEqual(L[n]["first_verified"], "2026-12-01T00:00:00Z")

    def test_removing_the_entry_withdraws_at_once(self):  # C12
        n = "io.github.alice/tool"
        L = C.update(
            {},
            [n, "io.github.alice/other"],
            {
                n: self.sig(claim={"servers": [n, "io.github.alice/other"]}),
                "io.github.alice/other": self.sig(claim={"servers": [n, "io.github.alice/other"]}),
            },
            now="2026-12-01T00:00:00Z",
        )
        C.update(L, [n], {n: self.sig(claim={"servers": ["io.github.alice/other"]})}, now="2026-12-01T06:00:00Z")
        self.assertFalse(L[n]["active"])
        self.assertEqual(L[n]["ended_why"], "withdrawn")

    def test_two_missing_scans_must_be_20_hours_apart(self):  # C14
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self.sig(claim={"server": n})}, now="2026-12-01T00:00:00Z")
        C.update(L, [n], {n: self.sig()}, now="2026-12-02T00:00:00Z")
        C.update(L, [n], {n: self.sig()}, now="2026-12-02T01:00:00Z")
        self.assertTrue(L[n]["active"])
        C.update(L, [n], {n: self.sig()}, now="2026-12-02T21:00:00Z")
        self.assertFalse(L[n]["active"])

    def test_registry_pointing_to_another_repo_ends_claim(self):  # C06
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self.sig(claim={"server": n})}, now="2026-12-01T00:00:00Z")
        C.update(L, [n], {n: self.sig(repo="other", repo_id=7, claim={"server": n})}, now="2026-12-02T00:00:00Z")
        self.assertFalse(L[n]["active"])

    def build_with(self, ledger, names, sigs):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg = [entry(name=n, packages=NPM) for n in names]
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump({n: dict(s, packages=[npm_sig()]) for n, s in sigs.items()}, open(os.path.join(d, "s.json"), "w"))
        json.dump(ledger, open(os.path.join(d, "c.json"), "w"))
        build.main(
            os.path.join(d, "r.json"),
            os.path.join(d, "s.json"),
            os.path.join(d, "out"),
            False,
            os.path.join(d, "c.json"),
        )
        rd = lambda p: open(os.path.join(d, "out", "mcp", p), encoding="utf-8").read()
        return rd

    def test_early_label_page_and_counter(self):
        n = "io.github.alice/tool"
        sigs = {n: self.sig(claim={"server": n})}
        L = C.update({}, [n], sigs)
        rd = self.build_with(L, [n], sigs)
        self.assertIn("早期认领", rd(f"s/{n}/index.html"))
        e = json.loads(rd("api/early.json"))
        self.assertEqual((e["limit"], e["claimed"], e["remaining"], e["full"]), (500, 1, 499, False))
        self.assertEqual(e["servers"][0]["name"], n)
        page = rd("early/index.html")
        self.assertIn(n, page)
        self.assertIn("怎么领", page)
        self.assertNotIn("折扣", page + rd("index.html"))
        self.assertNotIn("discount", (page + rd("index.html")).lower())

    def test_full_closes_offer_and_places_never_reopen(self):
        old = C.EARLY_LIMIT
        C.EARLY_LIMIT = 2
        try:
            names = [f"io.github.u{i}/s" for i in range(3)]
            sigs = {
                n: self.sig(owner=f"u{i}", repo="s", repo_id=i + 1, owner_id=100 + i, claim={"server": n})
                for i, n in enumerate(names)
            }
            L = C.update({}, names[:2], sigs, now="2026-12-01T00:00:00Z")
            C.update(
                L,
                names[:1],
                {names[0]: self.sig(owner="u0", repo="s", repo_id=1, owner_id=100, claim={"servers": []})},
                now="2026-12-02T00:00:00Z",
            )
            C.update(L, names, sigs, now="2026-12-03T00:00:00Z")
            self.assertFalse(L[names[2]].get("early"))  # the freed place is not reopened
            e = C.early_status(L)
            self.assertTrue(e["full"])
            self.assertEqual(e["remaining"], 0)
            rd = self.build_with(L, names, sigs)
            page = rd("early/index.html")
            self.assertIn("名额已全部领完", page)
            self.assertNotIn("怎么领", page)
            self.assertIn("已全部领完", rd("index.html"))
        finally:
            C.EARLY_LIMIT = old

    def test_early_eligibility_and_dedup(self):  # first-500 rules
        mk = lambda i, owner_id, repo_id: self.sig(
            owner=f"o{owner_id}",
            repo=f"r{i}",
            repo_id=repo_id,
            owner_id=owner_id,
            claim={"server": f"io.github.o{owner_id}/s{i}"},
        )
        names = {
            "io.github.o1/s1": mk(1, 1, 11),
            "io.github.o1/s0": mk(0, 1, 10),  # same owner: alphabetically first wins
            "io.github.o2/s2": mk(2, 2, 20),
            "io.github.o3/s3": mk(3, 3, 30),  # o3 is deprecated in the Registry
            "io.github.o4/s4": mk(4, 4, 40),
        }  # o4 joined the Registry after launch
        snap = {
            "taken_at": "2026-12-01T00:00:00Z",
            "names": ["io.github.o1/s1", "io.github.o1/s0", "io.github.o2/s2", "io.github.o3/s3"],
        }
        active = set(names) - {"io.github.o3/s3"}
        L = C.update({}, list(names), names, now="2026-12-02T00:00:00Z", eligible=snap, active=active)
        early = sorted(n for n, r in L.items() if r.get("early"))
        self.assertEqual(early, ["io.github.o1/s0", "io.github.o2/s2"])
        self.assertEqual(C.early_status(L, datetime(2026, 12, 2, tzinfo=timezone.utc))["awarded_total"], 2)

    def test_domains_count_by_registrable_domain(self):
        self.assertEqual(C.registrable("api.example.com"), "example.com")
        self.assertEqual(C.registrable("mcp.example.co.uk"), "example.co.uk")
        self.assertEqual(C.registrable("foo.vercel.app"), "foo.vercel.app")
        psl = ({"com", "uk", "co.uk", "vercel.app", "app"}, set(), set())
        self.assertEqual(C.registrable("a.b.example.co.uk", psl), "example.co.uk")
        self.assertEqual(C.registrable("x.foo.vercel.app", psl), "foo.vercel.app")
        recs = {
            "com.example.api/a": {"kind": "domain", "owner": "domain:api.example.com"},
            "com.example.mcp/b": {"kind": "domain", "owner": "domain:mcp.example.com"},
        }
        self.assertEqual(len({C.owner_key(r) for r in recs.values()}), 1)

    def test_no_settlement_on_incomplete_run(self):
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self.sig(claim={"server": n})}, settle=False)
        self.assertTrue(L[n]["active"])
        self.assertFalse(L[n].get("early"))

    def test_stale_claim_is_not_shown(self):  # C13
        rec = {"active": True, "last_verified": "2026-12-10T00:00:00Z"}
        self.assertTrue(C.shown(rec, datetime(2026, 12, 12, tzinfo=timezone.utc)))
        self.assertFalse(C.shown(rec, datetime(2026, 12, 14, tzinfo=timezone.utc)))

    def test_early_claim_one_per_owner_and_lost_for_good(self):  # C16
        names = [f"io.github.big/s{i}" for i in range(8)] + [f"io.github.u{i}/s" for i in range(3)]
        sigs = {
            n: self.sig(
                owner=n.split("/")[0][10:],
                repo="r",
                repo_id=hash(n) % 10**6,
                owner_id=(1 if "big" in n else 100 + int(n[11])),
                claim={"server": n},
            )
            for n in names
        }
        L = C.update({}, names, sigs)
        early = [n for n, r in L.items() if r.get("early")]
        self.assertEqual(sum(1 for n in early if n.startswith("io.github.big/")), 1)
        self.assertEqual(len(early), 4)
        self.assertEqual(len([r for r in L.values() if r["active"]]), 11)  # everyone is still claimed
        big = next(n for n in early if "big" in n)
        C._end(L[big], "x", "file removed")
        C.update(L, names, sigs)
        self.assertFalse(L[big].get("early"))

    def test_domain_claim_for_hosted_server(self):
        n = "com.example/mcp"
        sig = {
            "packages": [],
            "site": {
                "claim_domain": "example.com",
                "claim_url": "https://example.com/.well-known/synthfide.json",
                "claim": {"server": n},
            },
        }
        L = C.update({}, [n], {n: sig})
        self.assertEqual(L[n]["owner"], "domain:example.com")


class ScanSafety(unittest.TestCase):
    def test_private_and_metadata_addresses_are_refused(self):
        import scan

        for u in (
            "https://169.254.169.254/latest/meta-data",
            "https://127.0.0.1/",
            "https://10.0.0.1/",
            "http://example.com/",
        ):
            self.assertEqual(scan.http(u)[0], 403, u)

    def test_special_addresses_are_not_public(self):
        import scan

        for h in ("::ffff:127.0.0.1", "::1", "fe80::1", "fc00::1", "100.64.0.1", "0.0.0.0", "224.0.0.1"):
            self.assertFalse(scan.public_host(h), h)

    def test_connection_goes_to_the_checked_address(self):  # DNS rebinding
        import scan, socket
        from unittest import mock

        conn = scan._PinnedHTTPSConnection("rebind.example", 443, timeout=5)
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with (
            mock.patch.dict(os.environ, {"SYNTHFIDE_PROXY_RESOLVES": ""}),
            mock.patch.object(scan._socket, "getaddrinfo", return_value=answer),
            mock.patch.object(scan._socket, "socket") as sock,
        ):
            with self.assertRaises(OSError):
                conn.connect()
            sock.assert_not_called()

    def test_security_txt_needs_contact_and_future_expiry(self):  # S08
        import scan

        self.assertTrue(scan.security_txt_ok(b"Contact: mailto:sec@example.com\nExpires: 2099-01-01T00:00:00Z\n"))
        self.assertFalse(scan.security_txt_ok(b"Contact: mailto:sec@example.com\nExpires: 2020-01-01T00:00:00Z\n"))
        self.assertFalse(scan.security_txt_ok(b"<html>Not found</html>"))


# Words that judge a project instead of describing a check result.
BANNED = S.BANNED  # one list, shared with the audit


class Wording(unittest.TestCase):
    def test_labels_and_tips_are_neutral(self):
        for c in S.CHECKS:
            for text in c[3:]:
                self.assertIsNone(BANNED.search(text), text)

    def test_built_pages_are_neutral_and_bilingual(self):
        reg = [entry(packages=NPM), entry(name="io.github.bob/thin", repo="https://github.com/bob/thin", packages=NPM)]
        sig = {
            "io.github.alice/tool": {"packages": [npm_sig()], "github": gh()},
            "io.github.bob/thin": {
                "packages": [npm_sig(exists=False)],
                "github": gh(
                    owner="bob",
                    repo="thin",
                    readme=None,
                    license_file=None,
                    security_file=None,
                    changelog_file=None,
                    readme_has_setup=None,
                ),
            },
        }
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


import history as Hs  # noqa: E402


class History(unittest.TestCase):
    NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)

    def setUp(self):
        self.d = self.enterContext(tempfile.TemporaryDirectory())
        self.reg = [entry(packages=NPM)]
        self.sig = {"io.github.alice/tool": {"github": gh(), "packages": [npm_sig()]}}

    def test_chain_and_events(self):
        Hs.update(self.d, self.reg, self.sig, "2026-12-03", self.NOW)
        self.sig["io.github.alice/tool"]["github"]["security_file"] = None
        Hs.update(self.d, self.reg, self.sig, "2026-12-10", self.NOW)
        self.assertEqual(Hs.verify(self.d), [])
        types = [e["type"] for e in Hs.events_by_server(self.d)["io.github.alice/tool"]]
        self.assertEqual(types, ["first_seen", "score_changed", "check_changed"])
        self.assertLess(Hs.context(self.d)["io.github.alice/tool"]["delta"], 0)

    def test_same_day_runs_once(self):
        Hs.update(self.d, self.reg, self.sig, "2026-12-03", self.NOW)
        self.assertTrue(Hs.update(self.d, self.reg, self.sig, "2026-12-03", self.NOW).get("skipped"))

    def test_tampered_past_day_is_detected(self):
        import gzip

        Hs.update(self.d, self.reg, self.sig, "2026-12-03", self.NOW)
        Hs.update(self.d, self.reg, self.sig, "2026-12-04", self.NOW)
        with gzip.open(os.path.join(self.d, "snapshots", "2026-12-03.json.gz"), "wb") as f:
            f.write(b'{"servers":{}}')
        self.assertTrue(any("2026-12-03" in p for p in Hs.verify(self.d)))

    def test_no_delta_without_week_of_history(self):
        Hs.update(self.d, self.reg, self.sig, "2026-12-09", self.NOW)
        self.assertIsNone(Hs.context(self.d)["io.github.alice/tool"]["delta"])

    def test_context_streak_and_delta(self):
        for d in ("2026-12-01", "2026-12-02", "2026-12-08"):
            Hs.update(self.d, self.reg, self.sig, d, self.NOW)
        c = Hs.context(self.d)["io.github.alice/tool"]
        self.assertEqual(c["delta"], 0)
        self.assertEqual(c["streak"], 1)  # days 3-7 missing, so the run of daily 100s is one day


class Cards(unittest.TestCase):
    def base(self, **kw):
        r = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        r.update(kw)
        return r

    def test_pending_score_has_no_number_or_tier(self):
        import card

        d = card.card_data(self.base(score=None, pending=25), "en", {"scores": [50, 90]})
        self.assertIsNone(d["score"])
        self.assertIsNone(d["tier"])
        self.assertIsNone(d["pct"])

    def test_tiers_follow_public_thresholds(self):
        for sc, want in [
            (100, "platinum"),
            (98, "platinum"),
            (97, "gold"),
            (90, "gold"),
            (89, "silver"),
            (80, "silver"),
            (79, "bronze"),
            (60, "bronze"),
            (59, "starter"),
            (0, "starter"),
        ]:
            self.assertEqual(S.tier(sc), want, sc)
        self.assertEqual(S.tier(100, 30), "diamond")
        self.assertEqual(S.tier(100, 29), "platinum")
        self.assertEqual(S.tier(99, 30), "platinum")

    def test_percentile_counts_only_strictly_lower_scores(self):
        import card

        self.assertEqual(card.percentile(90, [50, 90, 90, 100]), 25)
        self.assertEqual(card.percentile(100, [100, 100]), 0)

    def test_points_available_come_from_tips(self):
        import card

        r = self.base(score=80, tips=[{"gain": 5}, {"gain": 6}])
        self.assertEqual(card.gain(r), 11)
        r = self.base(score=97, tips=[{"gain": 5}])
        self.assertEqual(card.gain(r), 3)

    def test_groups_and_initials(self):
        import card

        self.assertEqual(card.card_data(self.base(), "en")["groups"], [True, True, True, True])
        self.assertEqual(card.initials({"name": "x/y", "title": "GitHub"}), "GH")
        self.assertEqual(card.initials({"name": "x/y", "title": "Condux error monitoring"}), "CE")

    def test_scene_shows_the_tier_and_lights_one_moon_per_complete_group(self):
        import card
        from PIL import ImageChops, ImageStat

        tiers = ("diamond", "platinum", "gold", "silver", "bronze", "starter", "pending")
        for t in tiers:
            dark = card.scene(t, (False,) * 4)
            self.assertEqual(dark.size, (1200, 630))
            boxes = [
                ImageChops.difference(dark, card.scene(t, tuple(i == k for i in range(4)))).getbbox() for k in range(4)
            ]
            self.assertNotIn(None, boxes, t)
            lit = card.scene(t, (True,) * 4)
            for box in boxes:  # a complete group is brighter, on the pending card too
                self.assertGreater(
                    ImageStat.Stat(lit.crop(box).convert("L")).mean[0],
                    ImageStat.Stat(dark.crop(box).convert("L")).mean[0] + 5,
                    t,
                )
            self.assertEqual(
                [b[0] for b in boxes], sorted(b[0] for b in boxes)
            )  # left to right, in the order of the groups
            self.assertGreater(min(b[0] for b in boxes), 560)  # never behind the text
        self.assertEqual(len({card.scene(t, (True,) * 4).tobytes() for t in tiers}), 7)

    def test_tier_names_are_the_same_everywhere(self):  # the page script and the MCP tools keep their own copy
        import card

        root = os.path.dirname(os.path.dirname(HERE))
        search = open(os.path.join(root, "assets", "search.js"), encoding="utf-8").read()
        tools = open(os.path.join(root, "mcp-server", "src", "tools.ts"), encoding="utf-8").read()
        for t, (en, zh) in card.TIER_NAME.items():
            if t != "pending":
                self.assertIn(f'{t}:tr("{en}","{zh}")', search)
                self.assertIn(f'{t}: ["{en}", "{zh}"]', tools)

    def test_every_card_variant_composes_under_100kb(self):
        import card
        from PIL import Image

        d = self.enterContext(tempfile.TemporaryDirectory())
        base = card.card_data(self.base(), "en", {"scores": [10, 50, 95], "early_no": 7})
        for lang in ("en", "zh"):
            for sc, tier, streak in [
                (100, "diamond", 30),
                (100, "platinum", 3),
                (95, "gold", None),
                (85, "silver", None),
                (70, "bronze", None),
                (20, "starter", None),
                (None, None, None),
            ]:
                x = dict(
                    base,
                    lang=lang,
                    score=sc,
                    tier=tier,
                    streak=streak,
                    delta=-2,
                    title="标题 " * 40,
                    name="a/" + "b" * 120,
                )
                out = os.path.join(d, f"{lang}-{tier}.jpg")
                self.assertLessEqual(card.compose(x, out), 100_000)
                self.assertEqual(Image.open(out).size, (1200, 630))

    def test_card_text_is_bilingual_and_says_not_security(self):
        import card

        self.assertIn("not a security certification", card.TXT["en"]["brand"])
        self.assertIn("不构成安全认证", card.TXT["zh"]["brand"])
        for lang in ("en", "zh"):
            self.assertIsNone(BANNED.search(" ".join(card.TXT[lang].values())))


class CardDrawing(unittest.TestCase):
    """The fast card drawing must say exactly what the data says.
    Pixel comparison with the accepted reference cards: verify_cards.py golden."""

    def draw(self, **kw):
        import card

        d = card.card_data(
            S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file=None)}, now=NOW), "en"
        )
        d.update(kw)
        calls = []
        real = card.draw_text

        def spy(img, x, top, text, *a, **k):
            calls.append((text, x, top))
            return real(img, x, top, text, *a, **k)

        card.draw_text = spy
        try:
            card.compose(d, os.path.join(self.enterContext(tempfile.TemporaryDirectory()), "c.jpg"))
        finally:
            card.draw_text = real
        return d, {c[0]: c[1:] for c in calls}

    def test_every_value_on_the_card_comes_from_the_data(self):
        d, drawn = self.draw(early_no=37, delta=5, pct=77)
        for want in (
            d["title"],
            d["name"],
            str(d["score"]),
            "GOLD · SUN",
            "77%",
            "▲ 5",
            f"{d['passed']}/{d['total']}",
            "synthfide",
            "EARLY CLAIM · #037",
        ):
            self.assertIn(want, drawn, want)

    def test_footer_sits_lower_without_early_claim_label(self):  # was 3-4 px too high (found by the browser comparison)
        _, with_pill = self.draw(early_no=1)
        _, without = self.draw(early_no=None)
        self.assertEqual(without["synthfide"][1] - with_pill["synthfide"][1], 4)
        _, zh_pill = self.draw(early_no=1, lang="zh")
        _, zh = self.draw(early_no=None, lang="zh")
        self.assertEqual(zh["synthfide"][1] - zh_pill["synthfide"][1], 3)

    def test_kerning_survives_letter_spacing(self):  # "LW" was drawn without its kerning pair
        import card
        from PIL import Image, ImageDraw

        xs = []
        real = ImageDraw.ImageDraw.text
        ImageDraw.ImageDraw.text = lambda self_, xy, ch, **k: xs.append((ch, xy[0]))
        try:
            card.draw_text(Image.new("RGB", (200, 50)), 0, 0, "LW", 24, 650, "#ffffff", track=-0.6)
        finally:
            ImageDraw.ImageDraw.text = real
        f = card._font(24, 650)
        self.assertAlmostEqual(dict(xs)["W"], card._len(f, "LW") - card._len(f, "W") - 0.6, places=3)

    def test_joined_scripts_are_drawn_as_one_shaped_run(self):  # Bengali letters were drawn one by one, unshaped
        import card
        from PIL import Image, ImageDraw

        runs = []
        real = ImageDraw.ImageDraw.text
        ImageDraw.ImageDraw.text = lambda self_, xy, s, **k: runs.append(s)
        try:
            card.draw_text(Image.new("RGB", (400, 50)), 0, 0, "অসমীয়া", 24, 650, "#ffffff", track=-0.6)
        finally:
            ImageDraw.ImageDraw.text = real
        self.assertEqual(runs, ["অসমীয়া"])
        self.assertTrue(card._shaped("অসমীয়া"))
        self.assertTrue(card._shaped("مرحبا"))
        self.assertFalse(card._shaped("Tool"))
        self.assertFalse(card._shaped("天气"))

    def test_each_character_gets_a_font_that_has_it(self):  # a CJK font drew Bengali as empty boxes
        import card
        import verify_cards

        for text in ("Asomiya (অসমীয়া)", "天气查询助手", "مرحبا", "हिन्दी"):
            for f, run in card._runs(text, 24, 650, False):
                path = getattr(f, "path", "")
                for ch in run:
                    if not path.endswith(".woff2") and card._file_has_any(ch):
                        self.assertTrue(card._file_has(path, ch), (text, ch, path))
        d = {"title": "Tool", "name": "io.github.alice/tool", "lang": "zh"}
        self.assertEqual(
            verify_cards.missing_glyphs(d),
            []
            if card._file_has_any("透")
            else sorted(
                set("".join(card.TXT["zh"].values()))
                - {c for c in "".join(card.TXT["zh"].values()) if card._has(c, False)}
            ),
        )

    def test_card_checks_run_before_publishing(self):
        for wf in ("mcp-score.yml", "mcp-score-dryrun.yml"):
            src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), ".github", "workflows", wf)).read()
            self.assertIn("verify_cards.py golden", src)
            self.assertIn("verify_cards.py site", src)
            self.assertIn("fonts-noto-core", src)

    def test_pixel_comparison_catches_moved_missing_and_changed_blocks(self):
        import verify_cards as V
        from PIL import Image, ImageChops

        ref = os.path.join(HERE, "golden", "00.jpg")
        d = self.enterContext(tempfile.TemporaryDirectory())
        im = Image.open(ref).convert("RGB")
        self.assertEqual(V.compare(ref, ref), [])
        moved = im.copy()
        moved.paste(im.crop((130, 55, 640, 112)), (130, 58))
        moved.save(os.path.join(d, "m.jpg"), quality=95)
        self.assertTrue(any(p.startswith(("title", "name")) for p in V.compare(ref, os.path.join(d, "m.jpg"))))
        gone = im.copy()
        gone.paste(im.crop((700, 560, 1100, 604)), (64, 560))
        gone.save(os.path.join(d, "g.jpg"), quality=95)
        self.assertTrue(any(p.startswith("footer") for p in V.compare(ref, os.path.join(d, "g.jpg"))))
        num = im.copy()
        num.paste(im.crop((700, 180, 900, 400)), (240, 180))
        num.save(os.path.join(d, "n.jpg"), quality=95)
        self.assertTrue(any(p.startswith("number") for p in V.compare(ref, os.path.join(d, "n.jpg"))))

    def test_site_check_fails_when_no_card_was_made(self):
        import verify_cards as V

        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump([], open(os.path.join(d, "cards.json"), "w"))
        self.assertTrue(V.site(d))

    def test_reference_cards_cover_every_tier_and_both_languages(self):
        items = json.load(open(os.path.join(HERE, "golden", "cards.json"), encoding="utf-8"))
        self.assertEqual(
            {(i["tier"], i["lang"]) for i in items},
            {
                (t, l)
                for t in ("diamond", "platinum", "gold", "silver", "bronze", "starter", None)
                for l in ("en", "zh")
            },
        )
        for i in range(len(items)):
            self.assertLessEqual(os.path.getsize(os.path.join(HERE, "golden", f"{i:02d}.jpg")), 100_000)


class Regressions(unittest.TestCase):
    """One test per problem found and fixed before launch, so none can come back unnoticed."""

    def _patch(self, mod, **kw):
        old = {k: getattr(mod, k) for k in kw}
        for k, v in kw.items():
            setattr(mod, k, v)
        self.addCleanup(lambda: [setattr(mod, k, v) for k, v in old.items()])

    def test_docs_page_must_mention_mcp(self):  # a generic landing page used to count as MCP documentation
        import scan

        self._patch(scan, http=lambda url, **k: (200, b"<html>Welcome to our product</html>"))
        self.assertFalse(scan.site_signals({"websiteUrl": "https://example.com/", "remotes": []})["docs_ok"])
        self._patch(scan, http=lambda url, **k: (200, b"<html>Add our MCP server to Claude</html>"))
        self.assertTrue(scan.site_signals({"websiteUrl": "https://example.com/", "remotes": []})["docs_ok"])

    def test_security_policy_spellings(self):  # SECURITY.MD (upper-case extension) was missed
        import scan

        self._patch(scan, repo_tree=lambda o, r: ("abc", {"README.md", "SECURITY.MD", "LICENSE"}))
        self._patch(scan, http=lambda url, **k: (200, b"# Tool\nnpx tool"), get_json=lambda url, **k: None)
        self.assertEqual(scan.github_signals("a", "b", None, False, "io.github.a/b")["security_file"], "SECURITY.MD")

    def test_private_repository_is_not_probed_file_by_file(self):  # used to send dozens of requests per missing repo
        import scan

        calls = []
        self._patch(
            scan,
            repo_tree=lambda o, r: None,
            http=lambda url, **k: calls.append(url) or (404, b""),
            get_json=lambda url, **k: calls.append(url),
        )
        s = scan.github_signals("a", "gone", None, False, "io.github.a/gone")
        self.assertEqual(calls, [])
        self.assertFalse(s["public"])
        self.assertIsNone(s["readme"])

    def test_network_trouble_is_unknown_not_missing(self):
        import scan

        self._patch(
            scan,
            repo_tree=lambda o, r: scan.UNKNOWN,
            http=lambda url, **k: (0, b""),
            get_json=lambda url, **k: scan.UNKNOWN,
        )
        s = scan.github_signals("a", "b", None, False, "io.github.a/b")
        self.assertEqual((s["readme"], s["license_file"], s["claim"]), (scan.UNKNOWN,) * 3)

    def test_pending_points_never_lower_a_score(self):  # pending checks used to count as 0
        full = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        part = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown")})
        self.assertGreaterEqual(part["score"], full["score"] - 1)  # at most capped at 99, never dragged down
        self.assertLessEqual(part["score"], 99)

    def test_audit_flags_100_with_pending_checks(self):  # replaced the retired 80-point cap invariant
        import audit

        r = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(audit.invariants([r]), [])
        self.assertTrue(audit.invariants([dict(r, score=100, pending=5)]))

    def test_audit_workflow_rebases_before_pushing(self):  # two audit runs used to collide on push
        wf = open(
            os.path.join(os.path.dirname(HERE), "..", ".github", "workflows", "mcp-score-audit.yml"), encoding="utf-8"
        ).read()
        self.assertRegex(wf, r"git pull[^\n]*--rebase[^\n]*&& git push")

    def test_site_script_has_no_undefined_lang_helper(self):  # mcp.js called lang() outside its scope
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js"), encoding="utf-8").read()
        page = js[
            js.index('var sec=document.querySelector(".srv")') :
        ]  # server-page script: lang() is not in scope there
        self.assertNotRegex(page, r"(?<![\w.])lang\(\)")

    def test_semi_transparent_card_text_is_blended(self):  # card text alpha was ignored on RGB pictures
        import card
        from PIL import Image

        img = Image.new("RGB", (300, 60), (0, 0, 0))
        card.draw_text(img, 5, 5, "MMMM", 40, 700, "#ffffff", alpha=0.5)
        self.assertLess(max(p[0] for p in img.getdata()), 140)
        self.assertGreater(max(p[0] for p in img.getdata()), 110)  # drawn, at about half brightness

    def test_card_digits_are_tabular(self):  # proportional digits made card numbers wider than the design
        import card

        if card.tnum() is None:
            self.skipTest("Raqm layout engine not installed")
        self.assertAlmostEqual(card.text_width("95", 250, 700, -18.75), 280.5, delta=1)

    def test_early_claim_numbers_follow_award_order(self):
        sig = lambda o, i: {
            "github": gh(
                owner=o,
                repo="r",
                claim={"server": f"io.github.{o}/r"},
                repo_id=i,
                owner_id=1000 + i,
                fork=False,
                full_name=f"{o}/r",
            )
        }
        names = [f"io.github.o{i}/r" for i in range(5)]
        L = C.update({}, names, {n: sig(f"o{i}", i + 1) for i, n in enumerate(names)})
        won = [n for _, n in sorted((r["early_no"], n) for n, r in L.items() if r.get("early"))]
        # the published rule, computed independently: one batch, owners ordered by SHA-256 of their key
        import hashlib

        want = sorted(
            names,
            key=lambda n: hashlib.sha256(
                f"synthfide-early-claim-v1|github:{1000 + int(n.split('.o')[1][0]) + 1}".encode()
            ).hexdigest(),
        )
        self.assertEqual(won, want)
        self.assertEqual(
            won, ["io.github.o0/r", "io.github.o2/r", "io.github.o4/r", "io.github.o3/r", "io.github.o1/r"]
        )

    def test_card_cache_drops_stale_versions(self):
        import card

        d = self.enterContext(tempfile.TemporaryDirectory())
        stale = os.path.join(d, "cache", "a", "en-old.jpg")
        os.makedirs(os.path.dirname(stale))
        open(stale, "w").write("x")
        data = card.card_data(S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()}), "en")
        json.dump(
            [[data, os.path.join(d, "cache", "a", "en-new.jpg"), os.path.join(d, "site", "a.jpg")]],
            open(os.path.join(d, "cards.json"), "w"),
        )
        self.assertEqual(card.compose_all(d, workers=1), 0)
        self.assertFalse(os.path.exists(stale))
        self.assertTrue(os.path.exists(os.path.join(d, "site", "a.jpg")))

    # ---- regression tests: each reproduced its problem before the fix
    def _csig(self, n, at, **kw):
        g = dict(owner="alice", repo="tool", claim={"server": n}, fork=False, repo_id=1, owner_id=10)
        g.update(kw)
        return {"checked_at": at, "packages": [], "github": gh(**g)}

    def test_old_scan_does_not_renew_or_count_twice(self):
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self._csig(n, "2026-12-01T00:00:00Z")}, now="2026-12-01T00:00:00Z")
        gone = self._csig(n, "2026-12-02T00:00:00Z", claim=None)
        C.update(L, [n], {n: gone}, now="2026-12-02T00:00:00Z")
        C.update(L, [n], {n: gone}, now="2026-12-05T00:00:00Z")  # the same scan read again days later
        self.assertEqual(L[n]["missing"], 1)
        self.assertTrue(L[n]["active"])
        self.assertEqual(L[n]["last_verified"], "2026-12-01T00:00:00Z")
        C.update(L, [n], {n: self._csig(n, "2026-12-01T00:00:00Z")}, now="2026-12-06T00:00:00Z")  # an older scan
        self.assertEqual(L[n]["missing"], 1)

    def test_claim_times_come_from_the_scan(self):
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self._csig(n, "2026-12-01T03:00:00Z")}, now="2026-12-09T00:00:00Z")
        self.assertEqual(L[n]["first_verified"], "2026-12-01T03:00:00Z")

    def test_claim_never_adds_fields_that_score(self):  # claims used to get repository metadata outside the API budget
        import scan

        calls = []
        self._patch(
            scan,
            repo_tree=lambda o, r: ("c", {"README.md", ".github/synthfide.json"}),
            http=lambda url, **k: calls.append(url) or (200, b"# b\n" + b"x" * 400),
            get_json=lambda url, **k: calls.append(url) or {"server": "io.github.a/b"},
        )
        s = scan.github_signals("a", "b", None, True, "io.github.a/b")
        self.assertFalse([u for u in calls if "api.github.com" in u])  # no per-server API call, claimed or not
        self.assertEqual({k: s[k] for k in scan.META}, {k: scan.UNKNOWN for k in scan.META})
        sigs = {"x": {"github": dict(s)}, "y": {"github": dict(s, claim=None, repo="c")}}
        q = []
        scan.github_meta(sigs, post=lambda query: q.append(query) or {"data": {}})
        self.assertIn('name: "b"', q[0])
        self.assertIn('name: "c"', q[0])  # the same query for the claimed and the unclaimed repository

    def test_early_place_stays_bound_to_the_winning_repository(self):
        n, m = "io.github.alice/tool", "io.github.alice/other"
        L = C.update({}, [n], {n: self._csig(n, "2026-12-01T00:00:00Z")}, now="2026-12-01T00:00:00Z")
        self.assertTrue(L[n]["early"])
        L[n]["repo_id"] = 555  # the record later points at another repository
        C.update(
            L,
            [m],
            {m: self._csig(m, "2026-12-02T00:00:00Z", repo="other", repo_id=1, owner_id=77)},
            now="2026-12-02T00:00:00Z",
        )
        self.assertFalse(L[m].get("early"))  # repository 1 already won a place
        self.assertEqual(L[n]["early_repo_id"], 1)

    def test_unreadable_readme_is_pending_not_too_short(self):
        r = S.evaluate(
            entry(packages=NPM),
            {"packages": [npm_sig()], "github": gh(readme_bytes=None, readme_has_setup=S.U)},
            now=NOW,
        )
        self.assertEqual(r["status"]["docs"], S.U)

    def test_package_check_in_progress_is_pending(self):
        two = NPM + [{"registryType": "pypi", "identifier": "tool", "version": "1.0.0"}]
        r = S.evaluate(
            entry(packages=two),
            {"packages": [npm_sig(exists=False), npm_sig(type="pypi", exists=S.U)], "github": gh()},
            now=NOW,
        )
        self.assertEqual(r["status"]["distribution"], S.U)

    def test_future_dates_are_not_maintenance_evidence(self):
        e = entry(packages=NPM, updated="2023-01-01T00:00:00Z")
        r = S.evaluate(
            e,
            {
                "packages": [npm_sig(last_release="2099-01-01T00:00:00Z")],
                "github": gh(pushed_at="2023-01-01T00:00:00Z"),
            },
            now=NOW,
        )
        self.assertEqual(r["evidence"]["recent"], "2023-01-01")

    def test_naive_dates_do_not_crash(self):
        r = S.evaluate(
            entry(packages=NPM, updated="2026-12-01T00:00:00"), {"packages": [npm_sig()], "github": gh()}, now=NOW
        )
        self.assertEqual(r["status"]["recent"], "pass")

    def test_history_verify_checks_the_events_file(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg, sig = [entry(packages=NPM)], {"io.github.alice/tool": {"github": gh(), "packages": [npm_sig()]}}
        Hs.update(d, reg, sig, "2026-12-03", NOW)
        self.assertEqual(Hs.verify(d), [])
        with open(os.path.join(d, "events.jsonl"), "a") as f:
            f.write(json.dumps({"date": "2026-12-03", "server": "x", "type": "first_seen", "score": 1}) + "\n")
        self.assertTrue(any("events differ" in p for p in Hs.verify(d)))
        open(os.path.join(d, "manifest.jsonl"), "w").close()
        self.assertEqual(Hs.verify(d), ["manifest empty"])

    def test_unfinished_checks_are_not_history(self):
        prev = {"s": {"rules": "1", "score": 90, "status": {"docs": "pass"}}}
        cur = {"s": {"rules": "1", "score": 90, "status": {"docs": S.U}}}
        self.assertEqual(Hs.diff(prev, cur, "2026-12-03"), [])
        self.assertEqual(build._event({"type": "check_changed", "check": "docs", "to": S.U}), "")
        self.assertIn("partly met", build._event({"type": "check_changed", "check": "recent", "to": "partial:7"}))

    def test_history_and_site_score_at_the_same_instant_on_the_scan_day_and_after_midnight(self):
        root = Path(HERE).parent
        name, remote = "io.github.alice/tool", "com.example/mcp"
        old = "2023-01-01T00:00:00Z"
        reg = [
            entry(packages=NPM, updated=old),
            entry(
                name=remote,
                repo=None,
                packages=[],
                website="https://docs.example.com/mcp",
                remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}],
            ),
        ]
        sig = {
            name: {"github": gh(pushed_at="2026-12-16T10:00:00Z"), "packages": [npm_sig(last_release=old)]},
            remote: {
                "packages": [],
                "site": {
                    "docs_ok": True,
                    "security_txt": "https://example.com/security.txt",
                    "security_txt_expires": "2026-12-16T16:00:00Z",
                },
            },
        }
        for instant, security in [("2026-12-16T15:00:00Z", "pass"), ("2026-12-17T00:05:00Z", "miss")]:
            with self.subTest(instant=instant), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                history, site = work / "history", work / "site"
                inputs = [work / "registry.json", work / "signals.json"]
                for path, data in zip(inputs, (reg, sig)):
                    path.write_text(json.dumps(data), encoding="utf-8")
                subprocess.run(
                    [
                        sys.executable,
                        root / "history.py",
                        history,
                        *inputs,
                        "--date",
                        "2026-12-16",
                        "--score-at",
                        instant,
                    ],
                    check=True,
                )
                subprocess.run(
                    [sys.executable, root / "build.py", *inputs, site, "--history", history, "--score-at", instant],
                    check=True,
                )
                snap = Hs._read_gz(history / "snapshots/2026-12-16.json.gz")
                self.assertEqual(snap["date"], "2026-12-16")
                self.assertEqual(snap["servers"][name]["status"]["recent"], "pass")
                self.assertEqual(snap["servers"][remote]["status"]["security"], security)
                for n in (name, remote):
                    page = json.loads((site / "mcp/api" / (n + ".json")).read_bytes())
                    for field in ("score", "status"):
                        self.assertEqual(page[field], snap["servers"][n][field])
                self.assertEqual(Hs.verify(history), [])

    def test_workflows_share_one_post_scan_scoring_time(self):
        for filename in ("mcp-score.yml", "mcp-score-dryrun.yml"):
            wf = (Path(HERE).parents[1] / ".github/workflows" / filename).read_text(encoding="utf-8")
            self.assertEqual(wf.count("SCORE_AT=$(date -u "), 1)
            self.assertLess(wf.index("scan.py signals"), wf.index("SCORE_AT="))
            for script in ("history", "build"):
                (line,) = [s for s in wf.splitlines() if f"python mcp-score/{script}.py " in s and "registry.json" in s]
                self.assertLess(wf.index("SCORE_AT="), wf.index(line))
                self.assertIn('--score-at "$SCORE_AT"', line)
                if script == "history":
                    self.assertIn('--date "$SCAN_DAY"', line)
            self.assertIn('for-build ledger "$RUNNER_TEMP/scores" "$SCAN_DAY"', wf)

    def test_backdated_history_is_scored_as_of_that_date(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg = [entry(packages=NPM, updated="2026-01-01T00:00:00Z")]
        sig = {
            "io.github.alice/tool": {
                "github": gh(pushed_at="2026-01-01T00:00:00Z"),
                "packages": [npm_sig(last_release="2026-01-01T00:00:00Z")],
            }
        }
        Hs.update(d, reg, sig, "2026-02-01")
        snap = Hs._read_gz(os.path.join(d, "snapshots", "2026-02-01.json.gz"))
        self.assertEqual(snap["servers"]["io.github.alice/tool"]["status"]["recent"], "pass")

    def test_website_on_namespace_domain_is_not_ownership(
        self,
    ):  # audit: endpoint on a third-party host passed via the website
        e = entry(
            name="dev.rila/x",
            repo="https://github.com/rila/x",
            packages=[],
            website="https://rila.dev/x/",
            remotes=[{"type": "streamable-http", "url": "https://mcp.host.example/?tools=rila/x"}],
        )
        r = S.evaluate(e, {"packages": [], "github": gh(owner="rila", repo="x", declares=None)}, now=NOW)
        self.assertNotEqual(r["status"]["ownership"], "pass")

    def test_audit_with_too_few_comparisons_fails(self):
        import audit

        self.assertGreaterEqual(audit.MIN_COMPARED, 50)
        self.assertIs(audit.BANNED, S.BANNED)  # the audit no longer imports the tests

    def test_copy_button_says_copied_only_after_copying(self):  # the server page said "Copied" even when copying failed
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js"), encoding="utf-8").read()
        self.assertIn("writeText(text).then(done,fallback)", js)
        self.assertIn("if(ok)return done()", js)
        self.assertEqual(js.count("function esc("), 1)  # one escaping helper for the whole page
        self.assertEqual(js.count("function copy("), 1)

    def test_card_does_not_say_all_met_while_checks_run(self):
        import card

        r = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file=S.U)}, now=NOW)
        d = card.card_data(r, "en")
        self.assertEqual(d["gain"], 0)
        self.assertGreater(d["pending"], 0)
        src = open(os.path.join(os.path.dirname(HERE), "card.py")).read()
        self.assertIn('T["run"] if d.get("pending")', src)
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js")).read()
        self.assertIn("r.pending", js)
        self.assertNotIn("24 hours", js)


class Round2(unittest.TestCase):
    """Regression tests, second set: each reproduced its problem before the fix."""

    def ev(self, sig, **kw):
        return S.evaluate(entry(packages=NPM, **kw), sig, now=NOW)

    def test_archive_state_not_known_keeps_active_pending(self):  # P0-01: an unchecked archive flag gave full marks
        r = self.ev({"packages": [npm_sig()], "github": gh(archived=S.U)})
        self.assertEqual(r["status"]["active"], S.U)
        self.assertLess(r["score"], 100)
        self.assertEqual(self.ev({"packages": [npm_sig()], "github": gh(archived=True)})["status"]["active"], "miss")

    def test_release_count_not_known_keeps_versions_pending(self):  # P0-02: depended on which server got API budget
        r = self.ev({"packages": [npm_sig(versions=1)], "github": gh(changelog_file=None, releases=S.U)})
        self.assertEqual(r["status"]["versions"], S.U)
        r = self.ev({"packages": [npm_sig(versions=1)], "github": gh(changelog_file=None, releases=2)})
        self.assertEqual(r["status"]["versions"], "pass")

    def test_repository_metadata_comes_in_batches_for_everyone(self):  # P0-02 / 100x: one query per 100 repositories
        import scan

        sigs = {f"s{i}": {"github": {"owner": f"o{i}", "repo": "r"}} for i in range(250)}
        sigs["gone"] = {"github": {"owner": "x", "repo": "gone"}}
        queries = []

        def post(q):
            queries.append(q)
            data, errs = {"rateLimit": {"cost": 1, "remaining": 900}}, []
            for m in re.finditer(r'(r\d+): repository\(owner: "([^"]+)"', q):
                if m.group(2) == "x":
                    data[m.group(1)] = None
                    errs.append({"type": "NOT_FOUND", "path": [m.group(1)]})
                else:
                    data[m.group(1)] = {
                        "databaseId": 7,
                        "nameWithOwner": m.group(2) + "/r",
                        "isArchived": False,
                        "isFork": False,
                        "pushedAt": "2026-12-01T00:00:00Z",
                        "stargazerCount": 3,
                        "releases": {"totalCount": 4},
                        "owner": {"databaseId": 9},
                    }
            return {"data": data, "errors": errs}

        self.assertEqual(scan.github_meta(sigs, post=post), 251)
        self.assertEqual(len(queries), 6)
        g = sigs["s0"]["github"]
        self.assertEqual(
            (g["archived"], g["releases"], g["repo_id"], g["owner_id"], g["fork"]), (False, 4, 7, 9, False)
        )
        self.assertTrue(sigs["gone"]["github"]["repo_missing"])

    def test_failed_metadata_request_changes_nothing(self):
        import scan

        sigs = {"a": {"github": {"owner": "o", "repo": "r", "archived": scan.UNKNOWN}}}
        self.assertEqual(scan.github_meta(sigs, post=lambda q: scan.UNKNOWN), 0)
        self.assertEqual(sigs["a"]["github"]["archived"], scan.UNKNOWN)

    def test_metadata_batch_that_times_out_is_retried_as_halves(self):  # dry run hung 30 min on slow 100-repo queries
        import scan

        sigs = {f"s{i}": {"github": {"owner": f"o{i}", "repo": "r"}} for i in range(100)}
        sizes = []

        def post(q):
            n = q.count("repository(")
            sizes.append(n)
            if n == 50 and len(sizes) == 1:
                return scan.UNKNOWN
            return {"data": {f"r{i}": {"databaseId": 1, "owner": {"databaseId": 2}} for i in range(n)}}

        self.assertEqual(scan.github_meta(sigs, post=post), 100)
        self.assertEqual(sorted(sizes), [25, 25, 50, 50])

    def test_metadata_fills_the_longest_unfilled_repositories_first(
        self,
    ):  # a run that stops at its limit must not redo the same ones daily
        import scan

        sigs = {
            "new": {"github": {"owner": "z", "repo": "r"}},
            "old": {"github": {"owner": "a", "repo": "r", "meta_at": "2026-01-01T00:00:00Z"}},
            "recent": {"github": {"owner": "b", "repo": "r", "meta_at": "2026-12-01T00:00:00Z"}},
        }
        order = []

        def post(q):
            order.extend(re.findall(r'repository\(owner: "([^"]+)"', q))
            return {"data": {}}

        scan.github_meta(sigs, post=post)
        self.assertEqual(order, ["z", "a", "b"])

    def test_metadata_stops_when_github_says_rate_limited(self):  # dry run: 2,583 requests, all refused
        import scan

        sigs = {f"s{i}": {"github": {"owner": f"o{i}", "repo": "r"}} for i in range(5000)}
        calls = []
        scan.github_meta(
            sigs,
            post=lambda q: (
                calls.append(1) or {"errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]}
            ),
            workers=1,
        )
        self.assertEqual(len(calls), 1)

    def test_metadata_stops_after_a_run_of_failures(self):
        import scan

        sigs = {f"s{i}": {"github": {"owner": f"o{i}", "repo": "r"}} for i in range(5000)}
        calls = []
        scan.github_meta(sigs, post=lambda q: calls.append(1) or scan.UNKNOWN, workers=1)
        self.assertEqual(len(calls), 8)

    def test_metadata_stops_at_its_time_limit(self):
        import scan

        sigs = {f"s{i}": {"github": {"owner": f"o{i}", "repo": "r"}} for i in range(1000)}
        calls = []
        scan.github_meta(sigs, post=lambda q: calls.append(1) or scan.UNKNOWN, limit_s=0)
        self.assertEqual(calls, [])

    def test_claimed_servers_are_rechecked_daily(self):  # P0-03: claims vanished between weekly re-checks
        import scan

        d = self.enterContext(tempfile.TemporaryDirectory())
        old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 30 * 3600))
        reg = [entry(name="io.github.a/claimed"), entry(name="io.github.a/plain")]
        for e in reg:
            e["_meta"]["io.modelcontextprotocol.registry/official"]["updatedAt"] = "2020-01-01T00:00:00Z"
        sigs = {
            "io.github.a/claimed": {
                "checked_at": old,
                "github": {"owner": "a", "repo": "c", "claim": {"server": "io.github.a/claimed"}},
            },
            "io.github.a/plain": {"checked_at": old, "github": {"owner": "a", "repo": "p", "claim": None}},
        }
        for e in reg:
            sigs[e["server"]["name"]]["entry_fp"] = S.entry_fingerprint(e)
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump(sigs, open(os.path.join(d, "s.json"), "w"))
        seen = []
        self._patch = Regressions._patch.__get__(self)
        self._patch(
            scan,
            server_signals=lambda e, api: (
                seen.append(e["server"]["name"]) or {"name": e["server"]["name"], "checked_at": "x"}
            ),
            _bucket=lambda n, days=7: -1,
        )
        scan.collect(os.path.join(d, "r.json"), os.path.join(d, "s.json"), max_age_days=7)
        self.assertEqual(seen, ["io.github.a/claimed"])

    def _claim_sig(self, n, at, **g):
        base = dict(owner="alice", repo="tool", claim={"server": n}, fork=False, repo_id=1, owner_id=10)
        base.update(g)
        return {"checked_at": at, "packages": [], "github": gh(**base)}

    def test_settlement_counts_only_this_runs_checks(self):  # P0-04: old cached results diluted the failure rate
        d = self.enterContext(tempfile.TemporaryDirectory())
        now = time.time()
        fresh = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600))
        stale = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3 * 86400))
        reg = [entry(name=f"io.github.o{i}/t") for i in range(100)]
        sigs = {
            f"io.github.o{i}/t": {"checked_at": stale, "github": gh(owner=f"o{i}", repo="t", claim=None)}
            for i in range(95)
        }
        sigs.update(
            {
                f"io.github.o{i}/t": {"checked_at": fresh, "github": gh(owner=f"o{i}", repo="t", claim=S.U)}
                for i in range(95, 100)
            }
        )
        for f, v in (("r.json", reg), ("s.json", sigs)):
            json.dump(v, open(os.path.join(d, f), "w"))
        import io, contextlib

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            C.main(os.path.join(d, "c.json"), os.path.join(d, "r.json"), os.path.join(d, "s.json"))
        self.assertIn("settled: False", out.getvalue())  # 5 of 5 checks in this run failed, not 5 of 100

    def _official(self, sigs, env=None, ledger=None):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg = [entry(name=n) for n in sigs]
        for f, v in (("r.json", reg), ("s.json", sigs), ("c.json", ledger or {})):
            json.dump(v, open(os.path.join(d, f), "w"))
        import io, contextlib

        env = {"MCP_OFFICIAL": "1", "SITE_NET_OK": "1", **(env or {})}
        old = {k: os.environ.get(k) for k in ("MCP_OFFICIAL", "SITE_NET_OK", "SCAN_STARTED")}
        out = io.StringIO()
        try:
            for k in old:
                os.environ.pop(k, None)
            os.environ.update({k: v for k, v in env.items() if v is not None})
            with contextlib.redirect_stdout(out):
                C.main(os.path.join(d, "c.json"), os.path.join(d, "r.json"), os.path.join(d, "s.json"))
        finally:
            for k, v in old.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        return out.getvalue(), json.load(open(os.path.join(d, "c.json")))

    def _gh_claim(self, n, at, **g):
        base = dict(
            owner=n.split("/")[0].split(".")[-1],
            repo=n.split("/")[1],
            claim={"server": n},
            repo_id=1,
            owner_id=10,
            fork=False,
            meta_at=at,
            repo_missing=False,
        )
        base.update(g)
        return {"checked_at": at, "packages": [], "github": gh(**base)}

    @staticmethod
    def _site(n, at, claim):
        dom = n.split("/")[0].split(".")[1] + ".com"
        return {
            "checked_at": at,
            "packages": [],
            "site": {"claim": claim, "claim_domain": dom, "claim_url": f"https://{dom}/.well-known/synthfide.json"},
        }

    def test_unreadable_websites_do_not_hold_back_places(self):
        # Bug 2026-12-18: dead or non-JSON /.well-known/synthfide.json on other projects' domains made up 99% of the
        # unreadable claim files, so more than 5% of every daily run failed and no Early Claim place was ever given.
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sigs = {
            "io.github.alice/tool": self._gh_claim("io.github.alice/tool", now),
            "com.good/x": self._site("com.good/x", now, {"server": "com.good/x"}),
        }
        sigs.update({f"com.dead{i}/x": self._site(f"com.dead{i}/x", now, S.U) for i in range(20)})
        out, L = self._official(sigs)
        self.assertIn("settled: True", out)
        self.assertIn("website claim files unreadable 20", out)
        self.assertTrue(L["io.github.alice/tool"]["early_awarded"])
        self.assertTrue(L["com.good/x"]["early_awarded"])  # a domain claim gets its place too
        self.assertNotIn("com.dead0/x", L)

    def test_no_places_without_github_reads_or_reference_websites(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        out, _ = self._official({"com.good/x": self._site("com.good/x", now, {"server": "com.good/x"})})
        self.assertIn("settled: False", out)  # no GitHub read in this run: nothing shows the scan was healthy
        out, _ = self._official(
            {"io.github.alice/tool": self._gh_claim("io.github.alice/tool", now)}, {"SITE_NET_OK": None}
        )
        self.assertIn("settled: False", out)  # the runner could not reach the reference websites

    def test_github_failures_count_per_repository(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sigs = {
            f"io.github.o{i}/t": {"checked_at": now, "packages": [], "github": gh(owner=f"o{i}", repo="t", claim=None)}
            for i in range(19)
        }
        # 30 servers listed under one repository that could not be read: one failed read out of 20 repositories
        sigs.update(
            {
                f"io.github.big/s{i}": {
                    "checked_at": now,
                    "packages": [],
                    "github": gh(owner="big", repo="mono", claim=S.U),
                }
                for i in range(30)
            }
        )
        out, _ = self._official(sigs)
        self.assertIn("GitHub repositories 20 (1 failed)", out)
        self.assertIn("settled: True", out)

    def test_unknown_github_ids_never_win_a_place(self):
        n = "io.github.alice/tool"
        for bad in (
            dict(repo_id="unknown"),
            dict(owner_id="unknown"),
            dict(fork="unknown"),
            dict(repo_id=True),
            dict(owner_id=0),
        ):
            self.assertEqual(C.check(n, self._gh_claim(n, "2026-12-01T00:00:00Z", **bad))[0], "unknown", bad)

    def test_new_place_needs_a_claim_verified_in_this_run(self):
        n = "io.github.alice/tool"
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        earlier = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        L = C.update({}, [n], {n: self._gh_claim(n, earlier)}, now=earlier, settle=False)
        # this run could not read the file again: the claim stays shown, but no new place comes from it
        sigs = {
            n: self._gh_claim(n, now, claim=S.U),
            "io.github.bob/x": self._gh_claim("io.github.bob/x", now, repo_id=2, owner_id=20),
        }
        sigs.update(
            {
                f"io.github.o{i}/t": {
                    "checked_at": now,
                    "packages": [],
                    "github": gh(owner=f"o{i}", repo="t", claim=None),
                }
                for i in range(30)
            }
        )  # 1 failed read of 32 repositories
        out, L2 = self._official(sigs, {"SCAN_STARTED": now}, ledger=L)
        self.assertIn("settled: True", out)
        self.assertTrue(L2[n]["active"])
        self.assertFalse(L2[n].get("early_awarded"))
        self.assertTrue(L2["io.github.bob/x"]["early_awarded"])

    def test_new_place_needs_github_ids_read_in_this_run(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 10 * 3600))
        sigs = {
            "io.github.alice/tool": self._gh_claim("io.github.alice/tool", now, meta_at=old),
            "io.github.bob/x": self._gh_claim("io.github.bob/x", now, repo_id=2, owner_id=20),
        }
        out, L = self._official(sigs, {"SCAN_STARTED": now})
        self.assertIn("settled: True", out)
        self.assertTrue(L["io.github.alice/tool"]["active"])  # the claim stands; only the place waits for fresh ids
        self.assertFalse(L["io.github.alice/tool"].get("early_awarded"))
        self.assertTrue(L["io.github.bob/x"]["early_awarded"])

    def test_missing_repository_never_wins_a_place(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sigs = {
            "io.github.alice/tool": self._gh_claim("io.github.alice/tool", now, repo_missing=True),
            "io.github.bob/x": self._gh_claim("io.github.bob/x", now, repo_id=2, owner_id=20),
        }
        out, L = self._official(sigs, {"SCAN_STARTED": now})
        self.assertFalse(L["io.github.alice/tool"].get("early_awarded"))
        self.assertTrue(L["io.github.bob/x"]["early_awarded"])

    def test_no_places_while_a_waiting_claim_was_not_read(self):
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        earlier = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        L = C.update(
            {},
            ["io.github.alice/tool"],
            {"io.github.alice/tool": self._gh_claim("io.github.alice/tool", earlier)},
            now=earlier,
            settle=False,
        )
        sigs = {
            "io.github.alice/tool": self._gh_claim("io.github.alice/tool", earlier),  # not read again in this run
            "io.github.bob/x": self._gh_claim("io.github.bob/x", now, repo_id=2, owner_id=20),
        }
        out, L2 = self._official(sigs, {"SCAN_STARTED": now}, ledger=L)
        self.assertIn("not read in this run: 1", out)
        self.assertIn("settled: False", out)
        self.assertFalse(L2["io.github.bob/x"].get("early_awarded"))

    def test_unknown_ids_in_a_later_scan_keep_the_claim(self):
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self._gh_claim(n, "2026-12-01T00:00:00Z")}, now="2026-12-01T00:00:00Z", settle=False)
        C.update(
            L,
            [n],
            {n: self._gh_claim(n, "2026-12-02T00:00:00Z", owner_id="unknown")},
            now="2026-12-02T00:00:00Z",
            settle=False,
        )
        self.assertTrue(L[n]["active"])
        C.update(
            L,
            [n],
            {n: self._gh_claim(n, "2026-12-03T00:00:00Z", owner_id=11)},
            now="2026-12-03T00:00:00Z",
            settle=False,
        )
        self.assertEqual(L[n]["ended_why"], "identity changed")  # a real change still ends it

    def test_due_marker(self):
        import due, base64

        self.assertTrue(due.decide(None, "2026-12-18"))  # unreadable: go ahead
        self.assertTrue(due.decide("", "2026-12-18"))  # no marker yet
        self.assertTrue(due.decide("not json", "2026-12-18"))
        self.assertTrue(due.decide('{"day": "2026-12-17"}', "2026-12-18"))
        self.assertFalse(due.decide('{"day": "2026-12-18", "run": 1}', "2026-12-18"))
        R = type("R", (), {})

        def res(code, out="", err=""):
            r = R()
            r.returncode, r.stdout, r.stderr = code, out, err
            return r

        good = res(0, out=base64.b64encode(b'{"day": "2026-12-18"}').decode())
        calls = iter([res(1, err="HTTP 502"), res(0, out="%%%not base64"), good])
        self.assertEqual(
            due.done_day(due.read_marker("o/r", run=lambda *a, **k: next(calls), sleep=lambda s: None)), "2026-12-18"
        )
        calls = iter([res(0, out=base64.b64encode(b'{"day": ').decode()), good])  # broken JSON, then a good read
        self.assertEqual(
            due.done_day(due.read_marker("o/r", run=lambda *a, **k: next(calls), sleep=lambda s: None)), "2026-12-18"
        )
        enc = base64.b64encode(b'{"day": "2026-12-18"}').decode()
        calls = iter(
            [res(0, out=enc[:8] + "!*" + enc[8:]), res(0, out=enc[:20] + "\n" + enc[20:])]
        )  # junk, then wrapped lines
        r = []
        self.assertEqual(
            due.done_day(due.read_marker("o/r", run=lambda *a, **k: r.append(1) or next(calls), sleep=lambda s: None)),
            "2026-12-18",
        )
        self.assertEqual(len(r), 2)  # the corrupted answer was tried again
        bad = res(0, out=base64.b64encode(b'{"no": "day"}').decode())
        self.assertIsNone(due.read_marker("o/r", run=lambda *a, **k: bad, sleep=lambda s: None))
        self.assertEqual(
            due.read_marker("o/r", run=lambda *a, **k: res(1, err="gh: Not Found (HTTP 404)"), sleep=lambda s: None), ""
        )
        self.assertIsNone(due.read_marker("o/r", run=lambda *a, **k: res(1, err="HTTP 500"), sleep=lambda s: None))

    def test_new_repository_without_claim_file_suspends_at_once(self):  # P0-06
        n = "io.github.alice/tool"
        L = C.update({}, [n], {n: self._claim_sig(n, "2026-12-01T00:00:00Z")}, now="2026-12-01T00:00:00Z")
        C.update(
            L, [n], {n: self._claim_sig(n, "2026-12-02T00:00:00Z", claim=None, repo_id=2)}, now="2026-12-02T00:00:00Z"
        )
        self.assertFalse(L[n]["active"])
        self.assertEqual(L[n]["ended_why"], "identity changed")

    def test_switch_between_domain_and_github_claim_ends_the_old_label(self):  # P0-07
        n = "com.example/x"
        dom = {
            "checked_at": "2026-12-01T00:00:00Z",
            "packages": [],
            "site": {
                "claim": {"server": n},
                "claim_url": "https://example.com/.well-known/synthfide.json",
                "claim_domain": "example.com",
            },
        }
        L = C.update({}, [n], {n: dom}, now="2026-12-01T00:00:00Z")
        self.assertTrue(L[n]["early"])
        C.update(L, [n], {n: self._claim_sig(n, "2026-12-02T00:00:00Z", owner_id=99)}, now="2026-12-02T00:00:00Z")
        self.assertFalse(L[n]["active"])
        self.assertTrue(L[n]["early_lost"])
        C.update(L, [n], {n: self._claim_sig(n, "2026-12-03T00:00:00Z", owner_id=99)}, now="2026-12-03T00:00:00Z")
        self.assertTrue(L[n]["active"])
        self.assertFalse(L[n].get("early"))  # the new identity does not inherit the place

    def test_evidence_for_an_older_entry_is_not_used(self):  # P0-08: version 2.0 scored with version 1.0 evidence
        import scan

        e1, e2 = entry(packages=NPM, version="1.0.0"), entry(packages=NPM, version="2.0.0")
        sig = {"packages": [npm_sig()], "github": gh(), "entry_fp": S.entry_fingerprint(e1)}
        self.assertEqual(S.evaluate(e1, sig, now=NOW)["score"], 100)
        self.assertIsNone(S.evaluate(e2, sig, now=NOW)["score"])
        self.assertIn("entry_fp", open(os.path.join(os.path.dirname(HERE), "scan.py")).read())

    def test_version_match_pending_while_another_package_is_unchecked(self):  # P1-01
        two = NPM + [{"registryType": "pypi", "identifier": "tool", "version": "1.0.0"}]
        r = S.evaluate(
            entry(packages=two),
            {"packages": [npm_sig(version_found=False), npm_sig(type="pypi", exists=S.U)], "github": gh()},
            now=NOW,
        )
        self.assertEqual((r["status"]["distribution"], r["status"]["version_match"]), ("pass", S.U))

    def test_any_website_is_not_documentation(self):  # P1-02: a package without a repository got docs for any URL
        e = entry(repo=None, packages=NPM, website="https://example.com/")
        self.assertEqual(
            S.evaluate(e, {"packages": [npm_sig(repository=None)], "site": {"docs_ok": False}}, now=NOW)["status"][
                "docs"
            ],
            "miss",
        )
        self.assertEqual(
            S.evaluate(e, {"packages": [npm_sig(repository=None)], "site": {"docs_ok": True}}, now=NOW)["status"][
                "docs"
            ],
            "pass",
        )

    def test_repository_not_confirmed_public_is_not_ownership_evidence(self):  # P1-03
        r = self.ev({"packages": [npm_sig()], "github": gh(public=S.U)})
        self.assertEqual(r["status"]["ownership"], S.U)

    def test_security_txt_needs_a_contact_value(self):  # P1-04: an empty Contact line passed
        import scan

        self.assertFalse(scan.security_txt_ok(b"Contact:\nExpires: 2099-01-01T00:00:00Z\n"))
        self.assertTrue(scan.security_txt_ok(b"Contact: mailto:s@example.com\nExpires: 2099-01-01T00:00:00Z\n"))

    def test_ghcr_digest_is_checked_exactly(self):  # P1-05: a pinned digest was checked as "latest"
        import scan

        urls = []
        Regressions._patch(
            self, scan, get_json=lambda u, **k: {"token": "t"}, http=lambda u, **k: urls.append(u) or (200, b"")
        )
        scan.ghcr_signals("ghcr.io/a/b@sha256:" + "0" * 64)
        self.assertTrue(urls[-1].endswith("/manifests/sha256:" + "0" * 64))

    def test_dates_later_today_are_not_evidence(self):  # P1-06: up to a day in the future counted
        r = S.evaluate(
            entry(packages=NPM, updated="2023-01-01T00:00:00Z"),
            {
                "packages": [npm_sig(last_release=(NOW + timedelta(hours=12)).isoformat())],
                "github": gh(pushed_at="2023-01-01T00:00:00Z"),
            },
            now=NOW,
        )
        self.assertEqual(r["evidence"]["recent"], "2023-01-01")

    def test_every_scan_result_has_a_time(self):  # P1-07: claims fall back to the current time without one
        src = open(os.path.join(os.path.dirname(HERE), "scan.py")).read()
        self.assertIn('sig["checked_at"] = time.strftime', src)

    def _hist(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg, sig = [entry(packages=NPM)], {"io.github.alice/tool": {"github": gh(), "packages": [npm_sig()]}}
        Hs.update(d, reg, sig, "2026-12-03", NOW)
        return d

    def test_history_verify_checks_latest_and_stray_snapshots(self):  # P1-08, P1-09
        import gzip, shutil

        d = self._hist()
        self.assertEqual(Hs.verify(d), [])
        Hs._write_gz(os.path.join(d, "latest.json.gz"), Hs._canon({"x": {"score": 1}}))
        self.assertTrue(any("latest.json.gz" in p for p in Hs.verify(d)))
        d = self._hist()
        shutil.copy(
            os.path.join(d, "snapshots", "2026-12-03.json.gz"), os.path.join(d, "snapshots", "2026-12-09.json.gz")
        )
        self.assertTrue(any("not in the manifest" in p for p in Hs.verify(d)))
        self.assertNotIn("2026-12-09", json.dumps(Hs.context(d)))  # a stray file is never used
        self.assertEqual(Hs.context(d)["io.github.alice/tool"]["streak"], 1)

    def test_weekly_change_uses_todays_published_score(self):  # P1-10
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg, sig = [entry(packages=NPM)], {"io.github.alice/tool": {"github": gh(), "packages": [npm_sig()]}}
        Hs.update(d, reg, sig, "2026-12-01", NOW)
        Hs.update(d, reg, sig, "2026-12-08", NOW)
        c = Hs.context(d)["io.github.alice/tool"]
        self.assertEqual(c["week_score"], 100)
        src = open(os.path.join(os.path.dirname(HERE), "build.py")).read()
        self.assertIn('r["score"] - hc["week_score"]', src)

    def test_card_folders_per_language_cannot_collide(self):  # P1-12: x/tool.zh vs the Chinese card of x/tool
        src = open(os.path.join(os.path.dirname(HERE), "build.py")).read()
        self.assertIn("f\"{SITE}/mcp/card/{l}/{r['name']}.jpg?v={v}\"", src)
        self.assertIn('os.path.join(m, "card", l, r["name"] + ".jpg")', src)

    def test_website_that_is_the_endpoint_is_never_fetched(self):  # P1-17
        import scan

        urls = []
        Regressions._patch(self, scan, http=lambda u, **k: urls.append(u) or (404, b""))
        out = scan.site_signals(
            {"websiteUrl": "https://mcp.example.com/mcp", "remotes": [{"url": "https://mcp.example.com/mcp"}]}
        )
        self.assertFalse(out["docs_ok"])
        self.assertNotIn("https://mcp.example.com/mcp", urls)

    def test_page_script_details(self):  # exact spelling first; card follows the language switch; 80% means points
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js"), encoding="utf-8").read()
        with open(os.path.join(HERE, "..", "..", "assets", "search.js"), encoding="utf-8") as f:
            search = f.read()
        self.assertIn("if(r[0]===raw.trim())return 0;", search)  # exact spelling first, in the shared ranking
        self.assertIn(
            "var src=r.card&&r.card[key]", js
        )  # each card image carries its language, so the switch shows one
        self.assertIn('img.lang=zh?"zh-CN":"en"', js)
        self.assertIn("80% of the applicable points", js)

    def test_audit_wording_check_ignores_quoted_project_names(self):  # a domain holding "failure" was flagged
        import audit

        e = entry(
            name="dev.workers.x.http-failure-classifier/c",
            repo=None,
            packages=[],
            remotes=[{"type": "streamable-http", "url": "https://c.http-failure-classifier.x.workers.dev/mcp"}],
        )
        r = S.evaluate(e, {"packages": [], "site": {"docs_ok": True, "security_txt": None}}, now=NOW)
        self.assertEqual(r["status"]["ownership"], "pass")
        self.assertEqual(audit.invariants([r]), [])
        self.assertTrue(audit.BANNED.search(audit._ours("this check failed")))

    def test_audit_timeout_is_not_a_disagreement(self):
        import audit

        Regressions._patch(self, audit, run=lambda cmd, timeout=180: (None, ""))
        rows = audit.recheck(
            entry(packages=NPM),
            {"packages": [npm_sig()]},
            S.evaluate(entry(packages=NPM), {"packages": [npm_sig()]}, now=NOW),
        )
        self.assertFalse([r for r in rows if r[0].startswith("npm:")])

    def test_card_count_no_longer_shrinks_with_the_site(self):  # 96,004 servers gave no server a card (run 50060708763)
        d = self.enterContext(tempfile.TemporaryDirectory())
        for n in (20_000, 96_004, 500_000):
            self.assertEqual(build.card_budget(d, n), 3000)

    def test_publishing_stops_on_size_ledger_and_test_failures(self):  # P0-05, P1-18
        for wf in ("mcp-score.yml", "mcp-score-dryrun.yml"):
            src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), ".github", "workflows", wf)).read()
            self.assertNotIn("|| true", src)
            self.assertIn('[ "$rc" -eq 2 ]', src)
            self.assertNotIn("950000000", src)  # the 1 GB GitHub Pages limit no longer applies
            self.assertIn("python -m unittest discover -s mcp-score/tests", src)
            self.assertIn("numpy", src)

    def test_early_list_shows_only_servers_that_have_a_page(self):
        L = {
            "gone/x": {
                "active": True,
                "early": True,
                "early_awarded": True,
                "early_owner": "a",
                "early_no": 1,
                "last_verified": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
        }
        self.assertEqual(C.early_status(L, live=set())["servers"], [])
        self.assertEqual(C.early_status(L, live={"gone/x"})["active_total"], 1)

    def test_diamond_streak_beyond_the_window_shows_plus(self):
        import card

        d = card.card_data(
            S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()}, now=NOW), "en", {"streak": 31}
        )
        drawn = []
        real = card.draw_text
        card.draw_text = lambda img, x, top, text, *a, **k: drawn.append(text) or real(img, x, top, text, *a, **k)
        try:
            card.compose(d, os.path.join(self.enterContext(tempfile.TemporaryDirectory()), "c.jpg"))
        finally:
            card.draw_text = real
        self.assertIn(f"{S.DIAMOND_DAYS}+", drawn)


class HiddenRules(unittest.TestCase):
    """Rules nobody wrote down, checked on many random cases (property tests)."""

    N = 400

    def rnd_case(self, rng):
        files = {
            k: rng.choice([None, "unknown", v])
            for k, v in (
                ("readme", "README.md"),
                ("license_file", "LICENSE"),
                ("security_file", "SECURITY.md"),
                ("changelog_file", "CHANGELOG.md"),
            )
        }
        g = gh(
            readme_has_setup=rng.choice([True, False, None]),
            archived=rng.choice([False, True, "unknown"]),
            pushed_at=rng.choice(["2026-12-01T00:00:00Z", "2025-01-01T00:00:00Z", "unknown"]),
            **files,
        )
        p = npm_sig(
            exists=rng.choice([True, False, "unknown"]), versions=rng.choice([1, 3]), license=rng.choice(["MIT", None])
        )
        return entry(packages=NPM, status=rng.choice(["active", "deprecated"])), {"packages": [p], "github": g}

    def test_score_range_and_meaning_of_100(self):
        import random

        rng = random.Random(1)
        for _ in range(self.N):
            r = S.evaluate(*self.rnd_case(rng))
            if r["score"] is None:
                self.assertLess(r["coverage"], 0.8)
                continue
            self.assertTrue(0 <= r["score"] <= 100)
            if r["score"] == 100:
                self.assertEqual(r["pending"], 0)
                self.assertTrue(all(v in ("pass", "na") for v in r["status"].values()))

    def test_finding_a_file_never_lowers_the_score(self):
        # Only "not found" -> "found". Finishing a pending check may lower a score (the pending
        # points were left out, not counted as met): counterexample found here, by design.
        import random

        rng = random.Random(2)
        for _ in range(self.N):
            e, sg = self.rnd_case(rng)
            k = rng.choice(["readme", "license_file", "security_file", "changelog_file"])
            if sg["github"][k] is not None:
                continue
            before = S.evaluate(e, sg)
            sg2 = json.loads(json.dumps(sg))
            sg2["github"][k] = {
                "readme": "README.md",
                "license_file": "LICENSE",
                "security_file": "SECURITY.md",
                "changelog_file": "CHANGELOG.md",
            }[k]
            after = S.evaluate(e, sg2)
            if before["score"] is not None and after["score"] is not None:
                self.assertGreaterEqual(after["score"], before["score"], (k, sg["github"][k]))

    def test_tips_only_for_checks_not_met_and_never_past_100(self):
        import random

        rng = random.Random(3)
        for _ in range(self.N):
            r = S.evaluate(*self.rnd_case(rng))
            for tip in r["tips"]:
                self.assertNotEqual(r["status"][tip["id"]], "pass")
            if r["score"] is not None:
                import card

                self.assertLessEqual(r["score"] + card.gain(r), 100)

    def test_tier_and_percentile_never_go_down_as_score_goes_up(self):
        import card

        order = ["starter", "bronze", "silver", "gold", "platinum", "diamond"]
        rng = __import__("random").Random(4)
        scores = sorted(rng.randint(0, 100) for _ in range(500))
        prev_t, prev_p = -1, -1
        for s in range(101):  # the list always holds the server's own score, so nobody is "higher than 100%"
            ti, p = order.index(S.tier(s)), card.percentile(s, sorted(scores + [s]))
            self.assertGreaterEqual(ti, prev_t)
            self.assertGreaterEqual(p, prev_p)
            self.assertTrue(0 <= p < 100)
            prev_t, prev_p = ti, p
        self.assertNotEqual(S.tier(99, 999), "diamond")

    def test_score_does_not_depend_on_registry_order_or_repeats(self):
        import random

        rng = random.Random(5)
        cases = [self.rnd_case(rng) for _ in range(50)]
        a = {
            e["server"]["name"] + str(i): json.dumps(S.evaluate(e, s, now=NOW), sort_keys=True)
            for i, (e, s) in enumerate(cases)
        }
        order = list(range(len(cases))) * 2  # every case twice, in random order
        rng.shuffle(order)
        for i in order:
            e, s = cases[i]
            self.assertEqual(json.dumps(S.evaluate(e, s, now=NOW), sort_keys=True), a[e["server"]["name"] + str(i)])

    def test_early_places_only_grow_are_capped_and_unique(self):
        import random

        rng = random.Random(6)
        names = [f"io.github.o{i % 40}/s{i}" for i in range(120)]
        sigs = {
            n: {
                "github": gh(
                    owner=n.split("/")[0][10:],
                    repo=n.split("/")[1],
                    claim={"server": n},
                    repo_id=i,
                    owner_id=1000 + int(n.split("/")[0][11:]),
                    fork=False,
                )
            }
            for i, n in enumerate(names)
        }
        L, prev = {}, 0
        old = C.EARLY_LIMIT
        C.EARLY_LIMIT = 25
        try:
            for step in range(12):
                live = [n for n in names if rng.random() > 0.2]
                C.update(L, live, {n: sigs[n] for n in live})
                st = C.early_status(L)
                self.assertGreaterEqual(st["awarded_total"], prev)
                self.assertLessEqual(st["awarded_total"], 25)
                prev = st["awarded_total"]
                owners = [r["early_owner"] for r in L.values() if r.get("early_awarded")]
                self.assertEqual(len(owners), len(set(owners)))
        finally:
            C.EARLY_LIMIT = old

    def test_early_award_does_not_depend_on_input_order(self):
        names = [f"io.github.o{i}/s" for i in range(30)]
        sig = lambda n, i: {
            "github": gh(
                owner=n.split("/")[0][10:], repo="s", claim={"server": n}, repo_id=i, owner_id=500 + i, fork=False
            )
        }
        old = C.EARLY_LIMIT
        C.EARLY_LIMIT = 10
        try:
            a = C.update({}, names, {n: sig(n, i) for i, n in enumerate(names)}, now="2026-12-16T00:00:00Z")
            rev = list(reversed(list(enumerate(names))))
            b = C.update({}, [n for _, n in rev], {n: sig(n, i) for i, n in rev}, now="2026-12-16T00:00:00Z")
        finally:
            C.EARLY_LIMIT = old
        pick = lambda L: sorted(n for n, r in L.items() if r.get("early"))
        self.assertEqual(pick(a), pick(b))

    def test_history_events_explain_every_change(self):
        import random

        rng = random.Random(7)
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg = [entry(name=f"io.github.alice/t{i}", packages=NPM) for i in range(20)]
        prev = None
        for day in range(1, 6):
            sig = {e["server"]["name"]: dict(zip(("x", "y"), self.rnd_case(rng)))["y"] for e in reg}
            Hs.update(d, reg, sig, f"2026-12-0{day}", HiddenRules_NOW)
            cur = Hs._read_gz(os.path.join(d, "latest.json.gz"))
            if prev is not None:
                ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl")) if f'"2026-12-0{day}"' in l]
                changed = {n for n in cur if n in prev and prev[n]["score"] != cur[n]["score"]}
                self.assertEqual(changed, {e["server"] for e in ev if e["type"] == "score_changed"})
            prev = cur
        self.assertEqual(Hs.verify(d), [])


HiddenRules_NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


if __name__ == "__main__":
    unittest.main()


class Incremental(unittest.TestCase):
    """Daily runs re-read evidence only where it may have changed; scores are still recomputed every day."""

    _patch = Regressions._patch

    def _collect(self, reg, sigs, ledger=None, **patch):
        import scan

        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump(sigs, open(os.path.join(d, "s.json"), "w"))
        cp = None
        if ledger is not None:
            cp = os.path.join(d, "claims.json")
            json.dump(ledger, open(cp, "w"))
        seen = []
        patch.setdefault("_bucket", lambda n, days=7: -1)
        patch.setdefault("_domain_claim", lambda d: None)
        self._patch(
            scan,
            server_signals=lambda e, api: (
                seen.append(e["server"]["name"]) or {"name": e["server"]["name"], "checked_at": "x"}
            ),
            **patch,
        )
        scan.collect(os.path.join(d, "r.json"), os.path.join(d, "s.json"), claims_path=cp)
        return sorted(seen)

    def _base(self, names, hours=30, **g):
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hours * 3600))
        reg, sigs = [], {}
        for n in names:
            e = entry(name=n, repo=f"https://github.com/a/{n.split('/')[-1]}", updated="2020-01-01T00:00:00Z")
            reg.append(e)
            sigs[n] = {
                "checked_at": at,
                "entry_fp": S.entry_fingerprint(e),
                "github": dict({"owner": "a", "repo": n.split("/")[-1], "commit": "c1", "claim": None}, **g),
            }
        return reg, sigs

    def test_claims_waiting_for_a_place_are_read_in_every_run(self):
        # a second full run on the same day must re-read claims still waiting for an Early Claim place, or a place
        # could go to a later claim while an earlier one was not verified "in this run"
        reg, sigs = self._base(["io.github.a/x", "io.github.a/y", "io.github.a/z"], hours=2)
        ledger = {"io.github.a/x": {"active": True}, "io.github.a/y": {"active": True, "early_awarded": True}}
        self.assertEqual(self._collect(reg, sigs, ledger), ["io.github.a/x"])
        import scan

        order = []
        self._patch(
            scan,
            server_signals=lambda e, api: (
                order.append(e["server"]["name"]) or {"name": e["server"]["name"], "checked_at": "x"}
            ),
        )
        reg2 = reg + [entry(name="io.github.new/n", repo="https://github.com/new/n")]
        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump(reg2, open(os.path.join(d, "r.json"), "w"))
        json.dump(sigs, open(os.path.join(d, "s.json"), "w"))
        json.dump(ledger, open(os.path.join(d, "c.json"), "w"))
        self._patch(scan, _bucket=lambda n, days=7: -1, _domain_claim=lambda d: None)
        scan.collect(
            os.path.join(d, "r.json"), os.path.join(d, "s.json"), claims_path=os.path.join(d, "c.json"), workers=1
        )
        self.assertEqual(order[0], "io.github.a/x")  # waiting claims come before new servers

    def test_new_servers_named_on_our_pages_come_first(self):
        import scan

        reg = [
            entry(name="ai.zz/remote", repo=None, remotes=[{"type": "sse", "url": "https://zz.ai/sse"}]),
            entry(name="aa.plain/x", repo=None),
            entry(name="io.github.a/repo"),
            entry(name="io.github.github/github-mcp-server"),
        ]
        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        seen = []
        self._patch(
            scan,
            server_signals=lambda e, api: (
                seen.append(e["server"]["name"]) or {"name": e["server"]["name"], "checked_at": "x"}
            ),
            _domain_claim=lambda d: None,
        )
        scan.collect(os.path.join(d, "r.json"), os.path.join(d, "s.json"), workers=1)
        self.assertEqual(seen, ["io.github.github/github-mcp-server", "io.github.a/repo", "ai.zz/remote", "aa.plain/x"])

    def test_evidence_that_could_not_be_read_is_retried_the_next_run(
        self,
    ):  # 9,600 pages waited a week for a GitHub hiccup
        reg, sigs = self._base(["io.github.a/x", "io.github.a/y"], hours=7)
        sigs["io.github.a/x"]["github"]["public"] = "unknown"
        self.assertEqual(self._collect(reg, sigs), ["io.github.a/x"])
        reg, sigs = self._base(["io.github.a/x"], hours=2)
        sigs["io.github.a/x"]["github"]["public"] = "unknown"
        self.assertEqual(self._collect(reg, sigs), [])  # not again within the same run

    def test_pending_page_lists_what_is_left_and_explains_it(self):
        r = S.evaluate(
            entry(),
            {
                "checked_at": "2026-12-01T00:00:00Z",
                "packages": [],
                "github": gh(
                    public="unknown",
                    readme="unknown",
                    license_file="unknown",
                    security_file="unknown",
                    changelog_file="unknown",
                    readme_has_setup="unknown",
                ),
            },
        )
        self.assertIsNone(r["score"])
        self.assertIn("license", r["pending_checks"])
        self.assertIn("80%", r["pending_note"]["en"])
        self.assertIn("80%", r["pending_note"]["zh"])
        self.assertIsNone(
            S.evaluate(entry(), {"checked_at": "2026-12-01T00:00:00Z", "packages": [], "github": gh()})["pending_note"]
        )

    def test_unchanged_servers_are_not_re_read(self):
        reg, sigs = self._base(["io.github.a/x", "io.github.a/y"])
        self.assertEqual(self._collect(reg, sigs), [])

    def test_weekly_slot_and_overdue_evidence_are_re_read(self):
        reg, sigs = self._base(["io.github.a/x"])
        self.assertEqual(
            self._collect(reg, sigs, _bucket=lambda n, days=7: int(time.time() // 86400) % 7), ["io.github.a/x"]
        )
        reg, sigs = self._base(["io.github.a/x"], hours=8 * 24)
        self.assertEqual(self._collect(reg, sigs), ["io.github.a/x"])

    def test_changed_registry_entry_is_re_read_even_without_a_newer_date(self):
        reg, sigs = self._base(["io.github.a/x"])
        sigs["io.github.a/x"]["entry_fp"] = "other"
        self.assertEqual(self._collect(reg, sigs), ["io.github.a/x"])

    def test_claim_whose_file_went_missing_is_still_checked_daily(
        self,
    ):  # the second missing check must come the next day
        reg, sigs = self._base(["io.github.a/x"])
        self.assertEqual(
            self._collect(reg, sigs, ledger={"io.github.a/x": {"active": True, "missing": 1}}), ["io.github.a/x"]
        )

    def test_new_commit_or_identity_change_triggers_a_re_read(self):
        import scan

        reg, sigs = self._base(
            ["io.github.a/x", "io.github.a/y", "io.github.a/z"], repo_id=1, owner_id=2, full_name="a/r", archived=False
        )

        def meta(old, **k):
            if "github" not in old["io.github.a/x"]:
                return 0  # the second call, after the scan
            old["io.github.a/x"]["github"]["head_oid"] = "c2"  # pushed to the default branch
            old["io.github.a/y"]["github"]["owner_id"] = 3  # transferred
            old["io.github.a/z"]["github"]["head_oid"] = "c1"  # unchanged
            return 3

        self._patch(scan, github_meta=meta)
        import scan as sc

        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump(sigs, open(os.path.join(d, "s.json"), "w"))
        seen = []
        self._patch(
            sc,
            server_signals=lambda e, api: (
                seen.append(e["server"]["name"]) or {"name": e["server"]["name"], "checked_at": "x"}
            ),
            _bucket=lambda n, days=7: -1,
        )
        sc.collect(os.path.join(d, "r.json"), os.path.join(d, "s.json"), use_api=True)
        self.assertEqual(sorted(seen), ["io.github.a/x", "io.github.a/y"])

    def test_full_scan_rechecks_fresh_heads_for_missing_files_only(self):
        import scan
        from unittest.mock import patch

        files, unchanged, complete = ("io.github.a/" + x for x in ("files", "unchanged", "complete"))
        reg, sigs = self._base([files, unchanged, complete], hours=2)
        for n, sig in sigs.items():
            sig["github"] = gh(
                **sig["github"],
                public=True,
                head_oid="c1",
                meta_at=sig["checked_at"],
                security_file="SECURITY.md" if n == complete else None,
            )
        queries, reads = [], []

        def post(url, payload, token):
            repos = re.findall(r'name: "([^"]+)"', payload["query"])
            queries.append(repos)
            return {
                "data": {
                    f"r{i}": {
                        "defaultBranchRef": {"name": "main", "target": {"oid": "c2" if repo == "files" else "c1"}}
                    }
                    for i, repo in enumerate(repos)
                }
            }

        def tree(owner, repo):
            reads.append(repo)
            return "c2", {"README.md", "SECURITY.md", "LICENSE", "CHANGELOG.md"}

        self._patch(scan, get_json_post=post, repo_tree=tree, http=lambda url: (200, b"## Install\n" * 40))
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, GITHUB_TOKEN="test"):
            rp, sp = (os.path.join(d, x) for x in ("reg", "sig"))
            for path, obj in ((rp, reg), (sp, sigs)):
                with open(path, "w") as f:
                    json.dump(obj, f)
            scan.collect(rp, sp, use_api=True, workers=1)
            with open(sp) as f:
                saved = json.load(f)
        self.assertEqual(queries, [["files", "unchanged"]])
        self.assertEqual(set(reads), {"files"})
        self.assertEqual(saved[files]["github"]["commit"], "c2")
        self.assertEqual(S.evaluate(reg[0], saved[files])["status"]["security"], "pass")

    def test_registry_reactivation_rechecks_archive_status_after_file_read(self):
        import history, improved, scan
        from pathlib import Path
        from unittest.mock import patch

        name = "io.github.alice/tool"
        at = "2026-12-15T22:00:00Z"
        before = entry(status="deprecated", updated=at)
        after = entry(status="active", updated="2026-12-15T23:00:00Z")
        sig = {
            "checked_at": at,
            "entry_fp": S.entry_fingerprint(before),
            "github": gh(public=True, commit="c1", head_oid="c1", meta_at=at),
        }
        status = S.evaluate(before, sig, now=NOW)["status"]
        self.assertEqual(status["active"], "miss")
        for check in ("security", "license", "versions", "docs", "setup", "ownership"):
            self.assertEqual(status[check], "pass")

        def post(url, payload, token):
            return {
                "data": {
                    "r0": {
                        "isArchived": True,
                        "pushedAt": sig["github"]["pushed_at"],
                        "defaultBranchRef": {"name": "main", "target": {"oid": "c1"}},
                    }
                }
            }

        tree = ("c1", {"README.md", "SECURITY.md", "LICENSE", "CHANGELOG.md"})
        self._patch(
            scan, get_json_post=post, repo_tree=lambda owner, repo: tree, http=lambda url: (200, b"## Install\n" * 40)
        )
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, GITHUB_TOKEN="test"):
            rp, sp = Path(d) / "reg", Path(d) / "sig"
            rp.write_text(json.dumps([after]))
            sp.write_text(json.dumps({name: sig}))
            history.update(d, [before], {name: sig}, date="2026-12-15")
            with patch("time.time", return_value=NOW.timestamp()):
                scan.collect(str(rp), str(sp), use_api=True, workers=1)
            saved = json.loads(sp.read_text())
            history.update(d, [after], saved, date="2026-12-16")
            active = S.evaluate(after, saved[name], now=NOW)["status"]["active"]
            self.assertEqual((saved[name]["github"]["archived"], active, improved.records(d)), (True, "miss", {}))

    def test_possible_fixes_come_after_waiting_claims_and_before_routine_work(self):
        import scan

        names = ["io.github.a/" + x for x in ("routine", "unchanged", "files", "registry", "waiting", "new")]
        routine, unchanged, files, registry, waiting, new = names
        reg, sigs = self._base(names, hours=2, public=True, security_file=None)
        del sigs[new]
        sigs[routine]["checked_at"] = "2020-01-02T00:00:00Z"
        reg[3]["server"]["version"] = "2.0.0"
        order = []

        def meta(old, **kw):
            for n in (files, unchanged):
                if old.get(n, {}).get("github"):
                    old[n]["github"]["head_oid"] = "c2" if n == files else "c1"
            return 2

        def read(e, api):
            n = e["server"]["name"]
            order.append(n)
            return {"name": n, "entry_fp": S.entry_fingerprint(e), "checked_at": sigs[unchanged]["checked_at"]}

        self._patch(scan, github_meta=meta, server_signals=read, _bucket=lambda n: -1)
        with tempfile.TemporaryDirectory() as d:
            rp, sp, cp = (os.path.join(d, x) for x in ("reg", "sig", "claims"))
            for path, obj in ((rp, reg), (sp, sigs), (cp, {waiting: {"active": True}})):
                with open(path, "w") as f:
                    json.dump(obj, f)
            scan.collect(rp, sp, use_api=True, workers=1, claims_path=cp)
            self.assertEqual(order, [waiting, files, registry, new, routine])
            order.clear()
            scan.collect(rp, sp, use_api=True, workers=1)
            self.assertEqual(order, [])

    def test_new_domain_claim_is_found_the_same_day(self):
        reg, sigs = self._base(["com.example/x", "com.example/y"])
        for n in sigs:
            sigs[n]["site"] = {"claim_domain": "example.com", "claim": None}
        got = self._collect(reg, sigs, _domain_claim=lambda d: {"servers": ["com.example/x"]})
        self.assertEqual(got, ["com.example/x", "com.example/y"])
        self.assertEqual(
            self._collect(reg, sigs, _domain_claim=lambda d: "unknown"), []
        )  # unreadable: no change assumed

    def test_metadata_skips_repositories_read_today(self):
        import scan

        recent = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        sigs = {
            "a": {"github": {"owner": "a", "repo": "r", "meta_at": recent}},
            "b": {"github": {"owner": "b", "repo": "r"}},
        }
        asked = []
        scan.github_meta(
            sigs, post=lambda q: asked.extend(re.findall(r'owner: "([^"]+)"', q)) or {"data": {}}, fresh_h=20
        )
        self.assertEqual(asked, ["b"])

    def test_expired_security_txt_stops_counting_and_is_re_read(self):
        e = entry(
            name="com.example/hosted",
            repo=None,
            remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}],
        )
        sig = {
            "checked_at": "2026-12-01T00:00:00Z",
            "packages": [],
            "site": {
                "docs_ok": True,
                "security_txt": "https://mcp.example.com/.well-known/security.txt",
                "security_txt_expires": "2026-12-10T00:00:00Z",
            },
        }
        before = S.evaluate(e, sig, now=datetime(2026, 12, 9, tzinfo=timezone.utc))
        after = S.evaluate(e, sig, now=datetime(2026, 12, 11, tzinfo=timezone.utc))
        self.assertEqual(before["status"]["security"], "pass")
        self.assertEqual(after["status"]["security"], "miss")
        import scan

        self.assertEqual(
            scan.security_txt_expires(b"Contact: x\nExpires: 2026-12-10T00:00:00.000Z\n"), "2026-12-10T00:00:00Z"
        )

    def test_early_places_in_one_scan_day_ignore_finishing_order(self):  # batch is the scan day, not the second
        def run(first_a, first_b):
            L = {}
            for n, oid, at in (("io.github.a/s", 1, first_a), ("io.github.b/s", 2, first_b)):
                L[n] = {
                    "active": True,
                    "kind": "github",
                    "owner": f"github:{oid}",
                    "repo_id": oid * 10,
                    "owner_id": oid,
                    "first_verified": at,
                    "last_verified": "2026-12-05T09:00:00Z",
                    "evidence": f"https://github.com/{n}",
                }
            C.EARLY_LIMIT, old = 1, C.EARLY_LIMIT
            try:
                C.award_early(L, "2026-12-05T10:00:00Z", {"taken_at": "2026-12-01T00:00:00Z", "names": list(L)})
            finally:
                C.EARLY_LIMIT = old
            return [n for n, r in L.items() if r.get("early_awarded")]

        self.assertEqual(
            run("2026-12-05T04:00:00Z", "2026-12-05T05:00:00Z"), run("2026-12-05T05:00:00Z", "2026-12-05T04:00:00Z")
        )

    def test_only_the_full_daily_run_settles_places(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        reg = [entry(name="io.github.alice/tool")]
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sigs = {
            "io.github.alice/tool": {
                "checked_at": now,
                "packages": [],
                "github": gh(
                    claim={"server": "io.github.alice/tool"},
                    repo_id=1,
                    owner_id=10,
                    fork=False,
                    meta_at=now,
                    repo_missing=False,
                ),
            }
        }
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump(sigs, open(os.path.join(d, "s.json"), "w"))
        old = os.environ.pop("MCP_OFFICIAL", None)
        try:
            C.main(os.path.join(d, "claims.json"), os.path.join(d, "r.json"), os.path.join(d, "s.json"))
            self.assertFalse(
                json.load(open(os.path.join(d, "claims.json")))["io.github.alice/tool"].get("early_awarded")
            )
            os.environ["MCP_OFFICIAL"] = "1"
            os.environ["SITE_NET_OK"] = "1"
            C.main(os.path.join(d, "claims.json"), os.path.join(d, "r.json"), os.path.join(d, "s.json"))
            self.assertTrue(
                json.load(open(os.path.join(d, "claims.json")))["io.github.alice/tool"].get("early_awarded")
            )
        finally:
            os.environ.pop("MCP_OFFICIAL", None)
            os.environ.pop("SITE_NET_OK", None)
            if old is not None:
                os.environ["MCP_OFFICIAL"] = old
