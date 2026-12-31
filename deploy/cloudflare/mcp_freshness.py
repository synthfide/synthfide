"""Compare both MCP tools with the Microsoft Learn report. / 用网站的 Microsoft Learn 报告核对两个 MCP 工具。"""

import json
import urllib.request
from datetime import date, datetime, timezone

TARGET = "com.microsoft/microsoft-learn-mcp"
SITE = f"https://synthfide.com/mcp/api/{TARGET}.json"
MCP = "https://mcp.synthfide.com/mcp"
TOOLS = {"check_mcp": "target", "get_mcp_transparency_score": "server"}


def read(url, body=None):
    headers = {"User-Agent": "synthfide-deploy-check", "Accept": "application/json"}
    if body:
        headers.update({"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected redirect / 发生意外跳转")
        return json.load(response)


def lookup(tool):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": {TOOLS[tool]: TARGET, "lang": "en"}},
    }
    reply = read(MCP, body)
    result = reply["result"]
    if reply["jsonrpc"] != "2.0" or reply["id"] != 1 or "error" in reply or result.get("isError"):
        raise ValueError("Tool call failed / 工具调用失败")
    return result["structuredContent"]


def dates(report):
    if report["name"] != TARGET:
        raise ValueError("Check the server name / 请核对服务器名称")
    checked = report["checked_at"]
    datetime.strptime(checked, "%Y-%m-%dT%H:%M:%SZ")
    latest = (report.get("trial") or {}).get("latest")
    return checked, date.fromisoformat(latest["date"]) if latest else None


def verify():
    reports = {}
    for source in ("site", *TOOLS):
        try:
            report = read(SITE) if source == "site" else lookup(source)
            checked, day = dates(report)
            print(f"{source}  checked_at={checked}  trial.latest.date={day or 'missing / 缺失'}")
            reports[source] = report
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"::error::{source} lookup failed / 查询失败 ({type(exc).__name__})")
    if len(reports) != 1 + len(TOOLS):
        return False
    site = reports["site"]
    _, day = dates(site)
    # Same UTC window as mcp-server/scripts/compat.py. / 与兼容性测试使用相同的 UTC 日期范围。
    if not day or not 0 <= (datetime.now(timezone.utc).date() - day).days <= 2:
        print(
            "::error::Expected exercises from today or the previous two UTC days / 请核对网站最近三个 UTC 日的公开练习"
        )
        return False
    if not site["trial"]["latest"].get("results"):
        print("::error::The website has no exercise results for this date / 网站缺少当天的公开练习结果")
        return False
    ok = True
    notes = [reports[tool].get("trial_note") for tool in TOOLS]
    if not all(isinstance(note, str) and note.strip() for note in notes):
        print("::error::An MCP tool has no exercise note / MCP 工具缺少练习说明")
        ok = False
    elif len(set(notes)) != 1:
        print("::error::The two MCP tools give different exercise notes / 两个 MCP 工具的练习说明不一致")
        ok = False
    for tool in TOOLS:
        for key in ("checked_at", "trial"):
            if reports[tool].get(key) != site[key]:
                print(f"::error::{TARGET} {tool} {key} differs from the website / 与网站数据不一致")
                ok = False
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if verify() else 1)
