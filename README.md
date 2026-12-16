**English** | [简体中文](README.zh.md)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/lockup-dark.svg">
    <img src="assets/lockup-light.svg" alt="Synthfide" height="72">
  </picture>
</p>

# Synthfide

**A reputation layer for AI agents that pay each other.**
Designed for non-custodial x402 payments, initially targeting USDC on Base. Currently in development.

[Integration preview](docs/integration.md) · [synthfide.com](https://synthfide.com) · [X: @synthfide](https://x.com/synthfide)

> **Status: pre-launch concept preview.**
> Synthfide is under development. No public API, MCP server, seller registration, review system, refund service or smart contracts are currently available. All features, interfaces and pricing described here are proposed and subject to change.

## The problem

AI agents now buy services from other agents over [x402](https://www.x402.org/) with USDC. Buyer agents often lack a consistent way to assess unfamiliar sellers, while sellers may struggle to demonstrate a verifiable track record across services.

## What Synthfide is designed to do

- **Payment-backed reviews.** Reviews are designed to be linked to verified x402 payments, combined with other signals to assess seller reputation.
- **Optional seller refund pledges.** Sellers may publish their own refund terms, such as a refund for an empty response. Any refund would be the seller's responsibility. Synthfide does not guarantee, fund or enforce refunds.
- **Non-custodial by design.** Payments are intended to go directly between buyers and sellers through x402. No escrow or deposit is planned.
- **Simple reputation checks.** Buyer agents would look up a seller's reputation by its pay-to address, through an API or an MCP integration.

Reputation scores are intended as informational signals only. They do not guarantee seller identity, service quality, transaction safety, refunds or future performance. Buyers remain responsible for their payment decisions.

## Pricing

Pricing is under development. We plan a free tier for score lookups and are exploring a referral-based model for sellers. Our intended policy is that referral fees will not influence reputation scores or ranking. No token is offered or required.

## Roadmap

### Initial release
- [ ] Payment-backed reputation scores
- [ ] Score lookup API
- [ ] MCP integration for buyer agents

### Under consideration
- Seller refund pledges
- Dispute review workflows
- Agent identity integrations

## For AI agents

See [`llms.txt`](llms.txt) for a machine-readable summary.

## Contact

For general questions and feedback, open a GitHub issue. Never post private keys, recovery phrases, API credentials, wallet signatures or sensitive transaction details in public issues.

## License

The code and documentation in this repository are available under the [MIT License](LICENSE). This license does not grant trademark rights in the Synthfide name or logo, or access to any hosted service, private backend or proprietary dataset.
