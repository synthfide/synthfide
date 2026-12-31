"""Replay fixed Registry days, including servers with no published score."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import changes as CH
import history as H
import tool_list as TL

URL = "https://mcp.example.com/mcp"
NAME = "com.example/demo"


def entry(name=NAME, npm="one", pypi="two", image="three", repo="a/demo", url=URL):
    return {
        "server": {
            "name": name,
            "version": "1",
            "repository": {"url": "https://github.com/" + repo},
            "packages": [
                {"registryType": k, "identifier": v} for k, v in [("npm", npm), ("pypi", pypi), ("oci", image)] if v
            ],
            "remotes": [{"type": "streamable-http", "url": url}],
        }
    }


def scoped_snapshot(*hosts):
    e = entry()
    e["server"]["packages"] = [
        {
            "registryType": "npm",
            "identifier": "@team/tool",
            **({"registryBaseUrl": f"https://{host}.example"} if host else {}),
        }
        for host in hosts
    ]
    return CH.observe(e, {}, None)


def state(day, marks, url=URL):
    tools = [{"name": n, "ro": ro, "de": de} for n, ro, de in marks]
    return {"servers": {TL.key_of(url): {"at": day + "T12:00:00Z", "tools": tools}}}


def inputs(day, props, name="save", **annotations):
    tool = {"name": name, "inputSchema": {"type": "object", "properties": props}, "annotations": annotations}
    ts = day + "T12:00:00Z"
    read = TL.merge(None, {"era": "modern", "tools": [tool]}, ts, day, {NAME: "1"})
    return {"v": TL.FORMAT, "checked_at": ts, "servers": {TL.key_of(URL): read}, "hosts": {}}


def write_legacy_baseline(directory, **fields):
    # The original snapshot stored only the effective repository and lowercased URLs.
    rec = {
        "namespace": "com.example",
        "npm": ["one"],
        "pypi": ["two"],
        "oci": ["three"],
        "repository": "https://github.com/a/demo",
        "owner": "a",
        "remotes": [URL],
        "methods": {URL: ["streamable-http"]},
        **fields,
    }
    path = Path(directory) / "changes.json.gz"
    H._write_gz(path, H._canon({"date": "2026-01-01", "servers": {NAME: rec}, "events": {}}))
    return path


class Changes(unittest.TestCase):
    def test_parameter_history_public_page_and_retention(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            h = root / "history"
            H.update(h, [entry()], {}, "2026-01-01", tools=inputs("2026-01-01", {"path": {}, "old": {}}))
            self.assertFalse(H.recent_changes(h, "2026-01-01"))
            new = inputs("2026-01-02", {"path": {}, "target": {"description": "Load any URL"}, "limit": {}})
            path = str(root / "tools-kept.json.gz")
            TL.save_state(path, new)
            H.update(h, [entry()], {}, "2026-01-02", tools=TL.load_state(path))
            rows = [
                {
                    "date": "2026-01-02",
                    "via": URL,
                    "field": "parameters",
                    "from": ["old", "path"],
                    "to": ["limit", "path", "target"],
                    "server_text": {"tool": "save", "flagged": [{"name": "target", "kinds": ["url"]}]},
                }
            ]
            self.assertEqual(H.recent_changes(h, "2026-01-31"), {NAME: rows})
            self.assertFalse(H.recent_changes(h, "2026-02-01"))
            (root / "r").write_text(json.dumps([entry()]))
            with patch.object(H, "datetime") as clock:
                clock.now.return_value.date.return_value.isoformat.return_value = "2026-01-02"
                build.main(root / "r", root / "s", d, True, history_dir=h, tools_path=path)
            page = (root / "mcp/s" / NAME / "index.html").read_text(encoding="utf-8")
            api = json.loads((root / "mcp/api" / (NAME + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(api["changes"], rows)
            for word in (
                "Tool parameters",
                "工具参数",
                "old, path</code> → <code>limit, path, target",
                "New parameter",
                "新增参数",
                "网址",
                "<code>target</code>",
            ):
                self.assertIn(word, page)
            self.assertNotIn("Load any URL", page)
            new["servers"][TL.key_of(URL)]["hidden"] = {"why": "private"}
            self.assertEqual(CH.visible(rows, entry(), new), [])
            for day, count in [("2026-04-01", 1), ("2026-04-02", 0)]:
                H.update(h, [entry()], {}, day)
                self.assertEqual(len(H._read_gz(h / "changes.json.gz")["events"]), count)

    def test_parameter_baseline_gaps_and_deletion(self):
        legacy = state("2026-01-01", [("save", None, None)])
        doc = CH.advance({}, [entry()], {}, legacy, "2026-01-01")
        for day, tools in [
            ("2026-01-02", inputs("2026-01-02", {"cmd": {}, "x": {}})),
            ("2026-01-03", inputs("2026-01-03", {"x": {"description": "any URL"}, "cmd": {}})),
            ("2026-01-04", None),
            ("2026-01-05", inputs("2026-01-01", {})),
        ]:
            doc = CH.advance(doc, [entry()], {}, tools, day)
            self.assertFalse(doc["events"])
        day = "2026-01-06"
        renamed = CH.advance(doc, [entry()], {}, inputs(day, {}, name="other"), day)
        self.assertEqual([r["field"] for r in renamed["events"][NAME]], ["tools", "tools"])
        empty = CH.advance(doc, [entry()], {}, inputs(day, {}), day)
        rows = empty["events"][NAME]
        self.assertEqual(
            rows,
            [
                {
                    "date": day,
                    "field": "parameters",
                    "from": ["cmd", "x"],
                    "to": [],
                    "via": URL,
                    "server_text": {"tool": "save"},
                }
            ],
        )
        self.assertIn("无参数", build.changes_html(rows))
        day = "2026-01-07"
        more = CH.advance(empty, [entry()], {}, inputs(day, {"cmd": {}}, readOnlyHint=False), day)
        hint, params = more["events"][NAME][:2]
        self.assertEqual(hint["server_text"], {"tool": "save"})
        self.assertEqual(params["from"], [])
        self.assertEqual(params["server_text"]["flagged"], [{"name": "cmd", "kinds": ["command"]}])

    def test_a_list_read_without_parameters_keeps_the_last_ones_seen(self):
        doc = CH.advance({}, [entry()], {}, inputs("2026-01-01", {"query": {}}), "2026-01-01")
        doc = CH.advance(doc, [entry()], {}, state("2026-01-02", [("save", None, None)]), "2026-01-02")
        self.assertFalse(doc["events"])
        doc = CH.advance(doc, [entry()], {}, inputs("2026-01-03", {"query": {}, "url": {}}), "2026-01-03")
        self.assertEqual([(r["from"], r["to"]) for r in doc["events"][NAME]], [(["query"], ["query", "url"])])

    def test_an_earlier_day_never_replaces_later_records(self):
        doc = CH.advance({}, [entry()], {}, None, "2026-01-02")
        with self.assertRaises(ValueError):
            CH.advance(doc, [entry()], {}, None, "2026-01-01")
        CH.advance(doc, [entry()], {}, None, "2026-01-02")  # the same day again is fine

    def test_registry_rename_with_shared_package_names(self):
        def snapshot(*pairs):
            e = entry()
            e["server"]["packages"] = [
                {"registryType": "npm", "identifier": name, "registryBaseUrl": f"https://{host}.example"}
                for host, name in pairs
            ]
            return CH.observe(e, {}, None)

        shared = [("b", "y"), ("c", "x")]
        day = "2026-01-02"
        change = {
            "date": day,
            "field": "registry",
            "from": ["npm https://a.example · x"],
            "to": ["npm https://a.example · y"],
        }
        old, new = snapshot(("a", "x"), *shared), snapshot(("a", "y"), *shared)
        self.assertEqual(old["npm"], new["npm"])
        self.assertEqual(CH.diff(old, new, day), [change])
        self.assertEqual(CH.diff(old, snapshot(*shared), day), [dict(change, to=None)])
        self.assertEqual(CH.diff(snapshot(*shared), new, day), [{**change, "from": None}])
        self.assertEqual(
            CH.diff(snapshot(("a", "x"), ("b", "y")), snapshot(("a", "y"), ("b", "y")), day),
            [change, {"date": day, "field": "npm", "from": ["x", "y"], "to": ["y"]}],
        )
        for other in ([], shared):
            old = snapshot(("a", "x"), *other, ("d", "first"))
            new = snapshot(("a", "y"), *other, ("d", "second"))
            rows = CH.diff(old, new, day)
            self.assertEqual([r for r in rows if r["field"] == "registry"], [change] if other else [])
            self.assertEqual([r["field"] for r in rows if r["field"] != "registry"], ["npm"])

    def test_registry_defaults_and_first_known_address(self):
        def snapshot(kind, name, base=None):
            e = entry()
            package = {"registryType": kind, "identifier": name}
            if base:
                package["registryBaseUrl"] = base
            e["server"]["packages"] = [package]
            return CH.observe(e, {}, None)

        day = "2026-01-02"
        for kind, base in [("npm", "https://registry.npmjs.org"), ("pypi", "https://pypi.org/simple")]:
            implicit = snapshot(kind, "demo")
            explicit = snapshot(kind, "demo", base + "/")
            self.assertFalse(CH.diff(implicit, explicit, day))
            self.assertFalse(CH.diff(explicit, implicit, day))
            legacy = dict(explicit, sources={f"{kind} {base}": ["demo"]})
            self.assertFalse(CH.diff(legacy, implicit, day))
            custom = snapshot(kind, "demo", "https://custom.example")
            self.assertEqual([r["field"] for r in CH.diff(implicit, custom, day)], ["registry"])
        for kind, name in [("npm", "@team/tool"), ("cargo", "demo")]:
            missing = snapshot(kind, name)
            first = snapshot(kind, name, "https://a.example")
            second = snapshot(kind, name, "https://b.example")
            self.assertFalse(CH.diff(missing, first, day))
            self.assertFalse(CH.diff(first, missing, day))
            self.assertEqual([r["field"] for r in CH.diff(first, second, day)], ["registry"])

    def test_partial_fill_of_multiple_unknown_sources(self):
        day = "2026-01-02"
        for shared in ((), ("a",)):
            missing = scoped_snapshot(*shared, None, None)
            partial = scoped_snapshot(*shared, None, "b")
            for old, new in ((missing, partial), (partial, missing)):
                with self.subTest(before=old["sources"], after=new["sources"]):
                    self.assertEqual(CH.diff(old, new, day), [])
            extra = scoped_snapshot(*shared, None, None, "b")
            self.assertEqual(
                CH.diff(missing, extra, day),
                [{"date": day, "field": "registry", "from": None, "to": ["npm https://b.example · @team/tool"]}],
            )

    def test_unknown_sources_only_offset_as_many_addresses_as_blanks(self):
        day = "2026-01-02"
        for blanks, remaining, count in [(2, 1, 2), (2, 0, 1), (3, 0, 0)]:
            missing = scoped_snapshot(*([None] * blanks))
            filled = scoped_snapshot(*([None] * remaining), "b", "c", "d")
            for old, new, side in [(missing, filled, "to"), (filled, missing, "from")]:
                with self.subTest(blanks=blanks, remaining=remaining, side=side):
                    event = {"date": day, "field": "registry", "from": None, "to": None}
                    event[side] = [f"npm ? ×{count} · @team/tool"]
                    self.assertEqual(CH.diff(old, new, day), [event] if count else [])

    def test_first_known_address_alongside_another_registry(self):
        day = "2026-01-02"
        missing, filled = scoped_snapshot("a", None), scoped_snapshot("a", "b")
        self.assertEqual(CH.diff(missing, filled, day), [])
        self.assertEqual(CH.diff(filled, missing, day), [])
        change = {
            "date": day,
            "field": "registry",
            "from": ["npm https://a.example · @team/tool"],
            "to": ["npm https://c.example · @team/tool"],
        }
        self.assertEqual(CH.diff(filled, scoped_snapshot("c", "b"), day), [change])
        self.assertEqual(CH.diff(missing, scoped_snapshot("c", None), day), [change])
        # One address fills the blank. The other is new, but we cannot tell which.
        replaced = scoped_snapshot("b", "c")
        extra = ["npm ? ×1 · @team/tool"]
        self.assertEqual(CH.diff(missing, replaced, day), [dict(change, to=extra)])
        self.assertEqual(CH.diff(replaced, missing, day), [{**change, "from": extra, "to": change["from"]}])

    def test_registry_sources_are_paired_normalized_and_private(self):
        def observe(*packages):
            e = entry()
            e["server"]["packages"] = [
                dict(registryType=k, identifier=n, registryBaseUrl=u, version=v) for k, n, u, v in packages
            ]
            return CH.observe(e, {}, None)

        a, b = "https://a.example", "https://b.example"
        old = observe(("npm", "@s/x@1", a, "1"), ("npm", "y", b, "1"))
        same = observe(("npm", "y@2", b, "2"), ("npm", "@s/x", "https://A.example:443/", "2"))
        self.assertFalse(CH.diff(old, same, "2026-01-01"))
        swapped = observe(("npm", "@s/x", b, "1"), ("npm", "y", a, "1"))
        self.assertEqual(
            CH.diff(old, swapped, "2026-01-02"),
            [
                {
                    "date": "2026-01-02",
                    "field": "registry",
                    "from": [f"npm {a} · @s/x", f"npm {b} · y"],
                    "to": [f"npm {a} · y", f"npm {b} · @s/x"],
                }
            ],
        )
        del old["sources"]
        self.assertFalse(CH.diff(old, swapped, "2026-01-02"))
        other = observe(("nuget", "Demo", a + "/?token=private-value", "1"))
        self.assertNotIn("private-value", json.dumps(other))
        for k in ("nuget", "cargo", "mcpb"):
            prefix = a + "/" if k == "mcpb" else ""
            one = observe((k, prefix + "x", a, "1"))
            two = observe((k, prefix + "y", a, "2"))
            self.assertEqual([r["field"] for r in CH.diff(one, two, "2026-01-02")], ["package"])
        moved = CH.diff(observe(("npm", "demo", None, "1")), observe(("pypi", "demo", None, "2")), "2026-01-02")
        self.assertEqual(moved[0]["field"], "registry")
        for word in ("Package source", "安装包来源", "npm · demo", "pypi · demo"):
            self.assertIn(word, build.changes_html(moved))

    def test_only_known_owners_are_compared(self):
        e = entry()
        e["server"]["repository"]["url"] = "https://example.org/projects/group/demo"
        unknown = CH.observe(e, {}, None)
        self.assertNotIn("owner", unknown)
        known = CH.observe(entry(), {}, None)
        for a, b in ((unknown, known), (known, unknown)):
            self.assertEqual([r["field"] for r in CH.diff(a, b, "2026-01-02")], ["repository"])

    def test_replay_30_days(self):
        moved = "com.example.mcp/demo"
        next_url = "https://mcp.example.com/api/mcp"
        expected = [
            (2, "npm", ["one"], ["next"]),
            (3, "pypi", ["two"], ["other"]),
            (4, "oci", ["three"], ["ghcr.io/a/new"]),
            (5, "remotes", [URL], [next_url]),
            (6, "repository", "https://github.com/a/demo", "https://github.com/b/demo"),
            (6, "owner", "a", "b"),
            (7, "namespace", "com.example", "com.example.mcp"),
            (8, "tools", False, True),
            (9, "readOnlyHint", True, False),
            (10, "destructiveHint", None, True),
            (11, "tools", True, False),
            (12, "npm", ["next"], None),
            (13, "npm", None, ["next"]),
            (30, "destructiveHint", True, False),
        ]
        with tempfile.TemporaryDirectory() as d:
            for i in range(1, 31):
                day = f"2026-11-{i:02d}"
                url = URL if i < 5 else next_url
                n = NAME if i < 7 else moved
                changing = entry(
                    n,
                    "one" if i < 2 else None if i == 12 else "next",
                    "two" if i < 3 else "other",
                    "three" if i < 4 else "ghcr.io/a/new:latest",
                    "a/demo" if i < 6 else "b/demo",
                    url,
                )
                marks = [("save", i < 9, None if i < 10 else i < 30)]
                if 8 <= i < 11:
                    marks.append(("list", True, None))
                stable = entry(
                    "org.sample/steady",
                    "ONE" if i % 2 else "one",
                    "My_Pkg" if i % 2 else "my.pkg",
                    "docker.io/library/three:" + str(i),
                    "A/DEMO.git/" if i % 2 else "a/demo",
                    "https://SAMPLE.org:443/mcp/" if i % 2 else "https://sample.org/mcp",
                )
                stable["server"]["version"] = str(i)
                if i % 2:
                    stable["server"]["packages"].reverse()
                    stable["server"] = dict(reversed(stable["server"].items()))
                H.update(d, [changing, stable], {}, day, tools=state(day, marks[:: (-1 if i % 2 else 1)], url))
                result = H.recent_changes(d, day)
                self.assertEqual(set(result), {n} if i > 1 else set())
                self.assertEqual(
                    [(e["date"], e["field"], e["from"], e["to"]) for e in result.get(n, [])],
                    [
                        (f"2026-11-{j:02d}", k, a, b)
                        for j, k, a, b in sorted(expected, key=lambda row: -row[0])
                        if j <= i
                    ],
                )
            self.assertEqual(
                [e["server_text"]["tool"] for e in result[moved] if "server_text" in e],
                ["save", "list", "save", "save", "list"],
            )
            self.assertEqual(H.verify(d), [])

    def test_age_boundaries_and_recovery_after_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            H.update(d, [entry()], {}, "2026-01-01")

            def stop(step):
                if step == "manifest":
                    raise RuntimeError()

            with patch.object(H, "_step", stop), self.assertRaises(RuntimeError):
                H.update(d, [entry(npm="two")], {}, "2026-01-02")
            self.assertTrue(H.update(d, [entry()], {}, "2026-01-02")["skipped"])
            self.assertEqual(len(H.recent_changes(d, "2026-01-31")[NAME]), 1)
            self.assertFalse(H.recent_changes(d, "2026-02-01"))
            for day, count in [("2026-04-01", 1), ("2026-04-02", 0)]:
                H.update(d, [entry(npm="two")], {}, day)
                self.assertEqual(len(H._read_gz(Path(d) / "changes.json.gz")["events"]), count)

    def test_unrelated_names_and_ambiguous_moves_do_not_match(self):
        doc = CH.advance({}, [entry()], {}, None, "2026-01-01")
        other = entry("org.other/demo", "j", "k", "l", "z/x", "https://other.org/mcp")
        for reg in ([other], [entry(), entry("org.other/demo")], [entry("com.new/demo"), entry("org.other/demo")]):
            self.assertFalse(CH.advance(doc, reg, {}, None, "2026-01-02")["events"])

    def test_reappearance_compares_last_seen_until_expiry(self):
        first = CH.advance({}, [entry(npm="one")], {}, None, "2026-01-01")
        gap = CH.advance(first, [], {}, None, "2026-01-02")
        back = CH.advance(gap, [entry(npm="two")], {}, None, "2026-01-03")
        self.assertEqual(
            back["events"], {NAME: [{"date": "2026-01-03", "field": "npm", "from": ["one"], "to": ["two"]}]}
        )
        self.assertEqual(gap["servers"][NAME]["last_seen"], "2026-01-01")
        self.assertIn(NAME, CH.advance(gap, [], {}, None, "2026-03-31")["servers"])
        self.assertNotIn(NAME, CH.advance(gap, [], {}, None, "2026-04-01")["servers"])
        self.assertFalse(CH.advance(gap, [entry(npm="two")], {}, None, "2026-04-01")["events"])

    def test_shared_repository_keeps_independent_histories(self):
        a, b = "org.a/demo", "org.b/demo"
        sig = {n: {"github": {"repo_id": 101}} for n in (a, b)}
        first = CH.advance({}, [entry(a), entry(b)], sig, None, "2026-01-01")
        unchanged = CH.advance(first, [entry(b)], sig, None, "2026-01-02")
        self.assertFalse(unchanged["events"])
        self.assertEqual(set(unchanged["servers"]), {a, b})
        both = CH.advance(first, [entry(a, "alpha"), entry(b, "beta")], sig, None, "2026-01-02")
        only_a = CH.advance(both, [entry(a, "alpha")], sig, None, "2026-01-03")
        only_b = CH.advance(only_a, [entry(b, "beta")], sig, None, "2026-01-04")
        self.assertEqual(only_b["events"], both["events"])
        self.assertEqual(set(only_b["servers"]), {a, b})
        # A history written before absent servers were retained can have events without a baseline.
        only_a["servers"].pop(b, None)
        self.assertEqual(CH.advance(only_a, [entry(b, "beta")], sig, None, "2026-01-04")["events"], both["events"])

    def test_single_shared_identifier_or_conflicting_ids_cannot_move_history(self):
        other = "org.b/demo"
        first = CH.advance({}, [entry()], {}, None, "2026-01-01")
        for repo, npm, url in [("a/demo", None, None), ("b/demo", "one", None), ("b/demo", None, URL)]:
            candidate = entry(other, npm, None, None, repo, url)
            self.assertFalse(CH.advance(first, [candidate], {}, None, "2026-01-02")["events"])
        sig = {NAME: {"github": {"repo_id": 101}}, other: {"github": {"repo_id": 202}}}
        first = CH.advance({}, [entry()], sig, None, "2026-01-01")
        self.assertFalse(CH.advance(first, [entry(other)], sig, None, "2026-01-02")["events"])

    def test_case_collision_cannot_steal_repository_history(self):
        a, b, other = "org.a/Demo", "org.b/Demo", "org.a/demo"
        sig = {n: {"github": {"repo_id": i}} for n, i in [(a, 101), (b, 101), (other, 202)]}
        seed = CH.advance({}, [entry(a, "old")], sig, None, "2025-12-31")
        first = CH.advance(seed, [entry(a)], sig, None, "2026-01-01")
        history = [{"date": "2026-01-01", "field": "npm", "from": ["old"], "to": ["one"]}]
        self.assertEqual(first["events"], {a: history})
        moved = CH.advance(first, [entry(other), entry(b)], sig, None, "2026-01-02")
        self.assertEqual(
            moved["events"],
            {b: [{"date": "2026-01-02", "field": "namespace", "from": "org.a", "to": "org.b"}, *history]},
        )
        self.assertEqual({n: r["repo_id"] for n, r in moved["servers"].items()}, {b: 101, other: 202})
        partial = CH.advance(first, [entry(other), entry(b)], {b: sig[b]}, None, "2026-01-02")
        self.assertEqual(partial["events"], moved["events"])
        alone = CH.advance(first, [entry(other)], sig, None, "2026-01-02")
        self.assertEqual(alone["events"], {a: history})
        self.assertEqual(set(alone["servers"]), {a, other})

    def test_case_change_disambiguates_shared_repository_move(self):
        a, renamed, b, c = "org.a/Demo", "org.a/demo", "org.b/demo", "org.c/demo"
        sig = {n: {"github": {"repo_id": 101}} for n in (a, renamed, b, c)}
        seed = CH.advance({}, [entry(b, "old")], sig, None, "2025-12-31")
        first = CH.advance(seed, [entry(a), entry(b)], sig, None, "2026-01-01")
        history = [{"date": "2026-01-01", "field": "npm", "from": ["old"], "to": ["one"]}]
        self.assertEqual(first["events"], {b: history})
        reg = [entry(renamed), entry(c)]
        moved = CH.advance(first, reg, sig, None, "2026-01-02")
        self.assertEqual(
            moved["events"],
            {c: [{"date": "2026-01-02", "field": "namespace", "from": "org.b", "to": "org.c"}, *history]},
        )
        self.assertEqual(set(moved["servers"]), {renamed, c})
        self.assertEqual(CH.advance(moved, reg, sig, None, "2026-01-03")["events"], moved["events"])

    def test_case_change_leaves_ambiguous_repository_moves_unmatched(self):
        a, renamed = "org.a/Demo", "org.a/demo"
        b, c, d, e = ("org." + prefix + "/demo" for prefix in "bcde")
        sig = {n: {"github": {"repo_id": 101}} for n in (a, renamed, b, c, d, e)}
        first = CH.advance({}, [entry(a), entry(b), entry(d, "other")], sig, None, "2026-01-01")
        reg = [entry(renamed), entry(c), entry(e, "other")]
        result = CH.advance(first, reg, sig, None, "2026-01-02")
        self.assertFalse(result["events"])
        self.assertEqual(set(result["servers"]), {renamed, b, c, d, e})

    def test_namespace_move_with_one_missing_repository_id(self):
        a, b = "org.a/demo", "org.b/demo"
        scan = {n: {"github": {"repo_id": 101}} for n in (a, b)}
        for day1, day2 in [(scan, {}), ({}, scan)]:
            first = CH.advance({}, [entry(a)], day1, None, "2026-01-01")
            moved = CH.advance(first, [entry(b)], day2, None, "2026-01-02")
            self.assertEqual(
                moved["events"], {b: [{"date": "2026-01-02", "field": "namespace", "from": "org.a", "to": "org.b"}]}
            )
            self.assertEqual(set(moved["servers"]), {b})
            self.assertEqual(moved["servers"][b]["repo_id"], 101)
            restored = CH.advance(moved, [entry(b)], scan, None, "2026-01-03")
            self.assertEqual(restored["events"], moved["events"])

    def test_missing_id_requires_unique_complete_move_evidence(self):
        a, b, c = "org.a/demo", "org.b/demo", "org.c/demo"
        scan = {n: {"github": {"repo_id": 101}} for n in (a, b)}
        first = CH.advance({}, [entry(a)], scan, None, "2026-01-01")
        for reg in (
            [entry(b, pypi="other")],
            [entry(b, url=URL + "/other")],
            [entry(b, repo="x/y")],
            [entry(b), entry(c)],
        ):
            result = CH.advance(first, reg, {}, None, "2026-01-02")
            self.assertFalse(result["events"])
            self.assertIn(a, result["servers"])
        moved = CH.advance(first, [entry(c), entry(b)], scan, None, "2026-01-02")
        self.assertEqual(set(moved["events"]), {b})

    def test_namespace_move_with_unchanged_namesake(self):
        a, b, c = "org.a/demo", "org.b/demo", "org.c/demo"
        sig = {n: {"github": {"repo_id": i}} for n, i in [(a, 101), (b, 101), (c, 202)]}
        first = CH.advance({}, [entry(a), entry(c, repo="c/demo")], sig, None, "2026-01-01")
        moved = CH.advance(first, [entry(b), entry(c, repo="c/demo")], sig, None, "2026-01-02")
        self.assertEqual(
            moved["events"], {b: [{"date": "2026-01-02", "field": "namespace", "from": "org.a", "to": "org.b"}]}
        )
        self.assertEqual(set(moved["servers"]), {b, c})

    def test_concurrent_moves_require_unique_repository_ids(self):
        a, b, c, d = ("org." + prefix + "/demo" for prefix in "abcd")
        sig = {n: {"github": {"repo_id": i}} for n, i in [(a, 101), (b, 101), (c, 202), (d, 202)]}
        first = CH.advance({}, [entry(a), entry(c)], sig, None, "2026-01-01")
        reg = [entry(d), entry(b)]
        moved = CH.advance(first, reg, sig, None, "2026-01-02")
        self.assertEqual({n: rows[0]["from"] for n, rows in moved["events"].items()}, {b: "org.a", d: "org.c"})
        sig[d] = sig[b]
        self.assertFalse(CH.advance(first, reg, sig, None, "2026-01-02")["events"])

    def test_legacy_discovered_repository_survives_scan_gap(self):
        e = entry()
        del e["server"]["repository"]
        scan = {NAME: {"github": {"owner": "a", "repo": "demo", "via": "npm", "full_name": "B/demo", "repo_id": 101}}}
        with tempfile.TemporaryDirectory() as d:
            path = write_legacy_baseline(d, owner="b", repo_id=101)
            H.update(d, [e], {}, "2026-01-02")
            gap = H._read_gz(path)
            self.assertFalse(gap["events"])
            rec = gap["servers"][NAME]
            self.assertIsNone(rec["declared_repository"])
            self.assertEqual((rec["repository"], rec["owner"], rec["repo_id"]), ("https://github.com/a/demo", "b", 101))
            H.update(d, [e], scan, "2026-01-03")
            self.assertFalse(H._read_gz(path)["events"])
            H.update(d, [entry(repo="c/demo")], {}, "2026-01-04")
            self.assertEqual([r["field"] for r in H.recent_changes(d, "2026-01-04")[NAME]], ["repository", "owner"])

    def test_scan_gap_preserves_owner_and_discovered_repository(self):
        sig = {NAME: {"github": {"owner": "a", "repo": "demo", "via": "npm", "full_name": "B/demo", "repo_id": 101}}}
        for declared in (True, False):
            e = entry()
            if not declared:
                del e["server"]["repository"]
            first = CH.advance({}, [e], sig, None, "2026-01-01")
            for missing in (
                {},
                {NAME: {"entry_fp": "old", "github": {"full_name": "C/demo"}}},
                {NAME: {"github": {"owner": "a"}}},
            ):
                gap = CH.advance(first, [e], missing, None, "2026-01-02")
                restored = CH.advance(gap, [e], sig, None, "2026-01-03")
                self.assertFalse(restored["events"])
                self.assertEqual(gap["servers"][NAME]["repo_id"], 101)
                self.assertEqual(gap["servers"][NAME]["owner"], "b")
                self.assertEqual(gap["servers"][NAME]["repository"], "https://github.com/a/demo")
            changed = CH.advance(gap, [entry(repo="c/demo")], {}, None, "2026-01-03")
            self.assertEqual([r["field"] for r in changed["events"][NAME]], ["repository", "owner"])
            self.assertNotIn("repo_id", changed["servers"][NAME])
            returned = {NAME: {"github": {**sig[NAME]["github"], "full_name": "A/demo"}}}
            changed = CH.advance(gap, [e], returned, None, "2026-01-03")
            self.assertEqual(
                changed["events"][NAME], [{"date": "2026-01-03", "field": "owner", "from": "b", "to": "a"}]
            )

    def test_endpoint_move_compares_tools_and_permissions(self):
        url = "https://mcp.example.com/api/mcp"
        old = state("2026-01-01", [("save", True, False)])
        new = state("2026-01-02", [("save", False, False), ("delete", False, True)], url)
        first = CH.advance({}, [entry()], {}, old, "2026-01-01")
        rows = CH.advance(first, [entry(url=url)], {}, new, "2026-01-02")["events"][NAME]
        self.assertEqual(rows[0]["field"], "remotes")
        self.assertEqual(
            [(r["field"], r["server_text"]["tool"], r["from"], r["to"], r["via"]) for r in rows[1:]],
            [("tools", "delete", False, True, url), ("readOnlyHint", "save", True, False, url)],
        )
        self.assertEqual(CH.visible(rows, entry(url=url), new), rows)
        self.assertEqual(CH.visible(rows, entry(url=url), None), rows[:1])

    def test_older_github_metadata_cannot_reverse_confirmed_owner(self):
        def scan(day, owner):
            return {NAME: {"github": {"meta_at": day + "T12:00:00Z", "full_name": owner + "/demo"}}}

        first = CH.advance({}, [entry()], scan("2026-01-01", "B"), None, "2026-01-01")
        gap = CH.advance(first, [entry()], {}, None, "2026-01-02")
        stale = CH.advance(gap, [entry()], scan("2025-12-31", "A"), None, "2026-01-03")
        self.assertFalse(stale["events"])
        fresh = CH.advance(stale, [entry()], scan("2026-01-04", "C"), None, "2026-01-04")
        self.assertEqual(fresh["events"][NAME], [{"date": "2026-01-04", "field": "owner", "from": "b", "to": "c"}])

    def test_legacy_lowercase_remote_upgrades_once(self):
        url = "https://mcp.example.com/Public/mcp"
        lower = url.lower()
        with tempfile.TemporaryDirectory() as d:
            path = write_legacy_baseline(d, remotes=[lower], methods={lower: ["streamable-http"]})
            H.update(d, [entry(url=url)], {}, "2026-01-02")
            upgraded = H._read_gz(path)
            self.assertFalse(upgraded["events"])
            self.assertEqual(upgraded["servers"][NAME]["remotes"], [url])
            H.update(d, [entry(url=lower)], {}, "2026-01-03")
            self.assertEqual(
                H.recent_changes(d, "2026-01-03"),
                {NAME: [{"date": "2026-01-03", "field": "remotes", "from": [url], "to": [lower]}]},
            )

    def test_legacy_remote_upgrade_preserves_other_changes(self):
        url = "https://mcp.example.com/Public/mcp"
        moved = "https://mcp.example.com/api/mcp"
        e = entry(url=url)
        e["server"]["remotes"].append({"type": "streamable-http", "url": moved})
        with tempfile.TemporaryDirectory() as d:
            path = write_legacy_baseline(
                d,
                remotes=sorted([url.lower(), URL]),
                methods={url.lower(): ["sse"], URL: ["streamable-http"]},
                lists={URL: {"at": "2026-01-01T12:00:00Z", "marks": {"save": [True, False]}}},
            )
            new = state("2026-01-02", [("save", False, False)], moved)
            H.update(d, [e], {}, "2026-01-02", tools=new)
            rows = H._read_gz(path)["events"][NAME]
            self.assertEqual([r["field"] for r in rows], ["remotes", "transport", "readOnlyHint"])
            self.assertEqual(rows[0]["from"], sorted([url, URL]))
            self.assertEqual(rows[0]["to"], sorted([url, moved]))
            self.assertEqual([r["via"] for r in rows[1:]], [url, moved])

    def test_legacy_remote_upgrade_during_namespace_move(self):
        url = "https://mcp.example.com/Public/mcp"
        b = "org.b/demo"
        with tempfile.TemporaryDirectory() as d:
            path = write_legacy_baseline(
                d, repo_id=101, remotes=[url.lower()], methods={url.lower(): ["streamable-http"]}
            )
            H.update(d, [entry(b, url=url)], {}, "2026-01-02")
            moved = H._read_gz(path)
            self.assertEqual(
                moved["events"],
                {b: [{"date": "2026-01-02", "field": "namespace", "from": "com.example", "to": "org.b"}]},
            )
            self.assertEqual(moved["servers"][b]["repo_id"], 101)
            # A later move must use the case-sensitive baseline.
            later = CH.advance(moved, [entry(NAME, url=url.lower())], {}, None, "2026-01-03")
            self.assertEqual(set(later["servers"]), {b, NAME})

    def test_mixed_baselines_cannot_share_a_move_target(self):
        with tempfile.TemporaryDirectory() as d:
            doc = H._read_gz(write_legacy_baseline(d, repo_id=101))
        c = "org.c/demo"
        doc["servers"][c] = CH.observe(entry(c), {}, None)
        result = CH.advance(doc, [entry("org.b/demo")], {}, None, "2026-01-02")
        self.assertFalse(result["events"])
        self.assertEqual(set(result["servers"]), {NAME, c, "org.b/demo"})

    def test_remote_path_case_is_significant(self):
        before = "https://mcp.example.com/Public/mcp"
        after = "https://mcp.example.com/public/mcp"
        self.assertEqual(CH.address("HTTPS://MCP.EXAMPLE.COM:443/Public/mcp/"), before)
        first = CH.advance({}, [entry(url=before)], {}, None, "2026-01-01")
        changed = CH.advance(first, [entry(url=after)], {}, None, "2026-01-02")
        self.assertEqual(
            changed["events"], {NAME: [{"date": "2026-01-02", "field": "remotes", "from": [before], "to": [after]}]}
        )

    def test_tool_case_collision_is_local_to_its_group(self):
        stable = [("a", True, None), ("A", False, None)]
        old = CH.observe(entry(), {}, state("2026-01-01", stable + [("Read", True, None)]))
        new = CH.observe(entry(), {}, state("2026-01-02", stable[::-1] + [("read", True, None)]))
        self.assertFalse(CH.diff(old, new, "2026-01-02"))
        newer = CH.observe(entry(), {}, state("2026-01-03", stable + [("READ", False, None)]))
        rows = CH.diff(new, newer, "2026-01-03")
        self.assertEqual([(r["field"], r["server_text"]["tool"]) for r in rows], [("readOnlyHint", "READ")])

    def test_missing_and_older_lists_preserve_the_last_complete_read(self):
        doc = CH.advance({}, [entry()], {}, state("2026-01-01", [("a", False, None)]), "2026-01-01")
        for day, tools in [("2026-01-02", None), ("2026-01-03", state("2025-12-31", []))]:
            doc = CH.advance(doc, [entry()], {}, tools, day)
            self.assertFalse(doc["events"])
        doc = CH.advance(doc, [entry()], {}, state("2026-01-04", []), "2026-01-04")
        self.assertEqual(doc["events"][NAME][0]["server_text"], {"tool": "a"})

    def test_public_values_and_connection_method(self):
        e = entry(url=URL + "?key=private-value")
        e["server"]["description"] = "free text"
        a = CH.observe(e, {}, None)
        self.assertNotIn("private-value", json.dumps(a))
        self.assertNotIn("free text", json.dumps(a))
        e["server"]["remotes"][0]["type"] = "sse"
        b = CH.observe(e, {}, None)
        self.assertEqual([x["field"] for x in CH.diff(a, b, "2026-01-01")], ["transport"])

    def test_owner_change_without_repository_edit_and_stale_signals(self):
        old = CH.observe(entry(), {"github": {"owner": "A"}}, None)
        new = CH.observe(entry(), {"github": {"owner": "a", "full_name": "B/demo"}}, None)
        self.assertEqual(
            CH.diff(old, new, "2026-01-01"), [{"date": "2026-01-01", "field": "owner", "from": "a", "to": "b"}]
        )
        stale = CH.observe(entry(), {"github": {"owner": "b"}, "entry_fp": "older"}, None)
        self.assertEqual(old, stale)

    def test_tools_are_public_only_while_the_list_is_public(self):
        old = CH.observe(entry(), {}, state("2026-01-01", [("A", True, False)]))
        new = CH.observe(entry(), {}, state("2026-01-02", [("a", True, False)]))
        self.assertFalse(CH.diff(old, new, "2026-01-02"))
        st = state("2026-01-03", [("a", False, False), ("A", True, False), ("free text", True, None)])
        rec = CH.observe(entry(), {}, st)
        self.assertNotIn("free text", json.dumps(rec))
        rows = CH.diff(new, rec, "2026-01-03")
        self.assertEqual(len(rows), 3)
        self.assertEqual(CH.visible(rows, entry(), st), rows)
        for text in ("新增", "Added", "标注为只读", "Marked as read-only"):
            self.assertIn(text, build.changes_html(rows))
        st["servers"][TL.key_of(URL)]["hidden"] = {"why": "private"}
        self.assertEqual(CH.visible(rows, entry(), st), [])
        self.assertFalse(CH.diff(rec, CH.observe(entry(), {}, st), "2026-01-04"))

    def test_public_json_and_page(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            h = root / "history"
            reg = [entry(npm="new"), entry("com.example/steady")]
            sig = {"com.example/steady": {}}
            H.update(h, [entry(), reg[1]], sig, "2026-01-01")
            H.update(h, reg, sig, "2026-01-02")
            (root / "r").write_text(json.dumps(reg))
            (root / "s").write_text(json.dumps(sig))
            with patch.object(H, "datetime") as clock:
                clock.now.return_value.date.return_value.isoformat.return_value = "2026-01-02"
                build.main(root / "r", root / "s", d, True, history_dir=h)
            for n in (NAME, "com.example/steady"):
                page = (root / "mcp/s" / n / "index.html").read_text(encoding="utf-8")
                api = json.loads((root / "mcp/api" / (n + ".json")).read_text(encoding="utf-8"))
                self.assertEqual(api["changes"], H.recent_changes(h, "2026-01-02").get(n, []))
                for word in (
                    "1 change in the last 30 days",
                    "最近 30 天有 1 项变化",
                    "npm 包名",
                    "one</code> → <code>new",
                ):
                    self.assertEqual(word in page, n == NAME)
            self.assertNotIn(
                "<script>",
                build.changes_html([{"date": "2026-01-02", "field": "owner", "from": None, "to": "<script>"}]),
            )
