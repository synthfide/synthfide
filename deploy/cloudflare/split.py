"""Split the built site into Cloudflare Workers that serve static assets only.

A Worker holds at most 20,000 files on the free plan, and the site holds about 300,000 (three files for each of
about 96,000 MCP servers, plus score cards). Requests for static assets are free and unlimited, so the site is
spread over several asset-only Workers, each bound to URL-prefix routes; when several routes match a request,
Cloudflare picks the most specific one. No code runs on a request, and nothing is billed per request.

  python split.py SITE OUT HOST [HOST ...] [--live live-routes.json]

writes OUT/plan.json (every route pattern and the Worker it points to) and OUT/<worker>/{wrangler.toml,public/}.
--live gives the routes as they are now ({pattern: worker}): a Worker then also keeps the files of the routes that
point to it today, so no URL is missing while the routes move to their new Workers.
"""
import json
import os
import shutil
import sys

LIMIT = 19_000
CAP = LIMIT - 902     # room for moved routes, 404.html and _headers
GROUP = 15_000         # files behind one route prefix before it is split further
# directories of one file per server or agent: split over as many Workers as they need
BULK = ("mcp/s/", "mcp/api/", "mcp/badge/", "mcp/card/en/", "mcp/card/zh/", "agents/a/", "agents/api/",
        "mcp/browse/", "agents/page/", "explorers")  # one page, with a route of its own, also without the last slash: synthfide.com/explorer* belongs to another Worker (mcp-server/owner)
PREFIX = "synthfide-site-"
HEADERS = """/*
  Access-Control-Allow-Origin: *
  Cache-Control: public, max-age=600
https://preview.synthfide.com/*
  X-Robots-Tag: noindex
"""  # the same headers as GitHub Pages; the preview host is kept out of search results


def files(site):
    out = []
    for d, _, fs in os.walk(site):
        for f in fs:
            out.append(os.path.relpath(os.path.join(d, f), site).replace(os.sep, "/"))
    return sorted(out)


def groups(keys, prefix=""):
    """Route prefixes for one bulk directory: a prefix keeps what its more specific prefixes do not take.
    Returns [(prefix, [keys])], most specific first."""
    if len(keys) <= GROUP:
        return [(prefix, keys)]
    by = {}
    for k in keys:
        by.setdefault(k[len(prefix)], []).append(k)
    out, rest = [], list(keys)
    for c, ks in sorted(by.items(), key=lambda x: (-len(x[1]), x[0])):
        if len(rest) <= GROUP:
            break
        out += groups(ks, prefix + c)
        taken = set(ks)
        rest = [k for k in rest if k not in taken]
    return out + [(prefix, rest)]


def plan(paths):
    """[(route path pattern, [files])]: one entry per route, plus the catch-all '' for everything else."""
    bulk = {b: [] for b in BULK}
    other = []
    for p in paths:
        b = next((b for b in BULK if p.startswith(b)), None)
        (bulk[b] if b else other).append(p)
    routes = []
    for b, ps in bulk.items():
        if ps:
            routes += [(g, ks) for g, ks in groups(ps, b) if ks]
    if len(other) > CAP:
        raise SystemExit(f"{len(other)} files outside the bulk directories: more than one Worker holds")
    return routes + [("", other)]


def pack(routes):
    """Workers in a stable order: the catch-all first, then routes filled in path order."""
    workers = [[routes[-1]]]
    cur, n = None, 0
    for r in sorted(routes[:-1], key=lambda r: r[0]):
        if cur is None or n + len(r[1]) > CAP:
            cur, n = [], 0
            workers.append(cur)
        cur.append(r)
        n += len(r[1])
    return workers


def resolve(path, table):
    """The pattern Cloudflare picks for a request path: the longest matching route prefix."""
    best = None
    for pat in table:
        if path.startswith(pat) and (best is None or len(pat) > len(best)):
            best = pat
    return best


MAX_FILE = 25 * 1024 * 1024  # bytes; the largest file a Worker serves as a static asset


def main(site, out, hosts, live=None):
    paths = files(site)
    big = [p for p in paths if os.path.getsize(os.path.join(site, p)) > MAX_FILE]
    if big:
        raise SystemExit(f"over 25 MiB, which a Worker cannot serve: {big[:5]}")
    routes = plan(paths)
    workers = pack(routes)
    names = [f"{PREFIX}{i:02d}" for i in range(len(workers))]
    table = {pat: names[i] for i, w in enumerate(workers) for pat, _ in w}
    held = {names[i]: {f for _, fs in w for f in fs} for i, w in enumerate(workers)}
    # Proof that every file is reachable: the route Cloudflare picks for its URL points to the Worker that holds it.
    for p in paths:
        url = p[:-len("index.html")] if p.endswith("/index.html") else p
        w = table[resolve(url, table)]
        if p not in held[w]:
            raise SystemExit(f"{p} is routed to {w}, which does not hold it")
    if live:  # keep serving what today's routes send to a Worker until the new routes are in place
        for pat, w in live.items():
            if w in held and pat in table and table[pat] != w:
                extra = {f for r, fs in routes if r == pat for f in fs}
                if len(held[w] | extra) <= min(LIMIT - 2, CAP + 900):
                    held[w] |= extra
    if any(len(fs | {"404.html", "_headers"}) > LIMIT for fs in held.values()):
        raise SystemExit("Worker file limit exceeded")
    if os.path.exists(out):
        shutil.rmtree(out)
    for w in names:
        pub = os.path.join(out, w, "public")
        for f in sorted(held[w]):
            dst = os.path.join(pub, f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.link(os.path.join(site, f), dst) if hasattr(os, "link") else shutil.copy(os.path.join(site, f), dst)
        if os.path.exists(os.path.join(site, "404.html")):  # every Worker answers a missing page with the same page
            dst = os.path.join(pub, "404.html")
            if not os.path.exists(dst):
                os.makedirs(pub, exist_ok=True)
                shutil.copy(os.path.join(site, "404.html"), dst)
        with open(os.path.join(pub, "_headers"), "w") as fh:
            fh.write(HEADERS)
        with open(os.path.join(out, w, "wrangler.toml"), "w") as fh:
            fh.write(f'name = "{w}"\ncompatibility_date = "2026-12-01"\nworkers_dev = false\npreview_urls = false\n\n'
                     '[assets]\ndirectory = "./public"\nhtml_handling = "auto-trailing-slash"\nnot_found_handling = "404-page"\n')
    pl = {"workers": names, "files": len(paths),
          "routes": [{"pattern": f"{h}/{pat}*", "worker": table[pat]} for h in hosts for pat in sorted(table)],
          "held": {w: len(held[w]) for w in names}}
    with open(os.path.join(out, "plan.json"), "w") as fh:
        json.dump(pl, fh, indent=1)
    print(f"{len(paths)} files, {len(names)} Workers, {len(table)} routes per host;",
          " ".join(f"{w}={len(held[w])}" for w in names))
    return pl


if __name__ == "__main__":
    a = sys.argv[1:]
    live = None
    if "--live" in a:
        i = a.index("--live")
        live = json.load(open(a[i + 1]))
        del a[i:i + 2]
    main(a[0], a[1], a[2:], live)
