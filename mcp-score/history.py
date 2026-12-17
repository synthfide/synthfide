"""Daily history of every scored server (kept on the mcp-data branch).

Layout under the history directory:
  snapshots/YYYY-MM-DD.json.gz   full daily record of every scored server
  latest.json.gz                 copy of the newest snapshot (for diffing)
  events.jsonl                   one line per observed change, append only
  manifest.jsonl                 one line per day: file hash, event count, and a
                                 hash chain over all earlier days, so a rewritten
                                 past day breaks every later link.

A record holds the rules version, the 12 raw check results, score, version,
owner/repository and Registry status. Events are neutral facts ("version
changed", "check now met"), never judgements.

Usage: python history.py HISTORY_DIR registry.json signals.json [--date YYYY-MM-DD]
"""
import gzip
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import score as S

TRACKED = ("score", "version", "repository", "owner", "registry_status", "rules")


def record(entry, sig, now=None):
    r = S.evaluate(entry, sig, now)
    if r.get("score") is None:
        return None
    gh = (sig or {}).get("github") or {}
    meta = (entry.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
    return {
        "rules": S.RULES_VERSION,
        "score": r["score"],
        "coverage": r.get("coverage"),
        "status": r["status"],
        "version": r.get("version"),
        "repository": r.get("repository"),
        "owner": gh.get("owner"),
        "registry_status": meta.get("status"),
        "checked_at": (sig or {}).get("checked_at"),
    }


def snapshot(reg, sig, now=None):
    out = {}
    for e in reg:
        n = e["server"]["name"]
        if n in sig:
            rec = record(e, sig[n], now)
            if rec:
                out[n] = rec
    return out


def diff(prev, cur, date):
    ev = []
    for n, c in cur.items():
        p = prev.get(n)
        if p is None:
            ev.append({"date": date, "server": n, "type": "first_seen", "score": c["score"]})
            continue
        for k in TRACKED:
            if p.get(k) != c.get(k):
                ev.append({"date": date, "server": n, "type": f"{k}_changed", "from": p.get(k), "to": c.get(k)})
        if p.get("rules") == c.get("rules"):
            for chk, st in c["status"].items():
                was = p["status"].get(chk)
                if was != st and S.U not in (was, st):  # only completed checks are history
                    ev.append({"date": date, "server": n, "type": "check_changed", "check": chk, "from": was, "to": st})
    for n in prev:
        if n not in cur:
            ev.append({"date": date, "server": n, "type": "no_longer_scored"})
    return ev


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _read_gz(path):
    try:
        with gzip.open(path, "rb") as f:
            return json.loads(f.read())
    except FileNotFoundError:
        return None


def _write_gz(path, data):
    # mtime=0 keeps the bytes (and so the hash) reproducible.
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(data)


def _last_line(path):
    try:
        with open(path, encoding="utf-8") as f:
            lines = [l for l in f if l.strip()]
        return json.loads(lines[-1]) if lines else None
    except FileNotFoundError:
        return None


def update(hdir, reg, sig, date=None, now=None):
    if date and now is None:  # a back-dated record is scored as of that date, not today
        now = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
    date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    man_path = os.path.join(hdir, "manifest.jsonl")
    last = _last_line(man_path)
    if last and last["date"] >= date:
        return {"date": date, "skipped": True}
    cur = snapshot(reg, sig, now)
    prev = _read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    return commit(hdir, date, S.RULES_VERSION, cur, diff(prev, cur, date), last)


def commit(hdir, date, rules, cur, ev, last):
    """Write one day: snapshot, latest, events and the hash-chained manifest line (shared with agents/)."""
    body = _canon({"date": date, "rules": rules, "servers": cur})
    _write_gz(os.path.join(hdir, "snapshots", f"{date}.json.gz"), body)
    _write_gz(os.path.join(hdir, "latest.json.gz"), _canon(cur))
    with open(os.path.join(hdir, "events.jsonl"), "a", encoding="utf-8") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    snap_hash = hashlib.sha256(body).hexdigest()
    ev_hash = hashlib.sha256(b"".join(_canon(e) for e in ev)).hexdigest()
    prev_chain = last["chain"] if last else "0" * 64
    chain = hashlib.sha256(f"{prev_chain}|{date}|{snap_hash}|{ev_hash}".encode()).hexdigest()
    line = {"date": date, "servers": len(cur), "events": len(ev), "snapshot_sha256": snap_hash,
            "events_sha256": ev_hash, "prev": prev_chain, "chain": chain, "rules": rules}
    with open(os.path.join(hdir, "manifest.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
    return line


def verify(hdir):
    """Recompute every manifest link from the stored snapshots and events. Returns list of problems."""
    from collections import defaultdict
    bad, prev = [], "0" * 64
    try:
        lines = [json.loads(l) for l in open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") if l.strip()]
    except FileNotFoundError:
        return ["manifest missing"]
    if not lines:
        return ["manifest empty"]
    events = defaultdict(list)
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for l in f:
                if l.strip():
                    e = json.loads(l)
                    events[e.get("date")].append(e)
    except FileNotFoundError:
        pass
    dates = {m["date"] for m in lines}
    for d in sorted(set(events) - dates):
        bad.append(f"{d}: events without a manifest entry")
    for m in lines:
        p = os.path.join(hdir, "snapshots", f"{m['date']}.json.gz")
        try:
            with gzip.open(p, "rb") as f:
                body = f.read()
            h = hashlib.sha256(body).hexdigest()
            if len(json.loads(body).get("servers", {})) != m.get("servers"):
                bad.append(f"{m['date']}: server count differs")
        except FileNotFoundError:
            bad.append(f"{m['date']}: snapshot missing")
            h = None
        if h and h != m["snapshot_sha256"]:
            bad.append(f"{m['date']}: snapshot hash differs")
        ev = events.get(m["date"], [])
        if len(ev) != m.get("events") or hashlib.sha256(b"".join(_canon(e) for e in ev)).hexdigest() != m["events_sha256"]:
            bad.append(f"{m['date']}: events differ")
        if m["prev"] != prev:
            bad.append(f"{m['date']}: chain broken")
        want = hashlib.sha256(f"{m['prev']}|{m['date']}|{m['snapshot_sha256']}|{m['events_sha256']}".encode()).hexdigest()
        if want != m["chain"]:
            bad.append(f"{m['date']}: chain hash differs")
        prev = m["chain"]
    last = lines[-1]["date"]
    latest = _read_gz(os.path.join(hdir, "latest.json.gz"))
    snap = _read_gz(os.path.join(hdir, "snapshots", f"{last}.json.gz")) or {}
    if latest != snap.get("servers"):
        bad.append(f"latest.json.gz differs from the {last} snapshot")
    extra = sorted(set(f[:-8] for f in os.listdir(os.path.join(hdir, "snapshots")) if f.endswith(".json.gz")) - dates)
    bad += [f"{d}: snapshot not in the manifest" for d in extra]
    return bad


def context(hdir, today=None, days=None):
    """For every server in the newest snapshot: weekly score change (or None) and the number of
    consecutive daily records at 100 under the current rules (or None when there is no history).
    The streak is counted up to `days` + 1 records (31 by default), which is all the Diamond rule needs."""
    from datetime import date as D, timedelta
    days = days or S.DIAMOND_DAYS
    try:  # only days recorded in the manifest count (a stray snapshot file is ignored)
        snaps = sorted({json.loads(l)["date"] for l in open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") if l.strip()})
    except FileNotFoundError:
        snaps = []
    if not snaps:
        return {}
    last = snaps[-1]
    t = D.fromisoformat(today or last)
    by_date = {}
    for k in range(days + 1):
        dd = (t - timedelta(days=k)).isoformat()
        if dd in snaps:
            by_date[dd] = (_read_gz(os.path.join(hdir, "snapshots", f"{dd}.json.gz")) or {}).get("servers", {})
    cur = by_date.get(t.isoformat()) or {}
    week = by_date.get((t - timedelta(days=7)).isoformat())
    out = {}
    for n, c in cur.items():
        delta = week_score = None
        if week and n in week and week[n].get("rules") == c.get("rules"):
            delta, week_score = c["score"] - week[n]["score"], week[n]["score"]
        streak = 0
        for k in range(days + 1):
            rec = by_date.get((t - timedelta(days=k)).isoformat(), {}).get(n)
            if not rec or rec.get("score") != 100 or rec.get("rules") != c.get("rules"):
                break
            streak += 1
        out[n] = {"delta": delta, "streak": streak, "week_score": week_score, "rules": c.get("rules")}
    return out


def events_by_server(hdir, limit=12):
    """Newest events per server (oldest first within each list), read in one pass."""
    from collections import defaultdict, deque
    out = defaultdict(lambda: deque(maxlen=limit))
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for line in f:
                e = json.loads(line)
                out[e["server"]].append(e)
    except FileNotFoundError:
        pass
    return {k: list(v) for k, v in out.items()}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "verify":
        probs = verify(a[1])
        print("\n".join(probs) or "ok")
        sys.exit(1 if probs else 0)
    date = None
    if "--date" in a:
        i = a.index("--date"); date = a[i + 1]; del a[i:i + 2]
    hdir, regp, sigp = a
    reg = json.load(open(regp, encoding="utf-8"))
    reg = reg if isinstance(reg, list) else reg.get("servers", reg)
    sig = json.load(open(sigp, encoding="utf-8"))
    print(json.dumps(update(hdir, reg, sig, date)))
