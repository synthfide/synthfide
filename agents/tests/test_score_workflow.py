"""Dependency and publication checks for the daily and exercise paths."""

import unittest
import os
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
SCORE = (WORKFLOWS / "mcp-score.yml").read_text(encoding="utf-8")
CONFIG = yaml.safe_load(SCORE)
JOBS = CONFIG["jobs"]


class ScoreWorkflow(unittest.TestCase):
    @unittest.skipUnless(shutil.which("bash"), "requires bash")
    def test_both_clocks_and_manual_full_use_the_completion_marker(self):
        step = next(s for s in JOBS["due"]["steps"] if s.get("id") == "d")
        script = step["run"].replace("${{ github.repository }}", "a/b").replace("${{ github.run_id }}", "42")
        clocks = CONFIG[True]["schedule"]
        self.assertEqual([c["cron"] for c in clocks], [f"17 {h} * * *" for h in (3, 9, 15)])
        self.assertFalse(CONFIG["concurrency"]["cancel-in-progress"])
        self.assertNotIn("workflow_dispatch", CONFIG["concurrency"]["group"])
        prelude = """
python3() { test "$1" = mcp-score/due.py && echo run=false; }
gh() { test "$*" = 'run cancel 42 -R a/b' && echo cancelled; }
sleep() { exit 0; }
"""
        with tempfile.TemporaryDirectory() as tmp:
            for event, quick, dry in [
                ("schedule", False, False),
                ("workflow_dispatch", False, False),
                ("workflow_dispatch", True, False),
                ("workflow_dispatch", False, True),
            ]:
                out = Path(tmp, "out")
                out.write_bytes(b"")
                env = dict(
                    os.environ,
                    QUICK=str(quick).lower(),
                    DRY=str(dry).lower(),
                    GITHUB_OUTPUT=out.as_posix(),
                    GITHUB_EVENT_NAME=event,
                )
                result = subprocess.run(
                    [shutil.which("bash"), "-ec", prelude + script], env=env, check=True, capture_output=True, text=True
                )
                self.assertIn("run=" + str(quick or dry).lower(), out.read_text())
                self.assertEqual("cancelled" in result.stdout, not (quick or dry))

    def test_all_workers_together_stay_within_five_timers(self):
        # The free plan allows five per account. One more makes a deployment fail halfway.
        root, n = WORKFLOWS.parents[1], 0
        for path in root.glob("**/wrangler.toml"):
            if "node_modules" in path.parts:
                continue
            config = tomllib.loads(path.read_text())
            for stage in (config, *config.get("env", {}).values()):
                n += len(stage.get("triggers", {}).get("crons", []))
        self.assertLessEqual(n, 5)

    def test_clock_is_independent_of_container_and_signing_keys(self):
        path = WORKFLOWS.parents[1] / "deploy/cloudflare"
        clock = tomllib.loads((path / "clock/wrangler.toml").read_text())
        self.assertEqual(clock["triggers"]["crons"], ["7,17,27,37,47,57 * * * *"])
        self.assertFalse(clock["workers_dev"])
        # dispatch.mjs uses redirect: "error", which throws on this compatibility date without the flag.
        if clock["compatibility_date"] < "2026-12-22":
            self.assertIn("fetch_redirect_error", clock.get("compatibility_flags", []))
        for key in ("durable_objects", "kv_namespaces", "r2_buckets", "containers"):
            self.assertNotIn(key, clock)
        flow = yaml.safe_load((WORKFLOWS / "score-cloud.yml").read_bytes())
        self.assertEqual(set(flow["jobs"]), {"clock", "key"})
        self.assertNotIn("needs", flow["jobs"]["clock"])
        self.assertNotIn("SYNTHFIDE_SIGNING_KEY", str(flow))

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
        # work folders never reach the site: only the listed files are copied (deploy/cloudflare/test_split.py)
        self.assertIn("xargs -a deploy/public-files.txt cp -r --parents -t _site", SCORE)
        listed = (WORKFLOWS.parents[1] / "deploy/public-files.txt").read_text(encoding="utf-8").split()
        self.assertFalse([p for p in listed if p.startswith(("_", "agents", "ledger", ".")) and p != ".well-known"])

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
        order = [
            "id: check_trials",
            "id: exercises",
            "id: replace_trials",
            "daily_archive.py append",
            "subject-path: ledger/history/manifest.jsonl",
            "name: Build site",
            "id: render_cards",
            "publication.py stamp",
            "upload-pages-artifact",
            "publication.py stage",
            "git add archive",
            "name: Mark today's full run",
        ]
        self.assertEqual([SCORE.index(k) for k in order], sorted(SCORE.index(k) for k in order))
        marker = ids["confirmed"]
        self.assertIn("publication.py marker", marker["run"])
        for gate in (
            "env.QUICK != 'true'",
            "env.DRY != 'true'",
            "steps.agent_day.outcome == 'success'",
            "steps.outcomes_pushed.outputs.pushed == 'true'",
            "steps.delegations_pushed.outcome == 'success'",
            "steps.claims.outputs.settled == 'true'",
            "steps.sync.outputs.synced == 'true'",
        ):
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

    def test_steps_that_reach_the_private_store_use_the_token_of_the_run(self):
        # without it they share 60 anonymous GitHub requests an hour with every other job behind the address
        found = 0
        for name in ("mcp-score.yml", "mcp-score-dryrun.yml", "mcp-score-cleanup.yml"):
            for job in yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"].values():
                for step in job.get("steps", []):
                    if "LEDGER_PRIVATE_KEY" in step.get("env", {}):
                        self.assertEqual(step["env"].get("GH_TOKEN"), "${{ github.token }}", step.get("name"))
                        found += 1
        self.assertGreaterEqual(found, 10)

    def test_invalid_scans_are_isolated_from_valid_references_and_cache(self):
        steps = JOBS["agents"]["steps"]
        by_id = {s.get("id"): s for s in steps}
        self.assertIn("agent_pending.py check", by_id["original"]["run"])
        self.assertIn("steps.original.outputs.digest", by_id["saved_scan"]["if"])
        self.assertIn("steps.saved_scan.outcome == 'success'", by_id["pending"]["if"])
        self.assertIn(
            "steps.original.outputs.digest", next(s for s in steps if s.get("name") == "Save agent signals")["if"]
        )
        evidence = next(s for s in steps if "agent-invalid-" in str(s))
        self.assertIn("steps.original.outcome == 'failure'", evidence["if"])
        self.assertTrue(evidence["with"]["path"].endswith(".sealed"))
        self.assertIn(
            "agent_pending.py check", next(s for s in JOBS["settle"]["steps"] if s.get("id") == "agent_day")["run"]
        )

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
        self.assertIn(
            'agent_pending.py record _profiles/agents/waiting.json "$SCAN_DAY" "$work" agents/data/agents.json --psl /tmp/psl.dat',
            record,
        )
        self.assertLess(record.index("agent_pending.py record"), record.index("retention.py project"))

    def test_profile_install_failure_keeps_checked_pages_and_blocks_completion(self):
        ids = {s.get("id"): s for s in JOBS["settle"]["steps"]}
        self.assertTrue(ids["profile_dependencies"]["continue-on-error"])
        for key in ("agent_build", "confirmed"):
            self.assertIn("steps.profile_dependencies.outcome == 'success'", ids[key]["if"])
        self.assertIn("steps.profile_dependencies.outcome", ids["agent_day"]["run"])
        self.assertIn("steps.agent_build.outputs.built != 'true'", SCORE)
        self.assertIn("python agents/site_check.py _agents", ids["add_profiles"]["run"])

    def test_bootstrap_requires_a_new_marker_for_read_and_save(self):
        ids = {s.get("id"): s for s in JOBS["settle"]["steps"]}
        enable = ids["enable"]["run"]
        self.assertIn(
            'tool_list.py initial mcp-score/data/tools.json.gz ledger/tools-enabled "$OPENED" "$current"', enable
        )
        self.assertIn('if [ "$first" = yes ]', enable)
        self.assertIn("needs.tools.outputs.run", ids["initial_read"]["env"]["OPEN_RUN"])
        self.assertLess(enable.index("FETCH_HEAD:tools-enabled"), enable.index('echo "first=true"'))
        for key in ("initial_read", "keep_tools"):
            self.assertIn("steps.enable.outputs.first == 'true'", ids[key]["if"])

    def test_waiting_exercises_are_kept_when_another_full_run_arrives(self):
        queue = CONFIG["concurrency"]
        self.assertEqual(queue["queue"], "max")
        self.assertFalse(queue["cancel-in-progress"])
        self.assertEqual(
            queue["group"], "mcp-score-${{ (github.event_name == 'push' || inputs.quick) && 'quick' || 'full' }}"
        )

    def test_site_deploys_run_one_at_a_time_and_none_is_dropped(self):
        # bug: without queue: max a newer run cancels the one that waits, so pull requests, and once a release, lost theirs
        flows = {
            name: yaml.safe_load((WORKFLOWS / f"{name}.yml").read_bytes())
            for name in ("site-cloudflare", "site-static")
        }
        self.assertEqual(
            flows["site-cloudflare"]["jobs"]["deploy"]["concurrency"],
            {"group": "site-cloudflare", "cancel-in-progress": False, "queue": "max"},
        )
        self.assertNotIn("concurrency", flows["site-cloudflare"])
        self.assertEqual(
            flows["site-static"]["concurrency"], {"group": "site-static", "cancel-in-progress": False, "queue": "max"}
        )

    def test_pages_rebuilt_with_every_stylesheet_are_checked_without_a_deploy(self):
        site = yaml.safe_load((WORKFLOWS / "site-cloudflare.yml").read_bytes())[True]
        checks = yaml.safe_load((WORKFLOWS / "mcp-score-tests.yml").read_bytes())["jobs"]["score-files"]["steps"][-1][
            "env"
        ]["FILES"].split()
        for path in ("404.html", "privacy/**", "terms/**"):
            self.assertNotIn(path, site["pull_request"]["paths"])
            self.assertIn(path, site["push"]["paths"])
            self.assertIn(path, checks)

    REQUIRED = {
        "test": "test",
        "mcp-server-windows": "test",
        "unit-tests": "mcp-score-tests",
        "space-version": "space-version",
    }

    def test_required_checks_answer_on_every_pull_request_under_their_own_name(self):
        # bug: two groups of tests ran only when their files changed, one under the name of another, so neither could be required
        homes = {}
        for path in WORKFLOWS.glob("*.yml"):
            flow = yaml.safe_load(path.read_bytes())
            if "pull_request" in flow[True]:
                for name in flow["jobs"]:
                    homes.setdefault(name, []).append(path.stem)
        for name, home in self.REQUIRED.items():
            self.assertEqual(homes.get(name), [home])
            asked = yaml.safe_load((WORKFLOWS / f"{home}.yml").read_bytes())[True]["pull_request"] or {}
            self.assertFalse({"paths", "paths-ignore", "branches", "types"} & set(asked), home)

    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "requires bash and git")
    def test_tests_are_passed_over_only_when_none_of_their_files_changed(self):
        cases = [
            ("mcp-score-tests", "score-files", "unit-tests", "mcp-score/a/b.py", True),
            ("mcp-score-tests", "score-files", "unit-tests", "deploy/x/wrangler.toml", True),
            ("mcp-score-tests", "score-files", "unit-tests", ".github/workflows/site-www.yml", True),
            ("mcp-score-tests", "score-files", "unit-tests", "README.md", False),
            ("space-version", "space-files", "space-version", "deploy/space-version", True),
            ("space-version", "space-files", "space-version", "mcp-server/src/a.ts", True),
            ("space-version", "space-files", "space-version", "tests/owner-site.test.mjs", True),
            ("space-version", "space-files", "space-version", "tests/browser/a.mjs", True),
            ("space-version", "space-files", "space-version", "mcp-score/a.py", False),
        ]
        for flow, look, tests, changed, wanted in cases:
            jobs = yaml.safe_load((WORKFLOWS / f"{flow}.yml").read_bytes())["jobs"]
            step = jobs[look]["steps"][-1]
            # A look that failed leaves no answer, and only a plain "false" passes the tests over.
            self.assertEqual(jobs[tests]["needs"], look)
            # Nothing else may pass them over, because GitHub counts a job passed over as passed.
            self.assertEqual(jobs[tests]["if"], f"${{{{ !cancelled() && needs.{look}.outputs.run != 'false' }}}}")
            for removed in (False, True):
                with self.subTest(flow=flow, changed=changed, removed=removed), tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp, "out")
                    repo = Path(tmp, "repo")
                    repo.mkdir()
                    git = lambda *a: subprocess.run(
                        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                        cwd=repo,
                        check=True,
                        capture_output=True,
                    )
                    git("init", "-q")
                    Path(repo, "kept").write_text("x")
                    file = Path(repo, changed)
                    file.parent.mkdir(parents=True, exist_ok=True)
                    if removed:
                        file.write_text("x")
                    git("add", ".")
                    git("commit", "-qm", "main")
                    file.unlink() if removed else file.write_text("y")
                    git("add", "-A")
                    git("commit", "-qm", "change")
                    env = dict(os.environ, FILES=step["env"]["FILES"], GITHUB_OUTPUT=out.as_posix())
                    subprocess.run(
                        [shutil.which("bash"), "-ec", step["run"]], cwd=repo, env=env, check=True, capture_output=True
                    )
                    self.assertEqual(out.read_text().strip(), f"run={str(wanted).lower()}")

    def test_a_copy_without_the_key_fails_the_space_tests(self):
        first = yaml.safe_load((WORKFLOWS / "space-version.yml").read_bytes())["jobs"]["space-version"]["steps"][0]
        self.assertEqual(first["if"], "github.event.pull_request.head.repo.full_name != github.repository")
        self.assertEqual(first["run"].split()[-2:], ["exit", "1"])
        self.assertNotIn("continue-on-error", first)

    def test_save_is_mandatory_after_checks(self):
        steps = JOBS["settle"]["steps"]
        check, save = steps[-2:]
        self.assertEqual(check["name"], "Confirm all daily checks / 确认当天检查全部完成")
        self.assertEqual(save["if"], "env.QUICK != 'true' && env.DRY != 'true'")
        self.assertIn("steps.confirmed.outcome", save["env"]["CONFIRMED"])
        self.assertIn('if [ "$CONFIRMED" != success ]', save["run"])
        self.assertIn("exit 1", save["run"])
        for step in (check, save):
            self.assertFalse(step.get("continue-on-error", False))
        self.assertIn('completion.py save "$RUNNER_TEMP/marker"', save["run"])
        checkout = JOBS["due"]["steps"][0]["with"]["sparse-checkout"].splitlines()
        for path in (
            "mcp-score/completion.py",
            "mcp-score/publication.py",
            "mcp-score/verify_daily.py",
            "mcp-score/score.py",
            "agents/reach.py",
            "agents/agent_card.py",
        ):
            self.assertIn(path, checkout)

    def test_repair_is_manual_main_only_and_shares_full_queue(self):
        flow = yaml.safe_load((WORKFLOWS / "repair-daily.yml").read_bytes())
        self.assertEqual(set(flow[True]), {"workflow_dispatch"})
        self.assertEqual(flow["concurrency"], {"group": "mcp-score-full", "queue": "max", "cancel-in-progress": False})
        repair = flow["jobs"]["repair"]
        self.assertIn("github.ref == 'refs/heads/main'", repair["if"])
        permission = repair["steps"][0]["run"]
        for term in ("GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR", "collaborators/", "exit 1"):
            self.assertIn(term, permission)
        self.assertIn('completion.py repair "$ORIGINAL_RUN"', repair["steps"][-1]["run"])
        self.assertNotIn("scan.py", str(flow))

    def test_locked_clock_install_and_separate_keys(self):
        import json

        path = WORKFLOWS.parents[1] / "deploy/cloudflare/clock"
        version = json.loads((path / "package.json").read_bytes())["devDependencies"]["wrangler"]
        self.assertRegex(version, r"^4\.\d+\.\d+$")
        packages = json.loads((path / "package-lock.json").read_bytes())["packages"]
        self.assertEqual(packages[""]["devDependencies"]["wrangler"], version)
        self.assertEqual(packages["node_modules/wrangler"]["version"], version)
        self.assertTrue(all(entry.get("integrity") for key, entry in packages.items() if key))
        flow = yaml.safe_load((WORKFLOWS / "score-cloud.yml").read_bytes())
        steps = flow["jobs"]["clock"]["steps"]
        install, deploy, upload = steps[-3:]
        self.assertNotIn("secrets.", str(steps[:-2]))
        self.assertIn("npm ci --ignore-scripts", install["run"])
        self.assertNotIn("npx", str(flow))
        self.assertNotIn("DISPATCH_TOKEN", deploy["env"])
        self.assertIn("./node_modules/.bin/wrangler deploy", deploy["run"])
        self.assertNotIn("DISPATCH_TOKEN", deploy["run"])
        self.assertIn("SCORE_DISPATCH_TOKEN", upload["env"]["DISPATCH_TOKEN"])
        self.assertIn("./node_modules/.bin/wrangler secret put", upload["run"])
        key = flow["jobs"]["key"]
        self.assertEqual(key["needs"], "clock")
        self.assertEqual(len(key["steps"]), 1)
        self.assertNotIn("uses", key["steps"][0])
        # proves the write permission by starting the small key check, never the daily run
        self.assertIn("actions/workflows/space-key.yml/dispatches", key["steps"][0]["run"])
        self.assertNotIn("mcp-score.yml", key["steps"][0]["run"])
