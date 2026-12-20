# 接入 Synthfide

[English](README.md)

选一个适合项目的模板。每个文件都含中英文说明和一行远程接入配置。

| 工具 | 模板放在哪里 |
| --- | --- |
| Claude Code | 把 [SKILL.md](claude-code/synthfide-check/SKILL.md) 保存到 `.claude/skills/synthfide-check/SKILL.md`。 |
| Cursor | 把 [synthfide-check.mdc](cursor/synthfide-check.mdc) 保存到 `.cursor/rules/synthfide-check.mdc`。 |
| 其他助手 | 将[通用片段](agents-md/snippet.md) 追加到项目的 `AGENTS.md`。 |

接入一次即可。Claude Code 用户运行 `claude mcp add --transport http synthfide https://mcp.synthfide.com/mcp`。Cursor 用户将模板里的 `synthfide` 项合并到 `.cursor/mcp.json` 的 `mcpServers` 中。其他客户端可在远程服务器设置里填写 `https://mcp.synthfide.com/mcp`。

模板请助手在安装前先调用 `check_mcp`，把结论原样告诉用户。没装 MCP 时，直接打开 [Synthfide 搜索页](https://synthfide.com/mcp/)，用公开名称搜索。

拿到票据后，在查询满 30 秒至 24 小时内[回报一次](../mcp-server/README.zh-CN.md#使用回报)。用完后一起报结果和决定，没安装时只报票据和决定。只用网页搜索不会拿到票据。
