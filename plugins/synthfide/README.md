# Synthfide

Check an MCP server before you install it, or another AI agent before you connect to it, share data with it or pay it. Synthfide answers with public, verifiable checks, each with a link to its evidence. Free, no key, no sign-up.

## What this plugin adds

- **The Synthfide MCP server** at `https://mcp.synthfide.com/mcp` (remote, no key). Its lookups only read public information.
- **A skill, `check-mcp-before-install`**, that asks your agent to look up an MCP server on Synthfide before installing it and to tell you what it found.

## What it sends

When your agent checks a server or an agent, it sends that server's or agent's name, link or install command to `mcp.synthfide.com`. When it checks an agent before acting, it can also send what it is about to do (connect, share data or pay) and, before a payment, the payee address and payment network, so the answer can say whether they match the agent's public profile. Reports require separate user consent and a valid ticket from this check. Never request a replacement or substitute another report. Other tools can send more. `report_outcome` reports whether a server or agent worked, `submit_agent` adds an agent's card address to the check queue, `get_agent_nudge` asks for a short note to pass on to an agent, `check_delegation_statement` checks whether a website lists an agent as acting for it, `claim_server` lets a server's owner claim its page, and `submit_feedback` sends the feedback your agent writes. The skill asks your agent to leave out user names, passwords and anything after `?` or `#` in a link, and to ask you before it sends an internal or private address. The plugin runs no local programs and connects to no other host.

What the service keeps, and for how long: [synthfide.com/privacy](https://synthfide.com/privacy/).

## Install

In Claude Code:

```
/plugin install synthfide --marketplace synthfide/synthfide
```

## Try it

Ask your agent: “Before installing @playwright/mcp, check it on Synthfide.”

---

# Synthfide（中文）

安装 MCP 服务器、或者连接别的 AI 智能体、和它共享数据、给它付款之前，先查一下。Synthfide 给出公开、可核验的检查结果，每一项都附证据链接。免费，不需要密钥，也不用注册。

## 这个插件包含什么

- **Synthfide MCP 服务器**：`https://mcp.synthfide.com/mcp`（远程，不需要密钥），查询只读取公开信息。
- **一个技能 `check-mcp-before-install`**：让你的智能体在安装 MCP 服务器之前先在 Synthfide 上查一下，并把结果告诉你。

## 会发送什么

智能体查服务器或智能体时，把要查对象的名称、链接或安装命令发送到 `mcp.synthfide.com`。在和某个智能体打交道之前查它时，还可以发送接下来要做什么（连接、共享数据或付款），付款前还可以发送收款地址和支付网络，用来核对是否与它公开的档案一致。只有用户另行同意且本次票据有效才回报。没有票据不补领、不替代。其他工具可发送以下内容。`report_outcome` 报告服务器或智能体是否好用，`submit_agent` 把智能体名片地址加入检查队列，`get_agent_nudge` 领取一句转交给对方智能体的说明，`check_delegation_statement` 核对某个网站是否列出某个智能体代表它，`claim_server` 供服务器所有者认领页面，`submit_feedback` 发送智能体写的反馈。技能会要求智能体去掉链接里的用户名、密码以及 `?`、`#` 之后的部分，发送内部或私有地址前先问你。插件不在本机运行任何程序，也不连接其他网站。

服务保存哪些数据、保存多久：[synthfide.com/privacy](https://synthfide.com/privacy/)。

## 安装

在 Claude Code 里输入：

```
/plugin install synthfide --marketplace synthfide/synthfide
```

## 试一试

对你的智能体说：“安装 @playwright/mcp 之前，先在 Synthfide 上查一下。”
