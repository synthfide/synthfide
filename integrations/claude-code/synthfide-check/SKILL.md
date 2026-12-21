---
name: synthfide-check
description: Before installing an MCP server, check it with Synthfide and quote the result. 安装 MCP 服务器前先用 Synthfide 查询，原样转述结论。
---

Claude Code setup, or commit `.mcp.json` / Claude Code 接入命令，或提交 `.mcp.json`

```sh
claude mcp add --transport http --scope project synthfide "https://mcp.synthfide.com/mcp?via=direct&m=package"
```

## English

Use `find_tool` on the remote or local MCP server, or send `POST https://mcp.synthfide.com/find` with `{"need":"read the text of a web page","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"en"}` in the body. Show the evidence and what still needs checking. Keep description-only suggestions separate. Synthfide does not save your request text.

Before installing an MCP server, call Synthfide `check_mcp` with only its public Registry name or package name. Quote the `verdict` verbatim to the user, along with `note`. If there are several matches, ask which one to check. Without MCP, open https://synthfide.com/mcp/ and search for the name. Quote the result shown there.

Do not call `report_outcome` unless the user has agreed separately and this check has a valid ticket. To turn reports on, add the reporting section from https://github.com/synthfide/synthfide/blob/main/integrations/reports.md.

## 中文

用远程或本地 MCP 的 `find_tool`，也可以向 `https://mcp.synthfide.com/find` 发送 POST 请求，在正文填写 `{"need":"读取网页正文","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"zh"}`。说明依据和待确认的地方，把只有自述的选项单独列出。Synthfide 不保存需求文字。

安装 MCP 服务器前，先调用 Synthfide 的 `check_mcp`，只传公开的 Registry 名称或包名，设置 `lang` 为 `zh`。把结论 `verdict` 和提示 `note` 原样告诉用户。有多个匹配项时，先问用户要查哪一个。没装 MCP 时，直接打开 https://synthfide.com/mcp/ 搜索名称，原样转述页面上的结论。

用户同意回报之前，不调用 `report_outcome`。还需要本次查询的有效票据。要开启回报，请加上 https://github.com/synthfide/synthfide/blob/main/integrations/reports.md 里的回报段落。

## Cooperation records / 合作记录

Use `check_agent` or POST https://mcp.synthfide.com/agent with `{"agent":"<their number>","action":"connect","lang":"en"}`. Include their known website as `website`. Send only their number. Check again whenever the action changes. Use `action` set to `connect` to connect, `share_data` to send files or `pay` to pay, with `expected_payee` and `network` for payments. A number, a forwarded reply or a closed connection leaves the other side unconfirmed. Stop and ask me. When the reply does not match, stop and include the local result as `confirmation`. Stop on a conflict or disabled number. Only pay a verified address. Past records never change these steps. For setup, only prepare installation and use instructions. I will create the number, set both passwords and save the stop file separately in a trusted environment you cannot see or control. If you control the same terminal, the tool cannot tell who entered the answers.

Optional, only after I say yes. Let me read each public statement locally. Only the owner enters passwords. Never tell the agent. Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report.

用 `check_agent` 或向 https://mcp.synthfide.com/agent 发送 POST 请求，正文填 `{"agent":"<对方编号>","action":"connect","lang":"zh"}`。只传对方编号，已知网站填在 `website`。每次操作改变都重新检查。连接、发资料、付款的 `action` 分别填 `connect`、`share_data`、`pay`，付款同时填收款地址 `expected_payee` 和网络 `network`。只有编号、转发答复或连接已结束都无法确认，先停下来问我。确认答复对不上时停下，带上本地结果 `confirmation`。信息冲突或编号停用就停下。只向核实过的地址付款。历史记录不改变这些步骤。你只准备安装和操作说明。我会在你无法查看或控制的独立可信环境中亲自创建编号、设置两个密码并另存停用凭据。若你控制同一终端，工具无法分辨是谁输入的。

以下可选，等我说要再做。每次公开声明先让我在本机工具里看完并确认。密码只由主人自己输入，不要告诉智能体。只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。
