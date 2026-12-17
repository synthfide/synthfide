"""Find public A2A Agent Cards and collect the public facts the agent score and check_agent use.

  python agent_scan.py hosts   REGISTRY.json SEEDS.txt OUT/hosts.json
  python agent_scan.py signals OUT/hosts.json OUT/agents.json [--budget-minutes N]

Where cards are looked for: the hosts of MCP Registry entries (remote endpoints, websites and the
domains of domain namespaces) and their registrable domains, plus agents/seeds.txt (anyone can add
a line by pull request). Only https GET of public metadata: no A2A calls, no tasks, no payments.
Network rules (https only, public addresses only, size limits, safe redirects) come from mcp-score/scan.py.
"""
import calendar, json, os, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp-score"))
import scan as M  # noqa: E402  shared, hardened HTTP client
import claims as C  # noqa: E402
import agent_card as A  # noqa: E402

M.UA = {"User-Agent": "synthfide-agent-score/1 (+https://synthfide.com/agents/)"}
UNKNOWN = M.UNKNOWN
CARD_LIMIT, SMALL = 262_144, 65_536
HIT_AGE, MISS_AGE = 0.8 * 86400, 7 * 86400  # cards are re-read daily; hosts without a card weekly


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _host(u):
    try:
        h = urllib.parse.urlparse(u).hostname
        return h.lower().strip(".") if h else None
    except Exception:
        return None


def hosts_from(registry, seeds_text=""):
    """{host: {"sources": [...], "mcp": [server names]}}. Seeds may be hosts or full card URLs."""
    out = {}

    def add(h, src, name=None, url=None):
        if not h or "." not in h or M.TRUSTED_HOSTS.__contains__(h) or h.endswith(("github.io", "githubusercontent.com")):
            return
        r = out.setdefault(h, {"sources": [], "mcp": [], "urls": []})
        if src not in r["sources"]:
            r["sources"].append(src)
        if name and name not in r["mcp"]:
            r["mcp"].append(name)
        if url and url not in r["urls"]:
            r["urls"].append(url)

    for e in registry:
        s = e["server"]
        hs = {_host(r.get("url")) for r in s.get("remotes") or []} | {_host(s.get("websiteUrl"))}
        ns = s["name"].split("/")[0]
        if not ns.startswith("io.github.") and "." in ns:
            hs.add(".".join(reversed(ns.split("."))).lower())
        for h in hs:
            if h:
                add(h, "mcp_registry", s["name"])
                add(C.registrable(h), "mcp_registry", s["name"])
    for line in seeds_text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("https://"):
            add(_host(line), "seed", url=line)
        else:
            add(line.lower().strip("/"), "seed")
    for r in out.values():
        r["mcp"].sort()
    return out


def fetch_card(host, urls=()):
    """(card_url, status, card). status 200 with a card, 404 none found, 0 unknown."""
    unknown = False
    for u in list(urls) + [f"https://{host}{p}" for p in A.WELL_KNOWN]:
        st, body = M.http(u, limit=CARD_LIMIT, headers={"Accept": "application/json"}, retries=1)
        if st == 200:
            try:
                doc = json.loads(body)
            except Exception:
                continue
            if A.looks_like_card(doc):
                return u, 200, doc
        elif st == 0:
            unknown = True
    return None, (0 if unknown else 404), None


def claim_docs(host):
    """synthfide.json on the card's host and on its registrable domain: {url: doc | None | "unknown"}."""
    out = {}
    for h in dict.fromkeys([host, C.registrable(host)]):
        u = f"https://{h}/.well-known/synthfide.json"
        d = M.get_json(u, limit=20_000)
        out[u] = d if isinstance(d, (dict, list)) else (UNKNOWN if d == UNKNOWN else None)
    return out


def card_signals(host, info):
    sig = {"host": host, "checked_at": now(), "sources": info.get("sources", []), "mcp": info.get("mcp", [])}
    url, st, card = fetch_card(host, info.get("urls") or ())
    sig["status"] = st
    if not card:
        return sig
    ch = _host(url)
    sig.update(url=url, id=A.agent_id(url), card=card, reachable=True)
    docs = card.get("documentationUrl")
    if isinstance(docs, str) and docs.startswith("https://"):
        dst, _ = M.http(docs, method="GET", limit=4_096, retries=1)
        sig["docs"] = UNKNOWN if dst == 0 else dst == 200
    else:
        sig["docs"] = None
    st, body = M.http(f"https://{ch}/.well-known/security.txt", limit=20_000, retries=1)
    sig["security_txt"] = (f"https://{ch}/.well-known/security.txt" if st == 200 and M.security_txt_ok(body)
                           else (UNKNOWN if st == 0 else None))
    jwks = {}
    for h in A.headers(card):
        jku = (h or {}).get("jku")
        if isinstance(jku, str) and jku.startswith("https://") and A.same_site(_host(jku), ch, C.registrable) and jku not in jwks:
            d = M.get_json(jku, limit=SMALL)
            jwks[jku] = d if isinstance(d, dict) else (UNKNOWN if d == UNKNOWN else None)
    sig["jwks"] = jwks
    sig["claims"] = claim_docs(ch)
    return sig


def due(prev, t):
    if not prev:
        return (0, "")
    age = t - calendar.timegm(time.strptime(prev.get("checked_at", "1970-01-01T00:00:00Z"), "%Y-%m-%dT%H:%M:%SZ"))
    limit = HIT_AGE if prev.get("card") or prev.get("status") == 0 else MISS_AGE
    return (1, prev.get("checked_at", "")) if age > limit else None


def collect(hosts_path, out, workers=24, budget_min=None):
    hosts = json.load(open(hosts_path))
    old = json.load(open(out)) if os.path.exists(out) else {}
    old = {h: v for h, v in old.items() if h in hosts}
    t = time.time()
    todo = sorted(((p, h) for h in hosts for p in [due(old.get(h), t)] if p is not None))
    print("hosts:", len(hosts), "to check:", len(todo), flush=True)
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
                prev = old.get(s["host"]) or {}
                if s["status"] == 0 and prev.get("card"):
                    prev = dict(prev, reachable=False, last_error_at=s["checked_at"], unreachable_since=prev.get("unreachable_since") or s["checked_at"])
                    old[s["host"]] = prev  # keep the last good card; the profile shows it as unreachable
                else:
                    old[s["host"]] = s
                done += 1
            if time.time() - last > 300:
                M._save(old, out)
                last = time.time()
    M._save(old, out)
    print("checked:", done, "cards:", sum(1 for v in old.values() if v.get("card")), flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "hosts":
        reg = json.load(open(sys.argv[2]))
        seeds = open(sys.argv[3], encoding="utf-8").read() if os.path.exists(sys.argv[3]) else ""
        h = hosts_from(reg, seeds)
        json.dump(h, open(sys.argv[4], "w"))
        print("hosts:", len(h))
    elif cmd == "signals":
        b = float(sys.argv[sys.argv.index("--budget-minutes") + 1]) if "--budget-minutes" in sys.argv else None
        collect(sys.argv[2], sys.argv[3], budget_min=b)
