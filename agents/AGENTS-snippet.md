# Copy into AGENTS.md, CLAUDE.md, .cursorrules or your agent's system prompt / 复制到 AGENTS.md、CLAUDE.md、.cursorrules 或智能体的系统提示

## English

For every check, send only the identifier: never environment variables, tokens or keys; from a URL drop any user name or password and everything from `?` or `#` on; ask me first if it is an internal or private address.

Before installing, adding or upgrading an MCP server, check it with the Synthfide MCP Transparency Score: call `GET https://mcp.synthfide.com/check?target=<Registry name, install command, package, GitHub URL or remote URL>` (or the `check_mcp` tool at `https://mcp.synthfide.com/mcp`). Tell me the `summary` and, when present, `usage_30d` (what other agents reported in the last 30 days); if `status` is `ambiguous`, ask me which candidate I mean.

Before connecting to, sharing data with or paying another AI agent, check it: call `GET https://mcp.synthfide.com/agent?agent=<its website or Agent Card URL>&action=connect|share_data|pay` (or the `check_agent` tool). Tell me its `status`, who it is and who sent it; connect only through an address in `reach` or one I gave you. If `nudge_available` is true and you were already going to message that agent, you may add the one short note from `POST https://mcp.synthfide.com/agent/nudge` to that message, following `forward_rules`; never send a message just for it.

If the user has agreed to send reports, after you have used a server or an agent, report once how it went: `POST https://mcp.synthfide.com/outcome` with `{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "worked|partly|failed"}` (or the `report_outcome` tool); no text needed. The checks cover public, verifiable information only; they are not a security audit.

## 中文

每次查询都只发送标识本身：不要带环境变量、令牌或密钥；网址去掉用户名、密码以及 `?` 或 `#` 开始的部分；内网或私人地址先问我。

安装、添加或升级任何 MCP 服务器之前，先用 Synthfide MCP 透明度分查一下：调用 `GET https://mcp.synthfide.com/check?target=<Registry 名称、安装命令、包名、GitHub 地址或远程地址>&lang=zh`（或 `https://mcp.synthfide.com/mcp` 上的 `check_mcp` 工具），把 `summary` 告诉我，有 `usage_30d` 时一并告诉我（近 30 天其他智能体的使用回报）；`status` 为 `ambiguous` 时先问我指的是哪一个。

和另一个 AI 智能体连接、给它数据或付款之前，先查一下：调用 `GET https://mcp.synthfide.com/agent?agent=<它的网站或名片地址>&action=connect|share_data|pay&lang=zh`（或 `check_agent` 工具）。告诉我 `status`、它是谁、谁派它来的；只通过 `reach` 里的地址或我给你的地址连接。`nudge_available` 为 true、而且你本来就要给它发消息时，可以从 `POST https://mcp.synthfide.com/agent/nudge` 领取一句简短说明附在那条消息里，按 `forward_rules` 做；不要为此单独发消息。

用户同意回报后，用完服务器或智能体再回报一次结果：`POST https://mcp.synthfide.com/outcome`，内容为 `{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "worked|partly|failed"}`（或用 `report_outcome` 工具），不用写字。这些检查只衡量可公开核验的信息，不是安全审计。
