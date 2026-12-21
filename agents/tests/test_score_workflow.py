"""Dependency and publication checks for the daily and exercise paths."""
import unittest
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
SCORE = (WORKFLOWS / "mcp-score.yml").read_text(encoding="utf-8")
CONFIG = yaml.safe_load(SCORE)
JOBS = CONFIG["jobs"]


class ScoreWorkflow(unittest.TestCase):
    def test_registry_fanout_and_single_writer(self):
        self.assertEqual(SCORE.count("python scan.py registry "), 1)
        self.assertEqual(JOBS["registry"]["needs"], "due")
        self.assertIn("!inputs.trials_only", JOBS["registry"]["if"])
        for job in ("scan", "agents", "osv", "tools"):
            self.assertEqual(JOBS[job]["needs"], ["due", "registry"])
            self.assertIn("!inputs.trials_only", JOBS[job]["if"])
            self.assertIn("!inputs.quick", JOBS[job]["if"])
            self.assertIn("registry-${{ needs.registry.outputs.artifact }}", str(JOBS[job]["steps"]))
        self.assertIn("agent_scan.py hosts ../mcp-score/data/official.json", SCORE)
        self.assertIn("python sources.py merge", SCORE)
        self.assertEqual({name for name, job in JOBS.items() if "push_ledger.sh" in str(job)}, {"settle"})
        self.assertEqual(set(JOBS["settle"]["needs"]), set(JOBS) - {"settle"})
        self.assertIn("needs.scan.result == 'success'", JOBS["settle"]["if"])
        self.assertIn("steps.topen.outputs.bootstrap == ''", SCORE)
        self.assertLess(SCORE.index("FETCH_HEAD:tools-enabled"), SCORE.index("id: initial_read"))
        self.assertLess(SCORE.index("id: initial_read"), SCORE.index("Use the kept state"))
        self.assertIn("--exclude /_o_work", SCORE)
        self.assertIn("--exclude /_profiles", SCORE)

    def test_directory_budget_is_independent_of_full_and_reruns(self):
        self.assertNotIn("sources.py fetch", SCORE)
        self.assertNotIn("directories", JOBS)
        workflow = (WORKFLOWS / "mcp-directories.yml").read_text(encoding="utf-8")
        directory = yaml.safe_load(workflow)
        self.assertFalse(directory["concurrency"]["cancel-in-progress"])
        self.assertEqual(workflow.count("sources.py fetch data/sources --budget-minutes 60"), 1)
        self.assertLess(workflow.index("directories.sh reserve"), workflow.index("sources.py fetch"))
        self.assertLess(workflow.index("sources.py fetch"), workflow.index("directories.sh save"))
        self.assertIn("if: steps.reserve.outputs.day != ''", workflow)
        self.assertLess(SCORE.index("directories.sh restore"), SCORE.index("sources.py merge"))
        for wf in (workflow, SCORE):
            self.assertIn("metrics/step.sh", wf)

    def test_exercises_share_the_write_queue_and_never_mark_a_full_run(self):
        inputs = CONFIG[True]["workflow_dispatch"]["inputs"]  # PyYAML reads on as True
        self.assertEqual(inputs["trials_only"]["type"], "boolean")
        self.assertFalse(inputs["trials_only"]["default"])
        self.assertNotIn("trials_only", CONFIG["concurrency"]["group"])
        self.assertIn("inputs.trials_only", CONFIG["env"]["QUICK"])
        self.assertIn("inputs.trials_only", JOBS["settle"]["if"])
        steps = JOBS["settle"]["steps"]
        ids = {s.get("id"): s for s in steps}
        self.assertIn("env.QUICK != 'true'", ids["claims"]["if"])
        for step in ("check_trials", "replace_trials"):
            self.assertEqual(ids[step]["if"], "env.TRIALS_ONLY == 'true'")
        self.assertEqual(ids["exercises"]["continue-on-error"], "${{ !inputs.trials_only }}")
        self.assertIn("publication.py restore", ids["check_trials"]["run"])
        self.assertIn("rebuild-${{ github.run_attempt }}", SCORE)
        self.assertNotIn("steps.check_trials.outputs.run", SCORE)
        for job in ("registry", "scan", "osv"):
            self.assertIn("needs." + job + ".outputs.artifact", SCORE.split("publication.py bind")[1].splitlines()[0])
        order = ["id: check_trials", "id: exercises", "id: replace_trials", "daily_archive.py append",
                 "subject-path: ledger/history/manifest.jsonl", "name: Build site",
                 "id: render_cards", "publication.py stamp", "upload-pages-artifact", "publication.py stage",
                 "git add archive", "name: Mark today's full run"]
        self.assertEqual([SCORE.index(k) for k in order], sorted(SCORE.index(k) for k in order))
        marker = steps[-1]
        self.assertIn("last-full-success.json", marker["run"])
        for gate in ("env.QUICK != 'true'", "env.DRY != 'true'", "steps.agent_day.outcome == 'success'",
                     "steps.outcomes_pushed.outputs.pushed == 'true'", "steps.delegations_pushed.outcome == 'success'",
                     "steps.claims.outputs.settled == 'true'", "steps.sync.outputs.synced == 'true'"):
            self.assertIn(gate, marker["if"])

    def test_only_main_can_start_a_signed_run(self):
        check = next(s for s in JOBS["due"]["steps"] if s.get("id") == "check_inputs")
        self.assertIn("github.ref != 'refs/heads/main'", check["if"])
        self.assertIn("inputs.deploy && !inputs.quick", check["if"])
        self.assertIn("exit 1", check["run"])
        seal = next(s for s in JOBS["settle"]["steps"] if s.get("id") == "sign_history")
        self.assertIn("github.ref == 'refs/heads/main'", seal["if"])
        self.assertIn("needs.due.outputs.run == 'true'", JOBS["settle"]["if"])

    def test_recovery_uses_bound_inputs_even_after_publication(self):
        steps = JOBS["settle"]["steps"]
        ids = {s.get("id"): s for s in steps}
        self.assertIn("!inputs.target_chain", JOBS["registry"]["if"])
        self.assertIn("inputs.target_chain", JOBS["settle"]["if"])
        read = ids["read_history"]["run"]
        self.assertNotIn("publication.py pending", read)
        self.assertIn('if [ -n "$TARGET_CHAIN" ]', read)
        self.assertIn('publication.py restore "$original"', read)
        for step in steps:
            if "publication.py restore" in step.get("run", "") or "publication.py stage" in step.get("run", ""):
                self.assertIn("LEDGER_PRIVATE_KEY", step["env"])
        site = (WORKFLOWS / "site-cloudflare.yml").read_text(encoding="utf-8")
        self.assertEqual(site.count("inputs[target_chain]"), site.count("inputs[quick]=true"))
        self.assertIn("steps.pending.outputs.chain", site)

    def test_invalid_scans_are_isolated_from_valid_references_and_cache(self):
        steps = JOBS["agents"]["steps"]
        by_id = {s.get("id"): s for s in steps}
        self.assertIn("agent_pending.py check", by_id["original"]["run"])
        self.assertIn("steps.original.outputs.digest", by_id["saved_scan"]["if"])
        self.assertIn("steps.saved_scan.outcome == 'success'", by_id["pending"]["if"])
        self.assertIn("steps.original.outputs.digest", next(s for s in steps if s.get("name") == "Save agent signals")["if"])
        evidence = next(s for s in steps if "agent-invalid-" in str(s))
        self.assertIn("steps.original.outcome == 'failure'", evidence["if"])
        self.assertTrue(evidence["with"]["path"].endswith(".sealed"))
        self.assertIn("agent_pending.py check", next(s for s in JOBS["settle"]["steps"] if s.get("id") == "agent_day")["run"])

    def test_scan_evidence_and_scan_failure_are_handled_before_settlement(self):
        ids = {s.get("id"): s for s in JOBS["settle"]["steps"]}
        self.assertIn("steps.reference_sites.outputs.ok", JOBS["scan"]["outputs"]["site_net_ok"])
        self.assertNotIn("reference_sites", ids)
        self.assertIn("needs.scan.outputs.site_net_ok", ids["claims"]["env"]["SITE_NET_OK"])
        self.assertIn("needs.agents.outputs.digest", JOBS["settle"]["if"])
        self.assertIn("agent-pending-", str(JOBS["agents"]["steps"]))
        self.assertLess(SCORE.index("id: defer_agents"), SCORE.index("Stop the build when"))
        self.assertIn("agent_pending.py remember", ids["defer_agents"]["run"])
        record = ids["agent_day"]["run"]
        self.assertIn('agent_pending.py record _profiles/agents/waiting.json "$SCAN_DAY" "$work" agents/data/agents.json --psl /tmp/psl.dat', record)
        self.assertLess(record.index("agent_pending.py record"), record.index("retention.py project"))

    def test_profile_install_failure_keeps_checked_pages_and_blocks_completion(self):
        ids = {s.get("id"): s for s in JOBS["settle"]["steps"]}
        self.assertTrue(ids["profile_dependencies"]["continue-on-error"])
        for key in ("agent_build", "mark_complete"):
            self.assertIn("steps.profile_dependencies.outcome == 'success'", ids[key]["if"])
        self.assertIn("steps.profile_dependencies.outcome", ids["agent_day"]["run"])
        self.assertIn("steps.agent_build.outputs.built != 'true'", SCORE)
        self.assertIn("python agents/site_check.py _agents", ids["add_profiles"]["run"])

    def test_bootstrap_requires_a_new_marker_for_read_and_save(self):
        ids = {s.get("id"): s for s in JOBS["settle"]["steps"]}
        enable = ids["enable"]["run"]
        self.assertIn('tool_list.py initial mcp-score/data/tools.json.gz ledger/tools-enabled "$OPENED" "$current"', enable)
        self.assertIn('if [ "$first" = yes ]', enable)
        self.assertIn("needs.tools.outputs.run", ids["initial_read"]["env"]["OPEN_RUN"])
        self.assertLess(enable.index("FETCH_HEAD:tools-enabled"), enable.index('echo "first=true"'))
        for key in ("initial_read", "keep_tools"):
            self.assertIn("steps.enable.outputs.first == 'true'", ids[key]["if"])
