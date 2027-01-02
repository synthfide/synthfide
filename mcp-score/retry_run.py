"""Run a full check's last job again when GitHub itself broke it. / GitHub 自身出错时，自动重跑最后一步。

  python retry_run.py OWNER/REPO RUN_ID

Only GitHub's own errors count, and only after the scan finished: nothing is scanned twice.
A failed test or script stays failed, so it is looked at.
GH_TOKEN reads. RERUN_TOKEN starts the job: a run started with the workflow's own token would not start the
site, Worker and other updates that follow it.
"""

from datetime import datetime, timezone
import json
import os
import subprocess
import sys
import time

TITLE = "MCP Transparency Score (full)"
PATH = ".github/workflows/mcp-score.yml"
ATTEMPTS = 3
LAST = "settle"
BROKEN = (
    "GitHub Actions has encountered an internal error",
    "lost communication with the server",
    "The runner has received a shutdown signal",
    "The job was not acquired by Runner",
)
OWN = "Process completed with exit code"  # a script or test of ours failed
OPTIONAL = {"tools", "uptime"}  # continue-on-error in mcp-score.yml: never the reason a run failed


def gh(path, post=False):
    env = dict(os.environ)
    if post:
        env["GH_TOKEN"] = os.environ["RERUN_TOKEN"]
    cmd = ["gh", "api", *(["-X", "POST"] if post else []), path]
    for wait in (None,) if post else (5, 20, None):  # a lost read is tried again; the start is sent once
        try:
            out = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60, env=env).stdout
            return json.loads(out) if out.strip() else None
        except (subprocess.SubprocessError, ValueError):
            if wait is None:
                raise
            time.sleep(wait)


def broken_job(repo, run, today, get):
    """(id of the job to run again, None) or (None, why not)."""
    if (run["path"], run["head_branch"], run["display_title"]) != (PATH, "main", TITLE):
        return None, "not a full run of main"
    if run["status"] != "completed" or run["conclusion"] != "failure":
        return None, "the run did not fail"
    if run["run_attempt"] >= ATTEMPTS:
        return None, f"already tried {ATTEMPTS} times"
    if run["created_at"][:10] != today:
        return None, "the run belongs to an earlier day"
    base = f"repos/{repo}/actions"
    recent = get(f"{base}/workflows/mcp-score.yml/runs?branch=main&created=%3E%3D{today}&per_page=100")["workflow_runs"]
    if any(r["id"] > run["id"] and r["display_title"] == TITLE and r["conclusion"] != "cancelled" for r in recent):
        return None, "a newer full run has taken over"
    jobs = get(f"{base}/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
    failed = [j for j in jobs if j["conclusion"] not in ("success", "skipped") and j["name"] not in OPTIONAL]
    if [j["name"] for j in failed] != [LAST] or not any(
        j["name"] == "scan" and j["conclusion"] == "success" for j in jobs
    ):
        return None, "the scan did not finish, or another job failed"
    notes = [n["message"] or "" for n in get(f"repos/{repo}/check-runs/{failed[0]['id']}/annotations?per_page=100")]
    if len(notes) >= 100 or any(OWN in n for n in notes) or not any(text in n for n in notes for text in BROKEN):
        return None, f"{LAST} failed for its own reason"
    return failed[0]["id"], None


def main(repo, number, today=None, get=gh, start=None):
    today = today or datetime.now(timezone.utc).date().isoformat()
    run = get(f"repos/{repo}/actions/runs/{int(number)}")
    job, stop = broken_job(repo, run, today, get)
    if stop:
        print(f"Not run again: {stop}. / 不自动重跑。")
        return False
    (start or (lambda path: gh(path, post=True)))(f"repos/{repo}/actions/jobs/{job}/rerun")
    print(
        f"GitHub's own error: the last job started again (attempt {run['run_attempt'] + 1}). / GitHub 自身出错，已自动重跑最后一步。"
    )
    return True


if __name__ == "__main__":
    main(*sys.argv[1:])
