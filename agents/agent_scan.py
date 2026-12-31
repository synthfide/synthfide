"""Find public A2A Agent Cards and collect the public facts the agent score and check_agent use.

  python agent_scan.py hosts   REGISTRY.json SEEDS.txt OUT/hosts.json [--queue QUEUE.json]
  python agent_scan.py signals OUT/hosts.json OUT/agents.json [--budget-minutes N]

Where cards are looked for: the hosts of MCP Registry entries (remote endpoints, websites and the
domains of domain namespaces) and their registrable domains, plus agents/seeds.txt (anyone can add
a line by pull request). Each target is a host (its well-known card paths are read) or one exact card URL.
Only https GET of public metadata: no A2A calls, no tasks, no payments. Network rules (https only, public
addresses only, pinned DNS, size limits, safe redirects) come from mcp-score/scan.py; key sets and
synthfide.json are read without following any redirect, so they always come from the host that was asked.
"""

import calendar, functools, hashlib, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp-score"))
import scan as M  # noqa: E402  shared, hardened HTTP client
import claims as C  # noqa: E402
import agent_card as A  # noqa: E402

M.UA = {"User-Agent": "synthfide-agent-score/1 (+https://synthfide.com/agents/)"}
UNKNOWN = M.UNKNOWN
CARD_LIMIT, SMALL = 262_144, 65_536
CARD_TIMEOUT = 12  # seconds per attempt: a host that has not answered by then is checked again on a later day
STATS, _stats_lock = {}, threading.Lock()  # kind -> [requests, seconds]: where a scan spends its time


def timed(kind, fn, *a, **kw):
    t = time.time()
    try:
        return fn(*a, **kw)
    finally:
        with _stats_lock:
            s = STATS.setdefault(kind, [0, 0.0])
            s[0], s[1] = s[0] + 1, s[1] + time.time() - t


HIT_AGE, MISS_AGE = 0.8 * 86400, 7 * 86400  # cards are re-read daily; hosts without a card weekly
MAX_JKU = 3
REG = C.registrable  # replaced by the Public Suffix List version when --psl is given
GONE_AFTER = 2  # a card counts as removed only after two checks in a row find none (404 or 410 at every card path; any other answer resets the count)


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _host(u):
    try:
        return A.clean_host(urllib.parse.urlsplit(u).hostname)
    except Exception:
        return None


def hosts_from(registry, seeds_text="", queued=()):
    """{target: {"sources": [...], "mcp": [server names]}}. A target is a host, or an exact card URL from seeds or
    from the queue of submitted cards (each read once; agent_queue.py reports what was found)."""
    out = {}

    def add(key, src, name=None):
        r = out.setdefault(key, {"sources": [], "mcp": []})
        if src not in r["sources"]:
            r["sources"].append(src)
        if name and name not in r["mcp"]:
            r["mcp"].append(name)

    def add_host(h, src, name=None):
        h = A.clean_host(h)
        if not h or h in M.TRUSTED_HOSTS or h.endswith(("github.io", "githubusercontent.com")):
            return
        add(h, src, name)

    for e in registry:
        s = e["server"]
        hs = {_host(r.get("url")) for r in s.get("remotes") or []} | {_host(s.get("websiteUrl"))}
        ns = s["name"].split("/")[0]
        if not ns.startswith("io.github.") and "." in ns:
            hs.add(".".join(reversed(ns.split("."))))
        for h in hs:
            if h:
                add_host(h, "mcp_registry", s["name"])
                add_host(REG(h), "mcp_registry", s["name"])
    for line in seeds_text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("https://") and A.agent_id(line):
            add(line, "seed")
        elif line and not line.startswith("http"):
            add_host(line.strip("/"), "seed")
    for u in queued:
        c = A.card_path(u) if isinstance(u, str) else None
        if c and u.startswith("https://") and A.agent_id(u):
            add(f"https://{c[0]}{c[1]}", "submitted")
    for r in out.values():
        r["mcp"].sort()
    return out


def fetch_card(target, tried=None):
    """(card_url, status, card). status 200 with a card, 404 when every path answered 404 or 410 (Gone), 0 unknown (network,
    rate limit, server error: never read as "no card"). Each address actually requested is appended to tried."""
    urls = [target] if target.startswith("https://") else [f"https://{target}{p}" for p in A.WELL_KNOWN]
    unknown = odd = False
    for u in urls:
        if tried is not None:
            tried.append(u)
        st, body = timed(
            "card",
            M.http,
            u,
            limit=CARD_LIMIT,
            headers={"Accept": "application/json"},
            retries=1,
            timeout=CARD_TIMEOUT,
            raw=True,
        )
        if st == 200:
            try:
                doc = A.loads(body)
            except Exception:
                doc = None
            if A.looks_like_card(doc):
                return u, 200, doc
            odd = True  # a 200 that is not a card (a catch-all page, broken JSON): never evidence of removal
        elif st == 0:
            unknown = True
            break  # no answer at all (no connection, timeout): the next path is on the same host and would wait as long
        elif st != 404:
            unknown = (
                True  # 403, 451, rate limits, server errors: not evidence that the card is gone; try the next path
            )
    return None, (0 if unknown else 422 if odd else 404), None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None  # a redirect is answered as an error: the document must be served by the host asked


_strict = urllib.request.build_opener(_NoRedirect, M._PinnedHTTPSHandler)


def get_json_here(url, limit=SMALL):
    """JSON from exactly this https URL on a public address, no redirects. dict/list, None (absent) or "unknown"."""
    if not url.startswith("https://") or not A.clean_host(urllib.parse.urlsplit(url).hostname):
        return None
    ok = M.public_host(urllib.parse.urlsplit(url).hostname)
    if ok is None:
        return UNKNOWN
    if not ok:
        return None
    try:
        with _strict.open(urllib.request.Request(url, headers=dict(M.UA, Accept="application/json")), timeout=20) as r:
            body = r.read(limit + 1)
            html = (getattr(r, "headers", None) and r.headers.get_content_type()) == "text/html"
        if len(body) > limit:
            return UNKNOWN  # too large to read: not evidence either way
        if html:
            return None  # an HTML page (a site's catch-all): the file is not served here
        d = A.loads(body)
        return d if isinstance(d, dict) else UNKNOWN
    except urllib.error.HTTPError as e:
        # only "not here" answers mean absent; 403, rate limits and errors say nothing about the file
        return None if e.code in (301, 302, 303, 307, 308, 404, 410) else UNKNOWN
    except Exception:
        return UNKNOWN  # broken JSON, repeated keys, network trouble


@functools.lru_cache(maxsize=None)
def json_once(kind, url, limit=SMALL):
    """get_json_here, read once per run: many hosts share one registrable domain and one key set."""
    return timed(kind, get_json_here, url, limit)


def claim_docs(host):
    """synthfide.json on the card's host and on its registrable domain: {url: doc | None | "unknown"}."""
    return {
        u: json_once("claim", u, 20_000)
        for u in dict.fromkeys(f"https://{h}/.well-known/synthfide.json" for h in (host, REG(host)))
    }


def card_signals(target, info):
    sig = {"target": target, "attempted_at": now(), "sources": info.get("sources", []), "mcp": info.get("mcp", [])}
    tried = []
    try:
        url, st, card = fetch_card(target, tried)
        sig["status"] = st
        if not card:
            return sig
        problem, aid = A.card_problem(card), A.agent_id(url)
        if problem or not aid:
            sig.update(status=422, url=url, problem=problem or "card URL cannot name a profile")
            return sig
        ch = _host(url)
        sig.update(url=url, id=aid, card=card, reachable=True, checked_at=sig["attempted_at"])
        docs = card.get("documentationUrl")
        if isinstance(docs, str) and docs.startswith("https://"):
            dst, _ = timed("docs", M.http, docs, limit=4_096, retries=1)
            sig["docs"] = UNKNOWN if dst not in (200, 404, 403, 410) else dst == 200
        else:
            sig["docs"] = None
        st, body = timed("security_txt", M.http, f"https://{ch}/.well-known/security.txt", limit=20_000, retries=1)
        sig["security_txt"] = (
            f"https://{ch}/.well-known/security.txt"
            if st == 200 and M.security_txt_ok(body)
            else (None if st in (200, 404, 403) else UNKNOWN)
        )
        jwks = {}
        for h in A.headers(card):
            jku = (h or {}).get("jku")
            if isinstance(jku, str) and len(jwks) < MAX_JKU and jku not in jwks and A.same_site(_host(jku), ch, REG):
                jwks[jku] = json_once("jwks", jku)
        sig["jwks"] = jwks
        sig["claims"] = claim_docs(ch)
    except Exception as e:  # one strange site never stops the scan
        sig.update(status=0, error=type(e).__name__)
    finally:
        if not sig.get("card"):  # the card paths a failure can speak for: only those actually requested
            sig["tried"] = [A.card_path(u)[1] for u in tried if A.card_path(u)]
    return sig


def fingerprint(info):
    return hashlib.sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()[:16]


def due(prev, info, t):
    """None when the target is fresh enough; else a sort key (new or changed inputs first, then oldest)."""
    if not prev or prev.get("inputs") != fingerprint(info):
        return (0, "")
    at = max(prev.get(k) or "" for k in ("scanned_at", "attempted_at", "checked_at")) or "1970-01-01T00:00:00Z"
    age = t - calendar.timegm(time.strptime(at, "%Y-%m-%dT%H:%M:%SZ"))
    limit = HIT_AGE if prev.get("card") or prev.get("status") == 0 else MISS_AGE
    return (1, at) if age > limit else None


def merge(prev, s):
    """Keep the last good card through network trouble and through the first miss; record the attempt."""
    prev = prev or {}
    if s.get("card") or not prev.get("card"):
        return s
    held = A.card_path(prev.get("url"))
    if "tried" in s and held and held[1] not in s["tried"]:
        # this attempt never requested the kept card (it stopped at an earlier path): it says nothing about that card,
        # so the card keeps its own attempt time; the scan time only schedules the next scan
        return dict(prev, scanned_at=s["attempted_at"], sources=s["sources"], mcp=s["mcp"])
    miss = s["status"] == 404  # an invalid card or an error never counts toward removal
    if miss and prev.get("misses", 0) + 1 >= GONE_AFTER and prev.get("first_miss_at"):
        # confirmed gone: the history records the removal of exactly this card, and checks that both misses
        # came after its last reading there (an old cache restored later cannot join two separate misses)
        return dict(s, gone_url=prev.get("url"), first_miss_at=prev["first_miss_at"])
    keep = dict(
        prev,
        reachable=False,
        attempted_at=s["attempted_at"],
        sources=s["sources"],
        mcp=s["mcp"],
        unreachable_since=prev.get("unreachable_since") or s["attempted_at"],
    )
    keep["misses"] = prev.get("misses", 0) + 1 if miss else 0  # removal needs two 404s in a row, nothing between
    keep["first_miss_at"] = (prev.get("first_miss_at") or s["attempted_at"]) if miss else None
    return keep


def collect(hosts_path, out, workers=48, budget_min=None):
    hosts = json.load(open(hosts_path))
    old = json.load(open(out)) if os.path.exists(out) else {}
    for h, v in old.items():  # a card whose source list dropped it is still checked: only two misses remove it
        if h not in hosts and v.get("card"):
            # "submitted" belongs to the queue of this scan only: a card kept from an earlier one is read when due
            hosts[h] = {"sources": [x for x in v.get("sources") or [] if x != "submitted"], "mcp": v.get("mcp") or []}
    old = {h: v for h, v in old.items() if h in hosts}
    t = time.time()
    # a submitted card is read in this scan whatever was cached: it was queued (again) because it is wanted now
    todo = sorted(
        (p, h)
        for h in hosts
        for p in [(0, "") if "submitted" in hosts[h]["sources"] else due(old.get(h), hosts[h], t)]
        if p is not None
    )
    print("targets:", len(hosts), "to check:", len(todo), flush=True)
    start, done, last = time.time(), 0, time.time()
    with ThreadPoolExecutor(workers) as ex:
        it, running = iter(todo), set()
        while True:
            while len(running) < workers * 2 and not (budget_min and time.time() - start > budget_min * 60):
                nxt = next(it, None)
                if nxt is None:
                    break
                running.add(ex.submit(card_signals, nxt[1], hosts[nxt[1]]))
            if not running:
                break
            fin, running = wait(running, return_when=FIRST_COMPLETED)
            for f in fin:
                s = f.result()
                s["inputs"] = fingerprint(hosts[s["target"]])
                old[s["target"]] = merge(old.get(s["target"]), s)
                done += 1
            if time.time() - last > 300:
                M._save(old, out)
                last = time.time()
    M._save(old, out)
    stats = {
        "targets": len(hosts),
        "due": len(todo),
        "checked": done,
        "seconds": round(time.time() - start),
        "cards": sum(1 for v in old.values() if v.get("card")),
        "requests": {k: {"n": n, "seconds": round(s)} for k, (n, s) in STATS.items()},
    }
    json.dump(stats, open(os.path.join(os.path.dirname(os.path.abspath(out)), "scan_stats.json"), "w"), indent=1)
    print(json.dumps(stats), flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    _p = sys.argv[sys.argv.index("--psl") + 1] if "--psl" in sys.argv else ""
    _psl = C.load_psl(_p) if _p and os.path.exists(_p) else None
    # without the Public Suffix List nothing is trusted across hosts: the registrable domain is the host itself
    REG = (lambda h: C.registrable(h, _psl)) if _psl else (lambda h: h)  # noqa: E731
    if cmd == "hosts":
        reg = json.load(open(sys.argv[2]))
        seeds = open(sys.argv[3], encoding="utf-8").read() if os.path.exists(sys.argv[3]) else ""
        qf = sys.argv[sys.argv.index("--queue") + 1] if "--queue" in sys.argv else ""
        queued = (json.load(open(qf)).get("urls") or []) if qf and os.path.exists(qf) else []
        h = hosts_from(reg, seeds, queued)
        json.dump(h, open(sys.argv[4], "w"))
        print("targets:", len(h))
    elif cmd == "signals":
        b = float(sys.argv[sys.argv.index("--budget-minutes") + 1]) if "--budget-minutes" in sys.argv else None
        collect(sys.argv[2], sys.argv[3], budget_min=b)
