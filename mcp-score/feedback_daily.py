"""Daily feedback run: closes the loop on reports a program can settle, reads usage counts, writes the digest.

  python feedback_daily.py            # needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID
  python feedback_daily.py --print    # also prints the full digest (it holds report text: keep it out of public logs)
  python feedback_daily.py --set REF STATE "note in English" "中文说明"   # a person settles a report (fixed, declined, ...)

1. A "this check is wrong" report is answered once the evidence has been read again after the report: the page then
   tells the reporter what the check says now (changed or unchanged). A request to add a server is answered once the
   server can be looked up. Everything else waits for a person. Feedback never changes a score.
2. The endpoint accumulates usage counts in D1. Read yesterday and the same day a week earlier together.
3. The digest answers five questions: what people try to do, where it fails, how they work around it, what works and
   must stay, and whether the last changes reduced the failures. The public run summary shows counts only.
"""

import json, os, re, sys, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

import score as S

API = "https://api.cloudflare.com/client/v4/accounts/{acc}/storage/kv/namespaces"
SITE = "https://synthfide.com/mcp"
REMOTE = "https://mcp.synthfide.com"
TITLE = "synthfide-feedback"
LABEL = {c[0]: (c[3], c[4]) for c in S.CHECKS}
SAY = {
    "pass": ("met", "已满足"),
    "miss": ("not detected", "未检测到"),
    "na": ("not applicable", "不适用"),
    "unknown": ("not checked yet", "尚未完成检查"),
}


def said(st):
    if st and st.startswith("partial:"):
        return ("partly met", "部分满足")
    return SAY.get(st, (st or "unknown", st or "未知"))


class KV:
    """Feedback in KV, with shared daily limits and usage counts in OUTCOMES."""

    def __init__(self, token, account, opener=urllib.request.urlopen):
        self.h = {"authorization": f"Bearer {token}"}
        self.base = API.format(acc=account)
        self.open = opener
        ns = self._json("GET", self.base + "?per_page=100")["result"]
        found = [n["id"] for n in ns if n["title"] == TITLE]
        if not found:
            raise SystemExit(f"no {TITLE} KV namespace yet (it is created by the first deploy)")
        self.base += "/" + found[0]
        api = f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database"
        dbs = self._json("GET", api + "?name=synthfide-outcomes")["result"]
        db = next((d["uuid"] for d in dbs if d["name"] == "synthfide-outcomes"), None)
        if not db:
            raise SystemExit("Daily feedback paused until synthfide-outcomes is available.")
        self.query_url = f"{api}/{db}/query"

    def query(self, sql, params=()):
        data = json.dumps({"sql": sql, "params": list(params)}).encode()
        body = json.loads(self._req("POST", self.query_url, data, "application/json"))
        if not body.get("success") or not body["result"][0].get("success"):
            raise RuntimeError("D1 query unavailable")
        return body["result"][0]["results"]

    def reserve(self, kind, limit):
        rows = self.query(
            """INSERT INTO feedback_budget(day, kind, n) VALUES(date('now'), ?, 1)
            ON CONFLICT(day, kind) DO UPDATE SET n = n + 1 WHERE n < CAST(? AS INTEGER) RETURNING n""",
            (kind, str(limit)),
        )
        if not rows:
            raise RuntimeError("Daily feedback operation limit reached")

    def usage(self, day, week):
        rows = self.query("SELECT day, category, n FROM digest_counts WHERE day IN (?, ?)", (day, week))
        counts = {day: {}, week: {}}
        for row in rows:
            counts[row["day"]][row["category"]] = row["n"]
        return tuple({"counts": counts[d]} if counts[d] else None for d in (day, week))

    def expire_counts(self):
        # Only the limits of past days go. digest_counts are totals and stay for good. / 总数永久保留，只清过期的限额。
        self.query("DELETE FROM feedback_budget WHERE day < date('now', '-7 days')")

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
            self.reserve("pages", 35)  # up to 35,000 report reads including reruns and manual updates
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
        if key.startswith("digest:"):
            self.reserve("digest", 10)
        else:
            self.reserve("updates", 80)  # shared by automatic and manual replies
        q = f"?expiration={int(expiration)}" if expiration else (f"?expiration_ttl={int(ttl)}" if ttl else "")
        self._req(
            "PUT",
            f"{self.base}/values/{urllib.parse.quote(key, safe='')}{q}",
            value.encode("utf-8", "replace"),
            "text/plain",
        )  # a lone surrogate never stops the run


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
            return "rechecked", {
                "en": f"Re-checked on {day}: “{en}” is {said(cur)[0]}."
                + (f" Evidence read: {str(ev_en)[:160]}" if ev_en else ""),
                "zh": f"已于 {day} 复查：“{zh}”是“{said(cur)[1]}”。"
                + (f"读到的证据：{str(ev_zh)[:160]}" if ev_zh else ""),
            }
        if cur != was:
            return "rechecked", {
                "en": f"Re-checked on {day}: “{en}” is now {said(cur)[0]} (it was {said(was)[0]} when you reported it).",
                "zh": f"已于 {day} 复查：“{zh}”现在是“{said(cur)[1]}”（你报告时是“{said(was)[1]}”）。",
            }
        return "unchanged", {
            "en": f"Re-checked on {day}: “{en}” is still {said(cur)[0]}."
            + (f" Evidence read: {str(ev_en)[:160]}" if ev_en else "")
            + " If the source has changed since, the next daily scan will show it.",
            "zh": f"已于 {day} 复查：“{zh}”仍是“{said(cur)[1]}”。"
            + (f"读到的证据：{str(ev_zh)[:160]}" if ev_zh else "")
            + "如果来源之后有改动，下一次每日扫描会体现。",
        }
    if r.get("kind") == "add_request" and r.get("target"):
        c = lookup(r["target"])
        if c and c.get("status") in ("scored", "insufficient_evidence") and c.get("page"):
            return "now_listed", {
                "en": f"{c['name']} can now be looked up: {c['page']}",
                "zh": f"{c['name']} 现在可以查询了：{c['page']}",
            }
    return None


def rates(agg):
    """Calls, error rate and not-found rate of one day's counts."""
    calls = err = nf = 0
    for k, n in (agg or {}).get("counts", {}).items():
        parts = k.split("|")
        if len(parts) != 4:
            continue
        calls += n
        err += n if parts[2] == "error" else 0
        nf += n if parts[2] == "not_found" else 0
    return calls, (err / calls if calls else 0.0), (nf / calls if calls else 0.0)


USAGE_UNAVAILABLE = "usage counts unavailable / 暂时无法读取使用统计"
NO_USAGE = "No usage recorded for this day / 当天没有使用记录"


def digest(day, reports, agg, week_ago, *, usage_failed=False):
    """The day's digest, in five questions. Report text appears only here, never in the public summary."""
    missing = USAGE_UNAVAILABLE if usage_failed else NO_USAGE
    intents, outcomes = Counter(), Counter()
    for k, n in (agg or {}).get("counts", {}).items():
        p = k.split("|")
        if len(p) == 4:
            intents[p[1]] += n
            outcomes[(p[0], p[2])] += n
    new = [r for r in reports if r.get("day") == day]
    kinds = Counter(r["kind"] for r in new)
    weight = lambda r: r.get("count", 1)
    lines = [
        f"# Synthfide feedback digest {day}",
        "",
        f"Reports today: {sum(map(weight, new))} ({len(new)} distinct) · by kind: "
        + ", ".join(f"{k} {n}" for k, n in kinds.most_common()),
        "",
    ]
    lines += ["## 1. What are people trying to do?", ""]
    lines += [f"- {k}: {n}" for k, n in intents.most_common()] or [f"- {missing}"]
    lines += ["", "## 2. Where does it fail?", ""]
    lines += [f"- {t} → {o}: {n}" for (t, o), n in outcomes.most_common() if o in ("error", "not_found", "ambiguous")][
        :15
    ] or ["- no failed calls counted" if agg else f"- {missing}"]
    # servers and agents are listed separately, so a busy day for one never pushes the other out
    for is_agent in (False, True):
        rows = [
            r
            for r in new
            if r["kind"] == "wrong_data" and bool(r.get("agent")) == is_agent and (is_agent or not r.get("agent"))
        ]
        who = (lambda r: "agent " + str(r.get("agent"))) if is_agent else (lambda r: str(r.get("server")))
        wrong = Counter(f"{who(r)} · {r.get('check') or 'general'}" for r in rows)
        lines += [f"- reported wrong: {k} ({n})" for k, n in wrong.most_common(10)]
        lines += [f"- [wrong_data, {who(r)}, {r['source']}] {r['message'][:400]}" for r in rows if r.get("message")][
            :20
        ]
    for r in sorted(
        (r for r in new if r["kind"] in ("broken", "missing", "confusing", "other", "idea") and r.get("message")),
        key=weight,
        reverse=True,
    )[:20]:
        lines.append(
            f"- [{r['kind']}{'/' + r['impact'] if r.get('impact') else ''}, {r['source']}, ×{weight(r)}] {r['message'][:400]}"
        )
    lines += ["", "## 3. How do they work around it?", ""]
    lines += [f"- [{r['source']}] {r.get('message', '')[:400]}" for r in new if r.get("impact") == "workaround"] or [
        "- none reported"
    ]
    lines += ["", "## 4. What works and must stay?", ""]
    votes = Counter()
    for r in new:
        if r["kind"] == "vote":
            votes[(r.get("vote"), r.get("reason") or "")] += weight(r)
    lines += [f"- {v}{' · ' + why if why else ''}: {n}" for (v, why), n in votes.most_common()]
    lines += [f"- [helpful, {r['source']}] {r.get('message', '')[:400]}" for r in new if r["kind"] == "helpful"]
    lines += [
        f"- [vote {r.get('vote')}, {r['source']}] {r['message'][:400]}"
        for r in new
        if r["kind"] == "vote" and r.get("message")
    ]
    if lines[-1] == "":
        lines.append("- nothing yet")
    lines += ["", "## 5. Did the last changes reduce failures? (today vs. 7 days ago, per call)", ""]
    for date, counts in ((day, agg), ("7 days earlier", week_ago)):
        calls, err, nf = rates(counts)
        lines.append(
            f"- {date}: {calls} calls, error rate {err:.1%}, not-found rate {nf:.1%}"
            if counts
            else f"- {date}: {missing}"
        )
    lines.append("")
    return "\n".join(lines)


def warn(en, zh, exc):
    print(f"::warning::{en} / {zh} ({type(exc).__name__})", file=sys.stderr)


def public_summary(day, reports, settled, agg, *, usage_failed=False):
    """Counts only: safe for the public run log."""
    new = [r for r in reports if r.get("day") == day]
    calls, e, n = rates(agg)
    total = sum(r.get("count", 1) for r in new)
    if usage_failed:
        usage = USAGE_UNAVAILABLE
    elif not agg:
        usage = NO_USAGE
    else:
        usage = (
            f"Tool calls / 工具使用次数：{calls} · Failed / 失败占比：{e:.1%} · No results / 未找到结果占比：{n:.1%}"
        )
    return "\n".join(
        [
            f"### Feedback / 反馈 {day}",
            "",
            f"- Reports / 当天反馈：{total} ({len(new)} distinct / 去重后 {len(new)} 条)",
            f"- Automatic replies this run / 本次自动回复：{settled}",
            f"- {usage}",
            "",
        ]
    )


def run(kv, now=None, server_data=None, lookup=None, out=sys.stdout, show=False):
    now = now or datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    cache = {}
    server_data = server_data or (lambda name: cache.setdefault(name, fetch_json(f"{SITE}/api/{name}.json")))
    lookup = lookup or (lambda t: fetch_json(f"{REMOTE}/check?target={urllib.parse.quote(t)}"))
    reports, settled, writable = [], 0, True
    try:
        keys = kv.keys("fb:")
    except (RuntimeError, OSError) as exc:
        warn("Could not list feedback. Daily report skipped.", "无法获取反馈列表，已跳过日报。", exc)
        return 0, ""
    for k in keys:
        try:
            r = json.loads(kv.get(k["name"]) or "null")
        except OSError as exc:
            warn("Could not read all feedback. Daily report skipped.", "未能读完所有反馈，已跳过日报。", exc)
            return settled, ""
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
            warn("Could not answer a report automatically.", "有一条反馈无法自动回复。", e)
            res = None
        if res and writable:
            updated = dict(r, status=res[0], note=res[1], updated=now.isoformat().replace("+00:00", "Z"))
            try:
                kv.put(
                    k["name"],
                    json.dumps(updated, ensure_ascii=False),
                    expiration=k.get("expiration"),
                    ttl=None if k.get("expiration") else 30 * 86400,
                )
            except Exception as exc:
                writable = False
                warn(
                    "Replies paused. Pending feedback will be checked again.",
                    "已暂停回复，稍后会重新检查待处理的反馈。",
                    exc,
                )
            else:
                settled += 1
                r = updated
        reports.append(r)
    yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    week = (now - timedelta(days=8)).strftime("%Y-%m-%d")
    usage_failed = False
    try:
        agg, week_ago = kv.usage(yday, week)
    except Exception as exc:
        usage_failed = True
        warn("Could not read usage counts. Daily report left unchanged.", "无法读取使用统计，未更新日报。", exc)
        agg = week_ago = None
    text = digest(yday, reports, agg, week_ago, usage_failed=usage_failed)
    if not usage_failed:
        try:
            kv.put(f"digest:{yday}", text, ttl=30 * 86400)
        except Exception as exc:
            warn("Daily report could not be saved.", "日报保存失败。", exc)
    out.write(public_summary(yday, reports, settled, agg, usage_failed=usage_failed))
    if show:
        out.write("\n" + text)
        # Read from the original only. / 操作只从原反馈读取。
        for r in reports:
            steps = r.get("steps")
            if r.get("day") != yday or r["source"] != "web" or not isinstance(steps, list):
                continue
            rows = [
                f"{s[0]}s {s[1]} ×{s[2]}"
                for s in steps[:60]
                if isinstance(s, list)
                and len(s) == 3
                and type(s[0]) is int
                and 0 <= s[0] <= 60
                and isinstance(s[1], str)
                and re.fullmatch("[a-z]{2,20}", s[1])
                and type(s[2]) is int
                and 1 <= s[2] <= 999
            ]
            if rows:
                out.write(f"\nSteps / 最近操作 · {r.get('message', '')[:400]}\n" + " → ".join(rows) + "\n")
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
    kv.put(
        f"fb:{ref}",
        json.dumps(r, ensure_ascii=False),
        expiration=k.get("expiration"),
        ttl=None if k.get("expiration") else 30 * 86400,
    )
    return r


if __name__ == "__main__":
    tok, acc = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok or not acc:
        raise SystemExit("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    if "--set" in sys.argv:
        i = sys.argv.index("--set")
        ref, state, en, zh = (sys.argv[i + 1 : i + 5] + ["", "", "", ""])[:4]
        set_state(KV(tok, acc), ref, state, en, zh)
    else:
        kv = KV(tok, acc)
        run(kv, show="--print" in sys.argv)
        try:
            kv.expire_counts()
        except (RuntimeError, OSError) as exc:
            warn("Old counts will be cleared later.", "旧统计记录将稍后清理。", exc)
