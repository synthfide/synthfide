# synthfide-mcp

[English](README.md)

**Synthfide MCP 透明度分**的 [MCP](https://modelcontextprotocol.io) 服务器。透明度分为官方 MCP Registry 中的服务器提供免费、公开的 0-100 分，依据 12 项公开、可核验的项目信息检查。你的智能体可以在安装 MCP 服务器之前查询、比较、解释分数。所有工具都是只读的，不需要账号、密钥或环境变量。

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

然后对你的智能体说：*“安装之前，先比较这三个 MCP 服务器的透明度。”*

## 工具

| 工具 | 作用 |
|---|---|
| `get_mcp_transparency_score` | 服务器的分数卡片图片，加简短摘要和改进建议；可以输入 Registry 名称或关键词 |
| `search_servers` | 按名称或标题关键词查找服务器，按分数排序 |
| `get_transparency_score` | 单个服务器的分数、每一项检查的状态和公开证据 |
| `compare_servers` | 并排比较 2 到 5 个服务器 |
| `get_improvement_checklist` | 给维护者：还缺哪些检查、每项能加几分、README 徽章代码 |

服务器名称用 Registry 名称，例如 `io.github.owner/server-name`。`get_transparency_score` 和 `get_improvement_checklist` 传 `lang: "zh"` 可返回中文标签和建议。

## 配置

| 变量 | 默认值 | 用途 |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | 读取分数数据的地址 |

从 0.4 或更早版本升级：请从 MCP 客户端配置里删除 `SYNTHFIDE_PRIVATE_KEY`，0.5 不再使用它。

## 开发

```bash
npm install
npm run build
npm test
```

透明度分衡量的是公开、可核验的项目信息，不是安全审计、背书或可靠性保证。

MIT 许可证。
