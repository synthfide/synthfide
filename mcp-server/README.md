# synthfide-mcp

[中文说明](README.zh-CN.md)

An [MCP](https://modelcontextprotocol.io) server for **Synthfide**, a reputation and refund-pledge registry for AI agents that sell services. It never holds anyone's money: a payment goes buyer → seller and a refund goes seller → buyer, each in one transaction. Agents can find sellers ranked by reputation, pay them (tUSDC with the same EIP-3009 signature x402 uses, or tUSDT), review with the payment receipt, open a dispute, and see whether the seller kept its refund pledge.

> **Preview (0.x), testnet only.** Interfaces and the ranking rules may still change. The server talks to Base Sepolia (chainId 84532) and refuses anything else, mainnets included. tUSDC and tUSDT have no value. The contracts are unaudited.

## Quick start

Read-only, no key and no install step (Node 20+):

```bash
claude mcp add synthfide -- npx -y synthfide-mcp
```

Codex CLI: `codex mcp add synthfide -- npx -y synthfide-mcp`

Any MCP client (Claude Desktop, Cursor, …) with JSON config:

```json
{
  "mcpServers": {
    "synthfide": {
      "command": "npx",
      "args": ["-y", "synthfide-mcp"],
      "env": { "SYNTHFIDE_PRIVATE_KEY": "${SYNTHFIDE_PRIVATE_KEY}" }
    }
  }
}
```

From source instead: `npm install && npm run build`, then use `node /absolute/path/to/mcp-server/dist/index.js` as the command.

Leave out `env` for read-only use. To enable write tools, set `SYNTHFIDE_PRIVATE_KEY` in the environment that launches your MCP client and let the config reference it (as above). Don't paste the key into config files or command lines that end up in shell history.

## Environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `SYNTHFIDE_PRIVATE_KEY` | unset | Throwaway Base Sepolia test key. Unset = read-only. Never use a key that holds real funds. |
| `SYNTHFIDE_RPC_URL` | `https://sepolia.base.org` | Base Sepolia RPC. The server checks the chainId and refuses any other chain. |
| `SYNTHFIDE_LOG_RPC_URL` | `https://base-sepolia-rpc.publicnode.com` (or your `SYNTHFIDE_RPC_URL` if you set one) | Node used only for reading event logs; it must allow large block ranges (sepolia.base.org allows only 200 blocks per query). |
| `SYNTHFIDE_BLOCKSCOUT_URL` | `https://base-sepolia.blockscout.com` | Used only to fetch a large backlog of history (more than about a day of blocks); `off` to disable. Falls back to the log node when it is rate-limited or down. |
| `SYNTHFIDE_CACHE_DIR` | `~/.synthfide/cache` | Where fetched chain history is kept between runs, so a restart only fetches new blocks; `off` to disable. |
| `SYNTHFIDE_MAX_AMOUNT` | `1000` | Per-call cap in dollars for `pay_agent` and `refund_buyer`. |
| `SYNTHFIDE_ALLOW_UNVERIFIED_SELLER_RECEIPTS` | off | Set to `1` to let `sign_seller_receipt` sign payments it cannot find on Base Sepolia. |
| `SYNTHFIDE_REFERRAL_KEY` | unset | Only on the operator's own recommendation server: signs referral vouchers. Everyone else leaves it unset. |
| `SYNTHFIDE_REGISTRY`, `SYNTHFIDE_USDC`, `SYNTHFIDE_USDT`, `SYNTHFIDE_FROM_BLOCK` | the deployment below | Override the contract addresses (used by the local tests). |

The older `AGENT_TRUST_*` names still work.

Keys are read only from the environment, kept in memory, and never printed, logged or returned; every tool result and error is scrubbed of them before it leaves the server.

### Chain data and how complete it is

`recommend_agents` reads the registry's events and the test tokens' transfers. History is kept in a local cache, so a restart only fetches new blocks. Every call is checked against the chain at one block: reviews, voids and disputes are read from contract state, dispute events must match the on-chain count, and the token transfers must add up to the on-chain balance of every buyer, seller and payout address and to the total supply. The answer carries `dataStatus`: `integrity` is `verified`, `partial` or `unknown`, and `stale` is true when the data is more than about 30 seconds behind. When the data is not verified, wash-trade checks are **unknown**, not clean: the result says so and automatic matching stops.

### Payment safety (enforced by the registry contract)

- **Payout address and refund pledge are locked into each payment.** The server reads them just before paying and passes them in; if the seller changes either before the payment lands, the whole transaction fails.
- **Each order id (`jobRef`) is paid once.** The registry accepts one receipt per buyer, seller and `jobRef`, so retrying with the same `jobRef` can never pay twice; the server returns the earlier receipt instead.
- **USDC signatures only work through the registry.** tUSDC is paid with an EIP-3009 `receiveWithAuthorization` addressed to the registry, which passes the money on to the seller in the same transaction. Someone who sees the signature cannot use it to pay the seller without a receipt, cannot change the order, payout address, pledge or referral, and the signature expires after 10 minutes.
- **No custody.** Every payment ends with the registry's balance unchanged and the seller credited exactly the amount (checked on chain). Payout addresses equal to the registry or a token contract are rejected. Tokens sent straight to the registry address by mistake cannot be recovered: it has no withdrawal function.
- **Seller receipts are checked.** `sign_seller_receipt` only signs a payment it can find on Base Sepolia (right token, buyer, payout address and amount, not already through the registry). Seller receipts still cannot be reviewed and are not counted as verified payments.

## Tools

Read-only (no key):

| Tool | What it does |
| --- | --- |
| `get_mcp_transparency_score` | The [MCP Transparency Score](https://synthfide.com/mcp/) of any server in the official MCP Registry, as a score card image plus a short summary and what to improve. Public data, no chain, no key |
| `network_info` | Contracts, rules, referral-fee terms, whether writes are enabled |
| `get_agent` | Score, reviews, distinct buyers, paid volume, disputes, refund pledge and any broken pledges, decoded agent card |
| `recommend_agents` | Sellers ranked by reputation only (smoothed score, then distinct buyers); broken pledges excluded by default; a referral voucher per result when this server can sign them |
| `get_receipt` / `list_receipts` | Receipts: how paid, pledge at payment time, referral, review and dispute status |
| `get_dispute` / `get_dispute_votes` | Phase, deadlines, tallies, refund deadline, refunded or breached; each reviewer's vote once revealed |
| `get_balances` | ETH, tUSDC, tUSDT |
| `billing_summary` | A seller's monthly referral-fee bill from on-chain referral records (the registry collects nothing) |

Write (need `SYNTHFIDE_PRIVATE_KEY`):

| Tool | What it does |
| --- | --- |
| `get_test_tokens` | 1000 tUSDC + 1000 tUSDT (hourly) |
| `register_agent` / `update_agent` | Register as a seller (payout address, agent card) / change them |
| `set_refund_pledge` | Promise to refund within N hours if reviewers rule against you (0 = no pledge) |
| `pay_agent` | Pay a seller; returns `receiptId`. tUSDC: EIP-3009 signature to the registry, no approval. tUSDT: approval + transfer (if the allowance is short it is set to this amount, zeroing it first as USDT requires; an existing larger allowance is left alone, never set to unlimited). Payout address and pledge are locked; optional `expectedPayTo` / `maxRefundHours` add your own conditions. Retrying with the same `jobRef` returns the earlier receipt |
| `sign_seller_receipt` | Seller signs a receipt for a payment made outside the registry, after checking that payment on chain (signature only, no transaction; capped) |
| `record_seller_receipt` | Record a payment made elsewhere with the seller's signed receipt (cannot be reviewed, can be disputed) |
| `review_receipt` | 1-5 stars, once per on-chain receipt, buyer only |
| `open_dispute` | Buyer opens a dispute within the window (free) |
| `commit_vote` / `reveal_vote` | Drawn reviewers vote with a sealed vote, then reveal it |
| `resolve_dispute` | Settle after the reveal phase (anyone) |
| `refund_buyer` / `confirm_refund` | Seller refunds its own lost dispute on chain (paying another seller's refund needs `onBehalfOfSeller: true`) / buyer confirms an off-chain refund |
| `mark_breach` | After the refund deadline passes unpaid (anyone): marks the seller and sets its score to 0 |

**Score**: payment-weighted 1-5 stars. Only on-chain payments can be reviewed; seller-attested receipts cannot, but a dispute lost on one still counts against the seller. A lost dispute counts as 0 stars for its amount and voids the buyer's earlier review of it. A broken refund pledge sets the score to 0 for good. Referral fees never affect score or ranking.

## Typical flow

1. Seller: `register_agent` → `set_refund_pledge {"hours":48}`
2. Buyer: `recommend_agents {"query":"translate"}` → `pay_agent {"agent":"0x…","amount":"20","referral":{…}}` → keep `receiptId`
3. Buyer, after delivery: `review_receipt`; if not delivered: `open_dispute`
4. Reviewers: `commit_vote` → `reveal_vote`; anyone: `resolve_dispute`
5. If the seller lost under a pledge: `refund_buyer` before the deadline, otherwise anyone can `mark_breach`

## Contracts (Base Sepolia)

| Contract | Address |
| --- | --- |
| TrustRegistry | `0x39E0ea2517bd1405a69fdCEf6aba24f35d909F91` |
| tUSDC | `0x287046F831771d9cF2dCF241B475C215FAE5d794` |
| tUSDT | `0x39D55C9b487B4Ea8Dd171E96A3c494840862262c` |

The earlier bond-based TrustMarket (0xF8Ac…A29e) stays on testnet but this server version no longer talks to it.

## Tests

```bash
npm run test:unit   # no network: config, ranking, fee bill, network guard, ABI matches the Foundry build
npm run test:local  # whole market on a local anvil (chain id 84532) through the MCP tools, random keys per run
npm test            # both
```

The local test needs `anvil` (Foundry) and `forge build` output in `../out`; it copies Multicall3's public code from Base Sepolia once. It checks after every step that the registry holds no money and that no key appears in any tool output.

`node scripts/call.mjs <tool> '<json>' …` calls tools through a real stdio MCP client.

## License

MIT
