"""www.synthfide.com: point the name at the synthfide-www Worker, which redirects to synthfide.com.

  python www.py connect    the route first, then the DNS record through Cloudflare (needs CLOUDFLARE_API_TOKEN)
  python www.py check      addresses on www answer with a redirect to the same address on synthfide.com

Only the www record's proxy switch is changed. Its target stays, so turning the switch off undoes the change.
"""

import sys
import time
import urllib.error
import urllib.request

import routes

NAME = "www.synthfide.com"
WORKER = "synthfide-www"
SAMPLES = ("/", "/zh/", "/mcp/browse/", "/mcp/?q=notion")


def connect():
    z = routes.zone_id()
    pattern = NAME + "/*"
    have = next((r for r in routes.routes(z) if r["pattern"] == pattern), None)
    if have is None:
        routes.call("POST", f"/zones/{z}/workers/routes", {"pattern": pattern, "script": WORKER})
    elif have.get("script") != WORKER:
        raise SystemExit(f"route {pattern} belongs to {have.get('script')}, left as it is")
    records = routes.call("GET", f"/zones/{z}/dns_records?name={NAME}")["result"]
    addresses = [r for r in records if r["type"] in ("A", "AAAA", "CNAME")]
    for r in addresses:
        if not r["proxied"]:
            routes.call("PATCH", f"/zones/{z}/dns_records/{r['id']}", {"proxied": True})
        print(f"{NAME}: {r['type']} {r['content']}, was proxied={r['proxied']}, now proxied")
    if not addresses:
        routes.dns(NAME)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def answer(url):
    request = urllib.request.Request(url, headers={"User-Agent": "synthfide-deploy-check"})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as r:
            return r.status, r.headers.get("Location")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location")
    except OSError as e:
        return 0, str(e)


def check(waits=(0, 15, 30, 60, 120, 180, 300)):  # DNS caches keep the old answer for a few minutes
    left = list(SAMPLES)
    for wait in waits:
        time.sleep(wait)
        got = {p: answer(f"https://{NAME}{p}") for p in left}
        left = [p for p in left if got[p] != (301, "https://synthfide.com" + p)]
        if not left:
            print(f"{len(SAMPLES)} addresses on {NAME} redirect to synthfide.com")
            return
    raise SystemExit("\n".join(f"{p}: {got[p]}" for p in left))


if __name__ == "__main__":
    {"connect": connect, "check": check}[sys.argv[1]]()
