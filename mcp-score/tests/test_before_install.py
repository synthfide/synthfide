"""'Before you install' facts: required keys the Registry entry declares, the OSV record count for the exact version,
npm install-script declarations, and how they show on the server page and in the history. None of it touches the score."""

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

GITHUB = {  # the shape of github/github-mcp-server's entry: a docker way with arguments, and a remote with a header
    "server": {
        "name": "io.github.github/github-mcp-server",
        "packages": [
            {
                "registryType": "oci",
                "identifier": "ghcr.io/github/github-mcp-server",
                "version": "0.20.0",
                "runtimeArguments": [
                    {
                        "type": "named",
                        "name": "-e",
                        "value": "GITHUB_PERSONAL_ACCESS_TOKEN={token}",
                        "variables": {"token": {"isSecret": True, "isRequired": True}},
                    }
                ],
                "transport": {"type": "stdio"},
            }
        ],
        "remotes": [
            {
                "type": "streamable-http",
                "url": "https://api.githubcopilot.com/mcp/?key=sk-live-123",
                "headers": [
                    {
                        "name": "Authorization",
                        "value": "Bearer {token}",
                        "isSecret": True,
                        "variables": {"token": {"isSecret": True}},
                    }
                ],
            }
        ],
    }
}


def pkg(env=None, **kw):
    return {
        "server": {
            "name": "a",
            "packages": [
                {"registryType": "npm", "identifier": "a", "version": "1.0.0", "environmentVariables": env, **kw}
            ],
        }
    }


class Keys(unittest.TestCase):
    def test_only_secret_required_keys_left_to_you_are_named(self):
        env = [
            {"name": "API_KEY", "isSecret": True, "isRequired": True},
            {"name": "OPTIONAL_KEY", "isSecret": True},  # not required
            {"name": "FIXED", "isSecret": True, "isRequired": True, "value": ""},  # the entry sets it (even empty)
            {"name": "DEFAULTED", "isSecret": True, "isRequired": True, "default": "x"},  # has a default
            {"name": "LOG_LEVEL", "isRequired": True},
        ]  # not secret
        s = BI.facts(pkg(env), None, None)[0]["secrets"]
        self.assertEqual(s, {"keys": [{"name": "API_KEY", "where": "env"}], "other": True})
        self.assertEqual(
            BI.facts(pkg([env[0]]), None, None)[0]["secrets"],
            {"keys": [{"name": "API_KEY", "where": "env"}], "other": False},
        )

    def test_only_a_real_true_counts_and_odd_shapes_point_to_the_instructions(self):
        for odd in (
            {"name": "K", "isSecret": "true", "isRequired": True},
            {"name": "K", "isSecret": True, "isRequired": None},
            {"name": "--bad name", "isSecret": True, "isRequired": True},
            "K",
            None,
        ):
            self.assertEqual(BI.facts(pkg([odd]), None, None)[0]["secrets"], {"keys": [], "other": True}, odd)
        self.assertEqual(BI.facts(pkg("not a list"), None, None)[0]["secrets"], {"keys": [], "other": True})

    def test_arguments_and_address_variables_are_not_parsed(self):
        f = BI.facts(GITHUB, None, None)
        self.assertEqual(f[0]["secrets"], {"keys": [], "other": True})
        self.assertEqual(f[1]["secrets"], {"keys": [], "other": True})  # the header has a value: set by the entry
        self.assertEqual(f[1]["via"], {"type": "remote"})
        self.assertNotIn("sk-live", json.dumps(f))

    def test_values_never_leave(self):
        env = [
            {"name": "API_KEY", "isSecret": True, "isRequired": True, "description": "e.g. sk-example-999"},
            {"name": "B", "value": "sk-example-888"},
        ]
        self.assertNotIn("sk-example", json.dumps(BI.facts(pkg(env), None, None)))


class Osv(unittest.TestCase):
    @staticmethod
    def opener(pages, fail_at=None, results=None):
        calls = []

        def op(req, timeout=0):
            body = json.loads(req.data)
            calls.append(body)
            if fail_at is not None and len(calls) - 1 == fail_at:
                raise OSError("down")
            if results is not None:
                return io.BytesIO(json.dumps(results).encode())
            res = [pages.get((q["package"]["name"], q.get("page_token")), {}) for q in body["queries"]]
            return io.BytesIO(json.dumps({"results": res}).encode())

        return op, calls

    def test_every_page_is_read_before_a_count_is_given(self):
        pages = {
            ("a", None): {"vulns": [{"id": "X-1"}], "next_page_token": "t2"},
            ("a", "t2"): {"vulns": [{"id": "X-2"}, {"id": "X-1"}]},
            ("b", None): {},
        }
        op, calls = self.opener(pages)
        self.assertEqual(
            BI.osv_counts([("npm", "a", "1.0.0"), ("npm", "b", "1.0.0")], op),
            {("npm", "a", "1.0.0"): 2, ("npm", "b", "1.0.0"): 0},
        )
        self.assertEqual(len(calls), 2)
        op, _ = self.opener(pages, fail_at=1)  # second page lost: a has no count, b (done on page one) keeps its
        self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0"), ("npm", "b", "1.0.0")], op), {("npm", "b", "1.0.0"): 0})
        op, _ = self.opener(pages, fail_at=0)
        self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0")], op), {})
        for bad in (
            {"vulns": "x"},
            {"vulns": None},
            {"vulns": [{}]},
            {"vulns": [{"id": "A"}, None]},
            {"vulns": [{"id": ""}]},
            {"next_page_token": 5},
            {"error": "unavailable"},
            None,
        ):
            op, _ = self.opener({}, results={"results": [bad]})  # an answer of the wrong shape: no count
            self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0")], op), {}, bad)
        op, _ = self.opener({}, results={"results": [{}]})  # OSV's own empty answer: zero
        self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0")], op), {("npm", "a", "1.0.0"): 0})
        op, _ = self.opener({}, results={"results": []})  # fewer answers than questions
        self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0")], op), {})
        op, _ = self.opener({("a", None): {"next_page_token": "again"}, ("a", "again"): {"next_page_token": "again"}})
        self.assertEqual(BI.osv_counts([("npm", "a", "1.0.0")], op, pages=3), {})  # pages never end: no count

    def test_a_count_is_shown_only_for_a_version_read_in_full(self):
        osv = {"checked_at": "2026-12-18T03:00:00Z", "versions": {"npm|qs|6.9.1": 2, "PyPI|p|1": 0, "npm|bad|1": "2"}}
        v = lambda i, ver="6.9.1", t="npm": BI.vulnerabilities({"type": t, "id": i, "version": ver}, osv)  # noqa: E731
        self.assertEqual(
            v("qs"), {"count": 2, "checked_at": "2026-12-18", "url": "https://osv.dev/list?q=qs&ecosystem=npm"}
        )
        self.assertEqual(v("p", "1", "pypi")["count"], 0)
        for x in (
            v("bad", "1"),
            v("missing"),
            v("qs", None),
            v("img", "1", "oci"),
            BI.vulnerabilities({"type": "npm", "id": "qs", "version": "6.9.1"}, None),
        ):
            self.assertIsNone(x)

    def test_refresh_counts_every_declared_npm_and_pypi_version(self):
        reg = [
            {
                "server": {
                    "name": "a",
                    "packages": [
                        {"registryType": "npm", "identifier": "qs", "version": "6.9.1"},
                        {"registryType": "oci", "identifier": "x", "version": "1"},
                        {"registryType": "pypi", "identifier": "p", "version": "2"},
                    ],
                }
            }
        ]
        op, calls = self.opener({("qs", None): {"vulns": [{"id": "G-1", "summary": "<b>text never kept</b>"}]}})
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "osv.json")
            out = BI.refresh(reg, p, op, now="2026-12-18T00:00:00Z")
            self.assertEqual(out["versions"], {"npm|qs|6.9.1": 1, "PyPI|p|2": 0})
            self.assertNotIn("text never kept", open(p).read())


class Scripts(unittest.TestCase):
    def test_npm_declarations(self):
        self.assertEqual(
            scan.npm_install_scripts({"scripts": {"postinstall": "node x", "test": "t", "install": " "}}),
            {"phases": ["postinstall"], "marked": False},
        )
        self.assertEqual(scan.npm_install_scripts({"gypfile": True}), {"phases": [], "marked": True})
        self.assertIsNone(scan.npm_install_scripts(None))
        via = {"type": "npm", "id": "a", "version": "1"}
        self.assertEqual(
            BI.install_scripts(via, {"install_scripts": {"phases": ["postinstall"], "marked": True}}),
            {"status": "declared", "phases": ["postinstall"]},
        )
        self.assertEqual(
            BI.install_scripts(via, {"install_scripts": {"phases": [], "marked": True}}),
            {"status": "declared", "phases": []},
        )
        self.assertEqual(
            BI.install_scripts(via, {"install_scripts": {"phases": [], "marked": False}}), {"status": "none_declared"}
        )
        for bad in ({}, {"install_scripts": {"phases": "x"}}, None):
            self.assertIsNone(BI.install_scripts(via, bad))
        self.assertIsNone(
            BI.install_scripts({"type": "pypi", "id": "a", "version": "1"}, {"install_scripts": {"phases": []}})
        )
        self.assertIsNone(BI.install_scripts({**via, "version": None}, {"install_scripts": {"phases": []}}))


class Card(unittest.TestCase):
    SIG = {
        "packages": [
            {
                "type": "npm",
                "identifier": "a",
                "version": "1.0.0",
                "install_scripts": {"phases": ["postinstall"], "marked": False},
            }
        ]
    }
    OSV = {"checked_at": "2026-12-18T03:00:00Z", "versions": {"npm|a|1.0.0": 3}}

    def test_card_says_only_what_is_known_in_both_languages(self):
        f = BI.facts(pkg([{"name": "API_KEY", "isSecret": True, "isRequired": True}]), self.SIG, self.OSV)
        zh, en = BI.card_html(f, T, esc), BI.card_html(f, E, esc)
        for s in (
            "装之前要知道",
            "需要你填写的密钥：API_KEY（安装时填写）",
            "2026-12-18 向公开的安全问题记录库 OSV 查询这个版本，返回 3 条记录",
            "这个版本声明了安装时会运行它自带的步骤",
            "不计入透明度分",
        ):
            self.assertIn(s, zh)
        for s in (
            "Before you install",
            "Keys you must fill in: API_KEY (set when you install it)",
            "returned 3 records",
            "says it runs its own steps while installing",
        ):
            self.assertIn(s, en)
        for word in ("环境变量", "请求头", "postinstall", "漏洞"):  # no technical words on the page
            self.assertNotIn(word, zh)
        self.assertNotIn("其他设置", zh)
        self.assertIn('href="https://osv.dev/list?q=a&amp;ecosystem=npm"', zh)

    def test_a_way_with_nothing_known_shows_nothing_and_a_remote_shows_no_address(self):
        self.assertEqual(
            BI.card_html(
                BI.facts(
                    {"server": {"name": "a", "packages": [{"registryType": "oci", "identifier": "x", "version": "1"}]}},
                    None,
                    None,
                ),
                T,
                esc,
            ),
            "",
        )
        zh = BI.card_html(BI.facts(GITHUB, None, None), T, esc)
        self.assertIn("通过网络地址连接", zh)
        self.assertIn("其他设置请查看服务器说明", zh)
        self.assertNotIn("githubcopilot", zh)
        self.assertNotIn("不在你的电脑", zh)

    def test_one_fact_that_cannot_be_read_leaves_the_others(self):
        broken = {"checked_at": "x", "versions": None}
        f = BI.facts(pkg([{"name": "API_KEY", "isSecret": True, "isRequired": True}]), self.SIG, broken)[0]
        self.assertNotIn("vulnerabilities", f)
        self.assertEqual(f["install_scripts"]["status"], "declared")
        self.assertEqual(f["secrets"]["keys"][0]["name"], "API_KEY")

    def test_names_must_match_in_full_and_bad_shapes_never_stop_the_page(self):
        s = BI.facts(pkg([{"name": "API_KEY\n", "isSecret": True, "isRequired": True}]), None, None)[0]["secrets"]
        self.assertEqual(s, {"keys": [], "other": True})
        bad_sig = {
            "checked_at": "x",
            "packages": [
                {"type": "npm", "identifier": "a", "version": []},
                "x",
                {"type": "npm", "identifier": "a", "version": "1.0.0", "install_scripts": {"phases": []}},
            ],
        }
        f = BI.facts(pkg([{"name": "K", "isSecret": True, "isRequired": True}]), bad_sig, None)
        self.assertEqual(
            (f[0]["secrets"]["keys"][0]["name"], f[0]["install_scripts"]["status"]), ("K", "none_declared")
        )
        for server in ({"name": "a", "remotes": 123, "packages": "x"}, {"name": "a", "packages": [None, 1]}):
            self.assertEqual(BI.facts({"server": server}, None, None), [])
        self.assertEqual(BI.facts({"server": None}, None, None), [])

    def test_a_remote_way_always_shows(self):
        zh = BI.card_html(
            BI.facts(
                {"server": {"name": "a", "remotes": [{"type": "streamable-http", "url": "https://x.example/mcp"}]}},
                None,
                None,
            ),
            T,
            esc,
        )
        self.assertIn("<h4>通过网络地址连接</h4>", zh)
        self.assertNotIn("x.example", zh)

    def test_many_ways_fold_away(self):
        e = {
            "server": {
                "name": "a",
                "packages": [{"registryType": "npm", "identifier": f"p{i}", "version": "1"} for i in range(6)],
            }
        }
        osv = {"checked_at": "2026-12-18", "versions": {f"npm|p{i}|1": 0 for i in range(6)}}
        zh = BI.card_html(BI.facts(e, None, osv), T, esc)
        self.assertIn("另外 2 种安装方式", zh)
        self.assertIn("p5", zh)


class History(unittest.TestCase):
    ENTRY = {
        "server": {
            "name": "io.github.a/b",
            "packages": [{"registryType": "npm", "identifier": "qs", "version": "6.9.1"}],
        }
    }
    BASE = {
        "score": 50,
        "version": "1",
        "repository": None,
        "owner": None,
        "registry_status": None,
        "rules": 1,
        "status": {},
    }
    SIG = {
        "packages": [
            {"type": "npm", "identifier": "qs", "version": "6.9.1", "install_scripts": {"phases": [], "marked": False}}
        ]
    }

    @staticmethod
    def osv(n, day="2026-12-18"):
        return {"checked_at": f"{day}T01:00:00Z", "versions": {"npm|qs|6.9.1": n}}

    def snap(self, osv, day, sig=None):
        return {"s": {**self.BASE, "before": H.before(self.ENTRY, sig, osv, day)}}

    def test_a_count_change_is_an_event_with_the_day_it_is_compared_to(self):
        d1 = H.carry({}, self.snap(self.osv(3, "2026-12-15"), "2026-12-15"))
        d2 = H.carry(d1, self.snap(None, "2026-12-16"))  # read failed: the last count is kept with its own day
        self.assertEqual(d2["s"]["before"]["npm:qs@6.9.1"], {"osv": 3, "osv_at": "2026-12-15"})
        self.assertEqual(H.diff(d1, d2, "2026-12-16"), [])
        d3 = H.carry(d2, self.snap(self.osv(1, "2026-12-17"), "2026-12-17"))
        ev = H.diff(d2, d3, "2026-12-17")
        self.assertEqual(
            ev,
            [
                {
                    "date": "2026-12-17",
                    "server": "s",
                    "type": "osv_changed",
                    "via": "npm:qs@6.9.1",
                    "from": 3,
                    "to": 1,
                    "since": "2026-12-15",
                }
            ],
        )
        import build as BD

        self.assertIn("2026-12-15 是 3 条，现在是 1 条", BD._event(ev[0]))

    def test_a_new_version_is_never_compared_with_the_old_one(self):
        d1 = H.carry({}, self.snap(self.osv(3), "2026-12-18"))
        e2 = {
            "server": {
                "name": "io.github.a/b",
                "packages": [{"registryType": "npm", "identifier": "qs", "version": "7.0.0"}],
            }
        }
        d2 = H.carry(
            d1,
            {
                "s": {
                    **self.BASE,
                    "before": H.before(
                        e2, None, {"checked_at": "2026-12-19", "versions": {"npm|qs|7.0.0": 0}}, "2026-12-19"
                    ),
                }
            },
        )
        self.assertEqual(H.diff(d1, d2, "2026-12-19"), [])
        self.assertNotIn("npm:qs@6.9.1", d2["s"]["before"])

    def test_install_script_changes_only_from_a_read_made_that_day(self):
        d1 = H.carry({}, self.snap(None, "2026-12-18", {**self.SIG, "checked_at": "2026-12-18T02:00:00Z"}))
        sig = {
            "checked_at": "2026-12-18T02:00:00Z",
            "packages": [{**self.SIG["packages"][0], "install_scripts": {"phases": ["postinstall"], "marked": False}}],
        }
        stale = H.carry(
            d1, self.snap(None, "2026-12-19", sig)
        )  # details read on the 18th, not again: no news, old value kept
        self.assertEqual(stale["s"]["before"]["npm:qs@6.9.1"], {"scripts": "none_declared", "scripts_at": "2026-12-18"})
        self.assertEqual(H.diff(d1, stale, "2026-12-19"), [])
        d2 = H.carry(d1, self.snap(None, "2026-12-19", {**sig, "checked_at": "2026-12-19T02:00:00Z"}))
        ev = H.diff(d1, d2, "2026-12-19")
        self.assertEqual(
            [(e["type"], e["from"], e["to"]) for e in ev], [("scripts_changed", "none_declared", "declared")]
        )
        import build as BD

        self.assertIn("2026-12-18 时未声明安装脚本，现在声明了安装脚本", BD._event(ev[0]))

    def test_the_score_is_the_same_with_or_without_these_facts(self):
        sig = {
            "name": "io.github.a/b",
            "packages": [
                {
                    "type": "npm",
                    "identifier": "qs",
                    "version": "6.9.1",
                    "exists": True,
                    "install_scripts": {"phases": ["postinstall"], "marked": False},
                }
            ],
        }
        a = S.evaluate(self.ENTRY, sig)
        b = S.evaluate(
            self.ENTRY, {**sig, "packages": [{k: v for k, v in sig["packages"][0].items() if k != "install_scripts"}]}
        )
        self.assertEqual(a.get("score"), b.get("score"))
        r1, r2 = H.record(self.ENTRY, sig, osv=self.osv(2)), H.record(self.ENTRY, sig)
        self.assertEqual({k: v for k, v in r1.items() if k != "before"}, {k: v for k, v in r2.items() if k != "before"})

    def test_an_old_read_is_never_recorded_as_today(self):
        o = self.osv(0)
        self.assertIs(H.osv_of_day(o, "2026-12-18"), o)
        self.assertIsNone(H.osv_of_day(o, "2026-12-19"))
        self.assertIsNone(H.osv_of_day(None, "2026-12-19"))


if __name__ == "__main__":
    unittest.main()
