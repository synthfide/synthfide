"""The daily sync turns the live claim service's ledger into what the site shows."""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import claim_sync as Y  # noqa: E402
import claims as C  # noqa: E402

NOW = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
EXP = {
    "claims": [
        {
            "name": "io.github.a/x",
            "status": "active",
            "kind": "github",
            "owner_key": "github:1",
            "method": "github_login",
            "evidence": "https://github.com/a/x",
            "first_verified": NOW,
            "last_verified": NOW,
        },
        {
            "name": "com.ex/y",
            "status": "active",
            "kind": "domain",
            "owner_key": "domain:ex.com",
            "method": "dns",
            "evidence": "dns:TXT _synthfide.ex.com",
            "first_verified": NOW,
            "last_verified": NOW,
        },
        {
            "name": "io.github.b/z",
            "status": "ended",
            "kind": "github",
            "owner_key": "github:2",
            "method": "file",
            "evidence": "",
            "first_verified": NOW,
            "last_verified": NOW,
        },
    ],
    "places": [
        {
            "early_no": 1,
            "name": "io.github.a/x",
            "owner_key": "github:1",
            "repo_key": "repo:1",
            "awarded_at": NOW,
            "method": "github_login",
            "label": "a",
            "lost_at": None,
        },
        {
            "early_no": 2,
            "name": "io.github.b/z",
            "owner_key": "github:2",
            "repo_key": "repo:2",
            "awarded_at": NOW,
            "method": "file",
            "label": "b",
            "lost_at": NOW,
        },
    ],
}


class Sync(unittest.TestCase):
    def test_places_and_claims_come_from_the_service(self):
        L = Y.to_ledger(EXP)
        e = C.early_status(L)
        self.assertEqual(
            (e["awarded_total"], e["active_total"], e["remaining"]), (2, 1, 498)
        )  # a lost place stays counted
        self.assertEqual(e["servers"], [{"no": 1, "name": "io.github.a/x", "owner": "a"}])
        self.assertTrue(C.shown(L["com.ex/y"]))
        self.assertFalse(C.shown(L["io.github.b/z"]))

    def test_a_place_of_an_earlier_owner_is_counted_but_not_shown(self):
        exp = json.loads(json.dumps(EXP))
        exp["claims"][0]["owner_key"] = "github:9"  # io.github.a/x changed hands after its place was given
        L = Y.to_ledger(exp)
        self.assertFalse(L["io.github.a/x"].get("early"))
        self.assertEqual(C.early_status(L)["awarded_total"], 2)

    def test_scan_claims_are_sent_once_and_live_claims_rechecked_only_on_the_daily_run(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        led = {
            "io.github.c/new": {
                "active": True,
                "kind": "github",
                "owner": "github:3",
                "evidence": "e",
                "first_verified": NOW,
                "last_verified": NOW,
            },
            "io.github.a/x": {
                "active": True,
                "kind": "github",
                "owner": "github:1",
                "evidence": "e",
                "first_verified": NOW,
                "last_verified": NOW,
            },
        }
        json.dump(led, open(os.path.join(d, "c.json"), "w"))
        calls = []

        def fake(key, body, tries=3):
            calls.append((body["action"], body.get("name")))
            return EXP if body["action"] == "export" else {"claim_status": "verified", "result": "ok"}

        with (
            mock.patch.object(Y, "call", fake),
            mock.patch.object(Y, "PACE_S", 0),
            mock.patch.dict(os.environ, {"CLAIM_KEY": "k", "MCP_OFFICIAL": "1"}),
        ):
            Y.main(os.path.join(d, "c.json"), os.path.join(d, "o.json"))
        self.assertEqual(
            calls,
            [
                ("export", None),
                ("verify", "io.github.c/new"),
                ("recheck", "com.ex/y"),
                ("recheck", "io.github.a/x"),
                ("export", None),
            ],
        )
        calls.clear()
        with mock.patch.object(Y, "call", fake), mock.patch.dict(os.environ, {"CLAIM_KEY": "k", "MCP_OFFICIAL": "0"}):
            Y.main(os.path.join(d, "c.json"), os.path.join(d, "o.json"))
        self.assertEqual(calls, [("export", None)])  # a push or quick run only reads

    def test_without_the_service_the_site_still_builds_without_places(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        json.dump(
            {
                "io.github.a/x": {
                    "active": True,
                    "early": True,
                    "early_awarded": True,
                    "early_owner": "github:1",
                    "first_verified": NOW,
                    "last_verified": NOW,
                }
            },
            open(os.path.join(d, "c.json"), "w"),
        )

        def down(key, body, tries=3):
            raise RuntimeError("down")

        with mock.patch.object(Y, "call", down), mock.patch.dict(os.environ, {"CLAIM_KEY": "k"}):
            Y.main(os.path.join(d, "c.json"), os.path.join(d, "o.json"))
        out = json.load(open(os.path.join(d, "o.json")))
        self.assertTrue(out["io.github.a/x"]["active"])
        self.assertEqual(C.early_status(out)["awarded_total"], 0)
        # with a copy from an earlier day, that copy is shown
        json.dump(Y.to_ledger(EXP), open(os.path.join(d, "last.json"), "w"))
        with mock.patch.object(Y, "call", down), mock.patch.dict(os.environ, {"CLAIM_KEY": "k"}):
            Y.main(os.path.join(d, "c.json"), os.path.join(d, "o.json"), os.path.join(d, "last.json"))
        self.assertEqual(C.early_status(json.load(open(os.path.join(d, "o.json"))))["awarded_total"], 2)


class EarlyPageLive(unittest.TestCase):
    def test_live_count_only_while_places_remain(self):
        import build

        e = {"limit": 500, "remaining": 10, "full": False, "awarded_total": 490, "servers": []}
        self.assertIn("data-live-early>", build.early_page(e, "/"))
        full = dict(e, remaining=0, full=True, awarded_total=500)
        self.assertNotIn("data-live-early>", build.early_page(full, "/"))  # full: no live read at all


if __name__ == "__main__":
    unittest.main()
