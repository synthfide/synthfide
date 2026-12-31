"""Fixed public documentation exercises for the daily scan."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import re
import socket
import ssl
import time
from datetime import date, datetime, timedelta, timezone
from functools import partial
from html import escape
from pathlib import Path

import tool_list as TL

WORDING = json.loads((Path(__file__).resolve().parents[1] / "wording.json").read_text(encoding="utf-8"))

# No value from a lookup, server response or Registry entry selects a destination or a tool.
ALLOWED = {
    "com.microsoft/microsoft-learn-mcp": ("https://learn.microsoft.com/api/mcp", "microsoft_docs_fetch"),
    "com.cloudflare.mcp/mcp": ("https://docs.mcp.cloudflare.com/mcp", "search_cloudflare_documentation"),
    "dev.svelte/mcp": ("https://mcp.svelte.dev/mcp", "get-documentation"),
}
LABELS = {
    "connection_failed": ("Connection failed", "连接失败"),
    "use_failed": ("Tool call failed", "使用失败"),
    "wrong_answer": WORDING["outcomes"]["wrong_answer"],
    "passed": ("Passed", "通过"),
}


def exercises():
    data = json.loads(Path(__file__).with_name("tasks.json").read_text(encoding="utf-8"))
    if data.keys() != ALLOWED.keys():
        raise ValueError("Unexpected trial servers")
    ids = set()
    for name, group in data.items():
        if (group["endpoint"], group["tool"]) != ALLOWED[name] or not 2 <= len(group["tasks"]) <= 3:
            raise ValueError(name)
        for t in group["tasks"]:
            if (
                not t["id"]
                or t["id"] in ids
                or not t["en"]
                or not t["zh"]
                or not isinstance(t["contains_all"], list)
                or not t["contains_all"]
                or not all(isinstance(s, str) and s.strip() for s in t["contains_all"])
                or not all(isinstance(s, str) and 0 < len(s) <= 256 for s in t["input"].values())
            ):
                raise ValueError(name)
            ids.add(t["id"])
            if group["tool"] == "microsoft_docs_fetch":
                if t["input"] not in [
                    {"url": "https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-" + cmd}
                    for cmd in ("build", "test")
                ]:
                    raise ValueError(t["id"])
            elif set(t["input"]) != ({"query"} if group["tool"] == "search_cloudflare_documentation" else {"section"}):
                raise ValueError(t["id"])
    return data


REQUEST_SECONDS = 15
NOT_VERIFIED = ("Not verified", "未验证")
STEPS = {
    "initialize": ("starting the connection", "建立连接"),
    "notifications/initialized": ("confirming the connection", "确认连接"),
    "tools/list": ("reading the tool list", "读取工具清单"),
    "read_only": ("checking whether the tool only reads data", "核对只读标记"),
    "retry_after": ("waiting to try again", "等待稍后重试"),
    "connect": ("connecting to the tool", "连接工具"),
    "previous_call": ("waiting for the previous call", "上一题调用"),
    "tools/call": ("calling the tool", "调用工具"),
    "answer": ("checking the answer", "核对回答"),
}


def _reason(en, zh):
    return {"en": en, "zh": zh}


CONNECT_REASONS = {
    TL.NonPublicAddress: _reason(
        "The address was not public, so we stopped before connecting.", "解析到的地址不属于公网，已在连接前停止。"
    ),
    socket.gaierror: _reason("We could not find the server address.", "未能查到服务器地址。"),
    ConnectionRefusedError: _reason("The server refused the connection.", "服务器拒绝连接。"),
    ssl.SSLCertVerificationError: _reason("We could not verify the server certificate.", "未能验证服务器证书。"),
    ssl.SSLError: _reason("The TLS handshake failed.", "TLS 握手失败。"),
    TimeoutError: _reason("The connection timed out.", "连接超时。"),
}
INCOMPLETE = _reason("No complete reply arrived.", "没有收到完整回复。")
DAY_ENDED = _reason("The UTC date changed, so we stopped this run.", "UTC 日期已变更，本轮练习已停止。")
NO_REPLY_BY_MIDNIGHT = _reason(
    "The request was sent, but no reply arrived by the end of the UTC day.",
    "请求已发出，到 UTC 当天截止时间仍未收到回答。",
)


class _DayEnded(Exception):
    """Stop the whole run when a request hits or crosses UTC midnight."""

    def __init__(self, method, *, sent=False):
        super().__init__(method)
        self.sent = sent


def _request(send, group, headers, method, rid=None, params=None, *, day):
    msg = {"jsonrpc": "2.0", "method": method}
    if rid is not None:
        msg.update(id=rid, params=params)
    body = json.dumps(msg).encode()
    now = time.time()
    if TL.now_ts(now)[:10] != day:
        raise _DayEnded(method)
    midnight = TL._midnight(now)
    deadline = min(now + REQUEST_SECONDS, midnight)
    try:
        answer = send(group["endpoint"], headers, body, deadline=deadline)
    except OSError as exc:
        error = exc.error if isinstance(exc, TL.RequestError) else exc
        sent = isinstance(exc, TL.RequestError) and exc.sent
        if TL.now_ts()[:10] != day or (deadline == midnight and isinstance(error, TimeoutError)):
            raise _DayEnded(method, sent=sent) from exc
        if not sent:
            reason = next(
                (v for k, v in CONNECT_REASONS.items() if isinstance(error, k)),
                _reason("We could not connect to the tool.", "未能连接到工具。"),
            )
        elif isinstance(error, TimeoutError):
            reason = _reason("We timed out waiting for a reply.", "等待回复超时。")
        elif isinstance(error, OSError):
            reason = _reason("The connection closed before the reply was complete.", "收到完整回复前连接中断。")
        else:
            reason = INCOMPLETE
        return None, reason, sent
    if answer is None:
        return None, INCOMPLETE, False
    if answer.status != (202 if rid is None else 200):
        code = answer.status
        return answer, _reason(f"The server returned HTTP {code}.", f"服务器返回 HTTP {code}。"), True
    return answer, None, True


def _wait(answer):
    return answer is not None and (answer.status == 429 or "retry-after" in answer.headers)


WAIT = _reason("The server asked us to try again later.", "服务器要求稍后重试。")
PENDING = _reason("We could not confirm when to try again.", "暂时无法确认何时能再次访问。")
INVALID = _reason("The reply had an unexpected format.", "回复格式与要求不符。")
PRIVATE = _reason("The reply was marked private.", "服务器将回复标为非公开。")


def _result(answer, rid):
    msg = TL._json(answer)
    if not msg or msg.get("jsonrpc") != "2.0" or not TL._same_id(msg.get("id"), rid):
        return None, INVALID
    if "error" in msg:
        return None, _reason("The server reported an error.", "服务器返回错误。")
    if TL._private(msg):
        return None, PRIVATE
    result = msg.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("_meta", {}), dict):
        return None, INVALID
    return result, None


def _prepare(request, group, run):
    headers = {}
    answer, reason, _ = request(
        headers, "initialize", 1, {"protocolVersion": TL.LEGACY[0], "capabilities": {}, "clientInfo": TL.CLIENT}
    )
    if reason or _wait(answer):
        return None, "initialize", reason or WAIT
    result, reason = _result(answer, 1)
    if reason:
        return None, "initialize", reason
    version, info = result.get("protocolVersion"), result.get("serverInfo")
    if version not in TL.AGREED:
        return (
            None,
            "initialize",
            _reason("We could not agree on a connection version.", "双方未能选定共同支持的连接版本。"),
        )
    if not isinstance(info, dict) or not all(isinstance(info.get(k), str) for k in ("name", "version")):
        return None, "initialize", INVALID
    capabilities = result.get("capabilities")
    if not isinstance(capabilities, dict) or not isinstance(capabilities.get("tools"), dict):
        return None, "initialize", _reason("The server did not offer tools.", "服务器没有声明提供工具。")
    headers = {"MCP-Protocol-Version": version}
    sid = answer.headers.get("mcp-session-id")
    if sid is not None:
        if not TL.valid_session_id(sid):
            return None, "initialize", _reason("The connection ID was invalid.", "服务器给出的连接标识无效。")
        headers["Mcp-Session-Id"] = sid

    step = "notifications/initialized"
    answer, reason, _ = request(headers, step)
    if reason or _wait(answer) or answer.body != b"":
        return None, step, reason or (WAIT if _wait(answer) else INVALID)

    run["list_at"] = TL.now_ts()
    start = time.monotonic()
    answer, reason, sent = request(headers, "tools/list", 2, {})
    if sent:
        run["list_ms"] = round((time.monotonic() - start) * 1000)
    if reason:
        return None, "tools/list", reason
    try:
        tools, cursor = TL._page(answer, 2, "legacy")
    except TL.Stop:
        _, reason = _result(answer, 2)
        return None, "tools/list", reason or INVALID
    if any(not isinstance(t, dict) or not isinstance(t.get("name"), str) for t in tools):
        return None, "tools/list", INVALID
    listed = [t for t in tools if t["name"] == group["tool"]]
    run.update(connected=True, listed=True if listed else (None if cursor else False))
    if _wait(answer):
        return None, "tools/list", WAIT
    if not listed:
        if cursor:
            return (
                None,
                "tools/list",
                _reason("The tool was absent from the first page.", "清单第一页没有列出这个工具。"),
            )
        if not tools:
            return None, "tools/list", _reason("The tool list was empty.", "工具清单为空。")
        return None, "tools/list", _reason("The list did not include this tool.", "清单里没有这个工具。")
    if len(listed) != 1:
        return None, "tools/list", _reason("The list repeated this tool name.", "清单里有多个同名工具。")
    marks = listed[0].get("annotations")
    if not isinstance(marks, dict) or marks.get("readOnlyHint") is not True:
        return None, "read_only", _reason("The tool was not marked read-only.", "工具没有标明只读。")
    if marks.get("destructiveHint", False) is not False:
        return None, "read_only", _reason("The tool may overwrite or delete data.", "工具可能覆盖或删除数据。")
    return headers, None, None


def _base64(value):
    if not isinstance(value, str):
        return False
    data = re.sub(r"[ \t\r\n\f]", "", value)
    return (
        re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", data) is not None
        and len(data.rstrip("=")) % 4 != 1
        and ("=" not in data or len(data) % 4 == 0)
    )


def _valid_block(block):
    """Check the required fields without opening resources or decoding attachments."""
    if not isinstance(block, dict) or not isinstance(block.get("_meta", {}), dict):
        return False
    marks = block.get("annotations", {})
    if not isinstance(marks, dict):
        return False
    audience, priority = marks.get("audience", []), marks.get("priority", 0)
    if (
        not isinstance(audience, list)
        or any(role not in ("user", "assistant") for role in audience)
        or type(priority) not in (int, float)
        or not 0 <= priority <= 1
    ):
        return False
    if "lastModified" in marks:
        try:
            if datetime.fromisoformat(marks["lastModified"]).tzinfo is None:
                return False
        except (TypeError, ValueError):
            return False
    kind = block.get("type")
    if kind == "text":
        return isinstance(block.get("text"), str)
    if kind in ("image", "audio"):
        return isinstance(block.get("mimeType"), str) and _base64(block.get("data"))
    if kind == "resource_link":
        return (
            all(isinstance(block.get(k), str) for k in ("uri", "name"))
            and all(isinstance(block.get(k, ""), str) for k in ("mimeType", "title", "description"))
            and type(block.get("size", 0)) in (int, float)
        )
    if kind == "resource":
        resource = block.get("resource")
        return (
            isinstance(resource, dict)
            and isinstance(resource.get("uri"), str)
            and isinstance(resource.get("mimeType", ""), str)
            and isinstance(resource.get("_meta", {}), dict)
            and (isinstance(resource.get("text"), str) or _base64(resource.get("blob")))
        )
    return False


def _judge(answer, rid, task):
    result, reason = _result(answer, rid)
    if reason:
        return "use_failed", reason
    if result.get("isError") is True:
        return "use_failed", _reason("The tool reported an error.", "工具返回错误。")
    parts = result.get("content")
    if (
        result.get("isError", False) is not False
        or not isinstance(result.get("structuredContent", {}), dict)
        or not isinstance(parts, list)
        or not all(_valid_block(p) for p in parts)
    ):
        return "use_failed", INVALID
    texts = [p["text"] for p in parts if p["type"] == "text"]
    missing = [s for s in task["contains_all"] if not any(s in text for text in texts)]
    if missing:
        return "wrong_answer", _reason(
            "The answer was missing “" + "”, “".join(missing) + "”.", "回答缺少原文“" + "”、“".join(missing) + "”。"
        )
    return "passed", _reason("The answer contained every required phrase.", "回答原样包含了所有必需内容。")


def _waits(path):
    if not path or not path.exists():
        return {}
    state = json.loads(path.read_bytes())

    def valid(value):
        return TL._is_ts(value) or (
            isinstance(value, dict)
            and set(value) == {"run", "attempt"}
            and all(type(v) is int and v >= 0 for v in value.values())
        )

    if not isinstance(state, dict) or not all(valid(v) for v in state.values()):
        raise ValueError("Invalid waiting times / 等待时间有误")
    return state


def _write(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, sort_keys=True) + "\n", encoding="ascii")
    temp.replace(path)


def _keep(path, state):
    _write(path, state)
    if os.environ.get("TRIAL_KEEP"):
        subprocess.run([shutil.which("bash") or "bash", os.environ["TRIAL_KEEP"]], check=True, stdout=sys.stderr)


def _recover(host, pending):
    if not os.environ.get("TRIAL_RECEIPTS") or not all(pending.values()):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(
                ["gh", "run", "download", str(pending["run"]), "-n", f"trial-waits-{pending['attempt']}", "-D", tmp],
                check=True,
                stdout=sys.stderr,
            )
            receipt = json.loads(Path(tmp, host + ".json").read_bytes())
            if receipt.get("source") == pending and receipt.get("host") == host and TL._is_ts(receipt.get("until")):
                return receipt["until"]
        except (OSError, ValueError, AttributeError, subprocess.CalledProcessError):
            pass
    return None


def run(send=None, *, day=None, wait_file=None):
    """One list per server, then at most one call per task. Never store response text or session IDs."""
    groups = exercises()
    if wait_file is None and send is None:
        wait_file = Path(os.environ.get("TRIAL_WAIT_FILE", "data/trial-waits.json"))
    waits = _waits(wait_file)
    now = time.time()
    if send is None:
        # A pinned scan cannot use tomorrow's results. An unpinned run can wait.
        remaining = TL._midnight(now) - now
        requests = sum(3 + len(g["tasks"]) for g in groups.values())
        if day is not None and TL.now_ts(now)[:10] != day:
            return {}
        if remaining <= REQUEST_SECONDS * (requests + 1):
            if day is not None:
                return {}
            time.sleep(remaining)
            now = time.time()
        send = partial(TL.post, raise_errors=True)
    if day is None:
        day = TL.now_ts(now)[:10]
    source = {"run": int(os.getenv("GITHUB_RUN_ID", "0")), "attempt": int(os.getenv("GITHUB_RUN_ATTEMPT", "0"))}

    def receipt(host, until):
        if os.environ.get("TRIAL_RECEIPTS"):
            _write(Path(os.environ["TRIAL_RECEIPTS"], host + ".json"), {"host": host, "source": source, "until": until})

    def guarded(endpoint, *args, **kwargs):
        answer = send(endpoint, *args, **kwargs)
        if _wait(answer) and wait_file:
            host = urlsplit(endpoint).hostname
            waits[host] = TL.retry_until(answer.headers.get("retry-after"))
            try:
                receipt(host, waits[host])
                _keep(wait_file, waits)
            except OSError as exc:
                # _request handles transport errors. A storage error must stop the run.
                raise RuntimeError("Waiting time not saved / 未能保存等待期限") from exc
        return answer

    runs = {}
    stopped = False
    for name, group in groups.items():
        run = runs[name] = {
            **group,
            "connected": False,
            "list_at": None,
            "list_ms": None,
            "listed": None,
            "results": [],
        }
        step = "initialize"
        reason = DAY_ENDED
        host = urlsplit(group["endpoint"]).hostname
        if isinstance(waits.get(host), dict):
            recovered = _recover(host, waits[host])
            if recovered:
                waits[host] = recovered
                _keep(wait_file, waits)
        if isinstance(waits.get(host), dict):
            step, reason = "retry_after", PENDING
        elif waits.get(host, "") > TL.now_ts():
            step, reason = "retry_after", WAIT
        elif not stopped:
            # A lost response can contain an arbitrarily long Retry-After.
            if wait_file:
                waits[host] = source
                _keep(wait_file, waits)
            try:
                request = partial(_request, guarded, group, day=day)
                run["results"].extend(_results(request, group, run))
            except _DayEnded as exc:
                stopped = True
                step = str(exc)
            if wait_file and waits[host] == source:
                receipt(host, TL.now_ts())
                del waits[host]
                _keep(wait_file, waits)
            if not stopped:
                continue
        for task in group["tasks"][len(run["results"]) :]:
            run["results"].append(
                {
                    "id": task["id"],
                    "at": TL.now_ts(),
                    "attempted": False,
                    "status": None,
                    "stopped_at": step,
                    "reason": reason,
                }
            )
    return runs


def _results(request, group, run):
    """Yield each finished question so a date change preserves earlier attempts."""
    headers, step, reason = _prepare(request, group, run)
    for rid, task in enumerate(group["tasks"], 3):
        row = {"id": task["id"], "at": TL.now_ts(), "attempted": False}
        if step:
            failed = not run["connected"] or step == "connect"
            row.update(status="connection_failed" if failed else None, stopped_at=step, reason=reason)
            yield row
            continue
        start = time.monotonic()
        params = {"name": group["tool"], "arguments": task["input"]}
        try:
            answer, error, attempted = request(headers, "tools/call", rid, params)
        except _DayEnded as exc:
            if exc.sent:
                row.update(
                    completed_at=TL.now_ts(),
                    attempted=True,
                    status="use_failed",
                    stopped_at="tools/call",
                    reason=NO_REPLY_BY_MIDNIGHT,
                    ms=round((time.monotonic() - start) * 1000),
                )
                yield row
            raise
        row.update(completed_at=TL.now_ts(), attempted=attempted)
        if not attempted:
            step, reason = "connect", error
            row.update(status="connection_failed", stopped_at=step, reason=reason)
            yield row
            continue
        row["ms"] = round((time.monotonic() - start) * 1000)
        status, detail = ("use_failed", error) if error else _judge(answer, rid, task)
        row.update(status=status, reason=detail)
        if status != "passed":
            row["stopped_at"] = "answer" if status == "wrong_answer" else "tools/call"
        yield row
        if _wait(answer):
            step, reason = "retry_after", WAIT
        elif answer is None or answer.status in (401, 403, 404):
            step, reason = "previous_call", detail


def _aligned(group, fixed):
    """Keep evidence only for matching questions, in the order of the fixed catalog."""
    rows = []
    for task in fixed["tasks"]:
        tid = task["id"]
        definitions = [t for t in group.get("tasks", []) if t.get("id") == tid]
        matches = [r for r in group.get("results", []) if r.get("id") == tid]
        if definitions != [task] or len(matches) != 1:
            continue
        row = matches[0]
        reason = row.get("reason")
        if (
            not TL._is_ts(row.get("at"))
            or not isinstance(reason, dict)
            or not all(isinstance(reason.get(k), str) and reason[k] for k in ("en", "zh"))
        ):
            continue
        if row.get("attempted") is True:
            if (
                row.get("status") not in ("passed", "wrong_answer", "use_failed")
                or type(row.get("ms")) is not int
                or row["ms"] < 0
                or not TL._is_ts(row.get("completed_at"))
                or row["at"][:10] != row["completed_at"][:10]
                or row["completed_at"] < row["at"]
                or row.get("stopped_at")
                not in (None, {"wrong_answer": "answer", "use_failed": "tools/call"}.get(row["status"]))
            ):
                continue
        elif (
            row.get("attempted") is False
            and row.get("status") in (None, "connection_failed")
            and row.get("stopped_at") in STEPS
        ):
            row = {k: v for k, v in row.items() if k != "ms"}
        else:
            continue
        rows.append(row)
    list_ms = group.get("list_ms")
    if not TL._is_ts(group.get("list_at")) or type(list_ms) is not int or list_ms < 0:
        list_ms = None
    return {**group, **fixed, "results": rows, "list_ms": list_ms}


def _valid_listing(group):
    if not all(k in group for k in ("connected", "listed", "list_at", "list_ms")):
        return False
    connected, listed = group["connected"], group["listed"]
    at, ms = group["list_at"], group["list_ms"]
    if type(connected) is not bool or (listed is not None and type(listed) is not bool):
        return False
    if at is not None and not TL._is_ts(at):
        return False
    if ms is not None and (at is None or type(ms) is not int or ms < 0):
        return False
    # A failed request can have a duration. A partial list can leave the tool's presence unknown.
    if (connected and ms is None) or (not connected and listed is not None):
        return False
    for row in group.get("results", []):
        stop = row.get("stopped_at")
        if at is not None and isinstance(row.get("at"), str) and row["at"] < at:
            return False  # no question comes before the list it relies on
        if stop == "retry_after":
            # A wait can hold a server before it connects (no list) or after a call there (list kept); no call either way.
            if row.get("attempted") or "completed_at" in row or (at is None and connected):
                return False
            continue
        before_list = stop in ("initialize", "notifications/initialized")
        if before_list != (at is None):
            return False
        if before_list or stop == "tools/list":
            if row.get("attempted") or "completed_at" in row:
                return False
        elif listed is not True:
            return False
    return True


def complete_run(groups):
    """A fresh run includes the fixed questions and one outcome per question, even on connection failure."""
    catalog = exercises()
    if groups.keys() != catalog.keys():
        return False
    for name, group in groups.items():
        if not _valid_listing(group):
            return False
        if len(group["results"]) != len(group["tasks"]) or group != _aligned(group, catalog[name]):
            return False
    return True


def _valid_group(name, group, fixed, day, *, latest):
    if (
        not isinstance(group, dict)
        or ALLOWED[name] != (group.get("endpoint"), group.get("tool"))
        or not all(
            isinstance(group.get(k, []), list) and all(isinstance(v, dict) for v in group.get(k, []))
            for k in ("tasks", "results")
        )
        or not _valid_listing(group)
    ):
        return False
    tasks = group.get("tasks", [])
    rows = group.get("results", [])
    if latest and any(t not in fixed["tasks"] or tasks.count(t) != 1 for t in tasks):
        return False
    if any("stopped_at" in r and (not isinstance(r["stopped_at"], str) or r["stopped_at"] not in STEPS) for r in rows):
        return False
    # Check supplied results independently of missing question definitions.
    evidence = _aligned({**group, **fixed}, fixed)["results"]
    if len(evidence) != len(rows) or any(row not in evidence or "status" not in row for row in rows):
        return False
    if not rows and group["list_at"] is None:
        return True
    from history import _trial_day

    try:
        return _trial_day({name: dict(group, results=rows)}) == day
    except ValueError:
        return False


def reports(days, today=None):
    """The latest run and seven UTC calendar days for the fixed questions."""
    today = today or datetime.now(timezone.utc).date()
    catalog = exercises()
    out = {}
    for day, groups in sorted(days.items(), reverse=True):
        age = (today - date.fromisoformat(day)).days
        if age < 0:
            continue
        for name, group in groups.items():
            if name not in ALLOWED:
                continue
            if not _valid_group(name, group, catalog[name], day, latest=name not in out):
                # An older run cannot stand in for an unconfirmed latest run.
                out.setdefault(name, None)
                continue
            run = dict(_aligned(group, catalog[name]), date=day)
            report = out.setdefault(name, {"latest": run, "last_7d": []})
            if report is not None and age < 7:
                report["last_7d"].append(run)
    return out


def clause(report, lang):
    zh = lang == "zh"
    if not report:
        return ("，" if zh else ", and ") + WORDING["noResults"][zh]
    run = report["latest"]
    results = {r["id"]: r for r in run["results"]}
    answers = []
    for i, task in enumerate(run["tasks"], 1):
        row = results.get(task["id"])
        key = (row["status"] or "skipped") if row else "missing"
        label = WORDING["outcomes"][key][zh]
        subject = "the answer to question" if key == "wrong_answer" else "question"
        answers.append(f"第 {i} 题{label}" if zh else f"{subject} {i} {label}")
    if zh:
        return f"，{run['date']} 的公开练习中，" + "，".join(answers)
    joiner = " and " if len(answers) == 2 else ", and "
    return f", and in the public exercises on {run['date']}, " + ", ".join(answers[:-1]) + joiner + answers[-1]


def _run_html(run, T):
    fixed = next(
        (g for g in exercises().values() if (run["endpoint"], run["tool"]) == (g["endpoint"], g["tool"])), None
    )
    if not fixed or not _valid_listing(run):
        return T(*WORDING["unconfirmed"])
    run = _aligned(run, fixed)
    results = {r["id"]: r for r in run["results"]}
    rows = []
    for t in run["tasks"]:
        r = results.get(t["id"])
        inputs = escape(json.dumps(t["input"], ensure_ascii=False))
        expected = " · ".join(f"<code>{escape(s)}</code>" for s in t["contains_all"])
        if r is None:
            evidence = f"<b>{T(*NOT_VERIFIED)}</b>"
        else:
            step = STEPS.get(r.get("stopped_at"))
            detail = T(escape(r["reason"]["en"]), escape(r["reason"]["zh"]))
            if r["attempted"]:
                label = T(*LABELS[r["status"]])
                if r["status"] != "passed" and step:
                    label += T(f" · Stopped while {step[0]}.", f" · 停在{step[1]}。")
                label += f" · {r['ms']} {T('ms', '毫秒')}"
            else:
                label = T(f"No tool call. Stopped while {step[0]}.", f"没有调用，停在{step[1]}。")
            evidence = f"<b>{label}</b> · {escape(r['at'])}<br>{detail}"
        rows.append(f"""<li>{evidence}
          <br>{escape(t["id"])} · {T(escape(t["en"]), escape(t["zh"]))}
          <details><summary>{T("Repeat this exercise", "自己试一次")}</summary>
          <p>{T("Send to", "发送到")} <code>{escape(run["endpoint"])}</code></p>
          <p>{T("Input", "输入")} <code>{inputs}</code></p>
          <p>{T("The answer must contain all of these exactly", "回答里要原样包含以下所有内容")}<br>{expected}</p></details></li>""")
    connected = (
        T("Tool list read", "已读到工具清单") if run["connected"] else T("Tool list unavailable", "未读到工具清单")
    )
    listed = (
        T(*WORDING["listingUnknown"])
        if run["listed"] is None
        else T("Server listed this tool", "服务器列出了这个工具")
        if run["listed"]
        else T("Tool absent from the list", "清单里没有这个工具")
    )
    timing = (
        f" · {escape(run['list_at'])} · {run['list_ms']} {T('ms', '毫秒')}"
        if run.get("list_at") and run.get("list_ms") is not None
        else ""
    )
    return (
        f"<h4><code>{escape(run['tool'])}</code> · {escape(run['date'])}</h4>"
        f"<p>{connected} · {listed}{timing}</p><ul>{''.join(rows)}</ul>"
    )


def card_html(report, T, title, *, unconfirmed=False):
    if not report:
        note = WORDING["unconfirmed" if unconfirmed else "waiting"]
        return f'<div class="card before"><h3>{title}</h3><p>{T(*note)}</p></div>'
    earlier = "".join(_run_html(run, T) for run in report["last_7d"][1:])
    if earlier:
        earlier = (
            f"<details><summary>{T('Earlier in the last 7 days', '近 7 天的其他结果')}</summary>{earlier}</details>"
        )
    return f"""<div class="card before" style="overflow-wrap:anywhere"><h3>{title}</h3>
        {_run_html(report["latest"], T)}{earlier}
        <p class="muted">{
        T(
            "Synthfide runs these public exercises separately from user reports and scores.",
            "公开练习由 Synthfide 运行，和使用者回报、透明度分分开记录。",
        )
    }</p></div>"""


def overview(data, names, T):
    cards = []
    for name in ALLOWED:
        title = f'<a href="../s/{escape(name)}/">{escape(name)}</a>' if name in names else escape(name)
        cards.append(card_html(data.get(name), T, title, unconfirmed=name in data and data[name] is None))
    return f"""<section class="early-page"><h1>{T("Try it", "试一试")}</h1>
        <p>{
        T(
            "See how each tool answered a fixed question about public documentation. Times are in UTC.",
            "看看各个工具能否从公开文档中找到指定答案。时间为世界协调时（UTC）。",
        )
    }</p>
        <p>{
        T(
            "Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence.",
            "练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。",
        )
    }</p>
        {"".join(cards)}</section>"""
