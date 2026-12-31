"""Is a built agents folder complete? Standard library only, so the site job can run it without the
agents job's dependencies:  python agents/site_check.py BUILD_DIR   (exit 1 and the problems when not).
  python agents/site_check.py fresh SITE_DIR URL   exit 1 when the build's agent data is older than the data
                                                   live at URL (agents/api/manifest.json), so an old build
                                                   never replaces newer data; a host with no manifest yet passes."""

import gzip, json, os, re, sys, urllib.error, urllib.request

ID_RE = re.compile(
    r"^(?!.*(^|/)\.\.?(/|$))[a-z0-9-]+(\.[a-z0-9-]+)+(/[A-Za-z0-9._~-]+)*$"
)  # host[/path], no "." or ".." segment


def check_suggestion_size(raw):
    compressed = len(gzip.compress(raw, mtime=0))
    if len(raw) > 600_000 or compressed > 150_000:
        # The site job can reuse old profiles after a scan outage, never after a size violation.
        if output := os.environ.get("SUGGEST_OUTPUT"):
            with open(output, "a", encoding="utf-8") as f:
                print("oversize=true", file=f)
        raise SystemExit(f"suggest.json too large: {len(raw)} bytes raw, {compressed} bytes gzip")


def check_lists(base, ids, bad):
    from hashlib import sha256

    with open(os.path.join(base, "dawn.css"), encoding="utf-8") as f:
        css = f.read()
        if not css.strip():
            bad.append("empty dawn.css")
    version = sha256(css.encode()).hexdigest()[:10]
    with open(os.path.join(base, "api", "filter.json"), encoding="utf-8") as f:
        rows = json.load(f)
    if (
        not isinstance(rows, list)
        or not rows
        or len(rows) != len(ids)
        or any(not isinstance(row, list) or len(row) != 8 or row[0] != i for row, i in zip(rows, ids))
    ):
        bad.append("filter.json differs from the directory")

    count = (len(ids) + 99) // 100
    pages = os.path.join(base, "page")
    if (set(os.listdir(pages)) if os.path.isdir(pages) else set()) != {str(n) for n in range(2, count + 1)}:
        bad.append("wrong number of list pages")
    for n in range(1, count + 1):
        root = "../" if n == 1 else "../../../"
        path = base if n == 1 else os.path.join(pages, str(n))
        with open(os.path.join(path, "index.html"), encoding="utf-8") as f:
            text = f.read()
        if (
            not text.lstrip().lower().startswith("<!doctype html")
            or not text.rstrip().lower().endswith("</html>")
            or f'href="{root}agents/dawn.css?v={version}"' not in text
        ):
            bad.append(f"incomplete page {n}")
        body = text.partition('id="alist"')[2].partition("<tbody>")[2].partition("</tbody>")[0]
        if re.findall(r'href="' + re.escape(root) + r'agents/a/([^"]+)/"', body) != ids[(n - 1) * 100 : n * 100]:
            bad.append(f"wrong profile links on page {n}")
        pager = text.partition('id="apager"')[2].partition("</section>")[0]

        def target(i):
            return root + ("agents/" if i == 1 else f"agents/page/{i}/") + "#alist"

        links = []
        if n > 1:
            links.append(("prev", target(n - 1)))
        links.extend(
            ("", target(i))
            for i in range(1, count + 1)
            if i != n and (count <= 50 or abs(i - n) <= 4 or i in (1, count))
        )
        if n < count:
            links.append(("next", target(n + 1)))
        if (
            re.findall(r'<a (?:rel="([^"]+)" )?href="([^"]+)"', pager) != links
            or count > 1
            and f'aria-current="page">{n}</span>' not in pager
        ):
            bad.append(f"wrong pagination on page {n}")


def check(out):
    """Problems with a built agents folder (empty when it is complete): the index lists at least one agent;
    every listed agent's data parses and names that agent, and its page is a whole HTML document; the
    shared pages are whole too. The site job copies a restored build only when this is empty."""
    base = os.path.join(out, "agents")
    try:
        with open(os.path.join(base, "api", "index.json"), encoding="utf-8") as f:
            rows = json.load(f)["agents"]
            ids = [a[0] for a in rows]
        with open(os.path.join(base, "api", "suggest.json"), encoding="utf-8") as f:
            if json.load(f) != {"agents": [row[:2] for row in rows]}:
                return ["suggestions differ from the directory"]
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
    try:
        with open(os.path.join(base, "index.html"), encoding="utf-8") as f:
            first = f.read()
        if (
            "agents/dawn.css" in first
            or "agents/api/filter.json" in first
            or os.path.exists(os.path.join(base, "api", "filter.json"))
            or os.path.exists(os.path.join(base, "dawn.css"))
        ):
            check_lists(base, ids, bad)
    except (OSError, ValueError) as e:
        bad.append(f"unreadable directory ({type(e).__name__})")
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


def older_than_live(site, url, fetch=None):
    """A reason when the build's data_as_of is older than the live one, else None. Unreadable live data stops."""
    try:
        with open(os.path.join(site, "agents", "api", "manifest.json"), encoding="utf-8") as f:
            mine = json.load(f).get("data_as_of")
    except FileNotFoundError:
        return None  # this build has no agent profiles: nothing of them is replaced
    try:
        body = (
            fetch(url)
            if fetch
            else urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": "synthfide-deploy"}), timeout=30
            ).read()
        )
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # nothing published yet
        return f"live data unreadable (HTTP {e.code})"
    except Exception as e:
        return f"live data unreadable ({type(e).__name__})"
    try:
        live = json.loads(body).get("data_as_of")
    except Exception:
        return "live data unreadable (not JSON)"
    if live and (not mine or mine < live):
        return f"build data from {mine} is older than the live data from {live}"
    return None


if __name__ == "__main__" and sys.argv[1:2] == ["size"]:
    path = os.path.join(sys.argv[2], "agents", "api", "suggest.json")
    if os.path.isfile(path):
        with open(path, "rb") as f:
            check_suggestion_size(f.read())
elif __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "fresh":
    why = older_than_live(sys.argv[2], sys.argv[3])
    print(why or "agent data is not older than the live data")
    sys.exit(1 if why else 0)
elif __name__ == "__main__":
    problems = check(sys.argv[1])
    print("\n".join(problems[:20]) or "agent profiles complete")
    sys.exit(1 if problems else 0)
