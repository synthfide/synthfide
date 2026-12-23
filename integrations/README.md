# Synthfide integrations

[简体中文](README.zh.md)

Commit one package to your project. Everyone who opens the project then gets the same Synthfide setup and the same instruction to check MCP servers before installing them. Some tools ask each person to approve a project's MCP setup once.

The easiest way: open [synthfide.com/mcp/use](https://synthfide.com/mcp/use/), open "For teams that write code", copy the text there and send it to your coding agent. It adds the files below and shows you the change before anything is committed.

When a config file already exists, add only the `synthfide` entry and keep everything else. If it already has a different `synthfide` entry, keep it and compare the two yourself. Do not commit if any of these files holds keys, tokens or login headers, or already has changes you have not committed.

| Tool | Files to commit |
| --- | --- |
| Claude Code | [SKILL.md](claude-code/synthfide-check/SKILL.md) as `.claude/skills/synthfide-check/SKILL.md`; [mcp.json](claude-code/mcp.json) as `.mcp.json`; [the line](claude-code/CLAUDE-snippet.md) appended to `CLAUDE.md` |
| Cursor | [synthfide-check.mdc](cursor/synthfide-check.mdc) as `.cursor/rules/synthfide-check.mdc`; [mcp.json](cursor/mcp.json) as `.cursor/mcp.json` |
| Codex | [the snippet](agents-md/snippet.md) appended to `AGENTS.md`; [config.toml](codex/config.toml) as `.codex/config.toml` |
| Other assistants | [the snippet](agents-md/snippet.md) appended to `AGENTS.md`, and the remote address `https://mcp.synthfide.com/mcp?via=direct&m=package` in the tool's remote server settings |

The packages only ask the assistant to call `check_mcp` and quote the verdict verbatim. Without MCP, open [Synthfide search](https://synthfide.com/mcp/) and search by public name.

To check one server from a terminal, use [MCPorter](https://github.com/openclaw/mcporter) with no setup. Put a Registry name or an install command after `target=`:

```sh
npx mcporter call https://mcp.synthfide.com/mcp.check_mcp target=io.github.github/github-mcp-server
npx mcporter call https://mcp.synthfide.com/mcp.check_mcp "target=npx -y @modelcontextprotocol/server-filesystem"
```

Reports are off by default. If you agree to send them, add [the reporting section](reports.md): it lists what a report holds, and a report never holds text. See [usage reports](../mcp-server/README.md#usage-reports).
