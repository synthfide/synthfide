"""Tell search engines about the site's new pages through IndexNow (Bing, Yandex, Seznam, Naver and others share it).

  INDEXNOW_KEY=<32 hex digits> python indexnow.py SITE STATE https://HOST [--max N] [--dry-run]

The key is not kept in the repository: the deploy derives it from a deploy secret and writes SITE/<key>.txt, which
the host then serves. This reads the page list from SITE's sitemap-N.xml files and sends the pages not yet sent plus
the few pages rebuilt on every run, at most N (default 10,000, the protocol's limit for one request), always leaving
room for new pages. Nothing is sent unless HOST serves the key file with exactly the key, so a deploy that has not
gone live yet is never announced.

STATE (a JSON object kept between runs) records which pages were sent. Until a search engine has confirmed the key
once (HTTP 200), pages answered with 202 ("received, key check pending") stay pending: they are sent again, at most
once a day, until one answer confirms the key; only then are they counted as sent. Exits 0 whatever the search
engines answer: announcing is best effort and never fails a deploy.
"""

import glob
import hashlib
import math
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ENDPOINT = "https://api.indexnow.org/indexnow"
PER_REQUEST = 10_000  # the protocol's limit for one request
ALWAYS = [
    "/",
    "/zh/",
    "/mcp/",
    "/agents/",
    "/llms.txt",
]  # rebuilt every run: sent every run (llms.txt is not in the sitemaps)
UNLISTED = {"/llms.txt"}  # sent although no sitemap lists it
RETRY_PENDING = 24 * 3600  # seconds between two sends of pages whose key check is pending
KEY = re.compile(r"^[0-9a-f]{32}$")
SHARD = re.compile(r"^sitemap-(\d+)\.xml$")
LOC = re.compile(r"<loc>([^<]+)</loc>")


def key_from_env():
    key = os.environ.get("INDEXNOW_KEY", "").strip()
    return key if KEY.match(key) else None


def site_urls(site):
    """Page URLs listed in SITE's sitemap-N.xml files, in numeric order, each once."""
    shards = []
    for path in glob.glob(os.path.join(site, "sitemap-*.xml")):
        m = SHARD.match(os.path.basename(path))
        if m:
            shards.append((int(m.group(1)), path))
    out, seen = [], set()
    for _, path in sorted(shards):
        with open(path, encoding="utf-8") as f:
            for u in LOC.findall(f.read()):
                u = u.replace("&amp;", "&")
                if u not in seen:
                    seen.add(u)
                    out.append(u)
    return out


def pick(urls, skip, host, limit):
    """What to send, at most LIMIT: the always-rebuilt pages of HOST that were sent before (sent again), then every page
    not in SKIP. Pages never sent come first in line for at least one place, so every page is sent at least once."""
    base = "https://" + host
    listed = set(urls)
    always = [base + p for p in ALWAYS if base + p in listed or p in UNLISTED]
    pages = always + [u for u in urls if u not in always]
    new = [u for u in pages if u not in skip and u.startswith(base + "/")]
    again = [u for u in always if u in skip]
    if new:
        again = again[: max(0, limit - 1)]
    return (again + new)[:limit]


def key_id(key):
    """A fingerprint of the key, so a confirmation is never carried over to another key."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def load(state, host, key, now):
    """{'sent': set, 'pending': list, 'pending_at': float, 'confirmed': bool, 'key': str}; anything malformed is
    dropped. A key other than the one that was confirmed starts unconfirmed again (pages already sent stay sent)."""
    base = "https://" + host + "/"
    empty = {"sent": set(), "pending": [], "pending_at": 0.0, "confirmed": False, "key": key_id(key)}
    try:
        with open(state, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return empty
    if not isinstance(data, dict):
        return empty
    ok = lambda xs: [u for u in xs if isinstance(u, str) and u.startswith(base)] if isinstance(xs, list) else []
    at = data.get("pending_at")
    try:
        at = float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else 0.0
    except OverflowError:
        at = 0.0
    if not math.isfinite(at) or not 0 <= at <= now:
        at = 0.0
    same = data.get("key") == key_id(key)
    return {
        "sent": set(ok(data.get("sent"))),
        "pending": ok(data.get("pending")) if same else [],
        "pending_at": at if same else 0.0,
        "confirmed": same and data.get("confirmed") is True,
        "key": key_id(key),
    }


def save(state, st):
    tmp = state + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(
            {
                "sent": sorted(st["sent"]),
                "pending": st["pending"],
                "pending_at": st["pending_at"],
                "confirmed": st["confirmed"],
                "key": st["key"],
            },
            f,
            separators=(",", ":"),
        )
    os.replace(tmp, state)


def fetch(url, data=None, timeout=60):
    """(status, body) of a GET, or of a JSON POST when DATA is given; status 0 on a network error."""
    headers = {"User-Agent": "synthfide-indexnow"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
        data = json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e).encode()


def run(site, state, host_url, limit=PER_REQUEST, dry_run=False, key=None, http=fetch, now=None):
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("--max must be a positive whole number")
    limit = min(limit, PER_REQUEST)
    now = time.time() if now is None else now
    key = key or key_from_env()
    if not key:
        print("no IndexNow key (INDEXNOW_KEY): nothing sent")
        return 0
    host = host_url.split("://", 1)[-1].rstrip("/")
    status, body = http(f"https://{host}/{key}.txt")
    if status != 200 or body.decode("utf-8", "replace").strip() != key:
        print(f"{host} does not serve the IndexNow key yet (HTTP {status}): nothing sent")
        return 0
    st, urls = load(state, host, key, now), site_urls(site)
    if st["confirmed"]:
        todo = pick(urls, st["sent"], host, limit)
    elif st["pending"]:
        if now - st["pending_at"] < RETRY_PENDING:
            print(f"{len(st['pending'])} pages wait for the search engines to check the key: nothing sent")
            return 0
        todo = st["pending"][:limit]
        st["pending_at"] = now  # whatever the answer, pending pages wait another day
        if not dry_run:
            save(state, st)
    else:
        todo = pick(urls, st["sent"], host, limit)
    if not todo:
        print("no new pages: nothing sent")
        return 0
    if dry_run:
        print(f"would send {len(todo)} pages, first {todo[0]}")
        return len(todo)
    status, body = http(
        ENDPOINT, {"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": todo}
    )
    if status == 200 or (status == 202 and st["confirmed"]):
        st["confirmed"] = True
        st["sent"] |= set(todo) | set(st["pending"])
        st["pending"], st["pending_at"] = [], 0.0
        save(state, st)
        left = sum(1 for u in urls if u not in st["sent"])
        print(f"IndexNow accepted {len(todo)} pages (HTTP {status}); {left} listed pages not sent yet")
        return len(todo)
    if status == 202:
        st["pending"] = list(dict.fromkeys(st["pending"] + todo))
        st["pending_at"] = now
        save(state, st)
        print(f"IndexNow received {len(todo)} pages (HTTP 202, key check pending): sent again tomorrow until confirmed")
        return len(todo)
    print(
        f"IndexNow answered HTTP {status}: {body[:200].decode('utf-8', 'replace')}; nothing recorded, the next run tries again"
    )
    return 0


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site")
    ap.add_argument("state")
    ap.add_argument("host")
    ap.add_argument("--max", type=int, default=PER_REQUEST)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.max < 1:
        ap.error("--max must be a positive whole number")
    run(a.site, a.state, a.host, limit=a.max, dry_run=a.dry_run)
