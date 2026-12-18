"""'Before you install' facts: secrets the Registry entry asks for, launch settings, OSV records for the exact version,
install-time scripts, and how they show on the server page and in the history. None of it touches the score."""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import before_install as BI  # noqa: E402
import history as H  # noqa: E402
import scan  # noqa: E402
import score as S  # noqa: E402

T = lambda en, zh: zh  # noqa: E731
E = lambda en, zh: en  # noqa: E731
esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")  # noqa: E731

GITHUB = {  # the shape of github/github-mcp-server's entry: a docker way with a nested secret, and a remote
    "server": {"name": "io.github.github/github-mcp-server", "packages": [{
        "registryType": "oci", "identifier": "ghcr.io/github/github-mcp-server", "version": "0.20.0",
        "runtimeArguments": [
            {"type": "named", "name": "-p", "value": "8085:8085"},
            {"type": "named", "name": "-e", "value": "GITHUB_PERSONAL_ACCESS_TOKEN={token}",
             "variables": {"token": {"isSecret": True, "isRequired": False}}},
            {"type": "named", "name": "-e", "value": "GITHUB_TOOLSETS=all"},
        ], "transport": {"type": "stdio"}}],
        "remotes": [{"type": "streamable-http", "url": "https://api.githubcopilot.com/mcp/",
                     "headers": [{"name": "Authorization", "value": "Bearer {token}", "isSecret": True}]}]}}


class Secrets(unittest.TestCase):
    def test_nested_secret_takes_the_name_it_fills_in(self):
        f = BI.facts(GITHUB, None, None)
        self.assertEqual(f[0]["secrets"], {"status": "declared", "items": [{"name": "GITHUB_PERSONAL_ACCESS_TOKEN", "where": "arg", "required": False}]})
        self.assertEqual(f[0]["startup"], {"runtime": "docker", "ports": [8085], "mounts": False})
        # a secret header whose placeholder is not a declared variable is still a secret to provide
        self.assertEqual(f[1]["secrets"]["items"], [{"name": "Authorization", "where": "header", "required": False}])

    def test_values_the_entry_fixes_are_not_asked_for_and_values_never_leave(self):
        raw = {"environmentVariables": [{"name": "MODE", "value": "prod", "isSecret": True},
                                        {"name": "API_KEY", "isSecret": True, "isRequired": True, "default": "sk-live-123"},
                                        {"name": "LOG", "isSecret": False}]}
        s = BI.secrets_of(raw, "package")
        self.assertEqual(s, {"status": "declared", "items": [{"name": "API_KEY", "where": "env", "required": True}]})
        self.assertNotIn("sk-live", json.dumps(s))
        self.assertEqual(BI.secrets_of({"environmentVariables": [{"name": "LOG"}]}, "package")["status"], "none_declared")

    def test_long_option_and_positional_hint_name_an_argument(self):
        raw = {"packageArguments": [{"type": "named", "name": "--api-key", "isSecret": True},
                                    {"type": "positional", "valueHint": "token", "isSecret": True, "isRequired": True},
                                    {"type": "named", "name": "--<script>", "isSecret": True}]}
        names = [(i["name"], i["required"]) for i in BI.secrets_of(raw, "package")["items"]]
        self.assertEqual(names, [("api-key", False), ("token", True), (None, False)])  # a name that fails the format shows as "a key"

    def test_a_shape_it_cannot_read_is_unknown_not_none(self):
        for raw in ({"environmentVariables": "API_KEY"}, {"environmentVariables": ["x"]}, {"transport": "http"},
                    {"packageArguments": [{"isSecret": True, "variables": []}]}):
            self.assertEqual(BI.secrets_of(raw, "package"), {"status": "unknown", "items": []})
        self.assertEqual(BI.secrets_of({"headers": {"a": 1}}, "remote")["status"], "unknown")

    def test_url_variables_of_a_remote(self):
        s = BI.secrets_of({"url": "https://x.example/{tenant}/mcp?key={key}", "variables": {"key": {"isSecret": True, "isRequired": True}, "tenant": {}}}, "remote")
        self.assertEqual(s["items"], [{"name": "key", "where": "url", "required": True}])


class Startup(unittest.TestCase):
    def test_ports_and_mounts_from_the_launch_settings(self):
        st = BI.startup({"runtimeArguments": [{"type": "positional", "value": "-p 127.0.0.1:3000:3000"}, {"type": "named", "name": "--publish", "value": "9000:80/tcp"},
                                              {"type": "named", "name": "-v", "value": "/tmp:/data"}, {"type": "named", "name": "-p", "value": "{port}:80"}]},
                        {"type": "oci"})
        self.assertEqual(st, {"runtime": "docker", "ports": [3000, 9000], "mounts": True})
        self.assertEqual(BI.startup({}, {"type": "npm"}), {"runtime": "npx", "ports": [], "mounts": False})
        self.assertEqual(BI.startup({"runtimeHint": "rm -rf /"}, {"type": "pypi"})["runtime"], "uvx")


QS = {  # GHSA-hrpp-h998-j3pp: several branches, each fixed in its own release
    "id": "GHSA-hrpp-h998-j3pp", "affected": [{"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
        {"introduced": "6.10.0"}, {"fixed": "6.10.3"}]}]}, {"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
            {"introduced": "6.9.0"}, {"fixed": "6.9.7"}]}]}, {"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
                {"introduced": "0"}, {"fixed": "6.2.4"}]}]}]}


class Osv(unittest.TestCase):
    def test_only_the_fix_of_the_range_that_holds_this_version(self):
        self.assertEqual(BI.fixed_versions(QS, "npm", "qs", "6.9.1"), ["6.9.7"])
        self.assertEqual(BI.fixed_versions(QS, "npm", "qs", "6.10.0"), ["6.10.3"])
        self.assertEqual(BI.fixed_versions(QS, "npm", "qs", "1.0.0"), ["6.2.4"])
        self.assertIsNone(BI.fixed_versions(QS, "npm", "qs", "6.9.7"))  # not in a range: not sure, the record still shows
        self.assertIsNone(BI.fixed_versions(QS, "npm", "qs", "latest"))
        self.assertIsNone(BI.fixed_versions(QS, "npm", "other", "6.9.1"))
        self.assertEqual(BI.fixed_versions({"affected": [{"package": {"ecosystem": "npm", "name": "a"}, "ranges": [{"type": "SEMVER", "events": [{"introduced": "1.0.0"}]}]}]},
                                           "npm", "a", "2.0.0"), [])  # affected from 1.0.0 on, no fix listed
        self.assertEqual(BI.fixed_versions({"affected": [{"package": {"ecosystem": "npm", "name": "a"}, "ranges": [{"type": "SEMVER", "events": [{"introduced": "1.0.0"}, {"fixed": "2.0.0-rc.1"}]}]}]},
                                           "npm", "a", "2.0.0-beta.2"), ["2.0.0-rc.1"])
        py = {"affected": [{"package": {"ecosystem": "PyPI", "name": "Mcp-X"}, "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.10"}]}]}]}
        self.assertEqual(BI.fixed_versions(py, "PyPI", "mcp-x", "1.9.0"), ["1.10"])
        self.assertIsNone(BI.fixed_versions(py, "PyPI", "mcp-x", "1.9rc1"))  # pre-releases are not compared

    def opener(self, pages, fail_at=None):
        calls = []

        def op(req, timeout=0):
            body = json.loads(req.data)
            calls.append(body)
            if fail_at is not None and len(calls) - 1 == fail_at:
                raise OSError("down")
            res = []
            for q in body["queries"]:
                p = pages.get((q["package"]["name"], q.get("page_token")))
                res.append(p if p is not None else {})
            return io.BytesIO(json.dumps({"results": res}).encode())
        return op, calls

    def test_pages_are_followed_and_a_part_that_failed_is_incomplete_not_lost(self):
        pages = {("a", None): {"vulns": [{"id": "X-1", "modified": "m"}], "next_page_token": "t2"}, ("a", "t2"): {"vulns": [{"id": "X-2", "modified": "m"}]},
                 ("b", None): {}}
        op, calls = self.opener(pages)
        r = BI.osv_query([("npm", "a", "1.0.0"), ("npm", "b", "1.0.0")], op)
        self.assertEqual(r[("npm", "a", "1.0.0")], {"ids": {"X-1": "m", "X-2": "m"}, "complete": True})
        self.assertEqual(r[("npm", "b", "1.0.0")], {"ids": {}, "complete": True})
        self.assertEqual(len(calls), 2)
        op, _ = self.opener(pages, fail_at=1)
        r = BI.osv_query([("npm", "a", "1.0.0"), ("npm", "b", "1.0.0")], op)
        self.assertEqual(r[("npm", "a", "1.0.0")], {"ids": {"X-1": "m"}, "complete": False})  # ids kept, marked incomplete
        op, _ = self.opener(pages, fail_at=0)
        self.assertEqual(BI.osv_query([("npm", "a", "1.0.0")], op), {})  # nothing read: unknown

    def test_statuses_for_one_way_to_install(self):
        osv = {"checked_at": "2026-12-18T03:00:00Z", "versions": {"npm|qs|6.9.1": {"ids": ["GHSA-hrpp-h998-j3pp", "W-1"], "complete": True},
                                                                   "npm|ok|1.0.0": {"ids": [], "complete": True},
                                                                   "npm|half|1.0.0": {"ids": ["Z-1"], "complete": False}},
               "details": {"GHSA-hrpp-h998-j3pp": QS, "W-1": {"withdrawn": "2026-01-01", "affected": []}}}
        v = lambda i, ver="1.0.0", t="npm": BI.vulnerabilities({"type": t, "id": i, "version": ver}, osv)  # noqa: E731
        self.assertEqual(v("qs", "6.9.1")["records"], [{"id": "GHSA-hrpp-h998-j3pp", "url": "https://osv.dev/vulnerability/GHSA-hrpp-h998-j3pp", "fixed_in": ["6.9.7"]}])
        self.assertEqual(v("qs", "6.9.1")["status"], "found")
        self.assertEqual(v("ok")["status"], "none_found")
        self.assertEqual(v("half")["status"], "incomplete")
        self.assertEqual(v("half")["records"][0]["fixed_in"], None)
        self.assertEqual(v("missing")["status"], "unknown")
        self.assertEqual(v("qs", None)["status"], "version_unknown")
        self.assertEqual(BI.vulnerabilities({"type": "npm", "id": "qs", "version": "6.9.1"}, None)["status"], "unknown")
        self.assertIsNone(v("img", "1", "oci"))

    def test_refresh_writes_the_cache_for_every_declared_version(self):
        reg = [{"server": {"name": "a", "packages": [{"registryType": "npm", "identifier": "qs", "version": "6.9.1"}, {"registryType": "oci", "identifier": "x", "version": "1"}]}}]

        def op(req, timeout=0):
            if req.data:
                return io.BytesIO(json.dumps({"results": [{"vulns": [{"id": "GHSA-hrpp-h998-j3pp", "modified": "m"}]}]}).encode())
            return io.BytesIO(json.dumps({**QS, "modified": "m", "summary": "<b>text never kept</b>"}).encode())
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "osv.json")
            out = BI.refresh(reg, p, op, now="2026-12-18T00:00:00Z")
            self.assertEqual(list(out["versions"]), ["npm|qs|6.9.1"])
            self.assertEqual(json.load(open(p))["details"]["GHSA-hrpp-h998-j3pp"]["modified"], "m")
            self.assertNotIn("text never kept", open(p).read())


class Scripts(unittest.TestCase):
    def test_npm_declarations(self):
        self.assertEqual(scan.npm_install_scripts({"scripts": {"postinstall": "node x", "test": "t", "install": " "}}), {"phases": ["postinstall"], "marked": False})
        self.assertEqual(scan.npm_install_scripts({"gypfile": True}), {"phases": [], "marked": True})
        self.assertIsNone(scan.npm_install_scripts(None))
        via = {"type": "npm", "id": "a", "version": "1"}
        self.assertEqual(BI.install_scripts(via, {"install_scripts": {"phases": ["postinstall"], "marked": True}}), {"status": "declared", "phases": ["postinstall"]})
        self.assertEqual(BI.install_scripts(via, {"install_scripts": {"phases": [], "marked": True}}), {"status": "marked"})
        self.assertEqual(BI.install_scripts(via, {"install_scripts": {"phases": [], "marked": False}}), {"status": "none_found"})
        self.assertEqual(BI.install_scripts(via, {}), {"status": "unknown"})
        self.assertEqual(BI.install_scripts({**via, "version": None}, {}), {"status": "version_unknown"})

    def test_pypi_wheels(self):
        via = {"type": "pypi", "id": "a", "version": "1"}
        self.assertEqual(BI.install_scripts(via, {"wheel": True}), {"status": "has_wheel"})
        self.assertEqual(BI.install_scripts(via, {"wheel": False}), {"status": "source_only"})
        self.assertEqual(BI.install_scripts(via, {}), {"status": "unknown"})


class Card(unittest.TestCase):
    def test_card_says_only_what_is_known_in_both_languages(self):
        f = BI.facts(GITHUB, None, None)
        zh, en = BI.card_html(f, T, esc), BI.card_html(f, E, esc)
        self.assertIn("装之前要知道", zh)
        self.assertIn("GITHUB_PERSONAL_ACCESS_TOKEN（可选）", zh)
        self.assertIn("会占用本机端口 8085", zh)
        self.assertIn("连接远程地址 api.githubcopilot.com", zh)
        self.assertIn("不计入透明度分", zh)
        self.assertIn("Before you install", en)
        self.assertNotIn("装之前", en)
        self.assertEqual(BI.card_html([], T, esc), "")

    def test_records_link_out_and_fixes_are_worded_by_certainty(self):
        v = {"status": "found", "checked_at": "2026-12-18T00:00:00Z", "records": [
            {"id": "A-1", "url": "https://osv.dev/vulnerability/A-1", "fixed_in": ["1.2.3"]},
            {"id": "A-2", "url": "https://osv.dev/vulnerability/A-2", "fixed_in": []},
            {"id": "<x>", "url": "https://osv.dev/vulnerability/%3Cx%3E", "fixed_in": None}]}
        line = BI._osv_line(v, T, esc)
        self.assertIn("已在 1.2.3 修复", line)
        self.assertIn("OSV 未列出可确认的修复版本", line)
        self.assertIn("修复情况见原文", line)
        self.assertNotIn("<x>", line)
        self.assertIn("2026-12-18", line)
        self.assertIn("没有全部读到", BI._osv_line({**v, "status": "incomplete"}, T, esc))
        self.assertIn("没有找到这个版本的记录", BI._osv_line({"status": "none_found", "checked_at": "2026-12-18"}, T, esc))


class History(unittest.TestCase):
    ENTRY = {"server": {"name": "io.github.a/b", "packages": [{"registryType": "npm", "identifier": "qs", "version": "6.9.1"}]}}

    def osv(self, ids, complete=True):
        return {"checked_at": "x", "versions": {"npm|qs|6.9.1": {"ids": ids, "complete": complete}}, "details": {"GHSA-hrpp-h998-j3pp": QS}}

    def test_record_changes_become_events_only_between_complete_reads(self):
        b0 = H.before(self.ENTRY, None, self.osv([]))
        b1 = H.before(self.ENTRY, None, self.osv(["GHSA-hrpp-h998-j3pp"]))
        b2 = H.before(self.ENTRY, None, self.osv(["GHSA-hrpp-h998-j3pp"], complete=False))
        base = {"score": 50, "version": "1", "repository": None, "owner": None, "registry_status": None, "rules": 1, "status": {}}
        ev = H.diff({"s": {**base, "before": b0}}, {"s": {**base, "before": b1}}, "2026-12-18")
        self.assertEqual([(e["type"], e["id"]) for e in ev], [("osv_record_listed", "GHSA-hrpp-h998-j3pp")])
        self.assertEqual(H.diff({"s": {**base, "before": b0}}, {"s": {**base, "before": b2}}, "d"), [])
        self.assertEqual(H.diff({"s": base}, {"s": {**base, "before": b1}}, "d"), [])  # a first read is no change
        ev = H.diff({"s": {**base, "before": b1}}, {"s": {**base, "before": b0}}, "d")
        self.assertEqual([e["type"] for e in ev], ["osv_record_unlisted"])

    def test_the_score_is_the_same_with_or_without_these_facts(self):
        sig = {"name": "io.github.a/b", "packages": [{"type": "npm", "identifier": "qs", "version": "6.9.1", "exists": True, "install_scripts": {"phases": ["postinstall"], "marked": False}}]}
        a = S.evaluate(self.ENTRY, sig)
        b = S.evaluate(self.ENTRY, {**sig, "packages": [{k: v for k, v in sig["packages"][0].items() if k != "install_scripts"}]})
        self.assertEqual(a.get("score"), b.get("score"))
        r1, r2 = H.record(self.ENTRY, sig, osv=self.osv(["GHSA-hrpp-h998-j3pp"])), H.record(self.ENTRY, sig)
        if r1:
            self.assertEqual({k: v for k, v in r1.items() if k != "before"}, r2)


if __name__ == "__main__":
    unittest.main()
