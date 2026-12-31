"""Daily sync with the live claim service (mcp.synthfide.com), which holds the one claim and Early Claim ledger.

  python claim_sync.py ledger/claims.json OUT.json [LAST.json]

1. Claim files this scan verified that the service does not hold yet are verified there (live, in scan order).
2. Every active claim the service holds is re-checked there by the method it was made with.
3. The service's ledger is written to OUT.json in the shape build.py reads (the same as claims.json).
Steps 1 and 2 run only on the full daily run (MCP_OFFICIAL=1). Without CLAIM_KEY, or when the service cannot be
read, OUT.json is the last copy read from the service (LAST.json), else the scan's own ledger without places.
每日与实时认领服务同步：服务端是唯一的认领与早期认领账本。
"""

import json
import os
import sys
import time
import urllib.request

import claims as C

API = os.environ.get("CLAIM_API", "https://mcp.synthfide.com")
PACE_S = 0.25


def call(key, body, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(
                API + "/claim/internal",
                data=json.dumps(body).encode(),
                method="POST",
                headers={
                    "authorization": "Bearer " + key,
                    "content-type": "application/json",
                    "user-agent": "synthfide-scan",
                },
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001 - any failure is retried, then reported
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"claim service: {err}")


def to_ledger(exp):
    """The service's claims and places, in the claims.json shape build.py and early_status read."""
    out = {}
    for c in exp["claims"]:
        out[c["name"]] = {
            "active": c["status"] == "active",
            "kind": c["kind"],
            "owner": c["owner_key"],
            "method": c["method"],
            "evidence": c.get("evidence") or "",
            "first_verified": c["first_verified"],
            "last_verified": c["last_verified"],
        }
    for p in exp["places"]:
        if p["name"] in out and out[p["name"]]["owner"] != p["owner_key"]:
            # the place belongs to an earlier owner of this server: counted, never shown on the new owner's claim
            out["#place-%d" % p["early_no"]] = {
                "active": False,
                "early_awarded": True,
                "early_owner": p["owner_key"],
                "early_no": p["early_no"],
            }
            continue
        r = out.setdefault(
            p["name"],
            {
                "active": False,
                "kind": "github",
                "owner": p["owner_key"],
                "evidence": "",
                "first_verified": p["awarded_at"],
                "last_verified": p["awarded_at"],
            },
        )
        r.update(
            {
                "early_awarded": True,
                "early_owner": p["owner_key"],
                "early_no": p["early_no"],
                "early_at": p["awarded_at"],
                "early": not p.get("lost_at") and r["active"],
                "owner_label": p.get("label") or "",
            }
        )
        if p.get("lost_at"):
            r["early_lost"] = True
    return out


def main(ledger_path, out_path, last_path=None):
    scan = json.load(open(ledger_path)) if os.path.exists(ledger_path) else {}
    key = os.environ.get("CLAIM_KEY", "")
    fallback = {n: {k: v for k, v in r.items() if not k.startswith("early")} for n, r in scan.items()}
    if last_path and os.path.exists(last_path):
        fallback = json.load(open(last_path))
    if not key:
        print("claim sync: no CLAIM_KEY; site built from the last copy")
        json.dump(fallback, open(out_path, "w"))
        return
    ok = False
    try:
        exp = call(key, {"action": "export"})
        if os.environ.get("MCP_OFFICIAL") == "1":
            live = {c["name"] for c in exp["claims"] if c["status"] == "active"}
            new = sorted((r["first_verified"], n) for n, r in scan.items() if C.shown(r) and n not in live)
            got = {}
            for _, n in new:
                v = call(key, {"action": "verify", "name": n})
                got[v.get("claim_status")] = got.get(v.get("claim_status"), 0) + 1
                time.sleep(PACE_S)
            seen = {}
            for n in sorted(live):
                v = call(key, {"action": "recheck", "name": n}).get("result")
                seen[v] = seen.get(v, 0) + 1
                time.sleep(PACE_S)
            print(f"claim sync: verified from scan {len(new)} {got}; re-checked {len(live)} {seen}")
            exp = call(key, {"action": "export"})
        out = to_ledger(exp)
        ok = True
        if last_path:
            json.dump(out, open(last_path, "w"), sort_keys=True, indent=0)
    except RuntimeError as e:
        print(f"claim sync: {e}; site built from the last copy")
        out = fallback
    json.dump(out, open(out_path, "w"))
    e = C.early_status(out)
    if ok:
        print("claim sync: ok")
    print(
        f"claim sync: {sum(1 for r in out.values() if r.get('active'))} active claims; early awarded {e['awarded_total']}/{e['limit']}"
    )


if __name__ == "__main__":
    main(*sys.argv[1:4])
