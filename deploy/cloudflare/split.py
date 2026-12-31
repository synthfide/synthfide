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
CAP = LIMIT - 902  # room for moved routes, 404.html and _headers
GROUP = 15_000  # files behind one route prefix before it is split further
# directories of one file per server or agent: split over as many Workers as they need
BULK = (
    "mcp/s/",
    "mcp/api/",
    "mcp/badge/",
    "mcp/card/en/",
    "mcp/card/zh/",
    "agents/a/",
    "agents/api/",
    "mcp/browse/",
    "agents/page/",
    "explorers",
)  # one page, with a route of its own, also without the last slash: synthfide.com/explorer* belongs to another Worker (mcp-server/owner)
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


def matcher(patterns):
    """Equivalent to resolve, with work bounded by distinct prefix lengths."""
    lengths = sorted({len(p) for p in patterns}, reverse=True)

    def match(url):
        for n in lengths:
            if url[:n] in patterns:
                return url[:n]
        return None

    return match


def slash_edges(paths, match):
    """Pages whose address without the last slash belongs to another route, such as /mcp/browse. The Worker
    of that route needs the page too: only a Worker that holds it redirects to the address with the slash."""
    return [
        p
        for p in paths
        if p.endswith("/index.html") and match(p[: -len("/index.html")]) != match(p[: -len("index.html")])
    ]


def allocate(paths, live=None, occupied=()):
    """Reserve every live destination first. Keep old prefixes, adding only more
    specific ones. With longest-first updates a URL therefore goes straight
    from its live owner to its final owner, even after an interrupted deploy."""
    snapshots = live if isinstance(live, list) else [live or {}]
    current = {p: w for snapshot in snapshots for p, w in snapshot.items()}
    # Every owner in any snapshot: after an interrupted switch two hosts can send one prefix to different Workers.
    held = {w: set() for w in sorted({w for snapshot in snapshots for w in snapshot.values()})}
    reserved = set(occupied) | held.keys()
    if len(reserved) > 100:
        raise SystemExit("Worker limit exceeded before upload")
    matchers = [(matcher(t), t) for i, t in enumerate(snapshots) if t and t not in snapshots[:i]]
    prefixes = set(current).union(BULK, [""])
    match = matcher(prefixes)
    blocks = {}
    for p in paths:
        url = p[: -len("index.html")] if p.endswith("/index.html") else p
        blocks.setdefault(match(url), []).append(p)
        for lookup, snapshot in matchers:
            owner = snapshot.get(lookup(url))
            if owner:
                held[owner].add(p)

    for lookup, snapshot in matchers:  # the address without the slash keeps answering while the routes move
        for p in slash_edges(paths, lookup):
            owner = snapshot.get(lookup(p[: -len("/index.html")]))
            if owner:
                held[owner].add(p)

    for w, files in held.items():
        if len(files | {"404.html", "_headers"}) > LIMIT:
            raise SystemExit(
                f"{w}: live routes require {len(files)} files before switching; "
                f"cannot fit within {LIMIT} including shared files, stopping before upload"
            )

    table = dict(current)
    if "" not in current:
        # First deploy (or only isolated live routes). Preserve the cold packing order.
        workers = pack(plan(paths))
        for i, worker in enumerate(workers):
            w = f"{PREFIX}{i:02d}"
            for pat, files in worker:
                table[pat] = w
                held.setdefault(w, set()).update(files)
    else:
        # An individual prefix can grow past CAP between builds. Split just
        # its remaining paths, leaving all established child routes alone.
        for pat, files in list(blocks.items()):
            if len(files) > CAP and pat.startswith(BULK):
                del blocks[pat]
                blocks.update((key, part) for key, part in groups(files, pat) if part)
        load = {w: 0 for w in held}
        pending = []
        # Pin existing routes before admitting new ones. Move small blocks
        # first when a Worker needs its transition headroom back.
        for pat, files in sorted(blocks.items(), key=lambda x: (-len(x[1]), x[0])):
            w = current.get(pat)
            if w and load[w] + len(files) <= CAP:
                load[w] += len(files)
            else:
                pending.append((pat, files))
        free = iter(f"{PREFIX}{i:02d}" for i in range(100) if f"{PREFIX}{i:02d}" not in reserved)
        for pat, files in pending:
            size = len(files)
            # Files already held for the transition cost no additional space.
            choices = [
                w
                for w in held
                if load[w] + size <= CAP
                and (len(held[w]) + size <= LIMIT - 2 or len(held[w].union(files)) <= LIMIT - 2)
            ]
            if choices:
                w = max(choices, key=load.get)
            elif size <= CAP and len(reserved) < 100:
                w = next(free)
                reserved.add(w)
                held[w] = set()
                load[w] = 0
            else:
                # With no free slot, prefer the live owner over a needless move.
                choices = [w for w in held if len(held[w].union(files)) <= LIMIT - 2]
                if not choices:
                    raise SystemExit(f"{pat}: cannot preserve live files within the Worker limit before upload")
                w = current.get(pat) if current.get(pat) in choices else choices[0]
            table[pat] = w
            held[w].update(files)
            load[w] += size

    final = matcher(table)
    for p in slash_edges(paths, final):
        held[table[final(p[: -len("/index.html")])]].add(p)

    if len(set(occupied).union(held)) > 100:
        raise SystemExit("Worker limit exceeded before upload")
    for w, files in held.items():
        if len(files | {"404.html", "_headers"}) > LIMIT:
            raise SystemExit(f"{w}: Worker file limit exceeded before upload")
    for p in paths:
        url = p[: -len("index.html")] if p.endswith("/index.html") else p
        w = table[final(url)]
        if p not in held[w]:
            raise SystemExit(f"{p} is routed to {w}, which does not hold it")
    return table, held


def main(site, out, hosts, live=None):
    paths = files(site)
    big = [p for p in paths if os.path.getsize(os.path.join(site, p)) > MAX_FILE]
    if big:
        raise SystemExit(f"over 25 MiB, which a Worker cannot serve: {big[:5]}")
    if live and "snapshots" in live:
        table, held = allocate(paths, live["snapshots"], live["occupied"])
    else:
        table, held = allocate(paths, live)
    names = sorted(held)
    if os.path.exists(out):
        shutil.rmtree(out)
    for w in names:
        pub = os.path.join(out, w, "public")
        os.makedirs(pub, exist_ok=True)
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
            fh.write(
                f'name = "{w}"\ncompatibility_date = "2026-12-01"\nworkers_dev = false\npreview_urls = false\n\n'
                '[assets]\ndirectory = "./public"\nhtml_handling = "auto-trailing-slash"\nnot_found_handling = "404-page"\n'
            )
    pl = {
        "workers": names,
        "files": len(paths),
        "routes": [{"pattern": f"{h}/{pat}*", "worker": table[pat]} for h in hosts for pat in sorted(table)],
        "held": {w: len(held[w]) for w in names},
    }
    with open(os.path.join(out, "plan.json"), "w") as fh:
        json.dump(pl, fh, indent=1)
    print(
        f"{len(paths)} files, {len(names)} Workers, {len(table)} routes per host;",
        " ".join(f"{w}={len(held[w])}" for w in names),
    )
    return pl


if __name__ == "__main__":
    a = sys.argv[1:]
    live = None
    if "--live" in a:
        i = a.index("--live")
        live = json.load(open(a[i + 1]))
        del a[i : i + 2]
    main(a[0], a[1], a[2:], live)
