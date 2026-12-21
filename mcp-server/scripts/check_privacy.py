"""Offline inventory. Run with Python 3.11+ at the repository root."""
from pathlib import Path
import argparse
import re
import sqlite3
import tomllib

ROOT = Path(__file__).resolve().parents[2]
CHECKLIST = ROOT / "docs/lookup-privacy.md"
CHECKS = [
    ("Send a unique test phrase in the body of POST /find and through find_tool. Try a match, no match, invalid fields, broken JSON, an oversized body, rate limits and a failed file read. Check each item below for the phrase and its encoded forms as well as the test number. Verify no-store on every /find response and check static file requests and cache keys.",
     "用专用测试短语分别调用 POST /find（只填正文）和 find_tool。测试有匹配、无匹配、字段错误、正文损坏、正文过大、限流和文件读取失败。以下各项同时查测试短语、编码形式和测试编号。核对每个 /find 响应都禁止缓存，并检查静态文件请求和缓存键。"),
    ("Use a dedicated test number and two controlled networks. Record UTC time, release and settings. Send a normal check, a failed confirmation, a malformed body and a controlled database error through POST /agent and check_agent. Never put the number in a URL.",
     "用专用测试编号和两个受控网络，记录世界时间、版本和配置。分别通过 POST /agent 和 check_agent 测试正常查询、确认失败、正文损坏及受控数据库异常。编号只放正文。"),
    ("Inspect deployed Worker settings, invocation logs, traces, sampling, live tails, error reporting and third-party destinations. Search for the test number, encoded forms and request IDs. Check bodies, headers, exception details and response samples.",
     "核对线上 Worker 配置、调用日志、追踪、抽样、实时日志、错误上报和外部接收方。搜索测试编号、编码形式及请求编号，检查正文、请求头、异常细节和响应样本。"),
    ("Check CDN, security events, request filters, rate limits, access logs, exports and origin subrequests. Try joining the number to source IP, network, client, referral or time by request ID and timestamp.",
     "检查 CDN、安全事件、请求过滤、限流、访问日志、导出和回源请求。按请求编号、时间尝试将查询对象与来源地址、网络、客户端或引荐信息关联。"),
    ("Compare D1 schemas and row changes, database query logs and parameters, KV, analytics, caches and feedback before and after each probe. Separate existing public records, consented reports and submissions from checks. Confirm the hourly cleanup and oldest network entry.",
     "逐次对比 D1 表结构及行变化、数据库查询日志和参数、键值存储、统计、缓存和反馈。区分已有公开记录、经同意的回报、提交和查询。核对每小时清理情况及最旧网络记录。"),
    ("List retention, access and deletion settings for backups, point-in-time recovery, exports, incident archives and log receivers. Verify an isolated restore and recheck after expiry. Keep only redacted evidence with operator, time, location, retention and result. Any unexplained join or inaccessible store stays open.",
     "列出备份、按时间恢复、导出、事故存档和日志接收方的保留期、访问权限及删除设置。隔离恢复抽查，到期后复查。证据只留脱敏版，写明执行人、时间、位置、保留期和结果。发现未知关联或无法查看的位置时保持未验证。"),
]


def checklist():
    head = """# Lookup privacy checks / 查询隐私清单

Production unverified / 生产环境未验证

Run `python -X utf8 mcp-server/scripts/check_privacy.py` locally. Use `--write-doc` to regenerate this checklist. Store evidence separately in a restricted location.
本机运行上述命令核对仓库。加上 `--write-doc` 重新生成清单。证据单独存放在受限位置。

POST keeps the number out of the request URL and ordinary URL-based access logs. Bodies and linked events still need live checks. Website GET requests still include the public website in the URL. A rejection cannot remove an address already logged upstream.
POST 让编号避开网址及按网址记录的访问日志。正文和可关联事件仍需线上检查。网站 GET 查询仍会在网址中包含公开网站。上游已经记录的网址无法靠拒绝请求撤回。

"""
    return head + "\n\n".join(f"- [ ] {en}\\\n  {zh}" for en, zh in CHECKS) + "\n"


def inspect(root=ROOT):
    def read(p):
        return (root / p).read_text(encoding="utf-8")
    failures = []

    def check(ok, name):
        print("PASS" if ok else "FAIL", name)
        if not ok:
            failures.append(name)

    cfg = tomllib.loads(read("mcp-server/worker/wrangler.toml"))
    obs = cfg.get("observability", {})
    check(obs.get("enabled") is False and obs.get("logs", {}).get("enabled") is False
          and obs["logs"].get("invocation_logs") is False and obs.get("traces", {}).get("enabled") is False
          and not any(cfg.get(k) for k in ("tail_consumers", "logpush", "analytics_engine_datasets", "env")),
          "Wrangler / invocation logs / sampling / traces / destinations")
    workflow = read(".github/workflows/mcp-worker.yml")
    check(not re.search(r"observability|tail_consumers|logpush|wrangler.*(?:tail|--log-level)|sentry", workflow, re.I),
          "Deployment overrides and log exports")
    exports = []
    pattern = re.compile(r"\bd1\s+(?:export|backup|time-travel)|/d1/database[^\s]*(?:export|backup)|(?:backup|restore).*sf_(?:identities|sites|links|receipts|statements)", re.I)
    for folder, glob in ((".github/workflows", "*.yml"), ("deploy/cloudflare", "*.py"), ("mcp-server/worker", "*.toml")):
        for path in (root / folder).glob(glob):
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if pattern.search(line):
                    exports.append(f"{path.relative_to(root)}:{n}")
    check(not exports, "D1 backup jobs, exports and restores in repository " + ", ".join(exports))
    print("Backup retention for OUTCOMES requires production settings. REVIEWS has its own restore policy.")
    sources = {p.name: p.read_text(encoding="utf-8") for p in (root / "mcp-server/src").glob("*.ts")}
    code = "\n".join(sources.values()) + read("mcp-server/package.json")
    check(not re.search(r"sentry|captureException|opentelemetry|datadog|bugsnag|logrocket|newrelic|writeDataPoint", code, re.I),
          "Error reporting and telemetry dependencies")
    allowed = {'console.error(name === "burst" ? "burst failed" : "minute failed")',
               'console.error("rollup unavailable")', 'console.log("github token revoke: start")',
               'console.log("github token revoke: done")', 'console.error("github token revoke: failed")'}
    unexpected = []
    for name, source in sources.items():
        if name in ("identity-cli.ts", "index.ts"):
            continue
        logs = re.findall(r"console\.\w+\([^;]*?\)", source)
        if logs:
            print(name, logs)
        check_ok = all(item in allowed for item in logs)
        if not check_ok:
            unexpected.append(name)
    check(not unexpected, "Worker log calls (fixed messages only) " + ", ".join(unexpected))
    for name, source in [("browser", read("assets/records.js")), ("CLI and local MCP", sources["identitycheck.ts"])]:
        check(bool(re.search(r'fetch\("https://mcp\.synthfide\.com/agent",\s*\{\s*method:"POST"', source))
              and "/agent?" not in source and "no-store" in source, name+" POST /agent")
    worker = sources["worker.ts"]
    check('p.get("agent")?.startsWith("did:")' in worker and '"cache-control": "no-store"' in worker
          and 'a.agent.startsWith("did:")' in sources["tools.ts"], "GET rejection, no-store and MCP counter bypass")
    route = worker.split('if (path === "/find") {', 1)[1].split('if (path === "/mcp")', 1)[0]
    find = sources["find-tool.ts"]
    check('req.method !== "POST"' in route and "if (url.search)" in route and "readCapped(req," in route
          and "(stats|find)" in worker and "PRIVATE" in worker, "POST /find body only and no-store including errors")
    check(not re.search(r"console\.|\b(?:fetch|count|use|send|put|prepare|writeDataPoint)\(", route + find)
          and "input.need" in find and "findFile" in find, "Find requests use static files without logging or storage calls")
    lookup = sources["records.ts"].split("export async function records(", 1)[1]
    check(not re.search(r"\b(INSERT|UPDATE|DELETE|REPLACE|log|put|send)\b", lookup, re.I)
          and "db.batch(" in lookup, "D1 lookup is a read batch")
    usage = sources["usage.ts"]
    check("KEEP_DAYS = 8" in usage and all("DELETE FROM "+t+" WHERE day <" in usage for t in ("usage_nets","chan_nets"))
          and "7 * * * *" in cfg["triggers"]["crons"], "Network counts / eight-day cleanup schedule")
    tables = {}
    for name in ("schema.sql", "reviews.sql"):
        with sqlite3.connect(":memory:") as db:
            db.executescript(read("mcp-server/worker/"+name))
            for table, in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                cols = {r[1] for r in db.execute("SELECT * FROM pragma_table_info(?)", (table,))}
                tables[table] = cols
                print("D1", table, " ".join(sorted(cols)))
    expected = set("""outcomes decisions budget judged claims places claim_events claim_lock claim_nonce principals
      delegation_events delegation_seen delegation_budget usage usage_nets usage_days chan_nets chan_weeks chan_start
      chan_paused usage_budget stats_token agent_queue agent_submissions nudges nudge_config sf_identities sf_statements
      sf_receipts sf_sites sf_links reviews review_budget""".split())
    check(set(tables) == expected, "D1 table inventory")
    for name, cols in tables.items():
        if name.startswith("sf_") or name in ("usage","usage_nets","chan_nets"):
            forbidden = {"caller","ip","address","query","request","referrer","user_agent","ticket","ticket_id","source","net","network","asn","experience_source"}
            forbidden |= ({"via","m","client_ip","session"} if name.startswith("sf_") else {"agent","subject","url","target","id","card"})
            check(not forbidden.intersection(cols), name+" fields")
    check(not re.search(r"\.put\(|\.writeDataPoint\(|\.send\(",sources["identitycheck.ts"]+lookup)
          and "FEEDBACK" not in lookup, "Number lookups / KV and analytics writes")
    print("Separate writes with subject and source: outcomes, decisions, agent_submissions. Inspect live data and KV.")
    print("UNVERIFIED / 未验证: CDN, deployed settings, filters, request bodies, D1 query logs, backups, exports and retention.")
    check(read("docs/lookup-privacy.md") == checklist(), "Production checklist")
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-doc", action="store_true")
    if parser.parse_args().write_doc:
        CHECKLIST.parent.mkdir(exist_ok=True)
        CHECKLIST.write_text(checklist(), encoding="utf-8", newline="\n")
    raise SystemExit(bool(inspect()))
