"""site-cloudflare.yml picks what to publish: never a build older than main, and a site never left behind main.
The two shell steps run here against a stand-in for gh."""
import os, shutil, stat, subprocess, tempfile, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.join(HERE, "..", "..", ".github", "workflows", "site-cloudflare.yml")
FAKE_GH = r'''#!/bin/bash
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
'''


def run_block(name):
    """The `run: |` script of the step with this name (no YAML library on the deploy runner)."""
    lines = open(WF).read().split("\n")
    i = lines.index(f"      - name: {name}")
    while lines[i].strip() != "run: |":
        i += 1
    body = []
    for line in lines[i + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= 8:
            break
        body.append(line)
    return textwrap.dedent("\n".join(body)) + "\n"


class Pick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fresh = run_block("Built from the current main?")
        g = run_block("Get the latest published build")
        cls.get = g[:g.index('echo "build: run $run, artifact $art"')] + 'echo "picked $run $art" >> "$GITHUB_STEP_SUMMARY"\n'

    def run_step(self, script, **env):
        d = self.enterContext(tempfile.TemporaryDirectory())
        gh = os.path.join(d, "gh")
        with open(gh, "w", newline="\n") as script_file:
            script_file.write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        for f in ("calls", "out", "sum"):
            open(os.path.join(d, f), "w").close()
        e = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], GITHUB_REPOSITORY="o/r", CALLS=os.path.join(d, "calls"),
                 GITHUB_OUTPUT=os.path.join(d, "out"), GITHUB_STEP_SUMMARY=os.path.join(d, "sum"), **env)
        r = subprocess.run([shutil.which("bash") or "bash", "-eo", "pipefail", "-c", script], env=e, capture_output=True, text=True)
        read = lambda f: open(os.path.join(d, f)).read()  # noqa: E731
        return r.returncode, read("out"), read("calls").count("dispatched\n"), read("sum")

    def test_an_older_build_publishes_mains_own_finished_build(self):
        code, out, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (full)", SUCCESS_IDS="5 4", ART_RUNS="4")
        self.assertEqual((code, out), (0, "stale=false\nrun=4\n"))
        self.assertEqual(disp, 1)  # the scan's newer data is rebuilt with main's code too

    def test_no_build_of_main_and_none_on_its_way_starts_one(self):
        # a later commit skipped the site build (assets only): nothing else would ever publish main
        code, out, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (quick)", SUCCESS_IDS="7", ART_RUNS="")
        self.assertEqual((code, out, disp), (0, "stale=true\n", 1))

    def test_a_quick_rebuild_by_hand_that_is_behind_publishes_main_and_starts_nothing(self):
        code, out, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (quick)", SUCCESS_IDS="5", ART_RUNS="5")
        self.assertEqual((code, out, disp), (0, "stale=false\nrun=5\n", 0))

    def test_a_build_on_its_way_is_awaited(self):
        code, out, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (quick)", SUCCESS_IDS="", INPROG="1")
        self.assertEqual((code, out, disp), (0, "stale=true\n", 0))

    def test_a_scan_with_a_build_of_main_on_its_way_starts_nothing(self):
        code, out, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (full)", SUCCESS_IDS="5", ART_RUNS="5", INPROG="1")
        self.assertEqual((code, out, disp), (0, "stale=false\nrun=5\n", 0))

    def test_an_api_error_stops_the_step_instead_of_reading_as_no_build(self):
        for fail in ("status=completed", "/artifacts", "status=in_progress", "status=queued"):
            code, _, disp, _ = self.run_step(self.fresh, HEAD="h2", RUN_SHA="h1", RUN_TITLE="MCP Transparency Score (quick)", SUCCESS_IDS="5", ART_RUNS="", FAIL_ON=fail)
            self.assertEqual((code, disp), (1, 0), fail)
        for fail in ("status=completed", "/artifacts"):
            code, _, _, _ = self.run_step(self.get, RUN_ID="", GITHUB_EVENT_NAME="pull_request", COMPLETED_IDS="30 29", ART_RUNS="29", FAIL_ON=fail)
            self.assertEqual(code, 1, fail)

    def test_a_named_build_must_be_mains_newest_site_build(self):
        ok = ".github/workflows/mcp-score.yml\\tmain\\to/r\\th2"
        for run_id, info, want in (("12;x", ok, "digits only"),
                                   ("12", ".github/workflows/other.yml\\tmain\\to/r\\th2", "not a site build"),
                                   ("12", ".github/workflows/mcp-score.yml\\tmain\\tfork/r\\th2", "not a site build"),
                                   ("12", ".github/workflows/mcp-score.yml\\tmain\\to/r\\th1", "main is at h2")):
            code, _, _, _ = self.run_step(self.get, RUN_ID=run_id, GITHUB_EVENT_NAME="workflow_dispatch", RUNINFO=info, HEAD="h2", ART_RUNS="12")
            self.assertEqual(code, 1, (run_id, info))
        code, _, _, summ = self.run_step(self.get, RUN_ID="12", GITHUB_EVENT_NAME="workflow_dispatch", RUNINFO=ok, HEAD="h2", ART_RUNS="12")
        self.assertEqual((code, summ), (0, "picked 12 912\n"))

    def test_a_dry_run_never_leads_to_a_deploy(self):
        wf = open(WF).read()
        self.assertIn("!endsWith(github.event.workflow_run.display_title, '(dry)')", wf)
        score = open(os.path.join(HERE, "..", "..", ".github", "workflows", "mcp-score.yml")).read()
        self.assertIn("github.event_name == 'workflow_dispatch' && !inputs.deploy && 'dry'", score)

    def test_without_a_name_the_newest_build_with_a_site_is_used(self):
        code, _, _, summ = self.run_step(self.get, RUN_ID="", GITHUB_EVENT_NAME="pull_request", COMPLETED_IDS="30 29 28", ART_RUNS="29")
        self.assertEqual((code, summ), (0, "picked 29 929\n"))


if __name__ == "__main__":
    unittest.main()
