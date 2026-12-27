"""Today's request count for the Workers whose code runs on a request, against the free plan's daily limit.

  python usage.py            prints the counts; writes usage.json
  python usage.py alert      opens a GitHub issue (once a day for each level) at 50% or 80%, or on pace to pass
  python usage.py mail       emails the owner at 50% and at 80% of any daily allowance, once a day for each
  python usage.py mail test  sends one email that says it is a test
Static asset requests (the whole synthfide.com site) are free and unlimited and are not counted here. A Worker whose
code runs (mcp.synthfide.com) shares 100,000 requests a day per account, reset at 00:00 UTC; past it, Cloudflare
answers error 1027 until the reset. Needs CLOUDFLARE_API_TOKEN with Account Analytics: Read, CLOUDFLARE_ACCOUNT_ID.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

LIMIT = 100_000
QUERY = """query($a: String!, $since: Time!, $until: Time!) { viewer { accounts(filter: {accountTag: $a}) {
  workersInvocationsAdaptive(limit: 1000, filter: {datetime_geq: $since, datetime_lt: $until}) {
    sum { requests errors } dimensions { scriptName } } } } }"""
# Asset-only Workers (the site) have no rows here: only requests that ran Worker code are counted.
# Every allowance of the free plan that ends at 00:00 UTC: (name in both languages, dataset, field, a day's limit).
# 免费版每天的各项额度，UTC 0 点重新计算。
ALLOWANCES = {
    "worker_requests": ("网页请求 / Worker requests", "workersInvocationsAdaptive", "requests", LIMIT),
    "object_requests": ("空间请求 / Object requests", "durableObjectsInvocationsAdaptiveGroups", "requests", 100_000),
    "object_duration": ("空间运行时长 / Object duration (GB-s)", "durableObjectsPeriodicGroups", "duration", 13_000),
    "object_rows_read": ("空间读取 / Object rows read", "durableObjectsPeriodicGroups", "rowsRead", 5_000_000),
    "object_rows_written": ("空间写入 / Object rows written", "durableObjectsPeriodicGroups", "rowsWritten", 100_000),
    "database_rows_read": ("数据库读取 / Database rows read", "d1AnalyticsAdaptiveGroups", "rowsRead", 5_000_000),
    "database_rows_written": ("数据库写入 / Database rows written", "d1AnalyticsAdaptiveGroups", "rowsWritten", 100_000),
}


def ask(query, variables):
    body = json.dumps({"query": query, "variables": {"a": os.environ["CLOUDFLARE_ACCOUNT_ID"], **variables}}).encode()
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=body, headers={
        "Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    if d.get("errors"):
        raise SystemExit(f"Cloudflare analytics: {d['errors']}")
    return d["data"]["viewer"]["accounts"][0]


def counts(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    by = {}
    for row in ask(QUERY, {"since": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "until": now.strftime("%Y-%m-%dT%H:%M:%SZ")})["workersInvocationsAdaptive"]:
        n = row["dimensions"]["scriptName"]
        by[n] = by.get(n, 0) + row["sum"]["requests"]
    return since, now, by


def allowances(day, get=ask):
    """What has been used today of each allowance. These numbers go to the owner only, never to a log or an issue."""
    used = {}
    for table in dict.fromkeys(a[1] for a in ALLOWANCES.values()):
        want = {k: a[2] for k, a in ALLOWANCES.items() if a[1] == table}
        rows = get(f"""query($a: String!, $day: Date!) {{ viewer {{ accounts(filter: {{accountTag: $a}}) {{
  {table}(limit: 1000, filter: {{date: $day}}) {{ sum {{ {" ".join(want.values())} }} }} }} }} }}""", {"day": day})[table]
        for k, field in want.items():
            used[k] = sum(row["sum"][field] for row in rows)
    return used


def reached(used):
    """The allowances at 50% or more: (key, level, percent), the fullest first."""
    full = [(k, 100 * n / ALLOWANCES[k][3]) for k, n in used.items()]
    return [(k, 80 if p >= 80 else 50, round(p)) for k, p in sorted(full, key=lambda x: -x[1]) if p >= 50]


def letter(day, k, lv, used):
    name, limit = ALLOWANCES[k][0], ALLOWANCES[k][3]
    zh, en = name.split(" / ")
    rest = "\n".join(f"  {ALLOWANCES[x][0]}: {round(100 * used[x] / ALLOWANCES[x][3])}%" for x in ALLOWANCES)
    return (f"Cloudflare 今天的额度已用到 {lv}%：{zh} / {lv}% of today's allowance used",
            f"今天（{day}，UTC）的“{zh}”已用 {used[k]:,.0f}，免费版每天 {limit:,}。\n"
            "用完后，相关功能会停到 UTC 0 点（北京时间早上 8 点，美国西部冬令时下午 4 点）。数据都会保留。\n"
            "想马上放宽：打开 https://dash.cloudflare.com/?to=/:account/workers/plans ，换成每月 5 美元的 Workers Paid。\n\n"
            f"Today ({day}, UTC) {en} is at {used[k]:,.0f} of the free plan's {limit:,} a day.\n"
            "Once it is used up, what depends on it stops until 00:00 UTC. All data is kept.\n"
            "To raise it now: open https://dash.cloudflare.com/?to=/:account/workers/plans and choose Workers Paid ($5 a month).\n\n"
            f"今天各项 / Every allowance today:\n{rest}\n")


def post(subject, text, key):
    """Sends one email. The same key is sent once in 24 hours, so an hourly check does not repeat itself."""
    req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps({
        "from": "Synthfide <login@synthfide.com>", "to": ["hello@synthfide.com"], "subject": subject, "text": text}).encode(),
        headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"], "Content-Type": "application/json",
                 "User-Agent": "synthfide-usage", "Idempotency-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except urllib.error.HTTPError as e:
        if e.code != 409:  # 409: already sent under this key, with the numbers of an earlier hour
            raise SystemExit(f"The email was not sent: HTTP {e.code} / 邮件没有发出")


def mail(day, used, send=post):
    for k, lv, _ in reached(used):
        send(*letter(day, k, lv, used), f"usage-{day}-{k}-{lv}")


def level(total):
    """The highest alert level reached: 0, 50 or 80 (percent of the daily limit)."""
    return 80 if total >= LIMIT * 0.8 else 50 if total >= LIMIT * 0.5 else 0


def alert_title(u):
    """The issue to open for today's usage, or None."""
    on_pace = u["projected"] >= LIMIT and u["total"] >= LIMIT * 0.2
    if not u["level"] and not on_pace:
        return None
    what = f"{u['level']}%" if u["level"] else "a pace past 100%"
    return f"Cloudflare: mcp.synthfide.com at {what} of the free daily requests ({u['date']})"


def alert():
    import subprocess
    u = json.load(open("usage.json"))
    title = alert_title(u)
    if not title:
        print("below 50% and on pace to stay under the limit")
        return
    repo = os.environ["GITHUB_REPOSITORY"]
    seen = subprocess.run(["gh", "api", f"repos/{repo}/issues?state=all&labels=cloudflare-usage&per_page=100",
                           "--jq", ".[].title"], capture_output=True, text=True, check=True).stdout.splitlines()
    if title in seen:
        print("already reported:", title)
        return
    subprocess.run(["gh", "api", f"repos/{repo}/labels", "-f", "name=cloudflare-usage", "-f", "color=d93f0b"],
                   capture_output=True)
    run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    body = (f"Today ({u['date']}, UTC) until {u['until']}: **{u['total']:,}** requests to Workers whose code runs, "
            f"**{u['percent']}%** of the free plan's {LIMIT:,} a day; at this pace about **{u['projected']:,}** by 00:00 UTC.\n\n"
            "Past the limit, mcp.synthfide.com answers Cloudflare error 1027 (HTTP 429) until 00:00 UTC. "
            "The synthfide.com site is static assets and is not affected.\n\n"
            "Options: Workers Paid ($5 a month, 10 million requests a month included), or a lower per-client rate limit "
            "in mcp-server/worker/wrangler.toml.\n\n"
            f"Requests per Worker: `{u['workers']}`\n\nRun: {run}")
    subprocess.run(["gh", "api", f"repos/{repo}/issues", "-f", f"title={title}", "-f", f"body={body}",
                    "-f", "labels[]=cloudflare-usage", "--jq", ".html_url"], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["alert"]:
        alert()
        sys.exit(0)
    if sys.argv[1:] == ["mail", "test"]:
        post("用量提醒测试 / Usage alert test", "这是一封测试邮件，收到就说明用量提醒能送到。\nThis is a test. If you can read it, usage alerts reach you.\n",
             "usage-test-" + os.environ.get("GITHUB_RUN_ID", "local"))
        sys.exit(0)
    if sys.argv[1:] in (["mail"], ["read"]):
        today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        now_used = allowances(today)
        if sys.argv[1] == "mail":
            mail(today, now_used)
        print("Every allowance was read. / 每项额度都读到了。")
        sys.exit(0)
    since, now, by = counts()
    total = sum(by.values())
    # elapsed share of the day, to project the day's total at the current rate
    part = max((now - since).total_seconds() / 86400, 1 / 24)
    out = {"date": since.strftime("%Y-%m-%d"), "until": now.strftime("%H:%M UTC"), "total": total, "limit": LIMIT,
           "percent": round(100 * total / LIMIT, 1), "projected": int(total / part), "level": level(total),
           "workers": dict(sorted(by.items(), key=lambda x: -x[1]))}
    json.dump(out, open("usage.json", "w"), indent=1)
    print(json.dumps(out, indent=1))

