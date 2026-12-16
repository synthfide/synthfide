"""Claim ledger for MCP server pages (rules v1.1). Fully automatic, no manual review.

A claim says: "the maintainers of the source listed in the official MCP Registry entry
acknowledge this page". It is verified when
- the repository in the Registry entry itself (never one found only in package metadata) has
  `.github/synthfide.json` on its default branch naming the exact server
  ({"server": "<name>"} or {"servers": ["<name>", ...]}; no wildcards), or
- for hosted servers under a domain namespace, https://<namespace domain>/.well-known/synthfide.json
  names it.

Identity binding
- GitHub claims are bound to the repository id and owner id. A rename keeps the claim; a change of
  repository id or owner id (transfer, delete and re-create) suspends it at once.
- Forks cannot claim. If repository metadata (id, owner id, fork) is unavailable, no new claim is made.
- Re-checked for each server on every scan. If the file is there but no longer names the server,
  the claim ends at once (withdrawn). If the file is gone, two scans at least 20 hours apart that
  confirm it is missing end the claim; a scan that cannot read it counts for nothing. A claim that
  could not be re-checked for 72 hours is not shown until it is checked again.
- If the Registry entry later points to another repository, its id differs and the claim ends.
- A claim never changes a score, an order or any exposure.

Early Claim (a public label; it never changes a score, an order or exposure)
- The first 500 distinct owners (GitHub owner id, or domain) with an active claim get it on one
  server each: their first claimed one. More claims by the same owner add nothing.
- The 500 places are counted once and never reopen: if a claim ends, its label is removed for good
  and the place is not passed on. Once all 500 are taken the offer is closed.

  python claims.py LEDGER.json REGISTRY.json SIGNALS.json
"""
import json, os, sys, time

EARLY_LIMIT = 500   # distinct owners
LAPSE_AFTER = 2
LAPSE_MIN_HOURS = 20
STALE_HOURS = 72


def names_in(doc):
    items = doc if isinstance(doc, list) else [doc]
    out = set()
    for i in items:
        if isinstance(i, dict):
            v = i.get("server") or i.get("servers")
            for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else []):
                if isinstance(x, str) and "*" not in x:
                    out.add(x)
    return out


def check(name, sig):
    """Return ("ok", identity) | ("missing", None) | ("unknown", None) | ("ineligible", reason)."""
    g = (sig or {}).get("github")
    site = (sig or {}).get("site") or {}
    if g and not g.get("via"):
        c = g.get("claim")
        if c == "unknown":
            return "unknown", None
        if isinstance(c, (dict, list)) and name not in names_in(c):
            return "withdrawn", None
        if isinstance(c, (dict, list)) and name in names_in(c):
            if g.get("fork") is True:
                return "ineligible", "fork"
            if not g.get("repo_id") or not g.get("owner_id") or g.get("fork") is None:
                return "unknown", None  # cannot bind identity: no new claim
            return "ok", {"kind": "github", "owner": f"github:{g['owner_id']}", "repo_id": g["repo_id"],
                          "owner_id": g["owner_id"], "evidence": f"https://github.com/{g.get('full_name') or g['owner'] + '/' + g['repo']}/blob/HEAD/.github/synthfide.json"}
    c = site.get("claim")
    if c == "unknown":
        return "unknown", None
    if isinstance(c, (dict, list)) and name not in names_in(c):
        return "withdrawn", None
    if isinstance(c, (dict, list)) and name in names_in(c) and site.get("claim_url"):
        return "ok", {"kind": "domain", "owner": f"domain:{site['claim_domain']}", "evidence": site["claim_url"]}
    return "missing", None


def _hours(a, b):
    from datetime import datetime
    p = lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))
    return (p(b) - p(a)).total_seconds() / 3600


def _end(rec, now, why):
    rec["active"] = False
    rec.pop("first_missing", None)
    rec["ended_at"], rec["ended_why"] = now, why
    if rec.get("early"):
        rec["early"], rec["early_lost"] = False, True


def update(ledger, registry_names, signals, now=None):
    now = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for name in registry_names:
        sig = signals.get(name)
        if sig is None:
            continue
        state, ident = check(name, sig)
        rec = ledger.get(name)
        if state == "unknown":
            continue
        if state == "ok":
            if rec and rec.get("active") and ident["kind"] == "github" and rec.get("kind") == "github" and \
                    (rec.get("repo_id"), rec.get("owner_id")) != (ident["repo_id"], ident["owner_id"]):
                _end(rec, now, "identity changed")
                continue
            if rec is None:
                rec = ledger[name] = {"first_verified": now}
            elif not rec.get("active"):
                rec.pop("ended_at", None)
                rec.pop("ended_why", None)
            rec.update(ident)
            rec.update({"last_verified": now, "missing": 0, "active": True})
            rec.pop("first_missing", None)
        elif rec and rec.get("active"):
            if state == "ineligible":
                _end(rec, now, "fork")
                continue
            if state == "withdrawn":
                _end(rec, now, "withdrawn")
                continue
            rec.setdefault("first_missing", now)
            rec["missing"] = rec.get("missing", 0) + 1
            if rec["missing"] >= LAPSE_AFTER and _hours(rec["first_missing"], now) >= LAPSE_MIN_HOURS:
                _end(rec, now, "file removed")
    owners_with_early = {r["owner"] for r in ledger.values() if r.get("early") or r.get("early_lost")}
    for n, r in sorted(ledger.items(), key=lambda kv: (kv[1]["first_verified"], kv[0])):
        if len(owners_with_early) >= EARLY_LIMIT:
            break
        if r.get("early") or r.get("early_lost") or not r.get("active") or r["owner"] in owners_with_early:
            continue
        r["early"] = True
        owners_with_early.add(r["owner"])
    return ledger


def early_status(ledger, now_ts=None):
    """Public Early Claim status: places taken (never reopen), whether the offer is closed, and the
    servers that currently show the label, oldest first."""
    taken = len({r["owner"] for r in ledger.values() if r.get("early") or r.get("early_lost")})
    taken = min(taken, EARLY_LIMIT)
    rows = sorted(((r["first_verified"], n) for n, r in ledger.items() if r.get("early") and shown(r, now_ts)))
    return {"limit": EARLY_LIMIT, "claimed": taken, "taken": taken, "remaining": EARLY_LIMIT - taken,
            "full": taken >= EARLY_LIMIT, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "page": "https://synthfide.com/mcp/early/",
            "servers": [{"name": n, "since": t[:10]} for t, n in rows]}


def shown(rec, now_ts=None):
    """A claim is displayed only while active and re-verified within STALE_HOURS."""
    if not rec or not rec.get("active"):
        return False
    from datetime import datetime, timezone
    now = now_ts or datetime.now(timezone.utc)
    last = datetime.fromisoformat(rec["last_verified"].replace("Z", "+00:00"))
    return (now - last).total_seconds() <= STALE_HOURS * 3600


def main(ledger_path, reg_path, sig_path):
    ledger = json.load(open(ledger_path)) if os.path.exists(ledger_path) else {}
    names = [e["server"]["name"] for e in json.load(open(reg_path))]
    signals = json.load(open(sig_path))
    update(ledger, names, signals)
    json.dump(ledger, open(ledger_path, "w"), indent=1, sort_keys=True)
    active = sum(1 for r in ledger.values() if r.get("active"))
    print(f"claims: {active} active, {sum(1 for r in ledger.values() if r.get('early'))} early records (internal, one per owner)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
