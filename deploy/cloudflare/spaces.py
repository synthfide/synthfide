"""How many spaces there are, for the owner only: three numbers in one email, none in the log. It only reads.
只给站长看的三个数：一共几个空间、几个不是站长的、多久没人进。只读，发到邮箱，不写进记录。

  python spaces.py read   checks that the numbers can be read; prints none
  python spaces.py mail   emails them

Needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID and, to send, RESEND_API_KEY.
"""

import os
import pathlib
import sys
import time
import tomllib

import rescue
import usage

ROOT = pathlib.Path(__file__).parents[2]
STORE = "synthfide-keys-store"
# A space is its host's. The accounts opened to try the live site count as the owner's too. / 谁开的空间就算谁的，上线试用时开的账号算站长的
COUNT = """WITH ours AS (SELECT account FROM logins WHERE provider='github' AND subject=?1
    UNION SELECT account FROM profiles WHERE id IN (SELECT 'did:key:'||value FROM json_each(?2))),
  l AS (SELECT t.at seen, s.host NOT IN (SELECT account FROM ours) other FROM spaces s LEFT JOIN space_seen t ON t.place=s.place)
SELECT count(*) spaces, coalesce(sum(other),0) others, max(CASE WHEN other THEN seen END) seen,
  coalesce(max(other AND seen IS NULL),0) gaps, EXISTS(SELECT 1 FROM logins WHERE provider='github' AND subject=?1) known FROM l"""


def numbers(ask):
    owner = tomllib.loads((ROOT / "mcp-server/worker/wrangler.toml").read_text(encoding="utf-8"))["vars"][
        "STATS_OWNER_ID"
    ]
    r = ask(COUNT, [owner, (ROOT / "mcp-server/keys/ours.json").read_text(encoding="utf-8")])[0]
    if not r["known"]:  # then every space would look like somebody else's / 认不出站长时，全部会算成别人的
        raise SystemExit("::error::The owner's account was not found / 没有认出站长的账号")
    return r


def letter(r, now):
    if not r["others"]:
        last, seen = "没有别人的空间", "there are none"
    elif r["seen"] is None:
        last, seen = "没有记录", "not on record"
    else:
        days = int((now - r["seen"] / 1000) // 86400)
        last, seen = f"最近一次有人进是 {days} 天前", f"last entered {days} days ago"
    if r["seen"] is not None and r["gaps"]:
        last, seen = last + "（有的空间没有记录）", seen + " (some are not on record)"
    return (
        "空间数目 / How many spaces",
        f"一共 {r['spaces']} 个空间。\n不是你的：{r['others']} 个。\n这些空间多久没人进：{last}。\n\n"
        "按谁开的空间算，朋友进了你的空间仍算你的。算你的：用你的 GitHub 登录的账号，和上线试用时开的账号。你如果还用别的方式另开过账号，会算成别人的。\n\n"
        f"Spaces in all: {r['spaces']}\nNot yours: {r['others']}\nThose were: {seen}\n",
    )


def main(args):
    if args not in (["mail"], ["read"]):
        raise SystemExit(__doc__)
    db = rescue.named(STORE)
    if not db:
        raise SystemExit("::error::The database was not found / 没有找到数据库")
    r = numbers(
        lambda sql, params: rescue.api(f"/d1/database/{db}/query", {"sql": sql, "params": params})[0]["results"]
    )
    if args == ["mail"]:
        usage.post(*letter(r, time.time()), "spaces-" + os.environ.get("GITHUB_RUN_ID", "local"))
    print("The numbers were read. / 数目读到了。")


if __name__ == "__main__":
    main(sys.argv[1:])
