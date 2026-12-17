"""Today's request count for the Workers whose code runs on a request, against the free plan's daily limit.

  python usage.py            prints the counts; writes usage.json
  python usage.py alert      opens a GitHub issue (once a day for each level) at 50% or 80%, or on pace to pass
Static asset requests (the whole synthfide.com site) are free and unlimited and are not counted here. A Worker whose
code runs (mcp.synthfide.com) shares 100,000 requests a day per account, reset at 00:00 UTC; past it, Cloudflare
answers error 1027 until the reset. Needs CLOUDFLARE_API_TOKEN with Account Analytics: Read, CLOUDFLARE_ACCOUNT_ID.
"""
import datetime as dt
import json
import os
import sys
import urllib.request

LIMIT = 100_000
QUERY = """query($a: String!, $since: Time!, $until: Time!) { viewer { accounts(filter: {accountTag: $a}) {
  workersInvocationsAdaptive(limit: 1000, filter: {datetime_geq: $since, datetime_lt: $until}) {
    sum { requests errors } dimensions { scriptName } } } } }"""
# Requests whose Worker code ran, per script. Rows without a script name ("__unknown__") are not counted as such.
ONE = """query($a: String!, $since: Time!, $until: Time!, $s: String!) { viewer { accounts(filter: {accountTag: $a}) {
  workersInvocationsAdaptive(limit: 100, filter: {datetime_geq: $since, datetime_lt: $until, scriptName: $s}) {
    sum { requests } } } } }"""


def counts(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    body = json.dumps({"query": QUERY, "variables": {"a": os.environ["CLOUDFLARE_ACCOUNT_ID"],
                                                     "since": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                     "until": now.strftime("%Y-%m-%dT%H:%M:%SZ")}}).encode()
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=body, headers={
        "Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    if d.get("errors"):
        raise SystemExit(f"Cloudflare analytics: {d['errors']}")
    by = {}
    for row in d["data"]["viewer"]["accounts"][0]["workersInvocationsAdaptive"]:
        n = row["dimensions"]["scriptName"]
        by[n] = by.get(n, 0) + row["sum"]["requests"]
    return since, now, by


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
    since, now, by = counts()
    total = sum(by.values())
    # elapsed share of the day, to project the day's total at the current rate
    part = max((now - since).total_seconds() / 86400, 1 / 24)
    out = {"date": since.strftime("%Y-%m-%d"), "until": now.strftime("%H:%M UTC"), "total": total, "limit": LIMIT,
           "percent": round(100 * total / LIMIT, 1), "projected": int(total / part), "level": level(total),
           "workers": dict(sorted(by.items(), key=lambda x: -x[1]))}
    json.dump(out, open("usage.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


def debug():  # temporary: how the rows split
    now = dt.datetime.now(dt.timezone.utc)
    since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for name in ("synthfide-mcp", "synthfide-site-00", "synthfide-site-05"):
        body = json.dumps({"query": ONE, "variables": {"a": os.environ["CLOUDFLARE_ACCOUNT_ID"], "s": name,
                                                     "since": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                     "until": now.strftime("%Y-%m-%dT%H:%M:%SZ")}}).encode()
        req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=body, headers={
            "Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"})
        print(name, urllib.request.urlopen(req, timeout=60).read()[:400])
