import gzip
import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import due
import completion as C
import publication as P


class Daily(unittest.TestCase):
    @patch.object(due, "read_marker")
    @patch.object(due, "pending", return_value=False)
    def test_completed_or_missing(self, pending, read):
        for marker, expected in [("", "true"), ('{"day":"2026-12-19"}', "true"), ('{"day":"2026-12-20"}', "false")]:
            read.return_value = marker
            self.assertEqual(due.check("a/b", "2026-12-20"), "run=" + expected)

    @patch.object(due, "read_marker")
    def test_wait_when_uncertain(self, read):
        for marker in [None, "bad", '{"day":"2026-02-31"}', '{"day":"2026-12-21"}']:
            read.return_value = marker
            with self.assertRaises(SystemExit):
                due.check("a/b", "2026-12-20")

    def test_persistent_damage_has_a_distinct_repair_message(self):
        import base64
        from subprocess import CompletedProcess

        for data in [b"", b"bad", b"\xff", b'{"day":"2026-02-31"}']:
            response = CompletedProcess([], 0, base64.b64encode(data).decode(), "")
            with self.assertRaisesRegex(SystemExit, "修复每日记录"):
                due.read_marker("a/b", run=lambda *a, **kw: response, wait=0, strict=True)
        with patch.object(due, "read_marker", return_value=None), self.assertRaisesRegex(SystemExit, "稍后重试"):
            due.check("a/b", "2026-12-20")
        with (
            patch.object(due, "read_marker", return_value='{"day":"2026-12-21"}'),
            self.assertRaisesRegex(SystemExit, "修复"),
        ):
            due.check("a/b", "2026-12-20")


class Completion(unittest.TestCase):
    day = "2026-12-20"
    raw = b'{"day":"2026-12-20","run":42,"attempt":2}'
    old = (b'{"day":"2026-12-19"}', "old")
    rebuild = b'{"day":"2026-12-20","producers":{"settle":{"run":42,"attempt":2}}}'

    @patch.object(C.time, "sleep")
    @patch.object(C, "api")
    @patch.object(C, "remote")
    def test_lost_response_and_stale_read_retry_with_current_version(self, remote, api, sleep):
        remote.side_effect = [self.old, self.old, (self.old[0], "updated"), (self.raw, "new")]
        api.side_effect = [OSError(), OSError()]
        C.save("a/b", self.raw, self.day)
        self.assertEqual([c.args[2]["sha"] for c in api.call_args_list], ["old", "updated"])
        self.assertEqual(remote.call_count, 4)
        sleep.assert_called_once()

    @patch.object(C.time, "sleep")
    @patch.object(C, "api")
    @patch.object(C, "remote")
    def test_wrong_run_same_day_never_confirms_a_write(self, remote, api, sleep):
        remote.side_effect = [self.old, (self.raw.replace(b"42", b"43"), "other")] * 3
        with self.assertRaisesRegex(SystemExit, "未能确认保存"):
            C.save("a/b", self.raw, self.day)
        self.assertEqual(api.call_count, 3)

    @patch.object(C, "api")
    @patch.object(C, "remote")
    def test_no_overwrite_of_newer_day_or_repeat_save(self, remote, api):
        remote.return_value = self.raw, "new"
        C.save("a/b", self.raw, self.day)
        with self.assertRaises(SystemExit):
            C.save("a/b", self.old[0], self.day, repair=True)
        api.assert_not_called()

    @patch.object(due, "read_marker", return_value=old[0])
    @patch.object(C, "remote", return_value=(rebuild, "version"))
    @patch.object(C, "api")
    def test_finished_checks_block_rescan_even_when_save_failed(self, api, remote, read):
        info = dict(
            id=42,
            run_attempt=2,
            path=".github/workflows/mcp-score.yml",
            head_branch="main",
            head_repository={"full_name": "a/b"},
            status="completed",
            event="schedule",
            display_title="MCP Transparency Score (full)",
        )
        step = dict(name=C.CONFIRM, conclusion="success", completed_at="2026-12-20T05:00:00Z")
        jobs = {"jobs": [{"name": "settle", "steps": [step]}]}
        api.side_effect = [info, jobs, info, jobs, OSError()]
        with self.assertRaisesRegex(SystemExit, "修复"):
            due.check("a/b", self.day)
        self.assertIn("/42/attempts/2/jobs", api.call_args.args[1])
        step["conclusion"] = "skipped"
        self.assertEqual(due.check("a/b", self.day), "run=true")
        with self.assertRaisesRegex(SystemExit, "稍后重试"):
            due.check("a/b", self.day)

    @patch.object(C.time, "sleep")
    @patch.object(C, "api", side_effect=OSError())
    @patch.object(C, "remote", return_value=old)
    @patch.object(due, "read_marker", return_value=old[0])
    def test_lost_save_and_damaged_scan_never_rescan(self, read, remote, api, sleep):
        with self.assertRaisesRegex(SystemExit, "Save not confirmed"):
            C.save("a/b", self.raw, self.day)
        for raw in (
            b"",
            b"bad",
            b"{}",
            self.old[0],
            self.rebuild.replace(b"42", b"0"),
            self.rebuild.replace(b"12-20", b"12-21"),
        ):
            remote.return_value = raw, "version"
            with self.subTest(raw=raw), self.assertRaisesRegex(SystemExit, "Repair"):
                due.check("a/b", self.day)
        remote.return_value = None, None
        self.assertEqual(due.check("a/b", self.day), "run=true")
        self.assertEqual(api.call_count, 3)

        files = snapshot(self.day, 42)
        raw = files["rebuild.json"].replace(b'"day":"2026-12-20"', b'"day":"2026-12-19"')
        remote.return_value = raw, "version"
        with patch.object(C, "historical", side_effect=lambda repo, ref, name: files[name]):
            with self.assertRaisesRegex(SystemExit, "Repair"):
                due.check("a/b", self.day)

    @patch.object(due, "read_marker", return_value=old[0])
    def test_only_bound_history_allows_scan(self, read):
        files = snapshot("2026-12-19", 42)
        with (
            patch.object(C, "remote", return_value=(files["rebuild.json"], "v")),
            patch.object(C, "historical", side_effect=lambda repo, ref, name: files[name]) as fetch,
        ):
            self.assertEqual(due.check("a/b", self.day), "run=true")
            files["history/snapshots/2026-12-19.json.gz"] += b" "
            with self.assertRaisesRegex(SystemExit, "Repair"):
                due.check("a/b", self.day)
            fetch.side_effect = OSError()
            with self.assertRaisesRegex(SystemExit, "Try again"):
                due.check("a/b", self.day)


class LostReads(unittest.TestCase):
    @patch.object(C.time, "sleep")
    def test_a_lost_read_is_tried_again_and_a_write_is_sent_once(self, sleep):
        from subprocess import CompletedProcess, TimeoutExpired

        lost, found = CompletedProcess([], 1, "", "HTTP 502"), CompletedProcess([], 0, '{"id": 1}', "")
        with patch.object(C.subprocess, "run", side_effect=[lost, TimeoutExpired("gh", 30), found]):
            self.assertEqual(C.api("a/b", "x"), {"id": 1})
        with patch.object(C.subprocess, "run", return_value=lost) as run:
            with self.assertRaises(OSError):
                C.api("a/b", "x")
            self.assertEqual(run.call_count, 3)
            run.reset_mock()
            with self.assertRaises(OSError):
                C.api("a/b", "x", {"content": ""})
            run.assert_called_once()
        with patch.object(C.subprocess, "run", return_value=CompletedProcess([], 1, "", "HTTP 404")) as run:
            self.assertIsNone(C.api("a/b", "x", missing=True))
            run.assert_called_once()


class CompressedFiles(unittest.TestCase):
    """The real gh stops with "transform: short source buffer" when a compressed file is its raw output."""

    def test_large_and_small_files_arrive_whole_as_text(self):
        import base64
        from subprocess import CompletedProcess

        data = {"small": gzip.compress(b"a"), "large": gzip.compress(bytes(range(256)) * 9)}

        def gh(cmd, **options):
            self.assertNotIn("raw", " ".join(cmd[3:]))
            self.assertTrue(options["text"])
            path = cmd[2]
            blob = "git/blobs/" in path
            name = next(n for n in data if n in path)
            whole = blob or name == "small"
            return CompletedProcess(
                cmd,
                0,
                json.dumps(
                    {
                        "sha": "sha-" + name,
                        "size": len(data[name]) + self.lost,
                        "encoding": "base64" if whole else "none",
                        "content": base64.encodebytes(data[name]).decode() if whole else "",
                    }
                ),
                "",
            )

        self.lost = 0
        with patch.object(C.subprocess, "run", side_effect=gh):
            for name, raw in data.items():
                self.assertEqual(C.historical("a/b", "mcp-data", name), raw)
            self.lost = 1
            with self.assertRaises(OSError):
                C.historical("a/b", "mcp-data", "large")


def snapshot(day, run):
    files = {name: "a" * 64 for name in P.INPUTS[:2]}
    raw = P.V.encode(
        dict(
            day=day,
            rules=P.score.RULES_VERSION,
            files=files,
            score_at=day + "T01:00:00Z",
            producers=P.sources(run, 2, {"registry": 1, "scan": 1}, files),
        )
    )
    data = gzip.compress(P.V.encode({"inputs_sha256": P.V.digest(raw)}))
    chain = P.V.encode(
        dict(
            date=day,
            rules=P.score.RULES_VERSION,
            revision="a" * 40,
            previous_sha256=None,
            key_sha256=None,
            files={name: P.V.digest(data) for name in P.V.paths(day)},
        )
    )
    return {"rebuild.json": raw, "archive/chain.jsonl": chain, f"history/snapshots/{day}.json.gz": data}


class Repair(unittest.TestCase):
    today = "2026-12-20"

    def setUp(self):
        self.history = {"B": snapshot(self.today, 43), "A": snapshot("2026-12-19", 42)}
        self.files = dict(self.history["B"])
        self.files[C.MARKER] = b"bad"
        self.writes = []
        self.override = {}
        self.enterContext(patch.object(C, "historical", side_effect=lambda repo, ref, path: self.history[ref][path]))
        self.enterContext(patch.object(C, "remote", side_effect=lambda repo, name: (self.files[name], "v")))
        self.enterContext(patch.object(C, "api", side_effect=self.api))
        self.enterContext(patch.object(due, "read_marker", side_effect=lambda *a, **kw: self.files[C.MARKER]))

    def api(self, repo, path, body=None):
        if path.startswith("commits?sha=mcp-data&path=rebuild.json&"):
            return [{"sha": ref} for ref in self.history]
        if body:
            name = path.split("/")[1]
            self.writes.append(name)
            self.files[name] = C.base64.b64decode(body["content"])
            return
        run = int(path.split("/")[2])
        if "/jobs?" in path:
            step = dict(
                name=C.CONFIRM, conclusion="success" if run == 42 else "skipped", completed_at="2026-12-19T05:00:00Z"
            )
            return {"jobs": [dict(name="settle", steps=[step])]}
        return (
            dict(
                id=run,
                run_attempt=2,
                path=".github/workflows/mcp-score.yml",
                head_branch="main",
                head_repository={"full_name": repo},
                status="completed",
                event="schedule",
                display_title="MCP Transparency Score (full)",
            )
            | self.override
        )

    def test_repair_A_after_incomplete_B(self):
        with self.assertRaisesRegex(SystemExit, "Repair"):
            due.check("a/b", self.today)
        for number in ("43", "41"):
            with self.assertRaises(SystemExit):
                C.recover("a/b", number, self.today)
        self.assertFalse(self.writes)
        C.recover("a/b", "42", self.today)
        self.assertEqual(self.writes, [C.MARKER])
        self.assertEqual(
            json.loads(self.files[C.MARKER]),
            dict(day="2026-12-19", run=42, attempt=2, completed_by=42, finished_at="2026-12-19T05:00:00Z"),
        )
        self.assertEqual(due.check("a/b", self.today), "run=true")

    def test_reject_wrong_origin_and_changed_snapshot(self):
        for self.override in (
            dict(id=43),
            dict(run_attempt=1),
            dict(head_branch="other"),
            dict(head_repository={"full_name": "x/y"}),
            dict(path="other"),
        ):
            with self.assertRaises(SystemExit):
                C.recover("a/b", "42", self.today)
        self.override = {}
        self.history["A"]["rebuild.json"] += b" "
        with self.assertRaises(SystemExit):
            C.recover("a/b", "42", self.today)
        self.assertFalse(self.writes)

    def test_repaired_success_still_blocks_same_day(self):
        self.today = "2026-12-19"
        self.files.update(self.history["A"])
        self.history = {"A": self.history["A"]}
        C.recover("a/b", "42", self.today)
        self.assertEqual(due.check("a/b", self.today), "run=false")

    def test_restore_damaged_inputs_without_rolling_back_B(self):
        self.files["rebuild.json"] = b"bad"
        self.history = {"broken": {"rebuild.json": b"bad"}, **self.history}
        with patch.object(Path, "read_bytes", lambda path: self.files[path.relative_to("ledger").as_posix()]):
            C.recover("a/b", "42", self.today)
        self.assertEqual(self.files["rebuild.json"], self.history["B"]["rebuild.json"])
        self.assertEqual(due.check("a/b", self.today), "run=true")
