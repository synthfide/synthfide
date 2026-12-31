"""Run the fixed questions offline and follow the results into the signed files and both pages."""

import base64
import errno
import gzip
import hashlib
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import daily_archive as archive
import history as H
import mirror_daily as M
import publication as P
import retention
import tool_list as TL
import trials as T
import trial_refresh
import verify_daily as V
from trials.__main__ import daily

NAME = "com.microsoft/microsoft-learn-mcp"


def reply(rid, result):
    return TL.Answer(200, {}, json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}).encode())


class Trials(unittest.TestCase):
    def test_replace_signed_head_preserves_every_other_record(self):
        today = datetime.now(timezone.utc).date()
        day = today.isoformat()
        secret = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY=secret):
            ledger = Path(directory)
            history, work = ledger / "history", ledger / "scores/history"
            (history / "snapshots").mkdir(parents=True)
            last = None
            for n in range(4):
                date = (today - timedelta(days=3 - n)).isoformat()
                last = H.commit(
                    history,
                    date,
                    "original",
                    {"server": {"state": "unknown"}},
                    [{"date": date, "server": "server"}],
                    last,
                )
                archive.append(ledger, str(n) * 40)
            retention.trim(history, (today - timedelta(days=2)).isoformat(), "b" * 40)
            retention.view(ledger, work.parent, ["history"], "")
            marker = ledger / "last-full-success.json"
            marker.write_text(json.dumps({"day": day, "run": 123}))
            index = ledger / "archive/chain.jsonl"
            original = index.read_bytes().splitlines()
            snap = f"snapshots/{day}.json.gz"
            old = H._read_gz(history / snap)
            keep = [marker, history / "latest.json.gz", history / "events.jsonl", history / "window.json"]
            keep += [p for p in (history / "snapshots").iterdir() if p != history / snap]
            saved = {p: p.read_bytes() for p in keep}
            source = ledger / "trials.json"
            source.write_text("{}")
            with self.assertRaisesRegex(ValueError, "no complete"):
                trial_refresh.refresh(ledger, work, day, source)
            self.assertEqual(index.read_bytes().splitlines(), original)
            for n in (4, 5):
                results = T.run(self.send)
                with patch.object(T, "run", return_value=results) as run:
                    self.assertEqual(daily(work, day), {})
                    source.write_text(json.dumps(daily(work, day, replace=True)))
                    run.assert_called_once_with(day=day)
                proof = ledger / "archive" / (day + ".json" + V.REKOR)
                proof.write_bytes(b"obsolete")
                trial_refresh.refresh(ledger, work, day, source)
                self.assertFalse(proof.exists())
                archive.append(ledger, str(n) * 40)
                trial_refresh.require_today(ledger, day)
                self.assertEqual(H.verify(work), [])
                self.assertEqual(H._read_gz(history / snap), dict(old, trials=results))
                self.assertEqual((history / snap).read_bytes(), (work / snap).read_bytes())
                self.assertEqual(index.read_bytes().splitlines()[:-1], original[:-1])
                self.assertEqual({p: p.read_bytes() for p in keep}, saved)
                self.assertIn("valid signature", V.verify(day, ledger))
            tomorrow = (today + timedelta(days=1)).isoformat()
            H.commit(history, tomorrow, "new", {}, [], H.prepare(history))
            archive.append(ledger, "6" * 40)
            self.assertEqual(H.verify(history), [])
            self.assertIn("valid signature", V.verify(tomorrow, ledger))
            with self.assertRaisesRegex(ValueError, "does not end"):
                trial_refresh.require_today(ledger, day)

    def test_wait_is_kept_across_restarts_and_skips_only_that_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp, "wait.json")
            endpoint = T.ALLOWED[NAME][0]
            calls = []

            def send(url, *args, **kwargs):
                calls.append(url)
                if url == endpoint:
                    return TL.Answer(429, {"retry-after": "3600"}, b"")
                return self.send(url, *args, **kwargs)

            T.run(send, wait_file=state)
            self.assertEqual(calls.count(endpoint), 1)
            calls.clear()
            results = T.run(send, wait_file=state)
            self.assertNotIn(endpoint, calls)
            self.assertTrue(calls)
            self.assertEqual(H._trials_for_day(results, H._today()), results)
            for row in results[NAME]["results"]:
                self.assertIsNone(row["status"])
                self.assertFalse(row["attempted"])
                self.assertEqual(row["stopped_at"], "retry_after")
            state.write_text('{"learn.microsoft.com":"2000-01-01T00:00:00Z"}')
            T.run(send, wait_file=state)
            self.assertEqual(calls.count(endpoint), 1)
            calls.clear()
            state.write_text('{"learn.microsoft.com":"invalid"}')
            with self.assertRaises(ValueError):
                T.run(send, wait_file=state)
            self.assertFalse(calls)

    def test_429_save_failure_new_runner_respects_hold_and_original_receipt(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ, TRIAL_KEEP="offline", TRIAL_RECEIPTS=tmp, GITHUB_RUN_ID="11", GITHUB_RUN_ATTEMPT="2"
            ),
        ):
            start = datetime.fromisoformat("2026-12-19T10:00:00Z").timestamp()
            host, endpoint = "learn.microsoft.com", T.ALLOWED[NAME][0]
            remote = {}
            state = Path(tmp, "runner1/waits.json")
            calls = []

            def keep(args, check, stdout):
                self.assertIs(stdout, sys.stderr)
                if args[0] == "gh":
                    self.assertEqual(args[3:6], ["11", "-n", "trial-waits-2"])
                    shutil.copyfile(Path(tmp, host + ".json"), Path(args[-1], host + ".json"))
                    return
                doc = json.loads(state.read_bytes())
                if os.environ["GITHUB_RUN_ID"] == "11" and isinstance(doc[host], str):
                    raise subprocess.CalledProcessError(1, "push")
                remote.clear()
                remote.update(doc)

            def send(url, *args, **kwargs):
                calls.append(url)
                if url == endpoint:
                    self.assertEqual(remote[host]["run"], int(os.environ["GITHUB_RUN_ID"]))
                    return TL.Answer(429, {"retry-after": "3600"}, b"")
                return self.send(url, *args, **kwargs)

            def fresh(run):
                nonlocal state
                os.environ["GITHUB_RUN_ID"] = str(run)
                state = Path(tmp, f"runner{run}/waits.json")
                T._write(state, remote)
                calls.clear()
                return T.run(send, wait_file=state)

            with (
                patch.object(T.subprocess, "run", side_effect=keep),
                patch.object(T.time, "time", return_value=start) as clock,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    T.run(send, wait_file=state)
                self.assertEqual(remote, {host: {"run": 11, "attempt": 2}})
                self.assertEqual(calls, [endpoint])
                receipt = Path(tmp, host + ".json")
                actual = json.loads(receipt.read_bytes())
                self.assertEqual(actual["until"], TL.now_ts(start + 3600))
                for bad in (
                    dict(actual, host="other"),
                    dict(actual, source={"run": 12, "attempt": 2}),
                    dict(actual, until="invalid"),
                    None,
                ):
                    if bad:
                        T._write(receipt, bad)
                    else:
                        receipt.unlink()
                    result = fresh(12)
                    self.assertNotIn(endpoint, calls)
                    self.assertTrue(calls)
                    self.assertTrue(T.complete_run(result))
                    for row in result[NAME]["results"]:
                        self.assertIsNone(row["status"])
                        self.assertFalse(row["attempted"])
                    self.assertIsInstance(remote[host], dict)
                T._write(receipt, actual)
                clock.return_value = start + 3599
                fresh(13)
                self.assertNotIn(endpoint, calls)
                self.assertEqual(remote[host], actual["until"])
                clock.return_value += 1
                fresh(14)
                self.assertEqual(calls.count(endpoint), 1)

    def test_reservation_failure_sends_nothing_and_crash_holds_only_one_host(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TRIAL_KEEP="offline", TRIAL_RECEIPTS=""):
            state = Path(tmp, "waits.json")
            send = Mock(side_effect=KeyboardInterrupt)
            with patch.object(T.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "keep")):
                with self.assertRaises(subprocess.CalledProcessError):
                    T.run(send, wait_file=state)
            send.assert_not_called()
            state.unlink()
            with patch.object(T.subprocess, "run"):
                with self.assertRaises(KeyboardInterrupt):
                    T.run(send, wait_file=state)
                send.assert_called_once()
                with patch.object(
                    T.time, "time", return_value=datetime.fromisoformat("2027-01-30T10:00:00Z").timestamp()
                ):
                    results = T.run(self.send, wait_file=state)
                self.assertEqual(results[NAME]["results"][0]["stopped_at"], "retry_after")
                self.assertEqual(self.requests.count("initialize"), 2)

    def test_wait_storage_error_is_not_a_connection_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TRIAL_RECEIPTS=tmp):
            state = Path(tmp, "waits.json")
            send = Mock(return_value=TL.Answer(429, {"retry-after": "172800"}, b""))
            real = T._keep

            def save(path, waits):
                if isinstance(waits["learn.microsoft.com"], str):
                    raise OSError("disk full")
                real(path, waits)

            with patch.object(T, "_keep", side_effect=save), self.assertRaisesRegex(RuntimeError, "not saved"):
                T.run(send, wait_file=state)
            send.assert_called_once()
            self.assertIsInstance(T._waits(state)["learn.microsoft.com"], dict)
            saved = json.loads(Path(tmp, "learn.microsoft.com.json").read_bytes())
            self.assertGreater(saved["until"], TL.now_ts(T.time.time() + 86400))

    @unittest.skipUnless(shutil.which("bash"), "requires bash")
    def test_noisy_wait_saver_and_bash_env_leave_json_parseable(self):
        root = Path(H.__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            helper = d / "helper.sh"
            helper.write_bytes(b"echo saved\n")
            env = dict(
                os.environ,
                TRIAL_KEEP=helper.as_posix(),
                TRIAL_RECEIPTS="",
                BASH_ENV=(root / "mcp-score/metrics/step.sh").as_posix(),
                RUNNER_TEMP=d.as_posix(),
                GITHUB_WORKSPACE=root.as_posix(),
                GITHUB_ACTION="save",
                GITHUB_JOB="test",
                GITHUB_STEP_SUMMARY=(d / "summary").as_posix(),
            )
            script = """
import json, sys, trials as t
from pathlib import Path
answer = t.TL.Answer(429, {"retry-after":"3600"}, b"")
print(json.dumps(t.run(lambda *a, **k: answer, wait_file=Path(sys.argv[1]))))
"""
            output = d / "trials.json"
            with output.open("wb") as out:
                completed = subprocess.run(
                    [sys.executable, "-c", script, d / "waits.json"],
                    cwd=root / "mcp-score",
                    env=env,
                    stdout=out,
                    stderr=subprocess.PIPE,
                    check=True,
                )
            self.assertIn(b"saved", completed.stderr)
            self.assertIn(b"Python request headers", completed.stderr)
            self.assertTrue(T.complete_run(json.loads(output.read_bytes())))

    def test_earlier_signature_proofs_and_copies_survive_replacement(self):
        key = base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                SYNTHFIDE_SIGNING_KEY=key,
                GITHUB_RUN_ID="50",
                GITHUB_RUN_ATTEMPT="2",
                GITHUB_SHA="f" * 40,
                TRIALS_ONLY="true",
            ),
        ):
            root = Path(tmp)
            folder, work, day = root / "history", root / "build/history", H._today()
            for name in ("registry.json", "signals.json"):
                (root / name).write_bytes(b"{}")
            digest = P.bind(root, root, day, day + "T01:00:00Z", {"registry": 1, "scan": 2})
            H.update(folder, [], {}, day, inputs_sha256=digest)
            archive.append(root, "a" * 40)
            (root / "last-full-success.json").write_bytes(V.encode(P.marker(root, day)))
            retention.view(root, work.parent, ["history"], "")
            store = root / "archive"
            proof = store / (day + ".json.rekor")
            proof.write_bytes(b"first proof")
            log = store / "mirrors.jsonl"
            captures = {}

            def save(name, data):
                stamp = str(20261218010000 + len(captures))
                captures[stamp, name] = data
                return {"url": V.WAYBACK + "/web/" + stamp + "/" + V.ARCHIVE + name}, 0

            def mirror():
                with patch.object(M, "save", side_effect=save), patch.object(M.time, "sleep"):
                    M.mirror(store, V.digest((store / "chain.jsonl").read_bytes()))

            mirror()
            old = V.digest((store / (day + ".json")).read_bytes())
            previous = root / "previous"
            archive.publish(root, previous)
            P.stamp(root, previous)
            results = root / "exercises.json"
            results.write_bytes(V.encode(T.run(self.send)))
            trial_refresh.refresh(root, work, day, results)
            archive.append(root, "b" * 40)
            with self.assertRaises(ValueError):
                P.stage(root, previous, root)
            self.assertIsNone(P.pending(root))
            site = root / "new"
            archive.publish(root, site)
            P.stamp(root, site)

            def readback(ledger, record, dest, *, save_from):
                for name in record["files"]:
                    (dest / name).write_bytes((save_from / name).read_bytes())
                return True

            with patch.object(P, "private_inputs", side_effect=readback):
                P.stage(root, site, root)
            self.assertEqual(P.binding(root, day)["score_at"], day + "T01:00:00Z")
            self.assertFalse(P.matches(previous, (store / "chain.jsonl").read_bytes()))
            self.assertEqual((site / "mcp/archive/versions" / old / proof.name).read_bytes(), b"first proof")
            self.assertIn("valid signature", V.verify(day, root, version=old))
            self.assertIn("valid signature", V.verify(day, root))
            new = V.digest((store / (day + ".json")).read_bytes())
            mirror()
            mirror()
            rows = [json.loads(line) for line in log.read_bytes().splitlines()]
            self.assertEqual([r["version"] for r in rows], [old] * 4 + [new] * 4)
            self.assertEqual(len(captures), 8)

            def download(url, optional=False):
                path = root / url.removeprefix(V.DATA).split("/", 1)[1]
                return path.read_bytes() if path.is_file() or not optional else None

            with (
                patch.object(V, "download", side_effect=download),
                patch.object(V, "replay", side_effect=lambda t, n: captures[t, n]),
                patch.object(V, "fetch", side_effect=lambda url: (folder / url.split("/history/")[-1]).open("rb")),
            ):
                self.assertIn("Earlier signed list", V.verify(day, mirror=rows[0]["url"]))
                self.assertIn("valid signature", V.verify(day, mirror=rows[4]["url"]))
                with self.assertRaises(ValueError):
                    V.verify(day, mirror=[r["url"] for r in [rows[0], *rows[5:]]])

    def test_no_full_or_wrong_date_refuses_before_sending(self):
        day = H._today()
        with tempfile.TemporaryDirectory() as directory, patch.object(T, "run") as run:
            ledger = Path(directory)
            for text in (None, "{}", '{"day": "2001-01-01"}'):
                if text:
                    (ledger / "last-full-success.json").write_text(text)
                with self.assertRaisesRegex(ValueError, "no completed full"):
                    trial_refresh.require_today(ledger, day)
            with self.assertRaises(ValueError):
                daily(ledger, day, replace=True)
            with self.assertRaises(ValueError):
                trial_refresh.require_today(ledger, "2001-01-01")
            run.assert_not_called()

    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, TRIAL_WAIT_FILE=str(Path(tmp, "waits.json")), TRIAL_KEEP="", TRIAL_RECEIPTS="")
        )
        self.requests = []
        self.groups = {v["endpoint"]: v for v in T.exercises().values()}

    def send(self, url, headers, body, deadline):
        msg = json.loads(body)
        group = self.groups[url]
        method = msg["method"]
        self.requests.append(method)
        self.assertIsNotNone(deadline)
        sid = "secret-" + group["tool"]
        if method == "initialize":
            self.assertEqual(headers, {})
            self.assertEqual(msg["params"]["protocolVersion"], TL.LEGACY[0])
            self.assertEqual(msg["params"]["capabilities"], {})
            answer = reply(
                1,
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "docs", "version": "1"},
                },
            )
            answer.headers["mcp-session-id"] = sid
            return answer
        self.assertEqual(headers, {"MCP-Protocol-Version": "2025-06-18", "Mcp-Session-Id": sid})
        if method == "notifications/initialized":
            self.assertNotIn("id", msg)
            return TL.Answer(202, {}, b"")
        if method == "tools/list":
            return reply(2, {"tools": [{"name": group["tool"], "annotations": {"readOnlyHint": True}}]})
        self.assertEqual(method, "tools/call")
        task = group["tasks"][msg["id"] - 3]
        self.assertEqual(msg["params"], {"name": group["tool"], "arguments": task["input"]})
        text = "PRIVATE RESPONSE " + (" ".join(task["contains_all"]) if msg["id"] == 3 else "other")
        return reply(msg["id"], {"content": [{"type": "text", "text": text}]})

    def test_fixed_send_and_grading(self):
        runs = T.run(self.send)
        self.assertEqual(
            self.requests, ["initialize", "notifications/initialized", "tools/list", "tools/call", "tools/call"] * 3
        )
        self.assertNotIn("PRIVATE RESPONSE", json.dumps(runs))
        self.assertNotIn("secret-", json.dumps(runs))
        for run in runs.values():
            self.assertTrue(run["connected"] and run["listed"])
            self.assertEqual([r["status"] for r in run["results"]], ["passed", "wrong_answer"])
            self.assertEqual([r["id"] for r in run["results"]], [t["id"] for t in run["tasks"]])
            self.assertTrue(all(r["attempted"] and r["ms"] >= 0 and r["at"].endswith("Z") for r in run["results"]))
            self.assertTrue(all(TL._is_ts(r["completed_at"]) for r in run["results"]))
            for phrase in run["tasks"][1]["contains_all"]:
                for reason in run["results"][1]["reason"].values():
                    self.assertIn(phrase, reason)

    def intercept(self, method, answer):
        def send(*args, **kwargs):
            msg = json.loads(args[2])
            if msg["method"] == method:
                self.requests.append(method)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return self.send(*args, **kwargs)

        self.requests.clear()
        return T.run(send)

    def test_wait_for_midnight_before_first_request(self):
        clock = [datetime(2026, 12, 19, 23, 59, 55, tzinfo=timezone.utc).timestamp()]

        def advance(seconds):
            clock[0] += seconds

        def post(*args, raise_errors, **kwargs):
            self.assertTrue(raise_errors)
            self.assertEqual(TL.now_ts()[:10], "2026-12-20")
            return self.send(*args, **kwargs)

        with (
            patch.object(T.time, "time", side_effect=lambda: clock[0]),
            patch.object(T.time, "sleep", side_effect=advance) as sleep,
            patch.object(TL, "post", side_effect=post),
        ):
            self.assertEqual(H._trial_day(T.run()), "2026-12-20")
        sleep.assert_called_once_with(5)

    def test_daily_runs_only_for_an_open_scan_today_with_time_to_finish(self):
        day = "2026-12-19"
        noon = datetime(2026, 12, 19, 12, tzinfo=timezone.utc).timestamp()
        with (
            tempfile.TemporaryDirectory() as out,
            patch.object(H, "_today", return_value=day),
            patch.object(T.time, "time", return_value=noon) as clock,
            patch.object(T.time, "sleep") as sleep,
            patch.object(TL, "post", side_effect=lambda *a, **kw: self.send(*a, kw["deadline"])) as post,
        ):
            self.assertEqual(daily(out, "2026-12-18"), {})
            self.assertEqual(daily(out, "2026-12-20"), {})
            clock.return_value = noon + 12 * 3600 - 1
            self.assertEqual(daily(out, day), {})
            sleep.assert_not_called()
            post.assert_not_called()
            clock.return_value = noon
            self.assertEqual(H._trial_day(daily(out, day)), day)
            H.update(out, [], {}, date=day)
            post.reset_mock()
            self.assertEqual(daily(out, day), {})
            post.assert_not_called()

    def test_live_run_stops_all_servers_at_midnight_with_or_without_a_date(self):
        midnight = datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp()
        methods = ["initialize", "notifications/initialized", "tools/list", "tools/call", "tools/call"]
        for day, count in product(("2026-12-19", None), range(1, len(methods) + 1)):
            with self.subTest(day=day, after=count), patch.object(T.time, "time", return_value=midnight - 600) as clock:
                self.requests.clear()

                def post(*args, deadline, raise_errors):
                    self.assertTrue(raise_errors)
                    self.assertLess(clock.return_value, midnight)
                    self.assertEqual(deadline, min(clock.return_value + T.REQUEST_SECONDS, midnight))
                    response = self.send(*args, deadline)
                    clock.return_value = midnight if len(self.requests) == count else midnight - 1
                    return response

                with patch.object(TL, "post", side_effect=post) as transport:
                    runs = T.run(day=day)
                self.assertEqual(transport.call_count, count)
                self.assertEqual(self.requests, methods[:count])
                rows = [row for group in runs.values() for row in group["results"]]
                self.assertEqual(len(rows), sum(len(g["tasks"]) for g in self.groups.values()))
                done = max(0, count - 3)
                self.assertTrue(all(row["attempted"] for row in rows[:done]))
                for i, row in enumerate(rows[done:], done):
                    self.assertIs(row["attempted"], False)
                    self.assertIsNone(row["status"])
                    self.assertEqual(row["stopped_at"], methods[count] if i < 2 else "initialize")
                    self.assertNotIn("ms", row)
                    for lang in ("en", "zh"):
                        self.assertIn("UTC", row["reason"][lang])

    def test_connection_timeout_at_midnight_stops_the_run(self):
        midnight = datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp()
        # A delayed error can arrive on the next day, or the midnight timer can fire
        # just before the wall clock ticks over.
        for remaining, finished in [(600, midnight), (1, midnight), (1, midnight - 0.001)]:
            with (
                self.subTest(remaining=remaining, finished=finished),
                patch.object(T.time, "time", return_value=midnight - 600) as clock,
            ):
                self.requests.clear()

                def post(*args, deadline, raise_errors):
                    self.assertTrue(raise_errors)
                    if not self.requests:
                        answer = self.send(*args, deadline)
                        clock.return_value = midnight - remaining
                        return answer
                    self.assertEqual(deadline, min(clock.return_value + T.REQUEST_SECONDS, midnight))
                    clock.return_value = finished
                    raise TL.RequestError(TimeoutError(), sent=False)

                with patch.object(TL, "post", side_effect=post) as transport:
                    runs = T.run(day="2026-12-19")
                self.assertEqual(transport.call_count, 2)
                self.assertTrue(T.complete_run(runs))
                for name, group in runs.items():
                    for row in group["results"]:
                        self.assertIs(row["attempted"], False)
                        self.assertIsNone(row["status"])
                        self.assertEqual(
                            row["stopped_at"], "notifications/initialized" if name == NAME else "initialize"
                        )
                        self.assertEqual(row["reason"], T.DAY_ENDED)

    def test_sent_call_timeout_at_midnight_keeps_attempt_and_stops_the_run(self):
        midnight = datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp()
        for finished in (midnight, midnight - 0.001):
            with (
                self.subTest(finished=finished),
                patch.object(T.time, "time", return_value=midnight - 1) as clock,
                patch.object(T.time, "monotonic", return_value=10) as timer,
            ):
                self.requests.clear()

                def send(*args, deadline):
                    answer = self.send(*args, deadline)
                    if self.requests[-1] == "tools/call":
                        self.assertEqual(deadline, midnight)
                        clock.return_value = finished
                        timer.return_value += 0.875
                        raise TL.RequestError(TimeoutError(), sent=True)
                    return answer

                runs = T.run(send, day="2026-12-19")
                self.assertEqual(self.requests, ["initialize", "notifications/initialized", "tools/list", "tools/call"])
                first, *rest = [row for group in runs.values() for row in group["results"]]
                self.assertIs(first["attempted"], True)
                self.assertEqual(first["status"], "use_failed")
                self.assertEqual(first["stopped_at"], "tools/call")
                self.assertEqual(first["ms"], 875)
                self.assertEqual(first["completed_at"], TL.now_ts(finished))
                self.assertIn("request was sent", first["reason"]["en"])
                self.assertIn("请求已发出", first["reason"]["zh"])
                self.assertEqual(len(rest), sum(len(g["tasks"]) for g in self.groups.values()) - 1)
                for row in rest:
                    self.assertIs(row["attempted"], False)
                    self.assertIsNone(row["status"])
                    self.assertEqual(row["reason"], T.DAY_ENDED)
                    self.assertNotIn("ms", row)
                    self.assertNotIn("completed_at", row)

    def test_deadline_rechecked_after_connection_setup(self):
        conn = Mock()
        with patch.object(T.time, "time", return_value=100) as clock:

            def connect(host):
                clock.return_value = 101
                return conn

            with self.assertRaises(TL.RequestError) as caught:
                TL.post(T.ALLOWED[NAME][0], {}, b"{}", deadline=101, connect=connect, raise_errors=True)
        conn.request.assert_not_called()
        self.assertFalse(caught.exception.sent)
        self.assertIsInstance(caught.exception.error, TimeoutError)

    def test_daily_workflow(self):
        workflows = Path(H.__file__).resolve().parents[1] / ".github/workflows"
        wf = (workflows / "mcp-score.yml").read_text(encoding="utf-8")
        steps = wf.split("      - name: ")
        (run,) = [s for s in steps if "python -m trials " in s]
        (record,) = [s for s in steps if "history.py " in s and "--score-at" in s]
        self.assertIn("if: env.DRY != 'true' && (env.QUICK != 'true' || env.TRIALS_ONLY == 'true')", run)
        self.assertIn('if [ "$TRIALS_ONLY" = true ]; then options=(--replace); fi', run)
        self.assertIn(
            'python -m trials "$RUNNER_TEMP/scores/history" "$SCAN_DAY" "${options[@]}" > "$RUNNER_TEMP/trials.json"',
            run,
        )
        self.assertLess(wf.index('retention.py view ledger "$RUNNER_TEMP/scores"'), wf.index(run))
        self.assertLess(wf.index(run), wf.index(record))
        self.assertIn("if: env.QUICK != 'true'", record)
        self.assertIn('if [ "$DRY" != "true" ]; then trials=(--trials-file "$RUNNER_TEMP/trials.json")', record)
        self.assertIn('history.py "$RUNNER_TEMP/scores/history"', record)
        self.assertIn('"${trials[@]}"', record)
        self.assertLess(
            record.index("--score-at"),
            record.index('retention.py project ledger/history "$RUNNER_TEMP/scores/history"'),
        )
        self.assertLess(record.index("retention.py project"), record.index("history.py verify ledger/history"))
        dry = (workflows / "mcp-score-dryrun.yml").read_text(encoding="utf-8")
        self.assertNotIn("python -m trials", dry)
        self.assertNotIn("--trials", dry)

    def test_non_public_address_stops_before_sending(self):
        with (
            patch.object(TL, "_resolve", return_value=[(None, None, None, None, ("198.18.2.27", 443))]),
            patch.object(TL._socket, "socket", side_effect=AssertionError("unexpected connection")),
        ):
            runs = T.run(lambda *args, **kwargs: TL.post(*args, **kwargs, raise_errors=True))
        for row in runs[NAME]["results"]:
            self.assertFalse(row["attempted"])
            self.assertIn("不属于公网", row["reason"]["zh"])
            self.assertNotIn("198.18", str(row))
        for row in self.intercept("tools/call", TL.NonPublicAddress())[NAME]["results"]:
            self.assertFalse(row["attempted"])
            self.assertEqual(row["stopped_at"], "connect")
            self.assertNotIn("ms", row)

    def test_no_session_and_no_second_page(self):
        def send(url, headers, body, deadline):
            msg = json.loads(body)
            if msg["method"] == "initialize":
                response = self.send(url, headers, body, deadline)
                response.headers.clear()
                return response
            self.assertEqual(headers, {"MCP-Protocol-Version": "2025-06-18"})
            self.requests.append(msg["method"])
            if msg["method"] == "notifications/initialized":
                return TL.Answer(202, {}, b"")
            return reply(2, {"tools": [], "nextCursor": "unused"})

        runs = T.run(send)
        self.assertTrue(T.complete_run(runs))
        reports = T.reports({H._trial_day(runs): runs})
        for name, group in runs.items():
            self.assertTrue(group["connected"])
            self.assertIsNone(group["listed"])
            self.assertTrue(all(not r["attempted"] for r in group["results"]))
            self.assertEqual(reports[name]["latest"]["results"], group["results"])
        self.assertEqual(self.requests, ["initialize", "notifications/initialized", "tools/list"] * 3)

    def test_stop_conditions(self):
        invalid_sid = self.send(
            next(iter(self.groups)),
            {},
            json.dumps({"method": "initialize", "params": {"protocolVersion": TL.LEGACY[0], "capabilities": {}}}),
            1,
        )
        invalid_sid.headers["mcp-session-id"] = "unsafe\r\nvalue"
        for method, value, step, word in [
            ("initialize", TimeoutError(), "initialize", "超时"),
            ("initialize", invalid_sid, "initialize", "标识"),
            ("initialize", reply(1, {"protocolVersion": "unknown"}), "initialize", "版本"),
            ("notifications/initialized", TL.Answer(503, {}, b""), "notifications/initialized", "503"),
            ("tools/list", None, "tools/list", "完整回复"),
            ("tools/list", reply(2, {"tools": []}), "tools/list", "为空"),
            ("tools/list", reply(2, {"tools": [{"name": "microsoft_docs_fetch"}]}), "read_only", "只读"),
            ("tools/list", TL.Answer(200, {"Retry-After": "5"}, reply(2, {"tools": []}).body), "tools/list", "稍后"),
        ]:
            with self.subTest(step=step, word=word):
                group = self.intercept(method, value)[NAME]
                self.assertNotIn("tools/call", self.requests)
                self.assertEqual(self.requests.count(method), 3)
                self.assertEqual(len(group["results"]), 2)
                if method != "tools/list":
                    self.assertIsNone(group["list_ms"])
                    self.assertIsNone(group["list_at"])
                for row in group["results"]:
                    self.assertFalse(row["attempted"])
                    self.assertEqual(row["stopped_at"], step)
                    self.assertNotEqual(row["status"], "use_failed")
                    self.assertNotIn("ms", row)
                    self.assertIn(word, row["reason"]["zh"])
                    self.assertTrue(row["reason"]["en"])
                html = T._run_html(dict(group, date="2026-12-19"), build.T)
                self.assertNotRegex(html, r"未验证|[Nn]ot verified")
                if group["listed"] is None:
                    self.assertIn("没能确认工具是否在清单里", html)
                    self.assertIn("Could not confirm whether the tool is listed", html)
                self.assertIn("没有调用，停在", html)
                self.assertIn("No tool call", html)
                self.assertNotIn("使用失败", html)
                self.assertIn(word, html)
                self.assertNotIn("毫秒", html.split("<ul>")[1])

    def test_busy_does_not_drop_later_questions(self):
        busy = self.intercept("tools/call", TL.Answer(429, {}, b""))
        self.assertTrue(T.complete_run(busy))
        self.assertEqual(H._trials_for_day(busy, H._trial_day(busy)), busy)
        for run in busy.values():
            first, second = run["results"]
            self.assertTrue(first["attempted"])
            self.assertEqual(first["status"], "use_failed")
            self.assertIn("HTTP 429", first["reason"]["en"])
            self.assertFalse(second["attempted"])
            self.assertEqual(second["stopped_at"], "retry_after")
            self.assertNotIn("ms", second)
        self.assertEqual(self.requests.count("tools/call"), 3)
        first, second = self.intercept("tools/call", TL.Answer(403, {}, b""))[NAME]["results"]
        self.assertTrue(first["attempted"])
        self.assertFalse(second["attempted"])
        self.assertEqual(second["stopped_at"], "previous_call")
        self.assertIn("403", second["reason"]["zh"])
        self.assertNotIn("ms", second)

    def failed_exchange(self, phase, error):
        def send(url, headers, body, deadline):
            if json.loads(body)["method"] != "tools/call":
                return self.send(url, headers, body, deadline)
            conn = Mock()
            getattr(conn, phase).side_effect = error
            return TL.post(url, headers, body, deadline=deadline, connect=lambda host: conn, raise_errors=True)

        return T.run(send)[NAME]["results"]

    def test_connection_errors_before_send(self):
        for error in (
            TimeoutError(),
            OSError(errno.ENETUNREACH, "unreachable"),
            socket.gaierror(),
            ssl.SSLError(),
            ssl.SSLCertVerificationError(),
            ConnectionResetError(),
        ):
            with self.subTest(error=error):
                first, second = self.failed_exchange("request", error)
                for row in (first, second):
                    self.assertFalse(row["attempted"])
                    self.assertEqual(row["status"], "connection_failed")
                    self.assertEqual(row["stopped_at"], "connect")
                    self.assertNotIn("ms", row)
                self.assertTrue(TL._is_ts(first["completed_at"]))
                self.assertNotIn("completed_at", second)
        self.assertFalse(self.intercept("tools/call", TimeoutError())[NAME]["results"][0]["attempted"])

    def test_timeout_and_disconnect_after_send(self):
        for error, word in [
            (TimeoutError(), "等待回复超时"),
            (ConnectionResetError(), "连接中断"),
            (ValueError("cut off"), "完整回复"),
        ]:
            with self.subTest(error=error):
                first, second = self.failed_exchange("getresponse", error)
                self.assertTrue(first["attempted"])
                self.assertEqual(first["status"], "use_failed")
                self.assertEqual(first["stopped_at"], "tools/call")
                self.assertIn(word, first["reason"]["zh"])
                self.assertGreaterEqual(first["ms"], 0)
                self.assertTrue(TL._is_ts(first["completed_at"]))
                self.assertFalse(second["attempted"])
                self.assertEqual(second["stopped_at"], "previous_call")
                self.assertNotIn("ms", second)
                self.assertNotIn("completed_at", second)

    def test_mixed_content(self):
        task = T.exercises()[NAME]["tasks"][0]
        a, b = task["contains_all"]
        link = {"type": "resource_link", "uri": "https://example.org/", "name": b}
        text = {"type": "text", "text": a}
        extra = [
            {"type": "resource", "resource": {"uri": "file:///unused", "text": b}},
            {"type": "image", "data": "YQ==", "mimeType": "image/png"},
            {"type": "audio", "data": "YQ==", "mimeType": "audio/wav"},
        ]
        mixed = [text, link, *extra, {"type": "text", "text": b}]
        with patch.object(TL, "post", side_effect=AssertionError("unexpected request")):
            self.assertEqual(T._judge(reply(3, {"content": mixed}), 3, task)[0], "passed")
            self.assertEqual(T._judge(reply(3, {"content": mixed[:-1]}), 3, task)[0], "wrong_answer")
            for bad in [
                {"type": "text", "text": 2},
                dict(text, annotations=[]),
                dict(text, _meta=[]),
                {"type": "image"},
                dict(extra[1], data="!"),
                {"type": "resource_link"},
                {},
                None,
            ]:
                self.assertEqual(T._judge(reply(3, {"content": mixed + [bad]}), 3, task)[0], "use_failed")
        for bad in [
            reply(4, {"content": mixed}),
            reply(3, {}),
            reply(3, {"content": "VSTest"}),
            reply(3, {"content": mixed, "isError": 0}),
            reply(3, {"content": mixed, "cacheScope": "private"}),
        ]:
            self.assertEqual(T._judge(bad, 3, task)[0], "use_failed")
        self.assertIn("工具返回错误", T._judge(reply(3, {"isError": True}), 3, task)[1]["zh"])

    def test_snapshot_date(self):
        today = datetime.now(timezone.utc).date()
        previous = (today - timedelta(days=1)).isoformat()
        data = T.run(self.send)
        with tempfile.TemporaryDirectory() as out:
            path = Path(out, "history")
            for day in [previous, (today + timedelta(days=1)).isoformat()]:
                result = subprocess.run(
                    [sys.executable, H.__file__, str(path), "missing", "missing", "--trials", "--date", day],
                    capture_output=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"--trials", result.stderr)
                with self.assertRaises(ValueError):
                    H.update(path, [], {}, date=day, run_trials=True)
            self.assertFalse(path.exists())
            path.mkdir()
            with self.assertRaises(ValueError):
                H.commit(path, previous, "1", {}, [], None, data)
            self.assertFalse(list(path.iterdir()))
            with (
                patch.object(H, "_today", side_effect=[previous, today.isoformat()]),
                patch.object(T, "run", return_value=data),
            ):
                line = H.update(path, [], {}, run_trials=True)
            self.assertEqual(line["date"], today.isoformat())
            self.assertFalse((path / "snapshots" / (previous + ".json.gz")).exists())
            self.assertEqual(H.verify(path), [])
            data[NAME]["results"][0]["at"] = previous + "T23:59:59Z"
            with patch.object(T, "run", return_value=data), self.assertRaises(ValueError):
                H.update(Path(out, "mixed"), [], {}, run_trials=True)
            self.assertFalse(list(Path(out, "mixed/snapshots").iterdir()))

    def test_last_call_finishes_after_midnight(self):
        start = datetime(2026, 12, 19, 23, 59, 59, tzinfo=timezone.utc).timestamp()
        clock = [start]

        def send(url, headers, body, deadline):
            response = self.send(url, headers, body, deadline)
            if url == T.ALLOWED["dev.svelte/mcp"][0] and json.loads(body).get("id") == 4:
                clock[0] += 4
            return response

        with patch.object(T.time, "time", side_effect=lambda: clock[0]):
            data = T.run(send)
        last = data["dev.svelte/mcp"]["results"][-1]
        self.assertEqual(last["at"], "2026-12-19T23:59:59Z")
        self.assertEqual(last["completed_at"], "2026-12-20T00:00:03Z")
        with tempfile.TemporaryDirectory() as out:
            with (
                patch.object(T, "run", return_value=data),
                patch.object(H, "_today", return_value="2026-12-19"),
                self.assertRaisesRegex(ValueError, "one UTC date"),
            ):
                H.update(out, [], {}, run_trials=True)
            with self.assertRaisesRegex(ValueError, "one UTC date"):
                H.commit(out, "2026-12-19", "1", {}, [], None, data)
            self.assertFalse(any(p.is_file() for p in Path(out).rglob("*")))
            with patch.object(T, "run", return_value=data), patch.object(H, "_today", return_value="2026-12-19"):
                H.update(out, [], {}, date="2026-12-19", run_trials=True)
            self.assertNotIn("trials", H._read_gz(Path(out, "snapshots/2026-12-19.json.gz")))
            self.assertEqual(H.verify(out), [])
        del last["completed_at"]
        with self.assertRaisesRegex(ValueError, "one UTC date"):
            H._trial_day(data)

    def test_file_dates_do_not_move_the_scan_or_change_scores(self):
        day, other = "2026-12-19", "2026-12-20"
        with patch.object(T.time, "time", return_value=datetime.fromisoformat(day + "T10:00:00Z").timestamp()):
            runs = T.run(self.send)
            early = self.intercept("notifications/initialized", TimeoutError())
            listing = self.intercept("tools/list", TimeoutError())
            calling = self.intercept("tools/call", TimeoutError())
        raw = json.dumps(runs)
        with tempfile.TemporaryDirectory() as out, patch.object(T, "run", side_effect=AssertionError("live call")):
            root = Path(out)
            source = root / "trials.json"
            reg = [{"server": {"name": NAME, "version": "1.0.0"}}]
            sig = {NAME: {"packages": []}}
            score_at = datetime(2026, 12, 20, 0, 5, tzinfo=timezone.utc)
            H.update(root / "base", reg, sig, date=day, now=score_at)
            snap = Path("snapshots", day + ".json.gz")
            baseline = H._read_gz(root / "base" / snap)
            self.assertIn(NAME, baseline["servers"])
            cases = {"missing": None, "broken": "{", "empty": "{}", "wrong": raw.replace(day, other)}
            self.assertIsNone(early[NAME]["list_at"])
            self.assertIsNone(listing[NAME]["list_ms"])
            self.assertFalse(listing[NAME]["connected"])
            self.assertEqual(listing[NAME]["results"][0]["stopped_at"], "tools/list")
            self.assertNotIn("completed_at", calling[NAME]["results"][1])
            for valid in (early, listing, calling):
                valid_file = root / "valid.json"
                valid_file.write_text(json.dumps(valid), encoding="utf-8")
                self.assertEqual(H._file_trials(valid_file, day), valid)
            listing[NAME]["list_at"] = None
            cases["null_list_before_send"] = json.dumps(listing)
            del listing[NAME]["list_at"]
            cases["missing_list_before_send"] = json.dumps(listing)
            del calling[NAME]["results"][0]["completed_at"]
            cases["missing_connect_completion"] = json.dumps(calling)
            for field in ("list_at", "at", "completed_at"):
                changed = json.loads(raw)
                group = changed[NAME]
                row = group if field == "list_at" else group["results"][-1]
                row[field] = other + "T00:00:01Z"
                cases[field] = json.dumps(changed)
                del row[field]
                cases["missing_" + field] = json.dumps(changed)
            for key, value in cases.items():
                with self.subTest(key=key):
                    if value is not None:
                        source.write_text(value, encoding="utf-8")
                    history = root / key
                    line = H.update(history, reg, sig, date=day, now=score_at, trials_file=source)
                    self.assertEqual(line["date"], day)
                    self.assertEqual(H._read_gz(history / snap), baseline)
                    self.assertEqual(H.verify(history), [])
                    self.assertEqual(H._read_gz(history / "changes.json.gz")["date"], day)

    def test_file_cli_and_projection(self):
        day, after = "2026-12-19", "2026-12-20T00:05:00Z"
        with tempfile.TemporaryDirectory() as out:
            root = Path(out)
            work, public = root / "scores/history", root / "ledger/history"
            source, registry, signals = (root / name for name in ("trials.json", "registry.json", "signals.json"))
            registry.write_text(json.dumps([{"server": {"name": NAME, "version": "1.0.0"}}]), encoding="utf-8")
            signals.write_text("{}", encoding="utf-8")
            with patch.object(T.time, "time", return_value=datetime.fromisoformat(day + "T23:30:00Z").timestamp()):
                runs = T.run(self.send)
            source.write_text(json.dumps(runs), encoding="utf-8")
            for date in (day, "2026-12-20"):
                subprocess.run(
                    [
                        sys.executable,
                        H.__file__,
                        work,
                        registry,
                        signals,
                        "--date",
                        date,
                        "--score-at",
                        after,
                        "--trials-file",
                        source,
                    ],
                    check=True,
                    capture_output=True,
                )
                retention.project(work, public)
                snap = Path("snapshots", date + ".json.gz")
                self.assertEqual((public / snap).read_bytes(), (work / snap).read_bytes())
                doc = H._read_gz(public / snap)
                if date == day:
                    self.assertEqual(doc["trials"], runs)
                else:
                    self.assertNotIn("trials", doc)
                    build.main(str(registry), str(signals), out, False, history_dir=public)
                    result = json.loads((root / "mcp/api" / (NAME + ".json")).read_bytes())
                    self.assertIsNone(result["trial"])
                    self.assertEqual(
                        result["trial_note"],
                        {
                            "en": "In the public exercise list; first results are not out yet",
                            "zh": "在公开练习名单里，首次结果还没出来",
                        },
                    )
                self.assertEqual(H.verify(public), [])

    def test_missing_questions_and_unattributed_times(self):
        group = T.run(self.send)[NAME]
        day = group["results"][0]["at"][:10]
        first, second = group["results"]
        for tasks, results in [
            (group["tasks"], [second]),
            (group["tasks"][1:], [second]),
            (group["tasks"][1:], [first, second]),
            ([], []),
        ]:
            with self.subTest(tasks=tasks, results=results):
                partial = dict(group, tasks=tasks, results=results)
                report = T.reports({day: {NAME: partial}})[NAME]
                self.assertNotIn("98765", json.dumps(report))
                self.assertEqual(report["latest"]["tasks"], group["tasks"])
                for html in (T._run_html(dict(partial, date=day), build.T), T.card_html(report, build.T, "Test")):
                    self.assertLess(html.index("learn-build"), html.index("learn-test"))
                    row = html.split("<li>")[1].split("</li>")[0]
                    for text in ("Not verified", "未验证", "dotnet build"):
                        self.assertIn(text, row)
                    for text in ("98765", "毫秒", " ms", "没有调用", "Passed"):
                        self.assertNotIn(text, row)
                    if results:
                        self.assertIn("did not include all the required phrases", html)
                        self.assertIn("回答没包含全部指定原文", html)

    def test_list_state_is_checked_with_or_without_results(self):
        runs = T.run(self.send)
        group = runs[NAME]
        day = group["list_at"][:10]
        for count, fields in product(
            range(3),
            [
                dict(connected=False, listed=True, list_ms=120),
                dict(connected=False, listed=False),
                dict(list_at=None),
                dict(list_ms=None),
                dict(list_at="2000-01-01T00:00:00Z"),
            ],
        ):
            with self.subTest(count=count, fields=fields):
                invalid = dict(group, results=group["results"][:count], **fields)
                self.assertIsNone(T.reports({day: {NAME: invalid}})[NAME])
                if count == 2:
                    self.assertIsNone(H._trials_for_day({**runs, NAME: invalid}, day))
        for listed in (False, None):
            invalid = dict(group, listed=listed)
            self.assertIsNone(T.reports({day: {NAME: invalid}})[NAME])

    def test_empty_results_keep_consistent_list_states(self):
        group = T.run(self.send)[NAME]
        day = group["list_at"][:10]
        for fields in [
            dict(connected=False, listed=None, list_at=None, list_ms=None),
            dict(connected=False, listed=None, list_ms=None),
            dict(connected=False, listed=None),
            dict(listed=None),
            dict(listed=False, list_ms=0),
            dict(listed=True),
        ]:
            with self.subTest(fields=fields):
                partial = dict(group, results=[], **fields)
                report = T.reports({day: {NAME: partial}})[NAME]
                self.assertEqual(report["latest"], dict(partial, date=day))
                html = T.card_html(report, build.T, "Test")
                for word in ("Not verified", "未验证"):
                    self.assertEqual(html.count(word), 2)
                del partial["results"]
                self.assertEqual(T.reports({day: {NAME: partial}})[NAME], report)

    def test_unread_list_cannot_say_whether_a_tool_was_listed(self):
        group = T.run(self.send)[NAME]
        for listed in (True, False):
            run = dict(group, connected=False, listed=listed, results=[], date=group["list_at"][:10])
            html = T._run_html(run, build.T)
            self.assertEqual(html, build.T(*T.WORDING["unconfirmed"]))

    def test_bad_evidence_is_not_a_missing_question(self):
        group = T.run(self.send)[NAME]
        first, second = group["results"]
        day = first["at"][:10]
        for rows in (
            [first, first, second],
            [dict(first, attempted=None, ms=98765), second],
            [dict(id=first["id"], at=first["at"], status="passed", ms=98765), second],
        ):
            self.assertIsNone(T.reports({day: {NAME: dict(group, results=rows)}})[NAME])

    def test_calendar_days_and_changed_rules(self):
        today = datetime.now(timezone.utc).date()
        group = T.run(self.send)[NAME]
        days = {}
        for d in [0, 2, 6, 7, 8]:
            day = (today - timedelta(days=d)).isoformat()
            days[day] = {NAME: json.loads(json.dumps(group).replace(group["list_at"][:10], day))}
        earlier = list(days)[1]
        days[earlier][NAME]["tasks"][0]["contains_all"] = ["different"]
        report = T.reports(days, today)[NAME]
        self.assertEqual(report["latest"]["date"], today.isoformat())
        self.assertEqual([r["date"] for r in report["last_7d"]], list(days)[:3])
        self.assertEqual(report["last_7d"][1]["results"], days[earlier][NAME]["results"][1:])
        self.assertEqual(T.reports(days, today + timedelta(days=8))[NAME]["last_7d"], [])

    def test_unconfirmed_latest_run_never_uses_an_older_or_another_tools_results(self):
        runs = T.run(self.send)
        today = datetime.now(timezone.utc).date()
        yesterday = (today - timedelta(days=1)).isoformat()
        previous = json.loads(json.dumps(runs).replace(today.isoformat(), yesterday))
        self.assertEqual(T.reports({yesterday: previous}, today)[NAME]["latest"]["date"], yesterday)
        with tempfile.TemporaryDirectory() as out:
            registry = Path(out, "registry.json")
            registry.write_text(json.dumps([{"server": {"name": NAME, "version": "1.0.0"}}]))
            for invalid in (
                runs["dev.svelte/mcp"],
                dict(runs[NAME], listed="yes"),
                dict(runs[NAME], connected=False, listed=True, list_ms=120, results=[]),
                {},
                None,
            ):
                days = {today.isoformat(): {NAME: invalid}, yesterday: previous}
                reports = T.reports(days, today)
                self.assertIsNone(reports[NAME])
                with patch.object(T, "reports", return_value=reports):
                    build.main(str(registry), str(Path(out, "missing.json")), out, False)
                data = json.loads(Path(out, "mcp/api", NAME + ".json").read_bytes())
                self.assertIsNone(data["trial"])
                self.assertEqual(data["trial_status"], "unconfirmed")
                self.assertEqual(
                    data["trial_note"],
                    {
                        "en": "Public exercise results could not be confirmed right now",
                        "zh": "暂时无法确认公开练习结果",
                    },
                )
                for lang, note in data["trial_note"].items():
                    self.assertEqual(build.call_clause(dict(data, score=100), lang), "")
                    for page in ["mcp/try", "mcp/s/" + NAME]:
                        html = Path(out, page, "index.html").read_text(encoding="utf-8")
                        self.assertIn(note, html)
                        self.assertNotIn("learn-build", html)
                        self.assertNotIn("first results are not out yet", html)
                        self.assertNotIn("首次结果还没出来", html)

    def test_outside_exercise_list(self):
        with tempfile.TemporaryDirectory() as out:
            name = "io.github.demo/example"
            registry = Path(out, "registry.json")
            registry.write_text(json.dumps([{"server": {"name": name, "version": "1.0.0"}}]))
            build.main(str(registry), str(Path(out, "missing.json")), out, False)
            data = json.loads(Path(out, "mcp/api", name + ".json").read_bytes())
            self.assertIsNone(data["trial"])
            self.assertFalse(data.get("trial_note"))
            html = Path(out, "mcp/s", name, "index.html").read_text(encoding="utf-8")
            for word in ("未验证", "Not verified", "首次结果还没出来", "first results are not out yet", "mcp/try/"):
                self.assertNotIn(word, html)

    def test_snapshot_and_site(self):
        with tempfile.TemporaryDirectory() as out:
            history = Path(out, "history")
            reg = [{"server": {"name": NAME, "version": "1.0.0"}}]
            registry = Path(out, "registry.json")
            registry.write_text(json.dumps(reg))

            def generate(hdir):
                build.main(str(registry), str(Path(out, "missing.json")), out, False, history_dir=hdir)
                return json.loads(Path(out, "mcp/api", NAME + ".json").read_text(encoding="utf-8"))

            baseline = generate(None)
            self.assertIsNone(baseline.pop("trial"))
            self.assertEqual(
                baseline.pop("trial_note"),
                {
                    "en": "In the public exercise list; first results are not out yet",
                    "zh": "在公开练习名单里，首次结果还没出来",
                },
            )
            for page in ["mcp/try", "mcp/s/" + NAME]:
                html = Path(out, page, "index.html").read_text(encoding="utf-8")
                self.assertIn("首次结果还没出来", html)
                self.assertIn("first results are not out yet", html)
                self.assertNotIn("未验证", html)
                self.assertNotIn("Not verified", html)
            with patch.object(T, "run", return_value=T.run(self.send)) as run:
                work = Path(out, "scores/history")
                H.update(work, reg, {}, run_trials=True)
                self.assertTrue(H.update(work, reg, {}, run_trials=True)["skipped"])
                run.assert_called_once()
            retention.project(work, history)
            self.assertEqual(H.verify(history), [])
            data = generate(history)
            report = data.pop("trial")
            self.assertEqual(report["latest"]["results"][0]["status"], "passed")
            self.assertIn("第 1 题通过，第 2 题回答没包含全部指定原文", T.clause(report, "zh"))
            self.assertIn(
                "question 1 passed and the answer to question 2 did not include all the required phrases",
                build.call_clause(dict(data, score=90, trial=report), "en"),
            )
            self.assertEqual(data, baseline)
            for path in ["mcp/try", "mcp/s/" + NAME]:
                html = Path(out, path, "index.html").read_text(encoding="utf-8")
                for word in [
                    "试一试",
                    "Try it",
                    "learn-build",
                    "通过",
                    "did not include all the required phrases",
                    "回答没包含全部指定原文",
                    "毫秒",
                    "microsoft_docs_fetch",
                ]:
                    self.assertIn(word, html)
                self.assertNotIn("PRIVATE RESPONSE", html)
            snap = next((history / "snapshots").glob("*.gz"))
            key = Ed25519PrivateKey.generate()
            secret = base64.b64encode(key.private_bytes_raw()).decode()
            with patch.dict(os.environ, SYNTHFIDE_SIGNING_KEY=secret):
                archive.append(Path(out), "ab" * 20)
            manifest = next(Path(out, "archive").glob("*.json"))
            key.public_key().verify(manifest.with_suffix(".json.sig").read_bytes(), manifest.read_bytes())
            self.assertEqual(
                json.loads(manifest.read_bytes())["files"]["snapshots/" + snap.name],
                hashlib.sha256(snap.read_bytes()).hexdigest(),
            )
            raw = gzip.decompress(snap.read_bytes())
            self.assertIn(NAME, json.loads(raw)["trials"])
            snap.write_bytes(gzip.compress(raw.replace(b'"wrong_answer"', b'"passed"')))
            self.assertTrue(any("snapshot hash differs" in x for x in H.verify(history)))
