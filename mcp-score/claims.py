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
  could not be re-checked for 72 hours is not shown until it is checked again. All times are the
  scan's own check time, and each scan counts once, so replaying an old scan changes nothing.
- If the Registry entry later points to another repository, its id differs and the claim ends.
- A claim never changes the Transparency Score, regular ranking or search order.

Early Claim (a public label and list; it does not affect the Transparency Score, regular ranking or
search order)
- Only servers in the Registry snapshot taken at launch, with status active, are eligible.
- One place per owner: GitHub numeric owner id (users and organisations counted separately) or
  registrable domain (Public Suffix List, private section included). One place per repository id
  and per Registry name, for life, whichever way it was claimed.
- Order: the scan day (UTC date) that first verified the claim (claims made before launch form the first
  batch); inside a batch, SHA256("synthfide-early-claim-v1|" + owner key); an owner's
  alphabetically first server. Places are settled only on a run with GitHub claim-file reads where at
  most 5% of the repositories read failed, and where stable reference websites answered (a project's
  website that cannot be read only leaves its own server unverified). A new place needs a claim
  verified in that run. The winning owner, repository id and name are stored with
  the place for good.
- awarded_total only grows and decides when the 500 places are full; places never reopen. If a
  claim ends, its label is removed for good.

  python claims.py LEDGER.json REGISTRY.json SIGNALS.json
"""

import json, os, sys, time

EARLY_LIMIT = 500  # distinct owners
LAPSE_AFTER = 2
LAPSE_MIN_HOURS = 20
RUN_HOURS = 6  # a scan run lasts at most about 4 hours
STALE_HOURS = 72


def names_in(doc):
    items = doc if isinstance(doc, list) else [doc]
    out = set()
    for i in items:
        if isinstance(i, dict):
            v = i.get("server") or i.get("servers")
            for x in [v] if isinstance(v, str) else v if isinstance(v, list) else []:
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
            if not (_pos_int(g.get("repo_id")) and _pos_int(g.get("owner_id")) and g.get("fork") is False):
                return "unknown", None  # cannot bind identity ("unknown", missing or not a GitHub id): no new claim
            return "ok", {
                "kind": "github",
                "owner": f"github:{g['owner_id']}",
                "repo_id": g["repo_id"],
                "owner_id": g["owner_id"],
                "evidence": f"https://github.com/{g.get('full_name') or g['owner'] + '/' + g['repo']}/blob/HEAD/.github/synthfide.json",
            }
    c = site.get("claim")
    if c == "unknown":
        return "unknown", None
    if isinstance(c, (dict, list)) and name not in names_in(c):
        return "withdrawn", None
    if isinstance(c, (dict, list)) and name in names_in(c) and site.get("claim_url"):
        return "ok", {"kind": "domain", "owner": f"domain:{site['claim_domain']}", "evidence": site["claim_url"]}
    return "missing", None


def _pos_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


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


def update(
    ledger, registry_names, signals, now=None, eligible=None, active=None, psl=None, settle=True, verified_now=None
):
    """Consume each server's newest scan once. Times come from the scan itself (signal checked_at),
    so re-reading an old scan neither renews a claim nor counts another missing check."""
    now = now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for name in registry_names:
        sig = signals.get(name)
        if sig is None:
            continue
        seen = sig.get("checked_at") or now
        rec = ledger.get(name)
        if rec and rec.get("seen_scan") and seen <= rec["seen_scan"]:
            continue  # this scan was already counted
        g = sig.get("github") or {}
        if (
            rec
            and rec.get("active")
            and rec.get("kind") == "github"
            and _pos_int(g.get("repo_id"))
            and _pos_int(g.get("owner_id"))
            and (g.get("repo_id"), g.get("owner_id")) != (rec.get("repo_id"), rec.get("owner_id"))
        ):
            rec["seen_scan"] = seen  # the listed repository is now another one: suspend at once, claim file or not
            _end(rec, seen, "identity changed")
            continue
        state, ident = check(name, sig)
        if state == "unknown":
            continue
        if rec:
            rec["seen_scan"] = seen
        if state == "ok":
            if (
                rec
                and rec.get("active")
                and (
                    rec.get("kind") != ident["kind"]
                    or (
                        ident["kind"] == "github"
                        and (rec.get("repo_id"), rec.get("owner_id")) != (ident["repo_id"], ident["owner_id"])
                    )
                )
            ):
                _end(rec, seen, "identity changed")  # also a switch between domain and GitHub claims
                continue
            if rec is None:
                rec = ledger[name] = {"first_verified": seen, "seen_scan": seen}
            elif not rec.get("active"):
                rec.pop("ended_at", None)
                rec.pop("ended_why", None)
            rec.update(ident)
            rec.update({"last_verified": seen, "missing": 0, "active": True})
            rec.pop("first_missing", None)
        elif rec and rec.get("active"):
            if state == "ineligible":
                _end(rec, seen, "fork")
                continue
            if state == "withdrawn":
                _end(rec, seen, "withdrawn")
                continue
            rec.setdefault("first_missing", seen)
            rec["missing"] = rec.get("missing", 0) + 1
            if rec["missing"] >= LAPSE_AFTER and _hours(rec["first_missing"], seen) >= LAPSE_MIN_HOURS:
                _end(rec, seen, "file removed")
    if settle:
        award_early(ledger, now, eligible, active, psl, verified_now)
    return ledger


# ---------------------------------------------------------------- Early Claim
def load_psl(path):
    """Public Suffix List (ICANN and PRIVATE sections) as (rules, wildcards, exceptions)."""
    rules, wild, exc = set(), set(), set()
    for line in open(path, encoding="utf-8"):
        line = line.strip().lower()
        if not line or line.startswith("//"):
            continue
        if line.startswith("!"):
            exc.add(line[1:])
        elif line.startswith("*."):
            wild.add(line[2:])
        else:
            rules.add(line)
    return rules, wild, exc


def registrable(host, psl=None, *, require_match=False):
    """eTLD+1 of a host, e.g. api.example.co.uk -> example.co.uk, foo.vercel.app -> foo.vercel.app."""
    labels = host.lower().strip(".").split(".")
    if not psl:
        two = {
            "co.uk",
            "org.uk",
            "ac.uk",
            "com.au",
            "net.au",
            "org.au",
            "co.jp",
            "com.br",
            "com.cn",
            "co.nz",
            "co.in",
            "com.tw",
            "com.hk",
            "co.kr",
            "com.sg",
            "github.io",
            "vercel.app",
            "netlify.app",
            "pages.dev",
            "workers.dev",
            "herokuapp.com",
            "fly.dev",
            "onrender.com",
            "web.app",
            "firebaseapp.com",
        }
        n = 3 if ".".join(labels[-2:]) in two else 2
        return ".".join(labels[-n:])
    rules, wild, exc = psl
    suffix_len = 1
    for k in range(len(labels)):
        cand = ".".join(labels[k:])
        if cand in exc:
            suffix_len = len(labels) - k - 1
            break
        if cand in rules or (k + 1 < len(labels) and ".".join(labels[k + 1 :]) in wild):
            suffix_len = len(labels) - k
            break
    else:
        if require_match:
            return None
    if require_match and len(labels) <= suffix_len:
        return None
    return ".".join(labels[-(suffix_len + 1) :]) if len(labels) > suffix_len else host


def owner_key(rec, psl=None):
    if rec.get("kind") == "domain":
        return "domain:" + registrable(rec["owner"].split(":", 1)[1], psl)
    return rec["owner"]  # github:<numeric owner id>; users and organisations have distinct ids


def _order(owner):
    import hashlib

    return hashlib.sha256(("synthfide-early-claim-v1|" + owner).encode()).hexdigest()


def award_early(ledger, now, eligible=None, active=None, psl=None, verified_now=None):
    """Award places in scan batches. A batch is the run that first verified the claim; claims made
    before launch (eligible snapshot time) form one first batch. Inside a batch, owners are ordered by
    SHA256 of their key; an owner with several servers gets the alphabetically first one. Places are
    counted once: awarded_total never goes down, so a closed offer never reopens."""
    awarded_owners = {r.get("early_owner") or owner_key(r, psl) for r in ledger.values() if r.get("early_awarded")}
    awarded_repos = {r.get("early_repo_id", r.get("repo_id")) for r in ledger.values() if r.get("early_awarded")} - {
        None
    }
    launch = (eligible or {}).get("taken_at", "") if isinstance(eligible, dict) else ""
    names_ok = set(eligible["names"]) if isinstance(eligible, dict) else None
    cands = {}
    for n, r in ledger.items():
        if r.get("early_awarded") or not r.get("active") or not shown(r, _ts(now)):
            continue
        if verified_now is not None and n not in verified_now:
            continue  # a new place needs a claim (and, on GitHub, its ids) verified in this run; the batch still comes from first_verified
        if names_ok is not None and n not in names_ok:
            continue
        if active is not None and n not in active:
            continue
        if r.get("repo_id") and r["repo_id"] in awarded_repos:
            continue
        ok = owner_key(r, psl)
        if ok in awarded_owners:
            continue
        batch = max(r["first_verified"][:10], launch[:10])  # one batch per scan day, whatever order checks finished in
        cur = cands.get(ok)
        if cur is None or (batch, n) < (cur[0], cur[1]):
            cands[ok] = (batch, n)
    for ok, (batch, n) in sorted(cands.items(), key=lambda kv: (kv[1][0], _order(kv[0]))):
        if len(awarded_owners) >= EARLY_LIMIT:
            break
        r = ledger[n]
        if r.get("repo_id") and r["repo_id"] in awarded_repos:
            continue
        awarded_owners.add(ok)
        # The place is recorded for good with the identity that won it: a later change of repository or
        # owner on this record can never free that owner or repository for a second place.
        r.update(
            {
                "early": True,
                "early_awarded": True,
                "early_owner": ok,
                "early_at": now,
                "early_no": len(awarded_owners),
                "early_repo_id": r.get("repo_id"),
                "early_name": n,
            }
        )
        if r.get("repo_id"):
            awarded_repos.add(r["repo_id"])


def _ts(now):
    from datetime import datetime

    return datetime.fromisoformat(now.replace("Z", "+00:00"))


def early_status(ledger, now_ts=None, live=None):
    """Public Early Claim status. awarded_total only grows and decides when the offer is full;
    active_total counts labels shown now. The list is in Early Claim number order (the order claims were verified),
    the same number each server page shows."""
    awarded = min(len({r.get("early_owner") for r in ledger.values() if r.get("early_awarded")}), EARLY_LIMIT)
    rows = sorted(
        (
            n
            for n, r in ledger.items()
            if r.get("early") and r.get("early_no") and shown(r, now_ts) and (live is None or n in live)
        ),
        key=lambda n: (ledger[n]["early_no"], n),
    )  # only numbered places are listed
    return {
        "limit": EARLY_LIMIT,
        "awarded_total": awarded,
        "active_total": len(rows),
        "claimed": awarded,
        "remaining": EARLY_LIMIT - awarded,
        "full": awarded >= EARLY_LIMIT,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "page": "https://synthfide.com/mcp/early/",
        "servers": [{"no": ledger[n].get("early_no"), "name": n, "owner": _owner_label(ledger[n])} for n in rows],
    }


def _owner_label(r):
    if r.get("owner_label"):
        return r["owner_label"]
    if r.get("kind") == "domain":
        return r["owner"].split(":", 1)[1]
    ev = r.get("evidence", "")
    return ev.split("github.com/")[1].split("/")[0] if "github.com/" in ev else ""


def shown(rec, now_ts=None):
    """A claim is displayed only while active and re-verified within STALE_HOURS."""
    if not rec or not rec.get("active"):
        return False
    from datetime import datetime, timezone

    now = now_ts or datetime.now(timezone.utc)
    last = datetime.fromisoformat(rec["last_verified"].replace("Z", "+00:00"))
    return (now - last).total_seconds() <= STALE_HOURS * 3600


def main(ledger_path, reg_path, sig_path, psl_path=None):
    ledger = json.load(open(ledger_path)) if os.path.exists(ledger_path) else {}
    reg = json.load(open(reg_path))
    names = [e["server"]["name"] for e in reg]
    status = {
        e["server"]["name"]: (e.get("_meta", {}).get("io.modelcontextprotocol.registry/official") or {}).get(
            "status", "active"
        )
        for e in reg
    }
    active = {n for n, s in status.items() if s == "active"}
    signals = json.load(open(sig_path))
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    registry = {e["server"]["name"] for e in reg if "com.synthfide/listing" not in (e.get("_meta") or {})}
    snap_path = os.path.join(os.path.dirname(ledger_path) or ".", "early-snapshot.json")
    if not os.path.exists(snap_path):  # first run after launch: freeze who is eligible
        json.dump(
            {"taken_at": now, "names": sorted(active & registry)}, open(snap_path, "w")
        )  # active Registry entries at launch
    eligible = json.load(open(snap_path))
    psl = load_psl(psl_path) if psl_path and os.path.exists(psl_path) else None
    # Settle places only when this run's claim checks are complete enough:
    # - GitHub: at least one claim-file read in this run, and at most 5% of the repositories read failed
    #   (network trouble or rate limits on our side);
    # - websites: SITE_NET_OK=1, set by the workflow when stable reference sites answered from the runner. A single
    #   project's website that cannot be read is that site's state: its server just is not verified in this run.
    # Only this run's checks count (since SCAN_STARTED, else the last RUN_HOURS), never older cached results, and a
    # new place goes only to a claim verified in this run.
    since = os.environ.get("SCAN_STARTED") or time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - RUN_HOURS * 3600)
    )
    # Registry servers only: servers from other directories can never hold a place, so they must not dilute the rate
    fresh = [n for n in names if n in registry and n in signals and (signals[n].get("checked_at") or "") >= since]
    repos = {}
    for n in fresh:
        g = signals[n].get("github") or {}
        if g and not g.get("via"):
            k = (str(g.get("owner") or "").lower(), str(g.get("repo") or "").lower())
            repos[k] = repos.get(k, False) or g.get("claim") == "unknown"
    gh_failed = sum(repos.values())
    site_unread = sum(1 for n in fresh if (signals[n].get("site") or {}).get("claim") == "unknown")
    site_net = os.environ.get("SITE_NET_OK") == "1"
    # Places are settled only by the full daily run (MCP_OFFICIAL=1), never by a short run after a push.
    settle = os.environ.get("MCP_OFFICIAL") == "1" and bool(repos) and gh_failed <= 0.05 * len(repos) and site_net
    print(
        f"claim reads in this run: GitHub repositories {len(repos)} ({gh_failed} failed); servers checked {len(fresh)}, "
        f"website claim files unreadable {site_unread}; reference websites reachable: {site_net}"
    )
    # verified in this run: the claim file read now, and for GitHub claims the repository and owner ids read now too
    verified_now = set()
    for n in fresh:
        state, ident = check(n, signals[n])
        g = signals[n].get("github") or {}
        if state == "ok" and (
            ident["kind"] != "github" or ((g.get("meta_at") or "") >= since and g.get("repo_missing") is False)
        ):
            verified_now.add(n)
    # every claim still waiting for a place must have been read in this run (the scanner reads them first)
    listed, read_now = set(names), set(fresh)
    unread = sorted(
        n
        for n, r in ledger.items()
        if r.get("active") and not r.get("early_awarded") and n in listed and n not in read_now
    )
    if unread:
        print(
            f"claims waiting for a place but not read in this run: {len(unread)} (e.g. {unread[0]}): places not settled"
        )
        settle = False
    # With CLAIM_PLACES=worker the places are given by the live claim service (claim_sync.py), never here;
    # "settled" then only says that this run's claim checks were complete.
    update(
        ledger,
        names,
        signals,
        now,
        eligible,
        active,
        psl,
        settle and os.environ.get("CLAIM_PLACES") != "worker",
        verified_now,
    )
    json.dump(ledger, open(ledger_path, "w"), indent=1, sort_keys=True)
    e = early_status(ledger)
    print(
        f"claims: {sum(1 for r in ledger.values() if r.get('active'))} active; early awarded {e['awarded_total']}/{e['limit']}, "
        f"shown {e['active_total']}; eligible servers in snapshot {len(eligible['names'])}; settled: {settle}"
    )


if __name__ == "__main__":
    main(*sys.argv[1:5])
