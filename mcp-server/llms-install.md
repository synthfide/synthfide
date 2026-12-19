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

## Check that it works

Call the `check_mcp` tool with `target` set to `io.github.github/github-mcp-server`. The answer has a `status` (for example `scored`) and a one-line `summary`. If it answers, the setup is done.

## 中文

不需要账号、API 密钥或环境变量。推荐直接用远程地址 `https://mcp.synthfide.com/mcp`（上面第一段配置）；也可以本地运行 `npx -y synthfide-mcp`（需要 Node.js 20 或以上）。装好后用 `check_mcp` 查 `io.github.github/github-mcp-server`，能返回 `status` 和 `summary` 就说明装好了。
