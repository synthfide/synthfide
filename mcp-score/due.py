"""Should a scheduled full run go ahead? (used by the "due" job in .github/workflows/mcp-score.yml)

The marker last-full-success.json on the mcp-data branch is written at the very end of a full run that settled the
claim ledger and built the site; it holds the UTC day the run started. A scheduled run goes ahead unless the marker
names today. Any failure to read or parse the marker (after 3 tries) means "go ahead": a run too many costs only
time, a run too few can cost a day.

  python due.py REPO DAY      prints run=true or run=false
"""
import base64, json, subprocess, sys, time


def done_day(text):
    """The day in a marker, or None if the text is not a valid marker."""
    try:
        d = json.loads(text)
    except Exception:
        return None
    day = d.get("day") if isinstance(d, dict) else None
    return day if isinstance(day, str) and len(day) == 10 else None


def read_marker(repo, tries=3, wait=20, run=subprocess.run, sleep=time.sleep):
    """Marker text, "" when there is none yet (404), None when it could not be read."""
    for i in range(tries):
        r = run(["gh", "api", f"repos/{repo}/contents/last-full-success.json?ref=mcp-data", "--jq", ".content"],
                capture_output=True, text=True)
        if r.returncode == 0:
            try:
                text = base64.b64decode("".join(r.stdout.split()), validate=True).decode("utf-8")  # GitHub wraps lines
            except Exception:
                text = None
            if text is not None and done_day(text):
                return text  # read, decoded and a valid marker; anything less is tried again
        elif "404" in (r.stderr or "") + (r.stdout or ""):
            return ""
        print(f"::warning::could not read the completion marker (try {i + 1})", file=sys.stderr)
        if i + 1 < tries:
            sleep(wait)
    return None


def decide(marker, today):
    return not (marker and done_day(marker) == today)


if __name__ == "__main__":
    print("run=" + ("true" if decide(read_marker(sys.argv[1]), sys.argv[2]) else "false"))
