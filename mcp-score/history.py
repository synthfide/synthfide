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
import gzip, shutil
import hashlib
import json
import os
import re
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
    last = prepare(hdir)
    if last and last["date"] >= date:
        return {"date": date, "skipped": True}
    cur = snapshot(reg, sig, now)
    prev = _read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    return commit(hdir, date, S.RULES_VERSION, cur, diff(prev, cur, date), last)


def _step(name):
    """Where a test may stop a write (tests/test_gates.py Interrupted); does nothing otherwise."""


PENDING = "pending.json"  # written before a day's files change, removed once its manifest line is written
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except FileNotFoundError:
        return None


def _fsync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def commit(hdir, date, rules, cur, ev, last):
    """Write one day: snapshot, latest, events and the hash-chained manifest line (shared with agents/).
    A pending record is written first and removed last: the day, the chain and the byte sizes of manifest
    and events before the write, and the hash of the previous latest (kept as latest.json.gz.prev). recover()
    uses it to undo exactly this write if it stops partway, and nothing else."""
    man, evp, lat = (os.path.join(hdir, f) for f in ("manifest.jsonl", "events.jsonl", "latest.json.gz"))
    size = lambda p: os.path.getsize(p) if os.path.exists(p) else 0  # noqa: E731
    pend = {"date": date, "prev_chain": last["chain"] if last else "0" * 64, "manifest_size": size(man),
            "events_size": size(evp), "latest_sha256": _sha(lat)}
    if pend["latest_sha256"]:
        shutil.copyfile(lat, lat + ".prev")
        _fsync(lat + ".prev")
    _write_atomic(os.path.join(hdir, PENDING), json.dumps(pend, sort_keys=True).encode())
    _step("pending")
    body = _canon({"date": date, "rules": rules, "servers": cur})
    snap = os.path.join(hdir, "snapshots", f"{date}.json.gz")
    _write_gz(snap, body)
    _fsync(snap)
    _step("snapshot")
    _write_gz(lat, _canon(cur))
    _fsync(lat)
    _step("latest")
    with open(evp, "a", encoding="utf-8") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    _step("events")
    snap_hash = hashlib.sha256(body).hexdigest()
    ev_hash = hashlib.sha256(b"".join(_canon(e) for e in ev)).hexdigest()
    prev_chain = pend["prev_chain"]
    chain = hashlib.sha256(f"{prev_chain}|{date}|{snap_hash}|{ev_hash}".encode()).hexdigest()
    line = {"date": date, "servers": len(cur), "events": len(ev), "snapshot_sha256": snap_hash,
            "events_sha256": ev_hash, "prev": prev_chain, "chain": chain, "rules": rules}
    with open(man, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    _step("manifest")
    os.remove(os.path.join(hdir, PENDING))  # the day is complete
    _step("cleared")
    if os.path.exists(lat + ".prev"):
        os.remove(lat + ".prev")
    return line


def _write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _pending_problem(hdir, pend):
    """Why a pending record cannot be trusted to undo a write (None when it can): every field present with
    its type, the manifest and events at least as long as recorded, the recorded manifest prefix ending in
    the recorded chain, the day later than every finished day, and the latest backup matching its hash."""
    want = {"date": str, "prev_chain": str, "manifest_size": int, "events_size": int}
    if not isinstance(pend, dict) or any(not isinstance(pend.get(k), t) or isinstance(pend.get(k), bool) for k, t in want.items()):
        return "pending record incomplete"
    if not _DATE.match(pend["date"]) or not re.fullmatch(r"[0-9a-f]{64}", pend["prev_chain"]):
        return "pending record malformed"
    if "latest_sha256" not in pend or not (pend["latest_sha256"] is None or re.fullmatch(r"[0-9a-f]{64}", str(pend["latest_sha256"]))):
        return "pending record malformed"
    man, evp, lat = (os.path.join(hdir, f) for f in ("manifest.jsonl", "events.jsonl", "latest.json.gz"))
    raw = open(man, "rb").read() if os.path.exists(man) else b""
    evs = os.path.getsize(evp) if os.path.exists(evp) else 0
    if pend["manifest_size"] < 0 or pend["events_size"] < 0 or len(raw) < pend["manifest_size"] or evs < pend["events_size"]:
        return "files shorter than the pending record says"
    head = raw[:pend["manifest_size"]]
    if head and not head.endswith(b"\n"):
        return "pending record does not end on a manifest line"
    try:
        lines = [json.loads(l) for l in head.split(b"\n") if l.strip()]
    except ValueError:
        return "manifest before the write is unreadable"
    if (lines[-1]["chain"] if lines else "0" * 64) != pend["prev_chain"]:
        return "pending record does not follow the last finished day"
    if any(m.get("date", "") >= pend["date"] for m in lines):
        return "pending record names a finished day"
    if pend["latest_sha256"] and _sha(lat + ".prev") != pend["latest_sha256"] and _sha(lat) != pend["latest_sha256"]:
        return "no intact copy of the previous latest"
    return None


def recover(hdir):
    """Undo a day whose write stopped partway, and nothing else. Only a pending record that matches the
    history (see _pending_problem) allows any change: then manifest and events go back to their recorded
    sizes, that day's snapshot goes, and latest goes back to its recorded copy; if that day's manifest line
    was written completely, the day was finished and only the record is cleared. Without a trustworthy record
    nothing is touched, and verify() reports the history. Running it again after it stops is safe."""
    pp, man, evp, lat = (os.path.join(hdir, f) for f in (PENDING, "manifest.jsonl", "events.jsonl", "latest.json.gz"))
    if not os.path.exists(pp):
        if os.path.exists(lat + ".prev"):  # a finished write stopped before removing its backup copy
            os.remove(lat + ".prev")
            return ["backup of the previous latest removed"]
        return []
    try:
        pend = json.load(open(pp, encoding="utf-8"))
    except ValueError:
        return []
    why = _pending_problem(hdir, pend)
    if why:
        return []  # verify() reports the pending record; every file stays as it is
    date = pend["date"]
    with open(man, "rb") if os.path.exists(man) else open(os.devnull, "rb") as f:
        f.seek(pend["manifest_size"])
        tail = f.read()
    try:
        m = json.loads(tail) if tail.endswith(b"\n") and tail.count(b"\n") == 1 else None
        snap = _read_gz(os.path.join(hdir, "snapshots", f"{date}.json.gz"))
        finished = bool(m) and m.get("date") == date and m.get("prev") == pend["prev_chain"] and \
            snap is not None and hashlib.sha256(_canon(snap)).hexdigest() == m.get("snapshot_sha256")
    except Exception:
        finished = False
    done = []
    if not finished:
        for path, n in ((man, pend["manifest_size"]), (evp, pend["events_size"])):
            if os.path.exists(path) and os.path.getsize(path) > n:
                with open(path, "r+b") as f:
                    f.truncate(n)
                    f.flush()
                    os.fsync(f.fileno())
                if n == 0 and path == man:
                    os.remove(path)  # the first day: no history yet
                done.append(f"{os.path.basename(path)} cut back to before {date}")
                _step("undo " + os.path.basename(path))
        snap = os.path.join(hdir, "snapshots", f"{date}.json.gz")
        if os.path.exists(snap):
            os.remove(snap)
            done.append(f"snapshot {date} removed")
            _step("undo snapshot")
        if pend["latest_sha256"] and _sha(lat) != pend["latest_sha256"]:
            os.replace(lat + ".prev", lat)
            done.append("latest.json.gz restored")
            _step("undo latest")
        elif not pend["latest_sha256"] and os.path.exists(lat):
            os.remove(lat)
            done.append("latest.json.gz removed")
    if os.path.exists(lat + ".prev"):
        os.remove(lat + ".prev")
    os.remove(pp)
    return done or ["finished write confirmed"]


def prepare(hdir):
    """Before any history is extended (agents and MCP alike): roll back an unfinished write, then require the
    whole history to verify. Returns the manifest's last line (None for a new history); stops otherwise."""
    undone = recover(hdir)
    if undone:
        print("recovered:", "; ".join(undone), file=sys.stderr)
    if os.path.exists(os.path.join(hdir, "manifest.jsonl")) or leftovers(hdir):
        bad = verify(hdir)
        if bad:
            raise SystemExit("history does not verify: " + "; ".join(bad[:5]))
    return _last_line(os.path.join(hdir, "manifest.jsonl"))


def leftovers(hdir):
    """History files present without a manifest: never read as an empty history."""
    sd = os.path.join(hdir, "snapshots")
    return [f for f in ("latest.json.gz", "events.jsonl", PENDING) if os.path.exists(os.path.join(hdir, f))
            and os.path.getsize(os.path.join(hdir, f))] + \
        (["snapshots"] if os.path.isdir(sd) and os.listdir(sd) else [])


def verify(hdir):
    """Recompute every manifest link from the stored snapshots and events. Returns list of problems."""
    try:
        return _verify(hdir)
    except Exception as e:  # damage that does not even parse is a problem to report, never a crash
        return [f"history unreadable ({type(e).__name__})"]


def _verify(hdir):
    if os.path.exists(os.path.join(hdir, PENDING)):
        return ["a write was stopped partway (pending.json): run the history update to roll it back"]
    from collections import defaultdict
    bad, prev = [], "0" * 64
    try:
        with open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") as f:
            lines = [json.loads(l) for l in f if l.strip()]
    except FileNotFoundError:
        return ["manifest missing"]
    except ValueError:
        return ["manifest unreadable"]
    if not lines:
        return ["manifest empty"]
    for f in ("manifest.jsonl", "events.jsonl"):  # the next append must start on a line of its own
        path = os.path.join(hdir, f)
        if os.path.exists(path) and os.path.getsize(path):
            with open(path, "rb") as fh:
                fh.seek(-1, 2)
                if fh.read() != b"\n":
                    bad.append(f"{f} does not end with a line break")
    if [m["date"] for m in lines] != sorted({m["date"] for m in lines}):
        bad.append("manifest days out of order or repeated")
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
            doc = json.loads(body)
            if len(doc.get("servers", {})) != m.get("servers"):
                bad.append(f"{m['date']}: server count differs")
            if doc.get("date") != m["date"] or doc.get("rules") != m.get("rules"):
                bad.append(f"{m['date']}: day or rules differ from the snapshot")  # rules is outside the chain hash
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
