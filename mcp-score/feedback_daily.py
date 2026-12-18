"""Daily feedback run: closes the loop on reports a program can settle, folds usage counts, writes the digest.

  python feedback_daily.py            # needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID
  python feedback_daily.py --print    # also prints the full digest (it holds report text: keep it out of public logs)
  python feedback_daily.py --set REF STATE "note in English" "中文说明"   # a person settles a report (fixed, declined, ...)

1. A "this check is wrong" report is answered once the evidence has been read again after the report: the page then
   tells the reporter what the check says now (changed or unchanged). A request to add a server is answered once the
   server can be looked up. Everything else waits for a person. Feedback never changes a score.
2. Usage counts written by the remote endpoint (sig:*) are folded into one record a day (agg:<day>).
3. The digest answers five questions: what people try to do, where it fails, how they work around it, what works and
   must stay, and whether the last changes reduced the failures. The public run summary shows counts only.
"""
import json, os, sys, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

import score as S
import usage_board as UB

API = "https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces"
SITE = "https://synthfide.com/mcp"
REMOTE = "https://mcp.synthfide.com"
TITLE = "synthfide-feedback"
LABEL = {c[0]: (c[3], c[4]) for c in S.CHECKS}
SAY = {"pass": ("met", "已满足"), "miss": ("not detected", "未检测到"), "na": ("not applicable", "不适用"), "unknown": ("not checked yet", "尚未完成检查")}


def said(st):
    if st and st.startswith("partial:"):
        return ("partly met", "部分满足")
    return SAY.get(st, (st or "unknown", st or "未知"))


class KV:
    """The few Workers KV calls this run needs, over the Cloudflare REST API."""

    def __init__(self, token, account, opener=urllib.request.urlopen):
        self.h = {"authorization": f"Bearer {token}"}
        self.base = API.format(acc=account)
        self.open = opener
        ns = self._json("GET", self.base + "?per_page=100")["result"]
        found = [n["id"] for n in ns if n["title"] == TITLE]
        if not found:
            raise SystemExit(f"no {TITLE} KV namespace yet (it is created by the first deploy)")
        self.base += "/" + found[0]

    def _req(self, method, url, data=None, ctype=None):
        h = dict(self.h)
        if ctype:
            h["content-type"] = ctype
        with self.open(urllib.request.Request(url, data=data, headers=h, method=method), timeout=30) as r:
            return r.read()

    def _json(self, method, url, data=None):
        return json.loads(self._req(method, url, data))

    def keys(self, prefix):
        out, cursor = [], ""
        while True:
            q = urllib.parse.urlencode({"prefix": prefix, "limit": 1000, **({"cursor": cursor} if cursor else {})})
            r = self._json("GET", f"{self.base}/keys?{q}")
            out += r["result"]
            cursor = (r.get("result_info") or {}).get("cursor") or ""
            if not cursor:
                return out

    def get(self, key):
        try:
            return self._req("GET", f"{self.base}/values/{urllib.parse.quote(key, safe='')}").decode()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def put(self, key, value, expiration=None, ttl=None):
        q = f"?expiration={int(expiration)}" if expiration else (f"?expiration_ttl={int(ttl)}" if ttl else "")
        self._req("PUT", f"{self.base}/values/{urllib.parse.quote(key, safe='')}{q}", value.encode("utf-8", "replace"), "text/plain")  # a lone surrogate never stops the run

    def delete(self, key):
        self._req("DELETE", f"{self.base}/values/{urllib.parse.quote(key, safe='')}")


def fetch_json(url, opener=urllib.request.urlopen):
    try:
        with opener(urllib.request.Request(url, headers={"user-agent": "synthfide-feedback-daily"}), timeout=30) as r:
            return json.loads(r.read())
    except Exception:
        return None


def settle(r, today, server_data, lookup):
    """The new state and note for a report a program can settle, or None while it waits for a person."""
    if r.get("status") != "received":
        return None
    if r.get("kind") == "wrong_data" and r.get("server") and r.get("check") in LABEL:
        d = server_data(r["server"])
        if not d or not d.get("checked_at") or d["checked_at"] <= r["created"]:
            return None  # the evidence has not been read again since the report
        cur, was = (d.get("status") or {}).get(r["check"]), r.get("check_status")
        en, zh = LABEL[r["check"]]
        day = d["checked_at"][:10]
        ev = (d.get("evidence") or {}).get(r["check"])
        ev_en = ev.get("en") if isinstance(ev, dict) else ev
        ev_zh = ev.get("zh") if isinstance(ev, dict) else ev
        if was is None:  # an agent's report does not carry what the check said then
            return "rechecked", {"en": f"Re-checked on {day}: “{en}” is {said(cur)[0]}." + (f" Evidence read: {str(ev_en)[:160]}" if ev_en else ""),
                                 "zh": f"已于 {day} 复查：“{zh}”是“{said(cur)[1]}”。" + (f"读到的证据：{str(ev_zh)[:160]}" if ev_zh else "")}
        if cur != was:
            return "rechecked", {"en": f"Re-checked on {day}: “{en}” is now {said(cur)[0]} (it was {said(was)[0]} when you reported it).",
                                 "zh": f"已于 {day} 复查：“{zh}”现在是“{said(cur)[1]}”（你报告时是“{said(was)[1]}”）。"}
        return "unchanged", {"en": f"Re-checked on {day}: “{en}” is still {said(cur)[0]}." + (f" Evidence read: {str(ev_en)[:160]}" if ev_en else "") + " If the source has changed since, the next daily scan will show it.",
                             "zh": f"已于 {day} 复查：“{zh}”仍是“{said(cur)[1]}”。" + (f"读到的证据：{str(ev_zh)[:160]}" if ev_zh else "") + "如果来源之后有改动，下一次每日扫描会体现。"}
    if r.get("kind") == "add_request" and r.get("target"):
        c = lookup(r["target"])
        if c and c.get("status") in ("scored", "insufficient_evidence") and c.get("page"):
            return "now_listed", {"en": f"{c['name']} can now be looked up: {c['page']}", "zh": f"{c['name']} 现在可以查询了：{c['page']}"}
    return None


def fold(sig_values):
    """Sums the endpoint's usage batches: {counts: {tool|intent|outcome|band: n}}."""
    counts = Counter()
    for v in sig_values:
        try:
            b = json.loads(v)
        except (TypeError, ValueError):
            continue
        counts.update({k: int(n) for k, n in (b.get("counts") or {}).items() if isinstance(n, (int, float))})
    return {"counts": dict(counts)}


def rates(agg):
    """Calls, error rate and not-found rate of one day's counts."""
    calls = err = nf = 0
    for k, n in (agg or {}).get("counts", {}).items():
        parts = k.split("|")
        if len(parts) not in (4, 5):
            continue
        calls += n
        err += n if parts[2] == "error" else 0
        nf += n if parts[2] == "not_found" else 0
    return calls, (err / calls if calls else 0.0), (nf / calls if calls else 0.0)


def digest(day, reports, agg, week_ago):
    """The day's digest, in five questions. Report text appears only here, never in the public summary."""
    intents, outcomes = Counter(), Counter()
    for k, n in (agg or {}).get("counts", {}).items():
        p = k.split("|")
        if len(p) in (4, 5):
            intents[p[1]] += n
            outcomes[(p[0], p[2])] += n
    new = [r for r in reports if r.get("day") == day]
    kinds = Counter(r["kind"] for r in new)
    weight = lambda r: r.get("count", 1)
    lines = [f"# Synthfide feedback digest {day}", "",
             f"Reports today: {sum(map(weight, new))} ({len(new)} distinct) · by kind: " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()), ""]
    lines += ["## 1. What are people trying to do?", ""]
    lines += [f"- {k}: {n}" for k, n in intents.most_common()] or ["- no tool calls counted"]
    lines += ["", "## 2. Where does it fail?", ""]
    lines += [f"- {t} → {o}: {n}" for (t, o), n in outcomes.most_common() if o in ("error", "not_found", "ambiguous")][:15] or ["- no failed calls"]
    # servers and agents are listed separately, so a busy day for one never pushes the other out
    for is_agent in (False, True):
        rows = [r for r in new if r["kind"] == "wrong_data" and bool(r.get("agent")) == is_agent and (is_agent or not r.get("agent"))]
        who = (lambda r: "agent " + str(r.get("agent"))) if is_agent else (lambda r: str(r.get("server")))
        wrong = Counter(f"{who(r)} · {r.get('check') or 'general'}" for r in rows)
        lines += [f"- reported wrong: {k} ({n})" for k, n in wrong.most_common(10)]
        lines += [f"- [wrong_data, {who(r)}, {r['source']}] {r['message'][:400]}" for r in rows if r.get("message")][:20]
    for r in sorted((r for r in new if r["kind"] in ("broken", "missing", "confusing", "other", "idea") and r.get("message")), key=weight, reverse=True)[:20]:
        lines.append(f"- [{r['kind']}{'/' + r['impact'] if r.get('impact') else ''}, {r['source']}, ×{weight(r)}] {r['message'][:400]}")
    lines += ["", "## 3. How do they work around it?", ""]
    lines += [f"- [{r['source']}] {r.get('message', '')[:400]}" for r in new if r.get("impact") == "workaround"] or ["- none reported"]
    lines += ["", "## 4. What works and must stay?", ""]
    votes = Counter()
    for r in new:
        if r["kind"] == "vote":
            votes[(r.get("vote"), r.get("reason") or "")] += weight(r)
    lines += [f"- {v}{' · ' + why if why else ''}: {n}" for (v, why), n in votes.most_common()]
    lines += [f"- [helpful, {r['source']}] {r.get('message', '')[:400]}" for r in new if r["kind"] == "helpful"]
    lines += [f"- [vote {r.get('vote')}, {r['source']}] {r['message'][:400]}" for r in new if r["kind"] == "vote" and r.get("message")]
    if lines[-1] == "":
        lines.append("- nothing yet")
    c0, e0, n0 = rates(agg)
    c1, e1, n1 = rates(week_ago)
    lines += ["", "## 5. Did the last changes reduce failures? (today vs. 7 days ago, per call)", "",
              f"- calls: {c0} vs {c1}", f"- error rate: {e0:.1%} vs {e1:.1%}", f"- not-found rate: {n0:.1%} vs {n1:.1%}", ""]
    return "\n".join(lines)


def public_summary(day, reports, settled, agg):
    """Counts only: safe for the public run log."""
    new = [r for r in reports if r.get("day") == day]
    calls, e, n = rates(agg)
    return "\n".join([f"### Feedback {day}", "", f"- reports today: {sum(r.get('count', 1) for r in new)} ({len(new)} distinct)",
                      f"- answered automatically this run: {settled}", f"- tool calls counted: {calls} · error rate {e:.1%} · not-found rate {n:.1%}", ""])


def run(kv, now=None, server_data=None, lookup=None, out=sys.stdout, show=False, board=None):
    now = now or datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    cache = {}
    server_data = server_data or (lambda name: cache.setdefault(name, fetch_json(f"{SITE}/api/{name}.json")))
    lookup = lookup or (lambda t: fetch_json(f"{REMOTE}/check?target={urllib.parse.quote(t)}"))
    reports, settled = [], 0
    for k in kv.keys("fb:"):
        try:
            r = json.loads(kv.get(k["name"]) or "null")
        except ValueError:
            continue
        if not isinstance(r, dict) or not isinstance(r.get("kind"), str):
            continue
        # a malformed field never stops the digest: count is a positive whole number, text fields are text
        r["count"] = r["count"] if isinstance(r.get("count"), int) and r["count"] > 0 else 1
        for f in ("message", "source", "day", "server", "agent", "check", "vote", "reason", "impact"):
            if f in r and not isinstance(r[f], str):
                r.pop(f)
        r.setdefault("source", "?")
        try:
            res = settle(r, today, server_data, lookup)
        except Exception as e:  # one report never stops the others
            print(f"::warning::could not settle {k['name']}: {type(e).__name__}", file=sys.stderr)
            res = None
        if res:
            r["status"], r["note"] = res
            r["updated"] = now.isoformat().replace("+00:00", "Z")
            kv.put(k["name"], json.dumps(r, ensure_ascii=False), expiration=k.get("expiration"), ttl=None if k.get("expiration") else 30 * 86400)
            settled += 1
        reports.append(r)
    # fold the usage batches of finished days
    by_day = {}
    for k in kv.keys("sig:"):
        day = k["name"].split(":")[1]
        if day < today:
            by_day.setdefault(day, []).append(k["name"])
    # a finished day is folded once; a run stopped half-way leaves agg written and only deletes what is left next time
    for day, names in sorted(by_day.items()):
        if kv.get(f"agg:{day}") is None:
            vals = [kv.get(n) for n in names]
            agg = fold(vals)
            # returning networks: today's keyed hashes against those of the 7 days before (kept 8 days, then gone)
            seen = UB.fold_seen(vals)
            d0 = datetime.strptime(day, "%Y-%m-%d")
            before = []
            for i in range(1, UB.RETURN_DAYS + 1):
                try:
                    before.append(set(json.loads(kv.get(f"seen:{(d0 - timedelta(days=i)).strftime('%Y-%m-%d')}") or "[]")))
                except ValueError:
                    pass
            agg["networks"], agg["returning"] = len(seen), UB.returning(seen, before)
            if seen:
                kv.put(f"seen:{day}", json.dumps(sorted(seen)), ttl=UB.SEEN_TTL)
            kv.put(f"agg:{day}", json.dumps(agg), ttl=400 * 86400)
        for n in names:
            kv.delete(n)
    yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    week = (now - timedelta(days=8)).strftime("%Y-%m-%d")
    agg = json.loads(kv.get(f"agg:{yday}") or "{}")
    week_ago = json.loads(kv.get(f"agg:{week}") or "{}")
    # the private usage page (mcp.synthfide.com/stats/<key>): never part of the public summary
    kv.put("dash", json.dumps(UB.build(kv, now, board() if board else None), ensure_ascii=False))
    text = digest(yday, reports, agg, week_ago)
    kv.put(f"digest:{yday}", text, ttl=30 * 86400)  # holds report text, so it lasts no longer than the reports
    out.write(public_summary(yday, reports, settled, agg))
    if show:
        out.write("\n" + text)
    return settled, text


STATES = ("received", "rechecked", "unchanged", "now_listed", "fixed", "declined")


def set_state(kv, ref, state, en, zh, now=None):
    """A person settles a report: the reporter sees the note where they reported it, and at the status link."""
    if state not in STATES or not en.strip() or not zh.strip():
        raise SystemExit(f"state must be one of {', '.join(STATES)}, with an English and a Chinese note")
    k = next((k for k in kv.keys(f"fb:{ref}") if k["name"] == f"fb:{ref}"), None)
    raw = kv.get(f"fb:{ref}") if k else None
    if not raw:
        raise SystemExit(f"no report {ref}")
    r = json.loads(raw)
    r["status"], r["note"] = state, {"en": en.strip(), "zh": zh.strip()}
    r["updated"] = (now or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z")
    kv.put(f"fb:{ref}", json.dumps(r, ensure_ascii=False), expiration=k.get("expiration"), ttl=None if k.get("expiration") else 30 * 86400)
    return r


if __name__ == "__main__":
    tok, acc = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok or not acc:
        raise SystemExit("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    if "--set" in sys.argv:
        i = sys.argv.index("--set")
        ref, state, en, zh = (sys.argv[i + 1:i + 5] + ["", "", "", ""])[:4]
        set_state(KV(tok, acc), ref, state, en, zh)
    else:
        def board():
            try:
                import outcomes as O
                db = O.D1(tok, acc)
            except (Exception, SystemExit):
                db = None
            return UB.extras(db)
        run(KV(tok, acc), show="--print" in sys.argv, board=board)
