"""Cloudflare side of the site deploy: routes, the preview DNS record and Workers that are no longer used.

  python routes.py live HOST [HOST ...] > live.json   routes per host and occupied Worker names
  python routes.py apply OUT/plan.json                 make the routes match the plan; remove unused site Workers
  python routes.py dns NAME                            proxied record for NAME (a name served only by Workers)

Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID. Only routes of Workers named synthfide-site-* on the
plan's hosts are changed; every other route (mcp.synthfide.com, anything set by hand) is left as it is.
"""

import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"
ZONE = "synthfide.com"
PREFIX = "synthfide-site-"


def call(method, path, body=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        raise SystemExit(f"Cloudflare API {method} {path}: HTTP {e.code} {detail}")


def zone_id():
    z = call("GET", f"/zones?name={ZONE}")["result"]
    if not z:
        raise SystemExit(f"the API token cannot see the zone {ZONE}")
    return z[0]["id"]


def routes(z):
    return call("GET", f"/zones/{z}/workers/routes")["result"]


def host(pattern):
    return pattern.split("/", 1)[0]


def live(hosts):
    z = zone_id()
    by_host = {h: {} for h in sorted(hosts)}
    for r in routes(z):
        pattern = r["pattern"]
        h = host(pattern)
        if h in by_host and (r.get("script") or "").startswith(PREFIX) and pattern.endswith("*"):
            by_host[h][pattern[len(h) + 1 : -1]] = r["script"]
    acct = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    scripts = call("GET", f"/accounts/{acct}/workers/scripts")["result"]
    return {"snapshots": list(by_host.values()), "occupied": [s["id"] for s in scripts]}


def apply(plan_path):
    plan = json.load(open(plan_path))
    z = zone_id()
    want = {r["pattern"]: r["worker"] for r in plan["routes"]}
    hosts = {host(p) for p in want}
    have = {r["pattern"]: r for r in routes(z)}
    made = moved = removed = 0
    for pat, w in sorted(want.items(), key=lambda x: -len(x[0])):  # most specific first
        r = have.get(pat)
        if r is None:
            call("POST", f"/zones/{z}/workers/routes", {"pattern": pat, "script": w})
            made += 1
        elif r.get("script") != w:
            if r.get("script") and not r["script"].startswith(PREFIX):
                raise SystemExit(f"route {pat} belongs to {r['script']}, which this deploy does not manage")
            call("PUT", f"/zones/{z}/workers/routes/{r['id']}", {"pattern": pat, "script": w})
            moved += 1
    for pat, r in have.items():
        if host(pat) in hosts and pat not in want and (r.get("script") or "").startswith(PREFIX):
            call("DELETE", f"/zones/{z}/workers/routes/{r['id']}")
            removed += 1
    acct = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    used = set(plan["workers"])
    gone = []
    for s in call("GET", f"/accounts/{acct}/workers/scripts")["result"]:
        if s["id"].startswith(PREFIX) and s["id"] not in used:
            still = [r for r in routes(z) if r.get("script") == s["id"]]
            if not still:
                call("DELETE", f"/accounts/{acct}/workers/scripts/{s['id']}?force=true")
                gone.append(s["id"])
    print(
        f"routes: {made} added, {moved} moved, {removed} removed; {len(want)} in place; Workers removed: {gone or 'none'}"
    )


def dns(name):
    """A proxied AAAA 100:: record: the usual placeholder for a name that only Workers answer."""
    z = zone_id()
    recs = call("GET", f"/zones/{z}/dns_records?name={name}")["result"]
    if recs:
        print(f"{name}: " + ", ".join(f"{r['type']} {r['content']} proxied={r['proxied']}" for r in recs))
        return
    call(
        "POST",
        f"/zones/{z}/dns_records",
        {
            "type": "AAAA",
            "name": name,
            "content": "100::",
            "proxied": True,
            "comment": "served by the synthfide-site-* Workers",
        },
    )
    print(f"{name}: AAAA 100:: proxied, added")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "live":
        json.dump(live(set(sys.argv[2:])), sys.stdout, indent=1)
    elif cmd == "apply":
        apply(sys.argv[2])
    elif cmd == "dns":
        dns(sys.argv[2])
