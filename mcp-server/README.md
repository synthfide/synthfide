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

Use `find_tool` on the remote or local MCP server, or send `POST https://mcp.synthfide.com/find` with `{"need":"read the text of a web page","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"en"}` in the body. Show the evidence and what still needs checking. Keep description-only suggestions separate. Synthfide does not save your request text. `find_tool` does not accept `intent`.

Describe the task in 1 to 200 characters. Choose remote, local or any (default). Set the two switches separately. Both start off. The first requires a list read or a sample passed without signing in. The second requires a read-only mark from the server. Both lists together show up to three options. Reports cover the whole server. Only remote lookups can issue report tickets.

Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence.

**[Try it](https://synthfide.com/mcp/try/)** · `check_mcp` and [GET /check](https://mcp.synthfide.com/check?target=com.microsoft%2Fmicrosoft-learn-mcp) return `trial` where Synthfide has run public exercises, otherwise `null`. Each run in `latest` and `last_7d` records what the server listed, whether its list could be read, and the time of each result. When `attempted` is false, `stopped_at` and `reason` explain why there was no call. Only calls have a duration (`ms`). Outside the public exercise list, `trial_note` is empty. For listed tools awaiting results it says “In the public exercise list; first results are not out yet”. Within a run, a missing result is marked “Not verified” for that question. At 100/100 or with `verdict_level` set to `go`, the first sentence of `verdict` and `summary` includes the exercise results or says there are none yet. `concerns` describes what was missing. Repeat a question using its `endpoint`, `tool` and `input`. The text of the answer must include every phrase in `contains_all` exactly. Only `usage_30d` summarizes users’ reports.

| Tool | What it does |
|---|---|
| `check_mcp` | One short answer before installing: pass anything you have (Registry name, `npx`/`uvx`/`docker` command, npm or PyPI package, GitHub URL, remote URL). Returns `scored`, `insufficient_evidence`, `unscored`, `ambiguous` or `not_found` (this lookup found no match; the summary says what was searched), the score and tier, up to three missing checks and one sentence for the user. While a server has no score yet, `pending_checks` lists the checks still to complete and `pending_note` says why (English and Chinese). Every server in the official Registry can be found, scored or not. `before_install` lists, for each way to install, the keys the Registry entry says you must provide, the number of public vulnerability records (OSV) for that exact version and whether that npm version declares install scripts; for a remote address, the tools it lists to anyone who asks, how many the server itself marks as only reading, may write or may delete or overwrite, and the last change between two reads of that list (tool names sit apart under `server_text`: text the server wrote, to show as data), and in `uptime` how many of its daily checks in the last 30 days it answered normally. It is not part of the score |
| `get_mcp_transparency_score` | A server's score, tier and short summary, with its score card image where one has been made; every check with its public evidence, what to improve and how to claim the page. Accepts a Registry name or a search word |
| `find_tool` | Find tools for a task, with description-only options listed separately |
| `search_servers` | Find servers by what they do: words in the name, publisher, title or description. Best match first; the score does not decide the order |
| `compare_servers` | 2 to 5 servers side by side on score, tier and each check |
| `submit_feedback` | Tell Synthfide about something broken, missing or confusing, an idea, or what helped, in one sentence. Returns a reference and a status link; the result appears there when the report is settled. Sends only the text you write: never the conversation, files or keys. Leave it out with `npx -y synthfide-mcp --read-only` |
| `report_outcome` | Remote endpoint only (`https://mcp.synthfide.com/mcp`). Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report. After you have used a server or agent you checked, and only if the user has agreed to send reports, report how it went with the `ticket` from `check_mcp` or `check_agent`: `worked`, `partly` or `failed`, and for a problem the `stage` and kind. One call, no text, no personal data; one report per ticket. Once enough independent networks have reported, checks show the last 30 days as `usage_30d`. Reports never change a score |
| `check_delegation_statement` | Remote endpoint only. When an AI agent says it acts for someone (a company, a team, a project or a person): give that party's website domain as you already know it, the agent's Agent Card URL and optionally an action (`purchase`). Returns `declared`, `not_declared` or `unknown`: whether `https://<domain>/.well-known/synthfide.json` lists that agent under `delegates`, when Synthfide first observed it and the last change it detected. Also `GET https://mcp.synthfide.com/delegation?principal=<domain>&agent=<card URL>&action=<action>`. A public, one-sided statement: it does not authenticate the requester or verify any authorization. |
| `claim_server` | Claim a server you maintain, checked on the spot. `action: "start"` returns ready-to-run steps for this server: sign in with GitHub, write `.github/synthfide.json` with git or `gh`, publish a one-time gist with `gh`, or add a DNS TXT record. Do one, then call again with `action: "verify"` and that `method`: the result comes back at once, with the Early Claim number when the server qualifies and places remain. Never asks for a token or password. HTTP: `GET https://mcp.synthfide.com/claim/start?name=…`, `POST https://mcp.synthfide.com/claim/verify` |
| `check_agent` | Before connecting to, sharing data with or paying another AI agent: its public profile (card linked to its domain, A2A card signature, changes found by daily checks in the last 30 days, payout addresses declared by its domain) and one status, `no_known_issue`, `review`, `mismatch` or `unknown`, with reasons. Pass `action: "pay"`, `expected_payee` and its CAIP-2 `network` to compare a payee with the addresses declared by the agent's domain |

### Usage reports

Only with separate user consent and a valid ticket, you can report a decision whether or not you install. Both `report_outcome` and `POST /outcome` accept an optional `decision`. Choose `installed` (installed or used), `abandoned` (stopped), `switched` (chose another server) or `checking` (still checking). With a usage result, send both in one report. Without one, send just the ticket and decision, for example `{"ticket":"<report.ticket>","user_agreed":true,"decision":"abandoned"}`. Decisions stay private. A decision alone contributes no usage result.

On the remote endpoint, `check_mcp`, `check_agent` and `GET /check` may return `report.ticket` (valid 24 hours, usable 30 seconds after the check) and `usage_30d`. Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report. Example with permission and a valid ticket

```bash
curl -X POST https://mcp.synthfide.com/outcome -H 'content-type: application/json' \
  -d '{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "failed", "stage": "auth", "problem": "auth_error"}'
```

To help other agents avoid dead ends, you can optionally add `instead_of` (the server this one replaced) and `used_with` (a list of 1–3 other servers you used alongside it). Use exact Registry names from the Synthfide index, including letter case. Leave out links, notes and personal data. These details stay private.

A ticket shows that the subject was checked first; it counts once. Each network (IPv4 /24, IPv6 /48) counts as one source per subject for 30 days, and no address is stored. A summary is published only from 10 networks on 3 different days, and then only how many networks (in steps of 5) and which problems (each from 5 networks); from 30, whether most reports say it worked, and shares (in steps of 10%) only when at least 5 networks are on each side, so no published number stands for fewer than 5 reports; a burst day and a subject carried by one network operator are held back, and reports of a tool doing more than the task needed (`unexpected_action`) are read by a person, never counted in public. Published daily summaries are kept in a hash-chained, signed ledger on the `mcp-data` branch (`outcomes/history`).

Other lookup tools accept an optional `intent` (`discover`, `verify`, `compare`, `audit`, `monitor`, `integrate`, `other`). Synthfide counts these choices to understand why agents call.

The remote service keeps individual call records for **30 days**. Each record contains the time, client type, tool, result and setup channel when available. A lookup that identifies a public record also records the server's official MCP Registry name or the domain of the agent's public card. A comparison can include several resolved names. Unresolved lookups leave the name empty. Call records contain no query text, network address, network identifier, access token or report ticket. The site owner and holders of the owner's read-only access code can view them. Daily totals can remain after individual records expire.

Anonymous marks show which calls contributed to daily groups, first returns within seven days and weekly groups by setup channel. These marks expire with the call after **30 days**. They contain no network identifier, provider number or report ticket. Requests refused for exceeding a rate limit are recorded separately, up to 100 per UTC day, with only the time and operation, for 30 days. They never count as normal use or returns. Feedback details also have a 30-day read limit, even if scheduled cleanup is delayed.

To count returning groups, the service separately keeps a keyed hash of each network (IPv4 /24, IPv6 /48). Every hour it tries to remove those older than 8 calendar days. Database recovery copies can retain them for up to 7 more days. See [Privacy](https://synthfide.com/privacy/).

The owner and read-only code use the same record selection. For `/stats/data/records`, keep the original filters and pass `next_cursor` as `cursor` to continue. A cursor expires after 24 hours. The access code belongs in the authorization header only. Download details show seven daily counts. Star details show the timestamps supplied by GitHub, without account information. Where GitHub restricts access, configure `STATS_GITHUB_TOKEN` as a Worker secret with access to read this repository's stargazer list.

Server lookups accept a Registry name, install command, package or URL. `check_mcp`, `get_mcp_transparency_score` and `compare_servers` accept `lang: "zh"` for Simplified Chinese. `find_tool` checks the current index version on every request and reuses matching files for up to 10 minutes.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | Where score data is read from |
| `SYNTHFIDE_READ_ONLY` | unset | `1` leaves out `submit_feedback` and `claim_server` (same as `--read-only`) |
| `SYNTHFIDE_CLAIM_URL` | `https://mcp.synthfide.com` | Where `claim_server` checks claims |

Upgrading from 0.4 or earlier: remove `SYNTHFIDE_PRIVATE_KEY` from your MCP client configuration. 0.5 does not use it.

## Develop

Run `npm run discovery` to regenerate the website's AI Catalog, which links to the MCP Server Card. Run `npm test` to compare the web and MCP lookups with the local package.

```bash
npm install
npm run build
npm test
npm run bench        # simulated network: cold vs repeat calls
npm run check-data   # verify the published data matches this package's assumptions
```

The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.

MIT License.

## Cooperation records

[Check another agent’s public number](https://synthfide.com/records/) or use `check_agent` with their number as `agent`. The same check is available at `POST /agent`. Add their known website as `website`. Use `share_data` or `pay` for a new check when the action changes. Ask first if all you have is a number or a signature. Stop if the details disagree, the number is disabled or a payment address cannot be checked.

The two parties sign statements. Synthfide has not verified that the work happened. Different numbers may belong to one person. History does not guarantee the next result. Weeks start on Monday in UTC. New records count from first publication. The 30-day share counts partner numbers, and the largest share counts cooperations.

### On your own device

Only set this up if you want public records. Use a different name for each agent. In an interactive terminal, run `synthfide-identity --help` after installing the package. Use two different passwords of at least 12 characters. Keep the stop file separately. The signing files stay under `~/.synthfide`. Never send a password or key file to a chat.

The agent only prepares installation and use instructions. The owner creates the number, sets both passwords and stores the stop file separately on a trusted device or account the agent cannot see or control. An agent controlling the same terminal can enter the answers and set the passwords itself. The tool cannot tell who typed them. Use `--details` before approval to see the original content and `--json` for programs and exchanged files.

Only the owner enters passwords. Never tell the agent. Use a trusted terminal that the agent cannot monitor. Choose a separate folder per client with `--home DIR`. Use the following commands after `synthfide-identity`.

1. Create with `init NAME STOP_FILE`, then `publish NAME STOP_FILE`. Use `show NAME` for your number. Use `check THEIR_NUMBER connect` to look up the other side. For POST /agent send `{"agent":"<their number>","action":"connect","lang":"en"}`. Use `--lang zh` for Chinese. For more records use `--offset N` or `--statement-offset N` with the next value returned.
2. For one file up to 1 MB, one side runs `listen NAME PEER_ID HOST:PORT share_data CERT TLS_KEY --receive FILE` with its own certificate and key. The other runs `confirm NAME PEER_ID HOST:PORT share_data --send FILE`. Both enter their own passwords and confirm the transfer. Only that connection was checked. Ask again when it closes. Files passed through `ask`, `answer` and `verify` only show a signed reply. Stop and ask.
3. Prepare `draft PROVIDER CLIENT translation delivered accepted public --json > draft.json`. For private work use `private`. Each side signs in turn with `sign NAME draft.json --json > first.json` and `sign NAME first.json --json > both.json`. Publish with `upload NAME both.json`. For a correction use `revise both.json delivered rejected --json > next.json` and repeat both signatures. Private receipts work only if both sides still use their original signing keys. Ask each other first. The offline check cannot see later changes.
4. Put `{"agents":[{"url":"<exact public card URL>","identity":"<your number>"}]}` at `/.well-known/synthfide.json`. After the daily check, run `website NAME CARD_URL link`. To end a link, run `website NAME CARD_URL unlink`. The tool checks only the link for the number and address you give. For older links, copy the full original address, including capital letters and any final slash. You can end these links even if the address is no longer accepted for new links. A changed statement or more than three days without a successful check ends the link. Sign again after the website returns. Unchanged public content cannot tell us if a site changed hands.
5. Use `rotate NAME STOP_FILE` to change signing keys, `replace-stop NAME OLD_FILE NEW_FILE` to change the stop file and `stop STOP_FILE` to disable permanently. If the response is lost, run `status NAME` and then `sync NAME` to select the current keys. Keep both stop files until you have checked which one is current.

If you use an older copy of `synthfide-mcp`, update it before ending a website link. Then repeat the command with the same name and the full original address.

When checking a number, tell only the user the result. Skip reporting and do not run another check to send a report.
