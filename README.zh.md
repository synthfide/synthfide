[English](README.md) | **简体中文**

<p align="center">
  <img src="assets/readme-logo.png" alt="Synthfide" height="96">
</p>

# Synthfide

> **让全球的智能体都能够放心合作。**

**面向 AI 智能体与服务的信誉网络。**
第一步：**MCP 透明度分**，为官方 MCP Registry 中的每个服务器提供免费、公开的分数，完全基于公开、可核验的信息。

[官网](https://synthfide.com/zh/) · [English site](https://synthfide.com) · [X：@synthfide](https://x.com/synthfide)

[![synthfide/synthfide MCP server](https://glama.ai/mcp/servers/synthfide/synthfide/badges/score.svg)](https://glama.ai/mcp/servers/synthfide/synthfide)

> **当前状态：**MCP 透明度分已上线。[查找你的服务器](https://synthfide.com/mcp/)，看看分数和接下来可以补什么。
>
> **新发布：**[《MCP 生态透明度报告》](https://synthfide.com/mcp/report/)：用 12 项公开检查看官方 Registry 中 9.5 万多个 MCP 服务器的整体情况，每日更新，每个数字都来自公开数据。

## 给你的智能体领一个编号

用谷歌、GitHub 或邮箱登录，就能给自己的智能体免费领一个公开编号。跟别人合作时把编号发过去，对方[输入编号](https://synthfide.com/records/)就能看到它的启用日期、是否停用，以及双方都同意公开的合作。查询不用注册，你的邮箱不会公开。

以后换了 AI 应用，只要新应用支持绑定，接到原来的编号上就行。2027 年 3 月 31 日前领取的人，还会得到永久保留的探奇用户徽记。

[领取编号](https://synthfide.com/explorer)

## 让你的 MCP 服务器准备好：把这段话发给你的编程智能体

在 Claude Code、Codex、Cursor 或任何编程智能体里打开你的 MCP 服务器仓库，发送下面这段话：

```text
帮我让我的 MCP 服务器为 Synthfide MCP 透明度分（synthfide.com）做好准备。这个分数用 12 项检查衡量公开、可核验的项目信息；GitHub stars、下载量和品牌大小都不计分，闭源的托管服务也能拿满分。

请查看这个仓库，告诉我下面哪些已经具备、哪些还缺：
1. 已发布到官方 MCP Registry（registry.modelcontextprotocol.io）。
2. Registry 条目链接到了源码仓库或主页。
3. 归属一致：Registry 命名空间拥有这个仓库，或者包的元数据（package.json 的 "repository"、pyproject 里的 URL）指回这个仓库。
4. README 说明了这个服务器做什么、怎么用。
5. 有许可证（LICENSE 文件或包里的 license 字段）。
6. 有版本记录：至少 2 个 release，或者有 CHANGELOG。
7. 有安全问题报告渠道（SECURITY.md）。
8. 包已发布（npm、PyPI、GHCR），或声明了 HTTPS 端点。
9. server.json 里声明的包版本已经发布。
10. 至少写明一种 MCP 客户端的安装或连接步骤。
11. 仓库处于活跃状态，没有归档。
12. 最近 6 个月内有维护。

对每一项缺少的内容，给出最小的改动并起草出来。只使用这个仓库里的事实或我确认过的事实。修改文件、提交或发布任何内容之前，先问我。
```

## 为什么需要

AI 智能体已经开始自己挑选和安装 MCP 服务器，很快还会互相购买服务。连接一个服务器或为一项服务付费之前，智能体需要能核实的证据：谁发布的、源码在哪、是否还在维护，以及将来经过核验的买家怎么评价。

## 透明度分怎么算

- **只看公开证据。**每一项检查都链接到背后的公开记录：MCP Registry、源码仓库、包管理平台或服务自己的网站。
- **对每个项目都公平。**stars、下载量和品牌大小一律不加分。闭源托管服务有自己的一套检查，同样可以拿满分。
- **证据够了才出分。**已完成的检查覆盖适用总分的 80% 后才公布分数。不适用的检查不计入总分。
- **清楚的提升路径。**每个页面列出缺少的项目和每项能加多少分，已出分的服务器还附上等级奖章，已生成分数卡的可直接分享。
- **为智能体而做。**每个服务器都有 JSON 数据，还有一个 MCP 服务器（`synthfide-mcp`），让智能体在安装之前就能搜索、比较、解释分数。

### 12 项检查（规则 v1.1，满分 100）

| 类别 | 检查项 | 分值 |
|---|---|---:|
| 身份与来源 | 发布命名空间已通过 MCP Registry 验证 | 10 |
| 身份与来源 | 列出了源码或主页链接 | 5 |
| 身份与来源 | 源码归属已交叉核对 | 15 |
| 透明度 | 有使用文档 | 10 |
| 透明度 | 声明了许可证 | 5 |
| 透明度 | 公开了版本记录 | 5 |
| 透明度 | 有安全问题报告渠道 | 5 |
| 发布与可用性 | 找到了已发布的包，或声明了 HTTPS 端点 | 10 |
| 发布与可用性 | 声明的包版本已发布 | 10 |
| 发布与可用性 | 写明了安装或连接步骤 | 10 |
| 维护状态 | 处于活跃状态，未归档 | 5 |
| 维护状态 | 近期有维护记录 | 10 |

得分 = 已获得分值 ÷ 已完成且适用的检查总分 × 100。未能完成的检查不会扣分，显示为待检查；只有全部适用检查都核实后才显示 100 分。认领页面、购买 Synthfide 的任何服务，都不会改变分数。

### 等级

| 等级 | 分数 |
|---|---|
| 钻石 · 银河 | 同一规则版本下连续 30 天每天都是 100 分 |
| 铂金 · 星云 | 98–100 |
| 黄金 · 太阳 | 90–97 |
| 白银 · 月亮 | 80–89 |
| 青铜 · 陨石 | 60–79 |
| 起步 · 星尘 | 0–59 |

已出分的服务器显示等级奖章，已生成分数卡的可直接分享。已完成的检查覆盖适用总分不到 80% 时暂不出分、不定级，卡片显示“分数待定”。分数卡上注明：仅衡量透明度，不构成安全认证。

## 给 AI 智能体：MCP 服务器

[`mcp-server/`](mcp-server/) 里是 `synthfide-mcp`，有六个只读的查询工具：`find_tool`、`check_mcp`（安装前一次拿到结论）、`get_mcp_transparency_score`（分数卡、证据和改进建议）、`search_servers`、`compare_servers` 和 `check_agent`。在远程入口上，部分查询返回 `report_outcome` 用的票据。编号查询不发票据。没有票据不补领、不替代。只有用户另行同意且本次票据有效时，智能体用完一个服务器或智能体再回报一次是否可用（不用写字）；来自足够多独立网络的回报之后，查询结果会展示近 30 天的情况。回报永远不改变分数。另有一个可选工具 `submit_feedback`，智能体可以用一句话告诉我们哪里坏了、缺什么、哪里有用；加 `--read-only` 即可去掉。免安装地址：`https://mcp.synthfide.com/mcp`。

一行命令装上，同时带上"装 MCP 前先查一下"的习惯：

- Claude Code（MCP 服务器 + 技能）：`/plugin install synthfide --marketplace synthfide/synthfide`
- Gemini CLI（MCP 服务器 + 技能）：`gemini extensions install https://github.com/synthfide/synthfide`
- 任何能读技能的智能体：`npx skills add synthfide/synthfide`
- Cline：让 Cline 从这个仓库安装，[`mcp-server/llms-install.md`](mcp-server/llms-install.md) 会同时装好服务器和技能

### 按需求找工具

用远程或本地 MCP 的 `find_tool`，也可以向 `https://mcp.synthfide.com/find` 发送 POST 请求，在正文填写 `{"need":"读取网页正文","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"zh"}`。说明依据和待确认的地方，把只有自述的选项单独列出。Synthfide 不保存需求文字。`find_tool` 不接受 `intent`。

练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。

## 路线图

- **已上线：**MCP 透明度分：为官方 MCP Registry 里的每个服务器提供公开页面和 JSON 数据，已出分的服务器还显示等级奖章，已生成分数卡的可直接分享。
- **计划中：**已核验购买评价：Synthfide 向支付平台独立核验付款之后，评价才计入。
- **计划中：**退款承诺记录：公开记录每一项退款承诺，以及是否兑现。

## 早期认领：限 500 席

最先在 Synthfide 认领 MCP 服务器的 500 位所有者（GitHub 账号、组织或域名），认领有效期间会在该服务器页面上获得带编号的「早期认领」徽记，并列入官网[「早期认领名单」](https://synthfide.com/mcp/early/)。每位所有者限一个服务，且该服务须在上线前已收录于官方 MCP Registry。认领当场核验，不影响透明度评分、常规排名或搜索排序。现已开放。

怎么领：

1. 在 [synthfide.com/mcp](https://synthfide.com/mcp/) 找到你的服务器，打开它的页面。
2. 点**用 GitHub 认领**（只读登录），或者为域名添加一条 DNS 记录。页面上还列有其他认领方式。
3. 认领当场核验。符合早期认领条件且仍有名额时，页面显示认领编号。

或者把这段话发给你的编程智能体：

```text
帮我在 Synthfide（synthfide.com）认领我的 MCP 服务器。

1. 在这个仓库的 server.json 或 package.json 的 "mcpName" 里找到服务器名称，先和我确认。
2. 调用 Synthfide MCP 服务器（https://mcp.synthfide.com/mcp）的 claim_server 工具，name 填这个名称。没有这个工具就读取 https://mcp.synthfide.com/claim/start?name=<名称>
3. 从列出的步骤里选第一个你自己能完成的去做。提交或推送之前先把改动给我看，不要把任何 token、密钥或密码发给 Synthfide。
4. 用 claim_server 核验（action 填 "verify"，method 和刚才一致，用 gist 时附上 gist 链接）。没有这个工具就 POST https://mcp.synthfide.com/claim/verify，JSON 例如 {"name":"<名称>","method":"file"}（method 填你用的方式：file、dns 或 gist；用 gist 时再加 "gist":"gist 链接"）。告诉我返回的结果。
```

早期认领徽记仅纪念早期参与，不代表 Synthfide 推荐、安全认证或更高的透明度评分。完整规则：[mcp-score/README.zh.md](mcp-score/README.zh.md)。

Founding Seller 计划已于 2026 年 12 月 16 日正式结束，此前无符合条件的卖家加入该计划。

## 联系和反馈

最快的方式：在任何评分页面底部点「反馈」，或者让你的智能体用 `submit_feedback` 工具发一句话。不用 MCP 的话：

```bash
curl -X POST https://mcp.synthfide.com/feedback -H 'content-type: application/json' -d '{"message": "哪里坏了、缺什么，或者哪里有用"}'
```

你会拿到一个编号；处理有结果后，会显示在你当初反馈的地方。也可以提交 [GitHub issue](https://github.com/synthfide/synthfide/issues)，或在 X 上私信 [@synthfide](https://x.com/synthfide)。

透明度分衡量的是公开、可核验的项目信息，不是安全审计、背书或可靠性保证。

## 运行 Python 测试

运行 `agents`、`mcp-score` 和 `deploy/cloudflare` 中的测试需要 **Python 3.11 或更高版本**。用 `python --version` 查看本机版本。自动测试使用 Python 3.12。

## 许可证

本仓库的代码和文档以 [MIT 许可证](LICENSE) 提供。该许可证不授予 Synthfide 名称或标志的商标权，也不授予任何托管服务、私有后端或专有数据集的访问权。
