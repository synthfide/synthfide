import json, sys, collections, time
sys.path.insert(0, "mcp-score")
import claims as C
sig = json.load(open("mcp-score/data/signals.json"))
ts = sorted((s.get("checked_at") or "") for s in sig.values())
print("signals", len(sig), "newest", ts[-1], "oldest", ts[0])
by_day = collections.Counter(t[:13] for t in ts if t >= "2026-12-16")
print("checks per hour:", sorted(by_day.items())[-30:])
def why(s):
    g = s.get("github") or {}; site = s.get("site") or {}
    if g and not g.get("via") and g.get("claim") == "unknown": return "github-claim-unknown"
    if site.get("claim") == "unknown": return "domain-claim-unknown"
    return "other"
for hrs in (6, 24, 72):
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hrs*3600))
    win = {n: s for n, s in sig.items() if (s.get("checked_at") or "") >= since}
    st = collections.Counter(C.check(n, s)[0] for n, s in win.items())
    w = collections.Counter(why(s) for n, s in win.items() if C.check(n, s)[0] == "unknown")
    print(f"last {hrs}h: checked {len(win)} states {dict(st)} unknown-why {dict(w)}")
allw = collections.Counter(why(s) for n, s in sig.items() if C.check(n, s)[0] == "unknown")
print("all signals unknown-why", dict(allw), "of", len(sig))
for n in ("io.github.synthfide/synthfide-mcp", "com.botsafezone/botsafezone", "org.leanupjs.api/scavenger-security-labs"):
    s = sig.get(n) or {}
    print(n, s.get("checked_at"), C.check(n, s), (s.get("github") or {}).get("claim"), (s.get("site") or {}).get("claim"))
