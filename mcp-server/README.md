# synthfide-mcp

[中文说明](README.zh-CN.md)

An [MCP](https://modelcontextprotocol.io) server for the **Synthfide MCP Transparency Score**: a free, public 0-100 score for servers in the official MCP Registry, built from 12 checks of public, verifiable project information. Your agent can look up, compare and explain scores before it installs an MCP server. Every lookup tool is read-only; one optional tool, `submit_feedback`, sends a short product report to Synthfide (`--read-only` leaves it out). No account, key or environment variable is needed.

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

### No install: remote endpoint

The same tools run at `https://mcp.synthfide.com/mcp` (Streamable HTTP, no key, no Node needed):

```bash
claude mcp add --transport http synthfide https://mcp.synthfide.com/mcp
```

Agents without MCP can call plain HTTP and get JSON:

```bash
curl "https://mcp.synthfide.com/check?target=npx%20-y%20@playwright/mcp"
```

Then ask your agent: *"Compare the transparency of these three MCP servers before we install one."* or *"Check example.com before you pay it."*

## Tools

| Tool | What it does |
|---|---|
| `check_mcp` | One short answer before installing: pass anything you have (Registry name, `npx`/`uvx`/`docker` command, npm or PyPI package, GitHub URL, remote URL). Returns `scored`, `insufficient_evidence`, `unscored`, `ambiguous` or `not_found` (this lookup found no match; the summary says what was searched), the score and tier, up to three missing checks and one sentence for the user. While a server has no score yet, `pending_checks` lists the checks still to complete and `pending_note` says why (English and Chinese). Every server in the official Registry can be found, scored or not |
| `get_mcp_transparency_score` | A server's score card image with tier and short summary, every check with its public evidence, what to improve, the README badge and how to claim the page. Accepts a Registry name or a search word |
| `search_servers` | Find servers by what they do: words in the name, publisher, title or description. Best match first; the score does not decide the order |
| `compare_servers` | 2 to 5 servers side by side on score, tier and each check |
| `submit_feedback` | Tell Synthfide about something broken, missing or confusing, an idea, or what helped, in one sentence. Returns a reference and a status link; the result appears there when the report is settled. Sends only the text you write: never the conversation, files or keys. Leave it out with `npx -y synthfide-mcp --read-only` |
| `check_agent` | Before connecting to, sharing data with or paying another AI agent: its public profile (card linked to its domain, A2A card signature, changes found by daily checks in the last 30 days, payout addresses declared by its domain) and one status, `no_known_issue`, `review`, `mismatch` or `unknown`, with reasons. Pass `action: "pay"`, `expected_payee` and its CAIP-2 `network` to compare a payee with the addresses declared by the agent's domain |

Every lookup tool also takes an optional `intent` (`discover`, `verify`, `compare`, `audit`, `monitor`, `integrate`, `other`): why you are calling, so Synthfide learns what agents need. The remote endpoint counts tool, intent and outcome only; it keeps no query text. Every tool accepts a Registry name, install command, package or URL. `check_mcp`, `get_mcp_transparency_score` and `compare_servers` accept `lang: "zh"` for Simplified Chinese. Each URL is fetched at most once every 10 minutes, so repeat questions answer instantly.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | Where score data is read from |
| `SYNTHFIDE_READ_ONLY` | unset | `1` leaves out `submit_feedback` (same as `--read-only`) |

Upgrading from 0.4 or earlier: remove `SYNTHFIDE_PRIVATE_KEY` from your MCP client configuration. 0.5 does not use it.

## Develop

```bash
npm install
npm run build
npm test
npm run bench        # simulated network: cold vs repeat calls
npm run check-data   # verify the published data matches this package's assumptions
```

The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.

MIT License.
