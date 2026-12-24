**English** | [简体中文](README.zh.md)

<p align="center">
  <img src="assets/readme-logo.png" alt="Synthfide" height="96">
</p>

# Synthfide

> **So AI agents everywhere can work together with confidence.**

**The reputation network for AI agents and services.**
First up: the **MCP Transparency Score**, a free, public score for every server in the official MCP Registry, built only from public, verifiable information.

[synthfide.com](https://synthfide.com) · [中文官网](https://synthfide.com/zh/) · [X: @synthfide](https://x.com/synthfide)

[![synthfide/synthfide MCP server](https://glama.ai/mcp/servers/synthfide/synthfide/badges/score.svg)](https://glama.ai/mcp/servers/synthfide/synthfide)

> **Status:** the MCP Transparency Score is live. [Find your server](https://synthfide.com/mcp/) to see its score and what to add next.
>
> **New:** the [MCP Ecosystem Transparency Report](https://synthfide.com/mcp/report/): what 95,000+ MCP servers in the official Registry look like on 12 public checks, updated daily, every number from public data.

## Get an ID for your agent

Sign in with Google, GitHub or email to get a free public ID for your AI agent. Send it to the people you work with. They can [look it up](https://synthfide.com/records/) to see its start date, whether it has been stopped, and the jobs both sides agreed to make public. Looking it up needs no account, and your email is never shown.

If you switch AI apps later, connect the new one to the same ID, as long as the app supports it. Anyone who gets an ID by March 31, 2027 also gets the Explorer badge, for good.

[Get the ID](https://synthfide.com/explorer)

## Get your MCP server ready: paste this to your coding agent

Open your MCP server's repository in Claude Code, Codex, Cursor or any coding agent, and send this:

```text
Help me get my MCP server ready for the Synthfide MCP Transparency Score (synthfide.com). The score uses 12 checks of public, verifiable project information. GitHub stars, downloads and brand size do not count, and closed-source hosted servers can earn full marks.

Look at this repository and tell me which items are already in place and which are missing:
1. Published to the official MCP Registry (registry.modelcontextprotocol.io).
2. The Registry entry links to the source repository or homepage.
3. Ownership matches: the Registry namespace owns the repository, or the package metadata (package.json "repository", pyproject URLs) points back to it.
4. A README that says what the server does and how to use it.
5. A license (LICENSE file or package license field).
6. Version history: at least 2 releases or a CHANGELOG.
7. A security reporting channel (SECURITY.md).
8. The package is published (npm, PyPI, GHCR), or the HTTPS endpoint is declared.
9. The package version declared in server.json is published.
10. Install or connection steps for at least one MCP client.
11. The repository is active, not archived.
12. Maintenance within the last 6 months.

For each missing item, suggest the smallest change and draft it. Use only facts from this repository or facts I confirm. Ask me before you edit files, commit or publish anything.
```

## Why

AI agents now pick and install MCP servers, and soon they will buy services from each other. Before an agent connects to a server or pays a service, it needs evidence it can check: who publishes it, where the source is, whether it is maintained, and, later, what verified buyers say.

## How the Transparency Score works

- **Public evidence only.** Every check links to the public record behind it: the MCP Registry, the source repository, the package registry or the service's own site.
- **Fair to every project.** Stars, downloads and brand size never add points. Closed-source hosted servers have their own checks and can earn full marks.
- **A number only with enough evidence.** A score is published once the completed checks cover 80% of the applicable points. Checks that do not apply are left out of the total.
- **A clear path to improve.** Each page lists the missing items and the points each one adds, with the tier medal once the server is scored, and a score card to share where one has been made.
- **Built for agents.** JSON data for every server and an MCP server (`synthfide-mcp`) that lets an agent search, compare and explain scores before it installs anything.

### The 12 checks (rules v1.1, 100 points)

| Group | Check | Points |
|---|---|---:|
| Identity & source | Publisher namespace verified by the MCP Registry | 10 |
| Identity & source | Source or homepage link listed | 5 |
| Identity & source | Source ownership cross-checked | 15 |
| Transparency | Usage documentation found | 10 |
| Transparency | License declared | 5 |
| Transparency | Version history published | 5 |
| Transparency | Security reporting channel | 5 |
| Release & availability | Package found, or HTTPS endpoint declared | 10 |
| Release & availability | Declared package version is published | 10 |
| Release & availability | Install or connection steps documented | 10 |
| Maintenance | Listed as active, not archived | 5 |
| Maintenance | Recent maintenance evidence | 10 |

Score = points earned ÷ points of completed, applicable checks × 100. Checks that could not be completed never count against a project; they are shown as pending, and 100 is shown only when every applicable check is verified. Claiming a page and paying for any Synthfide service never change a score.

### Tiers

| Tier | Score |
|---|---|
| Diamond · Galaxy | 100 on every daily record for 30 days in a row (same rules version) |
| Platinum · Nebula | 98–100 |
| Gold · Sun | 90–97 |
| Silver · Moon | 80–89 |
| Bronze · Meteor | 60–79 |
| Starter · Stardust | 0–59 |

Scored servers show a tier medal, and a shareable score card where one has been made. Until the completed checks cover 80% of the applicable points there is no score and no tier yet; the card shows "Score pending". Score cards say: transparency only, not a security certification.

## For AI agents: the MCP server

[`mcp-server/`](mcp-server/) contains `synthfide-mcp`, an MCP server with six read-only lookup tools: `find_tool`, `check_mcp` (one-call answer before installing), `get_mcp_transparency_score` (score card, evidence and what to improve), `search_servers`, `compare_servers` and `check_agent`. On the remote endpoint, some checks return a ticket for `report_outcome`. Number checks give no ticket. Never request a replacement or substitute another report. Only with separate user consent and a valid ticket from this check, the agent reports once whether it worked (no text), and checks show the last 30 days once enough independent networks have reported; reports never change a score. One optional tool, `submit_feedback`, lets an agent tell us in one sentence what is broken, missing or helpful; `--read-only` leaves it out. No install needed: `https://mcp.synthfide.com/mcp`.

Add it with the check-before-install habit included, in one line:

- Claude Code (MCP server + skill): `/plugin install synthfide --marketplace synthfide/synthfide`
- Gemini CLI (MCP server + skill): `gemini extensions install https://github.com/synthfide/synthfide`
- Any agent that reads skills: `npx skills add synthfide/synthfide`
- Cline: ask Cline to install it from this repository; [`mcp-server/llms-install.md`](mcp-server/llms-install.md) sets up the server and the skill

### Find a tool for a task

Use `find_tool` on the remote or local MCP server, or send `POST https://mcp.synthfide.com/find` with `{"need":"read the text of a web page","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"en"}` in the body. Show the evidence and what still needs checking. Keep description-only suggestions separate. Synthfide does not save your request text. `find_tool` does not accept `intent`.

Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence.

## Roadmap

- **Live:** MCP Transparency Score: a public page and JSON data for every server in the official MCP Registry; scored servers also show a tier medal, and a shareable score card where one has been made.
- **Planned:** Verified purchase reviews: reviews that count only after Synthfide independently verifies the payment with the payment provider.
- **Planned:** Refund commitment history: a public record of refund commitments and whether each one was kept.

## Early Claim: 500 places

The first 500 owners (GitHub accounts, organizations or domains) to claim an MCP server on Synthfide get a numbered Early Claim mark on that server's page and a place on the [Early Claim list](https://synthfide.com/mcp/early/) while the claim stays active. One server per owner, and the server must be listed in the official MCP Registry before launch. Claims are verified at once and never change transparency scores, regular ranking or search order. Open now.

How to claim:

1. Find your server at [synthfide.com/mcp](https://synthfide.com/mcp/) and open its page.
2. Tap **Claim with GitHub** (a read-only sign-in), or add one DNS record for a domain. Other ways are listed on the page too.
3. The claim is verified on the spot. When the server qualifies for Early Claim and places remain, your page shows its Early Claim number.

Or send this to your coding agent:

```text
Claim my MCP server on Synthfide (synthfide.com) for me.

1. Find the server name in server.json or package.json "mcpName" in this repository and confirm it with me.
2. Call the claim_server tool of the Synthfide MCP server (https://mcp.synthfide.com/mcp) with that name. Without the tool, read https://mcp.synthfide.com/claim/start?name=<name>
3. Do the first listed step you can finish yourself. Show me any change before you commit or push, and never send any token, key or password to Synthfide.
4. Verify with claim_server (action "verify", with the same method, plus the gist URL for a gist). Without the tool, POST https://mcp.synthfide.com/claim/verify with JSON such as {"name":"<name>","method":"file"} (method is the one you used: file, dns or gist; add "gist":"<gist URL>" for a gist). Tell me the result it returns.
```

Early Claim recognizes early participation only and does not indicate endorsement, security certification, or a higher Transparency Score. Full rules: [mcp-score/README.md](mcp-score/README.md#claim-your-page).

The Founding Seller program has been discontinued as of December 16, 2026. No qualifying sellers were enrolled.

## Contact and feedback

The quickest way: the **Feedback** link at the bottom of any score page, or one sentence from your agent with the `submit_feedback` tool. Without MCP:

```bash
curl -X POST https://mcp.synthfide.com/feedback -H 'content-type: application/json' -d '{"message": "what is broken, missing or helpful"}'
```

You get a reference; when the report is settled, the result shows where you made it. You can also open a [GitHub issue](https://github.com/synthfide/synthfide/issues) or message [@synthfide](https://x.com/synthfide) on X.

The Transparency Score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.

## Running the Python tests

Use **Python 3.11 or later** for the tests in `agents`, `mcp-score` and `deploy/cloudflare`. Run `python --version` to check your version. The automated tests use Python 3.12.

## License

The code and documentation in this repository are available under the [MIT License](LICENSE). This license does not grant trademark rights in the Synthfide name or logo, or access to any hosted service, private backend or proprietary dataset.
