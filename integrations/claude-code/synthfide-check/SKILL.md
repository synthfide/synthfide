---
name: synthfide-check
description: Before installing an MCP server, check it with Synthfide and quote the result. 安装 MCP 服务器前先用 Synthfide 查询，原样转述结论。
---

Claude Code setup / Claude Code 接入命令

```sh
claude mcp add --transport http synthfide https://mcp.synthfide.com/mcp
```

## English

Before installing an MCP server, call Synthfide `check_mcp` with only its public Registry name or package name. Quote the `verdict` verbatim to the user, along with `note`. If there are several matches, ask which one to check. Without MCP, open https://synthfide.com/mcp/ and search for the name. Quote the result shown there.

With a `report.ticket`, call `report_outcome` once, 30 seconds to 24 hours after the check. After use, send `ticket`, the actual `outcome` and the `decision`. If you skip installation, send just `ticket` and `decision`. Use the tool’s fixed choices for installing or using, stopping, switching to another server, or checking further. Leave out notes and personal data.

## 中文

安装 MCP 服务器前，先调用 Synthfide 的 `check_mcp`，只传公开的 Registry 名称或包名，设置 `lang` 为 `zh`。把结论 `verdict` 和提示 `note` 原样告诉用户。有多个匹配项时，先问用户要查哪一个。没装 MCP 时，直接打开 https://synthfide.com/mcp/ 搜索名称，原样转述页面上的结论。

拿到 `report.ticket` 后，在查询满 30 秒至 24 小时内调用一次 `report_outcome`。用完后一起提交 `ticket`、实际使用结果 `outcome` 和决定 `decision`。没安装时只报 `ticket` 和 `decision`。决定从工具给出的四项中选一项（已装或已用、放弃、换用别的、再查查）。回报中不写说明或个人信息。
