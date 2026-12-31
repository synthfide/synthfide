"""Most improved this week: the servers whose score rose most over the last full week, to thank their maintainers.

A week runs Monday to Sunday (UTC). Each list compares the daily records (history.py) of the two Sundays that
close the newest full week and the week before: the newest full week is the one whose Sunday came before the
build day. When either Sunday has no record, that week has no list and the page says so; no other day stands in.
A server is listed only when:
  - both records exist, under the same rules version, each with a published score;
  - the score went up; and
  - at least one check went from not met (or partly met) to met or to more points. A check that only
    finished (pending before) is not counted, so a rise from our own reading alone never lists anyone.
Only the two records decide who is listed; today's data is used for the name shown and the link alone.
"""

import json
import os
import zlib
from datetime import date as D, datetime, timedelta, timezone

import history as H
import score as S

TOP = 20


def _pts(v):
    if v == "pass":
        return 10**6  # met beats any partial
    if isinstance(v, str) and v.startswith("partial:"):
        try:
            return int(v.split(":")[1])
        except ValueError:
            return None
    if v == "miss":
        return 0
    return None  # na / unknown have no previous point value


# The weekly board leaves out both maintenance checks: "recent" follows dates, and "active" also
# turns met when a repository can no longer be found at all, so either can rise without any step by the project.
# A server is also compared only when its earlier record had every check read (none pending), so a check that
# finishes reading cannot count as a step.
DATED = ("recent", "active")


def better(a, b, *, skip=DATED, newly_applicable=False):
    """(checks now met, checks with more points but still partly met), from record a to record b."""
    met, more = [], []
    for cid, *_ in S.CHECKS:
        if cid in skip:
            continue
        old, new = (a or {}).get(cid), (b or {}).get(cid)
        if newly_applicable and old == "na" and new == "pass":
            met.append(cid)
            continue
        x, y = _pts(old), _pts(new)
        if x is not None and y is not None and y > x:
            (met if new == "pass" else more).append(cid)
    return met, more


def recorded_days(hdir):
    try:
        with open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") as f:
            return sorted({json.loads(l)["date"] for l in f if l.strip()})
    except (FileNotFoundError, ValueError, KeyError):
        return []


def _read(hdir, day):
    try:
        return H._read_gz(os.path.join(hdir, "snapshots", f"{day}.json.gz"))
    except (OSError, ValueError, EOFError, zlib.error):
        return None  # unreadable counts as missing


def records(hdir):
    """Positive observations, newest first. Keep only adjacent snapshots in memory.
    A daily snapshot also captures promotions without a score event (30 days at 100)."""
    out, prev, streaks = {}, {}, {}
    last = None
    for day in recorded_days(hdir):
        date = D.fromisoformat(day)
        doc = _read(hdir, day)
        cur = doc.get("servers") if isinstance(doc, dict) else None
        if not isinstance(cur, dict):
            continue
        if last is None or date - last != timedelta(days=1):
            prev, streaks = {}, {}
        runs = {}
        for name, b in cur.items():
            a = prev.get(name)
            if not b.get("rules") or b.get("score") is None:
                continue
            same = a and a.get("rules") == b["rules"] and a.get("score") is not None
            if b["score"] == 100:
                runs[name] = 1 + (streaks.get(name, 0) if same else 0)
            if not same:
                continue
            diamond = runs.get(name) == S.DIAMOND_DAYS
            before, after = a.get("status"), b.get("status")
            if before == after and not diamond:
                continue
            rose = b["score"] > a["score"]
            # Snapshots do not store the archive flag. Only an explicit Registry
            # reactivation distinguishes recovery from a missing repository.
            restored = a.get("registry_status") in ("deprecated", "deleted") and b.get("registry_status") == "active"
            met, more = better(before, after, skip=() if restored else ("active",), newly_applicable=rose)
            if not (met or more or diamond):
                continue  # completing a pending read alone is not a fix
            row = {"date": day, "checks": met, "improved": more}
            if rose:
                row.update({"from": a["score"], "to": b["score"]})
            if diamond or rose:
                old, new = S.tier(a["score"], streaks.get(name)), S.tier(b["score"], runs.get(name))
                if old != new:
                    row.update(tier_from=old, tier_to=new)
            out.setdefault(name, []).append(row)
        prev, streaks, last = cur, runs, date
    for rows in out.values():
        rows.reverse()
    return out


def sundays(today):
    """(Sunday before the newest full week, Sunday that closes it, its Monday) for a build on `today`."""
    t = D.fromisoformat(today) if isinstance(today, str) else today
    end = t - timedelta(days=(t.weekday() + 1) % 7 or 7)  # the last Sunday before today
    return (end - timedelta(days=7)).isoformat(), end.isoformat(), (end - timedelta(days=6)).isoformat()


def empty(week=None, start=None, end=None, missing=None):
    return {"week": week, "from": start, "to": end, "missing": missing or [], "count": 0, "servers": []}


def board(hdir, pages=None, today=None, top=TOP):
    """{"week": Monday, "from": Sunday, "to": Sunday, "missing": [days without a record], "count": servers that
    qualify, "servers": the top ones}. pages: {name: title} of the official Registry's servers that have a page; only
    those are listed (a server found in another directory gets its packages from its repository, so a package read
    that comes back can change several checks at once without the project doing anything)."""
    today = today or datetime.now(timezone.utc).date().isoformat()
    start, end, mon = sundays(today)
    if not hdir:
        return empty()
    days = set(recorded_days(hdir))
    snap = {d: _read(hdir, d) if d in days else None for d in (start, end)}
    missing = [d for d in (start, end) if not isinstance(snap[d], dict) or not isinstance(snap[d].get("servers"), dict)]
    if missing:  # a day not recorded, or recorded with its file not there: no list, and no other day stands in
        return empty(mon, start, end, missing)
    a, b = snap[start]["servers"], snap[end]["servers"]
    rows = []
    for n, y in b.items():
        x = a.get(n)
        if not x or x.get("rules") != y.get("rules") or x.get("score") is None or y.get("score") is None:
            continue
        if pages is not None and n not in pages:
            continue
        up = y["score"] - x["score"]
        met, more = better(x.get("status"), y.get("status"))
        if up <= 0 or not (met or more) or S.U in (x.get("status") or {}).values():
            continue
        rows.append(
            {
                "name": n,
                "title": (pages or {}).get(n) or "",
                "from": x["score"],
                "to": y["score"],
                "gain": up,
                "checks": met,
                "improved": more,
            }
        )
    rows.sort(key=lambda r: (-r["gain"], -r["to"], r["name"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    out = empty(mon, start, end)
    out.update(count=len(rows), servers=rows[:top])
    return out


def place(b, name):
    """This server's row on the board, or None."""
    return next((r for r in b.get("servers") or [] if r["name"] == name), None)
