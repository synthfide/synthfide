import unittest
from test_agents import AH, B, CARD, REG, signals, v1_card


class WebsiteStatement(unittest.TestCase):
    def test_only_exact_card_and_history_keeps_previous_owner(self):
        def scan(number, url=CARD):
            entry = {"url": url, "identity": number, "signature": "a" * 86, "chat": "omit"}
            return signals(
                v1_card(), claims={"https://agent.example.com/.well-known/synthfide.json": {"agents": [entry]}}
            )

        a, b = ["did:key:z6Mk" + k * 44 for k in ("a", "b")]
        profile = B.profile(scan(a), {}, REG)
        claim = profile["identity"]["website_statement"]
        self.assertEqual(set(claim), {"id", "fingerprint"})
        self.assertEqual(claim["id"], a)
        self.assertEqual(len(claim["fingerprint"]), 64)
        self.assertNotIn("signature", claim)
        self.assertNotIn("verified_link", profile["identity"])
        self.assertNotIn("website_statement", B.profile(scan(a, CARD + "other"), {}, REG)["identity"])
        self.assertNotIn("website_statement", B.profile(scan("bad"), {}, REG)["identity"])
        before = AH.snapshot({"a": scan(a)}, REG)
        for after, expected in [(scan(b), b), (signals(v1_card()), None)]:
            changes = AH.diff(before, AH.snapshot({"a": after}, REG), "2026-12-20")
            change = next(e for e in changes if e["type"] == "website_statement_changed")
            self.assertEqual(
                (change["date"], change["from"]["id"], change["to"].get("id")), ("2026-12-20", a, expected)
            )

    def test_scan_syncs_changes_and_withdrawals_separately_from_queries(self):
        from unittest.mock import patch
        import agent_queue as queue

        def scan(name):
            entry = {"identity": "did:key:z6Mk" + "a" * 44, "url": CARD, "owner": name}
            return signals(
                v1_card(), claims={"https://agent.example.com/.well-known/synthfide.json": {"agents": [entry]}}
            )

        with patch.object(queue, "call", return_value={"cards": [CARD]}) as send:
            for sig in [scan("one"), scan("two"), signals(v1_card())]:
                queue.sync_sites("key", {"a": sig})
            observations = [c.args[1] for c in send.call_args_list if c.args[1]["action"] == "observe"]
            self.assertEqual(len(observations), 3)
            self.assertNotEqual(observations[0]["claim"], observations[1]["claim"])
            self.assertIsNone(observations[2]["claim"])

    def test_switching_card_paths_ends_the_previous_period(self):
        from unittest.mock import patch
        import agent_queue as queue

        other = CARD.replace("agent-card.json", "agent.json")
        with patch.object(queue, "call", return_value={"cards": [CARD]}) as send:
            queue.sync_sites("key", {"a": signals(v1_card(), url=other)})
            self.assertEqual(
                send.call_args_list[-1].args[1],
                {"action": "observe", "card": CARD, "at": "2026-12-17T00:00:00Z", "claim": None},
            )

    def test_outage_still_runs_daily_site_check_without_refreshing_cached_card(self):
        from unittest.mock import patch
        import agent_queue as queue

        cached = signals(v1_card(), reachable=False)
        with patch.object(queue, "call", return_value={"cards": [CARD]}) as send:
            queue.sync_sites("key", {"a": cached})
            send.assert_called_once_with("key", {"action": "sites"})
