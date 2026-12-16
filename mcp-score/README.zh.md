# Synthfide MCP 透明度分

[English](README.md)

为[官方 MCP Registry](https://registry.modelcontextprotocol.io) 中的每个服务器免费、公开评分，依据 12 项任何人都能核验的检查。每个服务器都有页面 `https://synthfide.com/mcp/s/<名字>/` 和可贴在 README 的徽章。

本分数衡量可公开核验的项目信息，不是安全审计、背书或可靠性保证。

## 添加徽章

```markdown
[![Synthfide MCP Transparency Score](https://synthfide.com/mcp/badge/<名字>.svg)](https://synthfide.com/mcp/s/<名字>/)
```

`<名字>` 是服务器在 Registry 中的名称，例如 `io.github.github/github-mcp-server`。徽章自动更新，贴不贴都不影响分数。

## 检查项（规则 v1.0）

| 维度 | 检查项 | 分值 |
|---|---|---:|
| 身份与来源 | 发布命名空间已由 MCP Registry 验证 | 10 |
| 身份与来源 | 已提供源码或主页链接 | 5 |
| 身份与来源 | 源码归属已交叉核对（GitHub 命名空间拥有该仓库、命名空间域名对应所列网站或端点，或包元数据指回该仓库） | 15 |
| 透明度 | 找到使用文档（README；远程服务为可访问的文档页） | 10 |
| 透明度 | 已声明许可证（LICENSE 文件或包元数据） | 5 |
| 透明度 | 已公开版本记录（2 个以上版本或 CHANGELOG） | 5 |
| 透明度 | 找到安全问题报告渠道（SECURITY.md；远程服务为 security.txt） | 5 |
| 发布与可用性 | 分发地址有效（npm、PyPI、GHCR 或 HTTPS 端点） | 10 |
| 发布与可用性 | Registry 版本与已发布的包一致 | 10 |
| 发布与可用性 | 安装或连接步骤完整 | 10 |
| 维护状态 | 状态为活跃、未归档 | 5 |
| 维护状态 | 近期有维护记录（6 个月内 10 分，12 个月内 7 分，24 个月内 4 分，更早 2 分） | 10 |

- 每项检查的结果为 **已核实**、**未检测到**、**不适用**（从总分中剔除）或 **尚未完成检查**（从总分中剔除，并降低覆盖率）。
- 分数 = 已获得分值 ÷ 已完成且适用的检查总分值 × 100。
- 证据覆盖率达到 80% 后才公布分数。
- 分数高于 80 需要通过源码归属交叉核对。
- Stars、下载量、品牌大小、认领页面、购买任何 Synthfide 服务都不加分。
- 扫描只读取公开元数据，不安装任何包，也不调用远程 MCP 端点。

## 认领你的页面

在 Registry 条目所列的仓库中添加 `.github/synthfide.json`：

```json
{ "server": "io.github.you/your-server" }
```

## 给智能体的数据接口

- 单个服务器：`https://synthfide.com/mcp/api/<名字>.json`
- 全部服务器：`https://synthfide.com/mcp/api/index.json`

## 自己运行

```bash
python scan.py registry data/registry.json
python scan.py signals data/registry.json data/signals.json [--github-api] [--budget-minutes 240]
python build.py data/registry.json data/signals.json _site --only-scanned
```

只需 Python 3.10+ 标准库。数据有误？[提交 issue](https://github.com/synthfide/synthfide/issues/new?labels=mcp-score)。
