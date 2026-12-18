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
                     "headers": [{"name": "Authorization", "value": "Bearer {token}", "isSecret": True, "variables": {"token": {"isSecret": True}}}]}]}}


class Secrets(unittest.TestCase):
    def test_nested_secret_takes_the_name_it_fills_in(self):
        f = BI.facts(GITHUB, None, None)
        self.assertEqual(f[0]["secrets"], {"status": "declared", "items": [{"name": "GITHUB_PERSONAL_ACCESS_TOKEN", "where": "arg", "required": False}]})
        self.assertEqual(f[0]["startup"], {"runtime": "docker", "ports": [8085], "mounts": False})
        self.assertEqual(f[1]["secrets"]["items"], [{"name": "Authorization", "where": "header", "required": False}])
        self.assertEqual(f[1]["via"]["url"], "https://api.githubcopilot.com/mcp/")

    def test_a_placeholder_with_no_variable_is_written_as_is_and_unused_variables_are_not_asked_for(self):
        raw = {"headers": [{"name": "Authorization", "value": "Bearer {token}", "isSecret": True},  # unbound: a fixed value
                           {"name": "X-Mode", "value": "production", "variables": {"unused": {"isSecret": True}}},
                           {"name": "X-Key", "isSecret": True}]}
        self.assertEqual(BI.secrets_of(raw, "remote")["items"], [{"name": "X-Key", "where": "header", "required": False}])
        self.assertEqual(BI.secrets_of({"url": "https://x.example/mcp", "variables": {"key": {"isSecret": True}}}, "remote")["status"], "none_declared")
        self.assertEqual(BI.secrets_of({"headers": [{"name": "A", "isSecret": "true"}]}, "remote")["status"], "unknown")

    def test_nested_secrets_keep_their_names_and_are_never_merged(self):
        raw = {"packageArguments": [
            {"type": "named", "name": "--api-key", "value": "{key}", "variables": {"key": {"isSecret": True}}},
            {"type": "positional", "valueHint": "token", "value": "{t}", "variables": {"t": {"isSecret": True, "isRequired": True}}},
            {"type": "named", "name": "--auth", "value": "{user}:{pass}", "variables": {"user": {"isSecret": True}, "pass": {"isSecret": True, "isRequired": True}}},
            {"type": "named", "name": "-x", "isSecret": True}, {"type": "named", "name": "-y", "isSecret": True, "isRequired": True}]}
        items = [(i["name"], i["required"]) for i in BI.secrets_of(raw, "package")["items"]]
        self.assertEqual(items, [("api-key", False), ("pass", True), ("token", True), ("user", False), (None, False), (None, True)])

    def test_values_the_entry_fixes_are_not_asked_for_and_values_never_leave(self):
        raw = {"environmentVariables": [{"name": "MODE", "value": "prod", "isSecret": True},
                                        {"name": "API_KEY", "isSecret": True, "isRequired": True, "default": "sk-live-123"},
                                        {"name": "LOG", "isSecret": False}]}
        s = BI.secrets_of(raw, "package")
        self.assertEqual(s, {"status": "declared", "items": [{"name": "API_KEY", "where": "env", "required": True}]})
        self.assertNotIn("sk-live", json.dumps(s))
        self.assertEqual(BI.secrets_of({"environmentVariables": [{"name": "LOG"}]}, "package")["status"], "none_declared")

    def test_long_option_and_positional_hint_name_an_argument(self):  # noqa: D102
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

    def test_ipv6_ports_named_volumes_memory_mounts_and_other_runtimes(self):
        a = lambda *x: {"runtimeArguments": [{"type": "named", "name": n, "value": v} for n, v in x]}  # noqa: E731
        self.assertEqual(BI.startup(a(("-p", "[::1]:8080:80")), {"type": "oci"})["ports"], [8080])
        self.assertEqual(BI.startup(a(("--mount", "type=tmpfs,dst=/app"), ("-v", "mydata:/data")), {"type": "oci"})["mounts"], False)
        self.assertEqual(BI.startup(a(("--mount", "type=bind,src=/home,dst=/h")), {"type": "oci"})["mounts"], True)
        self.assertEqual(BI.startup(a(("-v", "{dir}:/data")), {"type": "oci"})["mounts"], None)  # not sure: said so
        self.assertEqual(BI.startup({"runtimeHint": "npx", **a(("-v", "/x:/y"), ("-p", "80:80"))}, {"type": "npm"}), {"runtime": "npx", "ports": [], "mounts": False})
        self.assertEqual(BI.startup(a(("-p", "²:80"), ("-p", "99999:1")), {"type": "oci"})["ports"], [])  # odd values never break the build


QS = {  # GHSA-hrpp-h998-j3pp: several branches, each fixed in its own release
    "id": "GHSA-hrpp-h998-j3pp", "affected": [{"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
        {"introduced": "6.10.0"}, {"fixed": "6.10.3"}]}]}, {"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
            {"introduced": "6.9.0"}, {"fixed": "6.9.7"}]}]}, {"package": {"ecosystem": "npm", "name": "qs"}, "ranges": [{"type": "SEMVER", "events": [
                {"introduced": "0"}, {"fixed": "6.2.4"}]}]}]}


class Osv(unittest.TestCase):
    def test_only_the_fix_of_the_range_that_holds_this_version(self):
        m = BI.match
        self.assertEqual(m(QS, "npm", "qs", "6.9.1"), (True, ["6.9.7"]))
        self.assertEqual(m(QS, "npm", "qs", "6.10.0"), (True, ["6.10.3"]))
        self.assertEqual(m(QS, "npm", "qs", "1.0.0"), (True, ["6.2.4"]))
        self.assertEqual(m(QS, "npm", "qs", "6.9.7"), (False, None))  # no range holds it
        self.assertEqual(m(QS, "npm", "qs", "latest"), (None, None))  # not sure
        self.assertEqual(m(QS, "npm", "other", "6.9.1"), (False, None))
        one = lambda evs, eco="npm", n="a": {"affected": [{"package": {"ecosystem": eco, "name": n}, "ranges": [{"type": "SEMVER" if eco == "npm" else "ECOSYSTEM", "events": evs}]}]}  # noqa: E731
        self.assertEqual(m(one([{"introduced": "1.0.0"}]), "npm", "a", "2.0.0"), (True, []))  # affected from 1.0.0 on, no fix listed
        self.assertEqual(m(one([{"introduced": "1.0.0"}, {"fixed": "2.0.0-rc.1"}]), "npm", "a", "2.0.0-beta.2"), (True, ["2.0.0-rc.1"]))
        self.assertEqual(m(one([{"introduced": "1.0.0"}, {"fixed": "3.0.0"}, {"introduced": "2.0.0"}, {"fixed": "1.5.0"}]), "npm", "a", "1.2.0"), (True, ["1.5.0"]))  # events in any order
        self.assertEqual(m(one([{"introduced": "0"}, {"last_affected": "1.4.0"}]), "npm", "a", "1.4.0"), (True, []))
        self.assertEqual(m(one([{"introduced": "0"}, {"last_affected": "1.4.0"}]), "npm", "a", "1.4.1"), (False, None))
        self.assertEqual(m(one([{"introduced": "0"}, {"limit": "1.0.0"}]), "npm", "a", "1.2.0"), (False, None))
        self.assertEqual(m(one([{"introduced": "0"}, {"fixed": "x.y"}]), "npm", "a", "1.2.0"), (None, None))
        self.assertEqual(m({"affected": [{"package": {"ecosystem": "npm", "name": "a"}, "versions": ["1.2.0"]}]}, "npm", "a", "1.2.0"), (True, []))
        py = one([{"introduced": "0"}, {"fixed": "1.10"}], "PyPI", "Mcp-X")
        self.assertEqual(m(py, "PyPI", "mcp-x", "1.9.0"), (True, ["1.10"]))
        self.assertEqual(m(py, "PyPI", "mcp-x", "1.9rc1"), (None, None))  # pre-releases are not compared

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
        osv = {"checked_at": "2026-12-18T03:00:00Z", "versions": {"npm|qs|6.9.1": {"ids": {"GHSA-hrpp-h998-j3pp": "m", "W-1": "m"}, "complete": True},
                                                                   "npm|ok|1.0.0": {"ids": {}, "complete": True},
                                                                   "npm|half|1.0.0": {"ids": {"Z-1": "m"}, "complete": False},
                                                                   "npm|old|1.0.0": {"ids": {"O-1": "new"}, "complete": True}},
               "details": {"GHSA-hrpp-h998-j3pp": {**QS, "modified": "m"}, "W-1": {"modified": "m", "withdrawn": "2026-01-01", "affected": []},
                           "O-1": {**QS, "modified": "old"}}}
        v = lambda i, ver="1.0.0", t="npm": BI.vulnerabilities({"type": t, "id": i, "version": ver}, osv)  # noqa: E731
        self.assertEqual(v("qs", "6.9.1")["records"], [{"id": "GHSA-hrpp-h998-j3pp", "url": "https://osv.dev/vulnerability/GHSA-hrpp-h998-j3pp", "matched": True, "fixed_in": ["6.9.7"]}])
        self.assertEqual(v("old")["status"], "incomplete")  # details of an older revision: not used, read not complete
        self.assertEqual(v("old")["records"][0]["matched"], None)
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

        down = False

        def op(req, timeout=0):
            if req.data:
                return io.BytesIO(json.dumps({"results": [{"vulns": [{"id": "GHSA-hrpp-h998-j3pp", "modified": "m"}]}]}).encode())
            if down:
                raise OSError("down")
            return io.BytesIO(json.dumps({**QS, "modified": "m", "summary": "<b>text never kept</b>"}).encode())
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "osv.json")
            down = True  # the record's details cannot be read: the version's read is incomplete
            out = BI.refresh(reg, p, op, now="2026-12-18T00:00:00Z")
            self.assertEqual(out["versions"]["npm|qs|6.9.1"], {"ids": {"GHSA-hrpp-h998-j3pp": "m"}, "complete": False})
            down = False
            out = BI.refresh(reg, p, op, now="2026-12-18T00:00:00Z")
            self.assertEqual(list(out["versions"]), ["npm|qs|6.9.1"])
            self.assertTrue(out["versions"]["npm|qs|6.9.1"]["complete"])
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
        self.assertEqual(BI.install_scripts(via, {"dists": ["bdist_wheel", "sdist"]}), {"status": "has_wheel"})
        self.assertEqual(BI.install_scripts(via, {"dists": ["sdist"]}), {"status": "source_only"})
        self.assertEqual(BI.install_scripts(via, {"dists": []}), {"status": "no_files"})  # PyPI's own sample has an empty release
        self.assertEqual(BI.install_scripts(via, {"dists": ["bdist_egg"]}), {"status": "unknown"})
        self.assertEqual(BI.install_scripts(via, {}), {"status": "unknown"})


class Card(unittest.TestCase):
    def test_card_says_only_what_is_known_in_both_languages(self):
        f = BI.facts(GITHUB, None, None)
        zh, en = BI.card_html(f, T, esc), BI.card_html(f, E, esc)
        self.assertIn("装之前要知道", zh)
        self.assertIn("GITHUB_PERSONAL_ACCESS_TOKEN（可选，填在启动参数）", zh)
        self.assertIn("会占用本机端口 8085", zh)
        self.assertIn("连接远程地址 https://api.githubcopilot.com/mcp/", zh)
        self.assertIn("不计入透明度分", zh)
        self.assertIn("Before you install", en)
        self.assertNotIn("装之前", en)
        self.assertEqual(BI.card_html([], T, esc), "")
        many = BI.card_html([{"via": {"type": "npm", "id": f"p{i}", "version": "1"}, "secrets": {"status": "none_declared", "items": []}} for i in range(9)], T, esc)
        self.assertEqual(many.count("<h4>"), 9)  # every way stays on the page
        self.assertIn("另外 5 种安装方式", many)
        self.assertIn("安装时会不会运行脚本，今天没能读到", BI._scripts_line({"status": "unknown"}, T, esc))

    def test_remote_addresses_never_show_keys(self):
        for url, shown in [("https://u:p@x.example/mcp?api_key=sk-example-123#f", "https://x.example/mcp"),
                           ("https://x.example/sk-abcdef/mcp", "https://x.example/…/mcp"),
                           ("https://x.example:8443/t/9f8e7d6c5b4a39281706aBcD/mcp", "https://x.example:8443/t/…/mcp"),
                           ("https://x.example/{tenant}/mcp", "https://x.example/{tenant}/mcp"),
                           ("https://[invalid.example/mcp", None), ("ftp://x.example/", None)]:
            self.assertEqual(BI.public_url(url), shown)
        f = BI.facts({"server": {"remotes": [{"type": "sse", "url": "https://u:p@x.example/mcp?key=sk-1"}, {"type": "sse", "url": "https://[bad"}]}}, None, None)
        self.assertNotIn("sk-1", json.dumps(f))
        self.assertNotIn(":p@", json.dumps(f))
        self.assertIn("连接远程地址", BI.card_html(f, T, esc))

    def test_records_link_out_and_fixes_are_worded_by_certainty(self):
        v = {"status": "found", "checked_at": "2026-12-18T00:00:00Z", "records": [
            {"id": "A-1", "url": "https://osv.dev/vulnerability/A-1", "matched": True, "fixed_in": ["1.2.3"]},
            {"id": "A-2", "url": "https://osv.dev/vulnerability/A-2", "matched": True, "fixed_in": []},
            {"id": "A-3", "url": "https://osv.dev/vulnerability/A-3", "matched": True, "fixed_in": None},
            {"id": "<x>", "url": "https://osv.dev/vulnerability/%3Cx%3E", "matched": None, "fixed_in": None}]}
        line = BI._osv_line(v, T, esc)
        self.assertIn("已在 1.2.3 修复", line)
        self.assertIn("OSV 未列出可确认的修复版本", line)
        self.assertIn("修复情况见原文", line)
        self.assertIn("是否影响这个版本未确认", line)
        self.assertIn("返回 4 条记录", line)
        self.assertNotIn("<x>", line)
        self.assertIn("2026-12-18", line)
        self.assertIn("没有全部读到", BI._osv_line({**v, "status": "incomplete"}, T, esc))
        self.assertIn("没有找到这个版本的记录", BI._osv_line({"status": "none_found", "checked_at": "2026-12-18"}, T, esc))


class History(unittest.TestCase):
    ENTRY = {"server": {"name": "io.github.a/b", "packages": [{"registryType": "npm", "identifier": "qs", "version": "6.9.1"}]}}

    def osv(self, ids, complete=True):
        return {"checked_at": "2026-12-18T01:00:00Z", "versions": {"npm|qs|6.9.1": {"ids": {i: "m" for i in ids}, "complete": complete}}, "details": {"GHSA-hrpp-h998-j3pp": {**QS, "modified": "m"}}}

    def test_record_changes_become_events_only_between_complete_reads(self):
        b0 = H.before(self.ENTRY, None, self.osv([]))
        b1 = H.before(self.ENTRY, None, self.osv(["GHSA-hrpp-h998-j3pp"]))
        b2 = H.before(self.ENTRY, None, self.osv(["GHSA-hrpp-h998-j3pp"], complete=False))
        base = {"score": 50, "version": "1", "repository": None, "owner": None, "registry_status": None, "rules": 1, "status": {}}
        ev = H.diff({"s": {**base, "before": b0}}, {"s": {**base, "before": b1}}, "2026-12-18")
        self.assertEqual([(e["type"], e["id"]) for e in ev], [("osv_record_listed", "GHSA-hrpp-h998-j3pp")])
        import build as BD
        self.assertIn("本次新返回记录", BD._event(ev[0]))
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
        self.assertEqual({k: v for k, v in r1.items() if k != "before"}, {k: v for k, v in r2.items() if k != "before"})

    def test_install_scripts_are_kept_when_vulnerability_records_cannot_be_read(self):
        sig = {"packages": [{"type": "npm", "identifier": "qs", "version": "6.9.1", "install_scripts": {"phases": ["postinstall"], "marked": False}}]}
        self.assertEqual(H.before(self.ENTRY, sig, None), {"npm:qs@6.9.1": {"scripts": ["declared", "postinstall"]}})
        b = H.before(self.ENTRY, sig, self.osv([]))
        self.assertEqual(b["npm:qs@6.9.1"]["osv_read"], "2026-12-18")

    def test_an_old_read_is_never_recorded_as_today(self):
        o = self.osv([])
        self.assertIs(H.osv_of_day(o, "2026-12-18"), o)
        self.assertIsNone(H.osv_of_day(o, "2026-12-19"))
        self.assertIsNone(H.osv_of_day(None, "2026-12-19"))

if __name__ == "__main__":
    unittest.main()
