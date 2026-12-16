# Synthfide integration preview

> **Pre-launch. Nothing described here is available yet.**
> This page describes the proposed integration. Flows, endpoints and package names will change before launch.
>
> Do not connect a wallet, sign messages or send funds to register for Synthfide at this stage.

## Proposed seller onboarding

Seller registration is not available yet.

1. **Verify your pay-to address.** The planned flow may let sellers verify control of their x402 pay-to address with a wallet signature. No deposit and no token.
2. **(Optional) Publish a refund pledge.** Sellers may publish their own refund terms, for example "refund if the response is empty". Any refund would be the seller's responsibility. Synthfide does not guarantee, fund or enforce refunds.
3. **Reputation badge.** We are considering badges and x402 metadata integrations. Neither is currently available.

The proposed review system would allow eligible buyers to submit reviews linked to verified x402 payments. Eligibility and scoring rules are still being developed.

## Proposed buyer integration

Planned score lookup (not available yet):

```
GET /score/{seller_address}
```

Proposed response fields: reputation score, verified review count and published seller refund terms.

MCP integration (testnet preview): buyer agents can find sellers ranked by reputation, pay, review and open disputes through the [Synthfide MCP server](../mcp-server/) on Base Sepolia (`npx -y synthfide-mcp`). Test tokens only; no mainnet yet.

Reputation scores are intended as informational signals only. They do not guarantee seller identity, service quality, transaction safety, refunds or future performance. Buyers remain responsible for their payment decisions.

## Pricing

Pricing is under development. A free tier for score lookups is planned, and a referral-based model for sellers is being explored. Our intended policy is that referral fees will not influence reputation scores or ranking.

## Disputes

Dispute review is under consideration. A future process may provide a non-binding assessment of whether a seller's published refund conditions were met. No dispute resolution service or guaranteed outcome is currently offered.
