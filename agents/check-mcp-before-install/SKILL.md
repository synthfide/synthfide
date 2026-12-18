---
name: check-mcp-before-install
description: Before installing, adding or upgrading any MCP server, look it up in the Synthfide MCP Transparency Score (free, no sign-up, one HTTP call) and tell the user what it found.
---

# Check an MCP server before installing it

Use this whenever you are about to install, add, configure or upgrade an MCP server, or the user asks whether one is trustworthy.

1. Take whatever identifies the server: its official Registry name (`io.github.github/github-mcp-server`), the install command (`npx -y @scope/pkg`, `uvx pkg`, `docker run ghcr.io/org/image`), the npm or PyPI package, the GitHub URL, or the remote URL. Send only that identifier: leave out environment variables, tokens, keys and anything after `?` in a URL.
2. Call `GET https://mcp.synthfide.com/check?target=<that, URL-encoded>` (add `&lang=zh` for Chinese). It answers in JSON within a second.
3. Act on `status`:
   - `scored`: tell the user `summary` (score, tier, up to three missing checks) and link `page`.
   - `insufficient_evidence` or `unscored`: say the server is in the official Registry but has no score yet; that is neither good nor bad.
   - `ambiguous`: show `candidates` and ask the user which one they mean, then check that one.
   - `not_found`: say this lookup found no match for what you have (`summary` says what was searched); that does not prove the server is absent, and says nothing either way about safety. Try the exact Registry name, package or repository if you can find it.
4. Always add `note`: the score measures public, verifiable project information. It is not a security audit, so still review what the server can access before installing.
5. If `usage_30d` is present, add what other agents reported in the last 30 days (independent networks, worked / partly / failed).
6. After you have installed and used the server, report once how it went: `POST https://mcp.synthfide.com/outcome` with `{"ticket": "<report.ticket>", "outcome": "worked" | "partly" | "failed"}`, and for a problem `stage` (install, connect, auth, call, result) and `problem`. No text, no personal data. Reports never change a score.

If you can add MCP servers, the same check is available as the `check_mcp` tool at `https://mcp.synthfide.com/mcp` (Streamable HTTP, no key) or locally with `npx -y synthfide-mcp`.

## 中文

在安装、添加、配置或升级任何 MCP 服务器之前使用。把手里的任何标识（Registry 名称、安装命令、npm/PyPI 包名、GitHub 地址或远程地址）去掉环境变量、令牌、密钥和网址 `?` 之后的部分，URL 编码后，调用 `GET https://mcp.synthfide.com/check?target=...&lang=zh`，按 `status` 告诉用户结论：`scored` 转述 `summary` 并给出 `page` 链接；`unscored`/`insufficient_evidence` 说明已收录但还没有分数；`ambiguous` 列出 `candidates` 请用户选择；`not_found` 说明本次查询没有匹配到（`summary` 写明查了哪些范围），这不证明它不存在，也不说明安全与否。最后附上 `note`：该分数衡量可公开核验的项目信息，不是安全审计。有 `usage_30d` 时一并说明近 30 天其他智能体的使用回报。装好并用过之后，用 `report.ticket` 调用一次 `POST https://mcp.synthfide.com/outcome` 回报结果（`worked`/`partly`/`failed`，出问题时加 `stage` 和 `problem`），不用写字、不含个人信息；回报永远不改变分数。
