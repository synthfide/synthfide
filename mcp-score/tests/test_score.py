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
        e = entry(name="com.example/mcp", repo=None, packages=[], website="https://docs.example.com/mcp",
                  remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}])
        sig = {"packages": [], "site": {"docs_ok": True, "security_txt": "https://example.com/.well-known/security.txt"}}
        r = self.ev(e, sig)
        self.assertEqual(r["kind"], "remote")
        self.assertEqual(r["status"]["license"], "na")
        self.assertEqual(r["status"]["versions"], "na")
        self.assertEqual(r["score"], 100)

    def test_unknown_is_not_counted_against_and_blocks_100(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown")})
        self.assertEqual(r["status"]["security"], "unknown")
        self.assertEqual(r["score"], 99)  # all completed checks pass, but 100 needs every check
        r2 = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file="unknown", license_file=False)})
        r3 = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(license_file=False)})
        self.assertGreaterEqual(r2["score"], r3["score"] - 1)  # pending never lowers a score
        self.assertEqual(r["pending"], 5)
        self.assertNotIn("security", [t["id"] for t in r["tips"]])

    def test_ownership_lookup_failure_is_pending_not_miss(self):  # S03
        e = entry(name="com.example/tool", packages=NPM)
        r = self.ev(e, {"packages": [npm_sig()], "github": gh(declares="unknown")})
        self.assertEqual(r["status"]["ownership"], "unknown")

    def test_full_score_needs_every_check(self):  # S04
        e = entry(name="com.example/mcp", repo=None, packages=[], website="https://example.com/mcp",
                  remotes=[{"type": "streamable-http", "url": "https://mcp.example.com/mcp"}])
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
            r = self.ev(entry(packages=NPM, updated=d), {"packages": [npm_sig(last_release=d)], "github": gh(pushed_at=d)})
            self.assertEqual(r["status"]["recent"], want, days)

    def test_new_project_gets_full_maintenance(self):
        d = (NOW - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = self.ev(entry(packages=NPM, updated=d), {"packages": [npm_sig(versions=1, last_release=d)], "github": gh(changelog_file=None)})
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
        sig = {"packages": [npm_sig(repository="https://github.com/famous/project")],
               "github_candidate": {"owner": "famous", "repo": "project", "via": "npm", "declares": None}}
        r = self.ev(e, sig)
        self.assertEqual(r["status"]["source_link"], "miss")
        self.assertEqual(r["status"]["docs"], "miss")
        self.assertIn("does not yet declare", r["evidence"]["source_link"]["en"])

    def test_unreachable_repository(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(public=False, readme=None, license_file=None,
                                          security_file=None, changelog_file=None, readme_has_setup=None)})
        self.assertEqual(r["status"]["source_link"], "miss")
        self.assertIn("not publicly readable", r["evidence"]["source_link"]["en"])
        self.assertEqual(r["status"]["ownership"], "miss")

    def test_short_readme_explains_itself(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(readme_bytes=100)})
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

    def test_claim_never_changes_score(self):
        a = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(claim={"server": "io.github.alice/tool"})})
        b = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()})
        self.assertEqual(a["score"], b["score"])

    def test_stars_never_change_the_score(self):
        a = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=0, security_file=None)})
        b = self.ev(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(stars=99999, security_file=None)})
        self.assertEqual(a["score"], b["score"])

    def test_tips_never_exceed_100(self):
        r = self.ev(entry(packages=NPM), {"packages": [npm_sig(license=None, versions=1)], "github": gh(security_file=None, license_file=None, changelog_file=None)})
        self.assertLessEqual(r["score"] + sum(t["gain"] for t in r["tips"]), 101)
        self.assertTrue(all(t["en"] and t["zh"] for t in r["tips"]))


import claims as C  # noqa: E402


class Claims(unittest.TestCase):
    def sig(self, owner="alice", repo="tool", claim=None, fork=False, repo_id=1, owner_id=10, **kw):
        return {"packages": [], "github": gh(owner=owner, repo=repo, claim=claim, fork=fork, repo_id=repo_id, owner_id=owner_id, **kw)}

    def test_claim_needs_exact_name_in_listed_repo(self):  # C07
        L = C.update({}, ["io.github.alice/tool", "io.github.bob/x"], {
            "io.github.alice/tool": self.sig(claim={"server": "io.github.alice/tool"}),
            "io.github.bob/x": self.sig(owner="bob", repo="x", repo_id=2, owner_id=20)})
        self.assertTrue(L["io.github.alice/tool"]["active"])
        self.assertNotIn("io.github.bob/x", L)

    def test_wrong_name_and_wildcard_do_not_claim(self):  # C08
        L = C.update({}, ["a/1", "a/2"], {"a/1": self.sig(claim={"server": "a/other"}),
                                          "a/2": self.sig(claim={"servers": ["a/*"]})})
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
        C.update(L2, [n], {n: self.sig(claim={"server": n}, repo_id=777)}, now="2026-12-02T00:00:00Z")  # deleted and re-created
        self.assertFalse(L2[n]["active"])

    def test_one_file_can_list_several_servers(self):
        doc = {"servers": ["io.github.alice/a", "io.github.alice/b"]}
        L = C.update({}, ["io.github.alice/a", "io.github.alice/b"], {
            "io.github.alice/a": self.sig(claim=doc), "io.github.alice/b": self.sig(claim=doc)})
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
        L = C.update({}, [n, "io.github.alice/other"], {n: self.sig(claim={"servers": [n, "io.github.alice/other"]}),
                                                        "io.github.alice/other": self.sig(claim={"servers": [n, "io.github.alice/other"]})},
                     now="2026-12-01T00:00:00Z")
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
        d = tempfile.mkdtemp()
        reg = [entry(name=n, packages=NPM) for n in names]
        json.dump(reg, open(os.path.join(d, "r.json"), "w"))
        json.dump({n: dict(s, packages=[npm_sig()]) for n, s in sigs.items()}, open(os.path.join(d, "s.json"), "w"))
        json.dump(ledger, open(os.path.join(d, "c.json"), "w"))
        build.main(os.path.join(d, "r.json"), os.path.join(d, "s.json"), os.path.join(d, "out"), False, os.path.join(d, "c.json"))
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
            sigs = {n: self.sig(owner=f"u{i}", repo="s", repo_id=i + 1, owner_id=100 + i, claim={"server": n}) for i, n in enumerate(names)}
            L = C.update({}, names[:2], sigs, now="2026-12-01T00:00:00Z")
            C.update(L, names[:1], {names[0]: self.sig(owner="u0", repo="s", repo_id=1, owner_id=100, claim={"servers": []})}, now="2026-12-02T00:00:00Z")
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
        mk = lambda i, owner_id, repo_id: self.sig(owner=f"o{owner_id}", repo=f"r{i}", repo_id=repo_id, owner_id=owner_id, claim={"server": f"io.github.o{owner_id}/s{i}"})
        names = {"io.github.o1/s1": mk(1, 1, 11), "io.github.o1/s0": mk(0, 1, 10),   # same owner: alphabetically first wins
                 "io.github.o2/s2": mk(2, 2, 20), "io.github.o3/s3": mk(3, 3, 30),   # o3 is deprecated in the Registry
                 "io.github.o4/s4": mk(4, 4, 40)}                                     # o4 joined the Registry after launch
        snap = {"taken_at": "2026-12-01T00:00:00Z", "names": ["io.github.o1/s1", "io.github.o1/s0", "io.github.o2/s2", "io.github.o3/s3"]}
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
        recs = {"com.example.api/a": {"kind": "domain", "owner": "domain:api.example.com"},
                "com.example.mcp/b": {"kind": "domain", "owner": "domain:mcp.example.com"}}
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
        sigs = {n: self.sig(owner=n.split("/")[0][10:], repo="r", repo_id=hash(n) % 10**6,
                            owner_id=(1 if "big" in n else 100 + int(n[11])), claim={"server": n}) for n in names}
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
        sig = {"packages": [], "site": {"claim_domain": "example.com", "claim_url": "https://example.com/.well-known/synthfide.json",
                                        "claim": {"server": n}}}
        L = C.update({}, [n], {n: sig})
        self.assertEqual(L[n]["owner"], "domain:example.com")


class ScanSafety(unittest.TestCase):
    def test_private_and_metadata_addresses_are_refused(self):
        import scan
        for u in ("https://169.254.169.254/latest/meta-data", "https://127.0.0.1/", "https://10.0.0.1/", "http://example.com/"):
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
        with mock.patch.dict(os.environ, {"SYNTHFIDE_PROXY_RESOLVES": ""}), \
             mock.patch.object(scan._socket, "getaddrinfo", return_value=answer), \
             mock.patch.object(scan._socket, "socket") as sock:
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


import history as Hs  # noqa: E402


class History(unittest.TestCase):
    NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)

    def setUp(self):
        self.d = tempfile.mkdtemp()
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
        self.assertIsNone(d["score"]); self.assertIsNone(d["tier"]); self.assertIsNone(d["pct"])

    def test_tiers_follow_public_thresholds(self):
        for sc, want in [(100, "platinum"), (98, "platinum"), (97, "gold"), (90, "gold"), (89, "silver"),
                         (80, "silver"), (79, "bronze"), (60, "bronze"), (59, "starter"), (0, "starter")]:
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

    def test_scene_page_is_self_contained(self):
        h = open(os.path.join(os.path.dirname(HERE), "card3d.html"), encoding="utf-8").read()
        self.assertNotRegex(h, r"(src|href)=\"https?://|url\(https?://|from \"https?://")
        for k in ("diamond", "platinum", "gold", "silver", "bronze", "starter", "pending"):
            self.assertIn(k + ":", h)

    def test_every_card_variant_composes_under_100kb(self):
        import card
        from PIL import Image
        d = tempfile.mkdtemp()
        scene = os.path.join(d, "s.png")
        Image.blend(Image.linear_gradient("L").resize((1200, 630)).convert("RGB"), Image.effect_noise((1200, 630), 30).convert("RGB"), 0.35).save(scene)  # film grain, like the real scenes
        base = card.card_data(self.base(), "en", {"scores": [10, 50, 95], "early_no": 7})
        for lang in ("en", "zh"):
            for sc, tier, streak in [(100, "diamond", 30), (100, "platinum", 3), (95, "gold", None), (85, "silver", None),
                                     (70, "bronze", None), (20, "starter", None), (None, None, None)]:
                x = dict(base, lang=lang, score=sc, tier=tier, streak=streak, delta=-2, title="标题 " * 40, name="a/" + "b" * 120)
                out = os.path.join(d, f"{lang}-{tier}.jpg")
                self.assertLessEqual(card.compose(x, scene, out), 100_000)
                self.assertEqual(Image.open(out).size, (1200, 630))

    def test_card_text_is_bilingual_and_says_not_security(self):
        import card
        self.assertIn("not a security certification", card.TXT["en"]["brand"])
        self.assertIn("不构成安全认证", card.TXT["zh"]["brand"])
        for lang in ("en", "zh"):
            self.assertIsNone(BANNED.search(" ".join(card.TXT[lang].values())))


class CardDrawing(unittest.TestCase):
    """The fast card drawing (scene picture + Pillow text) must say exactly what the data says, in the
    browser layout's positions. Pixel comparison with browser-drawn reference cards: verify_cards.py golden."""

    def draw(self, **kw):
        import card
        from PIL import Image
        d = card.card_data(S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh(security_file=None)}, now=NOW), "en")
        d.update(kw)
        scene = os.path.join(tempfile.mkdtemp(), "s.png")
        Image.new("RGB", (1200, 630), (20, 20, 20)).save(scene)
        calls = []
        real = card.draw_text
        def spy(img, x, top, text, *a, **k):
            calls.append((text, x, top))
            return real(img, x, top, text, *a, **k)
        card.draw_text = spy
        try:
            card.compose(d, scene, os.path.join(tempfile.mkdtemp(), "c.jpg"))
        finally:
            card.draw_text = real
        return d, {c[0]: c[1:] for c in calls}

    def test_every_value_on_the_card_comes_from_the_data(self):
        d, drawn = self.draw(early_no=37, delta=5, pct=77)
        for want in (d["title"], d["name"], str(d["score"]), "GOLD TIER", "77%", "▲ 5", f"{d['passed']}/{d['total']}",
                     "synthfide", "EARLY CLAIM · #037"):
            self.assertIn(want, drawn, want)

    def test_footer_sits_lower_without_early_claim_label(self):  # was 3-4 px too high (found by the browser comparison)
        _, with_pill = self.draw(early_no=1)
        _, without = self.draw(early_no=None)
        self.assertEqual(without["synthfide"][1] - with_pill["synthfide"][1], 4)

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
        self.assertEqual(verify_cards.missing_glyphs(d), [] if card._file_has_any("透") else sorted(set("".join(card.TXT["zh"].values())) - {c for c in "".join(card.TXT["zh"].values()) if card._has(c, False)}))

    def test_card_checks_run_before_publishing(self):
        for wf in ("mcp-score.yml", "mcp-score-dryrun.yml"):
            src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), ".github", "workflows", wf)).read()
            self.assertIn("verify_cards.py golden", src)
            self.assertIn("verify_cards.py site", src)
            self.assertIn("fonts-noto-core", src)

    def test_reference_cards_cover_every_tier_and_both_languages(self):
        items = json.load(open(os.path.join(HERE, "golden", "cards.json"), encoding="utf-8"))
        self.assertEqual({(i["tier"], i["lang"]) for i in items},
                         {(t, l) for t in ("diamond", "platinum", "gold", "silver", "bronze", "starter", None) for l in ("en", "zh")})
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
        self._patch(scan, repo_tree=lambda o, r: None, http=lambda url, **k: calls.append(url) or (404, b""),
                    get_json=lambda url, **k: calls.append(url))
        s = scan.github_signals("a", "gone", None, False, "io.github.a/gone")
        self.assertEqual(calls, [])
        self.assertFalse(s["public"])
        self.assertIsNone(s["readme"])

    def test_network_trouble_is_unknown_not_missing(self):
        import scan
        self._patch(scan, repo_tree=lambda o, r: scan.UNKNOWN, http=lambda url, **k: (0, b""), get_json=lambda url, **k: scan.UNKNOWN)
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
        wf = open(os.path.join(os.path.dirname(HERE), "..", ".github", "workflows", "mcp-score-audit.yml"), encoding="utf-8").read()
        self.assertRegex(wf, r"git pull[^\n]*--rebase[^\n]*&& git push")

    def test_site_script_has_no_undefined_lang_helper(self):  # mcp.js called lang() outside its scope
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js"), encoding="utf-8").read()
        page = js[js.index('var sec=document.querySelector(".srv")'):]  # server-page script: lang() is not in scope there
        self.assertNotRegex(page, r"(?<![\w.])lang\(\)")

    def test_scene_rendering_settings(self):  # glass rendered white, canvas overflowed at DPR 2, ACES shifted blue to purple
        h = open(os.path.join(os.path.dirname(HERE), "card3d.html"), encoding="utf-8").read()
        self.assertIn("NeutralToneMapping", h)
        self.assertIn("scene.background = bg", h)  # background painted inside WebGL so glass refracts it
        self.assertIn("width:1200px!important;height:630px!important", h)

    def test_semi_transparent_card_text_is_blended(self):  # card text alpha was ignored on RGB pictures
        import card
        from PIL import Image
        img = Image.new("RGB", (300, 60), (0, 0, 0))
        card.draw_text(img, 5, 5, "MMMM", 40, 700, "#ffffff", alpha=0.5)
        self.assertLess(max(p[0] for p in img.getdata()), 140)

    def test_card_digits_are_tabular(self):  # proportional digits made card numbers wider than the design
        import card
        if card.tnum() is None:
            self.skipTest("Raqm layout engine not installed")
        self.assertAlmostEqual(card.text_width("95", 250, 700, -18.75), 280.5, delta=1)

    def test_early_claim_numbers_follow_award_order(self):
        sig = lambda o, i: {"github": gh(owner=o, repo="r", claim={"server": f"io.github.{o}/r"}, repo_id=i, owner_id=1000 + i, fork=False,
                                         full_name=f"{o}/r")}
        names = [f"io.github.o{i}/r" for i in range(5)]
        L = C.update({}, names, {n: sig(f"o{i}", i) for i, n in enumerate(names)})
        nos = sorted(r["early_no"] for r in L.values() if r.get("early"))
        self.assertEqual(nos, list(range(1, len(nos) + 1)))

    def test_card_cache_drops_stale_versions(self):
        import card
        from PIL import Image
        d = tempfile.mkdtemp()
        scene = os.path.join(d, "s.png"); Image.new("RGB", (1200, 630), (20, 20, 20)).save(scene)
        stale = os.path.join(d, "cache", "a", "en-old.jpg"); os.makedirs(os.path.dirname(stale)); open(stale, "w").write("x")
        data = card.card_data(S.evaluate(entry(packages=NPM), {"packages": [npm_sig()], "github": gh()}), "en")
        json.dump([[data, scene, os.path.join(d, "cache", "a", "en-new.jpg"), os.path.join(d, "site", "a.jpg")]], open(os.path.join(d, "cards.json"), "w"))
        self.assertEqual(card.compose_all(d, workers=1), 0)
        self.assertFalse(os.path.exists(stale))
        self.assertTrue(os.path.exists(os.path.join(d, "site", "a.jpg")))


    # ---- found in the pre-launch review with GPT-6.3; each test reproduced the problem before the fix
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
        claim_doc = {"server": "io.github.a/b"}
        meta = {"id": 1, "owner": {"id": 2}, "fork": False, "full_name": "a/b", "archived": True,
                "pushed_at": "2020-01-01T00:00:00Z", "stargazers_count": 5}
        self._patch(scan, repo_tree=lambda o, r: ("c", {"README.md", ".github/synthfide.json"}),
                    http=lambda url, **k: (200, b"# b\n" + b"x" * 400),
                    get_json=lambda url, **k: claim_doc if url.endswith("synthfide.json") else meta)
        old = scan._api["left"]
        scan._api["left"] = 0
        self.addCleanup(lambda: scan._api.__setitem__("left", old))
        s = scan.github_signals("a", "b", None, True, "io.github.a/b")
        self.assertEqual((s["repo_id"], s["owner_id"]), (1, 2))
        self.assertEqual((s["archived"], s["pushed_at"]), (scan.UNKNOWN, scan.UNKNOWN))
        self.assertNotIn("stars", s)

    def test_early_place_stays_bound_to_the_winning_repository(self):
        n, m = "io.github.alice/tool", "io.github.alice/other"
        L = C.update({}, [n], {n: self._csig(n, "2026-12-01T00:00:00Z")}, now="2026-12-01T00:00:00Z")
        self.assertTrue(L[n]["early"])
        L[n]["repo_id"] = 555  # the record later points at another repository
        C.update(L, [m], {m: self._csig(m, "2026-12-02T00:00:00Z", repo="other", repo_id=1, owner_id=77)},
                 now="2026-12-02T00:00:00Z")
        self.assertFalse(L[m].get("early"))  # repository 1 already won a place
        self.assertEqual(L[n]["early_repo_id"], 1)

    def test_unreadable_readme_is_pending_not_too_short(self):
        r = S.evaluate(entry(packages=NPM), {"packages": [npm_sig()],
                                             "github": gh(readme_bytes=None, readme_has_setup=S.U)}, now=NOW)
        self.assertEqual(r["status"]["docs"], S.U)

    def test_package_check_in_progress_is_pending(self):
        two = NPM + [{"registryType": "pypi", "identifier": "tool", "version": "1.0.0"}]
        r = S.evaluate(entry(packages=two), {"packages": [npm_sig(exists=False), npm_sig(type="pypi", exists=S.U)],
                                             "github": gh()}, now=NOW)
        self.assertEqual(r["status"]["distribution"], S.U)

    def test_future_dates_are_not_maintenance_evidence(self):
        e = entry(packages=NPM, updated="2023-01-01T00:00:00Z")
        r = S.evaluate(e, {"packages": [npm_sig(last_release="2099-01-01T00:00:00Z")],
                           "github": gh(pushed_at="2023-01-01T00:00:00Z")}, now=NOW)
        self.assertEqual(r["evidence"]["recent"], "2023-01-01")

    def test_naive_dates_do_not_crash(self):
        r = S.evaluate(entry(packages=NPM, updated="2026-12-01T00:00:00"), {"packages": [npm_sig()], "github": gh()}, now=NOW)
        self.assertEqual(r["status"]["recent"], "pass")

    def test_history_verify_checks_the_events_file(self):
        d = tempfile.mkdtemp()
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

    def test_backdated_history_is_scored_as_of_that_date(self):
        d = tempfile.mkdtemp()
        reg = [entry(packages=NPM, updated="2026-01-01T00:00:00Z")]
        sig = {"io.github.alice/tool": {"github": gh(pushed_at="2026-01-01T00:00:00Z"),
                                        "packages": [npm_sig(last_release="2026-01-01T00:00:00Z")]}}
        Hs.update(d, reg, sig, "2026-02-01")
        snap = Hs._read_gz(os.path.join(d, "snapshots", "2026-02-01.json.gz"))
        self.assertEqual(snap["servers"]["io.github.alice/tool"]["status"]["recent"], "pass")

    def test_website_on_namespace_domain_is_not_ownership(self):  # audit: endpoint on a third-party host passed via the website
        e = entry(name="dev.rila/x", repo="https://github.com/rila/x", packages=[], website="https://rila.dev/x/",
                  remotes=[{"type": "streamable-http", "url": "https://mcp.host.example/?tools=rila/x"}])
        r = S.evaluate(e, {"packages": [], "github": gh(owner="rila", repo="x", declares=None)}, now=NOW)
        self.assertNotEqual(r["status"]["ownership"], "pass")

    def test_audit_with_too_few_comparisons_fails(self):
        import audit
        self.assertGreaterEqual(audit.MIN_COMPARED, 50)
        self.assertIs(audit.BANNED, S.BANNED)  # the audit no longer imports the tests

    def test_copy_button_says_copied_only_after_copying(self):  # the server page said "Copied" even when copying failed
        js = open(os.path.join(os.path.dirname(HERE), "static", "mcp.js"), encoding="utf-8").read()
        self.assertIn("writeText(text).then(done,fallback)", js)
        self.assertIn("if(ok)done()", js)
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

class HiddenRules(unittest.TestCase):
    """Rules nobody wrote down, checked on many random cases (property tests)."""
    N = 400

    def rnd_case(self, rng):
        files = {k: rng.choice([None, "unknown", v]) for k, v in
                 (("readme", "README.md"), ("license_file", "LICENSE"), ("security_file", "SECURITY.md"), ("changelog_file", "CHANGELOG.md"))}
        g = gh(readme_has_setup=rng.choice([True, False, None]), archived=rng.choice([False, True, "unknown"]),
               pushed_at=rng.choice(["2026-12-01T00:00:00Z", "2025-01-01T00:00:00Z", "unknown"]), **files)
        p = npm_sig(exists=rng.choice([True, False, "unknown"]), versions=rng.choice([1, 3]), license=rng.choice(["MIT", None]))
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
            sg2 = json.loads(json.dumps(sg)); sg2["github"][k] = {"readme": "README.md", "license_file": "LICENSE",
                                                                  "security_file": "SECURITY.md", "changelog_file": "CHANGELOG.md"}[k]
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
        scores = sorted(__import__("random").Random(4).randint(0, 100) for _ in range(500))
        prev_t, prev_p = -1, -1
        for s in range(101):  # the list always holds the server's own score, so nobody is "higher than 100%"
            ti, p = order.index(S.tier(s)), card.percentile(s, sorted(scores + [s]))
            self.assertGreaterEqual(ti, prev_t); self.assertGreaterEqual(p, prev_p)
            self.assertTrue(0 <= p < 100)
            prev_t, prev_p = ti, p
        self.assertNotEqual(S.tier(99, 999), "diamond")

    def test_score_does_not_depend_on_registry_order_or_repeats(self):
        import random
        rng = random.Random(5)
        cases = [self.rnd_case(rng) for _ in range(50)]
        a = [json.dumps(S.evaluate(e, s), sort_keys=True) for e, s in cases]
        b = [json.dumps(S.evaluate(e, s), sort_keys=True) for e, s in cases]
        self.assertEqual(a, b)

    def test_early_places_only_grow_are_capped_and_unique(self):
        import random
        rng = random.Random(6)
        names = [f"io.github.o{i % 40}/s{i}" for i in range(120)]
        sigs = {n: {"github": gh(owner=n.split("/")[0][10:], repo=n.split("/")[1], claim={"server": n}, repo_id=i,
                                 owner_id=1000 + int(n.split("/")[0][11:]), fork=False)} for i, n in enumerate(names)}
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
        sig = lambda n, i: {"github": gh(owner=n.split("/")[0][10:], repo="s", claim={"server": n}, repo_id=i, owner_id=500 + i, fork=False)}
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
        d = tempfile.mkdtemp()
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
