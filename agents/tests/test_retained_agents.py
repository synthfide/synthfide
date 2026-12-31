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
        subprocess.run(
            [sys.executable, script, "replay", queue, "2026-12-07", self.folder, self.root / "psl"], check=True
        )
        self.assertFalse(queue.exists())
        self.assertFalse(self.folder.exists())
        subprocess.run(
            [sys.executable, script, "record", queue, "2026-12-01", self.folder, self.scan, "--psl", self.root / "psl"],
            check=True,
        )
        self.assertEqual(AH.H.verify(self.folder), [])
        self.assertFalse(queue.exists())
        usage = self.public / "outcomes"
        usage.joinpath("history").mkdir(parents=True)
        (usage / "history/manifest.jsonl").write_text('{"date":"2026-12-04"}\n')
        subprocess.run(
            [sys.executable, script, "defer", usage / "waiting.json", "2026-12-07"],
            env=dict(os.environ, GITHUB_STEP_SUMMARY=str(self.root / "summary")),
            check=True,
        )
        self.assertEqual(P.waiting(usage / "waiting.json"), {"2026-12-05": {}, "2026-12-06": {}})

    def test_producer_reference_survives_failed_transfer_and_replays_original(self):
        path = self.public / "agents/waiting.json"
        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="offline", GITHUB_RUN_ID="77", GITHUB_RUN_ATTEMPT="4"):
            sealed = self.root / "sealed"
            P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
            original = sealed.read_bytes()
            digest = P.hashlib.sha256(original).hexdigest()
            with self.assertRaises(ValueError):
                P.defer(path, "2026-12-01", source=("42", "2", ""))
            self.assertFalse(path.exists())
            P.defer(path, "2026-12-01", source=("42", "2", digest))
            pending = path.read_bytes()
            with patch.object(P.subprocess, "run", side_effect=OSError), self.assertRaises(OSError):
                P.replay(path, self.folder, "2026-12-02", self.root / "psl")
            self.assertEqual(pending, path.read_bytes())
            P.defer(path, "2026-12-01", source=("77", "4", "c" * 64))
            first = P.waiting(path)["2026-12-01"]
            self.assertEqual(first.pop("alternatives"), [dict(P.reference(77, 4, "c" * 64), checked=True)])
            self.assertEqual(first, json.loads(pending)["2026-12-01"])

            def fetch(args, check):
                self.assertEqual(args[3:6], ["42", "-n", "agent-pending-2"])
                Path(args[-1], "agents.json.sealed").write_bytes(original)

            with patch.object(P.subprocess, "run", side_effect=fetch):
                restored = self.root / "settle/agents.json.sealed"
                P.recover(path, "2026-12-01", restored)
                self.assertEqual(restored.read_bytes(), original)
                P.replay(path, self.folder, "2026-12-02", self.root / "psl")
            self.assertEqual(AH.H.verify(self.folder), [])
            self.assertTrue((self.folder / "snapshots/2026-12-01.json.gz").is_file())

    def test_changed_attachment_stays_pending_before_decryption(self):
        queue = self.public / "agents/waiting.json"
        sealed = self.root / "agents.json.sealed"
        sealed.write_bytes(b"original")
        with patch.dict(
            os.environ, GITHUB_RUN_ID="42", GITHUB_RUN_ATTEMPT="2", GITHUB_STEP_SUMMARY=str(self.root / "summary")
        ):
            P.defer(queue, "2026-12-01", source=("42", "2", P.hashlib.sha256(sealed.read_bytes()).hexdigest()))
        pending = queue.read_bytes()

        def download(args, check):
            self.assertEqual(args[3:6], ["42", "-n", "agent-pending-2"])
            Path(args[-1], sealed.name).write_bytes(b"changed")

        with patch.object(P.subprocess, "run", side_effect=download), patch.object(P.cache_crypt, "main") as decrypt:
            with self.assertRaisesRegex(SystemExit, "扫描文件不符"):
                P.replay(queue, self.folder, "2026-12-02", self.root / "psl")
            with self.assertRaisesRegex(SystemExit, "扫描文件不符"):
                P.replay(queue, self.folder, "2026-12-01", self.root / "psl", self.scan)
            decrypt.assert_not_called()
        self.assertEqual(queue.read_bytes(), pending)
        self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())
        self.assertFalse((self.folder / "manifest.jsonl").exists())

    def test_empty_scan_then_valid_scan_replays_next_day_even_with_legacy_reference(self):
        day = "2026-12-01"
        queue = self.public / "agents/waiting.json"
        sealed = self.root / "agents.json.sealed"
        with patch.dict(
            os.environ,
            CLOUDFLARE_API_TOKEN="offline",
            GITHUB_RUN_ID="11",
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_STEP_SUMMARY=str(self.root / "summary"),
        ):
            self.scan.write_text(json.dumps({"x": {"attempted_at": day + "T11:00:00Z"}}))
            P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
            empty = sealed.read_bytes()
            with self.assertRaisesRegex(AH.InvalidScan, "no usable"):
                P.defer(queue, day, sealed)
            self.assertFalse(queue.exists())
            evidence = queue.with_name("invalid-scans.jsonl")
            old = P.reference(11, 1, P.hashlib.sha256(empty).hexdigest())
            self.assertEqual(json.loads(evidence.read_bytes()), dict(old, date=day))
            queue.write_text(json.dumps({day: old}))
            os.environ["GITHUB_RUN_ID"] = "12"
            self.scan.write_text(json.dumps(self.stale))
            P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
            good = sealed.read_bytes()
            for cause in (OSError("transfer"), subprocess.CalledProcessError(1, "gh")):
                with patch.object(P.subprocess, "run", side_effect=cause), self.assertRaises(type(cause)):
                    P.defer(queue, day, sealed)
                self.assertEqual(P.waiting(queue)[day], old)

            def fetch(args, check):
                Path(args[-1], sealed.name).write_bytes({"11": empty, "12": good}[args[3]])

            with patch.object(P.subprocess, "run", side_effect=fetch):
                P.defer(queue, day, sealed)
                self.assertEqual(P.waiting(queue)[day]["run"], 12)
                P.replay(queue, self.folder, "2026-12-02", self.root / "psl")
            self.assertEqual(AH.H.verify(self.folder), [])
            self.assertIn("agent.example.com", AH.H._read_gz(self.folder / "latest.json.gz"))
            self.assertIn(old["sha256"], evidence.read_text())

    def removed_scans(self):
        AH.update(self.folder, self.stale, "2026-12-01")
        AH.update(self.folder, {"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}, "2026-12-02")
        day = "2026-12-03"
        stale = {"h": dict(self.stale["h"], reachable=False, attempted_at=day + "T08:00:00Z")}
        fresh = {"h": signals(v1_card(name="Returned"), attempted_at=day + "T09:00:00Z")}
        files, refs = self.saved_scans({"11": stale, "12": fresh})
        return self.folder.parent / "waiting.json", day, files, refs

    def saved_scans(self, scans):
        self.enterContext(
            patch.dict(
                os.environ,
                CLOUDFLARE_API_TOKEN="offline",
                GITHUB_RUN_ATTEMPT="1",
                GITHUB_STEP_SUMMARY=str(self.root / "summary"),
            )
        )
        files = {}
        for run, data in scans.items():
            self.scan.write_text(json.dumps(data))
            files[run] = self.root / (run + ".sealed")
            P.cache_crypt.main(["cache", "seal", str(self.scan), str(files[run])])

        def fetch(args, check):
            Path(args[-1], "agents.json.sealed").write_bytes(files[args[3]].read_bytes())

        self.enterContext(patch.object(P.subprocess, "run", side_effect=fetch))
        refs = {run: (run, 1, P.hashlib.sha256(file.read_bytes()).hexdigest()) for run, file in files.items()}
        return files, refs

    def check_first_original(self, local):
        day = "2026-12-03"
        AH.update(self.folder, self.stale, "2026-12-01")
        AH.update(self.folder, {"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}, "2026-12-02")
        queue = self.folder.parent / "waiting.json"
        first = {"h": signals(v1_card(name="First"), attempted_at=day + "T09:00:00Z")}
        second = {"h": signals(v1_card(name="Second"), attempted_at=day + "T10:00:00Z")}
        _, refs = self.saved_scans({"11": first, "12": second})
        for ref in refs.values():
            P.defer(queue, day, source=ref)
        self.scan.write_text(json.dumps({"h": local}))
        P.replay(queue, self.folder, day, self.root / "psl", self.scan)
        self.assertEqual(json.loads(self.scan.read_bytes()), first)
        self.assertEqual(AH.H._read_gz(self.folder / "latest.json.gz")["agent.example.com"]["name"], "First")
        self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())
        self.assertEqual(AH.H.verify(self.folder), [])

    def test_removed_local_card_does_not_disqualify_first_original(self):
        self.check_first_original(dict(self.stale["h"], reachable=False, attempted_at="2026-12-03T08:00:00Z"))

    def test_different_valid_local_card_does_not_replace_first_original(self):
        self.check_first_original(signals(v1_card(name="Local"), attempted_at="2026-12-03T08:00:00Z"))

    def test_mass_removal_tries_next_original_without_saving_rejected_claim(self):
        day = "2026-12-02"
        queue = self.folder.parent / "waiting.json"
        previous = {
            host: signals(
                v1_card(),
                id=host,
                host=host,
                url=f"https://{host}/.well-known/agent-card.json",
                attempted_at="2026-12-01T01:00:00Z",
            )
            for host in (f"a{i}.example.com" for i in range(6))
        }
        AH.update(self.folder, previous, "2026-12-01")
        rejected = {host: gone(s["url"], at=day + "T08:00:00Z", target=host) for host, s in previous.items()}
        claim = {"https://agent.example.com/.well-known/synthfide.json": {"agents": [CARD]}}
        rejected["h"] = signals(v1_card(), attempted_at=day + "T08:00:00Z", claims=claim)
        accepted = {host: dict(s, attempted_at=day + "T09:00:00Z") for host, s in previous.items()}
        _, refs = self.saved_scans({"11": rejected, "12": accepted})
        for ref in refs.values():
            P.defer(queue, day, source=ref)
        self.scan.write_text(json.dumps(rejected))
        P.replay(queue, self.folder, day, self.root / "psl", self.scan)
        self.assertEqual(
            json.loads(queue.with_name("invalid-scans.jsonl").read_bytes()),
            dict(P.reference(*refs["11"]), date=day, checked=True),
        )
        self.assertEqual(json.loads(self.scan.read_bytes()), accepted)
        self.assertEqual(set(AH.H._read_gz(self.folder / f"snapshots/{day}.json.gz")["servers"]), set(previous))
        self.assertEqual(AH.acknowledged_ids(self.folder), set())
        self.assertEqual(AH.H.verify(self.folder), [])

    def test_removed_cache_then_fresh_card_replays_next_day(self):
        queue, day, files, refs = self.removed_scans()
        P.read_scan(files["11"], day)
        P.defer(queue, day, source=refs["11"])
        P.defer(queue, day, source=refs["12"])
        P.replay(queue, self.folder, "2026-12-04", self.root / "psl")
        self.assertEqual(AH.H.verify(self.folder), [])
        snap = AH.H._read_gz(self.folder / "snapshots/2026-12-03.json.gz")
        self.assertEqual(snap["servers"]["agent.example.com"]["name"], "Returned")
        self.assertEqual(AH.removals(self.folder), {})
        evidence = json.loads(queue.with_name("invalid-scans.jsonl").read_bytes())
        self.assertEqual(evidence, dict(P.reference(*refs["11"]), date=day, checked=True))

    def test_same_day_retry_uses_first_eligible_scan_for_history_and_profiles(self):
        queue, day, files, refs = self.removed_scans()
        for run in ("11", "12", "12"):
            os.environ["GITHUB_RUN_ID"] = run
            P.defer(queue, day, files[run])
        P.defer(queue, day, source=(13, 1, "d" * 64))
        self.assertEqual([r["run"] for r in P.waiting(queue)[day]["alternatives"]], [12, 13])
        self.scan.write_text(json.dumps(P.read_scan(files["11"], day)))
        P.replay(queue, self.folder, day, self.root / "psl", self.scan)
        self.assertEqual(json.loads(self.scan.read_bytes()), P.read_scan(files["12"], day))
        self.assertEqual(AH.H._read_gz(self.folder / "latest.json.gz")["agent.example.com"]["name"], "Returned")
        self.assertEqual(AH.H.verify(self.folder), [])

    def test_pending_removal_applies_before_choosing_the_next_days_scan(self):
        queue, day, files, refs = self.removed_scans()
        work = self.root / "history"
        AH.update(work, self.stale, "2026-12-01")
        files["10"] = self.root / "10.sealed"
        self.scan.write_text(json.dumps({"o": other(), "h": gone(at="2026-12-02T01:00:00Z")}))
        P.cache_crypt.main(["cache", "seal", str(self.scan), str(files["10"])])
        P.defer(queue, "2026-12-02", source=(10, 1, P.hashlib.sha256(files["10"].read_bytes()).hexdigest()))
        P.defer(queue, day, source=refs["11"])
        P.defer(queue, day, source=refs["12"])
        P.replay(queue, work, "2026-12-04", self.root / "psl")
        self.assertEqual(AH.H.verify(work), [])
        events = [json.loads(line)["type"] for line in (work / "events.jsonl").read_bytes().splitlines()]
        self.assertEqual(events[-3:], ["card_removed", "reappeared", "name_changed"])

    def test_first_valid_scan_wins_and_transfer_failure_never_chooses_a_later_scan(self):
        queue, day, files, refs = self.removed_scans()
        P.defer(queue, day, source=refs["12"])
        P.defer(queue, day, source=refs["11"])
        with patch.object(P, "fetch_original", side_effect=OSError("offline")) as fetch, self.assertRaises(OSError):
            P.replay(queue, self.folder, "2026-12-04", self.root / "psl")
        fetch.assert_called_once()
        P.replay(queue, self.folder, "2026-12-04", self.root / "psl")
        self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())
        self.assertEqual(AH.H._read_gz(self.folder / "latest.json.gz")["agent.example.com"]["name"], "Returned")

    def test_checked_removed_card_does_not_block_a_later_day(self):
        queue, day, files, refs = self.removed_scans()
        queue.write_text(json.dumps({day: dict(P.reference(*refs["11"]), checked=True)}))
        self.scan.write_text(json.dumps({"h": signals(v1_card(), attempted_at="2026-12-04T09:00:00Z")}))
        files["13"] = self.root / "13.sealed"
        P.cache_crypt.main(["cache", "seal", str(self.scan), str(files["13"])])
        P.defer(queue, "2026-12-04", source=(13, 1, P.hashlib.sha256(files["13"].read_bytes()).hexdigest()))
        P.replay(queue, self.folder, "2026-12-05", self.root / "psl")
        self.assertFalse((self.folder / "snapshots/2026-12-03.json.gz").exists())
        self.assertTrue((self.folder / "snapshots/2026-12-04.json.gz").is_file())
        self.assertEqual(AH.H.verify(self.folder), [])

    def test_history_damage_never_marks_a_checked_attachment_invalid(self):
        queue, day, files, refs = self.removed_scans()
        P.defer(queue, day, source=refs["11"])
        P.defer(queue, day, source=refs["12"])
        pending = queue.read_bytes()
        with (self.folder / "events.jsonl").open("ab") as stream:
            stream.write(b"{")
        with self.assertRaisesRegex(SystemExit, "history does not verify"):
            P.replay(queue, self.folder, "2026-12-04", self.root / "psl")
        self.assertEqual(queue.read_bytes(), pending)
        self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())

    def test_missing_history_stops_before_any_candidate_is_discarded(self):
        queue, day, files, refs = self.removed_scans()
        P.defer(queue, day, source=refs["11"])
        P.defer(queue, day, source=refs["12"])
        pending = queue.read_bytes()
        R.trim(self.folder, "2026-12-03", "b" * 40)
        with patch.object(P, "fetch_original") as fetch, self.assertRaisesRegex(SystemExit, "尚未完成"):
            P.replay(queue, self.folder, "2026-12-04", self.root / "psl")
        fetch.assert_not_called()
        self.assertEqual(queue.read_bytes(), pending)
        self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())

    def test_current_day_without_an_eligible_card_stays_incomplete(self):
        queue, day, files, refs = self.removed_scans()
        P.defer(queue, day, source=refs["11"])
        self.scan.write_text(json.dumps(P.read_scan(files["11"], day)))
        with self.assertRaises(AH.InvalidScan):
            P.replay(queue, self.folder, day, self.root / "psl", self.scan)
        self.assertFalse((self.folder / "snapshots" / (day + ".json.gz")).exists())
        self.assertEqual(P.waiting(queue)[day]["sha256"], refs["11"][2])
        self.assertEqual(AH.H.verify(self.folder), [])

    def test_legacy_valid_scan_wins_and_unreadable_scan_is_never_reclassified(self):
        queue = self.public / "agents/waiting.json"
        day = "2026-12-01"
        queue.parent.mkdir(parents=True)
        sealed = self.root / "sealed"
        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="offline"):
            P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
            original = P.reference(7, 1, P.hashlib.sha256(sealed.read_bytes()).hexdigest())
            queue.write_text(json.dumps({day: original}))

            def fetch(args, check):
                Path(args[-1], "agents.json.sealed").write_bytes(sealed.read_bytes())

            with patch.object(P.subprocess, "run", side_effect=fetch):
                with (
                    patch.dict(os.environ, CLOUDFLARE_API_TOKEN="changed"),
                    self.assertRaisesRegex(SystemExit, "无法解密"),
                ):
                    P.defer(queue, day, source=(8, 1, "f" * 64))
                self.assertEqual(P.waiting(queue)[day], original)
                P.defer(queue, day, source=(8, 1, "f" * 64))
                self.assertEqual(
                    P.waiting(queue)[day],
                    dict(original, checked=True, alternatives=[dict(P.reference(8, 1, "f" * 64), checked=True)]),
                )
                self.assertFalse(queue.with_name("invalid-scans.jsonl").exists())

    def test_legacy_empty_day_is_preserved_without_inventing_history_or_blocking_next_day(self):
        queue = self.public / "agents/waiting.json"
        queue.parent.mkdir(parents=True)
        with patch.dict(os.environ, CLOUDFLARE_API_TOKEN="offline"):
            scans, dates = {}, {}
            for number, data in [(1, {"x": {"checked_at": "2026-11-30T12:00:00Z"}}), (2, self.stale)]:
                sealed = self.root / "sealed"
                self.scan.write_text(json.dumps(data))
                P.cache_crypt.main(["cache", "seal", str(self.scan), str(sealed)])
                scans[str(number)] = sealed.read_bytes()
                dates["2026-11-30" if number == 1 else "2026-12-01"] = P.reference(
                    number, 1, P.hashlib.sha256(sealed.read_bytes()).hexdigest()
                )
            queue.write_text(json.dumps(dates))

            def fetch(args, check):
                Path(args[-1], "agents.json.sealed").write_bytes(scans[args[3]])

            with patch.object(P.subprocess, "run", side_effect=fetch):
                P.replay(queue, self.folder, "2026-12-02", self.root / "psl")
            self.assertEqual(AH.H.verify(self.folder), [])
            self.assertFalse((self.folder / "snapshots/2026-11-30.json.gz").exists())
            self.assertTrue((self.folder / "snapshots/2026-12-01.json.gz").is_file())
            evidence = json.loads(queue.with_name("invalid-scans.jsonl").read_bytes())
            self.assertEqual(evidence, dict(dates["2026-11-30"], date="2026-11-30"))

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

        with patch.dict(
            os.environ,
            CLOUDFLARE_API_TOKEN="offline",
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_STEP_SUMMARY=str(self.root / "summary"),
        ):
            for n in ("07", "06"):
                day = "2026-12-" + n
                os.environ["GITHUB_RUN_ID"] = n
                self.scan.write_text(
                    json.dumps({"o": other(), "h": signals(v1_card(name=n), attempted_at=day + "T01:00:00Z")})
                )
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
        with patch.dict(
            os.environ, GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1", GITHUB_STEP_SUMMARY=str(self.root / "summary")
        ):
            with self.assertRaises(FileNotFoundError):
                P.defer(path, "2026-12-06", self.root / "missing")
        self.assertFalse(path.exists())
        path.parent.mkdir(parents=True)
        path.write_text('{"2026-12-06":{"run":1,"attempt":1,"sha256":null}}')
        with self.assertRaisesRegex(SystemExit, "2026-12-06"):
            P.replay(path, self.folder, "2026-12-07", self.root / "no-psl")
        self.assertIn("2026-12-06", P.waiting(path))
        self.assertFalse((self.folder / "manifest.jsonl").exists())
