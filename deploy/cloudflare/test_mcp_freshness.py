import io
import re
import tomllib
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import call, patch

import mcp_freshness as mcp


ROOT = Path(__file__).resolve().parents[2]


class Freshness(unittest.TestCase):
    def setUp(self):
        self.today = datetime.now(timezone.utc).date()
        self.note = "Exercises today: 6 of 6 passed."
        self.site = {"name": mcp.TARGET, "checked_at": "2026-12-19T12:29:30Z",
                     "trial": {"latest": {"date": self.today.isoformat(), "results": [{"id": "build"}]}},
                     "trial_note": self.note}

    def test_workflows_use_locked_wrangler_and_install_without_secrets(self):
        install = "npm ci --ignore-scripts --no-audit --no-fund --prefix deploy/cloudflare/clock"
        tool = '"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler"'
        for path in (ROOT / ".github/workflows").glob("*.y*ml"):
            with self.subTest(workflow=path.name):
                flow = path.read_text(encoding="utf-8").replace("\\\n", " ")
                self.assertNotRegex(flow, r"\b(?:npx|npm\s+(?:exec|install|i|add)|pnpm\s+(?:add|dlx)|yarn\s+(?:add|dlx))\b[^\n;&|]*\bwrangler\b")
                if path.name in ("site-static.yml", "site-cloudflare.yml", "mcp-worker.yml"):
                    self.assertLess(flow.index(install), flow.index(tool))
                    job = flow[flow.rindex("runs-on:", 0, flow.index(install)):flow.index(install)]
                    self.assertEqual(job.count("uses: actions/checkout@"), job.count("persist-credentials: false"))
                # Workflow, job and step env, using the indentation of the workflow files.
                top, jobs = flow.split("\njobs:", 1)
                for job in re.split(r"(?m)^  [\w-]+:", jobs):
                    head, *steps = re.split(r"(?m)^(?=      - )", job)
                    for step in steps:
                        if re.search(r"\bnpm\s+(?:ci|install|i|add)\b", step):
                            for block in (top, head, step):
                                for env in re.finditer(r"(?m)^( *)(?:- )?env:.*(?:\n(?: *$|\1 +.*))*", block):
                                    self.assertNotRegex(env.group(), r"\b(?:secrets\b|github\.token\b)", path.name)

    def test_deployed_worker_uses_public_routes_and_checks_production(self):
        config = tomllib.loads((ROOT / "mcp-server/worker/wrangler.toml").read_text(encoding="utf-8"))
        self.assertIn("global_fetch_strictly_public", config["compatibility_flags"])
        self.assertEqual(config["vars"]["SYNTHFIDE_API_BASE"], "https://synthfide.com/mcp")
        workflow = (ROOT / ".github/workflows/mcp-worker.yml").read_text(encoding="utf-8")
        self.assertIn("run: python deploy/cloudflare/mcp_freshness.py", workflow.split('"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler" deploy')[1])

    def test_lookup_service_updates_after_the_site_is_live(self):
        """On 2026-12-29 both started together, so the lookup service read the previous day's scores for hours."""
        flows = ROOT / ".github/workflows"
        worker = (flows / "mcp-worker.yml").read_text(encoding="utf-8")
        site = (flows / "site-cloudflare.yml").read_text(encoding="utf-8")
        self.assertNotRegex(worker, r"(?m)^  workflow_run:")
        start = site.index("actions/workflows/mcp-worker.yml/dispatches")
        self.assertLess(site.index("deploy/cloudflare/deploy.sh _cf"), start)
        self.assertLess(site.index("verify.py _site"), start)
        self.assertLess(start, site.index("\n  queue:"))
        step = site[site.rindex("      - name:", 0, start):start]
        for guard in ("steps.fresh.outputs.stale != 'true'", "github.event_name != 'pull_request'", "github.ref == 'refs/heads/main'"):
            self.assertIn(guard, step)
        self.assertRegex(site, r"(?m)^  actions: write")

    def check(self, site, short, detail, expected):
        def reply(data):
            return {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": data}}

        output = io.StringIO()
        with patch.object(mcp, "read", side_effect=[site, reply(short), reply(detail)]) as read, redirect_stdout(output):
            self.assertEqual(mcp.verify(), expected, output.getvalue())
        self.assertEqual("::error::" in output.getvalue(), not expected)
        return read.call_args_list

    def test_one_website_read_and_one_stateless_call_per_tool(self):
        requests = self.check(self.site, self.site, self.site, True)
        self.assertEqual(requests, [call("https://synthfide.com/mcp/api/com.microsoft/microsoft-learn-mcp.json")] + [
            call("https://mcp.synthfide.com/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": tool, "arguments": {key: mcp.TARGET, "lang": "en"}}})
            for tool, key in [("check_mcp", "target"), ("get_mcp_transparency_score", "server")]])

    def test_either_tool_can_drift_independently(self):
        for change in ({"checked_at": "2026-12-17T03:42:59Z"}, {"trial": None}, {"name": "other/server"},
                       {"trial": {"latest": {"date": (self.today - timedelta(days=1)).isoformat()}}},
                       {"trial": {"latest": {"date": self.today.isoformat(), "results": []}}}):
            with self.subTest(change=change):
                changed = {**self.site, **change}
                self.check(self.site, changed, self.site, False)
                self.check(self.site, self.site, changed, False)

    def test_equal_missing_or_stale_reports_do_not_pass(self):
        for days in (-1, 3):
            latest = {**self.site["trial"]["latest"], "date": (self.today - timedelta(days=days)).isoformat()}
            report = {**self.site, "trial": {"latest": latest}}
            self.check(report, report, report, False)
        self.site["trial"]["latest"]["results"] = []
        self.check(self.site, self.site, self.site, False)
        self.site.pop("trial")
        self.check(self.site, self.site, self.site, False)

    def test_exercise_notes_must_exist_and_match(self):
        missing = {key: value for key, value in self.site.items() if key != "trial_note"}
        with_note = lambda note: {**self.site, "trial_note": note}
        for short, detail in ((missing, with_note(self.note)), (with_note(self.note), missing), (missing, missing),
                              (with_note(None), with_note(self.note)), (with_note(self.note), with_note("")),
                              (with_note(self.note), with_note("Other note."))):
            with self.subTest(short=short.get("trial_note", "absent"), detail=detail.get("trial_note", "absent")):
                self.check(self.site, short, detail, False)
        self.check(self.site, with_note(self.note), with_note(self.note), True)

    def test_rpc_errors_fail_even_with_structured_data(self):
        result = {"isError": True, "structuredContent": self.site}
        with patch.object(mcp, "read", return_value={"jsonrpc": "2.0", "id": 1, "result": result}):
            with self.assertRaises(ValueError):
                mcp.lookup("check_mcp")
