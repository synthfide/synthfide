# Synthfide agent profiles

[中文](README.zh.md)

Public identity, continuity and transparency profiles for A2A agents, at `https://synthfide.com/agents/`, and the `check_agent` tool in [synthfide-mcp](../mcp-server/) that gives an agent the public facts on file about another agent before it connects, shares data or pays.

Profiles report public, verifiable facts. They are not a security audit, endorsement or guarantee. Unknown is shown as unknown.

## What a profile shows

| Part | Question | Source |
|---|---|---|
| Transparency | How much verifiable information does the card publish? | 12 checks, 0–100 |
| Identity | What links it to its domain? | Domain claim evidence (`synthfide.json`), card signature with a key from the card's own site |
| Continuity | What changed? | Changes found by daily checks of name, provider, endpoints, signing keys and the payout addresses declared by its domain, with dates |
| Reliability | Was the card reachable? | Reachable at the last check, and on how many checked days in the last 30 |
| Reputation | What verified transactions does it have? | Not collected yet: shown as unknown |

The five parts are never added into one number.

## Checks (rules agents-1.0)

| Check | Points |
|---|---:|
| Agent Card served over HTTPS at a public address | 10 |
| Card has every field the A2A specification requires (v1.0, or the older 0.x shape) | 10 |
| Protocol binding and version declared for each interface | 8 |
| Every service endpoint uses HTTPS | 8 |
| Skills described (id, name, description, tags) | 8 |
| Authentication schemes declared (`securitySchemes`) | 10 |
| Provider organization and website declared | 8 |
| Documentation link reachable | 8 |
| Security contact published (RFC 9116 security.txt) | 6 |
| Provider website on the same domain as the card (n/a without a provider website) | 6 |
| Card signature verified (A2A v1.0 section 8.4) with a key set (`jku`) on the card's own domain | 10 |
| Card linked to its domain in `synthfide.json` | 8 |

Score = points earned ÷ points of completed, applicable checks × 100, shown once 80% of the applicable points are checked. A check we could not complete is pending and never counts against an agent; 100 is shown only when every applicable check is verified. Linking a card to its domain is the 8-point domain check and is free. Paying for any Synthfide service never adds points.

## Link your agent to your domain

Serve `https://<card host or its registrable domain>/.well-known/synthfide.json`:

```json
{
  "agents": ["https://your-domain/.well-known/agent-card.json"],
  "payees": [{ "network": "eip155:8453", "address": "0x..." }]
}
```

`payees` is optional. Payout addresses are shown only while they are listed; changes found by the daily check are recorded. A listed payee shows what the domain declares, not who controls the account. The same file can hold an MCP claim (`"servers": [...]`).

## check_agent

For a number, send POST to `https://mcp.synthfide.com/agent` with `{"agent":"<their number>","website":"example.com","action":"connect","lang":"en"}`. The response gives signed records, results, current status and next step. The website is optional. Use `offset` for receipts and `statement_offset` for number changes. Only the latest 20 website links are shown.

For a website use `GET https://mcp.synthfide.com/agent?agent=example.com&action=connect&lang=en` for the profile, who lists it, available contacts, status and next step. Use a public domain or a card address such as `https://example.com/.well-known/agent-card.json`. Leave out private links. Both requests accept `confirmation`. Use `key_only` for a signed reply alone and `failed` for a failed check. A website statement alone carries no records. More than three days without a successful check ends the link. Sign again when the website returns. Unchanged public content cannot tell us if a site changed hands.

Check again on each change. Set `action` to `connect`, `share_data` or `pay`. For payments include the actual `expected_payee` and `network`. Only pay a verified address. Ask your owner if you cannot confirm this connection or read the records. On failed confirmation send `confirmation: "failed"` and stop. Stop on a website conflict, disabled number or mismatched payment details. Only the local tool can confirm the action on the actual connection. Check again after it closes.

Report only with separate user consent and a valid ticket from this check. Number checks give no ticket. Never obtain a replacement or substitute another report.

## Who sent an agent

When an AI agent says it acts for someone (a company, a team, a project or a person), check what that party's own website publicly lists: every profile on [synthfide.com/agents](https://synthfide.com/agents/) has a "Who sent it" section, the `check_delegation_statement` tool on the remote endpoint, or

```
GET https://mcp.synthfide.com/delegation?principal=example.com&agent=<Agent Card URL>&action=purchase
```

| Status | Meaning |
|---|---|
| `declared` | `https://<principal>/.well-known/synthfide.json` lists the agent under `delegates` (with the action, when one is given), not expired |
| `not_declared` | The list does not include the agent or action, the listing has expired, the file has no `delegates` list, or there is no file (`reason` says which) |
| `unknown` | The domain could not be read, or its file is not valid |

Each answer also gives `first_observed_at`, the last `change` Synthfide detected (`first_observed`, `added`, `modified`, `removed`, `restored`, with the observation before it), `monitoring_status` and `evidence`. It always says `request_identity_verified: false` and `authorization_verified: false`: this is a public, one-sided statement by the domain. Use the website domain you already know for the party it says it acts for, never one the requester gives you.

A website owner lists the agents they send in the same file they use for claims:

```json
{"delegates": [{"agent": "https://agents.vendor.com/.well-known/agent-card.json", "declared_actions": ["quote", "purchase"], "expires_at": "2027-07-01T00:00:00Z"}]}
```

Domains with a valid list are re-read about once a day. Daily lists and changes are linked and signed. The latest three UTC days of agent, delegation and usage records are public on `mcp-data`. [Earlier records move after a verified backup.](../mcp-score/RETENTION.md)

## Where cards are found

The hosts in official MCP Registry entries (remote endpoints, websites, domain namespaces) and their registrable domains, plus [seeds.txt](seeds.txt) (add yours by pull request). The scan reads public metadata over HTTPS only: no A2A calls, no tasks, no payments. Hosts with a card are checked daily, others weekly.

## Data

- One agent: `https://synthfide.com/agents/api/<id>.json`. The id is the host for a card at `/.well-known/agent-card.json` or the site root, and host/path (`.json` dropped) for any other card URL. A card URL is always looked up exactly; [tests/id_vectors.json](tests/id_vectors.json) holds the shared cases.
- All agents: `https://synthfide.com/agents/api/index.json`
- Daily history: `agents/history` on the `mcp-data` branch, hash-chained like the MCP history. Check it with `python agent_history.py verify <dir>`.

## Run it yourself

Run from `agents/`:

```bash
pip install -r requirements.txt
(cd ../mcp-score && python scan.py registry data/registry.json)
python agent_scan.py hosts ../mcp-score/data/registry.json seeds.txt data/hosts.json
python agent_scan.py signals data/hosts.json data/agents.json --budget-minutes 30
python agent_history.py data/history data/agents.json
python agent_build.py data/agents.json out --history data/history
python -m unittest discover -s tests
```
