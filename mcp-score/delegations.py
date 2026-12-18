"""Daily record of delegation statements: D1 (mcp-server/src/delegation.ts) -> signed ledger (mcp-data: delegations/history).

  python delegations.py LEDGER_DIR    # the last complete UTC day into the ledger (needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID)
  python delegations.py verify LEDGER_DIR

Each day's entry holds every domain's last valid "delegates" list (as observed, with when it was last observed) and the
changes detected that day, hash-chained like mcp-score/history.py and signed by the workflow. It records observations:
what a domain publicly listed when Synthfide read it. It is not a record of authorization.
"""
import json, os, sys
from datetime import date as D, datetime, timedelta, timezone

import history as H
from outcomes import D1, PAGE

RULES = "delegation-1"


def state(db):
    """{principal: {"entries", "digest", "list_seen_at"}} for every domain with a valid list, a page at a time."""
    out, after = {}, ""
    while True:
        page = db.query("SELECT principal, entries, digest, list_seen_at FROM principals WHERE entries IS NOT NULL AND principal > ?1 "
                        f"ORDER BY principal LIMIT {PAGE}", after)
        for r in page:
            out[r["principal"]] = {"entries": json.loads(r["entries"]), "digest": r["digest"], "list_seen_at": r["list_seen_at"]}
        if len(page) < PAGE:
            return out
        after = page[-1]["principal"]


def events(db, day):
    """The changes detected on `day`, in the order they were recorded."""
    nxt = (D.fromisoformat(day) + timedelta(days=1)).isoformat()
    out, after = [], 0
    while True:
        page = db.query("SELECT id, principal, agent, type, detected_at, previous_at, before, after FROM delegation_events "
                        f"WHERE detected_at >= ?1 AND detected_at < ?2 AND id > ?3 ORDER BY id LIMIT {PAGE}", day, nxt, after)
        out += [{"date": day, "principal": r["principal"], "agent": r["agent"], "event": r["type"], "detected_at": r["detected_at"],
                 "previous_observed_at": r["previous_at"], "before": json.loads(r["before"]) if r["before"] else None,
                 "after": json.loads(r["after"]) if r["after"] else None} for r in page]
        if len(page) < PAGE:
            return out
        after = page[-1]["id"]


def run(db, hdir, now=None, out=sys.stdout):
    """Appends the last complete UTC day (skipped when it is already there). Reads D1 only."""
    day = ((now or datetime.now(timezone.utc)) - timedelta(days=1)).strftime("%Y-%m-%d")
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    last = H.prepare(hdir)
    if last and last["date"] >= day:
        line = {"date": day, "skipped": True}
    else:
        line = H.commit(hdir, day, RULES, state(db), events(db, day), last)
    out.write("\n".join([f"### Delegation statements {day}", "", "- " + ("already in the ledger" if line.get("skipped") else "written to the ledger"), ""]))
    return line


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "verify":
        probs = H.verify(a[1])
        print("\n".join(probs) or "ok")
        sys.exit(1 if probs else 0)
    tok, acc = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok or not acc:
        raise SystemExit("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    run(D1(tok, acc), a[0])
