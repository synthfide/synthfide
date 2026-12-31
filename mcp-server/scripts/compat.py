"""Check the built package offline or the published service with the official Python client."""

import asyncio
import json
import sys
import threading
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[1]
GROUPS = json.loads((ROOT.parent / "mcp-score/trials/tasks.json").read_text(encoding="utf-8"))
HOST = "https://mcp.synthfide.com"
UA = {"User-Agent": "synthfide-compat"}  # the usage page never counts these as people's calls


def validate(target, trial):
    if not trial:
        raise ValueError("Not verified / 未验证")
    latest = trial["latest"]
    day = date.fromisoformat(latest["date"])
    if not 0 <= (datetime.now(timezone.utc).date() - day).days <= 2:
        raise ValueError(f"Check the exercise date / 请核对练习日期 {day}")
    ids = [t["id"] for t in GROUPS[target]["tasks"]]
    if any([r["id"] for r in latest[key]] != ids for key in ("tasks", "results")) or any(
        r["at"][:10] != day.isoformat()
        or ((r["attempted"] or "completed_at" in r) and r["completed_at"][:10] != day.isoformat())
        for r in latest["results"]
    ):
        raise ValueError("Exercise IDs or dates differ / 练习编号或日期不一致")


async def check(streams, sources):
    errors = []
    async with ClientSession(*streams[:2]) as session:
        await session.initialize()
        await session.list_tools()
        for target in GROUPS:
            result = await session.call_tool("check_mcp", {"target": target, "lang": "zh"})
            data = result.structuredContent
            if result.isError or not data or data.get("name") != target:
                errors.append(f"{target} · check_mcp · Lookup failed / 查询失败")
                data = {}
            values = {name: results[target] for name, results in sources.items()}
            values["check_mcp"] = data.get("trial")
            for name, value in values.items():
                try:
                    validate(target, value)
                except (ValueError, TypeError, KeyError) as exc:
                    errors.append(f"{name} · {target} · {exc}")
                else:
                    print(target, name, value["latest"]["date"])
            if any(value != values["check_mcp"] for value in values.values()):
                errors.append(f"{target} · Public exercises differ / 公开练习结果不一致")
    return errors


async def published():
    sources = {"site": {}, "/check": {}}
    async with httpx.AsyncClient(timeout=20, headers=UA) as client:
        for target in GROUPS:
            for name, url in (("site", f"https://synthfide.com/mcp/api/{target}.json"), ("/check", HOST + "/check")):
                try:
                    response = await client.get(url, params={"target": target} if name == "/check" else None)
                    data = response.raise_for_status().json()
                    sources[name][target] = data.get("trial") if data.get("name") == target else None
                except (httpx.HTTPError, ValueError) as exc:
                    print(target, name, exc, file=sys.stderr)
                    sources[name][target] = None
    async with httpx.AsyncClient(timeout=30, headers=UA, follow_redirects=True) as client:
        async with streamable_http_client(HOST + "/mcp", http_client=client) as streams:
            return await check(streams, sources)


async def offline():
    day = datetime.now(timezone.utc).date().isoformat()
    at = day + "T00:00:00Z"
    expected = {}
    for target, group in GROUPS.items():
        results = [
            dict(
                id=t["id"],
                at=at,
                completed_at=at,
                ms=5,
                attempted=True,
                stopped_at="tools/call",
                status="use_failed",
                reason={"en": "The tool reported an error.", "zh": "工具返回错误。"},
            )
            for t in group["tasks"]
        ]
        latest = dict(group, date=day, listed=True, connected=True, list_at=at, list_ms=5, results=results)
        expected[target] = {"latest": latest, "last_7d": [latest]}
    shard = {
        "k": {"name:" + t: [t] for t in GROUPS},
        "s": {t: [t, 80, True, "remote", "active", None, "Docs"] for t in GROUPS},
    }

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            if "/find/" in self.path:
                data = shard
            else:
                target = self.path.removeprefix("/api/").removesuffix(".json")
                if target not in expected:
                    return self.send_error(404)
                data = {"name": target, "score": 80, "trial": expected[target]}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{site.server_port}"
        params = StdioServerParameters(
            command="node",
            args=[str(ROOT / "dist/index.js"), "--read-only"],
            env={"SYNTHFIDE_API_BASE": base, "SYNTHFIDE_LOOKUP_BASE": base},
        )
        try:
            async with stdio_client(params) as streams:
                return await check(streams, {"site": expected})
        finally:
            site.shutdown()


if __name__ == "__main__":
    errors = asyncio.run(published() if sys.argv[1:] == ["--live"] else offline())
    if errors:
        raise SystemExit("\n".join(errors))
