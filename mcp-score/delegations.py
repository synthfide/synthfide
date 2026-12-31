"""Daily record of delegation statements: D1 (mcp-server/src/delegation.ts) -> signed ledger (mcp-data: delegations/history).

  python delegations.py LEDGER_DIR    # the last complete UTC day into the ledger (needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID)
  python delegations.py verify LEDGER_DIR

Each day's entry holds every domain's last valid "delegates" list (as observed, with when it was last observed) and the
changes detected that day, hash-chained like mcp-score/history.py and signed by the workflow. It records observations:
what a domain publicly listed when Synthfide read it (each snapshot is the lists as of the end of that day). It is not a record of authorization.
"""

import json, os, sys
from datetime import date as D, datetime, timedelta, timezone

import history as H
from outcomes import D1, PAGE

RULES = "delegation-1"


def state(db, cutoff):
    """{principal: {"agents": {agent: entry}, "list_seen_at": time}} as of just before `cutoff` (the next day's start):
    every domain with a valid list observed by then, empty lists included. The lists are rebuilt from the recorded
    changes (every change of a valid list is an event) and list_seen_at is the last valid-list observation, so a day's
    snapshot and its events share one cut-off. A page at a time."""
    seen, after = {}, ""
    while True:
        page = db.query(
            "SELECT principal, max(seen_at) AS seen_at FROM delegation_seen WHERE day < ?1 AND principal > ?2 "
            f"GROUP BY principal ORDER BY principal LIMIT {PAGE}",
            cutoff[:10],
            after,
        )
        seen.update((r["principal"], r["seen_at"]) for r in page)
        if len(page) < PAGE:
            break
        after = page[-1]["principal"]
    agents, after = {}, 0
    while True:
        page = db.query(
            "SELECT id, principal, agent, type, after FROM delegation_events WHERE detected_at < ?1 AND id > ?2 "
            f"ORDER BY id LIMIT {PAGE}",
            cutoff,
            after,
        )
        for r in page:
            listed = agents.setdefault(r["principal"], {})
            if r["type"] == "removed":
                listed.pop(r["agent"], None)
            else:
                listed[r["agent"]] = json.loads(r["after"])
        if len(page) < PAGE:
            break
        after = page[-1]["id"]
    return {p: {"agents": agents.get(p, {}), "list_seen_at": seen.get(p)} for p in sorted(set(seen) | set(agents))}


def events(db, day):
    """The changes detected on `day`, in the order they were recorded."""
    nxt = (D.fromisoformat(day) + timedelta(days=1)).isoformat()
    out, after = [], 0
    while True:
        page = db.query(
            "SELECT id, principal, agent, type, detected_at, previous_at, before, after FROM delegation_events "
            f"WHERE detected_at >= ?1 AND detected_at < ?2 AND id > ?3 ORDER BY id LIMIT {PAGE}",
            day,
            nxt,
            after,
        )
        out += [
            {
                "date": day,
                "principal": r["principal"],
                "agent": r["agent"],
                "event": r["type"],
                "detected_at": r["detected_at"],
                "previous_observed_at": r["previous_at"],
                "before": json.loads(r["before"]) if r["before"] else None,
                "after": json.loads(r["after"]) if r["after"] else None,
            }
            for r in page
        ]
        if len(page) < PAGE:
            return out
        after = page[-1]["id"]


def first_day(db):
    r = db.query("SELECT min(day) AS t FROM delegation_seen")
    return r[0]["t"][:10] if r and r[0].get("t") else None


def run(db, hdir, now=None, out=sys.stdout):
    """Appends every complete UTC day after the ledger's last one, up to yesterday, in order: a day missed by a failed
    run is filled by the next one. Reads D1 only. Returns the manifest lines written."""
    yesterday = ((now or datetime.now(timezone.utc)) - timedelta(days=1)).date()
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    last = H.prepare(hdir)
    start = (
        D.fromisoformat(last["date"]) + timedelta(days=1)
        if last
        else (D.fromisoformat(first_day(db)) if first_day(db) else yesterday)
    )
    lines, day = [], start
    while day <= yesterday:
        d, nxt = day.isoformat(), (day + timedelta(days=1)).isoformat()
        last = H.commit(hdir, d, RULES, state(db, nxt), events(db, d), last)
        lines.append(last)
        day += timedelta(days=1)
    out.write(
        "\n".join(
            [
                f"### Delegation statements {yesterday.isoformat()}",
                "",
                "- " + ("written to the ledger" if lines else "already in the ledger"),
                "",
            ]
        )
    )
    return lines


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "verify":
        probs = H.verify(a[1])
        print("\n".join(probs) or "ok")
        sys.exit(1 if probs else 0)
    tok, acc = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok or not acc:
        raise SystemExit("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    scan = datetime.fromisoformat(a[1]).replace(tzinfo=timezone.utc) if len(a) > 1 else None
    run(D1(tok, acc), a[0], scan)
