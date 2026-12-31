"""Goes back to how things were. Run by .github/workflows/rescue.yml.

  python3 rescue.py code id|mcp TIME   those services run the version again that was live at TIME; a later TIME undoes it
  python3 rescue.py practice           on the test site and on a made-up database: going back with code, a lost database, a mistake
                                       in one that is there; with the time each takes and what is lost
  python3 rescue.py tidy               after a practice, also one that was cut off: the test site as it was, and nothing left over

TIME is in UTC, as 2026-12-31T08:00:00Z. The next release puts the newest code live again, so take the change back in main too.
把服务退回到某一刻在线的版本。practice 只用测试站和编造的数据，演练退代码、数据库丢失和误删，记下每步用时和丢多少。
"""

import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
KEYS = HERE.parents[1] / "mcp-server/keys"  # laid here by deploy/space.sh
SERVICES = {
    "id": ["synthfide-keys", "synthfide-rooms", "synthfide-owner"],
    "mcp": ["synthfide-mcp"],
    "test": ["synthfide-rooms-test"],
}
# The practice's Worker, database and bucket. The run's number is in the name, so it only ever deletes what it made itself.
# 演练用的服务、数据库和存储，名字带这次运行的编号，只会删自己建的。
PRACTICE = f"synthfide-practice-{os.environ.get('GITHUB_RUN_ID', 'local')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
NOTE = pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "practice.json"  # what the test site ran before
TEST_SITE = "https://room-test.synthfide.com/health"
KEYS_CHANGED = (
    10220  # Cloudflare's code for "the keys are not the same as in that version", as the deploy tool reads it
)
ROWS = 40  # made-up rows in each table; the day's allowance of rows is shared with what is live


class Refused(SystemExit):
    """Cloudflare's answer was no. "status" and "codes" say what kind of no, "said" why in its own words."""

    def __init__(self, path, status, codes, said=""):
        said = " ".join(said.split())[:200]  # on one line, so that it is only ever read as words
        super().__init__(f"::error::Cloudflare did not accept {path.split('?')[0]} ({status}, {codes}) {said}")
        self.status, self.codes = status, codes


def api(path, body=None, method=None):
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CLOUDFLARE_ACCOUNT_ID']}{path}",
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={"authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"], "content-type": "application/json"},
    )
    codes, said = [], ""
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}").get("result")
    except urllib.error.HTTPError as e:
        with contextlib.suppress(ValueError):
            errors = json.loads(e.read() or b"{}").get("errors") or []
            codes, said = [x.get("code") for x in errors], "; ".join(str(x.get("message", "")) for x in errors)
        raise Refused(path, e.code, codes, said) from None


def moment(text):
    t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if t.tzinfo is None or t > dt.datetime.now(dt.UTC):
        raise SystemExit(
            "::error::The time has to be in the past, as 2026-12-31T08:00:00Z / 时间要写成这样，并且已经过去"
        )
    return t.astimezone(dt.UTC)


# ---- code / 代码


def live_at(deployments, when):
    """What a service ran at that moment, or None when that is no longer listed."""
    then = [d for d in deployments if moment(d["created_on"]) <= when]
    return max(then, key=lambda d: moment(d["created_on"])) if then else None


def put_live(service, versions):
    """Cloudflare refuses when the service's keys were changed since then, and that is left so: an old key would come back with the old code.
    / 之后换过钥匙时 Cloudflare 会拒绝，这里不强行退，免得旧钥匙跟着回来。"""
    body = {
        "strategy": "percentage",
        "versions": [{"version_id": v["version_id"], "percentage": v["percentage"]} for v in versions],
    }
    api(f"/workers/scripts/{service}/deployments", body)


def code(services, when):
    """All of them or none: they only fit together as they were at one moment. / 要退一起退，中途失败就全部放回原样。"""
    history = {s: api(f"/workers/scripts/{s}/deployments")["deployments"] for s in services}
    then = {s: live_at(h, when) for s, h in history.items()}
    if missing := [s for s, d in then.items() if d is None]:
        raise SystemExit(
            f"::error::No version from that time: {', '.join(missing)}. Nothing was changed / 找不到那时的版本，没有改动"
        )
    now = {s: live_at(h, dt.datetime.now(dt.UTC)) for s, h in history.items()}
    changed = []
    try:
        for s in services:
            if then[s]["versions"] != now[s]["versions"]:
                changed.append(s)
                put_live(s, then[s]["versions"])
            print(f"{s}: the version of {then[s]['created_on']} is live / 已换回那时的版本")
    except BaseException:
        left = [s for s in changed if not put_back(s, now[s]["versions"])]
        if left:
            print(
                f"::error::It broke off, and these are NOT back as they were: {', '.join(left)} / 中途失败，这些没有放回原样"
            )
        else:
            print("::error::It broke off, and every service is as it was / 中途失败，已全部放回原样")
        raise


def runs(service):
    return live_at(api(f"/workers/scripts/{service}/deployments")["deployments"], dt.datetime.now(dt.UTC))["versions"]


def put_back(service, versions):
    """Whether the service really runs these again, tried on its own, so that one failure never stops the next. / 逐个放回并回读核对，一个失败不影响其他。"""
    for n in range(5):
        # Looked at apart from putting back, as an answer that got lost may still have been a yes. / 单独回读：答复丢了，也可能已经生效
        with contextlib.suppress(Exception, SystemExit):
            if runs(service) == versions:
                return True
        if n < 4:
            with contextlib.suppress(Exception, SystemExit):
                put_live(service, versions)
            time.sleep(n)
    return False


# ---- accounts / 账号


def short_lived():
    """The tables a second copy leaves out (keys/save.ts): sign-ins, codes, the apps' connections."""
    found = re.search(r"export const SHORT = \[(.*?)\];", (KEYS / "save.ts").read_text(encoding="utf-8"), re.S)
    return re.findall(r'"(\w+)"', re.sub(r"//.*", "", found[1]))


def bookmark(db, when):
    return api(f"/d1/database/{db}/time_travel/bookmark?timestamp={when:%Y-%m-%dT%H:%M:%SZ}")["bookmark"]


def rewind(db, when):
    """Only for the practice so far. The whole database as it was. Whoever signed out, took an app's access away or ended a talk since then would find it undone. So all
    sign-ins, connections and passed-on messages end, in one step right after, tried until it is done, as when a second copy is brought back.
    / 之后退出登录、收回授权、结束传话的会复活，所以紧接着一次清掉全部登录、应用连接和传话，直到清完为止。"""
    short = short_lived()
    # Cloudflare goes back to a bookmark; the one of a moment has to be asked for first. / 只能退到书签，所以先问那一刻的书签
    mark = bookmark(db, when)
    before = api(f"/d1/database/{db}/time_travel/restore?bookmark={mark}", method="POST")
    print(f"To undo this: bookmark {before['previous_bookmark']} / 要撤销，用这个书签", flush=True)
    for n in range(20):
        try:
            there = {r["name"] for r in ask(db, "SELECT name FROM sqlite_master WHERE type='table'")}
            ended = [t for t in short if t in there]
            if ended:
                api(f"/d1/database/{db}/query", {"sql": ";".join(f'DELETE FROM "{t}"' for t in ended)})
            if not any(ask(db, f'SELECT 1 FROM "{t}" LIMIT 1') for t in ended):
                print("All sign-ins, connections and passed-on messages have ended / 全部登录、应用连接和传话已清除")
                return
        except (SystemExit, OSError):
            pass  # ignore: tried again below, and said out loud when it never works / 下面会重试，一直不成会报错
        time.sleep(min(n, 5))
    raise SystemExit(
        "::error::Old sign-ins may be valid again: run this again at once / 旧的登录可能又有效了，请马上再运行一次"
    )


def ask(db, sql, params=()):
    return api(f"/d1/database/{db}/query", {"sql": sql, "params": list(params)})[0]["results"]


def named(name):
    return next((d["uuid"] for d in api("/d1/database?name=" + name) if d["name"] == name), None)


# ---- practice / 演练


def made_up(columns, table, i):
    """A row for any table: words where words go, numbers where numbers go, and one of the few words where only those may stand."""
    fixed = {"provider": "email", "purpose": "daily"}
    return [i if "INT" in c["type"].upper() else fixed.get(c["name"], f"{table}-{c['name']}-{i}") for c in columns]


def fill(run, first, last):
    tables = [r["name"] for r in run("SELECT name FROM sqlite_master WHERE type='table' ORDER BY rowid", [])]
    for t in tables:
        if re.match(r"sqlite_|_cf_|d1_", t):
            continue
        columns = run(f'SELECT name,type FROM pragma_table_info("{t}")', [])
        names = ",".join(f'"{c["name"]}"' for c in columns)
        values = ",".join(f"json_extract(value,'$[{i}]')" for i in range(len(columns)))
        rows = json.dumps([made_up(columns, t, i) for i in range(first, last)])
        run(f'INSERT OR IGNORE INTO "{t}"({names}) SELECT {values} FROM json_each(?1)', [rows])


def everything(run):
    tables = [r["name"] for r in run("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", [])]
    return {
        t: sorted(json.dumps(r, sort_keys=True) for r in run(f'SELECT * FROM "{t}"', []))
        for t in tables
        if not re.match(r"sqlite_|_cf_|d1_", t)
    }


def until(ok, seconds=300, pause=1.0):
    """Seconds until it holds five times in a row, as not every place changes at once."""
    start, row, first = time.time(), 0, 0.0
    while row < 5:
        if time.time() - start > seconds:
            raise SystemExit("::error::It did not happen in time / 等了很久没有生效")
        if ok():
            first = first if row else time.time() - start
            row += 1
        else:
            row = 0
        time.sleep(pause)
    return first


def build():
    req = urllib.request.Request(f"{TEST_SITE}?{secrets.token_hex(4)}", headers={"user-agent": "synthfide-deploy"})
    with contextlib.suppress(OSError, ValueError), urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())["build"]
    return None


def practice_code(say):
    [service] = SERVICES["test"]
    history = sorted(api(f"/workers/scripts/{service}/deployments")["deployments"], key=lambda d: d["created_on"])
    now, was = dt.datetime.now(dt.UTC), build()
    older = [d for d in history if d["versions"] != history[-1]["versions"]]
    if not was or not older:
        raise SystemExit("::error::The test site has no version to go back to / 测试站没有可退的版本")
    draft = NOTE.with_suffix(".new")
    draft.write_text(json.dumps(history[-1]["versions"]), encoding="utf-8")
    draft.replace(NOTE)
    start = time.time()
    code([service], moment(older[-1]["created_on"]))
    asked = time.time() - start
    say(f"code: an older version is live in {asked + until(lambda: build() not in (None, was)):.0f} s / 退回旧版本")
    start = time.time()
    code([service], now)
    asked = time.time() - start
    say(f"code: the newest is live again in {asked + until(lambda: build() == was):.0f} s / 换回新版本")


def lost(had, has):
    """How many rows of each table are gone."""
    return {t: n for t, rows in had.items() if (n := len(set(rows) - set(has[t])))}


def practice_accounts(say):
    sys.path.insert(0, str(KEYS))
    import backup

    wrangler = HERE / "clock/node_modules/.bin/wrangler"
    here, key = HERE / "practice", secrets.token_hex(24)
    config, day = here / "wrangler.deploy.toml", f"{dt.datetime.now(dt.UTC):%Y-%m-%d}"
    backup.BACKUP = PRACTICE
    url = f"https://{PRACTICE}.{api('/workers/subdomain')['subdomain']}.workers.dev/"

    def deploy(db):
        text = (here / "wrangler.toml").read_text(encoding="utf-8")
        config.write_text(text.replace("PRACTICE", PRACTICE).replace("DATABASE", db), encoding="utf-8")
        for args, given in ((["deploy", "--var", f"DAY:{day}"], None), (["secret", "put", "KEY"], key.encode())):
            tool = [wrangler, *args, "--config", config]
            subprocess.run(tool, cwd=here, input=given, check=True, capture_output=True)

    def worker(what):
        headers = {"x-key": key, "user-agent": "synthfide-deploy"}
        req = urllib.request.Request(url + what, headers=headers, method="POST")
        with contextlib.suppress(OSError, ValueError), urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
        return None

    api("/r2/buckets", {"name": PRACTICE})
    db = api("/d1/database", {"name": PRACTICE})["uuid"]
    first = lambda sql, params=(): ask(db, sql, params)
    first((KEYS / "schema.sql").read_text(encoding="utf-8"))
    fill(first, 1, ROWS + 1)
    whole = everything(first)
    deploy(db)
    released = live_at(api(f"/workers/scripts/{PRACTICE}/deployments")["deployments"], dt.datetime.now(dt.UTC))
    deploy(db)  # every release saves the same keys again: does that stand in the way of going back?
    try:
        put_live(PRACTICE, released["versions"])
        say("code: going back works although the same keys were saved again / 重存过相同的钥匙，照样能退")
    except Refused as e:
        if e.codes != [KEYS_CHANGED]:  # not an answer to this question
            raise
        say(f"code: going back is refused once keys were saved again ({e.status}, {e.codes}) / 重存过钥匙后不能直接退")
    until(lambda: worker("rows") is not None)
    start = time.time()
    if not worker("save"):
        raise SystemExit("::error::No copy was made / 没有存成备份")
    say(f"accounts: a copy is made in {time.time() - start:.1f} s / 存一份备份")

    fill(first, ROWS + 1, ROWS + 6)  # what came after the copy
    last = everything(first)
    api(f"/d1/database/{db}", method="DELETE")
    start = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        backup.accounts(day, PRACTICE)
    loaded = time.time() - start
    db2 = named(PRACTICE)
    run = lambda sql, params=(): ask(db2, sql, params)
    deploy(db2)
    until(lambda: (worker("rows") or {}).get("n") == len(whole["owners"]))
    total = time.time() - start
    short, back = short_lived(), everything(run)
    if any(back[t] != ([] if t in short else rows) for t, rows in whole.items()):
        raise SystemExit("::error::Not everything came back as it was / 恢复后和原来不一致")
    gone = lost(last, back)
    ended = sum(n for t, n in gone.items() if t in short)
    kept = sum(map(len, back.values()))
    say(
        f"accounts: the whole database was lost. {kept} rows are back in {loaded:.0f} s, compared one by one / 丢失后恢复，逐行核对"
    )
    say(f"accounts: the service uses the new database after {total:.0f} s in all / 服务接上新数据库")
    say(f"accounts: {sum(gone.values()) - ended} rows written after the copy are lost / 备份之后写入的丢失")
    say(f"accounts: {ended} rows of sign-ins, connections and messages ended on purpose / 登录、连接和传话有意清除")

    # A new database can only go back once Cloudflare has a moment of it on record. / 新建的数据库要等 Cloudflare 记下第一个时刻后才能退
    while True:
        time.sleep(20)
        when, right = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=5), time.time() - 5
        try:
            bookmark(db2, when)
            break
        except Refused as e:
            if e.status != 400 or time.time() - start > 600:
                raise
    say(f"accounts: a new database can go back to a moment after {right - start:.0f} s / 新数据库多久后可以按时刻退回")
    time.sleep(5)
    for t in ("owners", "profiles"):
        run(f'DELETE FROM "{t}"')
    start = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        rewind(db2, when)
    if everything(run) != back:
        raise SystemExit("::error::Going back to a minute did not bring everything back / 回到那一刻后不一致")
    say(
        f"accounts: two tables were emptied by mistake. {time.time() - start:.0f} s later all is as {start - right:.0f} s before it / 误删后完整回到删除前"
    )


def tidy():
    """Puts the test site back and takes away what this run made, each by itself. The workflow runs it even when the practice was cut off.
    / 把测试站放回原样，并删掉这次演练建的东西，互不影响；演练中断时也会执行。"""

    def site():
        if NOTE.exists() and not put_back(SERVICES["test"][0], json.loads(NOTE.read_text(encoding="utf-8"))):
            raise SystemExit("not put back")

    def worker():
        if PRACTICE in [w["id"] for w in api("/workers/scripts")]:
            api(f"/workers/scripts/{PRACTICE}", method="DELETE")

    def data():
        if db := named(PRACTICE):
            api(f"/d1/database/{db}", method="DELETE")

    def bucket():
        sys.path.insert(0, str(KEYS))
        if PRACTICE in [b["name"] for b in api("/r2/buckets?name_contains=" + PRACTICE)["buckets"]]:
            import backup

            backup.empty(PRACTICE)

    left = []
    for step in (site, worker, data, bucket):
        for n in range(3):
            try:
                step()
                break
            except (Exception, SystemExit):
                time.sleep(n)
        else:
            left.append(step.__name__)
    if left:
        raise SystemExit(f"::error::Not tidied: {', '.join(left)} ({PRACTICE}) / 没有清理完")
    print("The test site is as it was, and nothing of the practice is left / 测试站已还原，演练的东西已清掉")


def practice():
    lines = []

    def say(line):
        print(line, flush=True)
        lines.append(line)

    try:
        practice_code(say)
        practice_accounts(say)
    except subprocess.CalledProcessError as e:
        said = (e.stderr or b"").decode()[-300:]
        raise SystemExit("::error::The deploy tool failed / 部署工具没有成功: " + said) from None
    finally:
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write("".join(f"- {line}\n" for line in lines))


def main(what, *args):
    if what == "practice" and not args:
        practice()
    elif what == "tidy" and not args:
        tidy()
    elif what == "code" and len(args) == 2 and args[0] in ("id", "mcp"):
        code(SERVICES[args[0]], moment(args[1]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:])
