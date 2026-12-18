"""The queue of submitted agent cards, kept by the live endpoint (mcp-server/src/spread.ts).

  python agent_queue.py fetch OUT/queue.json            the addresses to read in this scan (at most 2,000)
  python agent_queue.py done  OUT/agents.json OUT/queue.json   report what the scan found: done (a card was read),
                                                               failed (not a card) or retry (a card read before, not now)
Needs CLAIM_KEY (derived from the deploy token, as for the claim service). Without it, or when the service cannot be
reached, fetch writes an empty queue and done reports nothing: the scan goes on without submitted cards.
"""
import json, os, sys, time, urllib.request

API = os.environ.get("SYNTHFIDE_API", "https://mcp.synthfide.com").rstrip("/")


def call(key, body):
    req = urllib.request.Request(API + "/agents/internal", data=json.dumps(body).encode(), method="POST",
                                 headers={"authorization": "Bearer " + key, "content-type": "application/json",
                                          "user-agent": "synthfide-scan"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def results(signals, urls, since=""):
    """[{url, status}] for each queued address the scan tried: done when its card was read, failed when it was
    tried and gave no card. An address the scan did not reach (time budget), or whose only attempt is older than
    this queue (since, when it was fetched: a cached reading), is left out and stays queued."""
    out = []
    for u in urls:
        s = signals.get(u)
        if not isinstance(s, dict) or not s.get("attempted_at") or s["attempted_at"] < since:
            continue
        # a card read before and not this time (kept from the cache): tried again after a wait, then failed
        st = "retry" if s.get("card") and s.get("reachable") is False else "done" if s.get("card") else "failed"
        out.append({"url": u, "status": st})
    return out


def main(argv):
    key = os.environ.get("CLAIM_KEY", "")
    if argv[1] == "fetch":
        urls = []
        if key:
            try:
                urls = [u for u in call(key, {"action": "queue"}).get("urls") or [] if isinstance(u, str)][:2000]
            except Exception as e:
                print("queue unavailable:", type(e).__name__)
        json.dump({"urls": urls, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, open(argv[2], "w"))
        print("queued cards to read:", len(urls))
    elif argv[1] == "done":
        sig = json.load(open(argv[2]))
        q = json.load(open(argv[3])) if os.path.exists(argv[3]) else {}
        r = results(sig, q.get("urls") or [], q.get("fetched_at") or "")
        if key and r:
            try:
                print("queue updated:", call(key, {"action": "done", "results": r}).get("updated"))
            except Exception as e:
                print("queue not updated:", type(e).__name__)


if __name__ == "__main__":
    main(sys.argv)
