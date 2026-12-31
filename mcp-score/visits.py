"""Daily totals of visits to synthfide.com, kept for good. Cloudflare Web Analytics can show only the last six months.

  python visits.py          # saves each finished day since the site began that is not saved yet
Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID. A day is saved as totals by page, by the site people came from, by
country, by kind of device, by browser and by system, each by itself, so nobody can be followed from one to another.
Only names on the lists below are saved. Every other page and site counts as "other", so no address that says something about a person can stay.
The logs are public: they say how many days were saved and never a number of visits.
官网每天的访问总数，永久保留。每一项单独合计；页面和来源只记名单上的，其余都算“other”；公开日志里只写存了几天。
"""

import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import outcomes as O

HOSTS = ["synthfide.com", "www.synthfide.com"]
KINDS = {
    "page": "requestPath",
    "from": "refererHost",
    "country": "countryName",
    "device": "deviceType",
    "browser": "userAgentBrowser",
    "sys": "userAgentOS",
}
FIRST = "2026-12-15"  # the first day of the site. A day that is missing is asked for until it is saved / 网站的第一天；缺哪天就一直补到存好
LINES = 5000  # groups read of one kind; what is beyond counts as "other" / 每项读取的行数，其余算 other
NEAR = (
    20,
    0.05,
)  # Cloudflare counts a sample when there are many visits, so sums may differ by this much / 访问多时是抽样估算，允许的差距
WAIT = 2  # days until Cloudflare has counted a day fully / 等数字稳定再存

PAGES = {
    "/",
    "/zh",
    "/terms",
    "/privacy",
    "/records",
    "/explorers",
    "/agents",
    "/agents/verify",
    "/agents/ext",
    "/mcp",
    "/mcp/use",
    "/mcp/try",
    "/mcp/report",
    "/mcp/improved",
    "/mcp/early",
    "/mcp/archive",
}
MANY = ("/mcp/s/", "/agents/a/")  # one page for each server and each agent: counted together
SITES = """google bing baidu duckduckgo yahoo yandex sogou so.com ecosia brave naver chatgpt.com openai.com claude.ai perplexity.ai gemini.google.com copilot.microsoft.com
  deepseek.com doubao.com kimi.com github.com glama.ai smithery.ai mcp.so pulsemcp.com modelcontextprotocol.io news.ycombinator.com reddit.com producthunt.com x.com twitter.com t.co
  linkedin.com facebook.com youtube.com discord.com medium.com dev.to zhihu.com weixin.qq.com weibo.com xiaohongshu.com bilibili.com v2ex.com juejin.cn csdn.net""".split()
PLAIN = re.compile(r"[A-Za-z0-9 ._()/-]{1,40}")  # countries, devices, browsers and systems are short plain names


def page_of(path):
    if path.startswith(MANY):
        return next(m for m in MANY if path.startswith(m)) + "*"
    path = re.sub(r"(/index\.html|/)$", "", path) or "/"
    return path if path in PAGES else "other"


def site_of(host):
    """The site on the list, "own" for our own pages and "none" when the browser named none. / 名单上的网站。"""
    host = host.lower().rstrip(".")
    if not host:
        return "none"
    if host == "synthfide.com" or host.endswith(".synthfide.com"):
        return "own"
    for site in sorted(SITES, key=len, reverse=True):  # gemini.google.com before google
        if (
            (host == site or host.endswith("." + site))
            if "." in site
            else re.fullmatch(rf"(?:[a-z0-9-]+\.)*{site}\.(?:com?\.)?[a-z]{{2,3}}", host)
        ):
            return site
    return "other"


def name_of(kind, value):
    if kind == "page":
        return page_of(value)
    if kind == "from":
        return site_of(value)
    return value if PLAIN.fullmatch(value) else "other" if value else "none"


GROUP = "rumPageloadEventsAdaptiveGroups(limit: %d, orderBy: [count_DESC], filter: {date: $day, requestHost_in: $hosts, bot: 0}) { count sum { visits } %s }"
QUERY = (
    "query($a: String!, $day: Date!, $hosts: [String!]) { viewer { accounts(filter: {accountTag: $a}) {\n  total: "
    + GROUP % (1, "")
    + "\n"
    + "".join(f"  {kind}: " + GROUP % (LINES, "dimensions { %s }" % field) + "\n" for kind, field in KINDS.items())
    + "} } }"
)


def read(day, token, account, opener=urllib.request.urlopen):
    """One day as rows of (day, kind, what, views, visits). The row "all" is there also for a day without visits, so the day counts as saved."""
    body = json.dumps({"query": QUERY, "variables": {"a": account, "day": day, "hosts": HOSTS}}).encode()
    req = urllib.request.Request(
        "https://api.cloudflare.com/client/v4/graphql",
        data=body,
        headers={"authorization": f"Bearer {token}", "content-type": "application/json"},
    )
    with opener(req, timeout=60) as r:
        got = json.loads(r.read())
    if got.get("errors"):
        raise RuntimeError("Cloudflare analytics did not answer")  # its own words stay out of the public log
    data = got["data"]["viewer"]["accounts"][0]
    total = (data["total"] or [{"count": 0, "sum": {"visits": 0}}])[0]
    views, visits = total["count"], total["sum"]["visits"]
    rows = [(day, "all", "", views, visits)]
    for kind, field in KINDS.items():
        sums = defaultdict(lambda: [0, 0])
        for g in data[kind]:
            one = sums[name_of(kind, str(g["dimensions"][field] or ""))]
            one[0] += g["count"]
            one[1] += g["sum"]["visits"]
        for i, whole in enumerate((views, visits)):
            rest = whole - sum(n[i] for n in sums.values())
            if abs(rest) > max(NEAR[0], whole * NEAR[1]) and not (rest > 0 and len(data[kind]) >= LINES):
                raise ValueError("the parts of a day do not add up")  # read again on the next run
            if rest > 0:
                sums["other"][i] += rest
        rows += [(day, kind, what, *n) for what, n in sums.items()]
    return rows


def save(query, rows):
    """All rows of a day in one statement, so a day is saved whole or not at all. / 一天的数据一次写完。"""
    query(
        "INSERT INTO visit_days(day, kind, what, views, visits) SELECT value ->> 0, value ->> 1, value ->> 2, value ->> 3, value ->> 4 FROM json_each(?1) WHERE true "
        "ON CONFLICT(day, kind, what) DO UPDATE SET views = excluded.views, visits = excluded.visits",
        json.dumps(rows, ensure_ascii=False),
    )


def run(query, get, now):
    """Saves the finished days that are missing: the newest three, then from the oldest on, before Cloudflare forgets them.
    A day that cannot be read is tried once more at the end, and on every run after that until it is saved. Returns how many were saved, and how many were not."""
    have = {r["day"] for r in query("SELECT day FROM visit_days WHERE kind = 'all'")}
    first = datetime.strptime(FIRST, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    days = [(now - timedelta(days=n)).strftime("%Y-%m-%d") for n in range(WAIT, (now - first).days + 1)]
    missing = left = [d for d in days[:3] + days[:2:-1] if d not in have]
    for last in (False, True):
        again = []
        for day in left:
            try:
                save(query, get(day))
            except Exception as e:
                again.append(day)
                if last:
                    print(f"::warning::{day}: {type(e).__name__}")
        left = again
    return len(missing) - len(left), len(left)


if __name__ == "__main__":
    token, account = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    saved, left = run(O.D1(token, account).query, lambda day: read(day, token, account), datetime.now(timezone.utc))
    print(f"Days of visits saved: {saved}, not yet: {left} / 已保存 {saved} 天的访问总数，还差 {left} 天")
    sys.exit(1 if left else 0)
