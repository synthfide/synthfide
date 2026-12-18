"""Is a built agents folder complete? Standard library only, so the site job can run it without the
agents job's dependencies:  python agents/site_check.py BUILD_DIR   (exit 1 and the problems when not)."""
import json, os, re, sys

ID_RE = re.compile(r"^(?!.*(^|/)\.\.?(/|$))[a-z0-9-]+(\.[a-z0-9-]+)+(/[A-Za-z0-9._~-]+)*$")  # host[/path], no "." or ".." segment


def check(out):
    """Problems with a built agents folder (empty when it is complete): the index lists at least one agent;
    every listed agent's data parses and names that agent, and its page is a whole HTML document; the
    shared pages are whole too. The site job copies a restored build only when this is empty."""
    base = os.path.join(out, "agents")
    try:
        with open(os.path.join(base, "api", "index.json"), encoding="utf-8") as f:
            ids = [a[0] for a in json.load(f)["agents"]]
    except Exception as e:
        return [f"index unreadable ({type(e).__name__})"]
    bad = [] if ids else ["index lists no agents"]

    def whole_page(path):
        try:
            with open(path, "rb") as f:
                text = f.read()
        except OSError:
            return False
        return text.lstrip().lower().startswith(b"<!doctype html") and text.rstrip().lower().endswith(b"</html>")
    for f in ("index.html", "verify/index.html", "delegation/index.html"):
        if not whole_page(os.path.join(base, f)):
            bad.append("incomplete " + f)
    if not os.path.isfile(os.path.join(base, "agents.css")) or not os.path.getsize(os.path.join(base, "agents.css")):
        bad.append("missing agents.css")
    for i in ids:
        if not isinstance(i, str) or not ID_RE.match(i):
            bad.append(f"bad id {i!r}"[:80])
            continue
        try:
            with open(os.path.join(base, "api", i + ".json"), encoding="utf-8") as f:
                if json.load(f).get("id") != i:
                    bad.append("data names another agent: " + i)
        except Exception as e:
            bad.append(f"data unreadable for {i} ({type(e).__name__})")
        if not whole_page(os.path.join(base, "a", i, "index.html")):
            bad.append("incomplete page for " + i)
    return bad


if __name__ == "__main__":
    problems = check(sys.argv[1])
    print("\n".join(problems[:20]) or "agent profiles complete")
    sys.exit(1 if problems else 0)
