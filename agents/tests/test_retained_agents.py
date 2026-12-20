"""Offline checks of a profile build without the private prefix."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_agents import AH, B, CARD, signals, other, gone, v1_card
import agent_pending as P
import retention as R


class RetainedAgents(unittest.TestCase):
    def test_delivery_includes_agent_pending(self):
        root = HERE.parents[1]
        path = "agents/agent_pending.py"
        self.assertTrue((root / path).is_file())
        if (root / ".git").exists():
            staged = subprocess.check_output(["git", "show", f":{path}"], cwd=root, encoding="utf-8")
            self.assertEqual(staged, (root / path).read_text(encoding="utf-8"))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.public = self.root / "ledger"
        self.folder = self.public / "agents/history"
        self.scan = self.root / "agents.json"
        self.stale = {"h": signals(v1_card(), attempted_at="2026-12-01T01:00:00Z"), "o": other()}
        self.scan.write_text(json.dumps(self.stale))

    def test_retired_removal_blocks_old_cache_in_snapshot_and_site(self):
        claimed = {"https://example.com/.well-known/synthfide.json": {"agents": [CARD]}}
        AH.update(self.folder, dict(self.stale, h=dict(self.stale["h"], claims=claimed)), "2026-12-01")
        AH.update(self.folder, {"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}, "2026-12-02")
        AH.update(self.folder, {"o": other()}, "2026-12-06")
        R.trim(self.folder, "2026-12-04", "a" * 40)
        self.assertNotIn("card_removed", (self.folder / "events.jsonl").read_text())
        self.assertNotIn("Example Agent", (self.folder / "removed.json").read_text())
        dest = self.root / "profiles"
        with patch.object(R, "connect", side_effect=OSError) as connect:
            R.view(self.public, dest, ["agents/history"], "unavailable")
        connect.assert_called_once()
        work = dest / "agents/history"
        self.assertTrue((work / ".public-only").exists())
        self.assertTrue(AH.removed_ids(work)["agent.example.com"]["acknowledged"])
        self.assertEqual(AH.removals(work), {"agent.example.com": "2026-12-02T01:00:00Z"})
        AH.update(work, self.stale, "2026-12-07")
        snap = AH.H._read_gz(work / "snapshots/2026-12-07.json.gz")
        self.assertNotIn("agent.example.com", snap["servers"])
        self.assertNotIn("agent.example.com", AH.H._read_gz(work / "latest.json.gz"))
        self.assertNotIn("first_seen", (work / "events.jsonl").read_text())
        profiles = B.main(self.scan, self.root / "site", history_dir=work)
        self.assertEqual([p["id"] for p in profiles], ["o.example.org"])
        site = self.root / "site/agents"
        self.assertFalse((site / "a/agent.example.com/index.html").exists())
        self.assertFalse((site / "api/agent.example.com.json").exists())
        self.assertNotIn("agent.example.com", (site / "api/index.json").read_text(encoding="utf-8"))
        self.assertNotIn("Example Agent", (site / "index.html").read_text(encoding="utf-8"))
        fresh = signals(v1_card(), attempted_at="2026-12-08T01:00:00Z")
        AH.update(work, {"o": other(), "h": fresh}, "2026-12-08")
        self.assertEqual(AH.removals(work), {})
        events = [json.loads(line) for line in (work / "events.jsonl").read_bytes().splitlines()]
        self.assertEqual([e["type"] for e in events if e["agent"] == "agent.example.com"], ["reappeared"])
        returned = AH.H._read_gz(work / "snapshots/2026-12-08.json.gz")["servers"]["agent.example.com"]
        self.assertFalse(returned["domain_claim"])
        self.assertTrue(returned["acknowledged"])
        self.scan.write_text(json.dumps({"h": fresh, "o": other()}))
        B.main(self.scan, self.root / "site", history_dir=work)
        self.assertTrue((site / "a/agent.example.com/index.html").is_file())
        self.assertTrue(json.loads((site / "api/agent.example.com.json").read_bytes())["acknowledged"])

    def test_pending_cli_with_no_queue_and_missed_usage_days(self):
        script = HERE.parent / "agent_pending.py"
        queue = self.public / "agents/waiting.json"
        subprocess.run([sys.executable, script, "replay", queue, "2026-12-07", self.folder, self.root / "psl"], check=True)
        self.assertFalse(queue.exists())
        self.assertFalse(self.folder.exists())
        usage = self.public / "outcomes"
        usage.joinpath("history").mkdir(parents=True)
        (usage / "history/manifest.jsonl").write_text('{"date":"2026-12-04"}\n')
        subprocess.run([sys.executable, script, "defer", usage / "waiting.json", "2026-12-07"],
                       env=dict(os.environ, GITHUB_STEP_SUMMARY=str(self.root / "summary")), check=True)
        self.assertEqual(P.waiting(usage / "waiting.json"), {"2026-12-05": {}, "2026-12-06": {}})

    def test_changed_attachment_stays_pending_before_decryption(self):
        queue = self.public / "agents/waiting.json"
        sealed = self.root / "agents.json.sealed"
        sealed.write_bytes(b"original")
        with patch.dict(os.environ, GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="2",
                        GITHUB_STEP_SUMMARY=str(self.root / "summary")):
            P.defer(queue, "2026-12-01", sealed)
        pending = queue.read_bytes()

        def download(args, check):
            self.assertEqual(args[3:6], ["42", "-n", "agent-pending-2"])
            Path(args[-1], sealed.name).write_bytes(b"changed")

        with patch.object(P.subprocess, "run", side_effect=download), patch.object(P.cache_crypt, "main") as decrypt:
            with self.assertRaisesRegex(SystemExit, "扫描文件不符"):
                P.replay(queue, self.folder, "2026-12-02", self.root / "psl")
            decrypt.assert_not_called()
        self.assertEqual(queue.read_bytes(), pending)
        self.assertFalse((self.folder / "manifest.jsonl").exists())

    def test_private_delegations_are_unknown_in_both_languages(self):
        folder = self.public / "delegations/history"
        (folder / "snapshots").mkdir(parents=True)
        card = self.stale["h"]["url"]
        AH.H.commit(folder, "2026-12-01", "delegation-1", {"example.org": {"agents": {card: {}}}}, [], None)
        self.assertIn(card, B.listed_by(folder))
        R.trim(folder, "2026-12-05", "b" * 40)
        self.assertEqual(AH.H.verify(folder), [])
        self.assertIsNone(B.listed_by(folder))
        site = self.root / "site"
        B.main(self.scan, site, delegations_dir=folder)
        page = (site / "agents/a/agent.example.com/index.html").read_text(encoding="utf-8")
        self.assertIn("谁派它来的暂时无法核实", page)
        self.assertIn("who sent it cannot be checked right now", page)
        self.assertNotIn("目前还没有发现哪个网站公开列出它", page)

    def test_missing_baseline_queues_and_replays_original_scans_in_order(self):
        AH.update(self.folder, self.stale, "2026-12-01")
        work = self.root / "recovered"
        shutil.copytree(self.folder, work)
        R.trim(self.folder, "2026-12-06", "b" * 40)
        path = self.public / "agents/waiting.json"
        with self.assertRaisesRegex(SystemExit, "尚未完成"):
            AH.update(self.folder, self.stale, "2026-12-06")
        scans = {}
        def download(args, check):
            Path(args[-1], "agents.json.sealed").write_bytes(scans[args[3]])
        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="offline", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_STEP_SUMMARY=str(self.root / "summary")):
            for n in ("07", "06"):
                day = "2026-12-" + n
                os.environ["GITHUB_RUN_ID"] = n
                self.scan.write_text(json.dumps({"o": other(), "h": signals(v1_card(name=n), attempted_at=day + "T01:00:00Z")}))
                sealed = self.root / "sealed"
                P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
                scans[str(int(n))] = sealed.read_bytes()
                P.defer(path, day, sealed)
            self.assertNotIn("agent.example.com", path.read_text())
            with patch.object(P.subprocess, "run", side_effect=download):
                P.replay(path, work, "2026-12-08", self.root / "no-psl")
        for n in ("06", "07"):
            snap = AH.H._read_gz(work / f"snapshots/2026-12-{n}.json.gz")
            self.assertEqual(snap["servers"]["agent.example.com"]["name"], n)
        self.assertEqual(AH.H.verify(work), [])
        self.assertIn("2026-12-06", (self.root / "summary").read_text(encoding="utf-8"))

    def test_missing_scan_stays_pending_and_prevents_a_later_append(self):
        path = self.public / "agents/waiting.json"
        with patch.dict(os.environ, GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_STEP_SUMMARY=str(self.root / "summary")):
            P.defer(path, "2026-12-06", self.root / "missing")
        with self.assertRaisesRegex(SystemExit, "2026-12-06"):
            P.replay(path, self.folder, "2026-12-07", self.root / "no-psl")
        self.assertIn("2026-12-06", P.waiting(path))
        self.assertFalse((self.folder / "manifest.jsonl").exists())
