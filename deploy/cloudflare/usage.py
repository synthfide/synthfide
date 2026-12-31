"""Today's use of every daily allowance of the free plan, for the owner only.

  python usage.py read       checks that every allowance can be read; prints no numbers
  python usage.py mail       emails the owner at 50% and at 80% of an allowance, or on pace to pass it; once a day for each
  python usage.py mail test  sends one email that says it is a test
Static asset requests (the whole synthfide.com site) are free and unlimited and are not counted. The allowances are
shared by the account and reset at 00:00 UTC. Needs CLOUDFLARE_API_TOKEN with Account Analytics: Read,
CLOUDFLARE_ACCOUNT_ID and, to send, RESEND_API_KEY.
"""

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request

# Every allowance of the free plan that ends at 00:00 UTC: (name in both languages, dataset, field, a day's limit).
# 免费版每天的各项额度，UTC 0 点重新计算。
ALLOWANCES = {
    "worker_requests": ("网页请求 / Worker requests", "workersInvocationsAdaptive", "requests", 100_000),
    "object_requests": ("空间请求 / Object requests", "durableObjectsInvocationsAdaptiveGroups", "requests", 100_000),
    "object_duration": ("空间运行时长 / Object duration (GB-s)", "durableObjectsPeriodicGroups", "duration", 13_000),
    "object_rows_read": ("空间读取 / Object rows read", "durableObjectsPeriodicGroups", "rowsRead", 5_000_000),
    "object_rows_written": ("空间写入 / Object rows written", "durableObjectsPeriodicGroups", "rowsWritten", 100_000),
    "database_rows_read": ("数据库读取 / Database rows read", "d1AnalyticsAdaptiveGroups", "rowsRead", 5_000_000),
    "database_rows_written": (
        "数据库写入 / Database rows written",
        "d1AnalyticsAdaptiveGroups",
        "rowsWritten",
        100_000,
    ),
}


def ask(query, variables):
    body = json.dumps({"query": query, "variables": {"a": os.environ["CLOUDFLARE_ACCOUNT_ID"], **variables}}).encode()
    req = urllib.request.Request(
        "https://api.cloudflare.com/client/v4/graphql",
        data=body,
        headers={"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    if d.get("errors"):
        raise RuntimeError(f"Cloudflare analytics: {d['errors']}")
    return d["data"]["viewer"]["accounts"][0]


def allowances(since, until, get=ask):
    """What has been used today of each allowance, and what could not be read. The numbers never go to a log or an issue."""
    used, failed = {}, []
    for table in dict.fromkeys(a[1] for a in ALLOWANCES.values()):
        want = {k: a[2] for k, a in ALLOWANCES.items() if a[1] == table}
        by_time = table == "workersInvocationsAdaptive"  # this one has no date to filter by
        args, only, values = (
            (
                "$since: Time!, $until: Time!",
                "datetime_geq: $since, datetime_lt: $until",
                {"since": since, "until": until},
            )
            if by_time
            else ("$day: Date!", "date: $day", {"day": since[:10]})
        )
        try:
            rows = get(
                f"""query($a: String!, {args}) {{ viewer {{ accounts(filter: {{accountTag: $a}}) {{
  {table}(limit: 1000, filter: {{{only}}}) {{ sum {{ {" ".join(want.values())} }} }} }} }} }}""",
                values,
            )[table]
            used |= {k: sum(row["sum"][field] for row in rows) for k, field in want.items()}
        except Exception as e:  # the others are still looked at / 其他的照常检查
            failed.append(f"{table}: {type(e).__name__} {e}")
    return used, failed


def reached(used, part=1):
    """The allowances to write about: (key, level), the fullest first. Level 0: under 50%, but on pace to pass today.
    One that jumps past 80% gets the one email that says 80%."""
    full = sorted(((k, n / ALLOWANCES[k][3]) for k, n in used.items()), key=lambda x: -x[1])
    return [(k, 80 if p >= 0.8 else 50 if p >= 0.5 else 0) for k, p in full if p >= 0.5 or p >= 0.2 and p / part >= 1]


def letter(day, k, lv, used):
    name, limit = ALLOWANCES[k][0], ALLOWANCES[k][3]
    zh, en = name.split(" / ")
    rest = "\n".join(f"  {ALLOWANCES[x][0]}: {round(100 * used[x] / ALLOWANCES[x][3])}%" for x in used)
    title = (
        f"Cloudflare 今天的额度已用到 {lv}%：{zh} / {lv}% of today's allowance used"
        if lv
        else f"Cloudflare 今天的额度可能不够用：{zh} / Today's allowance may run out"
    )
    return (
        title,
        f"今天（{day}，UTC）的“{zh}”已用 {used[k]:,.0f}，免费版每天 {limit:,}。\n"
        "用完后，相关功能会停到 UTC 0 点（北京时间早上 8 点，美国西部冬令时下午 4 点）。数据都会保留。\n"
        "想马上放宽：打开 https://dash.cloudflare.com/?to=/:account/workers/plans ，换成每月 5 美元的 Workers Paid。\n\n"
        f"Today ({day}, UTC) {en} is at {used[k]:,.0f} of the free plan's {limit:,} a day.\n"
        "Once it is used up, what depends on it stops until 00:00 UTC. All data is kept.\n"
        "To raise it now: open https://dash.cloudflare.com/?to=/:account/workers/plans and choose Workers Paid ($5 a month).\n\n"
        f"今天各项 / Every allowance today:\n{rest}\n",
    )


def post(subject, text, key):
    """Sends one email. The same key is sent once in 24 hours, so an hourly check does not repeat itself."""
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(
            {"from": "Synthfide <login@synthfide.com>", "to": ["hello@synthfide.com"], "subject": subject, "text": text}
        ).encode(),
        headers={
            "Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
            "Content-Type": "application/json",
            "User-Agent": "synthfide-usage",
            "Idempotency-Key": key,
        },
    )
    for wait in (2, 5, 0):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                r.read()
            return
        except urllib.error.HTTPError as e:
            why = e.read().decode("utf-8", "replace") if e.code == 409 else ""
            if "invalid_idempotent_request" in why:  # sent in an earlier hour, with that hour's numbers
                return
            if "concurrent_idempotent_requests" not in why or not wait:
                raise RuntimeError(f"The email was not sent: HTTP {e.code} / 邮件没有发出")
            time.sleep(wait)


def mail(day, used, part=1, send=post):
    """Returns what could not be sent."""
    failed = []
    for k, lv in reached(used, part):
        try:
            send(*letter(day, k, lv, used), f"usage-{day}-{k}-{lv}")
        except Exception as e:
            failed.append(str(e))
    return failed


def main(args):
    if args == ["mail", "test"]:
        return post(
            "用量提醒测试 / Usage alert test",
            "这是一封测试邮件，收到就说明用量提醒能送到。\nThis is a test. If you can read it, usage alerts reach you.\n",
            "usage-test-" + os.environ.get("GITHUB_RUN_ID", "local"),
        )
    if args not in (["mail"], ["read"]):
        raise SystemExit(__doc__)
    now = dt.datetime.now(dt.timezone.utc)
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    used, failed = allowances(since.strftime("%Y-%m-%dT%H:%M:%SZ"), now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    if args == ["mail"]:
        # the share of the day that is over, to tell what today will come to / 按已过去的时间估算全天
        failed += mail(since.strftime("%Y-%m-%d"), used, max((now - since).total_seconds() / 86400, 1 / 24))
    if failed:
        raise SystemExit("\n".join(failed))
    print("Every allowance was read. / 每项额度都读到了。")


if __name__ == "__main__":
    main(sys.argv[1:])
