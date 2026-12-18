"""Private usage page data: who really uses the remote endpoint, whether they find what they look for, and whether
they come back. Written once a day by feedback_daily.py into the feedback store (key "dash"); the remote endpoint
shows it at a private address only (mcp-server/src/stats.ts). Nothing here is published on the site.

A day's numbers come from the endpoint's usage batches (sig:<day>:*): counts of tool|intent|outcome|band|client,
and keyed hashes of the networks that made a counted call. Hashes are kept as seen:<day> until the end of the 8th day
after their day (enough to tell a returning network within 7 days), the same fixed end the batches have; only counts
are kept longer.
"""
import json
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

DAYS = 30           # rows on the page
RETURN_DAYS = 7     # a network is "returning" when it was also seen in the 7 days before
HASH_DAYS = 9       # a hash ends at 00:00 UTC 9 days after the start of its day (mcp-server/src/worker.ts HASH_DAYS)
NOT_USERS = ("bot", "self", "browser", "unknown")  # crawlers, our own checks, web pages, counts from before clients were told apart
FIND = ("ok", "unscored", "ambiguous", "not_found")  # outcomes of a lookup that ran (errors and bad input excluded)


def parse(key):
    """(tool, intent, outcome, client) of a count key; batches from before the client was counted say 'unknown'."""
    p = key.split("|")
    if len(p) == 4:
        return p[0], p[1], p[2], "unknown"
    if len(p) == 5:
        return p[0], p[1], p[2], p[4]
    return None


def kind(client):
    """'agent:claude' -> 'agent'."""
    return client.split(":", 1)[0]


def fold_seen(values):
    """Union of the network hashes in a day's batches (each a 16-hex string)."""
    out = set()
    for v in values:
        try:
            b = json.loads(v)
        except (TypeError, ValueError):
            continue
        for h in (b.get("seen") or []) if isinstance(b, dict) else []:
            if isinstance(h, str) and len(h) == 16 and all(c in "0123456789abcdef" for c in h):
                out.add(h)
    return out


def hash_end(day):
    """Epoch seconds at which a day's network hashes expire."""
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) + HASH_DAYS * 86400


def networks(day, values, kv, now):
    """{networks, returning, networks_partial} for a finished day, from its batches; None where networks were not
    counted (the endpoint had no hash key for some batch, or batches from before networks were counted)."""
    batches = []
    for v in values:
        try:
            b = json.loads(v)
        except (TypeError, ValueError):
            continue
        if isinstance(b, dict):
            batches.append(b)
    on = bool(batches) and all(b.get("net") == "on" for b in batches)
    if not on:
        return {"networks": None, "returning": None, "networks_partial": False}
    seen = fold_seen(values)
    d0 = datetime.strptime(day, "%Y-%m-%d")
    before = []
    for i in range(1, RETURN_DAYS + 1):
        try:
            before.append(set(json.loads(kv.get(f"seen:{(d0 - timedelta(days=i)).strftime('%Y-%m-%d')}") or "[]")))
        except (TypeError, ValueError):
            pass
    end = hash_end(day)
    if seen and end - now.timestamp() > 120:  # never kept past the day's fixed end
        kv.put(f"seen:{day}", json.dumps(sorted(seen)), expiration=end)
    partial = any(isinstance(b.get("fail"), int) and b["fail"] > 0 for b in batches)
    return {"networks": len(seen), "returning": returning(seen, before), "networks_partial": partial}


def returning(today, before):
    """How many of today's networks were also seen on one of the days before."""
    prev = set().union(*before) if before else set()
    return len(today & prev)


def day_row(day, agg):
    """One row of the page from a day's folded record."""
    by_kind, agents, outcomes, joined = Counter(), Counter(), Counter(), Counter()
    connects = 0
    for k, n in (agg or {}).get("counts", {}).items():
        p = parse(k)
        if not p or not isinstance(n, (int, float)):
            continue
        tool, _, outcome, client = p
        if tool == "mcp_initialize":
            if kind(client) not in NOT_USERS:
                connects += n
                if client.startswith("agent:"):
                    joined[client[6:]] += n
            continue
        by_kind[kind(client)] += n
        if kind(client) in NOT_USERS:
            continue
        if client.startswith("agent:"):
            agents[client[6:]] += n
        outcomes[outcome] += n
    looked = sum(outcomes[o] for o in FIND)
    uses = sum(n for c, n in by_kind.items() if c not in NOT_USERS)
    return {"day": day, "uses": uses, "by_kind": dict(by_kind), "agents": dict(agents), "connects": connects,
            "connect_agents": dict(joined), "found": looked - outcomes["not_found"], "looked": looked,
            "networks": (agg or {}).get("networks"), "returning": (agg or {}).get("returning"),
            "networks_partial": bool((agg or {}).get("networks_partial"))}


def build(kv, now, extras=None):
    """The page's data: the last DAYS finished days, newest first, and the extra totals."""
    rows = []
    for i in range(1, DAYS + 1):
        day = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        raw = kv.get(f"agg:{day}")
        rows.append(day_row(day, json.loads(raw)) if raw else {"day": day, "missing": True})
    return {"updated": now.isoformat().replace("+00:00", "Z"), "days": rows, **(extras or {})}


def outcomes_by_day(db, now):
    """{day: usage reports received} for the last DAYS days, from the endpoint's database."""
    start = (now - timedelta(days=DAYS)).strftime("%Y-%m-%d")
    rows = db.query("SELECT substr(created, 1, 10) AS d, count(*) AS n FROM outcomes WHERE created >= ?1 GROUP BY d", start)
    return {r["d"]: int(r["n"]) for r in rows}


def claims(db):
    """Servers claimed now, and Early Claim places held."""
    a = db.query("SELECT count(*) AS n FROM claims WHERE status = 'active'")
    b = db.query("SELECT count(*) AS n FROM places WHERE lost_at IS NULL")
    return int(a[0]["n"]), int(b[0]["n"])


def fetch_json(url, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"user-agent": "synthfide-usage-board", "accept": "application/json"})
    with opener(req, timeout=30) as r:
        return json.loads(r.read())


def extras(db=None, opener=urllib.request.urlopen, now=None):
    """Totals from other places. Each one that cannot be read is left out, never shown as zero."""
    now = now or datetime.now(timezone.utc)
    out = {}
    try:
        out["npm_week"] = int(fetch_json("https://api.npmjs.org/downloads/point/last-week/synthfide-mcp", opener)["downloads"])
    except Exception:
        pass
    try:
        out["github_stars"] = int(fetch_json("https://api.github.com/repos/synthfide/synthfide", opener)["stargazers_count"])
    except Exception:
        pass
    if db is not None:
        try:
            out["reports_by_day"] = outcomes_by_day(db, now)
        except Exception:
            pass
        try:
            out["claimed"], out["early_held"] = claims(db)
        except Exception:
            pass
    return out
