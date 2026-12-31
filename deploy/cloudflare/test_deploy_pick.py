"""site-cloudflare.yml picks what to publish: never a build older than main, and a site never left behind main.
The two shell steps run here against a stand-in for gh."""

import hashlib, os, shutil, stat, subprocess, tempfile, textwrap, unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.join(HERE, "..", "..", ".github", "workflows", "site-cloudflare.yml")
FAKE_GH = r"""#!/bin/bash
echo "$*" >> "$CALLS"
if [ -n "$FAIL_ON" ] && [[ "$*" == *"$FAIL_ON"* ]]; then echo "HTTP 502" >&2; exit 1; fi
case "$*" in
  *"commits/main"*) echo "$HEAD";;
  *"head_sha="*"status=completed"*) for r in $SUCCESS_IDS; do echo $r; done;;
  *"status=in_progress"*) echo "${INPROG:-0}";;
  *"status=queued"*) echo 0;;
  *"/artifacts"*) r=$(echo "$*" | grep -o 'runs/[0-9]*' | cut -d/ -f2); for a in $ART_RUNS; do [ "$a" = "$r" ] && echo "9$r"; done; true;;
  *"status=completed"*) for r in $COMPLETED_IDS; do echo $r; done;;
  *"actions/runs/"[0-9]*) printf "$RUNINFO\n";;
  *dispatches*) echo dispatched >> "$CALLS";;
esac
"""


def run_block(name):
    """The `run: |` script of the step with this name (no YAML library on the deploy runner)."""
    lines = open(WF).read().split("\n")
    i = lines.index(f"      - name: {name}")
    while lines[i].strip() != "run: |":
        i += 1
    body = []
    for line in lines[i + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= 8:
            break
        body.append(line)
    return textwrap.dedent("\n".join(body)) + "\n"


class Pick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fresh = run_block("Built from the current main?")
        g = run_block("Get the latest published build")
        cls.get = (
            g[: g.index('echo "build: run $run, artifact $art"')]
            + 'echo "picked $run $art" >> "$GITHUB_STEP_SUMMARY"\n'
        )

    def run_step(self, script, **env):
        d = self.enterContext(tempfile.TemporaryDirectory())
        gh = os.path.join(d, "gh")
        with open(gh, "w", newline="\n") as script_file:
            script_file.write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        for f in ("calls", "out", "sum"):
            open(os.path.join(d, f), "w").close()
        e = dict(
            os.environ,
            PATH=d + os.pathsep + os.environ["PATH"],
            GITHUB_REPOSITORY="o/r",
            CALLS=os.path.join(d, "calls"),
            GITHUB_OUTPUT=os.path.join(d, "out"),
            GITHUB_STEP_SUMMARY=os.path.join(d, "sum"),
            **env,
        )
        r = subprocess.run(
            [shutil.which("bash") or "bash", "-eo", "pipefail", "-c", script], env=e, capture_output=True, text=True
        )
        read = lambda f: open(os.path.join(d, f)).read()  # noqa: E731
        return r.returncode, read("out"), read("calls").count("dispatched\n"), read("sum")

    def test_same_commit_late_quick_rebuilds_before_deployment(self):
        root = Path(HERE).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            archive = folder / "_site/mcp/archive"
            archive.mkdir(parents=True)
            data = b"old"
            (archive / "chain.jsonl").write_bytes(data)
            (archive / "chain.sha256").write_text(hashlib.sha256(data).hexdigest())
            env = dict(
                os.environ,
                RUNNER_TEMP=folder.as_posix(),
                GITHUB_REPOSITORY="o/r",
                GITHUB_EVENT_NAME="workflow_run",
                GITHUB_REF="refs/heads/main",
            )
            script = """
gh() {
  if [[ "$*" == *dispatches* ]]; then echo "$*" >> dispatched; else printf %s "$CURRENT"; fi
}
python() { command python "$ROOT/$@"; }
source "$ROOT/mcp-score/check_publication.sh"
"""
            for current, code in (("old", 0), ("new", 1)):
                result = subprocess.run(
                    [shutil.which("bash"), "-ec", script],
                    cwd=temp,
                    env=dict(env, CURRENT=current, ROOT=root.as_posix()),
                    capture_output=True,
                )
                self.assertEqual(result.returncode, code, result.stderr)
            calls = (folder / "dispatched").read_text().splitlines()
            self.assertEqual(len(calls), 1)
            self.assertIn("inputs[quick]=true", calls[0])
            self.assertIn("inputs[deploy]=true", calls[0])
            self.assertIn("inputs[target_chain]=" + hashlib.sha256(b"new").hexdigest(), calls[0])
            (archive / "chain.jsonl").unlink()
            for current in ("old", ""):
                result = subprocess.run(
                    [shutil.which("bash"), "-ec", script],
                    cwd=temp,
                    env=dict(env, CURRENT=current, ROOT=root.as_posix()),
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("We could not confirm that the daily lists match.", result.stdout.decode())
                self.assertIn("暂时无法确认每日清单一致，已暂停发布。", result.stdout.decode())
            self.assertEqual(len((folder / "dispatched").read_text().splitlines()), 2)

    def test_pull_request_preview_of_a_build_made_before_sealing(self):
        root = Path(HERE).resolve().parents[1]
        script = """
gh() {
  if [[ "$*" == *dispatches* ]]; then echo "$*" >> dispatched; else printf %s "$CURRENT"; fi
}
python() { command python "$ROOT/$@"; }
source "$ROOT/mcp-score/check_publication.sh"
"""
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "_site/mcp/archive"
            archive.mkdir(parents=True)
            (archive / "chain.jsonl").write_bytes(b"old")
            # an unsealed build passes only on a pull request and only with the current list, byte for byte
            for event, current, code in (
                ("pull_request", "old", 0),
                ("pull_request", "new", 1),
                ("workflow_run", "old", 1),
            ):
                env = dict(
                    os.environ,
                    RUNNER_TEMP=temp,
                    GITHUB_REPOSITORY="o/r",
                    GITHUB_EVENT_NAME=event,
                    GITHUB_REF="refs/pull/1/merge",
                    CURRENT=current,
                    ROOT=root.as_posix(),
                )
                result = subprocess.run([shutil.which("bash"), "-ec", script], cwd=temp, env=env, capture_output=True)
                self.assertEqual(result.returncode, code, result.stdout)
            (archive / "chain.jsonl").unlink()
            env = dict(env, GITHUB_EVENT_NAME="pull_request", CURRENT="old")
            result = subprocess.run([shutil.which("bash"), "-ec", script], cwd=temp, env=env, capture_output=True)
            self.assertEqual(result.returncode, 1)
            (archive / "chain.jsonl").write_bytes(b"old")
            # a sealed build that does not match is still refused on a pull request
            (archive / "chain.sha256").write_text(hashlib.sha256(b"old").hexdigest())
            env = dict(env, GITHUB_EVENT_NAME="pull_request", CURRENT="new")
            result = subprocess.run([shutil.which("bash"), "-ec", script], cwd=temp, env=env, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse((Path(temp) / "dispatched").exists())

    def test_recovery_republishes_exact_artifact_or_rebuilds_when_expired(self):
        script = run_block("Retry an unpublished daily list")
        for art, sha, expected in (
            ("7", "a", "site-cloudflare.yml"),
            ("", "a", "mcp-score.yml"),
            ("7", "b", "mcp-score.yml"),
        ):
            with tempfile.TemporaryDirectory() as temp:
                env = dict(
                    os.environ,
                    SHA=sha,
                    GITHUB_SHA="a",
                    RUN="10",
                    GITHUB_REPOSITORY="o/r",
                    ART=art,
                    TARGET_CHAIN="c" * 64,
                )
                stub = 'gh() { if [[ "$*" == *dispatches* ]]; then echo "$*"; else echo "$ART"; fi; }\n'
                result = subprocess.run(
                    [shutil.which("bash"), "-ec", stub + script],
                    cwd=temp,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn(expected, result.stdout)
                self.assertIn("inputs[run]=10" if expected.startswith("site") else "inputs[quick]=true", result.stdout)
                if expected.startswith("mcp"):
                    self.assertIn("inputs[target_chain]=" + "c" * 64, result.stdout)

    def test_an_older_build_publishes_mains_own_finished_build(self):
        code, out, disp, _ = self.run_step(
            self.fresh,
            HEAD="h2",
            RUN_SHA="h1",
            RUN_TITLE="MCP Transparency Score (full)",
            SUCCESS_IDS="5 4",
            ART_RUNS="4",
        )
        self.assertEqual((code, out), (0, "stale=false\nrun=4\n"))
        self.assertEqual(disp, 1)  # the scan's newer data is rebuilt with main's code too

    def test_exercises_committed_after_main_built_are_rebuilt(self):
        code, _, disp, _ = self.run_step(
            self.fresh,
            HEAD="new",
            RUN_SHA="old",
            RUN_TITLE="MCP Transparency Score (trials_only)",
            SUCCESS_IDS="5",
            ART_RUNS="5",
        )
        self.assertEqual((code, disp), (0, 1))

    def test_no_build_of_main_and_none_on_its_way_starts_one(self):
        # a later commit skipped the site build (assets only): nothing else would ever publish main
        code, out, disp, _ = self.run_step(
            self.fresh,
            HEAD="h2",
            RUN_SHA="h1",
            RUN_TITLE="MCP Transparency Score (quick)",
            SUCCESS_IDS="7",
            ART_RUNS="",
        )
        self.assertEqual((code, out, disp), (0, "stale=true\n", 1))

    def test_a_quick_rebuild_by_hand_that_is_behind_publishes_main_and_starts_nothing(self):
        code, out, disp, _ = self.run_step(
            self.fresh,
            HEAD="h2",
            RUN_SHA="h1",
            RUN_TITLE="MCP Transparency Score (quick)",
            SUCCESS_IDS="5",
            ART_RUNS="5",
        )
        self.assertEqual((code, out, disp), (0, "stale=false\nrun=5\n", 0))

    def test_running_build_does_not_prove_current_inputs(self):
        code, out, disp, _ = self.run_step(
            self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (quick)", SUCCESS_IDS="", INPROG="1"
        )
        self.assertEqual((code, out, disp), (0, "stale=true\n", 1))

    def test_scan_starts_rebuild_even_with_another_in_progress(self):
        code, out, disp, _ = self.run_step(
            self.fresh,
            HEAD="h2",
            RUN_SHA="h1",
            RUN_TITLE="MCP Transparency Score (full)",
            SUCCESS_IDS="5",
            ART_RUNS="5",
            INPROG="1",
        )
        self.assertEqual((code, out, disp), (0, "stale=false\nrun=5\n", 1))

    def test_an_api_error_stops_the_step_instead_of_reading_as_no_build(self):
        for fail in ("status=completed", "/artifacts"):
            code, _, disp, _ = self.run_step(
                self.fresh,
                HEAD="h2",
                RUN_SHA="h1",
                RUN_TITLE="MCP Transparency Score (quick)",
                SUCCESS_IDS="5",
                ART_RUNS="",
                FAIL_ON=fail,
            )
            self.assertEqual((code, disp), (1, 0), fail)
        for fail in ("status=completed", "/artifacts"):
            code, _, _, _ = self.run_step(
                self.get,
                RUN_ID="",
                GITHUB_EVENT_NAME="pull_request",
                COMPLETED_IDS="30 29",
                ART_RUNS="29",
                FAIL_ON=fail,
            )
            self.assertEqual(code, 1, fail)

    def test_a_named_build_must_be_mains_newest_site_build(self):
        ok = ".github/workflows/mcp-score.yml\\tmain\\to/r\\th2"
        for run_id, info, want in (
            ("12;x", ok, "digits only"),
            ("12", ".github/workflows/other.yml\\tmain\\to/r\\th2", "not a site build"),
            ("12", ".github/workflows/mcp-score.yml\\tmain\\tfork/r\\th2", "not a site build"),
            ("12", ".github/workflows/mcp-score.yml\\tmain\\to/r\\th1", "main is at h2"),
        ):
            code, _, _, _ = self.run_step(
                self.get, RUN_ID=run_id, GITHUB_EVENT_NAME="workflow_dispatch", RUNINFO=info, HEAD="h2", ART_RUNS="12"
            )
            self.assertEqual(code, 1, (run_id, info))
        code, _, _, summ = self.run_step(
            self.get, RUN_ID="12", GITHUB_EVENT_NAME="workflow_dispatch", RUNINFO=ok, HEAD="h2", ART_RUNS="12"
        )
        self.assertEqual((code, summ), (0, "picked 12 912\n"))

    def test_a_dry_run_never_leads_to_a_deploy(self):
        wf = open(WF).read()
        self.assertIn("!endsWith(github.event.workflow_run.display_title, '(dry)')", wf)
        score = open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml")).read()
        self.assertIn("github.event_name == 'workflow_dispatch' && !inputs.deploy && 'dry'", score)

    def test_without_a_name_the_newest_build_with_a_site_is_used(self):
        code, _, _, summ = self.run_step(
            self.get, RUN_ID="", GITHUB_EVENT_NAME="pull_request", COMPLETED_IDS="30 29 28", ART_RUNS="29"
        )
        self.assertEqual((code, summ), (0, "picked 29 929\n"))


if __name__ == "__main__":
    unittest.main()
