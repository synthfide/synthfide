import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import find_tool as F  # noqa: E402
import tool_list as TL  # noqa: E402
import trials  # noqa: E402


NAME = "com.example/docs"
URL = "https://api.example.com/mcp"
REMOTE = {"type": "streamable-http", "url": URL}
ENTRY = {
    "server": {
        "name": NAME,
        "title": "Weather",
        "description": "Read a page",
        "remotes": [REMOTE],
        "packages": [{"identifier": "local", "registryType": "npm"}],
    }
}
KEY = TL.key_of(URL)
AT = "2026-12-15T01:02:03Z"


def state():
    tools = [
        {"name": "fetchPage", "ro": True, "params": {"articleId": [], "#0123456789": []}},
        {"name": "bad label", "params": {"privateInput": []}},
        {"long": "unknown", "params": {"hiddenArg": []}},
    ]
    return {"servers": {KEY: {"at": AT, "tools": tools}}}


FIXTURES = Path(__file__).resolve().parents[2] / "mcp-server/test/fixtures"


class FindTool(unittest.TestCase):
    def test_login_phrases(self):
        for text, expected, phrases in json.loads((FIXTURES / "find_terms.json").read_text(encoding="utf-8")):
            ignored = []
            self.assertEqual(F.terms(text, ignored), expected, text)
            self.assertEqual(ignored, phrases, text)

    def test_nested_credentials_and_incomplete_declarations(self):
        variables = {"token": {"isRequired": True, "isSecret": True}}
        header = {"name": "Authorization", "value": "Bearer {token}", "variables": variables}
        for raw in (dict(REMOTE, headers=[header]), dict(REMOTE, url=URL + "/{token}", variables=variables)):
            self.assertIs(F.remote_way(raw, NAME, state(), None, None)["declared_keys"], True)
        for patch in (
            {"headers": "bad"},
            {"variables": []},
            {"variables": {"token": {"isSecret": True}}},
            {"headers": [dict(header, variables={}, isRequired=False)]},
            {"url": URL + "/{token}"},
        ):
            self.assertIsNone(F.declared_keys(dict(REMOTE, **patch)))
        self.assertIs(F.declared_keys(REMOTE), False)
        self.assertIs(
            F.declared_keys(dict(REMOTE, variables={"token": {"isRequired": False, "isSecret": True}})), False
        )

    def test_wildcard_and_exception_domains_for_backup(self):
        psl = (set(), {"ck"}, {"www.ck"})
        for host, expected in json.loads((FIXTURES / "find_domains.json").read_text(encoding="utf-8")):
            self.assertEqual(F.domain("https://" + host, psl), expected, host)
        self.assertIsNone(F.domain("https://tenant.ck", psl))
        self.assertEqual(F.domain("https://api.www.ck", psl), "www.ck")

    def test_sorted_postings_without_popularity_or_cutoff(self):
        entries = [
            {"server": dict(ENTRY["server"], name=f"com.example/{i}", stars=i, downloads=i)}
            for i in reversed(range(2001))
        ]
        words, _ = F.build(entries, [], None)
        self.assertEqual(words["weather"], sorted(e["server"]["name"] for e in entries))
        self.assertEqual(words, F.build(entries[::-1], [{"name": "com.example/1", "score": 99}], None)[0])
        self.assertEqual(F.RULES["max_servers_per_word"], 2000)

    def test_public_tools_parameters_and_order(self):
        words, servers = F.build([ENTRY], [], state())
        for term in ("docs", "weather", "page", "read", "fetch", "article"):
            self.assertEqual(words[term], [NAME])
        for term in ("hidden", "bad", "private", "0123456789"):
            self.assertNotIn(term, words)
        remote, local = servers[NAME]["ways"]
        self.assertEqual((remote["kind"], local["kind"]), ("remote", "local"))
        self.assertEqual(remote["read_at"], AT)
        self.assertEqual([op["name"] for op in remote["operations"]], ["fetchPage"])
        self.assertNotIn("operations", local)
        self.assertNotIn(URL, json.dumps(servers))

    def test_validation_rejects_missing_extra_or_repeated_postings(self):
        words, servers = F.build([ENTRY], [], state())
        F.validate(words, servers)
        for change in ({"article": []}, {"hidden": [NAME]}, {"article": [NAME, NAME]}):
            with self.assertRaises(ValueError):
                F.validate(dict(words, **change), servers)

    def test_rebuild_removes_hidden_pending_and_undisplayable_names(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "find-tool"

            def files():
                return "".join(p.read_text(encoding="utf-8") for p in root.glob("*.json"))

            for reason in ("auth", "unfinished", "pending"):
                current = state()
                F.write(folder, [ENTRY], [], current)
                self.assertEqual(len(list(root.glob("*.json"))), 41)
                self.assertIn("fetchPage", files())
                manifest = json.loads((root / "rules.json").read_bytes())
                self.assertEqual(len(manifest["hashes"]), 40)
                for key, digest in manifest["hashes"].items():
                    data = (root / (key + ".json")).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                    self.assertEqual(json.loads(data)["build_id"], manifest["build_id"])
                if reason == "pending":
                    current["open"] = {"pending": [KEY]}
                else:
                    current["servers"][KEY]["hidden"] = {"why": reason, "at": AT}
                F.write(folder, [ENTRY], [], current)
                self.assertNotEqual(json.loads((root / "rules.json").read_bytes())["build_id"], manifest["build_id"])
                for token in ("article", "fetchPage", "privateInput", "hiddenArg"):
                    self.assertNotIn(token, files())

    def test_required_headers_and_unknown_domains(self):
        for secret in (False, True):
            remote = dict(REMOTE, headers=[{"name": "X-Key", "isRequired": True, "isSecret": secret}])
            way = F.remote_way(remote, NAME, state(), None, None)
            self.assertTrue(way["declared_keys"])
            self.assertNotIn("operations", way)
        psl = ({"uk", "co.uk", "com", "app", "vercel.app"}, set(), set())
        self.assertEqual(F.domain("https://sub.a.co.uk", psl), "a.co.uk")
        self.assertEqual(F.domain("https://sub.a.vercel.app", psl), "a.vercel.app")
        for url in ("https://127.0.0.1", "https://localhost", "https://co.uk", "https://bad.invalid"):
            self.assertIsNone(F.domain(url, psl))
        self.assertIsNone(F.domain(URL, None))

    def test_exercises_require_the_exact_public_address_and_feature(self):
        name, (url, operation) = next(iter(trials.ALLOWED.items()))
        other = url + "/extra"
        entry = {"server": {"name": name, "remotes": [dict(REMOTE, url=u) for u in (url, other)]}}
        data = {"servers": {TL.key_of(u): {"at": AT, "tools": [{"name": operation}]} for u in (url, other)}}
        report = {"name": name, "trial": {"latest": {"endpoint": url, "tool": operation}}}
        first, second = F.build([entry], [report], data)[1][name]["ways"]
        self.assertEqual(first["trial"], report["trial"])
        self.assertNotIn("trial", second)
        data["servers"][TL.key_of(url)]["tools"] = [{"name": "different"}]
        self.assertNotIn("trial", F.build([entry], [report], data)[1][name]["ways"][0])

    def test_copy_example_and_bilingual_rules(self):
        page = build.use_page("../../")
        for snippet in (
            'data-copy-lang="find-task"',
            'id="find-task-en"',
            'id="find-task-zh-CN"',
            "find_tool",
            "no_sign_in=true",
            "read_only=true",
            "读取网页正文",
        ):
            self.assertIn(snippet, page)
        rules = trials.overview({}, set(), lambda a, b: a + b)
        self.assertIn("Exercises leave transparency scores, tiers and transparency rankings unchanged.", rules)
        self.assertIn("uses exercise results as one source of evidence", rules)
        self.assertIn("练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。", rules)
