"""Check a deployed host against the built site, byte for byte.

  python verify.py SITE OUT/plan.json https://HOST [N]

Fetches one file behind every route, N more chosen at random (default 400), every page whose URL has no trailing
slash (it must redirect), and a path that does not exist (it must be 404). Exits 1 on any difference.
"""

import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import split  # noqa: E402
import static  # noqa: E402


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


TRIES = 7  # waits 3, 6, 12, 24, 48, 96 s: a runner's network can drop for a minute (PR 25: Errno 101 for 35 s)


def get(url):
    for attempt in range(TRIES):
        last = attempt == TRIES - 1
        try:
            with opener.open(
                urllib.request.Request(url, headers={"User-Agent": "synthfide-deploy-check"}), timeout=30
            ) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            if e.code < 500 or last:
                return e.code, e.read(), dict(e.headers)
        except OSError:
            if last:
                raise
        time.sleep(3 * 2**attempt)


# Right after a deploy some places still serve the page from before. Only what differed is asked again, after 30, 60 and 120 s.
WAITS = 0, 30, 60, 120

# Cloudflare Web Analytics (turned on for the zone) adds its beacon before </body> of every HTML page it serves.
BEACON = re.compile(
    rb'<script type="module" src="https://static\.cloudflareinsights\.com/beacon\.min\.js/[^"]*"[^>]*></script>\n?'
)


def served_file(body):
    return BEACON.sub(b"", body)


def extra(want, body):
    """What the served copy has that the built one does not (first difference, 400 bytes)."""
    i = next((i for i, (a, b) in enumerate(zip(want, body)) if a != b), min(len(want), len(body)))
    return body[max(0, i - 40) : i + 400]


def url_of(path):
    return path[: -len("index.html")] if path.endswith("/index.html") else path


def main(site, plan_path, base, n=400):
    plan = json.load(open(plan_path))
    # the files of static.py are served by their own Worker from the repository, which can be newer than this build
    paths = [p for p in split.files(site) if p not in static.paths()]
    pats = sorted({r["pattern"].split("/", 1)[1][:-1] for r in plan["routes"]})
    pick = {}
    for p in paths:
        r = split.resolve(url_of(p), pats)
        pick.setdefault(r, p)
    rnd = random.Random(int(time.time()))
    find_files = {p for p in paths if p.startswith("mcp/find-tool/")}
    sample = sorted(find_files | set(pick.values()) | set(rnd.sample(paths, min(n, len(paths)))))

    def one(p):
        code, body, h = get(f"{base}/{url_of(p)}")
        if code in (307, 308) and p.endswith(".html") and h.get("Location", "").endswith("/" + p[:-5]):
            code, body, h = get(f"{base}/{p[:-5]}")  # Cloudflare serves x.html at /x and redirects /x.html there
        body = served_file(body)
        want = open(os.path.join(site, p), "rb").read()
        if code != 200 or hashlib.sha256(body).digest() != hashlib.sha256(want).digest():
            return (
                f"{code} {p}: {len(body)} bytes served, {len(want)} built, {h.get('CF-Cache-Status')} "
                f"{h.get('Content-Type')} added: {extra(want, body)!r}"
            )
        if h.get("Access-Control-Allow-Origin") != "*":
            return f"no CORS header {p}"
        return None

    def slash(p):
        code, _, h = get(f"{base}/{url_of(p)[:-1]}")
        if code not in (301, 307, 308) or not h.get("Location", "").endswith("/" + url_of(p)):
            return f"no redirect to the trailing slash: {code} {p}"
        return None

    pages = [p for p in sample if p.endswith("/index.html") and p != "index.html"][:40]
    # a sample can miss the few pages whose two addresses are on different routes: check every one of them
    pages = sorted(set(pages) | set(split.slash_edges(paths, split.matcher(set(pats)))))
    with ThreadPoolExecutor(16) as ex:  # sixteen at a time: two minutes become about fifteen seconds
        checks = [(one, p) for p in sample] + [(slash, p) for p in pages]
        for wait in WAITS:
            time.sleep(wait)
            answers = list(ex.map(lambda c: c[0](c[1]), checks))
            checks, bad = [c for c, b in zip(checks, answers) if b], [b for b in answers if b]
            if not bad:
                break
    for miss in (
        f"mcp/s/no.such/server-{int(time.time())}/",
        f"io.github.no-such-{int(time.time())}",
        "mcp/api/zzz-none.json",
    ):
        code, body, _ = get(f"{base}/{miss}")
        if code != 404 or (os.path.exists(os.path.join(site, "404.html")) and b"Page not found" not in body):
            bad.append(f"missing page answered {code} without the 404 page: {miss}")
    print(f"{len(sample)} files and {len(pages)} redirects checked on {base}; {len(bad)} problems")
    for b in bad[:50]:
        print("  " + b)
    return not bad


if __name__ == "__main__":
    sys.exit(
        0
        if main(sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/"), int(sys.argv[4]) if len(sys.argv) > 4 else 400)
        else 1
    )
