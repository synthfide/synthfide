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
    s = {
        "$schema": "https://static.modelcontextprotocol.io/schemas/2025-09-29/server.schema.json",
        "name": "com.example/demo",
        "description": "Look up demo records.",
        "version": "1.2.0",
        "repository": {"url": "https://github.com/example/demo", "source": "github"},
        "packages": [
            {
                "registryType": "npm",
                "identifier": "@example/demo",
                "version": "1.2.0",
                "transport": {"type": "stdio"},
                "environmentVariables": [{"name": "DEMO_TOKEN", "isRequired": True, "isSecret": True}],
            }
        ],
    }
    s.update(kw)
    return {
        "server": s,
        "_meta": {
            "io.modelcontextprotocol.registry/official": {
                "status": "active",
                "publishedAt": "2026-11-02T10:00:00Z",
                "updatedAt": "2026-11-20T10:00:00Z",
            }
        },
    }


def sig(**gh):
    g = {
        "owner": "example",
        "repo": "demo",
        "public": True,
        "subfolder": None,
        "default_branch": "main",
        "readme": None,
        "readme_has_setup": None,
        "license_file": None,
        "security_file": None,
        "changelog_file": None,
        "declares": None,
        "releases": 0,
        "archived": False,
        "pushed_at": "2026-11-01T00:00:00Z",
        "server_json": [],
    }
    g.update(gh)
    return {
        "github": g,
        "packages": [
            {
                "type": "npm",
                "identifier": "@example/demo",
                "version": "1.2.0",
                "exists": True,
                "version_found": True,
                "versions": 1,
                "license": None,
                "last_release": "2026-11-01T00:00:00Z",
            }
        ],
        "checked_at": "2026-12-18T00:00:00Z",
    }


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
        r, f = run(
            s=sig(
                security_file="SECURITY.md",
                changelog_file="CHANGELOG.md",
                license_file="LICENSE",
                readme="README.md",
                readme_bytes=900,
                readme_has_setup=True,
                declares="server.json",
            )
        )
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
        for x in out:
            self.assertEqual(
                x["gain"], S.score_of(dict(r["status"], **{c: "pass" for c in x["checks"]})) - r["raw_score"]
            )
        for t in r["tips"]:  # the side panel's tips use the same numbers
            self.assertEqual(t["gain"], S.score_of(dict(r["status"], **{t["id"]: "pass"})) - r["raw_score"])


class FilesPassTheirChecks(unittest.TestCase):
    """Each file, once in the repository, is what the scan looks for."""

    def test_readme_is_long_enough_and_has_setup(self):
        _, f = run()
        text = f["readme"]["content"]
        self.assertGreaterEqual(len(text.encode()), 300)
        self.assertTrue(SC.DOC_HINTS.search(text))
        cfg = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
        self.assertEqual(
            cfg,
            {
                "mcpServers": {
                    "demo": {
                        "command": "npx",
                        "args": ["-y", "@example/demo@1.2.0"],
                        "env": {"DEMO_TOKEN": "<your DEMO_TOKEN>"},
                    }
                }
            },
        )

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

    def test_security_points_to_private_reporting_and_promises_nothing_else(self):
        _, f = run()
        t = f["security"]["content"]
        self.assertIn("https://github.com/example/demo/security/advisories/new", t)
        for w in ("reply", "within", "fix", "support"):
            self.assertNotIn(w, t.lower())
        self.assertIn("Private vulnerability reporting", f["security"]["zh"])  # turn it on before saving

    def test_changelog_starts_at_the_current_version(self):
        _, f = run()
        self.assertIn("## [1.2.0] - 2026-11-02", f["versions"]["content"])
        _, f = run(e=entry(version="1.0<script>"))
        self.assertNotIn("<script>", f["versions"]["content"])
        self.assertIn("## Unreleased", f["versions"]["content"])  # no release line without a release behind it

    def test_changelog_for_a_server_outside_the_registry_has_no_release_line(self):
        e = entry()
        r = S.evaluate(e, sig())
        r["listed_in"] = [{"id": "mcpso", "url": "https://mcp.so/x"}]
        x = {f["id"]: f for f in FX.fixes(e, sig(), r)}["versions"]
        self.assertNotIn("Published", x["content"])


class OpensOnGitHub(unittest.TestCase):
    def test_new_file_opens_filled_in(self):
        _, f = run()
        u = f["security"]["github"]
        self.assertTrue(u.startswith("https://github.com/example/demo/new/main?"))
        q = value(u)
        self.assertEqual(q["filename"], ["SECURITY.md"])
        self.assertEqual(q["value"], [f["security"]["content"]])

    def test_license_without_a_known_branch_still_has_a_way(self):
        _, f = run(s=sig(default_branch="unknown"))
        self.assertEqual(f["license"]["github"], "https://choosealicense.com/")
        self.assertIn("LICENSE", f["license"]["en"])

    def test_license_opens_the_picker_without_text(self):
        _, f = run()
        x = f["license"]
        self.assertIsNone(x["content"])
        self.assertEqual(x["mode"], "picker")
        self.assertEqual(value(x["github"]), {"filename": ["LICENSE"]})

    def test_unknown_branch_still_offers_the_text(self):
        for br in ("unknown", None, "", "a b", "../x", "a..b", "-x", "x.lock", "a:b", "HEAD"):
            _, f = run(s=sig(default_branch=br))
            self.assertIsNone(f["security"]["github"], br)
            self.assertTrue(f["security"]["content"])

    def test_branch_names_git_allows(self):
        for br in ("release+1", "v2.0", "feat/x_y", "MAIN", "发布/正式版"):
            _, f = run(s=sig(default_branch=br))
            self.assertIsNotNone(f["security"]["github"], br)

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

    def test_a_value_marked_secret_never_leaves(self):
        pk = dict(
            entry()["server"]["packages"][0],
            environmentVariables=[{"name": "API_TOKEN", "isSecret": True, "value": "DEMO_PRIVATE_VALUE"}],
        )
        e = entry(packages=[pk])
        r, f = run(e=e)
        self.assertNotIn("ownership", f)
        self.assertNotIn("DEMO_PRIVATE_VALUE", json.dumps(FX.fixes(e, sig(), r)))

    def test_existing_server_json_is_edited_not_added_again(self):
        _, f = run(s=sig(server_json=["server.json"]))
        x = f["ownership"]
        self.assertEqual((x["mode"], x["path"]), ("edit", "server.json"))
        self.assertEqual(x["github"], "https://github.com/example/demo/edit/main/server.json")
        for have in ("unknown", None):  # not looked yet, or a record from before the scan looked
            _, f = run(s=sig(server_json=have))
            self.assertNotIn("ownership", f)

    def test_a_root_server_json_of_another_server_is_never_edited(self):
        _, f = run(s=sig(subfolder="servers/b", server_json=["server.json"]))
        self.assertEqual((f["ownership"]["mode"], f["ownership"]["path"]), ("new", "servers/b/server.json"))
        _, f = run(s=sig(subfolder="servers/b", server_json=["servers/b/server.json", "server.json"]))
        self.assertEqual((f["ownership"]["mode"], f["ownership"]["path"]), ("edit", "servers/b/server.json"))

    def test_an_empty_secret_value_also_keeps_server_json_out(self):
        pk = dict(
            entry()["server"]["packages"][0],
            environmentVariables=[{"name": "API_TOKEN", "isSecret": True, "default": ""}],
        )
        _, f = run(e=entry(packages=[pk]))
        self.assertNotIn("ownership", f)

    def test_config_carries_what_the_server_needs_to_start(self):
        self.assertEqual(
            FX.config(
                {
                    "name": "a/b",
                    "packages": [
                        {
                            "registryType": "oci",
                            "identifier": "ghcr.io/a/b",
                            "version": "2.1",
                            "environmentVariables": [{"name": "KEY", "isRequired": True}],
                            "packageArguments": [
                                {"type": "positional", "valueHint": "dir", "isRequired": True},
                                {"type": "named", "name": "--port", "isRequired": True},
                                {"type": "named", "name": "--opt"},
                            ],
                        }
                    ],
                }
            ),
            {
                "mcpServers": {
                    "b": {
                        "command": "docker",
                        "args": ["run", "-i", "--rm", "-e", "KEY", "ghcr.io/a/b", "<dir>", "--port", "<port>"],
                        "env": {"KEY": "<your KEY>"},
                    }
                }
            },
        )
        self.assertEqual(
            FX.config(
                {
                    "name": "a/b",
                    "remotes": [
                        {
                            "type": "streamable-http",
                            "url": "https://api.example.com/mcp",
                            "headers": [{"name": "Authorization", "isRequired": True}],
                        }
                    ],
                }
            ),
            {
                "mcpServers": {
                    "b": {
                        "type": "http",
                        "url": "https://api.example.com/mcp",
                        "headers": {"Authorization": "<your Authorization>"},
                    }
                }
            },
        )

    def test_fixed_arguments_are_kept(self):
        c = FX.config(
            {
                "name": "a/b",
                "packages": [
                    {
                        "registryType": "npm",
                        "identifier": "@m/workiq",
                        "version": "1.0.0",
                        "packageArguments": [
                            {"type": "positional", "value": "mcp"},
                            {"type": "named", "name": "--opt"},
                        ],
                    }
                ],
            }
        )
        self.assertEqual(c["mcpServers"]["b"]["args"], ["-y", "@m/workiq@1.0.0", "mcp"])
        c = FX.config(
            {
                "name": "a/b",
                "packages": [
                    {
                        "registryType": "npm",
                        "identifier": "x",
                        "version": "1.0.0",
                        "packageArguments": [
                            {"type": "positional", "value": "a b"},
                            {"type": "named", "name": "--token", "isSecret": True},
                        ],
                    }
                ],
            }
        )
        self.assertEqual(
            c["mcpServers"]["b"]["args"], ["-y", "x@1.0.0", "a b"]
        )  # one element; the optional secret is left out
        self.assertIsNone(
            FX.config(
                {
                    "name": "a/b",
                    "packages": [
                        {
                            "registryType": "npm",
                            "identifier": "x",
                            "version": "1.0.0",
                            "packageArguments": [
                                {"type": "named", "name": "--token", "isSecret": True, "isRequired": True}
                            ],
                        }
                    ],
                }
            )
        )

    def test_a_package_type_that_is_no_text_is_passed_over(self):
        import install as I

        for odd in (["npm"], {"npm": 1}, 1, None, True):
            p = {"registryType": odd, "identifier": "x", "version": "1.0.0"}
            self.assertFalse(I.pinned(p))
            good = {"registryType": "npm", "identifier": "x", "version": "1.0.0"}
            self.assertIsNone(FX.config({"name": "a/b", "packages": [p]}))
            for found in (set(), {("npm", "x", "1.0.0")}):
                self.assertIn(
                    "https://example.com/mcp",
                    json.dumps(
                        FX.config(
                            {
                                "name": "a/b",
                                "packages": [p],
                                "remotes": [{"type": "streamable-http", "url": "https://example.com/mcp"}],
                            },
                            found=found,
                        )
                    ),
                )
            self.assertEqual(
                FX.config({"name": "a/b", "packages": [p, good]})["mcpServers"]["b"]["args"], ["-y", "x@1.0.0"]
            )

    def test_fixed_values_long_ok_newline_and_templates_not(self):
        def args(v, **kw):
            c = FX.config(
                {
                    "name": "a/b",
                    "packages": [
                        {
                            "registryType": "npm",
                            "identifier": "x",
                            "version": "1.0.0",
                            "packageArguments": [dict({"type": "positional", "value": v}, **kw)],
                        }
                    ],
                }
            )
            return c and c["mcpServers"]["b"]["args"]

        self.assertEqual(args("a" * 300), ["-y", "x@1.0.0", "a" * 300])
        self.assertIsNone(args("a\n"))
        self.assertIsNone(args("abc\u0085"))
        c = FX.config(
            {
                "name": "a/b",
                "packages": [
                    {
                        "registryType": "npm",
                        "identifier": "x",
                        "version": "1.0.0",
                        "packageArguments": [
                            {
                                "type": "named",
                                "name": "--port",
                                "isRequired": True,
                                "variables": {"port": {"value": "8080"}},
                            }
                        ],
                    }
                ],
            }
        )
        self.assertIsNone(c)
        self.assertIsNone(args("{port}", variables={"port": {"value": "8080"}}))
        self.assertIsNone(args("8080", variables={"port": {"value": "8080"}}))

    def test_runner_arguments_leave_the_package_to_its_own_guide(self):
        for ra in (
            [{"type": "positional", "value": "other-package"}],
            [{"type": "named", "name": "-v", "isRequired": True}],
            [{"type": "named", "name": "--port", "variables": {"port": {"value": "8080"}}}],
        ):
            self.assertIsNone(
                FX.config(
                    {
                        "name": "a/b",
                        "packages": [
                            {"registryType": "npm", "identifier": "demo", "version": "1.0.0", "runtimeArguments": ra}
                        ],
                    }
                ),
                ra,
            )
        c = FX.config(
            {
                "name": "a/b",
                "packages": [
                    {
                        "registryType": "npm",
                        "identifier": "demo",
                        "version": "1.0.0",
                        "runtimeArguments": [{"type": "named", "name": "--quiet"}],
                    }
                ],
            }
        )
        self.assertEqual(c["mcpServers"]["b"]["args"], ["-y", "demo@1.0.0"])

    def test_only_one_exact_version_from_the_source_the_command_uses(self):
        def ok(t, ident, version="1.2.3", **kw):
            return (
                FX.config(
                    {
                        "name": "a/b",
                        "packages": [dict({"registryType": t, "identifier": ident, "version": version}, **kw)],
                    }
                )
                is not None
            )

        for v in ("1", "1.2", "1.x", "1.2.x", "latest", "next", "01.2.3", "1.2.3-"):
            self.assertFalse(ok("npm", "demo", v), v)
        for v in ("1.2.3", "1.2.3-beta.1", "1.2.3+build.5"):
            self.assertTrue(ok("npm", "demo", v), v)
        self.assertFalse(ok("pypi", "demo", "latest"))
        for t, own, other in (
            ("npm", "https://registry.npmjs.org/", "https://packages.example.org"),
            ("pypi", "https://pypi.org/simple", "https://test.pypi.org"),
        ):
            self.assertTrue(ok(t, "demo", registryBaseUrl=own))
            self.assertFalse(ok(t, "demo", registryBaseUrl=other))
        self.assertTrue(ok("oci", "ghcr.io/a/b:1", registryBaseUrl="https://ghcr.io"))
        self.assertTrue(ok("oci", "a/b:1", registryBaseUrl="https://docker.io"))
        self.assertFalse(ok("oci", "a/b:1", registryBaseUrl="https://ghcr.io"))

    def test_no_other_server_is_named_synthfide(self):
        pk = [{"registryType": "npm", "identifier": "demo", "version": "1.0.0"}]
        self.assertEqual(
            list(FX.config({"name": "com.example/synthfide", "packages": pk})["mcpServers"]), ["other-synthfide"]
        )
        self.assertEqual(
            list(FX.config({"name": FX.I.SELF_REGISTRY_NAME, "packages": pk})["mcpServers"]), ["synthfide"]
        )

    def test_a_secret_covers_everything_under_it(self):
        self.assertTrue(FX._secret_values({"isSecret": True, "variables": {"credential": {"default": "demo"}}}))
        self.assertTrue(FX._secret_values([{"isSecret": True, "variables": [{"x": {"value": ""}}]}]))
        self.assertFalse(FX._secret_values({"isSecret": True, "name": "KEY", "variables": {"a": {"description": "x"}}}))
        self.assertFalse(FX._secret_values({"a": {"isSecret": True}, "b": {"default": "x"}}))

    def test_only_the_version_the_scan_found(self):
        srv = {
            "name": "a/b",
            "packages": [
                {"registryType": "npm", "identifier": "demo", "version": "2.0.0"},
                {"registryType": "npm", "identifier": "demo", "version": "1.0.0"},
            ],
        }
        c = FX.config(srv, {("npm", "demo", "1.0.0")})
        self.assertEqual(c["mcpServers"]["b"]["args"], ["-y", "demo@1.0.0"])
        self.assertIsNone(FX.config(srv, {("npm", "demo", "3.0.0")}))

    def test_a_package_not_found_at_its_version_gives_no_install_steps(self):
        s = sig()
        s["packages"][0]["version_found"] = False
        _, f = run(s=s)
        self.assertNotIn("readme", f)
        s["packages"][0].update(version_found=True, exists=False)
        _, f = run(s=s)
        self.assertNotIn("readme", f)

    def test_security_asks_to_turn_reporting_on_first(self):
        _, f = run()
        self.assertEqual(f["security"]["first"], "https://github.com/example/demo/settings/security_analysis")

    def test_no_install_file_without_a_way_to_start_the_server(self):
        e = entry(packages=[{"registryType": "nuget", "identifier": "Demo.Mcp", "version": "1.0.0"}])
        _, f = run(e=e)
        self.assertNotIn("readme", f)
        _, f = run(e=e, s=sig(readme="README.md", readme_bytes=500, readme_has_setup=False))
        self.assertNotIn("install", f)

    def test_gain_is_the_real_score_difference(self):
        # a hosted server: 90 applicable points, license and security missing: 80/90 -> 89, with security 85/90 -> 94
        st = {c[0]: "pass" for c in S.CHECKS}
        st.update(version_match="na", license="miss", security="miss")
        self.assertEqual((S.score_of(st), FX.gain(st, ["security"])), (89, 5))
        st["recent"] = "unknown"
        self.assertEqual(S.score_of(st), min(round(100 * 70 / 80), 99))

    def test_reachable_score_is_computed_once_for_all_tips(self):
        # hosted server, license and security missing: 89 now, 94 with either, 100 with both (adding +5 +5 gives 99)
        e = entry(
            packages=[],
            remotes=[{"type": "streamable-http", "url": "https://api.example.com/mcp"}],
            websiteUrl="https://example.com",
        )
        s = {"site": {"docs_ok": True, "security_txt": None}, "checked_at": "2026-12-18T00:00:00Z"}
        r = S.evaluate(e, s)
        st = dict(r["status"])
        self.assertEqual(r["reachable"], S.score_of(st, {t["id"]: "pass" for t in r["tips"]}))
        js = open(os.path.join(os.path.dirname(__file__), "..", "static", "mcp.js"), encoding="utf-8").read()
        self.assertIn("r.reachable!=null?r.reachable", js)
        st2 = {c[0]: "pass" for c in S.CHECKS}
        st2.update(version_match="na", license="miss", security="miss")
        self.assertEqual((S.score_of(st2), S.score_of(st2, {"license": "pass", "security": "pass"})), (89, 100))

    def test_config_uses_a_package_or_a_shown_endpoint(self):
        self.assertIsNone(
            FX.config({"name": "a/b", "packages": [{"registryType": "pypi", "identifier": "demo-mcp"}]})
        )  # not pinned
        self.assertEqual(
            FX.config(
                {"name": "a/b", "packages": [{"registryType": "pypi", "identifier": "demo-mcp", "version": "0.3.1"}]}
            ),
            {"mcpServers": {"b": {"command": "uvx", "args": ["demo-mcp==0.3.1"]}}},
        )
        self.assertEqual(
            FX.config(
                {"name": "a/b", "packages": [{"registryType": "oci", "identifier": "ghcr.io/a/b:1", "version": "1"}]}
            ),
            {"mcpServers": {"b": {"command": "docker", "args": ["run", "-i", "--rm", "ghcr.io/a/b:1"]}}},
        )
        self.assertEqual(
            FX.config({"name": "a/b", "remotes": [{"type": "streamable-http", "url": "https://api.example.com/mcp"}]}),
            {"mcpServers": {"b": {"type": "http", "url": "https://api.example.com/mcp"}}},
        )
        self.assertIsNone(
            FX.config({"name": "a/b", "remotes": [{"type": "sse", "url": "https://x.example.com/sse?token=1"}]})
        )
        self.assertIsNone(
            FX.config({"name": "a/b", "packages": [{"registryType": "npm", "identifier": "a; rm -rf /"}]})
        )


class Words(unittest.TestCase):
    def test_no_banned_words_and_both_languages(self):
        _, f = run()
        for x in f.values():
            self.assertFalse(S.BANNED.search(x["en"] + x["zh"] + (x["content"] or "")), x["id"])
            self.assertRegex(x["zh"], r"[\u4e00-\u9fff]")
        for l in ("en", "zh"):
            p = FX.prompt(
                "com.example/demo",
                "https://github.com/example/demo",
                "https://synthfide.com/mcp/api/com.example/demo.json",
                l,
            )
            self.assertFalse(S.BANNED.search(p))
            self.assertIn("https://synthfide.com/mcp/api/com.example/demo.json", p)
            for w in ("pull request", "mode", "picker", "section", "path", "content", "fixes"):  # plain words only
                self.assertNotIn(w, p.lower())

    def test_page_script_offers_every_way(self):
        js = open(os.path.join(os.path.dirname(__file__), "..", "static", "mcp.js"), encoding="utf-8").read()
        for w in (
            "一键补齐缺少的文件",
            "Add the missing files in one step",
            "在 GitHub 上添加",
            "data-fx-copy",
            "data-fx-dl",
            "让智能体一次加好",
        ):
            self.assertIn(w, js)
        self.assertIn("^https:\\/\\/github\\.com\\/", js)  # only GitHub addresses become the button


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


class DefaultBranch(unittest.TestCase):
    def test_scan_records_the_default_branch_name(self):
        sigs = {"a/b": {"github": {"owner": "o", "repo": "r"}}}
        seen = []

        def post(q):
            seen.append(q)
            return {
                "data": {
                    "r0": {
                        "databaseId": 1,
                        "nameWithOwner": "o/r",
                        "defaultBranchRef": {"name": "trunk", "target": {"oid": "c1"}},
                    }
                }
            }

        self.assertEqual(SC.github_meta(sigs, post=post), 1)
        self.assertIn("defaultBranchRef { name target", seen[0])
        self.assertEqual(sigs["a/b"]["github"]["default_branch"], "trunk")
        self.assertIn("default_branch", SC.META)  # unknown until read, kept between runs like the rest


class ReadmeNotRead(unittest.TestCase):
    def test_ownership_waits_while_the_readme_could_not_be_read(self):
        from unittest import mock

        with (
            mock.patch.object(SC, "repo_tree", lambda o, r: ("c1", {"README.md"})),
            mock.patch.object(SC, "http", lambda *a, **k: (0, b"")),
            mock.patch.object(SC, "get_json", lambda *a, **k: None),
        ):
            g = SC.github_signals("o", "r", None, False, "com.example/demo")
        self.assertEqual((g["readme_has_setup"], g["declares"]), (SC.UNKNOWN, SC.UNKNOWN))
