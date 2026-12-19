"""Most improved this week: the servers whose score rose most over the last full week, to thank their maintainers.

A week runs Monday to Sunday (UTC). The list compares each server's record on the last recorded day of the
newest full week with its record on the last recorded day of the week before, from the daily history
(history.py). A server is listed only when:
  - both records exist, under the same rules version, each with a published score;
  - the score went up; and
  - at least one check went from not met (or partly met) to met or to more points. A check that only
    finished (pending before) is not counted, so a rise from our own reading alone never lists anyone.
The list is the same all week and changes each Monday after the Sunday record is in.
"""
import json
import os
from datetime import date as D, timedelta

import history as H
import score as S

TOP = 20


def _pts(v):
    if v == "pass":
        return 10 ** 6  # met beats any partial
    if isinstance(v, str) and v.startswith("partial:"):
        try:
            return int(v.split(":")[1])
        except ValueError:
            return None
    if v == "miss":
        return 0
    return None  # na / unknown: not a step the project took


def better(a, b):
    """Checks that went from not met or partly met (a) to met or more points (b)."""
    out = []
    for c in S.CHECKS:
        x, y = _pts((a or {}).get(c[0])), _pts((b or {}).get(c[0]))
        if x is not None and y is not None and y > x:
            out.append(c[0])
    return out


def recorded_days(hdir):
    try:
        with open(os.path.join(hdir, "manifest.jsonl"), encoding="utf-8") as f:
            return sorted({json.loads(l)["date"] for l in f if l.strip()})
    except (FileNotFoundError, ValueError, KeyError):
        return []


def week_of(day):
    """Monday of the week that holds day."""
    return day - timedelta(days=day.weekday())


def pick(days):
    """(start day, end day, Monday of the week) for the newest full week, or None.
    A week is full once its Sunday is recorded or a later day is."""
    ds = [D.fromisoformat(d) for d in days]
    if not ds:
        return None
    last = ds[-1]
    mon = week_of(last)
    if last.weekday() != 6:  # the newest week is not over yet: use the one before
        mon -= timedelta(days=7)
    end = max((d for d in ds if mon <= d <= mon + timedelta(days=6)), default=None)
    prev = mon - timedelta(days=7)
    start = max((d for d in ds if prev <= d <= prev + timedelta(days=6)), default=None)
    if not end or not start:
        return None
    return start.isoformat(), end.isoformat(), mon.isoformat()


def board(hdir, titles=None, top=TOP):
    """{"week": Monday, "from": day, "to": day, "servers": [...], "count": n} or {"week": None, ...} without data.
    titles: {name: title} of servers that have a page; only those are listed."""
    p = pick(recorded_days(hdir)) if hdir else None
    if not p:
        return {"week": None, "from": None, "to": None, "count": 0, "servers": []}
    start, end, mon = p
    a = (H._read_gz(os.path.join(hdir, "snapshots", f"{start}.json.gz")) or {}).get("servers", {})
    b = (H._read_gz(os.path.join(hdir, "snapshots", f"{end}.json.gz")) or {}).get("servers", {})
    rows = []
    for n, y in b.items():
        x = a.get(n)
        if not x or x.get("rules") != y.get("rules") or x.get("score") is None or y.get("score") is None:
            continue
        if titles is not None and n not in titles:
            continue
        up = y["score"] - x["score"]
        met = better(x.get("status"), y.get("status"))
        if up <= 0 or not met:
            continue
        rows.append({"name": n, "title": (titles or {}).get(n) or "", "from": x["score"], "to": y["score"], "gain": up, "checks": met})
    rows.sort(key=lambda r: (-r["gain"], -r["to"], r["name"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return {"week": mon, "from": start, "to": end, "count": len(rows), "servers": rows[:top]}


def place(b, name):
    """This server's row on the board, or None."""
    return next((r for r in b.get("servers") or [] if r["name"] == name), None)
