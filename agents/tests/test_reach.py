"""Which contact addresses may be shown (agents/reach.py); mcp-server/src/reach.ts checks the same cases."""

import json, os, random, sys, time, unittest

sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "mcp-score"))
sys.path.insert(2, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import reach as R  # noqa: E402
import agent_card as A  # noqa: E402

FIXED = [
    ("https://example.com/a2a;token=demo", "unsafe"),  # a secret written as a path parameter
    ("https://example.com/token=demo/card.json", "unsafe"),
    ("https://example.com/api/key:abc123", "unsafe"),
    ("https://example.com/v1/models:generate", None),
    ("https://agent.example.com/a2a", None),
    ("https://agent.example.com/a2a/v1", None),
    ("https://keymaster.example.com/signals", None),
    ("https://x.com/rpc", None),
    ("http://x.com/a2a", "invalid"),
    ("https://1.2.3.4/a2a", "invalid"),
    ("https://x.com:8443/a2a", "invalid"),
    ("https://x.com:443/a2a", None),
    ("https://x.com/a b", "invalid"),
    ("https://例子.com/a", "invalid"),
    ("https://x.com/a?token=1", "unsafe"),
    ("https://x.com/a#frag", "unsafe"),
    ("https://u:p@x.com/a", "unsafe"),
    ("https://x.com/%68ooks/1", "unsafe"),
    ("https://x.com/api/token/run", "unsafe"),
    ("https://x.com/token-risk/run", "unsafe"),
    ("https://x.com/connect/SECRET123abcXYZ456", "unsafe"),
    ("https://x.com/abcdefghijklmnopq", "unsafe"),
    ("https://x.com/abc123def456", "unsafe"),
    ("https://x.com/abc123", None),
    ("https://x.com/" + "a" * 25, "unsafe"),
    ("https://x.com/eyJhbGciOiJIUzI1NiJ9.eyJzdWIi.abc", "unsafe"),
    ("https://hooks.slack.com/services/T0/B0/x", "unsafe"),
    ("https://discord.com/api/webhooks/1/x", "unsafe"),
    ("https://discord.com/app", None),
    ("https://hooks.zapier.com/x", "unsafe"),
    ("https://a.webhook.office.com/x", "unsafe"),
    ("https://x.com/" + "a/" * 260, "unsafe"),
    ("https://1.2.3.4/token/x", "unsafe"),
    ("https://x.com/a b/secret", "unsafe"),
    ("https://x.com/例/abc", "invalid"),
]
PARTS = [
    "a2a",
    "rpc",
    "v1",
    "api",
    "token",
    "Key",
    "sig",
    "hooks",
    "abc123def456",
    "abcdefghijklmnop",
    "x" * 25,
    "%41",
    "a b",
    "é",
    "",
    ".",
    "..",
    "agent-card.json",
    "?q=1",
    "#f",
    "@",
    ":8443",
    "\\",
    "keymaster",
    "signals",
]
HOSTS = [
    "x.com",
    "X.COM",
    "x.com.",
    "1.2.3.4",
    "u@x.com",
    "x.com:443",
    "x.com:80",
    "hooks.slack.com",
    "discord.com",
    "hooks.zapier.com",
    "t.webhook.office.com",
    "例子.com",
    "localhost",
]


def random_urls(n, seed=11):
    rnd = random.Random(seed)
    out = set()
    while len(out) < n:
        path = "/".join(rnd.choice(PARTS) for _ in range(rnd.randint(0, 4)))
        out.add(rnd.choice(["https://", "HTTPS://", "http://", ""]) + rnd.choice(HOSTS) + rnd.choice(["/", ""]) + path)
    return sorted(out)


class Reach(unittest.TestCase):
    def test_fixed(self):
        for u, want in FIXED:
            self.assertEqual(R.unsafe_reason(u), want, u)

    def test_vectors_file_is_current(self):
        want = [[u, R.unsafe_reason(u)] for u, _ in FIXED] + [[u, R.unsafe_reason(u)] for u in random_urls(2000)]
        path = os.path.join(HERE, "reach_vectors.json")
        if os.environ.get("WRITE_VECTORS"):
            json.dump(want, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        self.assertEqual(json.load(open(path, encoding="utf-8")), want)

    def test_canonical_vectors_file_is_current(self):
        """The full hash of the canonical card URL, which the live check compares (mcp-server/test/reach.test.ts)."""
        sys.path.insert(1, HERE)
        from test_invariants import random_urls as id_urls

        want = [[u, R.url_hash(u), R.lookup_code(u)] for u in id_urls(3000)[::3]]
        path = os.path.join(HERE, "canon_vectors.json")
        if os.environ.get("WRITE_VECTORS"):
            json.dump(want, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        self.assertEqual(json.load(open(path, encoding="utf-8")), want)

    def test_hide_is_idempotent_and_keeps_safe(self):
        for u in random_urls(2000):
            h = R.hide(u)
            self.assertEqual(R.hide(h), h)
            probe = "https://" + u[7:] if u[:7].lower() == "http://" else u
            if R.unsafe_reason(probe) is None:
                self.assertEqual(h, u)
            else:
                self.assertRegex(h, R.HIDDEN_RE)

    def test_nothing_unconfirmed_is_published(self):
        """wss://, leading spaces and secrets in text: hidden everywhere a value is published."""
        for u in (
            "wss://example.com/rpc?token=demo",
            " https://example.com/rpc?token=demo",
            "https://example.com/a2a;token=demo",
        ):
            self.assertRegex(R.hide(u), R.HIDDEN_RE)
            self.assertNotIn("demo", json.dumps(R.hide_all({"x": [u, {"en": "see " + u.strip() + " now"}]})))
        self.assertEqual(
            R.hide_link("https://github.com/modelcontextprotocol/servers"),
            "https://github.com/modelcontextprotocol/servers",
        )
        self.assertRegex(R.hide_link("https://github.com/x/y?token=1"), R.HIDDEN_RE)
        self.assertEqual(
            R.scheme_host("https://u:p@agent.example.com:443/a2a/abcdefghijklmnopqrstu"), "https://agent.example.com"
        )

    def test_address_rules_need_only_the_standard_library(self):
        """The MCP score job imports these rules before it installs the agents' packages."""
        import subprocess

        code = (
            "import sys\nfor m in ('rfc8785','joserfc','cryptography','yaml'): sys.modules[m] = None\n"
            "sys.path[:0] = [%r, %r]\nimport reach, score"
            % (os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "..", "mcp-score"))
        )
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()


class HistoryCompat(unittest.TestCase):
    """Records written before addresses were hidden and interfaces were kept compare cleanly with today's."""

    def setUp(self):
        sys.path.insert(1, os.path.join(HERE, "..", "..", "mcp-score"))
        import agent_history as AH

        self.AH = AH

    def test_old_raw_secret_endpoint_is_not_a_change(self):
        raw = "https://hooks.slack.com/services/T0/B0/x"
        old = {"url": "https://a.com/.well-known/agent-card.json", "endpoints": [raw]}
        new = {
            "url": "https://a.com/.well-known/agent-card.json",
            "endpoints": [R.hide(raw)],
            "interfaces": [[R.hide(raw), "JSONRPC", None, None]],
        }
        self.assertEqual(self.AH.diff({"a.com": old}, {"a.com": new}, "2026-12-18"), [])

    def test_interface_change_at_same_address_is_an_endpoint_change(self):
        u = "https://a.com/a2a"
        old = {"url": "https://a.com/c.json", "endpoints": [u], "interfaces": [[u, "JSONRPC", "1.0", None]]}
        new = {"url": "https://a.com/c.json", "endpoints": [u], "interfaces": [[u, "GRPC", "1.0", None]]}
        ev = self.AH.diff({"a": old}, {"a": new}, "2026-12-18")
        self.assertEqual([e["type"] for e in ev], ["endpoints_changed"])

    def test_old_record_without_interfaces_compares_by_address(self):
        u = "https://a.com/a2a"
        old = {"url": "https://a.com/c.json", "endpoints": [u]}
        new = {"url": "https://a.com/c.json", "endpoints": [u], "interfaces": [[u, "GRPC", "1.0", None]]}
        self.assertEqual(self.AH.diff({"a": old}, {"a": new}, "2026-12-18"), [])

    def test_old_raw_card_url_is_the_same_card(self):
        raw = "https://a.com/connect/SECRET123abcXYZ456/card.json"
        self.assertFalse(self.AH.other_url(raw, R.hide(raw)))
        self.assertTrue(self.AH.other_url(raw, "https://a.com/other.json"))


class NoRollback(unittest.TestCase):
    def test_still_removed(self):
        import agent_history as AH

        self.assertTrue(AH.still_removed({"checked_at": "2026-12-01T00:00:00Z"}, "2026-12-02T00:00:00Z"))
        self.assertTrue(AH.still_removed({"checked_at": None}, "2026-12-02T00:00:00Z"))
        self.assertFalse(AH.still_removed({"checked_at": "2026-12-03T00:00:00Z"}, "2026-12-02T00:00:00Z"))
        self.assertFalse(AH.still_removed({"checked_at": "2026-12-01T00:00:00Z"}, None))

    def test_old_reading_of_removed_card_does_not_come_back(self):
        import shutil, tempfile
        import agent_history as AH
        from test_agents import signals, v1_card, other, gone

        d = tempfile.mkdtemp()
        try:
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-01T01:00:00Z"), "o": other()}, "2026-12-01")
            AH.update(d, {"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}, "2026-12-02")
            ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
            self.assertEqual([e.get("at") for e in ev if e["type"] == "card_removed"], ["2026-12-02T01:00:00Z"])
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-01T01:00:00Z"), "o": other()}, "2026-12-03")
            self.assertEqual(AH.removals(d), {"agent.example.com": "2026-12-02T01:00:00Z"})
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-04T01:00:00Z"), "o": other()}, "2026-12-04")
            self.assertEqual(AH.removals(d), {})
        finally:
            shutil.rmtree(d)

    def test_legacy_removal_counts_as_end_of_day(self):
        import tempfile, agent_history as AH

        d = self.enterContext(tempfile.TemporaryDirectory())
        with open(os.path.join(d, "events.jsonl"), "w") as f:
            f.write(json.dumps({"date": "2026-12-02", "agent": "a.com", "type": "card_removed"}) + "\n")
        self.assertEqual(AH.removals(d), {"a.com": "2026-12-02T23:59:59Z"})

    def test_older_build_is_not_deployed(self):
        import tempfile, site_check

        d = self.enterContext(tempfile.TemporaryDirectory())
        os.makedirs(os.path.join(d, "agents", "api"))
        with open(os.path.join(d, "agents", "api", "manifest.json"), "w") as f:
            json.dump({"data_as_of": "2026-12-02T00:00:00Z"}, f)
        live = lambda t: lambda u: json.dumps({"data_as_of": t}).encode()  # noqa: E731
        self.assertIsNotNone(site_check.older_than_live(d, "u", live("2026-12-03T00:00:00Z")))
        self.assertIsNone(site_check.older_than_live(d, "u", live("2026-12-02T00:00:00Z")))
        self.assertIsNotNone(site_check.older_than_live(d, "u", lambda u: b"<html>"))


class Citation(unittest.TestCase):
    def setUp(self):
        import agent_score as S

        self.S = S

    def ext(self, profile, uri=None):
        return {
            "capabilities": {
                "extensions": [{"uri": uri or self.S.EXT_URI, "required": False, "params": {"profile": profile}}]
            }
        }

    def test_exact_profile_is_cited(self):
        self.assertEqual(self.S.citation(self.ext("https://synthfide.com/agents/a/x.com/"), "x.com"), "cited")

    def test_another_profile_is_a_mismatch(self):
        self.assertEqual(self.S.citation(self.ext("https://synthfide.com/agents/a/y.com/"), "x.com"), "mismatch")
        self.assertEqual(self.S.citation(self.ext("https://synthfide.com/agents/a/x.com/card/"), "x.com"), "mismatch")

    def test_other_shapes_are_ignored(self):
        for card in [
            self.ext("https://evil.example/agents/a/x.com/"),
            self.ext(5),
            self.ext("https://synthfide.com/agents/a/x.com/", "https://other/ext"),
            {"capabilities": {"extensions": "x"}},
            {"capabilities": []},
            {},
        ]:
            self.assertIsNone(self.S.citation(card, "x.com"), card)

    def test_acknowledged_is_kept_for_good(self):
        import shutil, tempfile
        import agent_history as AH
        from test_agents import signals, v1_card, other, CARD

        d = tempfile.mkdtemp()
        try:
            claimed = {"https://example.com/.well-known/synthfide.json": {"agents": [CARD]}}
            AH.update(
                d,
                {"h": signals(v1_card(), claims=claimed, attempted_at="2026-12-01T01:00:00Z"), "o": other()},
                "2026-12-01",
            )
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-02T01:00:00Z"), "o": other()}, "2026-12-02")
            latest = AH.H._read_gz(os.path.join(d, "latest.json.gz"))
            self.assertTrue(latest["agent.example.com"]["acknowledged"])
            self.assertFalse(latest["agent.example.com"].get("domain_claim"))
        finally:
            shutil.rmtree(d)

    def test_a_second_scan_on_the_same_day_keeps_a_confirmation(self):
        import shutil, tempfile
        import agent_history as AH
        from test_agents import signals, v1_card, other, CARD

        d = tempfile.mkdtemp()
        try:
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-01T01:00:00Z"), "o": other()}, "2026-12-01")
            claimed = {"https://example.com/.well-known/synthfide.json": {"agents": [CARD]}}
            r = AH.update(
                d,
                {"h": signals(v1_card(), claims=claimed, attempted_at="2026-12-01T09:00:00Z"), "o": other()},
                "2026-12-01",
            )
            self.assertTrue(r.get("skipped"))
            self.assertIn("agent.example.com", AH.acknowledged_ids(d))
            AH.update(d, {"h": signals(v1_card(), attempted_at="2026-12-02T01:00:00Z"), "o": other()}, "2026-12-02")
            self.assertIn("agent.example.com", AH.acknowledged_ids(d))
            self.assertEqual(AH.H.verify(d), [])  # the extra file is not part of the hash chain
        finally:
            shutil.rmtree(d)


class BuildPaths(unittest.TestCase):
    def test_an_id_that_needs_another_ids_file_as_a_folder_is_left_out(self):
        import agent_build as B

        ids = {"example.com/a", "example.com/a.json/b", "example.com/b", "example.com/a/index.html"}
        self.assertTrue(B.shadowed("example.com/a.json/b", ids))
        self.assertFalse(B.shadowed("example.com/a", ids))
        self.assertFalse(B.shadowed("example.com/b", ids))
        self.assertTrue(
            B.shadowed("example.com/a/index.html", ids)
        )  # its page would need a/example.com/a/index.html as a folder


class ContactRules(unittest.TestCase):
    def test_addresses_only_from_the_newest_reading_that_worked(self):
        import agent_build as B
        from datetime import datetime, timezone

        now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
        s = {"reachable": True, "checked_at": "2026-12-18T01:00:00Z", "attempted_at": "2026-12-18T01:00:00Z"}
        self.assertTrue(B.contact_ok(s, dict(s), now))
        self.assertFalse(B.contact_ok(dict(s, reachable=False), None, now))
        self.assertFalse(B.contact_ok(s, {"checked_at": "2026-12-18T02:00:00Z"}, now))  # the history read a newer one
        self.assertFalse(
            B.contact_ok(s, dict(s, reachable=False, attempted_at="2026-12-18T03:00:00Z"), now)
        )  # failed since
        self.assertFalse(
            B.contact_ok(dict(s, checked_at="2026-12-14T01:00:00Z", attempted_at="2026-12-14T01:00:00Z"), None, now)
        )

    def test_one_card_in_two_spellings_keeps_its_profile(self):
        recs = {
            "a": {"url": "https://x.com/%61.json", "card": {"n": 1}, "checked_at": "2"},
            "b": {"url": "https://x.com/a.json", "card": {"n": 2}, "checked_at": "1"},
        }
        self.assertEqual(list(A.by_id(recs)), ["x.com/a"])

    def test_a_failed_retry_in_another_spelling_makes_the_card_unreachable(self):
        recs = {
            "a": {
                "url": "https://x.com/a.json",
                "card": {"n": 1},
                "checked_at": "2026-12-18T10:00:00Z",
                "attempted_at": "2026-12-18T10:00:00Z",
                "reachable": True,
            },
            "b": {
                "url": "https://x.com/%61.json",
                "card": {"n": 0},
                "checked_at": "2026-12-18T09:00:00Z",
                "attempted_at": "2026-12-18T11:00:00Z",
                "reachable": False,
            },
        }
        r = A.by_id(recs)["x.com/a"]
        self.assertEqual((r["card"], r["reachable"]), ({"n": 1}, False))

    def test_a_failed_attempt_with_no_card_in_another_spelling_counts(self):
        recs = {
            "a": {
                "url": "https://x.com/a.json",
                "card": {"n": 1},
                "checked_at": "2026-12-18T10:00:00Z",
                "attempted_at": "2026-12-18T10:00:00Z",
                "reachable": True,
            },
            "b": {"url": "https://x.com/%61.json", "status": 404, "attempted_at": "2026-12-18T11:00:00Z"},
        }
        self.assertFalse(A.by_id(recs)["x.com/a"]["reachable"])

    def test_failed_attempts_as_the_scan_writes_them_count(self):
        ok = {
            "url": "https://x.com/a.json",
            "card": {"n": 1},
            "checked_at": "2026-12-18T10:00:00Z",
            "attempted_at": "2026-12-18T10:00:00Z",
            "reachable": True,
        }
        for miss in (
            {"target": "https://x.com/%61.json", "status": 404, "attempted_at": "2026-12-18T11:00:00Z"},
            {
                "target": "https://x.com/z.json",
                "gone_url": "https://x.com/%61.json",
                "status": 404,
                "attempted_at": "2026-12-18T11:00:00Z",
            },
        ):
            self.assertFalse(A.by_id({"a": ok, "b": miss})["x.com/a"]["reachable"], miss)
        host = {
            "url": "https://x.com/.well-known/agent-card.json",
            "card": {"n": 1},
            "checked_at": "2026-12-18T10:00:00Z",
            "attempted_at": "2026-12-18T10:00:00Z",
            "reachable": True,
        }
        miss = {
            "target": "x.com",
            "status": 0,
            "attempted_at": "2026-12-18T11:00:00Z",
            "tried": ["/.well-known/agent-card.json"],
        }
        self.assertFalse(A.by_id({"a": host, "b": miss})["x.com"]["reachable"])
        # a host scan requests only the well-known paths (and may stop after the first): a card elsewhere keeps its reading
        root = dict(host, url="https://x.com/")
        self.assertTrue(A.by_id({"a": root, "b": miss})["x.com"]["reachable"])
        old = dict(host, url="https://x.com/.well-known/agent.json")
        self.assertTrue(A.by_id({"a": old, "b": miss})["x.com"]["reachable"])
        self.assertTrue(A.by_id({"a": host, "b": dict(miss, tried=None)})["x.com"]["reachable"])

    def test_the_scan_records_the_paths_it_requested(self):
        import agent_scan as SC
        from unittest import mock

        with mock.patch.object(SC, "timed", return_value=(0, b"")):
            s = SC.card_signals("x.com", {})
        self.assertEqual(s["tried"], ["/.well-known/agent-card.json"])  # stopped after no answer
        with mock.patch.object(SC, "timed", return_value=(404, b"")):
            s = SC.card_signals("x.com", {})
        self.assertEqual(s["tried"], list(A.WELL_KNOWN))

    def test_a_host_scan_that_stopped_early_keeps_the_older_well_known_card(self):
        import agent_scan as SC
        from unittest import mock

        good = {
            "target": "x.com",
            "url": "https://x.com/.well-known/agent.json",
            "card": {"n": 1},
            "reachable": True,
            "checked_at": "2026-12-18T10:00:00Z",
            "attempted_at": "2026-12-18T10:00:00Z",
            "sources": [],
            "mcp": [],
        }
        with mock.patch.object(SC, "timed", return_value=(0, b"")):
            s = SC.card_signals("x.com", {})  # no answer at the first path: the scan stops there
        kept = SC.merge(good, s)
        self.assertTrue(kept["reachable"])
        self.assertEqual(kept["checked_at"], good["checked_at"])
        self.assertTrue(A.by_id({"x.com": kept})["x.com"]["reachable"])
        self.assertEqual(kept["attempted_at"], good["attempted_at"])  # the card itself was not tried again
        self.assertIsNone(
            SC.due(
                dict(kept, inputs=SC.fingerprint({})),
                {},
                SC.calendar.timegm(time.strptime(kept["scanned_at"], "%Y-%m-%dT%H:%M:%SZ")),
            )
        )
        # a failed attempt at the exact card address between the two scans still counts
        miss = {"target": "https://x.com/.well-known/agent.json", "status": 0, "attempted_at": "2026-12-18T11:00:00Z"}
        self.assertFalse(A.by_id({"x.com": kept, "u": miss})["x.com"]["reachable"])
        with mock.patch.object(SC, "timed", return_value=(404, b"")):
            s = SC.card_signals("x.com", {})  # both paths requested and missing: the kept card counts a miss
        kept = SC.merge(good, s)
        self.assertFalse(kept["reachable"])
        self.assertEqual(kept["misses"], 1)

    def test_well_known_paths_in_several_spellings_keep_the_profile(self):
        recs = {
            u: {"url": u, "card": {"u": u}, "checked_at": "1"}
            for u in (
                "https://x.com/.well-known/agent-card.json",
                "https://x.com/.well-known/%61gent-card.json",
                "https://x.com/.well-known/agent.json",
            )
        }
        self.assertIn("x.com", A.by_id(recs))

    def test_an_address_inside_text_is_hidden_whole(self):
        self.assertNotIn("demo", R.hide_all("see https://example.com/o'neil?token=demo now"))


class Queue(unittest.TestCase):
    def test_queued_cards_are_scan_targets_and_reported(self):
        import agent_scan, agent_queue

        h = agent_scan.hosts_from([], "", ["https://X.com:443/a.json", "https://x.com/about", "not a url"])
        self.assertIn("https://x.com/a.json", h)
        self.assertEqual(h["https://x.com/a.json"]["sources"], ["submitted"])
        sig = {
            "https://x.com/a.json": {"attempted_at": "2026-12-18T00:00:00Z", "card": {"name": "x"}},
            "https://y.com/b.json": {"attempted_at": "2026-12-18T00:00:00Z"},
        }
        self.assertEqual(
            agent_queue.results(sig, ["https://x.com/a.json", "https://y.com/b.json", "https://z.com/c.json"]),
            [{"url": "https://x.com/a.json", "status": "done"}, {"url": "https://y.com/b.json", "status": "failed"}],
        )
        # a reading older than the queue (a cached failure) is not this scan's answer: the address stays queued
        self.assertEqual(agent_queue.results(sig, ["https://y.com/b.json"], "2026-12-19T00:00:00Z"), [])
        kept = {
            "https://x.com/a.json": {"attempted_at": "2026-12-19T01:00:00Z", "card": {"name": "x"}, "reachable": False}
        }
        self.assertEqual(
            agent_queue.results(kept, ["https://x.com/a.json"], "2026-12-19T00:00:00Z"),
            [{"url": "https://x.com/a.json", "status": "retry"}],
        )  # an old card kept: tried again later

    def test_the_cache_is_kept_sealed(self):
        import tempfile, cache_crypt

        d = self.enterContext(tempfile.TemporaryDirectory())
        p, q, r = (os.path.join(d, n) for n in ("a.json", "a.sealed", "b.json"))
        open(p, "w").write('{"x": "https://example.com/a2a/token-123"}')
        os.environ["CLOUDFLARE_API_TOKEN"] = "one"
        try:
            cache_crypt.main(["", "seal", p, q])
            self.assertNotIn(b"token-123", open(q, "rb").read())
            cache_crypt.main(["", "open", q, r])
            self.assertEqual(open(r).read(), open(p).read())
            os.remove(r)
            os.environ["CLOUDFLARE_API_TOKEN"] = "another"
            cache_crypt.main(["", "open", q, r])  # another key: no readings, a full scan
            self.assertFalse(os.path.exists(r))
        finally:
            del os.environ["CLOUDFLARE_API_TOKEN"]
