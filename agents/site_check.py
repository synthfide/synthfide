"""Is a built agents folder complete? Standard library only, so the site job can run it without the
agents job's dependencies:  python agents/site_check.py BUILD_DIR   (exit 1 and the problems when not)."""
import json, os, re, sys

ID_RE = re.compile(r"^(?!.*(^|/)\.\.?(/|$))[a-z0-9-]+(\.[a-z0-9-]+)+(/[A-Za-z0-9._~-]+)*$")  # host[/path], no "." or ".." segment


def check(out):
    """Problems with a built agents folder (empty when it is complete): every agent in the index has its page
    and its data, and the shared pages exist. The site job copies a restored build only when this is empty."""
    base = os.path.join(out, "agents")
    try:
        idx = json.load(open(os.path.join(base, "api", "index.json"), encoding="utf-8"))
        ids = [a[0] for a in idx["agents"]]
    except Exception as e:
        return [f"index unreadable ({type(e).__name__})"]
    bad = [f for f in ("index.html", "verify/index.html", "agents.css") if not os.path.isfile(os.path.join(base, f))]
    for i in ids:
        if not isinstance(i, str) or not ID_RE.match(i):
            bad.append(f"bad id {i!r}"[:80])
            continue
        for f in (os.path.join(base, "api", i + ".json"), os.path.join(base, "a", i, "index.html")):
            try:
                if os.path.getsize(f) == 0:
                    bad.append("empty " + f)
            except OSError:
                bad.append("missing " + f)
    try:
        for i in ids[:1]:
            json.load(open(os.path.join(base, "api", i + ".json"), encoding="utf-8"))
    except Exception:
        bad.append("profile data unreadable")
    return bad



if __name__ == "__main__":
    problems = check(sys.argv[1])
    print("\n".join(problems[:20]) or "agent profiles complete")
    sys.exit(1 if problems else 0)
