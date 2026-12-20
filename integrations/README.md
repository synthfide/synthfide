# Synthfide integrations

[简体中文](README.zh.md)

Choose one template for your project. Each file contains English and Chinese instructions and a one-line remote setup example.

| Tool | Where to put the template |
| --- | --- |
| Claude Code | Save [SKILL.md](claude-code/synthfide-check/SKILL.md) as `.claude/skills/synthfide-check/SKILL.md`. |
| Cursor | Save [synthfide-check.mdc](cursor/synthfide-check.mdc) as `.cursor/rules/synthfide-check.mdc`. |
| Other assistants | Append [the snippet](agents-md/snippet.md) to the project's `AGENTS.md`. |

Connect Synthfide once. In Claude Code, run `claude mcp add --transport http synthfide https://mcp.synthfide.com/mcp`. For Cursor, merge the template's `synthfide` entry into `mcpServers` in `.cursor/mcp.json`. For other clients, use their remote server settings with `https://mcp.synthfide.com/mcp`.

Before installation, the instructions ask the assistant to call `check_mcp` and quote the result verbatim. Without MCP, open [Synthfide search](https://synthfide.com/mcp/) and search by public name.

With a ticket, send one [report](../mcp-server/README.md#usage-reports) from 30 seconds to 24 hours after the check. After use, report the result and decision together. If you skip installation, send just the decision with the ticket. A web search alone gives no ticket.
