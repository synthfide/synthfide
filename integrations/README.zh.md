# 接入 Synthfide

[English](README.md)

把一个接入包提交进项目。之后打开这个项目的每个人，都有同一份 Synthfide 配置，也有同一条"装 MCP 服务器前先查一下"的规则。有些工具会让每个人确认一次项目里的 MCP 配置。

最简单的办法：打开 [synthfide.com/mcp/use](https://synthfide.com/mcp/use/)，点开"写代码的团队"，复制里面那段话，发给你的编程智能体。它会加好下面的文件，提交前先把改动给你看。

配置文件已经存在时，只加入 `synthfide` 这一项，其他内容保持不变。如果里面已经有一个不一样的 `synthfide` 项，保留原样，自己对比一下。如果这些文件里有密钥、令牌或登录用的请求头，或者有还没提交的改动，先不要提交。

| 工具 | 要提交的文件 |
| --- | --- |
| Claude Code | [SKILL.md](claude-code/synthfide-check/SKILL.md) 保存为 `.claude/skills/synthfide-check/SKILL.md`；[mcp.json](claude-code/mcp.json) 保存为 `.mcp.json`；[这一行](claude-code/CLAUDE-snippet.md)追加到 `CLAUDE.md` |
| Cursor | [synthfide-check.mdc](cursor/synthfide-check.mdc) 保存为 `.cursor/rules/synthfide-check.mdc`；[mcp.json](cursor/mcp.json) 保存为 `.cursor/mcp.json` |
| Codex | [通用片段](agents-md/snippet.md)追加到 `AGENTS.md`；[config.toml](codex/config.toml) 保存为 `.codex/config.toml` |
| 其他助手 | [通用片段](agents-md/snippet.md)追加到 `AGENTS.md`，并在工具的远程服务器设置里填写 `https://mcp.synthfide.com/mcp?via=direct&m=package` |

接入包只请助手调用 `check_mcp`，把结论原样告诉用户。没装 MCP 时，直接打开 [Synthfide 搜索页](https://synthfide.com/mcp/)，用公开名称搜索。

在终端里查一个服务器，可以直接用 [MCPorter](https://github.com/openclaw/mcporter)，不用任何配置。把 Registry 名称或安装命令写在 `target=` 后面：

```sh
npx mcporter call https://mcp.synthfide.com/mcp.check_mcp target=io.github.github/github-mcp-server
npx mcporter call https://mcp.synthfide.com/mcp.check_mcp "target=npx -y @modelcontextprotocol/server-filesystem"
```

回报默认关闭。如果你同意回报，加上[回报段落](reports.md)：里面列出回报包含的内容，回报不含文字。详见[使用回报](../mcp-server/README.zh-CN.md#使用回报)。
