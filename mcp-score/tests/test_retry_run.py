import subprocess
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import retry_run as R

ROOT = Path(__file__).resolve().parents[2]
DAY = "2026-12-23"
BROKEN = "GitHub Actions has encountered an internal error when running your job."
OWN = "Process completed with exit code 1."


class Retry(unittest.TestCase):
    def go(self, jobs=None, newer=(), **changes):
        run = (
            dict(
                id=42,
                path=R.PATH,
                head_branch="main",
                display_title=R.TITLE,
                status="completed",
                conclusion="failure",
                run_attempt=1,
                created_at=DAY + "T03:17:43Z",
            )
            | changes
        )
        jobs = jobs or [("scan", "success", ""), ("settle", "cancelled", BROKEN)]

        def get(path):
            if "/annotations" in path:
                size = int(path.split("per_page=")[1])  # GitHub lists 30 unless asked for more
                note = jobs[int(path.split("/")[-2])][2]
                return [{"message": n} for n in note.split("|") if n][:size]
            if "/jobs?" in path:
                self.assertIn(f"/attempts/{run['run_attempt']}/", path)
                return {"jobs": [dict(id=i, name=n, conclusion=c) for i, (n, c, _) in enumerate(jobs)]}
            if "/workflows/" in path:
                return {"workflow_runs": [run, *newer]}
            return run

        started = []
        self.assertEqual(R.main("a/b", "42", DAY, get, started.append), bool(started))
        return started

    def test_githubs_own_error_restarts_only_the_last_job(self):
        self.assertEqual(self.go(), ["repos/a/b/actions/jobs/1/rerun"])
        self.assertTrue(self.go(run_attempt=2))
        self.assertTrue(self.go([("tools", "failure", OWN), ("scan", "success", ""), ("settle", "failure", BROKEN)]))

    def test_our_own_failures_stay_failed(self):
        for jobs in (
            [("scan", "success", ""), ("settle", "failure", OWN)],
            [("scan", "success", ""), ("settle", "failure", "")],
            [("scan", "success", ""), ("settle", "failure", OWN + "|" + BROKEN)],
            [("scan", "success", ""), ("settle", "failure", "|".join([BROKEN, *["note"] * 29, OWN]))],
            [("scan", "success", ""), ("settle", "failure", "|".join([BROKEN, *["note"] * 99, OWN]))],
            [("scan", "success", ""), ("osv", "failure", OWN), ("settle", "failure", BROKEN)],
            [("scan", "success", "")],
        ):
            with self.subTest(jobs=jobs):
                self.assertFalse(self.go(jobs))

    def test_an_unfinished_scan_is_never_started_again(self):
        for jobs in (
            [("registry", "failure", BROKEN), ("scan", "skipped", ""), ("settle", "skipped", "")],
            [("scan", "failure", BROKEN), ("settle", "failure", BROKEN)],
            [("scan", "skipped", ""), ("settle", "failure", BROKEN)],
        ):
            with self.subTest(jobs=jobs):
                self.assertFalse(self.go(jobs))

    @patch.object(R.time, "sleep")
    @patch.dict(R.os.environ, RERUN_TOKEN="start", GH_TOKEN="read")
    def test_a_lost_read_is_tried_again_and_the_start_is_sent_once(self, sleep):
        lost = subprocess.CalledProcessError(1, "gh")
        found = subprocess.CompletedProcess([], 0, '{"id": 1}', "")
        with patch.object(R.subprocess, "run", side_effect=[lost, subprocess.TimeoutExpired("gh", 60), found]) as run:
            self.assertEqual(R.gh("x"), {"id": 1})
            self.assertEqual(run.call_args.kwargs["env"]["GH_TOKEN"], "read")
        with patch.object(R.subprocess, "run", side_effect=lost) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                R.gh("x", post=True)
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["env"]["GH_TOKEN"], "start")

    def test_limits(self):
        for changes in (
            dict(run_attempt=3),
            dict(created_at="2026-12-22T23:59:00Z"),
            dict(conclusion="success"),
            dict(head_branch="claude/x"),
            dict(display_title="MCP Transparency Score (quick)"),
        ):
            with self.subTest(changes=changes):
                self.assertFalse(self.go(**changes))

    def test_a_newer_full_run_takes_over(self):
        newer = dict(id=43, display_title=R.TITLE, conclusion=None)
        self.assertFalse(self.go(newer=[newer]))
        self.assertTrue(self.go(newer=[newer | {"conclusion": "cancelled"}]))
        self.assertTrue(self.go(newer=[newer | {"display_title": "MCP Transparency Score (quick)"}]))

    def test_names_match_the_workflow(self):
        score = (ROOT / R.PATH).read_text(encoding="utf-8")
        self.assertIn("name: MCP Transparency Score\n", score)
        for job in (R.LAST, "scan"):
            self.assertIn(f"\n  {job}:\n", score)
        retry = (ROOT / ".github/workflows/mcp-score-retry.yml").read_text(encoding="utf-8")
        self.assertIn("shell: bash", retry)  # without pipefail a failed start would show as green
        for job in R.OPTIONAL:
            self.assertRegex(score, rf"(?m)^  {job}:\n(?:    .*\n)*?    continue-on-error: true")
        self.assertIn('workflows: ["MCP Transparency Score"]', retry)


if __name__ == "__main__":
    unittest.main()
