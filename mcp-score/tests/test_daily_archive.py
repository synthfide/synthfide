"""Daily records, offline. 每日记录离线测试。"""
import base64
import contextlib
import io
import json
import os
from http.client import IncompleteRead
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import daily_archive as A
import history as H
import verify_daily as V

DAYS = ["2026-12-17", "2026-12-18", "2026-12-19"]
REV = "ab" * 20


def receipt(raw, complete=False):
    try:
        from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
        from opentimestamps.core.op import OpSHA256
        from opentimestamps.core.serialize import BytesSerializationContext
        from opentimestamps.core.timestamp import DetachedTimestampFile
    except ImportError as exc:
        raise unittest.SkipTest("OpenTimestamps unavailable") from exc
    proof = DetachedTimestampFile.from_fd(OpSHA256(), io.BytesIO(raw))
    attestation = BitcoinBlockHeaderAttestation(100) if complete else PendingAttestation("https://example.org")
    proof.timestamp.attestations.add(attestation)
    ctx = BytesSerializationContext()
    proof.serialize(ctx)
    return ctx.getbytes()


class Daily(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.history, self.archive = self.root / "history", self.root / "archive"
        (self.history / "snapshots").mkdir(parents=True)
        self.index = self.archive / "chain.jsonl"
        self.last = None
        self.versions = {}
        self.secret = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        env = patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY="")
        env.start()
        self.addCleanup(env.stop)

    def add(self, day, signed=False):
        self.last = H.commit(str(self.history), day, "1.1", {"a": {"score": len(day)}},
                             [{"date": day, "server": "a"}], self.last)
        revision = REV if not self.versions else f"{len(self.versions):040x}"
        self.versions[revision] = {n: (self.history / n).read_bytes() for n in V.paths(day)}
        with patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY=self.secret if signed else ""):
            A.append(self.root, revision)
        return self.archive / (day + ".json")

    def remote(self, url, timeout):
        try:
            if url.startswith(V.ARCHIVE):
                return (self.archive / url.removeprefix(V.ARCHIVE)).open("rb")
            self.assertTrue(url.startswith(V.DATA))
            revision, name = url.removeprefix(V.DATA).split("/history/")
            if revision == "mcp-data":
                return (self.history / name).open("rb")
            return io.BytesIO(self.versions[revision][name])
        except FileNotFoundError:
            raise HTTPError(url, 404, "missing", {}, None) from None

    def online(self, day, code=0):
        with patch.object(V, "urlopen", side_effect=self.remote), contextlib.redirect_stdout(io.StringIO()) as out:
            result = V.main([day])
        self.assertEqual(result, code, out.getvalue())
        self.assertIn(["一致 / MATCH", "不一致 / MISMATCH", "无法核实"][code], out.getvalue())
        return out.getvalue()

    def check(self, target, code=0, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            result = V.main([str(target), "--ledger", str(self.root), *args])
        self.assertEqual(result, code, out.getvalue())
        self.assertIn(["一致 / MATCH", "不一致 / MISMATCH", "无法核实"][code], out.getvalue())
        return out.getvalue()

    def test_unsigned_repeat_exact_bytes_and_no_secret(self):
        path = self.add(DAYS[0])
        raw = path.read_bytes()
        expected = {"date": DAYS[0], "rules": "1.1", "revision": REV, "previous_sha256": None, "key_sha256": None,
                    "files": {n: V.digest((self.history / n).read_bytes()) for n in V.paths(DAYS[0])}}
        self.assertEqual(raw, (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode())
        self.assertIn("未签名", self.check(path))
        self.assertFalse((self.archive / V.PUBLIC).exists())
        self.assertFalse(path.with_suffix(".json.sig").exists())
        path.unlink()
        self.index.unlink()
        A.append(self.root, REV)
        self.assertEqual(path.read_bytes(), raw)
        A.append(self.root, "cd" * 20)
        self.assertEqual(self.index.read_bytes(), raw)
        self.check(DAYS[0], 1, "--key", "saved.pub")
        self.check(DAYS[0], 1, "--time")
        with patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY="bad"):
            with self.assertRaisesRegex(ValueError, "SYNTHFIDE_SIGNING_KEY"):
                A.signing_key()

    def test_unsigned_commands_and_downloaded_script(self):
        day = DAYS[0]
        H.commit(str(self.history), day, "1.1", {}, [], None)
        site = self.root / "site"
        tool = [sys.executable, str(HERE / "daily_archive.py")]
        subprocess.run([*tool, "append", str(self.root), REV], check=True)
        subprocess.run([*tool, "publish", str(self.root), str(site)], check=True)
        dest = site / "mcp" / "archive"
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", "verify_daily.py", day + ".json",
                                 "--ledger", str(self.root)], cwd=dest, capture_output=True, check=True)
        self.assertIn("一致 / MATCH", result.stdout.decode())
        self.assertFalse((dest / V.PUBLIC).exists())
        self.assertFalse(list(dest.glob("*.sig")))

    def test_all_files_and_earlier_snapshot(self):
        for day in DAYS:
            path = self.add(day)
        self.check(path)
        for name in [*V.paths(day), f"snapshots/{DAYS[0]}.json.gz"]:
            target = self.history / name
            raw = target.read_bytes()
            target.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
            self.assertIn(name, self.check(day, 1))
            target.write_bytes(raw)
        target.unlink()
        self.check(day, 1)

    def test_missing_day_swapped_days_broken_link_and_format(self):
        files = [self.add(d) for d in DAYS]
        a, b, c = [f.read_bytes() for f in files]
        self.assertEqual(json.loads(b)["previous_sha256"], V.digest(a))
        self.assertEqual(json.loads(c)["previous_sha256"], V.digest(b))
        for data in (b + c, a + c, b + a + c, a + a + c, a + b + c.replace(V.digest(b).encode(), b"0" * 64),
                     a + b + c.replace(b'":', b'": '), a + b + c.rstrip()):
            self.index.write_bytes(data)
            self.check(DAYS[-1], 1)
        self.index.write_bytes(a + b)
        self.assertIn("历史末尾", self.check(DAYS[1], 1))
        self.index.write_bytes(a + b + c)
        files[1].unlink()
        self.check(DAYS[-1], 1)
        with self.assertRaises(ValueError):
            A.append(self.root, REV)

    def test_real_gap_even_with_a_valid_link(self):
        first = self.add(DAYS[0], True)
        path = self.add(DAYS[2], True)
        self.assertIn("缺少日期 2026-12-18", self.check(path))
        self.assertFalse((self.archive / (DAYS[1] + ".json")).exists())
        self.add("2026-12-20", True)
        for day in (DAYS[0], DAYS[2], "2026-12-20"):
            output = self.online(day)
            self.assertIn("缺少日期 2026-12-18", output)
            self.assertIn("签名有效", output)
        self.assertIn("存档中没有这一天", self.online(DAYS[1], 1))
        self.versions[REV]["events.jsonl"] += b"x"
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        first.with_suffix(".json.sig").write_bytes(b"broken")
        output = self.online(DAYS[0], 1)
        self.assertIn("签名或公钥不符", output)
        self.assertIn("缺少日期 2026-12-18", output)

    def test_online_earlier_snapshot_manifest_and_signature_changed_or_missing(self):
        first, _, _ = [self.add(d, True) for d in DAYS]
        self.assertIn("存档日期连续", self.online(DAYS[2]))
        for path in (self.history / "snapshots" / (DAYS[0] + ".json.gz"), first, first.with_suffix(".json.sig")):
            with self.subTest(file=path.name):
                raw = path.read_bytes()
                path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
                self.assertIn(DAYS[0], self.online(DAYS[2], 1))
                path.unlink()
                self.assertIn(path.name, self.online(DAYS[2], 1))
                path.write_bytes(raw)

    def test_online_branch_ahead_truncated_or_rewritten(self):
        self.add(DAYS[0], True)
        self.add(DAYS[1], True)
        manifest = self.history / "manifest.jsonl"
        published = manifest.read_bytes()
        self.assertNotIn("发布尚未同步", self.online(DAYS[1]))
        for day in (DAYS[2], "2026-12-20"):
            self.last = H.commit(str(self.history), day, "1.1", {}, [{"date": day}], self.last)
            for target in DAYS[:2]:
                self.assertIn("发布尚未同步，分支已到 " + day, self.online(target))
        latest = manifest.read_bytes()
        for changed in (published.splitlines(keepends=True)[0], latest.replace(b"1.1", b"1.2", 1),
                        latest[:-1], latest.replace(self.last["chain"].encode(), b"0" * 64),
                        latest.replace(b"2026-12-20", b"2026-12-19"), published + b"{}\n"):
            with self.subTest(tail=changed[-50:]):
                manifest.write_bytes(changed)
                self.assertNotIn("发布尚未同步", self.online(DAYS[1], 1))
        manifest.write_bytes(latest)
        self.versions[next(reversed(self.versions))]["manifest.jsonl"] += b"x"
        self.assertIn("历史末尾", self.online(DAYS[0], 1))

    def test_branch_ahead_with_truncated_events(self):
        self.add(DAYS[0], True)
        self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
        (self.history / "events.jsonl").write_bytes(b"")
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_branch_ahead_checks_published_and_added_events_for_earlier_target(self):
        self.add(DAYS[0], True)
        self.add(DAYS[1], True)
        events = self.history / "events.jsonl"
        published = events.read_bytes()
        self.last = H.commit(str(self.history), DAYS[2], "1.1", {},
                             [{"date": DAYS[2], "server": s} for s in ("b", "c")], self.last)
        H.commit(str(self.history), "2026-12-20", "1.1", {}, [], self.last)
        raw = events.read_bytes()
        self.assertIn("发布尚未同步，分支已到 2026-12-20", self.online(DAYS[0]))
        for changed in (published, raw.replace(b'"a"', b'"x"'), raw.replace(b'"b"', b'"x"'),
                        raw.rstrip(), raw + b"{}\n"):
            with self.subTest(changed=changed):
                events.write_bytes(changed)
                self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        events.unlink()
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_branch_ahead_short_events_response_is_inconclusive(self):
        self.add(DAYS[0], True)
        H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
        remote = self.remote

        def short_response(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl":
                source = io.BytesIO(b"")
                source.length = 10
                return source
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=short_response):
            self.assertIn("IncompleteRead", self.online(DAYS[0], 2))

    def test_branch_advances_during_download_or_only_events_change(self):
        self.add(DAYS[0], True)
        events = self.history / "events.jsonl"
        saved = events.read_bytes()
        events.write_bytes(saved + b"x")
        self.assertIn("events.jsonl", self.online(DAYS[0], 1))
        events.write_bytes(saved)
        remote = self.remote

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl" and self.last["date"] == DAYS[0]:
                self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("发布尚未同步", self.online(DAYS[0]))

    def test_branch_advances_twice_during_event_download(self):
        self.add(DAYS[0], True)
        remote = self.remote
        base = V.DATA + "mcp-data/history/"

        def advance(request, timeout):
            if request == base + "events.jsonl" and self.last["date"] == DAYS[0]:
                self.last = H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
            elif request == base + "manifest.jsonl" and self.last["date"] == DAYS[1]:
                self.last = H.commit(str(self.history), DAYS[2], "1.1", {}, [{"date": DAYS[2]}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("发布尚未同步，分支已到 " + DAYS[2], self.online(DAYS[0]))

    def test_branch_keeps_advancing_is_inconclusive(self):
        self.add(DAYS[0], True)
        remote = self.remote
        days = iter(["2026-12-18", "2026-12-19", "2026-12-20"])

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/events.jsonl":
                day = next(days)
                self.last = H.commit(str(self.history), day, "1.1", {}, [{"date": day}], self.last)
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.online(DAYS[0], 2)
        self.assertEqual(self.last["date"], "2026-12-20")

    def test_branch_advancing_during_latest_download_cannot_hide_truncation(self):
        self.add(DAYS[0], True)
        remote = self.remote

        def advance(request, timeout):
            if request == V.DATA + "mcp-data/history/latest.json.gz":
                H.commit(str(self.history), DAYS[1], "1.1", {}, [{"date": DAYS[1]}], self.last)
                (self.history / "events.jsonl").write_bytes(b"")
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=advance):
            self.assertIn("events.jsonl", self.online(DAYS[0], 1))

    def test_rules_and_repeated_run_must_match_history(self):
        path = self.add(DAYS[0])
        raw = path.read_bytes()
        changed = raw.replace(b"1.1", b"2.1")
        path.write_bytes(changed)
        self.index.write_bytes(changed)
        self.assertIn("规则不符", self.check(path, 1))
        path.write_bytes(raw)
        self.index.write_bytes(raw)
        (self.history / "events.jsonl").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "already archived"):
            A.append(self.root, REV)
        self.assertEqual(path.read_bytes(), raw)

    def test_signing_wrong_key_changed_bytes_and_missing_signature(self):
        day = DAYS[0]
        path = self.add(day, True)
        key = self.archive / V.PUBLIC
        sig = path.with_suffix(".json.sig")
        self.assertIn("签名有效", self.check(day, 0, "--key", str(key)))
        self.assertNotIn(self.secret.encode(), b"".join(p.read_bytes() for p in self.archive.iterdir()))
        original = key.read_bytes()
        key.write_bytes(base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()))
        self.assertIn("公钥", self.check(day, 1))
        key.write_bytes(original)
        raw = path.read_bytes()
        changed = raw.replace(b"1.1", b"1.2")
        path.write_bytes(changed)
        self.index.write_bytes(changed)
        self.assertIn("签名", self.check(day, 1))
        self.index.write_bytes(raw)
        path.write_bytes(raw)
        sig.write_bytes(sig.read_bytes()[:-1] + bytes([sig.read_bytes()[-1] ^ 1]))
        self.check(day, 1)
        sig.unlink()
        self.check(day, 1)

    def test_standalone_download_and_historical_files(self):
        first = self.add(DAYS[0], True)
        saved = self.root / "saved.json"
        saved.write_bytes(first.read_bytes())
        old = self.versions[REV]
        self.add(DAYS[1])
        with patch.object(V, "urlopen", side_effect=self.remote):
            self.assertIn("签名有效", V.verify(str(saved)))
            self.assertIn("未签名", V.verify(DAYS[1]))
            saved.write_bytes(saved.read_bytes().replace(b"1.1", b"1.2"))
            with self.assertRaises(ValueError):
                V.verify(str(saved))
            old["events.jsonl"] += b"x"
            with self.assertRaisesRegex(ValueError, "events"):
                V.verify(DAYS[0])
        old["events.jsonl"] = old["events.jsonl"][:-1]
        def show(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, stdout=old[args[-1].split(":history/")[1]])
        with patch.object(subprocess, "run", side_effect=show):
            self.check(first)

    def test_missing_public_record_and_network_failure(self):
        with patch.object(V, "urlopen", side_effect=HTTPError(V.ARCHIVE, 404, "missing", {}, None)):
            with self.assertRaisesRegex(ValueError, "缺少文件"):
                V.verify(DAYS[0])
        with patch.object(V, "urlopen", side_effect=HTTPError(V.ARCHIVE, 503, "offline", {}, None)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(V.main([DAYS[0]]), 2)

    def test_connection_reset_and_incomplete_read_are_inconclusive(self):
        self.add(DAYS[0], True)
        remote = self.remote
        for url in (V.ARCHIVE + "chain.jsonl", V.DATA + "mcp-data/history/manifest.jsonl"):
            for error in (ConnectionResetError("reset"), IncompleteRead(b"partial", 123)):
                with self.subTest(url=url, error=type(error).__name__):
                    class Interrupted(io.BytesIO):
                        def read(self):
                            raise error

                    def interrupt(request, timeout):
                        return Interrupted() if request == url else remote(request, timeout)

                    with patch.object(self, "remote", side_effect=interrupt):
                        self.assertNotIn("MISMATCH", self.online(DAYS[0], 2))

    def test_short_snapshot_response_is_inconclusive(self):
        self.add(DAYS[0])
        remote = self.remote

        def short_response(request, timeout):
            if "/snapshots/" in request:
                source = io.BytesIO(b"partial")
                source.length = 10
                return source
            return remote(request, timeout)

        with patch.object(self, "remote", side_effect=short_response):
            self.assertIn("IncompleteRead", self.online(DAYS[0], 2))

    def test_permission_denied_is_inconclusive_but_missing_or_invalid_is_not(self):
        path = self.add(DAYS[0], True)
        sig = path.with_suffix(".json.sig")
        original = Path.read_bytes
        def denied(p):
            if p == sig:
                raise PermissionError("no access")
            return original(p)
        with patch.object(Path, "read_bytes", denied):
            self.assertIn("no access", self.check(path, 2))
        sig.write_bytes(b"bad")
        self.assertIn("签名或公钥不符", self.check(path, 1))
        sig.unlink()
        self.assertIn(sig.name, self.check(path, 1))

    def test_timeouts_rotate_history_and_reserve_each_new_day(self):
        oldest = self.add("2026-12-01")
        for n in range(2, 8):
            path = self.add(f"2026-12-{n:02}")
            path.with_suffix(".json.ots").write_bytes(receipt(path.read_bytes()))
        now = 0
        calls = []
        def timeout(command, check, timeout):
            nonlocal now
            calls.append((command[1], Path(command[-1]).name))
            now += timeout
            raise subprocess.TimeoutExpired(command, timeout)
        for n in range(8, 12):
            newest = self.add(f"2026-12-{n:02}")
            start, offset = now, len(calls)
            with patch.object(A.time, "monotonic", side_effect=lambda: now), patch.object(subprocess, "run", side_effect=timeout):
                A.timestamps(self.archive)
            self.assertEqual(calls[offset], ("stamp", newest.name))
            self.assertGreater(len(calls) - offset, 1)
            self.assertLessEqual(now - start, 180)
            if n == 8:
                self.assertNotIn(("stamp", oldest.name), calls)
            if n == 9:
                self.assertIn(("stamp", oldest.name), calls)
        for n in range(2, 8):
            self.assertIn(("upgrade", f"2026-12-{n:02}.json.ots"), calls)
        A.publish(self.root, self.root / "site")
        self.assertFalse((self.root / "site/mcp/archive/timestamp-cursor.txt").exists())

    def test_timestamp_failure_retry_upgrade_and_publish(self):
        path = self.add(DAYS[0], True)
        raw = path.read_bytes()
        proof = path.with_suffix(".json.ots")
        site = self.root / "_site"
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("ots", 35)):
            A.timestamps(self.archive)
        self.assertFalse(proof.exists())
        A.publish(self.root, site)
        out = site / "mcp" / "archive"
        self.assertIn("尚无时间证明", self.check(path))
        self.assertEqual((out / path.name).read_bytes(), raw)
        def stamp(command, **kwargs):
            src = Path(command[-1])
            if command[1] == "stamp":
                self.assertEqual(src.read_bytes(), raw)
                src.with_suffix(".json.ots").write_bytes(receipt(raw))
            else:
                self.assertEqual(command[1], "upgrade")
                self.assertEqual(src.read_bytes(), receipt(raw))
                src.write_bytes(receipt(raw, True))
        with patch.object(subprocess, "run", side_effect=stamp):
            A.timestamps(self.archive)
        self.assertIn("待确认", self.check(path))
        with patch.object(subprocess, "run", side_effect=FileNotFoundError):
            A.timestamps(self.archive)
        self.assertEqual(proof.read_bytes(), receipt(raw))
        with patch.object(subprocess, "run", side_effect=stamp) as run:
            A.timestamps(self.archive)
            A.timestamps(self.archive)
            self.assertEqual(run.call_count, 1)
        self.assertIn("时间尚未核实", self.check(path))
        with patch.object(subprocess, "run") as run:
            self.assertIn("时间已由", self.check(path, 0, "--time"))
            self.assertEqual(run.call_args.args[0][:2], ["ots", "verify"])
        with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, "ots")):
            self.check(path, 2, "--time")
        with patch.object(subprocess, "run", side_effect=FileNotFoundError):
            self.check(path, 2, "--time")
        (self.archive / "junk.tmp").write_bytes(b"")
        A.publish(self.root, site)
        self.assertFalse((out / "junk.tmp").exists())
        for name in (V.PUBLIC, "chain.jsonl", path.name, proof.name, path.name + ".sig"):
            self.assertEqual((out / name).read_bytes(), (self.archive / name).read_bytes())
        self.assertEqual((out / "verify_daily.py").read_bytes(), (HERE / "verify_daily.py").read_bytes())
        self.assertIn("复制命令", (out / "index.html").read_text(encoding="utf-8"))
        for bad in (b"invalid", receipt(raw + b"x")):
            proof.write_bytes(bad)
            self.assertIn("时间证明无效", self.check(path, 1))

    def test_only_full_publish_gets_the_secret(self):
        workflow = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        self.assertEqual(workflow.count("secrets.SYNTHFIDE_SIGNING_KEY"), 1)
        steps = workflow.split("      - name: ")
        seal = next(s for s in steps if "secrets.SYNTHFIDE_SIGNING_KEY" in s)
        stamp = next(s for s in steps if "daily_archive.py timestamps" in s)
        self.assertIn("env.QUICK != 'true' && env.DRY != 'true'", seal)
        self.assertIn("continue-on-error: true", stamp)
        self.assertLess(workflow.index("history.py verify ledger/history"), workflow.index(seal))
        self.assertLess(workflow.index(seal), workflow.index(stamp))
        self.assertLess(workflow.index(stamp), workflow.index("git add archive"))
        self.assertIn("daily_archive.py publish ledger _site", workflow)

    def test_timestamp_install_failure_still_publishes_signed_record(self):
        workflow = (HERE.parent / ".github/workflows/mcp-score.yml").read_text(encoding="utf-8")
        steps = workflow.split("      - name: ")
        stamp = next(s for s in steps if "daily_archive.py timestamps" in s)
        self.assertIn("continue-on-error: true", stamp)
        self.assertNotIn("opentimestamps", workflow.replace(stamp, "").lower())
        self.assertIn("opentimestamps==0.5.0", stamp)
        self.assertIn("opentimestamps-client==0.8.0", stamp)
        ledger = self.root / "ledger"
        (ledger / "history/snapshots").mkdir(parents=True)
        H.commit(str(ledger / "history"), DAYS[0], "1.1", {}, [], None)
        # Run the actual step bodies with offline package and Git substitutes.
        prelude = f"""
pip() {{ [[ "$*" != *opentimestamps* ]]; }}
git() {{
  case "$*" in
    *rev-parse*) echo {REV} ;;
    "add archive") test -f archive/{DAYS[0]}.json.sig ;;
    "diff --cached --quiet") return 0 ;;
    "push -q origin mcp-data") echo published ;;
    *) return 99 ;;
  esac
}}
python() {{ {shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(HERE.parent.as_posix())}/"$@"; }}
"""
        env = dict(os.environ, SYNTHFIDE_SIGNING_KEY=self.secret)
        def run(body):
            return subprocess.run([shutil.which("bash") or "bash", "-ec", prelude + body], cwd=self.root, env=env,
                                  capture_output=True, text=True)
        for marker in ("Install daily record dependencies", "daily_archive.py append", "daily_archive.py timestamps",
                       "Publish history and archive together"):
            step = next(s for s in steps if marker in s)
            body = step.split("        run: ", 1)[1]
            result = run(textwrap.dedent(body.removeprefix("|\n")))
            if step == stamp:
                self.assertEqual(result.returncode, 1, result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("published", result.stdout)
        command = next(line.strip() for line in workflow.splitlines() if "daily_archive.py publish" in line)
        result = run(command)
        self.assertEqual(result.returncode, 0, result.stderr)
        dest = self.root / "_site/mcp/archive"
        self.assertTrue((dest / (DAYS[0] + ".json.sig")).is_file())
        self.assertIn("签名有效", V.verify(DAYS[0], ledger))
        # The site build discovers this module even when stamping was unavailable.
        (self.root / "opentimestamps.py").write_text("raise ImportError('unavailable')\n", encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE / "tests"),
                                 "-p", "test_daily_archive.py", "-k", "test_unsigned_repeat_exact_bytes"],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)
