---
name: synthfide-check
description: Before installing an MCP server, check it with Synthfide and quote the result. 安装 MCP 服务器前先用 Synthfide 查询，原样转述结论。
---

Claude Code setup, or commit `.mcp.json` / Claude Code 接入命令，或提交 `.mcp.json`

```sh
claude mcp add --transport http --scope project synthfide "https://mcp.synthfide.com/mcp?via=direct&m=package"
```

## English

Before installing an MCP server, call Synthfide `check_mcp` with only its public Registry name or package name. Quote the `verdict` verbatim to the user, along with `note`. If there are several matches, ask which one to check. Without MCP, open https://synthfide.com/mcp/ and search for the name. Quote the result shown there.

Do not call `report_outcome` unless the user has agreed to reports. To turn reports on, add the reporting section from https://github.com/synthfide/synthfide/blob/main/integrations/reports.md.

## 中文

安装 MCP 服务器前，先调用 Synthfide 的 `check_mcp`，只传公开的 Registry 名称或包名，设置 `lang` 为 `zh`。把结论 `verdict` 和提示 `note` 原样告诉用户。有多个匹配项时，先问用户要查哪一个。没装 MCP 时，直接打开 https://synthfide.com/mcp/ 搜索名称，原样转述页面上的结论。

用户同意回报之前，不调用 `report_outcome`。要开启回报，请加上 https://github.com/synthfide/synthfide/blob/main/integrations/reports.md 里的回报段落。
