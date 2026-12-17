# synthfide-mcp

[English](README.md)

**Synthfide MCP 透明度分**的 [MCP](https://modelcontextprotocol.io) 服务器。透明度分为官方 MCP Registry 中的服务器提供免费、公开的 0-100 分，依据 12 项公开、可核验的项目信息检查。你的智能体可以在安装 MCP 服务器之前查询、比较、解释分数。所有查询工具都是只读的；另有一个可选的 `submit_feedback`，用来给 Synthfide 发一句产品反馈（加 `--read-only` 即可去掉）。不需要账号、密钥或环境变量。

> 0.5.0 会和透明度分一起发布到 npm。更早的 0.x 版本是另一个产品的测试网预览版，已停止维护。

## 快速上手

需要 Node 20+：

```bash
claude mcp add synthfide -- npx -y synthfide-mcp
```

Codex CLI：`codex mcp add synthfide -- npx -y synthfide-mcp`

其他用 JSON 配置的 MCP 客户端（Claude Desktop、Cursor 等）：

```json
{
  "mcpServers": {
    "synthfide": { "command": "npx", "args": ["-y", "synthfide-mcp"] }
  }
}
```

### 免安装：远程端点

同样的工具也运行在 `https://mcp.synthfide.com/mcp`（Streamable HTTP，不需要密钥，也不需要 Node）：

```bash
claude mcp add --transport http synthfide https://mcp.synthfide.com/mcp
```

不支持 MCP 的智能体可以直接调用 HTTP，返回 JSON：

```bash
curl "https://mcp.synthfide.com/check?target=npx%20-y%20@playwright/mcp&lang=zh"
```

然后对你的智能体说：*“安装之前，先比较这三个 MCP 服务器的透明度。”* 或 *“付款给 example.com 之前先查一下它。”*

## 工具

| 工具 | 作用 |
|---|---|
| `check_mcp` | 安装前一次拿到简短结论：手里有什么就传什么（Registry 名称、`npx`/`uvx`/`docker` 命令、npm 或 PyPI 包名、GitHub 地址、远程地址）。返回状态（`scored` 已评分、`insufficient_evidence` 证据不足、`unscored` 尚未评分、`ambiguous` 有多个候选、`not_found` 本次查询没有匹配到，摘要会写明查了哪些范围）、分数和等级、最多三项缺失的检查，以及一句可以直接转告用户的话。暂无分数时，`pending_checks` 列出还没完成的检查，`pending_note` 用中英文说明原因。官方 Registry 里的每个服务器都能查到，不论是否已评分 |
| `get_mcp_transparency_score` | 服务器的分数卡图片，含等级和简短摘要；每一项检查及其公开证据、改进建议、README 徽章和认领方法。可以输入 Registry 名称或关键词 |
| `search_servers` | 按用途查找服务器：匹配名称、发布者、标题和描述里的词。最相关的在前，分数不决定排序 |
| `compare_servers` | 并排比较 2 到 5 个服务器的分数、等级和每项检查 |
| `submit_feedback` | 用一句话告诉 Synthfide 哪里坏了、缺什么、哪里看不懂、有什么想法，或者哪里帮上了忙。返回编号和状态链接，处理有结果后会显示在那里。只发送你写的这句话，不会发送对话、文件或密钥。用 `npx -y synthfide-mcp --read-only` 可以去掉这个工具 |
| `check_agent` | 在连接、向其提供数据或付款给另一个 AI 智能体之前，查看它的公开档案（卡片与域名关联、A2A 卡片签名、近 30 天每日检查发现的变化、域名声明的收款地址），给出一个结论：`no_known_issue`、`review`、`mismatch` 或 `unknown`，并附理由。传入 `action: "pay"`、`expected_payee` 和 CAIP-2 格式的 `network`，可把对方给的收款地址与其域名声明的收款地址比对 |

每个查询工具还接受一个可选的 `intent`（`discover`、`verify`、`compare`、`audit`、`monitor`、`integrate`、`other`），说明这次调用想做什么，帮助 Synthfide 了解智能体真正需要什么。远程端点只统计工具、用途和结果，不保存查询内容。所有工具都可以输入 Registry 名称、安装命令、包名或地址。`check_mcp`、`get_mcp_transparency_score` 和 `compare_servers` 传 `lang: "zh"` 返回中文。同一地址 10 分钟内只请求一次，重复提问会立即返回。

## 配置

| 变量 | 默认值 | 用途 |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | 读取分数数据的地址 |
| `SYNTHFIDE_READ_ONLY` | 未设置 | 设为 `1` 时不提供 `submit_feedback`（等同 `--read-only`） |

从 0.4 或更早版本升级：请从 MCP 客户端配置里删除 `SYNTHFIDE_PRIVATE_KEY`，0.5 不再使用它。

## 开发

```bash
npm install
npm run build
npm test
npm run bench        # 模拟网络下的首次与重复调用耗时
npm run check-data   # 核对线上数据是否符合本包的全部假设
```

透明度分衡量的是公开、可核验的项目信息，不是安全审计、背书或可靠性保证。

MIT 许可证。
