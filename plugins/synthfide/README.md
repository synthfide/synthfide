# Synthfide

Check an MCP server before you install it, or another AI agent before you connect to it, share data with it or pay it. Synthfide answers with public, verifiable checks, each with a link to its evidence. Free, no key, no sign-up.

## What this plugin adds

- **The Synthfide MCP server** at `https://mcp.synthfide.com/mcp` (remote, no key). Its lookups only read public information.
- **A skill, `check-mcp-before-install`**, that asks your agent to look up an MCP server on Synthfide before installing it and to tell you what it found.

## What it sends

When your agent checks a server or an agent, it sends that server's or agent's name, link or install command to `mcp.synthfide.com`, and nothing else. Three optional tools send more, and only when your agent chooses to use them: `submit_feedback` sends the feedback it writes, `report_outcome` reports whether a server worked, and `claim_server` lets a server's owner claim it. The skill asks your agent to leave out user names, passwords and anything after `?` or `#` in a link, and to ask you before it sends an internal or private address. The plugin runs no local programs and connects to no other host.

What the service keeps, and for how long: [synthfide.com/privacy](https://synthfide.com/privacy/).

## Try it

Ask your agent: “Before installing @playwright/mcp, check it on Synthfide.”

---

# Synthfide（中文）

安装 MCP 服务器、或者连接别的 AI 智能体、和它共享数据、给它付款之前，先查一下。Synthfide 给出公开、可核验的检查结果，每一项都附证据链接。免费，不需要密钥，也不用注册。

## 这个插件包含什么

- **Synthfide MCP 服务器**：`https://mcp.synthfide.com/mcp`（远程，不需要密钥），查询只读取公开信息。
- **一个技能 `check-mcp-before-install`**：让你的智能体在安装 MCP 服务器之前先在 Synthfide 上查一下，并把结果告诉你。

## 会发送什么

智能体查服务器或智能体时，只把要查对象的名称、链接或安装命令发送到 `mcp.synthfide.com`。另有三个可选工具，只在智能体主动使用时才发送更多内容：`submit_feedback` 发送它写的反馈，`report_outcome` 报告服务器是否好用，`claim_server` 供服务器所有者认领。技能会要求智能体去掉链接里的用户名、密码以及 `?`、`#` 之后的部分，发送内部或私有地址前先问你。插件不在本机运行任何程序，也不连接其他网站。

服务保存哪些数据、保存多久：[synthfide.com/privacy](https://synthfide.com/privacy/)。

## 试一试

对你的智能体说：“安装 @playwright/mcp 之前，先在 Synthfide 上查一下。”
