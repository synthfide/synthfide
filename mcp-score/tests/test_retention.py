"""Offline checks for daily originals. 每日原件的离线测试。"""

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from contextlib import nullcontext
from email.utils import formatdate
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build
import daily_archive as A
import history as H
import outcomes as O
import retention as R
import verify_daily as V

NAME = "io.github.alice/tool"
DAYS = [f"2026-12-{d:02}" for d in range(6, 15)]


def files(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


class Retention(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.public = self.tmp / "public"
        self.folder = self.public / "history"
        self.store = {}
        self.rev = "a" * 40
        key = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        self.enterContext(patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY=key))
        self.enterContext(patch.object(R, "connect", return_value=("remote", {})))
        self.save = self.enterContext(patch.object(R, "save", return_value="private"))
        self.enterContext(patch.object(V, "original", side_effect=self.read))
        self.calls = []

        def git(repo, *args, **kwargs):
            self.calls.append(args)
            if args[0] == "ls-tree":
                return args[-1] if args[-1] in self.store[args[1]] else ""
            if args[0] == "rev-parse":
                return "false" if args[-1].startswith("--") else self.rev
            return ""

        self.enterContext(patch.object(R, "git", side_effect=git))
        for name in R.HISTORIES:
            (self.public / name / "snapshots").mkdir(parents=True)
        for day in DAYS:
            self.add(day)
        (self.public / "early-snapshot.json").write_bytes(b"launch")
        (self.public / "claims.json").write_bytes(b"{}")
        R.changes(
            self.folder,
            {
                "date": DAYS[-1],
                "servers": {"old": {"last_seen": DAYS[0]}},
                "events": {NAME: [{"date": d, "field": "owner", "from": "a", "to": "b"} for d in reversed(DAYS)]},
            },
        )
        self.store[self.rev] = files(self.public)

    def read(self, repo, rev, path):
        self.assertEqual(repo, "private")
        return self.store[rev][path]

    def add(self, day):
        for name in R.HISTORIES:
            folder = self.public / name
            if name == "delegations/history" and day != DAYS[0]:
                continue
            cur = {NAME: {"score": 100, "rules": "1.1", "status": {}}}
            events = [{"date": day, "type": "first_seen", "server": NAME, "score": 100}]
            H.commit(folder, day, "1.1", cur, events, H.prepare(folder))
        rev = f"{len(self.store) + 1:040x}"
        self.store[rev] = files(self.public)
        A.append(self.public, rev)

    def move(self, cleanup=False):
        with tempfile.TemporaryDirectory() as tmp:
            R.migrate(self.public, Path(tmp), "key", cleanup)

    def test_verified_prefix_only_and_same_day_retry(self):
        old = files(self.public)
        self.move()
        self.save.assert_called_once()
        for name in R.HISTORIES:
            folder = self.public / name
            self.assertFalse(H.verify(folder))
            keep = DAYS[-3:] if name != "delegations/history" else []
            self.assertEqual(sorted(p.name[:-8] for p in (folder / "snapshots").iterdir()), keep)
            self.assertEqual([json.loads(l)["date"] for l in (folder / "events.jsonl").read_bytes().splitlines()], keep)
            self.assertEqual((folder / "latest.json.gz").exists(), bool(keep))
            self.assertEqual(H.prepare(folder)["date"], keep[-1] if keep else DAYS[0])
        changes = H._read_gz(self.folder / "changes.json.gz")
        self.assertNotIn("old", changes["servers"])
        self.assertEqual(len(changes["events"][NAME]), 3)
        A.append(self.public, self.rev)
        for path, data in old.items():
            if path.startswith("archive/") or "/" not in path or path.endswith("/manifest.jsonl"):
                self.assertEqual((self.public / path).read_bytes(), data)
        (self.folder / "snapshots" / (DAYS[-2] + ".json.gz")).unlink()
        with self.assertRaises(SystemExit):
            H.prepare(self.folder)
        with self.assertRaises(FileNotFoundError):
            V.verify(DAYS[0], self.public)

    def test_no_secret_push_failure_and_bad_readback_keep_every_byte(self):
        old = files(self.public)
        summary = self.tmp / "summary"
        with patch.dict(os.environ, LEDGER_PRIVATE_KEY="", GITHUB_STEP_SUMMARY=str(summary)):
            R.main(["move", str(self.public)])
        self.assertEqual(len(summary.read_text(encoding="utf-8").splitlines()), 1)
        self.save.assert_not_called()
        work = self.tmp / "read"
        R.view(self.public, work, R.HISTORIES, "")
        R.for_build(self.public, work)
        self.assertEqual(H.context(work / "history")[NAME]["streak"], 3)
        self.assertEqual(files(self.public), old)
        self.save.side_effect = subprocess.CalledProcessError(1, ["git", "push"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.move()
        self.save.side_effect = None
        self.assertEqual(files(self.public), old)
        for rev, path in [(f"{1:040x}", "history/" + n) for n in V.paths(DAYS[0])] + [
            (self.rev, "agents/history/events.jsonl"),
            (self.rev, "history/changes.json.gz"),
            (self.rev, "outcomes/history/snapshots/" + DAYS[0] + ".json.gz"),
        ]:
            self.store[rev][path] += b"x"
            with self.assertRaises(ValueError):
                self.move()
            self.store[rev][path] = self.store[rev][path][:-1]
            self.assertEqual(files(self.public), old)

    def test_late_backfill_and_gap_use_calendar_days(self):
        self.move()
        folder = self.public / "delegations/history"
        self.assertEqual(R.cuts(folder)[-1]["before"], DAYS[1])
        work = self.tmp / "late"
        R.restore(self.public, "private", "delegations/history", work)
        for day in DAYS[1:-1]:
            H.commit(work, day, "1.1", {}, [{"date": day}], H.prepare(work))
        old = files(folder)
        with self.assertRaisesRegex(ValueError, "pending"):
            R.project(work, folder)
        self.assertEqual(files(folder), old)
        revision = "d" * 40

        def readback(repo, tmp, remote, env, rev):
            self.assertEqual(files(folder), old)
            self.store[rev] = files(tmp / "segment")
            return "private"

        with patch.object(R, "git", return_value=revision), patch.object(R, "push_checked", side_effect=readback):
            with patch.object(V, "original", return_value=b"corrupt"), self.assertRaisesRegex(ValueError, "回读"):
                R.project(work, folder, DAYS[-1], "key")
            self.assertEqual(files(folder), old)
            R.project(work, folder, DAYS[-1], "key")
        self.assertEqual(sorted(p.name[:-8] for p in (folder / "snapshots").iterdir()), DAYS[-3:-1])
        self.assertEqual(
            [json.loads(l)["date"] for l in (folder / "events.jsonl").read_bytes().splitlines()], DAYS[-3:-1]
        )
        restored = self.tmp / "restored"
        R.restore(self.public, "private", "delegations/history", restored)
        self.assertEqual(files(restored), files(work))
        self.add("2026-12-22")
        self.rev = "b" * 40
        self.store[self.rev] = files(self.public)
        self.move()
        self.assertEqual([p.name for p in (self.folder / "snapshots").iterdir()], ["2026-12-22.json.gz"])
        self.assertIn("缺少日期", V.verify(DAYS[1], self.public))

    def test_usage_replays_each_complete_day_after_baseline_returns(self):
        folder = self.public / "outcomes/history"
        R.trim(folder, "2026-12-20", self.rev)
        now = datetime(2026, 12, 21, tzinfo=timezone.utc)
        with self.assertRaisesRegex(SystemExit, "尚未完成"):
            O.run(None, folder, now)
        work = self.tmp / "usage"
        R.restore(self.public, "private", "outcomes/history", work)
        with patch.object(O, "read", return_value=[]) as read, patch.object(O, "read_judged", return_value={}):
            O.run(None, work, now, io.StringIO())
            self.assertEqual([call.args[2] for call in read.call_args_list], [f"2026-12-{i}" for i in range(16, 22)])
        self.assertEqual(
            [r["date"] for r in H._manifest_lines((work / "manifest.jsonl").read_bytes())][len(DAYS) :],
            [f"2026-12-{i}" for i in range(15, 21)],
        )
        self.assertEqual(H.verify(work), [])

    def test_renamed_service_keeps_retired_events_on_second_restore(self):
        new = "com.new/tool"

        def entry(name):
            return {"server": {"name": name, "version": "1"}}

        sig = {n: {"github": {"repo_id": 11}} for n in (NAME, new)}
        doc = H.CH.advance({}, [entry(NAME)], sig, None, DAYS[-1])
        old = {"date": DAYS[0], "field": "owner", "from": "x", "to": "y"}
        doc["events"][NAME] = [old]
        R.changes(self.folder, doc)
        self.store[self.rev] = files(self.public)
        self.move()
        work = self.tmp / "rename"
        R.restore(self.public, "private", "history", work)
        H.update(work, [entry(new)], sig, "2026-12-15")
        expected = H._read_gz(work / "changes.json.gz")
        self.assertIn(old, expected["events"][new])
        R.project(work, self.folder)
        self.assertNotIn(old, H._read_gz(self.folder / "changes.json.gz")["events"][new])
        other = self.tmp / "other"
        R.restore(self.public, "private", "history", other)
        self.assertEqual(H._read_gz(other / "changes.json.gz"), expected)

    def test_before_first_archive_uses_later_signature_and_originals(self):
        archive = self.public / "archive"
        archive.rename(self.tmp / "unused")
        A.append(self.public, self.rev)
        self.add("2026-12-20")
        self.rev = "b" * 40
        self.store[self.rev] = files(self.public)
        self.move()
        for day in DAYS[:2]:
            status = V.verify(day, self.public)
            self.assertIn("后续签名覆盖 " + DAYS[-1], status)
            self.assertIn("当天没有独立签名或时间证明", status)
            self.assertIn("私有快照与当天变化一致", V.verify(day, self.public, private="private"))
        # The files every date shares are checked for an early date too.
        for name in ("events.jsonl", "latest.json.gz"):
            kept = (self.folder / name).read_bytes()
            (self.folder / name).write_bytes(kept[:-20])
            with self.assertRaises(ValueError, msg=name):
                V.verify(DAYS[0], self.public)
            (self.folder / name).write_bytes(kept)
        self.store[self.rev]["history/events.jsonl"] = b""
        with self.assertRaisesRegex(ValueError, "events"):
            V.verify(DAYS[0], self.public, private="private")
        (archive / (DAYS[-1] + ".json.sig")).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "signature"):
            V.verify(DAYS[0], self.public)

    def test_window_change_during_snapshot_read_retries_the_whole_check(self):
        self.move()
        seen = []

        def online(url, timeout):
            if url.startswith(V.ARCHIVE):
                path = self.public / "archive" / url.removeprefix(V.ARCHIVE)
            else:
                path = self.public / url.removeprefix(V.DATA + "mcp-data/")
            if path.name == "window.json":
                seen.append(path.read_bytes())
            if path.name == DAYS[-3] + ".json.gz" and len(seen) == 1:
                self.add("2026-12-15")
                R.trim(self.folder, DAYS[-2], "b" * 40)
            if not path.exists():
                raise HTTPError(url, 404, "missing", {}, None)
            return path.open("rb")

        with patch.object(V, "urlopen", side_effect=online):
            self.assertIn("指纹已核实", V.verify(DAYS[-3]))
            self.assertGreaterEqual(len(seen), 3)

            def unstable(url, timeout):
                response = online(url, timeout)
                if url.endswith("window.json"):
                    response.close()
                    return io.BytesIO(seen[-1] + b" " * len(seen))
                return response

            with patch.object(V, "urlopen", side_effect=unstable), self.assertRaisesRegex(OSError, "持续变化"):
                V.verify(DAYS[0])

    def test_agent_build_uses_scan_day_when_mcp_is_one_day_behind(self):
        dest = self.tmp / "profiles"
        R.view(self.public, dest, ["agents/history"], "")
        work = dest / "agents/history"
        H.commit(work, "2026-12-15", "1.1", {}, [], H.prepare(work))
        R.for_build(self.public, dest, "2026-12-15")
        self.assertEqual(sorted(p.name[:-8] for p in (work / "snapshots").iterdir()), DAYS[-2:] + ["2026-12-15"])
        wf = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        self.assertIn('for-build _profiles "$RUNNER_TEMP/profiles" "$SCAN_DAY"', wf)

    def test_same_event_values_with_changed_bytes_block_migration(self):
        events = self.folder / "events.jsonl"
        events.write_bytes(b" " + events.read_bytes())
        self.assertEqual(H.verify(self.folder), [])
        self.store[self.rev] = original = files(self.public)
        with self.assertRaisesRegex(ValueError, "events.jsonl"):
            self.move()
        self.assertEqual(files(self.public), original)

    def test_standalone_private_and_public_without_old_revision(self):
        self.move()
        old = V.verify(DAYS[0], self.public)
        self.assertIn("完整记录不公开，指纹已核实", old)
        self.assertIn("fingerprint verified", old)
        self.assertIn("尚无时间证明", old)
        self.assertIn("签名有效", old)
        self.assertIn("当天变化一致", V.verify(DAYS[-2], self.public))
        self.assertIn("四份原始文件一致", V.verify(DAYS[0], self.public, private="private"))
        self.store[f"{1:040x}"]["history/latest.json.gz"] += b"x"
        with self.assertRaisesRegex(ValueError, "latest"):
            V.verify(DAYS[0], self.public, private="private")

        def online(url, timeout):
            if url.startswith(V.ARCHIVE):
                path = self.public / "archive" / url.removeprefix(V.ARCHIVE)
            else:
                self.assertTrue(url.startswith(V.DATA + "mcp-data/"))
                path = self.public / url.removeprefix(V.DATA + "mcp-data/")
            if not path.exists():
                raise HTTPError(url, 404, "missing", {}, None)
            return path.open("rb")

        with patch.object(V, "urlopen", side_effect=online):
            self.assertEqual(V.verify(DAYS[0]), old)
        with self.assertRaisesRegex(ValueError, "time proof"):
            V.verify(DAYS[0], self.public, check_time=True)
        proof = self.public / "archive" / (DAYS[0] + ".json.ots")
        proof.write_bytes(b"bad")
        with self.assertRaises((ValueError, ImportError)):
            V.verify(DAYS[0], self.public)
        proof.unlink()
        sig = proof.with_suffix(".sig")
        sig.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "signature"):
            V.verify(DAYS[0], self.public)

    def test_mirror_of_retired_day_checks_private_originals_and_time(self):
        self.move()
        day = DAYS[0]
        archive = self.public / "archive"
        names = [day + ".json", day + ".json.sig", "chain.jsonl", V.PUBLIC]
        links = [f"{V.WAYBACK}/web/20261206120000/{V.ARCHIVE}{name}" for name in names]
        copies = {name: (archive / name).read_bytes() for name in names}
        copies["chain.jsonl"] = copies[day + ".json"]

        def online(url, timeout):
            self.assertTrue(url.startswith(V.DATA + "mcp-data/"))
            path = self.public / url.removeprefix(V.DATA + "mcp-data/")
            if not path.is_file():
                raise HTTPError(url, 404, "missing", {}, None)
            return path.open("rb")

        with (
            patch.object(V, "urlopen", side_effect=online),
            patch.object(V, "replay", side_effect=lambda stamp, name: copies[name]),
        ):
            status = V.verify(day, mirror=links)
            self.assertIn("fingerprint verified", status)
            self.assertIn("mcp-data has newer records", status)
            self.assertNotIn("mcp-data ahead", status)
            with self.assertRaisesRegex(ValueError, "time proof missing"):
                V.verify(day, mirror=links, check_time=True)
            (archive / (day + ".json.tsr")).write_bytes(b"response")
            (archive / (day + ".json.tsa.pem")).write_bytes(b"chain")
            with patch.object(V, "verify_tsr", return_value="verified") as tsr:
                status = V.verify(day, mirror=links, private="private", check_time=True)
                tsr.assert_called_once_with(copies[day + ".json"], b"response", b"chain")
            self.assertIn("all four original files match", status)
            self.assertIn("time verified", status)
            self.store[f"{1:040x}"]["history/latest.json.gz"] += b"x"
            with self.assertRaisesRegex(ValueError, "latest"):
                V.verify(day, mirror=links, private="private")

    def test_build_fallback_and_next_day_projection(self):
        self.move()
        inputs = self.tmp / "reg.json"
        inputs.write_text(json.dumps([{"server": {"name": NAME, "version": "1"}}]))
        for label, key, count in (("public", "", 3), ("full", "key", 9), ("offline", "bad", 3)):
            dest = self.tmp / "builds" / label
            with patch.object(R, "fetch", return_value="private", side_effect=OSError if key == "bad" else None):
                R.view(self.public, dest, R.HISTORIES, key)
            R.for_build(self.public, dest)
            for name in R.HISTORIES:
                self.assertEqual(H.verify(dest / name), [])
            self.assertEqual(H.context(dest / "history")[NAME]["streak"], count)
            self.assertEqual(len(H._read_gz(dest / "history/changes.json.gz")["events"][NAME]), count)
            self.assertEqual(bool(build.IM.board(dest / "history", today=DAYS[-1])["missing"]), count == 3)
            site = dest / "site"
            build.main(inputs, dest / "none", str(site), False, history_dir=dest / "history")
            result = json.loads((site / "mcp/api" / (NAME + ".json")).read_bytes())
            self.assertEqual(len(result["history"]), count)
            self.assertFalse(list(site.rglob("*.json.gz")))
        new = "2026-12-15"
        for label in ("public", "full"):
            work = self.tmp / "builds" / label / "history"
            H.commit(work, new, "1.1", {}, [], H.prepare(work))
            self.assertEqual(H.verify(work), [])
        R.project(self.tmp / "builds/full/history", self.folder)
        self.assertFalse((self.folder / "snapshots" / (DAYS[0] + ".json.gz")).exists())
        self.assertEqual(len((self.folder / "events.jsonl").read_bytes().splitlines()), 3)
        self.rev = "b" * 40
        A.append(self.public, self.rev)
        self.store[self.rev] = files(self.public)
        self.move()
        restored = self.tmp / "joined"
        R.restore(self.public, "private", "history", restored)
        self.assertEqual(H.prepare(restored)["date"], new)
        self.assertEqual(len((restored / "events.jsonl").read_bytes().splitlines()), len(DAYS))

    def test_manual_rewrite_requires_complete_copy_and_lease(self):
        with self.assertRaises(ValueError):
            self.move(True)
        self.move()
        self.rev = "c" * 40
        self.store[self.rev] = files(self.public)
        self.store[f"{1:040x}"]["history/events.jsonl"] += b"x"
        with self.assertRaises(ValueError):
            self.move(True)
        self.assertFalse(any(args[0] == "push" for args in self.calls))
        self.store[f"{1:040x}"]["history/events.jsonl"] = self.store[f"{1:040x}"]["history/events.jsonl"][:-1]
        self.move(True)
        self.assertIn("--force-with-lease=refs/heads/mcp-data:" + self.rev, self.calls[-1])
        self.assertNotIn("-p", self.calls[-2])
        wf = (HERE.parent / ".github/workflows/mcp-score-cleanup.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("default: false", wf)
        self.assertNotIn("schedule:", wf)
        daily = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        self.assertNotIn("retention.py cleanup", daily)
        self.assertLess(daily.index("retention.py move"), daily.index("steps.originals.outputs.verified"))
        dry = (HERE.parent / ".github/workflows/mcp-score-dryrun.yml").read_text(encoding="utf-8")
        self.assertNotIn("retention.py move", dry)
        for workflow in (dry, daily):
            self.assertIn('retention.py for-build ledger "$RUNNER_TEMP/scores"', workflow)
            self.assertIn('--history "$RUNNER_TEMP/scores/history"', workflow)


class Transport(unittest.TestCase):
    def test_backfill_tree_has_only_one_private_segment(self):
        real_git = R.git

        def local(tmp, *args, **kwargs):
            repo = tmp / "repo"
            repo.mkdir()
            real_git(repo, "init", "--bare", "-q")
            return repo

        def tree_only(repo, *args):
            if args[0] == "commit-tree":
                return args[1]
            return real_git(repo, *args)

        def inspect(repo, tmp, remote, env, tree):
            names = real_git(repo, "ls-tree", "-r", "--name-only", tree).splitlines()
            self.assertEqual(
                [n for n in names if "snapshots" in n], [f"agents/history/snapshots/{day}.json.gz" for day in DAYS[1:3]]
            )
            events = V.original(repo, tree, "agents/history/events.jsonl")
            self.assertEqual([json.loads(line)["date"] for line in events.splitlines()], DAYS[1:3])
            return repo

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "snapshots").mkdir()
            for day in DAYS[:4]:
                H.commit(work, day, "1.1", {}, [{"date": day}], H.prepare(work))
            with (
                patch.object(R, "connect", return_value=("offline", {})),
                patch.object(R, "fetch", side_effect=local),
                patch.object(R, "git", side_effect=tree_only),
                patch.object(R, "push_checked", side_effect=inspect),
            ):
                R.save_backfill(work, "agents/history", DAYS[1], DAYS[3], "key")

    def test_separate_readback_and_remote_tip(self):
        with tempfile.TemporaryDirectory() as tmp:
            rev = "d" * 40
            calls = []

            def git(repo, *args, **kw):
                calls.append((repo, *args))
                if args[0] == "commit-tree":
                    return "private-tip"
                if args[0] == "rev-parse":
                    return rev if args[1] == "FETCH_HEAD" else "private-tip"
                return ""

            with patch.object(R, "git", side_effect=git):
                copy = R.save(Path("public"), Path(tmp), "remote", {}, rev)
            push = next(i for i, c in enumerate(calls) if c[1] == "push")
            self.assertNotEqual(calls[push][0], copy)
            self.assertEqual([c[1] for c in calls[push + 1 :]], ["init", "fetch", "rev-parse", "merge-base", "fsck"])
            self.assertTrue(all(c[0] == copy for c in calls[push + 1 :]))
            self.assertIn("private-tip:refs/heads/ledger", calls[push])

            def moved(repo, *args, **kw):
                if args == ("rev-parse", R.BRANCH):
                    return "another-tip"
                return git(repo, *args, **kw)

            with patch.object(R, "git", side_effect=moved), self.assertRaisesRegex(ValueError, "backup tip"):
                with tempfile.TemporaryDirectory() as other:
                    R.save(Path("public"), Path(other), "remote", {}, rev)

    def test_github_answers_are_retried_only_at_a_limit_or_a_server_error(self):
        # a rebuild stopped because all jobs behind one address share 60 anonymous requests an hour
        ok = lambda: io.BytesIO(b'{"ssh_keys":["ssh-ed25519 key"]}')
        error = lambda code, body=b"", **headers: HTTPError(
            "", code, "Forbidden", {k.replace("_", "-"): v for k, v in headers.items()}, io.BytesIO(body)
        )
        spent = lambda seconds: error(403, X_RateLimit_Remaining="0", X_RateLimit_Reset=str(1000 + seconds))
        secondary = lambda: error(
            403, b'{"message":"You have exceeded a secondary rate limit."}', X_RateLimit_Remaining="40"
        )

        def run(*answers):
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict(os.environ, GH_TOKEN="run-token"),
                patch.object(R, "urlopen", side_effect=answers) as sent,
                patch.object(R.time, "sleep") as sleep,
                patch.object(R.time, "time", return_value=1000.0),
            ):
                try:
                    result = R.connect(Path(tmp), "key")[0]
                except (HTTPError, ValueError) as exc:
                    result = getattr(exc, "code", "public")
            return result, sent.call_args_list, [c.args[0] for c in sleep.call_args_list]

        result, sent, waits = run(error(404), ok())
        self.assertTrue(result.startswith("git@github.com:"))
        self.assertEqual(waits, [])
        for call in sent:
            request = call.args[0]
            self.assertEqual(request.host, "api.github.com")
            self.assertEqual(
                request.unredirected_hdrs, {"Authorization": "Bearer run-token"}
            )  # not sent on after a redirect
            self.assertNotIn("run-token", request.full_url)
        self.assertEqual(run(nullcontext())[0], "public")
        for code in (401, 403):  # refused is not the same as invisible
            result, _, waits = run(error(code, b'{"message":"Resource not accessible"}', X_RateLimit_Remaining="40"))
            self.assertEqual((result, waits), (code, []))
        # waits as long as GitHub asks, never less
        result, _, waits = run(spent(90), error(429, Retry_After="30"), secondary(), error(404), ok())
        self.assertTrue(result.startswith("git@github.com:"))
        self.assertEqual(waits, [91, 30, 60])
        self.assertEqual(run(error(502), error(503), error(404), ok())[2], [5, 20])
        self.assertEqual(run(error(503, Retry_After="120"), error(404), ok())[2], [120])
        dated = lambda seconds: error(503, Retry_After=formatdate(1000 + seconds, usegmt=True))
        self.assertEqual(run(dated(100), error(404), ok())[2], [101])
        self.assertEqual(run(dated(900))[::2], (503, []))
        self.assertEqual(
            run(error(503, Retry_After="5", X_RateLimit_Remaining="0", X_RateLimit_Reset="1300"), error(404), ok())[2],
            [301],
        )  # the later of two times
        both = error(
            403, Retry_After="30", X_RateLimit_Remaining="0", X_RateLimit_Reset="1900"
        )  # the later time counts
        self.assertEqual(run(error(503, Retry_After="900"))[::2], (503, []))
        for far in (spent(3000), both, error(403, Retry_After="3600")):  # too far away: stops at once, no early retry
            self.assertEqual(run(far)[::2], (403, []))
        self.assertEqual(run(*[secondary() for _ in range(4)])[::2], (403, [60, 60, 60]))

    def test_private_destination_and_fingerprint_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LEDGER_REPOSITORY="example/records"):
            with patch.object(R, "urlopen", return_value=nullcontext()), self.assertRaises(ValueError):
                R.connect(Path(tmp), "key")
            with patch.object(
                R,
                "urlopen",
                side_effect=[HTTPError("", 404, "", {}, None), io.BytesIO(b'{"ssh_keys":["ssh-ed25519 key"]}')],
            ):
                remote, env = R.connect(Path(tmp), "sample-key")
            self.assertEqual(remote, "git@github.com:example/records.git")
            self.assertIn("StrictHostKeyChecking=yes", env["GIT_SSH_COMMAND"])
            self.assertNotIn("sample-key", env["GIT_SSH_COMMAND"])
        wf = (HERE.parent / ".github/workflows/site-cloudflare.yml").read_text(encoding="utf-8")
        self.assertEqual(
            [line.strip() for line in wf.splitlines() if "web.archive.org" in line],
            ["https://web.archive.org/save/https://synthfide.com/mcp/archive/chain.jsonl"],
        )
        page = (HERE / "archive.html").read_text(encoding="utf-8")
        self.assertIn("完整记录公开最近 3 天", page)
        self.assertIn("latest 3 days", page)
