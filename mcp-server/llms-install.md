# Installing synthfide-mcp (for AI agents such as Cline)

Synthfide needs no account, API key or environment variable. Pick one of the two ways below.

## Recommended: remote server (nothing to install)

Add this to the MCP settings file:

```json
{
  "mcpServers": {
    "synthfide": {
      "type": "streamableHttp",
      "url": "https://mcp.synthfide.com/mcp"
    }
  }
}
```

## Local alternative (Node.js 20 or later)

```json
{
  "mcpServers": {
    "synthfide": {
      "command": "npx",
      "args": ["-y", "synthfide-mcp"]
    }
  }
}
```

Add `"--read-only"` after `"synthfide-mcp"` in `args` to leave out the two optional tools that write (`submit_feedback`, `claim_server`).

## Add the check-before-install skill

The skill tells you when to use these tools: before installing an MCP server, and before connecting to, sharing data with or paying another AI agent. Save the file at https://raw.githubusercontent.com/synthfide/synthfide/main/skills/check-mcp-before-install/SKILL.md as `~/.cline/skills/check-mcp-before-install/SKILL.md` (on Windows `C:\Users\<you>\.cline\skills\check-mcp-before-install\SKILL.md`). The folder name must stay `check-mcp-before-install`. It appears, switched on, in the Skills tab of the Skills menu.

## Check that it works

Call the `check_mcp` tool with `target` set to `io.github.github/github-mcp-server`. The answer has a `status` (for example `scored`) and a one-line `summary`. Then confirm that `check-mcp-before-install` is listed in the Skills tab. If both are there, the setup is done.

## 中文

不需要账号、API 密钥或环境变量。推荐直接用远程地址 `https://mcp.synthfide.com/mcp`（上面第一段配置）；也可以本地运行 `npx -y synthfide-mcp`（需要 Node.js 20 或以上）。再把 https://raw.githubusercontent.com/synthfide/synthfide/main/skills/check-mcp-before-install/SKILL.md 保存为 `~/.cline/skills/check-mcp-before-install/SKILL.md`（Windows 为 `C:\Users\<你的用户名>\.cline\skills\check-mcp-before-install\SKILL.md`），这个技能告诉智能体在装 MCP、和别的智能体打交道或付款之前先查。装好后用 `check_mcp` 查 `io.github.github/github-mcp-server`，能返回 `status` 和 `summary`，并且技能列表里有 `check-mcp-before-install`，就说明装好了。
