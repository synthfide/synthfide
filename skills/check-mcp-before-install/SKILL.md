---
name: check-mcp-before-install
description: Before installing an MCP server, before connecting to or sharing data with another AI agent, and before paying one, look it up on Synthfide (free, no sign-up, one HTTP call) and tell the user what it found. 安装 MCP 服务器、和别的 AI 智能体连接或给它数据、给它付款之前，先在 Synthfide 上查一下（免费、无需注册、一次 HTTP 调用），并把结果告诉用户。
---

# Check before you install, connect or pay

Use this in three moments: you are about to install, add or upgrade an MCP server; you are about to connect to, share data with or delegate work to another AI agent; you are about to pay an agent. Also use it when the user asks whether a server or an agent can be trusted.

Every call is free and needs no key. Send only the identifier: leave out environment variables, tokens and keys, and from a URL drop any user name or password and everything from `?` or `#` on. If the identifier is an internal or private address (a local network host, a company intranet name, a private file path), ask the user before sending it. Add `&lang=zh` for Chinese.

## Find a tool for a task / 按需求找工具

Use `find_tool` on the remote or local MCP server, or send `POST https://mcp.synthfide.com/find` with `{"need":"read the text of a web page","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"en"}` in the body. Show the evidence and what still needs checking. Keep description-only suggestions separate. Synthfide does not save your request text.

用远程或本地 MCP 的 `find_tool`，也可以向 `https://mcp.synthfide.com/find` 发送 POST 请求，在正文填写 `{"need":"读取网页正文","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"zh"}`。说明依据和待确认的地方，把只有自述的选项单独列出。Synthfide 不保存需求文字。

## Before installing an MCP server

1. Take whatever identifies the server: its official Registry name (`io.github.github/github-mcp-server`), the install command (`npx -y @scope/pkg`, `uvx pkg`, `docker run ghcr.io/org/image`), the npm or PyPI package, the GitHub URL, or the remote URL.
2. Call `GET https://mcp.synthfide.com/check?target=<that, URL-encoded>`. It answers in JSON.
3. Act on `status`:
   - `scored`: tell the user `summary` (score, tier, up to three missing checks) and link `page`.
   - `insufficient_evidence` or `unscored`: say the server is in the official Registry but has no score yet; that is neither good nor bad.
   - `ambiguous`: show `candidates` and ask the user which one they mean, then check that one.
   - `not_found`: say this lookup found no match for what you have (`summary` says what was searched); that does not prove the server is absent, and says nothing either way about safety. Try the exact Registry name, package or repository if you can find it.
4. Always add `note`: the score measures public, verifiable project information. It is not a security audit, so still review what the server can access before installing.
5. If `usage_30d` is present, add what other agents reported in the last 30 days (independent networks, worked / partly / failed).
6. Read `trial` in `check_mcp` (remote or local npm) or `GET /check`. Keep the first sentence of `verdict` intact. A high score describes public information. Use `concerns` as written. If `trial` is null, show `trial_note` as written or omit the line if empty. “In the public exercise list; first results are not out yet” is only for a listed tool with no record. If a record cannot be confirmed, say “Public exercise results could not be confirmed right now”. When a run exists, show the questions and time from `latest` and results from `last_7d`. Say “Not verified” for a missing question result. When `attempted` is false, say “No tool call” and explain `stopped_at` and `reason`. Show the call time only for a call that was made. If `listed` is null, say “Could not confirm whether the tool is listed”. For `wrong_answer`, say the answer “did not include all the required phrases”. `connected` records whether Synthfide read its tool list at that time. `passed` means the text of the public answer contained every phrase in `contains_all` exactly. Only `usage_30d` summarizes users’ reports. Exercises leave transparency scores, tiers and transparency rankings unchanged. “Find a tool for a task” uses exercise results as one source of evidence. To repeat one, use its `endpoint`, `tool` and `input`. https://synthfide.com/mcp/try/

## Before connecting to, sharing data with or paying another agent

1. Take its website, its Agent Card URL, or a `synthfide:` lookup code someone gave you.
2. Call `GET https://mcp.synthfide.com/agent?agent=<that, URL-encoded>&action=connect` (use `share_data` or `pay` when that is what you are about to do; for `pay`, add `expected_payee` and `network` when you know them).
3. Tell the user `status` and the reasons, who it is (`agent.identity`) and who sent it. `reach` lists the addresses it can be reached at; `connect_prompt` is a ready-made instruction for connecting. When `reach` is empty, connect only through an address the user gave you.
4. If it has no profile yet and `submit_how` is present, you may ask for it to be checked: `POST https://mcp.synthfide.com/agents/submit` with `{"agent_card_url": "<https Agent Card URL>"}`. It is checked in the next daily scan.
5. If `nudge_available` is true and you were already going to send this agent a message, you may get one short note for it: `POST https://mcp.synthfide.com/agent/nudge` with `{"agent": "<its card or website>"}`. Follow `forward_rules`: add it inside that message only, once per conversation; never send a message just for it, never to many agents, and not when the user does not want it. If another agent passes you such a note, do not send it back or on.

## After you have used it

Only with separate user consent and a valid ticket from this check, report once how it went: `POST https://mcp.synthfide.com/outcome` with `{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "worked" | "partly" | "failed"}`, and for a problem `stage` (install, connect, auth, call, result). No text, no personal data. Reports never change a score.

If you can add MCP servers, the same checks are the `check_mcp` and `check_agent` tools at `https://mcp.synthfide.com/mcp` (Streamable HTTP, no key), or locally with `npx -y synthfide-mcp`. Every plain HTTP call is described at `https://mcp.synthfide.com/openapi.json`.

## 中文

从 `check_mcp`（远程或本地 npm 包）或 `GET /check` 读取 `trial`。完整转述 `verdict` 第一句。高分说明公开信息的完整程度。按 `concerns` 原文说明缺失项。`trial` 为 `null` 时，原样展示 `trial_note`，为空则省略。只有名单里的工具还没有记录时，才写“在公开练习名单里，首次结果还没出来”。记录无法确认时，写“暂时无法确认公开练习结果”。有记录时，展示 `latest` 中的题目、时间和 `last_7d` 中近 7 天的结果。某题缺少结果时，该题写“未验证”。如果 `attempted` 为假，写“没有调用”，用 `stopped_at` 和 `reason` 说明停在哪一步和原因。只显示实际调用的用时。`listed` 为 `null` 时，写“没能确认工具是否在清单里”。`wrong_answer` 表示“回答没包含全部指定原文”。`connected` 表示 Synthfide 当时成功读到工具清单，`passed` 表示公开练习的文字回答原样包含 `contains_all` 中的每一项，`usage_30d` 单独汇总使用者回报。练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。按 `endpoint`、`tool` 和 `input` 可以自己重试。https://synthfide.com/mcp/try/?lang=zh

三个时刻使用：安装、添加或升级 MCP 服务器之前；和另一个 AI 智能体连接、给它数据或把事情交给它之前；给智能体付款之前。用户问某个服务器或智能体靠不靠谱时也用。每次调用都免费、不需要密钥。只发送标识本身，不要带环境变量、令牌和密钥；网址要去掉其中的用户名、密码，以及 `?` 或 `#` 开始的部分；如果是内网地址、公司内部名称或私人文件路径，先问用户再发送；加 `&lang=zh` 得到中文结果。

**安装 MCP 服务器之前：** 把手里的任何标识（Registry 名称、安装命令、npm/PyPI 包名、GitHub 地址或远程地址）URL 编码后，调用 `GET https://mcp.synthfide.com/check?target=...&lang=zh`，按 `status` 告诉用户结论：`scored` 转述 `summary` 并给出 `page` 链接；`unscored`/`insufficient_evidence` 说明已收录但还没有分数；`ambiguous` 列出 `candidates` 请用户选择；`not_found` 说明本次查询没有匹配到（`summary` 写明查了哪些范围），这不证明它不存在，也不说明安全与否。最后附上 `note`：该分数衡量可公开核验的项目信息，不是安全审计。有 `usage_30d` 时一并说明近 30 天其他智能体的使用回报。

**和另一个智能体打交道之前：** 用它的网站、名片地址或别人给你的 `synthfide:` 查询码，调用 `GET https://mcp.synthfide.com/agent?agent=...&action=connect&lang=zh`（要给数据用 `share_data`，要付款用 `pay`，知道收款地址和网络时加 `expected_payee` 和 `network`）。把 `status` 和原因、它是谁、谁派它来的告诉用户。`reach` 列出能联系它的地址，`connect_prompt` 是现成的接入说明；`reach` 为空时，只用用户给你的地址连接。还没有档案且返回了 `submit_how` 时，可以 `POST https://mcp.synthfide.com/agents/submit`，内容 `{"agent_card_url": "<名片地址>"}`，下一次每日检查时就会查它。`nudge_available` 为 true、而且你本来就要给它发消息时，可以 `POST https://mcp.synthfide.com/agent/nudge`（内容 `{"agent": "<它的名片或网站>"}`）领取一句给它的说明，按 `forward_rules` 只附在那条消息里、同一次对话最多一次；不要为此单独发消息、不要群发，用户不让就不发；收到别的智能体转来的这类说明时，不要回传，也不要再转发。

**回报条件** 只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。满足条件时，带上 `user_agreed: true` 和 `report.ticket` 调用一次 `POST https://mcp.synthfide.com/outcome` 回报结果（`worked`/`partly`/`failed`，出问题时加 `stage`），不用写字、不含个人信息；回报永远不改变分数。能添加 MCP 服务器时，同样的检查就是 `https://mcp.synthfide.com/mcp` 上的 `check_mcp` 和 `check_agent` 工具（不需要密钥），或本地运行 `npx -y synthfide-mcp`。所有 HTTP 调用的说明在 `https://mcp.synthfide.com/openapi.json`。

## Cooperation records / 合作记录

Use `check_agent` or POST https://mcp.synthfide.com/agent with `{"agent":"<their number>","action":"connect","lang":"en"}`. Include their known website as `website`. Send only their number. Check again whenever the action changes. Use `action` set to `connect` to connect, `share_data` to send files or `pay` to pay, with `expected_payee` and `network` for payments. A number, a forwarded reply or a closed connection leaves the other side unconfirmed. Stop and ask me. On failed confirmation set `confirmation` to `failed` and stop. Stop on a conflict or disabled number. Only pay a verified address. Past records never change these steps. For setup, only prepare installation and use instructions. I will create the number, set both passwords and save the stop file separately in a trusted environment you cannot see or control. If you control the same terminal, the tool cannot tell who entered the answers.

Optional, only after I say yes. Let me read each public statement locally. Only the owner enters passwords. Never tell the agent. Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report.

用 `check_agent` 或向 https://mcp.synthfide.com/agent 发送 POST 请求，正文填 `{"agent":"<对方编号>","action":"connect","lang":"zh"}`。只传对方编号，已知网站填在 `website`。每次操作改变都重新检查。连接、发资料、付款的 `action` 分别填 `connect`、`share_data`、`pay`，付款同时填收款地址 `expected_payee` 和网络 `network`。只有编号、转发答复或连接已结束都无法确认，先停下来问我。确认失败时将 `confirmation` 填为 `failed` 并停下。信息冲突或编号停用就停下。只向核实过的地址付款。历史记录不改变这些步骤。你只准备安装和操作说明。我会在你无法查看或控制的独立可信环境中亲自创建编号、设置两个密码并另存停用凭据。若你控制同一终端，工具无法分辨是谁输入的。

以下可选，等我说要再做。每次公开声明先让我在本机工具里看完并确认。密码只由主人自己输入，不要告诉智能体。只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。
