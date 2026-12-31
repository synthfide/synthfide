"""Daily usage-report summary: D1 reports -> public 30-day summaries -> signed ledger (mcp-data: outcomes/history).

  python outcomes.py LEDGER_DIR    # the day's summary into the ledger (needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID)
  python outcomes.py prune         # after the ledger is pushed: delete what has left the 30-day window
  python outcomes.py private       # safety reports by subject, for a person (never run in a public log)
  python outcomes.py verify LEDGER_DIR

Agents report with a ticket from a check (mcp-server/src/outcome.ts). Each day, for the last complete UTC day:
1. Read the reports of the 30-day window from D1 (one row per ticket; source is a keyed hash of network and subject).
2. Summarize every subject by the rules below. Only a summary that meets every rule is published, in the ledger and
   on the site (usage_30d); below the bar nothing about the subject is written, so no small sample can be read back
   from the ledger's history either.
3. Append the day to the ledger with the same hash chain as mcp-score/history.py (signed by the workflow).
4. Once the ledger is pushed, delete reports older than the window (prune). Only published summaries and the number of reports a day are kept after that.

Reports never change a score, a tier or a check_agent status: nothing in score.py, agents/agent_score.py or
mcp-server/src/agents.ts reads them.
"""

import json, os, sys, urllib.request
from collections import Counter, defaultdict
from datetime import date as D, datetime, timedelta, timezone

import history as H

RULES = "outcomes-2"
OUTCOMES = ("worked", "partly", "failed")
STAGES = ("install", "connect", "auth", "call", "result")
PROBLEMS = (
    "install_error",
    "auth_error",
    "timeout",
    "error_response",
    "wrong_result",
    "missing_feature",
    "unexpected_action",
    "unavailable",
    "other",
)
WINDOW = 30  # days
MIN_SOURCES = 10  # independent networks before anything is published (then only how many, and which problems)
MIN_DAYS = 3  # ... on at least this many different days
RATE_SOURCES = 30  # before the majority outcome is published
K = 5  # every published count stands for at least K reports: a problem is named from K sources, and
# shares appear only when both "worked" and "did not work" have K or more, so no published
# summary can be read back to fewer than K reports
STEP = 5  # source counts are rounded down to a multiple of 5
SHARE_STEP = 10  # shares in steps of 10%, "worked" and "did not work" adding up to 100
SPIKE_MIN, SPIKE_X = 10, 5  # a day with >= max(SPIKE_MIN, SPIKE_X x the subject's mean day before it) is held
ASN_SHARE = 0.5  # one network operator with half of the sources or more: the subject is held for review
PRIVATE = ("unexpected_action",)  # safety reports: read by a person, never counted in public


def summarize(rows, day, judged=None):
    """Public summaries for the window ending on `day` (YYYY-MM-DD), by subject. rows: dicts with subject, source,
    asn, outcome, stage, problem, created. judged: {(subject, day): held} from earlier runs; a judged day keeps its
    decision as the window moves. Returns ({subject: summary}, {subject: why not published}, {(subject, day): held}
    for the days judged now)."""
    judged = judged or {}
    end = D.fromisoformat(day)
    start = end - timedelta(days=WINDOW - 1)
    by_subject = defaultdict(list)
    for r in rows:
        d = str(r.get("created", ""))[:10]
        if not (start.isoformat() <= d <= day) or r.get("outcome") not in OUTCOMES:
            continue
        if r.get("problem") in PRIVATE:
            continue  # the whole report stays out of public counts
        by_subject[r["subject"]].append(r)
    out, why, new = {}, {}, {}
    for subject, rs in sorted(by_subject.items()):
        rs.sort(key=lambda r: (r["created"], r["source"]))
        first = {}
        for r in rs:  # one source, one report: the first one in the window
            first.setdefault(r["source"], r)
        kept = list(first.values())
        per_day = Counter(r["created"][:10] for r in kept)
        # Counted on the first report of each source (as published). A day not judged yet is a burst when it is far
        # above the subject's mean day before it (days without reports count as 0, from its first day in the window). Each day is judged once and keeps that decision.
        days_sorted, out_days = sorted(per_day), set()
        for d in days_sorted:
            if (subject, d) in judged:
                held = bool(judged[subject, d])
            else:
                gap = (D.fromisoformat(d) - D.fromisoformat(days_sorted[0])).days
                mean = sum(per_day[x] for x in days_sorted if x < d) / gap if gap else 0
                held = per_day[d] >= max(SPIKE_MIN, SPIKE_X * mean)
                new[subject, d] = held
            if held:
                out_days.add(d)
        kept = [r for r in kept if r["created"][:10] not in out_days]
        days = {r["created"][:10] for r in kept}
        if len(kept) < MIN_SOURCES or len(days) < MIN_DAYS:
            why[subject] = "held" if out_days else "not_enough_reports"
            continue
        ops = Counter(
            r["asn"] if r.get("asn") is not None else "src:" + r["source"] for r in kept
        )  # unknown operator: its own
        if ops.most_common(1)[0][1] >= ASN_SHARE * len(kept):
            why[subject] = "review"
            continue
        worked = sum(1 for r in kept if r["outcome"] == "worked")
        problems = Counter(r["problem"] for r in kept if r.get("problem"))
        s = {
            "window": [start.isoformat(), day],
            "sources_at_least": len(kept) // STEP * STEP,
            "evidence": "L1",
            "rules": RULES,
            "problems": sorted(k for k, v in problems.items() if v >= K),
        }
        if len(kept) >= RATE_SOURCES:
            s["mostly"] = "worked" if worked * 2 > len(kept) else "did_not_work" if worked * 2 < len(kept) else "even"
            if min(worked, len(kept) - worked) >= K:
                w = min(100 - SHARE_STEP, max(SHARE_STEP, round(worked / len(kept) * 100 / SHARE_STEP) * SHARE_STEP))
                s["shares"] = {"worked": w / 100, "did_not_work": (100 - w) / 100}
        out[subject] = s
    return out, why, new


def events(prev, cur, day):
    """Neutral facts: a subject's reports were first published, or are no longer published."""
    ev = [{"date": day, "subject": k, "event": "published"} for k in sorted(set(cur) - set(prev))]
    return ev + [{"date": day, "subject": k, "event": "not_published"} for k in sorted(set(prev) - set(cur))]


def update(hdir, rows, day, judged=None):
    """Appends `day` to the ledger (skipped when it is already there). Returns (manifest line or skip note, why, newly judged days)."""
    os.makedirs(os.path.join(hdir, "snapshots"), exist_ok=True)
    last = H.prepare(hdir)
    H.require_baseline(hdir, last, day)
    cur, why, new = summarize(rows, day, judged)
    if last and last["date"] >= day:
        return {"date": day, "skipped": True}, why, new
    prev = H._read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    return H.commit(hdir, day, RULES, cur, events(prev, cur, day), last), why, new


def latest(hdir):
    """The newest published summaries, {subject: summary}, for the site build ({} without a ledger)."""
    if not hdir or not os.path.exists(os.path.join(hdir, "manifest.jsonl")):
        return {}
    bad = H.verify(hdir)
    if bad:  # nothing is published from a ledger that does not verify; the rest of the site still is
        print("::warning::usage-report ledger does not verify, no usage shown: " + "; ".join(bad[:3]), file=sys.stderr)
        return {}
    doc = H._read_gz(os.path.join(hdir, "latest.json.gz")) or {}
    if any(not isinstance(v, dict) or v.get("rules") != RULES for v in doc.values()):
        print(f"::warning::usage-report ledger is not under rules {RULES}, no usage shown", file=sys.stderr)
        return {}  # summaries made under other rules are never shown with this page's wording
    return doc


def card_html(u, T, escape):
    """The "usage reports" card on a server page or agent profile (both languages, as every page)."""
    note = T(
        f"Reports from agents that checked first, one per network; numbers are rounded and every one stands for at least {K} reports. Not a reliability guarantee, and never part of the score.",
        f"来自先查询再使用的智能体，每个网络只算一份；数字经过取整，每个数字至少代表 {K} 份回报。不是可靠性保证，也永远不计入分数。",
    )
    title = T("Usage reports (30 days)", "使用回报（近 30 天）")
    if not u:
        body = T(
            f"Not enough reports yet. Shown once {MIN_SOURCES} independent networks have reported on {MIN_DAYS} different days.",
            f"暂无足够样本。收到来自 {MIN_SOURCES} 个独立网络、跨 {MIN_DAYS} 天的回报后展示。",
        )
        return f'<div class="card"><h3>{title}</h3><p class="muted">{body}</p></div>'
    rows = f"{T('Independent networks', '独立网络')}: <b>{int(u['sources_at_least'])}+</b>"
    sh, most = u.get("shares"), u.get("mostly")
    if sh:
        rows += (
            f"<br>{T('Worked', '可用')}: <b>{round(sh['worked'] * 100)}%</b> · "
            f"{T('Did not work, or only in part', '不可用或部分可用')}: <b>{round(sh['did_not_work'] * 100)}%</b>"
        )
    elif most:
        rows += "<br>" + {
            "worked": T("Most reports: worked", "多数回报：可用"),
            "did_not_work": T("Most reports: did not work, or only in part", "多数回报：不可用或部分可用"),
            "even": T("Reports are about even", "可用与不可用大致各半"),
        }.get(most, "")
    else:
        rows += "<br>" + T(f"Results are shown from {RATE_SOURCES} networks.", f"满 {RATE_SOURCES} 个网络后展示结果。")
    if u.get("problems"):
        rows += "<br>" + T("Reported problems", "回报的问题") + ": " + escape(", ".join(u["problems"]))
    return (
        f'<div class="card"><h3>{title}</h3><p>{rows}</p>'
        f'<p class="muted"><small>{escape(u["window"][0])} – {escape(u["window"][1])} · {note}</small></p></div>'
    )


class D1:
    """The D1 calls this run needs, over the Cloudflare REST API."""

    NAME = "synthfide-outcomes"

    def __init__(self, token, account, opener=urllib.request.urlopen):
        self.h = {"authorization": f"Bearer {token}", "content-type": "application/json"}
        self.open = opener
        base = f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database"
        r = self._call("GET", f"{base}?name={self.NAME}")
        found = [d["uuid"] for d in r["result"] if d.get("name") == self.NAME]
        if not found:
            raise SystemExit(f"no {self.NAME} D1 database yet (it is created by the Worker deploy)")
        self.url = f"{base}/{found[0]}/query"

    def _call(self, method, url, body=None):
        req = urllib.request.Request(
            url, data=json.dumps(body).encode() if body is not None else None, headers=self.h, method=method
        )
        with self.open(req, timeout=60) as r:
            out = json.loads(r.read())
        if not out.get("success"):
            raise RuntimeError("D1 call failed")
        return out

    def query(self, sql, *params):
        res = self._call("POST", self.url, {"sql": sql, "params": list(params)})["result"]
        if not res or not res[0].get("success") or not isinstance(res[0].get("results"), list):
            raise RuntimeError("D1 statement failed")  # never read as "no reports"
        return res[0]["results"]


PAGE = 5000


def read(db, start, stop):
    """Every report with start <= created < stop, a page at a time (keyset on created, ticket_id)."""
    out, after = [], ("", "")
    while True:
        page = db.query(
            "SELECT ticket_id, subject, source, asn, outcome, stage, problem, created FROM outcomes "
            "WHERE created >= ?1 AND created < ?2 AND (created > ?3 OR (created = ?3 AND ticket_id > ?4)) "
            f"ORDER BY created, ticket_id LIMIT {PAGE}",
            start,
            stop,
            *after,
        )
        out += page
        if len(page) < PAGE:
            return out
        after = (page[-1]["created"], page[-1]["ticket_id"])


def read_judged(db, start):
    """{(subject, day): held} for every judged day since start, a page at a time (keyset on day, subject)."""
    out, after = {}, ("", "")
    while True:
        page = db.query(
            "SELECT subject, day, held FROM judged WHERE day >= ?1 AND (day > ?2 OR (day = ?2 AND subject > ?3)) "
            f"ORDER BY day, subject LIMIT {PAGE}",
            start,
            *after,
        )
        out.update(((r["subject"], r["day"]), r["held"]) for r in page)
        if len(page) < PAGE:
            return out
        after = (page[-1]["day"], page[-1]["subject"])


def window(now):
    day = (now - timedelta(days=1)).strftime("%Y-%m-%d")  # the last complete UTC day
    return (
        day,
        (D.fromisoformat(day) - timedelta(days=WINDOW - 1)).isoformat(),
        (D.fromisoformat(day) + timedelta(days=1)).isoformat(),
    )


def run(db, hdir, now=None, out=sys.stdout, pending=()):
    """Replay each complete UTC day with its own rolling window before allowing pruning."""
    now = now or datetime.now(timezone.utc)
    target = window(now)[0]
    last = H.prepare(hdir)
    H.require_baseline(hdir, last, target)
    if any(not H._is_date(day) or day > target for day in pending):
        raise SystemExit("usage dates still pending / 待补日期超出范围")
    first = D.fromisoformat(last["date"]) + timedelta(days=1) if last else D.fromisoformat(min(pending, default=target))
    cursor = first + timedelta(days=1)
    while cursor < now.date():
        write_day(db, hdir, cursor, out)
        cursor += timedelta(days=1)
    return write_day(db, hdir, now, out)


def write_day(db, hdir, now, out):
    day, start, stop = window(now)
    rows = read(db, start, stop)
    judged = read_judged(db, start)
    line, why, new = update(hdir, rows, day, judged)
    items = sorted(new.items())
    for i in range(0, len(items), 30):  # 30 rows (90 values) a statement: within D1's 100 bound parameters
        chunk = items[i : i + 30]
        db.query(
            "INSERT OR IGNORE INTO judged (subject, day, held) VALUES "
            + ", ".join(f"(?{3 * j + 1}, ?{3 * j + 2}, ?{3 * j + 3})" for j in range(len(chunk))),
            *[v for (sub, d), h in chunk for v in (sub, d, int(h))],
        )
    # The public run log says only whether the day was written: no counts, no subjects (the ledger is the record).
    out.write(
        "\n".join(
            [
                f"### Usage reports {day}",
                "",
                "- " + ("already in the ledger" if line.get("skipped") else "written to the ledger"),
                "",
            ]
        )
    )
    return line


def prune(db, now=None):
    """Deletes what has left the window: reports and held days. How many came each day stays (budget). Run after the ledger is pushed."""
    _, start, _ = window(now or datetime.now(timezone.utc))
    for t, col in (("outcomes", "created"), ("judged", "day"), ("decisions", "created")):
        db.query(f"DELETE FROM {t} WHERE {col} < ?1", start)


# The same summary the endpoint's hourly run keeps (mcp-server/src/usage.ts ROLLUP): a day's networks and how many came
# back in the 7 days after, for each day old enough that has none yet.
_NEXT7 = ", ".join(f"date(d.day, '+{i} days')" for i in range(1, 8))
USAGE_ROLLUP = f"""INSERT OR IGNORE INTO usage_days (day, networks, back, at)
      SELECT d.day, count(*), sum(EXISTS (SELECT 1 FROM usage_nets l WHERE l.day IN ({_NEXT7}) AND l.kid = d.kid AND l.hash = d.hash)), ?2
      FROM usage_nets d WHERE d.day <= ?1 AND d.day NOT IN (SELECT day FROM usage_days) GROUP BY d.day"""


# Same statement as mcp-server/src/usage.ts CHAN_ROLLUP (a test keeps them equal).
_KEEP = "NOT EXISTS (SELECT 1 FROM chan_weeks WHERE week = ?1) AND EXISTS (SELECT 1 FROM chan_start WHERE day < ?1)"
CHAN_ROLLUP = f"""INSERT INTO chan_weeks (week, via, m, networks)
      SELECT ?1, via, m, count(DISTINCT kid || ' ' || hash) FROM chan_nets WHERE day >= ?1 AND day < ?2 AND {_KEEP} GROUP BY via, m
      UNION ALL SELECT ?1, '*', '*', (SELECT count(DISTINCT kid || ' ' || hash) FROM chan_nets WHERE day >= ?1 AND day < ?2) WHERE {_KEEP}"""


CHAN_DAYS = "SELECT DISTINCT day FROM chan_nets WHERE day < ?1"


def week_of(d):
    """The Monday that starts the week of a date."""
    return d - timedelta(days=d.weekday())


EVENT_PRUNE = "DELETE FROM usage_events WHERE ts < ?1"


def usage_prune(db, now=None):
    """Clear call records after 30 days and back up the hourly network cleanup.
    The returned count covers overdue network records only."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    event_error = None
    try:
        db.query(EVENT_PRUNE, int(now.timestamp()) - WINDOW * 86400)
    except Exception as exc:
        event_error = exc
    try:
        db.query("DELETE FROM usage_denied WHERE ts < ?1", int(now.timestamp()) - WINDOW * 86400)
    except Exception as exc:
        event_error = exc
    today = now.date()
    try:
        db.query(USAGE_ROLLUP, (today - timedelta(days=8)).isoformat(), now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        kept = True
    except Exception:
        kept = False
    cut = (today - timedelta(days=9)).isoformat()
    cleared = len(db.query("DELETE FROM usage_nets WHERE day < ?1 RETURNING day", cut) or [])
    # channel records (chan_nets): every finished week that still has records, and last week while all its days would
    # still be there; then the clean-up. The endpoint clears a week only in the step that keeps it, so its records are whole.
    monday = week_of(today)
    try:
        weeks = {week_of(D.fromisoformat(r["day"])) for r in db.query(CHAN_DAYS, monday.isoformat()) or []}
        if monday - timedelta(days=7) >= today - timedelta(days=8):
            weeks.add(monday - timedelta(days=7))
        for week in sorted(weeks):
            db.query(CHAN_ROLLUP, week.isoformat(), (week + timedelta(days=7)).isoformat())
    except Exception:
        pass  # ignore: cleared all the same; the database notes the days (chan_nets_lost), so the page says that their week may be low
    cleared += len(db.query("DELETE FROM chan_nets WHERE day < ?1 RETURNING day", cut) or [])
    if event_error is not None:
        raise RuntimeError("Usage event cleanup failed") from event_error
    return cleared, kept


if __name__ == "__main__":
    a = sys.argv[1:]
    scan = datetime.fromisoformat(a[1]).replace(tzinfo=timezone.utc) if len(a) >= 2 and a[0] != "verify" else None
    if a and a[0] == "verify":
        probs = H.verify(a[1])
        print("\n".join(probs) or "ok")
        sys.exit(1 if probs else 0)
    tok, acc = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not tok or not acc:
        raise SystemExit("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are required")
    if a and a[0] == "private":  # safety reports, for a person to read on their own machine (never in a public log)
        for r in D1(tok, acc).query(
            "SELECT subject, count(*) AS n FROM outcomes WHERE problem IN ('unexpected_action') GROUP BY subject ORDER BY n DESC"
        ):
            print(r["n"], r["subject"])
    elif a and a[0] == "prune":
        prune(D1(tok, acc), scan)
    elif a and a[0] == "usage-prune":
        n, kept = usage_prune(D1(tok, acc))
        if not kept:
            print("::warning::the usage page's daily summary could not be kept before the clean-up", file=sys.stderr)
        print(
            f"::warning::{n} network records were older than 9 days and were cleared now: the hourly clean-up is late"
            if n
            else "network records: none older than 9 days"
        )
    else:
        pending = json.loads(H._read(a[2]) or b"{}") if len(a) > 2 else {}
        run(D1(tok, acc), a[0], scan, pending=pending)
