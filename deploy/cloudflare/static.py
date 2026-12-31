"""The small, often edited files of the site, published on their own in about a minute.

  python static.py build OUT                 OUT/{wrangler.toml,public/} from the repository as it is
  python static.py ahead HOST [HOST ...]     before the deploy: routes for files the site does not have yet
  python static.py routes HOST [HOST ...]    one exact route per file on each host, to the Worker synthfide-static
  python static.py check https://HOST [...]  every file served byte for byte as built (waits up to a minute)

The home pages, llms.txt, assets/ (logo, fonts, site.css), the tier medals, the MCP pages' mcp.css and mcp.js
and the agents pages' agents.css change far more often than the 96,000 generated pages. Each has an exact route (a route
without a wildcard), which wins over the wildcard routes of the big site Workers, so a change to them needs
neither a site build nor an upload of the big Workers. The big Workers keep their own copies as a fallback.
"""

import hashlib
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import split  # noqa: E402

# a pull request publishes to its own Worker, routed on the preview host only; a merge moves the routes back
WORKER = os.environ.get("STATIC_WORKER", "synthfide-static")
FAMILY = "synthfide-static"
# a minute in the browser, not ten as for the generated pages, so an edit shows on the next visit (a revisit
# costs a 304 answer, not the file)
HEADERS = (
    split.HEADERS.replace("max-age=600", "max-age=60")
    + """/assets/gallery/*
  ! Cache-Control
  Cache-Control: public, max-age=31536000, immutable
"""
)
COPIED = (
    "index.html",
    "zh/index.html",
    "records/index.html",
    "check-first/index.html",
    "llms.txt",
    ".well-known/ai-catalog.json",
)
# folders in the repository and where the site serves them; a page and every picture it shows belong here together
DIRS = {"assets": "assets", "mcp-score/static/medals": "mcp/medals"}


def mcp_js(dawn=False):
    """Use the full site builder so either publisher can serve the same pages."""
    d = os.path.join(REPO, "mcp-score")
    sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location("mcp_build", os.path.join(d, "build.py"))
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return (b.dawn_js() if dawn else b.mcp_js()).encode("utf-8")


def with_current_icons(files):
    """A browser keeps a tab icon for weeks under its address, so each page here names its icons by content:
    assets/favicon.ico becomes assets/favicon.<fingerprint>.ico, served next to the plain file. The fingerprint is
    in the path because an exact route never matches an address with ?v=..."""
    out = dict(files)

    def named(m):
        stem, ext = os.path.splitext(m[2])
        data = files[m[2]]
        path = f"{stem}.{hashlib.sha256(data).hexdigest()[:10]}{ext}"
        out[path] = data
        return m[1] + path

    for p in [p for p in files if p.endswith(".html")]:
        out[p] = re.sub(
            r'(<link rel="(?:icon|apple-touch-icon)"[^>]* href="[./]*)([^"]+)', named, files[p].decode("utf-8")
        ).encode("utf-8")
    return out


def with_gallery_paths(files):
    """Exact Worker routes need the version in the path. Keep plain images for older pages."""
    out = dict(files)

    def named(match):
        path, version = match.groups()
        data = files["assets/" + path]
        if hashlib.sha256(data).hexdigest()[:10] != version:
            raise ValueError(f"Stale version of {path}, rebuild the home pages")
        alias = f"assets/gallery/{version}/{path}"
        out[alias] = data
        return alias

    for page in ("index.html", "zh/index.html"):
        out[page] = re.sub(
            r"assets/((?:art|planets)/[\w-]+\.webp)\?v=([0-9a-f]{10})", named, files[page].decode("utf-8")
        ).encode("utf-8")
    return out


def files(repo=REPO):
    """{site path: bytes} of every file this Worker serves."""
    out = {p: open(os.path.join(repo, p), "rb").read() for p in COPIED}
    for top, served in DIRS.items():
        for d, _, fs in os.walk(os.path.join(repo, top)):
            for f in fs:
                full = os.path.join(d, f)
                out[served + "/" + os.path.relpath(full, os.path.join(repo, top)).replace(os.sep, "/")] = open(
                    full, "rb"
                ).read()
    out["mcp/mcp.css"] = open(os.path.join(repo, "mcp-score", "static", "mcp.css"), "rb").read()
    out["mcp/mcp.js"] = mcp_js()
    out["mcp/dawn.js"] = mcp_js(True)
    out["mcp/dawn.css"] = open(os.path.join(repo, "mcp-score/static/dawn.css"), "rb").read()
    out["agents/dawn.css"] = open(os.path.join(repo, "agents/dawn.css"), "rb").read()
    out["agents/agents.css"] = open(os.path.join(repo, "agents", "agents.css"), "rb").read()
    out["favicon.ico"] = out[
        "assets/favicon.ico"
    ]  # where services that show a site's icon look first, without reading a page
    return with_gallery_paths(with_current_icons(out))


PATHS = None


def paths():
    """Site paths served by this Worker (for verify.py, which leaves them to this file's check)."""
    global PATHS
    if PATHS is None:
        PATHS = set(files())
    return PATHS


def url(p):
    """The URL path a file is served at: index.html at / and zh/index.html at /zh/."""
    return p[: -len("index.html")] if p == "index.html" or p.endswith("/index.html") else p


def build(out):
    pub = os.path.join(out, "public")
    for p, data in files().items():
        dst = os.path.join(pub, p)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(data)
    with open(os.path.join(pub, "_headers"), "w") as fh:
        fh.write(HEADERS)
    with open(os.path.join(out, "wrangler.toml"), "w") as fh:
        fh.write(
            f'name = "{WORKER}"\ncompatibility_date = "2026-12-01"\nworkers_dev = false\npreview_urls = false\n\n'
            '[assets]\ndirectory = "./public"\nhtml_handling = "auto-trailing-slash"\nnot_found_handling = "none"\n'
        )
    print(f"{len(files())} files for {WORKER}")


def patterns(hosts):
    return {f"{h}/{url(p)}" for h in hosts for p in files()}


def ahead(hosts):
    """Route the files the site answers 404 for, before the new version is deployed. The page that shows a new
    picture and the picture then appear together. A file the site already serves keeps its route until `routes`,
    so it is never missing in between."""
    import routes as R
    import verify

    z = R.zone_id()
    have = {r["pattern"] for r in R.routes(z)}
    new = [p for p in sorted(patterns(hosts) - have) if verify.get("https://" + p)[0] == 404]
    for pat in new:
        R.call("POST", f"/zones/{z}/workers/routes", {"pattern": pat, "script": WORKER})
    print(f"routes ahead of the deploy: {len(new)}")


def routes(hosts):
    import routes as R

    z = R.zone_id()
    want = patterns(hosts)
    have = {r["pattern"]: r for r in R.routes(z)}
    made = removed = 0
    for pat in sorted(want):
        r = have.get(pat)
        if r is None:
            R.call("POST", f"/zones/{z}/workers/routes", {"pattern": pat, "script": WORKER})
            made += 1
        elif r.get("script") != WORKER:
            if r.get("script") and not r["script"].startswith((split.PREFIX, FAMILY)):
                raise SystemExit(f"route {pat} belongs to {r['script']}, which this deploy does not manage")
            R.call("PUT", f"/zones/{z}/workers/routes/{r['id']}", {"pattern": pat, "script": WORKER})
            made += 1
    for pat, r in have.items():  # a file removed from the repository goes back to the big Workers
        if r.get("script") == WORKER and R.host(pat) in hosts and pat not in want:
            R.call("DELETE", f"/zones/{z}/workers/routes/{r['id']}")
            removed += 1
    print(f"routes: {len(want)} for {WORKER}, {made} added or moved, {removed} removed")


def problem(base, p, want):
    import verify

    code, body, h = verify.get(f"{base}/{url(p)}")
    body = verify.served_file(body)
    if code != 200 or hashlib.sha256(body).digest() != hashlib.sha256(want).digest():
        return f"{code} {p}: {len(body)} bytes served, {len(want)} built"
    if h.get("Access-Control-Allow-Origin") != "*":
        return f"no CORS header {p}"
    return None


def check(base, rounds=7, wait=10):
    """A new version reaches every Cloudflare location within seconds; a file still old is asked again."""
    import time

    fs = files()
    left = sorted(fs)
    bad = []
    for i in range(rounds):
        bad = [(p, b) for p in left for b in [problem(base, p, fs[p])] if b]
        left = [p for p, _ in bad]
        if not left or i == rounds - 1:
            break
        time.sleep(wait)
    bad = [b for _, b in bad]
    print(f"{len(fs)} files checked on {base}; {len(bad)} problems")
    for b in bad:
        print("  " + b)
    return not bad


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "build":
        build(args[0])
    elif cmd == "ahead":
        ahead(args)
    elif cmd == "routes":
        routes(args)
    elif cmd == "check":
        sys.exit(0 if all([check(b) for b in args]) else 1)
    else:
        raise SystemExit(__doc__)
