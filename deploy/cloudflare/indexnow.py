"""Tell search engines about the site's new pages through IndexNow (Bing, Yandex, Seznam, Naver and others share it).

  python indexnow.py SITE STATE https://HOST [--max N] [--dry-run]

Reads the page list from SITE's sitemaps, sends the pages not yet sent (recorded in STATE, a JSON list kept between
runs) plus the few pages that change on every build, at most N per run (default 10,000, one request), then adds what
was accepted to STATE. Sends nothing unless HOST serves the key file at its root with exactly the key, so a deploy
that has not gone live yet is never announced. Exits 0 whatever the search engines answer: announcing is best effort
and never fails a deploy.
"""
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request

ENDPOINT = "https://api.indexnow.org/indexnow"
PER_REQUEST = 10_000  # the protocol's limit for one request
ALWAYS = ["/", "/zh/", "/mcp/", "/agents/", "/llms.txt"]  # rebuilt every run: sent every run
KEY_FILE = re.compile(r"^[0-9a-f]{32}\.txt$")
LOC = re.compile(r"<loc>([^<]+)</loc>")


def key_of(root):
    """The IndexNow key: the name of the one 32-hex-digit .txt file at the repository root."""
    names = [n for n in os.listdir(root) if KEY_FILE.match(n)]
    if len(names) != 1:
        raise SystemExit(f"expected one IndexNow key file at {root}, found {len(names)}")
    key = names[0][:-4]
    with open(os.path.join(root, names[0]), encoding="ascii") as f:
        if f.read().strip() != key:
            raise SystemExit("the key file must hold its own name")
    return key


def site_urls(site):
    """Page URLs listed in SITE's sitemap-N.xml files, in order, each once."""
    out, seen = [], set()
    for path in sorted(glob.glob(os.path.join(site, "sitemap-*.xml")), key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[0])):
        with open(path, encoding="utf-8") as f:
            for u in LOC.findall(f.read()):
                u = u.replace("&amp;", "&")
                if u not in seen:
                    seen.add(u)
                    out.append(u)
    return out


def pick(urls, sent, host, limit):
    """What to send this run: the always-changing pages of HOST, then listed pages never sent, at most LIMIT."""
    base = "https://" + host
    listed = set(urls)
    first = [base + p for p in ALWAYS if base + p in listed or p == "/llms.txt"]
    rest = [u for u in urls if u not in sent and u not in first and u.startswith(base + "/")]
    return (first + rest)[:limit]


def load(state):
    try:
        with open(state, encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except (OSError, ValueError):
        return set()


def save(state, sent):
    tmp = state + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(sent), f, separators=(",", ":"))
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


def run(site, state, host_url, limit=PER_REQUEST, dry_run=False, root=None, http=fetch):
    host = host_url.split("://", 1)[-1].rstrip("/")
    key = key_of(root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    status, body = http(f"https://{host}/{key}.txt")
    if status != 200 or body.decode("utf-8", "replace").strip() != key:
        print(f"{host} does not serve the IndexNow key yet (HTTP {status}): nothing sent")
        return 0
    sent, urls = load(state), site_urls(site)
    todo = pick(urls, sent, host, min(limit, PER_REQUEST))
    if not todo:
        print("no new pages: nothing sent")
        return 0
    if dry_run:
        print(f"would send {len(todo)} pages, first {todo[0]}")
        return len(todo)
    status, body = http(ENDPOINT, {"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": todo})
    if status in (200, 202):
        done = sent | set(todo)
        save(state, done)
        left = sum(1 for u in urls if u not in done)
        print(f"IndexNow accepted {len(todo)} pages (HTTP {status}); {left} listed pages not sent yet")
        return len(todo)
    print(f"IndexNow answered HTTP {status}: {body[:200].decode('utf-8', 'replace')}; nothing recorded, the next run tries again")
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
    run(a.site, a.state, a.host, limit=a.max, dry_run=a.dry_run)
