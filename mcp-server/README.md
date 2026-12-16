# synthfide-mcp

[中文说明](README.zh-CN.md)

An [MCP](https://modelcontextprotocol.io) server for the **Synthfide MCP Transparency Score**: a free, public 0-100 score for servers in the official MCP Registry, built from 12 checks of public, verifiable project information. Your agent can look up, compare and explain scores before it installs an MCP server. All tools are read-only. No account, key or environment variable is needed.

> 0.5.0 is released to npm together with the Transparency Score launch. Earlier 0.x versions were a testnet preview of a different product and are deprecated.

## Quick start

Node 20+:

```bash
claude mcp add synthfide -- npx -y synthfide-mcp
```

Codex CLI: `codex mcp add synthfide -- npx -y synthfide-mcp`

Any MCP client (Claude Desktop, Cursor, …) with JSON config:

```json
{
  "mcpServers": {
    "synthfide": { "command": "npx", "args": ["-y", "synthfide-mcp"] }
  }
}
```

Then ask your agent: *"Compare the transparency of these three MCP servers before we install one."*

## Tools

| Tool | What it does |
|---|---|
| `get_mcp_transparency_score` | A server's score card image with a short summary and what to improve; accepts a Registry name or a search word |
| `search_servers` | Find servers by name or title words, sorted by score |
| `get_transparency_score` | One server's score, every check with its status and public evidence |
| `compare_servers` | 2 to 5 servers side by side |
| `get_improvement_checklist` | For maintainers: missing checks, points each adds, README badge markdown |

Server names are Registry names such as `io.github.owner/server-name`. `get_transparency_score` and `get_improvement_checklist` accept `lang: "zh"` for Simplified Chinese labels and tips.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | Where score data is read from |

Upgrading from 0.4 or earlier: remove `SYNTHFIDE_PRIVATE_KEY` from your MCP client configuration. 0.5 does not use it.

## Develop

```bash
npm install
npm run build
npm test
```

The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.

MIT License.
