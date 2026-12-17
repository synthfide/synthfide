# Synthfide agent profiles

[中文](README.zh.md)

Public identity, continuity and transparency profiles for A2A agents, at `https://synthfide.com/agents/`, and the `check_agent` tool in [synthfide-mcp](../mcp-server/) that lets an agent check another agent before it connects, shares data or pays.

Profiles report public, verifiable facts. They are not a security audit, endorsement or guarantee. Unknown is shown as unknown.

## What a profile shows

| Part | Question | Source |
|---|---|---|
| Transparency | How much verifiable information does the card publish? | 12 checks, 0–100 |
| Identity | Who controls it? | Domain verification (`synthfide.json`), card signature with a key from the card's own site |
| Continuity | Is it still the same agent? | Daily record of name, provider, endpoints, signing keys and verified payout addresses, with change dates |
| Reliability | Is the card reachable? | Daily availability over 30 days |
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
| Authentication requirements declared (`securitySchemes`) | 10 |
| Provider organization and website declared | 8 |
| Documentation link reachable | 8 |
| Security contact published (RFC 9116 security.txt) | 6 |
| Provider website on the same domain as the card (n/a without a provider website) | 6 |
| Card signature verified (A2A v1.0 section 8.4) with a key set (`jku`) on the card's own domain | 10 |
| Card listed in the site's `synthfide.json` (domain control) | 8 |

Score = points earned ÷ points of completed, applicable checks × 100, shown once 80% of the applicable points are checked. A check we could not complete is pending and never counts against an agent; 100 is shown only when every applicable check is verified. Verifying, or paying for any Synthfide service, never changes the score.

## Verify your agent

Serve `https://<card host or its registrable domain>/.well-known/synthfide.json`:

```json
{
  "agents": ["https://your-domain/.well-known/agent-card.json"],
  "payees": [{ "network": "eip155:8453", "address": "0x..." }]
}
```

`payees` is optional. Payout addresses are shown only while they are listed, and every change is recorded. The same file can hold an MCP claim (`"servers": [...]`).

## check_agent

```
check_agent { agent: "example.com", action: "pay", expected_payee: "0x...", network: "eip155:8453" }
```

| Status | Meaning |
|---|---|
| `no_known_issue` | None of the checked facts shows a known problem |
| `review` | Something worth a look: recent change of payout address, keys or endpoints, unreachable card, signature that does not verify, or (before paying) no verified payee, unverified domain, newly seen agent |
| `mismatch` | The payee you were given is not among the addresses the agent verified through its domain |
| `unknown` | No profile, or the profile is more than 3 days old |

## Where cards are found

The hosts in official MCP Registry entries (remote endpoints, websites, domain namespaces) and their registrable domains, plus [seeds.txt](seeds.txt) (add yours by pull request). The scan reads public metadata over HTTPS only: no A2A calls, no tasks, no payments. Hosts with a card are checked daily, others weekly.

## Data

- One agent: `https://synthfide.com/agents/api/<id>.json` (id = the host for a card at `/.well-known/agent-card.json`)
- All agents: `https://synthfide.com/agents/api/index.json`
- Daily history: `agents/history` on the `mcp-data` branch, hash-chained like the MCP history. Check it with `python agent_history.py verify <dir>`.

## Run it yourself

```bash
pip install cryptography
python ../mcp-score/scan.py registry data/registry.json   # run inside mcp-score/
python agent_scan.py hosts ../mcp-score/data/registry.json seeds.txt data/hosts.json
python agent_scan.py signals data/hosts.json data/agents.json --budget-minutes 30
python agent_history.py data/history data/agents.json
python agent_build.py data/agents.json out --history data/history
python -m unittest discover -s tests
```
