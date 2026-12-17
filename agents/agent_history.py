"""Daily identity history of every agent with a public card (kept on the mcp-data branch, agents/history).

Same layout and hash chain as mcp-score/history.py (snapshots/, latest.json.gz, events.jsonl,
manifest.jsonl; the snapshot key is "servers" so one verifier checks both). Events are neutral facts:
"payees changed", "card unreachable", never judgements.

  python agent_history.py HISTORY_DIR agents.json [--date YYYY-MM-DD]
  python agent_history.py verify HISTORY_DIR
"""
import hashlib, json, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp-score"))
import history as H  # noqa: E402  hash chain, gz helpers, verifier
import claims as C  # noqa: E402
import agent_score as S  # noqa: E402

TRACKED = ("name", "provider", "endpoints", "signing_keys", "payees", "domain_claim")


def snapshot(signals, registrable=C.registrable):
    out = {}
    for s in signals.values():
        if not s.get("card"):
            continue
        ev = S.evaluate(s, registrable)
        rec = S.identity_record(s, ev)
        rec.update(rules=S.RULES_VERSION, score=ev["score"], status=ev["status"],
                   reachable=s.get("reachable", True), checked_at=s.get("checked_at"))
        out[s["id"]] = rec
    return out


def diff(prev, cur, date):
    ev = []
    for n, c in cur.items():
        p = prev.get(n)
        if p is None:
            ev.append({"date": date, "agent": n, "type": "first_seen"})
            continue
        for k in TRACKED:
            if p.get(k) != c.get(k):
                ev.append({"date": date, "agent": n, "type": f"{k}_changed", "from": p.get(k), "to": c.get(k)})
        if p.get("card_sha256") != c.get("card_sha256") and not any(p.get(k) != c.get(k) for k in TRACKED):
            ev.append({"date": date, "agent": n, "type": "card_changed"})
        if p.get("reachable", True) != c.get("reachable", True):
            ev.append({"date": date, "agent": n, "type": "reachable" if c.get("reachable", True) else "unreachable"})
    for n in prev:
        if n not in cur:
            ev.append({"date": date, "agent": n, "type": "card_removed"})
    return ev


def update(hdir, signals, date=None):
    date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    man = os.path.join(hdir, "manifest.jsonl")
    last = H._last_line(man)
    if last and last["date"] >= date:
        return {"date": date, "skipped": True}
    cur = snapshot(signals)
    prev = H._read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    ev = diff(prev, cur, date)
    body = H._canon({"date": date, "rules": S.RULES_VERSION, "servers": cur})
    H._write_gz(os.path.join(hdir, "snapshots", f"{date}.json.gz"), body)
    H._write_gz(os.path.join(hdir, "latest.json.gz"), H._canon(cur))
    with open(os.path.join(hdir, "events.jsonl"), "a", encoding="utf-8") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    sh = hashlib.sha256(body).hexdigest()
    eh = hashlib.sha256(b"".join(H._canon(e) for e in ev)).hexdigest()
    pc = last["chain"] if last else "0" * 64
    line = {"date": date, "servers": len(cur), "events": len(ev), "snapshot_sha256": sh, "events_sha256": eh,
            "prev": pc, "chain": hashlib.sha256(f"{pc}|{date}|{sh}|{eh}".encode()).hexdigest(), "rules": S.RULES_VERSION}
    with open(man, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
    return line


def context(hdir, today=None, days=30):
    """Per agent: first_seen, last change per tracked field, changes in the window, events (newest first)
    and availability = days the card was reachable / days observed in the window."""
    out = defaultdict(lambda: {"first_seen": None, "last_change": {}, "changes_30d": 0, "events": [], "observed": 0, "reachable_days": 0})
    if not hdir or not os.path.isdir(hdir):
        return {}
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    since = (datetime.fromisoformat(today) - timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        with open(os.path.join(hdir, "events.jsonl"), encoding="utf-8") as f:
            for l in f:
                if not l.strip():
                    continue
                e = json.loads(l)
                c = out[e["agent"]]
                if e["type"] == "first_seen" and not c["first_seen"]:
                    c["first_seen"] = e["date"]
                if e["type"].endswith("_changed"):
                    c["last_change"][e["type"][:-8]] = e["date"]
                    if e["date"] > since:
                        c["changes_30d"] += 1
                c["events"].append(e)
    except FileNotFoundError:
        pass
    snaps = sorted(f[:-8] for f in os.listdir(os.path.join(hdir, "snapshots")) if f.endswith(".json.gz") and since < f[:-8] <= today) \
        if os.path.isdir(os.path.join(hdir, "snapshots")) else []
    for d in snaps:
        for n, r in ((H._read_gz(os.path.join(hdir, "snapshots", f"{d}.json.gz")) or {}).get("servers") or {}).items():
            out[n]["observed"] += 1
            out[n]["reachable_days"] += 1 if r.get("reachable", True) else 0
    for c in out.values():
        c["events"] = c["events"][::-1][:12]
    return dict(out)


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        bad = H.verify(sys.argv[2])
        print("\n".join(bad) or "history verified")
        sys.exit(1 if bad else 0)
    date = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else None
    print(update(sys.argv[1], json.load(open(sys.argv[2])), date))
