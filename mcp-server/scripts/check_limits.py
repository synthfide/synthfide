"""Live check that mcp.synthfide.com's per-address limits still answer 429.

Sends up to N cheap read requests one after another over one connection (no sleeps) and stops at the first 429 the
Worker itself gave (it carries x-synthfide-limit, or the Worker's "too many requests" message). Cloudflare's limits are approximate, so this only proves the
limits are wired and working, not that they are exact. Exit codes: 0 limited, 1 never limited, 2 inconclusive
(too slow to cross the limit, or the endpoint failed).
"""

import http.client
import json
import sys
import time
import urllib.parse

HOST = sys.argv[1] if len(sys.argv) > 1 else "mcp.synthfide.com"
N = 300
TIMEOUT_S = 180
MIN_RATE = 2.0  # requests a second; below this the 120-a-minute limit may never be crossed


def main() -> int:
    conn = http.client.HTTPSConnection(HOST, timeout=20)
    t0, codes, hit = time.time(), {}, None
    for i in range(N):
        if time.time() - t0 > TIMEOUT_S:
            break
        try:
            conn.request(
                "GET",
                "/search?" + urllib.parse.urlencode({"q": f"limitcheck{i}", "limit": 1}),
                headers={"user-agent": "synthfide-limit-check"},
            )
            r = conn.getresponse()
            body = r.read()
        except (OSError, http.client.HTTPException) as e:
            print(json.dumps({"result": "inconclusive", "error": str(e), "sent": i}))
            return 2
        codes[r.status] = codes.get(r.status, 0) + 1
        # The Worker's own 429 (not one from Cloudflare in front of it): named in x-synthfide-limit, or by its message.
        if r.status == 429 and (r.getheader("x-synthfide-limit") or b"too many requests" in body):
            hit = {
                "limit": r.getheader("x-synthfide-limit") or "unnamed",
                "after": i + 1,
                "retry_after": r.getheader("retry-after"),
                "cf_ray": r.getheader("cf-ray"),
            }
            break
        if r.status >= 500:
            print(json.dumps({"result": "inconclusive", "status": r.status, "sent": i + 1}))
            return 2
    secs = round(time.time() - t0, 1)
    sent = sum(codes.values())
    out = {"host": HOST, "sent": sent, "seconds": secs, "rate": round(sent / max(secs, 0.1), 2), "codes": codes}
    if hit:
        print(json.dumps({"result": "limited", **out, **hit}))
        return 0
    if out["rate"] < MIN_RATE:
        print(json.dumps({"result": "inconclusive", "reason": "too slow to cross the limit", **out}))
        return 2
    print(json.dumps({"result": "never_limited", **out}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
