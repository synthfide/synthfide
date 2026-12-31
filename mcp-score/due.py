"""Should a publishing full run go ahead? (used by the "due" job in .github/workflows/mcp-score.yml)

The marker last-full-success.json on the mcp-data branch is written at the very end of a full run that settled the
claim ledger and built the site. Transient errors can retry. Damaged records require confirmation of the original run.

  python due.py REPO DAY      prints run=true or run=false
"""

from completion import done_day, pending, REPAIR, RETRY
import base64, json, subprocess, sys, time


def read_marker(repo, tries=3, wait=20, run=subprocess.run, sleep=time.sleep, *, strict=False):
    """Marker text, "" when there is none yet (404), None when it could not be read."""
    damaged = False
    for i in range(tries):
        r = run(
            ["gh", "api", f"repos/{repo}/contents/last-full-success.json?ref=mcp-data", "--jq", ".content"],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0:
            try:
                text = base64.b64decode("".join(r.stdout.split()), validate=True).decode("utf-8")  # GitHub wraps lines
            except Exception:
                text = None
            if text is not None and done_day(text):
                return text  # read, decoded and a valid marker; anything less is tried again
            damaged = True
        elif "HTTP 404" in (r.stderr or "") + (r.stdout or ""):
            return ""
        print(
            f"::warning::Could not confirm completion (try {i + 1}). / 第 {i + 1} 次未能确认完成记录。", file=sys.stderr
        )
        if i + 1 < tries:
            sleep(wait)
    if damaged and strict:
        raise SystemExit(REPAIR)
    return None


def decide(marker, today):
    return not (marker and done_day(marker) == today)


def check(repo, today):
    marker = read_marker(repo, strict=True)
    if marker is None:
        raise SystemExit(RETRY)
    if marker != "" and (not done_day(marker) or done_day(marker) > today):
        raise SystemExit(REPAIR)
    if not decide(marker, today):
        return "run=false"
    if pending(repo, today):
        raise SystemExit(REPAIR)
    return "run=true"


if __name__ == "__main__":
    print(check(*sys.argv[1:]))
