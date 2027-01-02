"""Whether the network address of a remote MCP server gives a normal answer, once a day, for the last 30 days.

  python uptime.py check REGISTRY.json STATE.json.gz --tools TOOLS.json.gz [--keep keep_tool_state.sh --base-file BASE] [--budget-minutes N]
  python uptime.py valid STATE.json.gz

Which addresses: the ones tool_list.py may read (its targets()), under the same rules: public addresses only, https, no
redirects followed, one request at a time per host, at most DOMAIN_REQUESTS requests per owner domain a day, no credentials.
A request to wait is kept, and kept to by the reading of tool lists too; a host tool_list.py holds is not asked. An address whose tool list was read today has
already answered, so nothing more is sent to it.

One day's result for an address (UTC day):
  1  a normal answer: an MCP answer, a request to sign in (401) or pay (402) first, or a request to slow down (429)
  0  no normal answer, twice, at least RETRY_AFTER seconds apart: no such host, no connection, no answer in time, a
     server error (5xx), or gone (410)
  ?  asked, but not counted: a refusal (403), which may be meant for our machines only, a redirect, 404, an answer that
     is no MCP message, a problem on our side, an attempt that never ended, no second attempt, or a day on which our own
     network had trouble
  -  not asked
Only 1 and 0 are counted. An address is asked on one run of a day only, however often the day is run. The first request is the one tool_list.py starts with (tools/list of 2026-07-28). Whatever
gives neither a normal answer nor a refusal is asked again the earlier way (initialize), so a server that only knows
the earlier versions is not taken for one that is down; a session it opens is ended.

What is kept: per address key (a hash, never the address) the first day it was asked and one character a day.
"""

import errno
import gzip
import http.client
import json
import os
import queue
import re
import socket
import ssl
import statistics
import sys
import threading
import time
import traceback
import urllib.parse
import zlib
from datetime import date, timedelta

import tool_list as TL

FORMAT = 1
DAYS = 30
ENOUGH = 7  # counted days before the page shows numbers; until then only the latest answer
STALE = 3  # a state whose newest day is older than this many days is not shown
TIMEOUT = 10  # one whole request and answer, in seconds
RETRY_AFTER = 600  # seconds between the two attempts at one address
STUCK = 120  # seconds after which an attempt counts as one that never ends; one that ends takes far less
WORKERS = 96
COST = 2  # requests one attempt can take: the question, and the end of a session it opened
REFERENCES = ("https://www.wikipedia.org/", "https://www.python.org/", "https://www.mozilla.org/")
KEY = re.compile(r"[0-9a-f]{16}")
BadState = TL.BadState


# ------------------------------------------------------------------ one request
def ask(url, body, headers, method="POST", timeout=TIMEOUT, connect=TL._connect):
    """(status, MCP message or None, headers) of one answer. Raises when no answer came: TimeoutError when it was not
    there in time, else what stopped it."""
    p = urllib.parse.urlsplit(url)
    deadline = time.time() + timeout
    conn = connect(p.hostname)
    conn.deadline = deadline
    timer = threading.Timer(timeout, conn.kill)
    timer.daemon = True
    timer.start()
    try:
        conn.request(
            method,
            p.path or "/",
            body=body,
            headers={
                "User-Agent": TL.UA,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                **headers,
            },
        )
        r = conn.getresponse()
        hd, msg = {k.lower(): v for k, v in r.getheaders()}, None
        if method == "POST" and r.status not in PLAIN and r.status < 500:
            try:
                if (r.headers.get_content_type() or "").lower() == "text/event-stream":
                    msg = TL.sse(TL._chunks(r, deadline), 1)
                else:
                    msg = json.loads(b"".join(TL._chunks(r, deadline)))
            except Exception:
                msg = None  # the answer came, but holds no whole message
        return r.status, msg, hd
    except Exception as ex:
        if (
            time.time() >= deadline
            and not isinstance(ex, (TL.NonPublicAddress, socket.gaierror))
            and str(ex) not in OUR_LOOKUPS
        ):
            raise TimeoutError from ex  # the timer shut the socket: whatever error that gave means "not in time"
        raise
    finally:
        timer.cancel()
        conn.kill()


OUR_LOOKUPS = ("name lookups busy", "name lookup out of time")  # tool_list._resolve(): our own queue, not their address
PLAIN = (401, 402, 403, 410, 429)  # the status says it all


def judge(status, msg):
    """'1', '0' or '?' for one answer that came."""
    if status in (401, 402, 429):
        return "1"
    if status >= 500 or status == 410:
        return "0"
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or ("result" in msg) == ("error" in msg):
        return "?"
    if "result" in msg:
        return "1" if isinstance(msg["result"], dict) and TL._same_id(msg.get("id"), 1) else "?"
    # an MCP server that turns our request down; servers that could not place the request use an id of their own
    e = msg["error"]
    return "1" if isinstance(e, dict) and type(e.get("code")) is int and isinstance(e.get("message"), str) else "?"


THEIRS = (
    TimeoutError,
    ConnectionRefusedError,
    ConnectionResetError,
    ConnectionAbortedError,
    BrokenPipeError,
    ssl.SSLError,
    http.client.HTTPException,
)


def failed(ex):
    """'0' when the trouble is known to be at the address asked, '?' for anything else (our machine, our network)."""
    if isinstance(ex, socket.gaierror):
        return "0" if ex.errno in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)) else "?"
    if isinstance(ex, THEIRS) or getattr(ex, "errno", None) == errno.EHOSTUNREACH:
        return "0"
    return "?"


def probe(url, earlier=False, send=ask):
    """(result, what happened, [Retry-After of each request to wait]) of one attempt: at most COST requests."""
    if earlier:
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": TL.LEGACY[0], "capabilities": {}, "clientInfo": TL.CLIENT},
        }
        headers = {}
    else:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": TL._meta()}}
        headers = {"MCP-Protocol-Version": TL.MODERN, "Mcp-Method": "tools/list"}
    try:
        status, msg, hd = send(url, json.dumps(body).encode(), headers)
    except Exception as ex:
        return failed(ex), type(ex).__name__, []
    waits = [hd.get("retry-after")] if status == 429 else []
    sid = hd.get("mcp-session-id")
    if sid is not None and not waits and TL.valid_session_id(sid):
        try:  # nothing is left open on the server
            ended, _, h = send(url, None, {"Mcp-Session-Id": sid, "MCP-Protocol-Version": TL.LEGACY[0]}, "DELETE")
            if ended == 429:
                waits.append(h.get("retry-after"))
        except Exception:
            pass  # ignore: the answer was already read; only the goodbye failed
    return judge(status, msg), str(status), waits


def references_ok(urls=REFERENCES):
    """Whether our own network works: at least two of three well-known sites answer."""
    import urllib.request

    n = 0
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": TL.UA}), timeout=15) as r:
                n += r.status < 500
        except Exception as ex:
            n += 400 <= getattr(ex, "code", 0) < 500
    return n >= 2


def within(seconds, check):
    """check(), or False when it has not answered after `seconds`."""
    got = []
    t = threading.Thread(target=lambda: got.append(check()), daemon=True)
    t.start()
    t.join(seconds)
    return bool(got and got[0])


# ------------------------------------------------------------------ the state
def _days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _back(day, n):
    return (date.fromisoformat(day) - timedelta(days=n)).isoformat()


def _is_day(v):
    try:
        return isinstance(v, str) and len(v) == 10 and date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def empty():
    return {"v": FORMAT, "day": None, "servers": {}, "wait": {}, "rates": [], "used": {}}


def check_state(doc):
    """doc itself when whole, else BadState. servers: {key: [first day asked, one character a day up to doc's day]}."""
    if (
        not isinstance(doc, dict)
        or doc.get("v") != FORMAT
        or set(doc) != {"v", "day", "servers", "wait", "rates", "used"}
    ):
        raise BadState("not an uptime state of this format")
    day = doc["day"]
    if day is not None and not _is_day(day):
        raise BadState("no day")
    if not isinstance(doc["servers"], dict) or (doc["servers"] and day is None):
        raise BadState("servers")
    for k, e in doc["servers"].items():
        if not (
            KEY.fullmatch(k)
            and isinstance(e, list)
            and len(e) == 2
            and _is_day(e[0])
            and e[0] <= day
            and isinstance(e[1], str)
            and re.fullmatch(r"[01?-]{1,%d}" % DAYS, e[1])
            and len(e[1]) == min(DAYS, _days(e[0], day) + 1)
        ):
            raise BadState("an address entry of the wrong shape")
    if not (isinstance(doc["wait"], dict) and all(isinstance(h, str) and TL._is_ts(t) for h, t in doc["wait"].items())):
        raise BadState("a host wait of the wrong shape")
    if not (
        isinstance(doc["rates"], list)
        and all(
            isinstance(r, list) and len(r) == 2 and _is_day(r[0]) and isinstance(r[1], (int, float)) and 0 <= r[1] <= 1
            for r in doc["rates"]
        )
    ):
        raise BadState("rates of the wrong shape")
    if not (
        isinstance(doc["used"], dict)
        and all(isinstance(d, str) and type(n) is int and n > 0 for d, n in doc["used"].items())
    ):
        raise BadState("request counts of the wrong shape")
    return doc


def load(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return check_state(json.load(f))
    except FileNotFoundError:
        raise
    except (OSError, ValueError, EOFError, zlib.error) as ex:
        raise BadState(f"unreadable: {type(ex).__name__}")


def save(path, doc):
    check_state(doc)
    with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"), sort_keys=True)
    os.replace(path + ".tmp", path)


def record(doc, day, results):
    """The state after `day`, whose results are {key: character}. Days without a run in between are not asked ('-'),
    the window is DAYS calendar days, a second run of one day only fills what the first left open, and an address
    with nothing left in its window is dropped."""
    if doc["day"] and day < doc["day"]:
        raise BadState("a day before the newest one kept")
    step = _days(doc["day"], day) if doc["day"] else 0
    out = {}
    for k in set(doc["servers"]) | set(results):
        first, s = doc["servers"].get(k) or (day, None)
        s = "-" if s is None else s + "-" * min(step, DAYS)
        got = results.get(k, "-")
        if s[-1] == "-" or (s[-1] == "?" and got == "1"):  # a tool list read later that day is an answer
            s = s[:-1] + got
        s = s[-DAYS:]
        if s.strip("-"):
            out[k] = [first, s]
    return dict(doc, day=day, servers=out)


# ------------------------------------------------------------------ the daily run
def known_today(targets, tools, day):
    """{key: '1'} for each address whose tool list was read today with a normal answer: no second visit."""
    out = {}
    for k in targets:
        e = tools["servers"].get(k) or {}
        if e.get("tried_at") == day and (
            e["status"] in ("auth", "private", "busy", "incomplete") if "status" in e else "tools" in e
        ):
            out[k] = "1"
    return out


def set_aside(rounds, rate, before):
    """Whether the day is set aside: our own network failed in two of the reference rounds, or in one while far more
    addresses than usual gave no normal answer. More failures alone never set a day aside: they may be real."""
    bad = sum(1 for ok in rounds if not ok)
    return bad >= 2 or (bad == 1 and unusual(rate, before))


def unusual(rate, before):
    if len(before) < 7:  # nothing to compare with yet
        return False
    usual = statistics.median(before[-7:])
    return rate > 2 * usual and rate >= usual + 0.05


def run(
    registry,
    doc,
    tools,
    budget_s=2700,
    workers=WORKERS,
    send=ask,
    clock=time.time,
    sleep=time.sleep,
    references=references_ok,
    retry_after=RETRY_AFTER,
    keep=None,
):
    """(state after today, figures of the run). keep(state) puts a state on its branch and says whether it is there. It
    is called before the first request, with every address about to be asked already marked as asked, and again before
    the second attempts: a run that is cut off leaves days that are not counted, never a second visit."""
    start = clock()
    now, day = TL.now_ts(start), TL.now_ts(start)[:10]
    stop = min(start + budget_s, TL._midnight(start) - TL.STOP_EARLY)
    tg = TL.targets(registry)
    results = known_today(tg, tools, day)
    reused = len(results)
    wait = {h: t for h, t in doc["wait"].items() if t > now}
    for h, t in tools["hosts"].items():
        if t > now:
            wait[h] = max(t, wait.get(h, ""))
    # hosts that may have asked us to wait without our knowing (tool_list.begin()), until released by hand
    held = set(tools.get("held") or ()) | set((tools.get("open") or {}).get("hosts") or ())
    done = {k for k, (_, s) in doc["servers"].items() if doc["day"] == day and s[-1] != "-"}
    lock, seen, tried = threading.Lock(), {}, {}
    asking, lost = {}, set()  # {address being asked: since when}, and the addresses whose attempt never ended
    used = dict(doc["used"]) if doc["day"] == day else {}  # requests per owner domain today, in every run of the day
    rounds = [within(STUCK, references)]

    def group(keys):
        by = {}
        for k in keys:
            by.setdefault(tg[k]["host"], []).append(k)
        return list(by.values())

    def give_up(k):
        """An attempt took longer than STUCK: unknown today. Its host may have asked us to wait, unseen: a day's rest."""
        if k not in lost:
            lost.add(k)
            wait[tg[k]["host"]] = max(wait.get(tg[k]["host"], ""), TL.now_ts(clock() + 86400))

    def host_run(keys, earlier):
        for k in keys:
            t = tg[k]
            if earlier:  # the second attempt waits its time after the first
                while (left := tried[k] + retry_after - clock()) > 0 and clock() < stop:
                    sleep(min(left, 5))
                if left > 0:
                    return  # the run ends before the second attempt is due
            with lock:
                n = used.get(t["domain"], 0)
                if clock() > stop or n + COST > TL.DOMAIN_REQUESTS or t["host"] in wait or t["host"] in held:
                    return
                used[t["domain"]] = n + COST
                asking[k] = clock()
            r, what, waits = probe(t["url"], earlier, send)
            with lock:
                since = asking.pop(k, None)
                if since is None or clock() - since > STUCK:  # too late, whether or not the run has gone on without it
                    give_up(k)
                    return
                tried[k] = clock()
                seen.setdefault(k, []).append((r, what))
                for after in waits:
                    wait[t["host"]] = max(wait.get(t["host"], ""), TL.retry_until(after, clock()))

    def sweep(keys, earlier):
        """Ask every host. An attempt that never ends holds up only its own host: once nothing else is left, the run goes
        on without it."""
        todo, errors = queue.SimpleQueue(), []
        for g in group(keys):
            todo.put(g)

        def work():
            try:
                while not errors:
                    host_run(todo.get_nowait(), earlier)
            except queue.Empty:
                pass  # ignore: every host has been taken
            except Exception as ex:
                errors.append(ex)

        threads = [threading.Thread(target=work, daemon=True) for _ in range(min(workers, todo.qsize()))]
        for t in threads:
            t.start()
        while alive := [t for t in threads if t.is_alive()]:
            alive[0].join(1)
            with lock:
                stuck = [k for k, since in asking.items() if clock() - since > STUCK]
                if len(stuck) < len(alive):
                    continue
                for k in stuck:
                    del asking[k]
                    give_up(k)
            frame = sys._current_frames().get(alive[0].ident)
            print(f"{len(stuck)} attempts never ended. The first one is at:", file=sys.stderr)
            print("".join(traceback.format_stack(frame)) if frame else "(it has just ended)", file=sys.stderr)
            break
        if errors:
            raise errors[0]

    first = sorted(
        (k for k in tg if k not in results and k not in done),
        key=lambda k: ((doc["servers"].get(k) or ("", ""))[1][-1:] not in ("-", ""), k),
    )

    def kept(marks, counts, about):
        """Keep a state in case the run is cut off. Any host about to be asked may then have asked us to wait unseen, so
        in that state each is left alone for a day; the state kept at the end has only the real waits and the hosts of
        attempts that never ended."""
        rest = TL.now_ts(clock() + 86400)
        unseen = {tg[k]["host"]: rest for k in about}
        if keep and not keep(
            dict(
                record(doc, day, marks),
                used=counts,
                wait={h: max(wait.get(h, ""), unseen.get(h, "")) for h in {*wait, *unseen}},
            )
        ):
            raise BadState("the state could not be kept: nobody is asked")

    most = dict(used)
    for k in first:
        most[tg[k]["domain"]] = min(TL.DOMAIN_REQUESTS, most.get(tg[k]["domain"], 0) + 2 * COST)
    kept({**dict.fromkeys(first, "?"), **results}, most, first)
    sweep(first, False)
    at_first = clock() - start
    rounds.append(within(STUCK, references))
    again = sorted((k for k, v in seen.items() if v[0][0] != "1" and v[0][1] != "403"), key=lambda k: tried[k])
    kept({**dict.fromkeys([*seen, *lost], "?"), **results}, most, again)
    sweep(again, True)
    rounds.append(within(STUCK, references))
    results.update(dict.fromkeys(lost, "?"))
    for k, v in seen.items():
        if k in lost:
            continue
        if v[0][0] == "1" or v[0][1] == "403":
            results[k] = v[0][0]
        else:  # two failures are a failure; one failure alone, or beside an answer that does not say, is not
            a, b = v[0][0], v[1][0] if len(v) > 1 else "?"
            results[k] = "1" if b == "1" else "0" if (a, b) == ("0", "0") else "?"
    out = record(doc, day, results)
    counted = [s[-1] for _, s in out["servers"].values() if s[-1] in "01"]  # the whole day, earlier runs of it included
    rate = round(counted.count("0") / len(counted), 4) if counted else 0
    before = [r for d, r in doc["rates"] if d != day]
    aside = set_aside(rounds, rate, before)
    if aside:
        out = record(doc, day, dict.fromkeys(results, "?"))
    out["wait"], out["used"] = wait, used
    out["rates"] = ([r for r in doc["rates"] if r[0] != day] + ([] if aside or not counted else [[day, rate]]))[-DAYS:]
    tally = {}
    for v in seen.values():
        k = " then ".join(what for _, what in v)
        tally[k] = tally.get(k, 0) + 1
    figures = {
        "addresses": len(tg),
        "reused": reused,
        "asked": len(seen),
        "asked_twice": sum(1 for v in seen.values() if len(v) > 1),
        "never_ended": len(lost),
        "not_asked": len(tg) - len(done | set(results) | set(seen)),
        "results": {c: list(results.values()).count(c) for c in "10?"},
        "rate": rate,
        "unusual": unusual(rate, before),
        "references": rounds,
        "set_aside": aside,
        "seconds_first": round(at_first),
        "seconds": round(clock() - start),
        "answers": dict(sorted(tally.items(), key=lambda x: -x[1])[:40]),
    }
    return out, figures


# ------------------------------------------------------------------ what a server page and check_mcp show
def fact(remote, state, name, today=None):
    """The answers fact for one remote way to install of the entry `name`, or None. checked and answered count the UTC
    days of the last 30 that gave a clear result."""
    u = TL.readable(remote, name)
    e = u and isinstance(state, dict) and (state.get("servers") or {}).get(TL.key_of(u))
    today = max(today or "", state["day"]) if e else None
    if not e or _days(state["day"], today) > STALE:
        return None
    (first, s), oldest = e, _back(today, DAYS - 1)
    marks = [
        (d, c)
        for d, c in ((_back(state["day"], len(s) - 1 - i), c) for i, c in enumerate(s))
        if c in "01" and d >= oldest
    ]
    if not marks:
        return None
    return {
        "checked": len(marks),
        "answered": sum(1 for _, c in marks if c == "1"),
        "window_days": DAYS,
        "since": marks[0][0],
        "full_window": first <= oldest,
        "last_checked": marks[-1][0],
        "last_answered": marks[-1][1] == "1",
    }


def line(f, T, esc):
    """The one line of the server page's network address group."""
    n, k, day = f["checked"], f["answered"], esc(f["last_checked"])
    last = (
        T(f"Last checked {day}: it answered normally.", f"最近一次检测是 {day}，有正常回应。")
        if f["last_answered"]
        else T(f"Last checked {day}: no normal answer.", f"最近一次检测是 {day}，没有收到正常回应。")
    )
    if n < ENOUGH:
        return last
    if f["full_window"]:
        head = T(
            f"<b>Answered normally in {k} of {n} daily checks over the past 30 days.</b> ",
            f"<b>近 30 天检测了 {n} 次，{k} 次有正常回应。</b>",
        )
    else:
        since = esc(f["since"])
        head = T(
            f"<b>Answered normally in {k} of {n} daily checks since {since}.</b> ",
            f"<b>从 {since} 开始检测了 {n} 次，{k} 次有正常回应。</b>",
        )
    note = (
        T(" It may be offline, or it may not accept our checks.", "它可能停用了，也可能不接受我们的检测。")
        if k == 0
        else ""
    )
    return head + last + note


NOTE = (
    "Network addresses are checked once a day. A request to sign in or pay first counts as a normal answer. It does not show that every tool works.",
    "网络地址每天检测一次，要求先登录或付款也算正常回应。检测结果不代表每个工具都能用。",
)


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    try:
        if a[:1] == ["check"]:
            reg = json.load(open(a[1], encoding="utf-8"))
            reg = reg if isinstance(reg, list) else reg.get("servers", reg)
            tools_ = TL.load_state(opt("--tools"), TL.now_ts())  # without it, nobody knows which hosts asked us to wait
            state = load(a[2]) if os.path.exists(a[2]) else empty()

            def keep_(doc):
                """Put the state on its branch (SCRIPT STATE BASE uptime prints the new commit); the base moves with it."""
                import subprocess

                save(a[2], doc)
                with open(opt("--base-file"), encoding="utf-8") as f:
                    base = f.read().strip()
                k = subprocess.run([opt("--keep"), a[2], base, "uptime"], capture_output=True, text=True)
                if k.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", k.stdout.strip()):
                    print(k.stderr, file=sys.stderr)
                    return False
                with open(opt("--base-file"), "w", encoding="utf-8") as f:
                    f.write(k.stdout.strip())
                return True

            state, figures_ = run(
                reg,
                state,
                tools_,
                budget_s=int(opt("--budget-minutes") or 45) * 60,
                keep=keep_ if opt("--keep") else None,
            )
            save(a[2], state)
            if opt("--keep") and not keep_(state):
                raise BadState("today's record could not be kept")
            print(json.dumps(figures_, indent=1))
            if figures_["unusual"] or figures_["set_aside"]:
                print(
                    "::warning::Far more addresses than usual gave no normal answer"
                    if not figures_["set_aside"]
                    else "::warning::Our own network had trouble: today is not counted for any address"
                )
        elif a[:1] == ["valid"]:
            load(a[1])
        else:
            raise SystemExit("usage: uptime.py check|valid ...")
    except (BadState, FileNotFoundError) as ex:
        raise SystemExit(f"uptime state: {ex}")
