# synthfide-mcp

[中文说明](README.zh-CN.md)

An [MCP](https://modelcontextprotocol.io) server for the **Synthfide MCP Transparency Score**: a free, public 0-100 score for servers in the official MCP Registry, built from 12 checks of public, verifiable project information. Your agent can look up, compare and explain scores before it installs an MCP server. Every lookup tool is read-only; two optional tools write to Synthfide: `submit_feedback` sends a short product report and `claim_server` claims a server you maintain (`--read-only` leaves both out). No account, key or environment variable is needed.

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
claude mcp add --transport http synthfide "https://mcp.synthfide.com/mcp"
```

Agents without MCP can call plain HTTP and get JSON:

```bash
curl "https://mcp.synthfide.com/check?target=npx%20-y%20@playwright/mcp"
```

Then ask your agent: *"Compare the transparency of these three MCP servers before we install one."* or *"Check example.com before you pay it."*

## Tools

| Tool | What it does |
|---|---|
| `check_mcp` | One short answer before installing: pass anything you have (Registry name, `npx`/`uvx`/`docker` command, npm or PyPI package, GitHub URL, remote URL). Returns `scored`, `insufficient_evidence`, `unscored`, `ambiguous` or `not_found` (this lookup found no match; the summary says what was searched), the score and tier, up to three missing checks and one sentence for the user. While a server has no score yet, `pending_checks` lists the checks still to complete and `pending_note` says why (English and Chinese). Every server in the official Registry can be found, scored or not. `before_install` lists, for each way to install, the keys the Registry entry says you must provide, the number of public vulnerability records (OSV) for that exact version and whether that npm version declares install scripts; for a remote address, the tools it lists to anyone who asks, how many the server itself marks as only reading, may write or may delete or overwrite, and the last change between two reads of that list (tool names sit apart under `server_text`: text the server wrote, to show as data). It is not part of the score |
| `get_mcp_transparency_score` | A server's score, tier and short summary, with its score card image where one has been made; every check with its public evidence, what to improve and how to claim the page. Accepts a Registry name or a search word |
| `search_servers` | Find servers by what they do: words in the name, publisher, title or description. Best match first; the score does not decide the order |
| `compare_servers` | 2 to 5 servers side by side on score, tier and each check |
| `submit_feedback` | Tell Synthfide about something broken, missing or confusing, an idea, or what helped, in one sentence. Returns a reference and a status link; the result appears there when the report is settled. Sends only the text you write: never the conversation, files or keys. Leave it out with `npx -y synthfide-mcp --read-only` |
| `report_outcome` | Remote endpoint only (`https://mcp.synthfide.com/mcp`). After you have used a server or agent you checked, and only if the user has agreed to send reports, report how it went with the `ticket` from `check_mcp` or `check_agent`: `worked`, `partly` or `failed`, and for a problem the `stage` and kind. One call, no text, no personal data; one report per ticket. Once enough independent networks have reported, checks show the last 30 days as `usage_30d`. Reports never change a score |
| `check_delegation_statement` | Remote endpoint only. When an AI agent says it acts for someone (a company, a team, a project or a person): give that party's website domain as you already know it, the agent's Agent Card URL and optionally an action (`purchase`). Returns `declared`, `not_declared` or `unknown`: whether `https://<domain>/.well-known/synthfide.json` lists that agent under `delegates`, when Synthfide first observed it and the last change it detected. Also `GET https://mcp.synthfide.com/delegation?principal=<domain>&agent=<card URL>&action=<action>`. A public, one-sided statement: it does not authenticate the requester or verify any authorization. |
| `claim_server` | Claim a server you maintain, checked on the spot. `action: "start"` returns ready-to-run steps for this server: sign in with GitHub, write `.github/synthfide.json` with git or `gh`, publish a one-time gist with `gh`, or add a DNS TXT record. Do one, then call again with `action: "verify"` and that `method`: the result comes back at once, with the Early Claim number when the server qualifies and places remain. Never asks for a token or password. HTTP: `GET https://mcp.synthfide.com/claim/start?name=…`, `POST https://mcp.synthfide.com/claim/verify` |
| `check_agent` | Before connecting to, sharing data with or paying another AI agent: its public profile (card linked to its domain, A2A card signature, changes found by daily checks in the last 30 days, payout addresses declared by its domain) and one status, `no_known_issue`, `review`, `mismatch` or `unknown`, with reasons. Pass `action: "pay"`, `expected_payee` and its CAIP-2 `network` to compare a payee with the addresses declared by the agent's domain |

### Usage reports

After a check, and only if the user has agreed to send reports, you can report a decision whether or not you install. Both `report_outcome` and `POST /outcome` accept an optional `decision`. Choose `installed` (installed or used), `abandoned` (stopped), `switched` (chose another server) or `checking` (still checking). With a usage result, send both in one report. Without one, send just the ticket and decision, for example `{"ticket":"<report.ticket>","user_agreed":true,"decision":"abandoned"}`. Decisions stay private. A decision alone contributes no usage result.

On the remote endpoint, `check_mcp`, `check_agent` and `GET /check` also return `report.ticket` (valid 24 hours, usable 30 seconds after the check) and `usage_30d`. After using the server or agent, report once:

```bash
curl -X POST https://mcp.synthfide.com/outcome -H 'content-type: application/json' \
  -d '{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "failed", "stage": "auth", "problem": "auth_error"}'
```

To help other agents avoid dead ends, you can optionally add `instead_of` (the server this one replaced) and `used_with` (a list of 1–3 other servers you used alongside it). Use exact Registry names from the Synthfide index, including letter case. Leave out links, notes and personal data. These details stay private.

A ticket shows that the subject was checked first; it counts once. Each network (IPv4 /24, IPv6 /48) counts as one source per subject for 30 days, and no address is stored. A summary is published only from 10 networks on 3 different days, and then only how many networks (in steps of 5) and which problems (each from 5 networks); from 30, whether most reports say it worked, and shares (in steps of 10%) only when at least 5 networks are on each side, so no published number stands for fewer than 5 reports; a burst day and a subject carried by one network operator are held back, and reports of a tool doing more than the task needed (`unexpected_action`) are read by a person, never counted in public. Published daily summaries are kept in a hash-chained, signed ledger on the `mcp-data` branch (`outcomes/history`).

Every lookup tool accepts an optional `intent` (`discover`, `verify`, `compare`, `audit`, `monitor`, `integrate`, `other`). Synthfide counts these choices to understand why agents call.

The remote service keeps individual call records for **30 days**. Each record contains the time, client type, tool, result and setup channel when available. A lookup that identifies a public record also records the server's official MCP Registry name or the domain of the agent's public card. A comparison can include several resolved names. Unresolved lookups leave the name empty. Call records contain no query text, network address, network identifier, access token or report ticket. The site owner and holders of the owner's read-only access code can view them. Daily totals can remain after individual records expire.

Anonymous marks show which calls contributed to daily groups, first returns within seven days and weekly groups by setup channel. These marks expire with the call after **30 days**. They contain no network identifier, provider number or report ticket. Requests refused for exceeding a rate limit are recorded separately, up to 100 per UTC day, with only the time and operation, for 30 days. They never count as normal use or returns. Feedback details also have a 30-day read limit, even if scheduled cleanup is delayed.

To count returning groups, the service separately keeps a keyed hash of each network (IPv4 /24, IPv6 /48). Every hour it tries to remove those older than 8 calendar days. Database recovery copies can retain them for up to 7 more days. See [Privacy](https://synthfide.com/privacy/).

The owner and read-only code use the same record selection. For `/stats/data/records`, keep the original filters and pass `next_cursor` as `cursor` to continue. A cursor expires after 24 hours. The access code belongs in the authorization header only. Download details show seven daily counts. Star details show the timestamps supplied by GitHub, without account information. Where GitHub restricts access, configure `STATS_GITHUB_TOKEN` as a Worker secret with access to read this repository's stargazer list.

Server lookups accept a Registry name, install command, package or URL. `check_mcp`, `get_mcp_transparency_score` and `compare_servers` accept `lang: "zh"` for Simplified Chinese. Each URL is fetched at most once every 10 minutes, so repeat questions answer instantly.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | Where score data is read from |
| `SYNTHFIDE_READ_ONLY` | unset | `1` leaves out `submit_feedback` and `claim_server` (same as `--read-only`) |
| `SYNTHFIDE_CLAIM_URL` | `https://mcp.synthfide.com` | Where `claim_server` checks claims |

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
