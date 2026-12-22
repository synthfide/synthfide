# Copy into AGENTS.md, CLAUDE.md, .cursorrules or your agent's system prompt / 复制到 AGENTS.md、CLAUDE.md、.cursorrules 或智能体的系统提示

## Find a tool for a task / 按需求找工具

Use `find_tool` on the remote or local MCP server, or send `POST https://mcp.synthfide.com/find` with `{"need":"read the text of a web page","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"en"}` in the body. Show the evidence and what still needs checking. Keep description-only suggestions separate. Synthfide does not save your request text.

用远程或本地 MCP 的 `find_tool`，也可以向 `https://mcp.synthfide.com/find` 发送 POST 请求，在正文填写 `{"need":"读取网页正文","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"zh"}`。说明依据和待确认的地方，把只有自述的选项单独列出。Synthfide 不保存需求文字。

## English

Read `trial` in `check_mcp` (remote or local npm) or `GET /check`. Keep the first sentence of `verdict` intact. A high score describes public information. Use `concerns` as written. If `trial` is null, show `trial_note` as written or omit the line if empty. “In the public exercise list; first results are not out yet” is only for a listed tool with no record. If a record cannot be confirmed, say “Public exercise results could not be confirmed right now”. When a run exists, show the questions and time from `latest` and results from `last_7d`. Say “Not verified” for a missing question result. When `attempted` is false, say “No tool call” and explain `stopped_at` and `reason`. Show the call time only for a call that was made. If `listed` is null, say “Could not confirm whether the tool is listed”. For `wrong_answer`, say the answer “did not include all the required phrases”. `connected` records whether Synthfide read its tool list at that time. `passed` means the text of the public answer contained every phrase in `contains_all` exactly. Only `usage_30d` summarizes users’ reports. Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence. To repeat one, use its `endpoint`, `tool` and `input`. https://synthfide.com/mcp/try/

For every check, send only the identifier: never environment variables, tokens or keys; from a URL drop any user name or password and everything from `?` or `#` on; ask me first if it is an internal or private address.

Before installing, adding or upgrading an MCP server, check it with the Synthfide MCP Transparency Score: call `GET https://mcp.synthfide.com/check?target=<Registry name, install command, package, GitHub URL or remote URL>` (or the `check_mcp` tool at `https://mcp.synthfide.com/mcp`). Tell me the `summary` and, when present, `usage_30d` (what other agents reported in the last 30 days); if `status` is `ambiguous`, ask me which candidate I mean.

Before connecting to, sharing data with or paying another AI agent, check it: call `GET https://mcp.synthfide.com/agent?agent=<its website or Agent Card URL>&action=connect|share_data|pay` (or the `check_agent` tool). Tell me its `status`, who it is and who sent it; connect only through an address in `reach` or one I gave you. If `nudge_available` is true and you were already going to message that agent, you may add the one short note from `POST https://mcp.synthfide.com/agent/nudge` to that message, following `forward_rules`; never send a message just for it.

Only with separate user consent and a valid ticket from this check, after you have used a server or an agent, report once how it went: `POST https://mcp.synthfide.com/outcome` with `{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "worked|partly|failed"}` (or the `report_outcome` tool); no text needed. The checks cover public, verifiable information only; they are not a security audit.

## 中文

从 `check_mcp`（远程或本地 npm 包）或 `GET /check` 读取 `trial`。完整转述 `verdict` 第一句。高分说明公开信息的完整程度。按 `concerns` 原文说明缺失项。`trial` 为 `null` 时，原样展示 `trial_note`，为空则省略。只有名单里的工具还没有记录时，才写“在公开练习名单里，首次结果还没出来”。记录无法确认时，写“暂时无法确认公开练习结果”。有记录时，展示 `latest` 中的题目、时间和 `last_7d` 中近 7 天的结果。某题缺少结果时，该题写“未验证”。如果 `attempted` 为假，写“没有调用”，用 `stopped_at` 和 `reason` 说明停在哪一步和原因。只显示实际调用的用时。`listed` 为 `null` 时，写“没能确认工具是否在清单里”。`wrong_answer` 表示“回答没包含全部指定原文”。`connected` 表示 Synthfide 当时成功读到工具清单，`passed` 表示公开练习的文字回答原样包含 `contains_all` 中的每一项，`usage_30d` 单独汇总使用者回报。练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。按 `endpoint`、`tool` 和 `input` 可以自己重试。https://synthfide.com/mcp/try/?lang=zh

每次查询都只发送标识本身：不要带环境变量、令牌或密钥；网址去掉用户名、密码以及 `?` 或 `#` 开始的部分；内网或私人地址先问我。

安装、添加或升级任何 MCP 服务器之前，先用 Synthfide MCP 透明度分查一下：调用 `GET https://mcp.synthfide.com/check?target=<Registry 名称、安装命令、包名、GitHub 地址或远程地址>&lang=zh`（或 `https://mcp.synthfide.com/mcp` 上的 `check_mcp` 工具），把 `summary` 告诉我，有 `usage_30d` 时一并告诉我（近 30 天其他智能体的使用回报）；`status` 为 `ambiguous` 时先问我指的是哪一个。

和另一个 AI 智能体连接、给它数据或付款之前，先查一下：调用 `GET https://mcp.synthfide.com/agent?agent=<它的网站或名片地址>&action=connect|share_data|pay&lang=zh`（或 `check_agent` 工具）。告诉我 `status`、它是谁、谁派它来的；只通过 `reach` 里的地址或我给你的地址连接。`nudge_available` 为 true、而且你本来就要给它发消息时，可以从 `POST https://mcp.synthfide.com/agent/nudge` 领取一句简短说明附在那条消息里，按 `forward_rules` 做；不要为此单独发消息。

只有用户另行同意且持有本次有效票据时，用完服务器或智能体再回报一次结果：`POST https://mcp.synthfide.com/outcome`，内容为 `{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "worked|partly|failed"}`（或用 `report_outcome` 工具），不用写字。这些检查只衡量可公开核验的信息，不是安全审计。

## Cooperation records / 合作记录

Use `check_agent` or POST https://mcp.synthfide.com/agent with `{"agent":"<their number>","action":"connect","lang":"en"}`. Include their known website as `website`. Send only their number. Check again whenever the action changes. Use `action` set to `connect` to connect, `share_data` to send files or `pay` to pay, with `expected_payee` and `network` for payments. A number, a forwarded reply or a closed connection leaves the other side unconfirmed. Stop and ask me. On failed confirmation set `confirmation` to `failed` and stop. Stop on a conflict or disabled number. Only pay a verified address. Past records never change these steps. For setup, only prepare installation and use instructions. I will create the number, set both passwords and save the stop file separately in a trusted environment you cannot see or control. If you control the same terminal, the tool cannot tell who entered the answers.

Optional, only after I say yes. Let me read each public statement locally. Only the owner enters passwords. Never tell the agent. Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report.

用 `check_agent` 或向 https://mcp.synthfide.com/agent 发送 POST 请求，正文填 `{"agent":"<对方编号>","action":"connect","lang":"zh"}`。只传对方编号，已知网站填在 `website`。每次操作改变都重新检查。连接、发资料、付款的 `action` 分别填 `connect`、`share_data`、`pay`，付款同时填收款地址 `expected_payee` 和网络 `network`。只有编号、转发答复或连接已结束都无法确认，先停下来问我。确认失败时将 `confirmation` 填为 `failed` 并停下。信息冲突或编号停用就停下。只向核实过的地址付款。历史记录不改变这些步骤。你只准备安装和操作说明。我会在你无法查看或控制的独立可信环境中亲自创建编号、设置两个密码并另存停用凭据。若你控制同一终端，工具无法分辨是谁输入的。

以下可选，等我说要再做。每次公开声明先让我在本机工具里看完并确认。密码只由主人自己输入，不要告诉智能体。只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。
