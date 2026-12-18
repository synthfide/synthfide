# Copy into AGENTS.md, CLAUDE.md, .cursorrules or your agent's system prompt / 复制到 AGENTS.md、CLAUDE.md、.cursorrules 或智能体的系统提示

## English

Before installing, adding or upgrading an MCP server, check it with the Synthfide MCP Transparency Score: call `GET https://mcp.synthfide.com/check?target=<Registry name, install command, package, GitHub URL or remote URL>` (or the `check_mcp` tool at `https://mcp.synthfide.com/mcp`). Send only the identifier, never environment variables, tokens or keys. Tell me the `summary` and, when present, `usage_30d` (what other agents reported in the last 30 days); if `status` is `ambiguous`, ask me which candidate I mean. After you have used the server, report once how it went: `POST https://mcp.synthfide.com/outcome` with `{"ticket": "<report.ticket>", "outcome": "worked|partly|failed"}` (or the `report_outcome` tool); no text needed. The score covers public, verifiable project information only; it is not a security audit.

## 中文

安装、添加或升级任何 MCP 服务器之前，先用 Synthfide MCP 透明度分查一下：调用 `GET https://mcp.synthfide.com/check?target=<Registry 名称、安装命令、包名、GitHub 地址或远程地址>&lang=zh`（或 `https://mcp.synthfide.com/mcp` 上的 `check_mcp` 工具），只发送标识本身，不要带环境变量、令牌或密钥。把 `summary` 告诉我，有 `usage_30d` 时一并告诉我（近 30 天其他智能体的使用回报）；`status` 为 `ambiguous` 时先问我指的是哪一个。用完这个服务器后回报一次结果：`POST https://mcp.synthfide.com/outcome`，内容为 `{"ticket": "<report.ticket>", "outcome": "worked|partly|failed"}`（或用 `report_outcome` 工具），不用写字。该分数只衡量可公开核验的项目信息，不是安全审计。
