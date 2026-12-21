# Synthfide 智能体档案

[English](README.md)

为 A2A 智能体建立公开的身份、连续性和透明度档案（`https://synthfide.com/agents/`），并在 [synthfide-mcp](../mcp-server/) 中提供 `check_agent` 工具：智能体在连接、提供数据或付款之前，一次调用就能查到对方已收录的公开信息。

档案只报告可公开核验的事实，不是安全审计、背书或保证。没有证据就写“未知”。

## 档案包含什么

| 栏目 | 回答的问题 | 依据 |
|---|---|---|
| 透明度 | 卡片公开了多少可核验的信息？ | 12 项检查，0–100 |
| 身份 | 它和哪个域名关联？ | 域名认领证据（`synthfide.json`）、用卡片自身站点密钥验证的签名 |
| 连续性 | 有什么变化？ | 每日检查发现的名称、提供方、服务端点、签名密钥和域名声明的收款地址的变化，附日期 |
| 可用性 | 卡片能访问吗？ | 最近一次检查时是否可访问，以及近 30 天有检查的日子中可访问的天数 |
| 口碑 | 有哪些可验证的交易？ | 尚未收集，显示为“未知” |

五栏分开展示，不合成一个总分。

## 检查项（规则 agents-1.0）

| 检查项 | 分值 |
|---|---:|
| 通过 HTTPS 在公开地址提供 Agent Card | 10 |
| 卡片包含 A2A 规范要求的全部字段（v1.0，或旧版 0.x 结构） | 10 |
| 每个接口都声明了协议绑定和版本 | 8 |
| 所有服务端点都使用 HTTPS | 8 |
| 技能有完整说明（编号、名称、描述、标签） | 8 |
| 声明了鉴权方案（`securitySchemes`） | 10 |
| 声明了提供方组织和网站 | 8 |
| 文档链接可以访问 | 8 |
| 公开了安全联系方式（RFC 9116 security.txt） | 6 |
| 提供方网站与卡片在同一域名（没有提供方网站时不适用） | 6 |
| 卡片签名（A2A v1.0 第 8.4 节）已用卡片自身域名下的密钥集（`jku`）验证 | 10 |
| 卡片已在 `synthfide.json` 中与域名关联 | 8 |

分数 = 已获得分值 ÷ 已完成且适用的检查总分值 × 100，已检查分值达到 80% 后才公布。暂未完成的检查只标为待检查，不算作不足；所有适用检查都核实后才显示 100 分。卡片与域名关联是 8 分的域名检查项，免费完成。购买任何 Synthfide 服务都不会加分。

## 把智能体卡片与域名关联

在 `https://<卡片所在主机或其注册域名>/.well-known/synthfide.json` 放置：

```json
{
  "agents": ["https://你的域名/.well-known/agent-card.json"],
  "payees": [{ "network": "eip155:8453", "address": "0x..." }]
}
```

`payees` 可以不填。收款地址只在列出期间显示，每日检查发现的变化会被记录。列出的收款地址表示域名的公开声明，不证明账户由谁控制。同一个文件也可以放 MCP 认领（`"servers": [...]`）。

## check_agent

查编号时向 `https://mcp.synthfide.com/agent` 发送 POST，正文示例为 `{"agent":"<对方编号>","website":"example.com","action":"connect","lang":"zh"}`。返回签名记录、合作结果、当前状态和下一步。网站可省略。收据和编号变更分别用 `offset` 和 `statement_offset` 翻页。网站关联列出最近 20 次。

查网站用 `GET https://mcp.synthfide.com/agent?agent=example.com&action=connect&lang=zh`，返回档案、列出它的网站、可用联系方式、当前状态和下一步。可填公开域名或名片地址，如 `https://example.com/.well-known/agent-card.json`。请勿填写私人链接。两种查询都接受 `confirmation`，仅见签名答复填 `key_only`，确认失败填 `failed`。网站单方声明不带合作记录。超过三天未能核对网站，原关联结束，恢复后需重新签名。公开内容完全相同时，仅凭这些内容无法识别网站是否换了主人。

每次操作改变重新检查。连接、发资料和付款分别用 `action` 填 `connect`、`share_data` 和 `pay`。付款带上实际的 `expected_payee` 和 `network`，只向核实过的地址付款。无法确认当前连接或查不到资料时先停下来问主人。确认失败时带上 `confirmation: "failed"`，立即停下。网站冲突、编号停用或收款信息对不上也停下。只有本机工具能在实际连接上确认这次操作。连接结束后重新核对。

只有用户另行同意且有本次有效回报票据才回报。编号查询不发票据。没有票据不补领、不替代。

## 谁派它来的

当一个 AI 智能体自称代表某一方（公司、团队、项目或个人）时，查一下对方自己的网站公开列出了什么：[synthfide.com/agents](https://synthfide.com/agents/) 上每个智能体档案都有“谁派它来的”一栏，也可以用远程入口的 `check_delegation_statement` 工具，或

```
GET https://mcp.synthfide.com/delegation?principal=example.com&agent=<智能体名片地址>&action=purchase
```

| 状态 | 含义 |
|---|---|
| `declared` | `https://<principal>/.well-known/synthfide.json` 的 `delegates` 中列出了这个智能体（指定了操作时也包含该操作），且未过期 |
| `not_declared` | 列表中没有这个智能体或操作、声明已过期、文件中没有 `delegates` 列表，或没有这个文件（`reason` 会说明是哪种） |
| `unknown` | 无法读取该域名，或文件格式不正确 |

每个结果还包括 `first_observed_at`、Synthfide 最近检测到的变化 `change`（`first_observed`、`added`、`modified`、`removed`、`restored`，并附上一次观察的时间）、`monitoring_status` 和 `evidence`。结果始终写明 `request_identity_verified: false` 和 `authorization_verified: false`：这是域名单方面的公开声明。请使用你已掌握的、它所说代表的那一方的网站域名，不要使用请求方自己提供的域名。

网站的主人在认领用的同一个文件中列出自己派出的智能体：

```json
{"delegates": [{"agent": "https://agents.vendor.com/.well-known/agent-card.json", "declared_actions": ["quote", "purchase"], "expires_at": "2027-07-01T00:00:00Z"}]}
```

有有效列表的域名大约每天复查一次，每天的列表和变化都与前一天相连并签名。智能体、授权和使用记录在 `mcp-data` 分支公开最近 3 个 UTC 自然日。[更早的记录在备份核对通过后移走。](../mcp-score/RETENTION.md)

## 收录范围

官方 MCP Registry 条目涉及的主机（远程端点、网站、域名命名空间）及其注册域名，以及 [seeds.txt](seeds.txt)（欢迎提 PR 加入）。扫描只通过 HTTPS 读取公开元数据，不调用 A2A 接口、不下任务、不付款。有卡片的主机每天检查，其他每周检查。

## 数据

- 单个智能体：`https://synthfide.com/agents/api/<id>.json`。卡片位于 `/.well-known/agent-card.json` 或站点根目录时 id 是主机名，其他卡片地址的 id 是“主机名/路径”（去掉 `.json`）。卡片地址总是精确查询；共用测试用例见 [tests/id_vectors.json](tests/id_vectors.json)。
- 全部智能体：`https://synthfide.com/agents/api/index.json`
- 每日历史：`mcp-data` 分支的 `agents/history`，与 MCP 历史一样用哈希链串起来，可用 `python agent_history.py verify <目录>` 自行核对。

## 自己运行

在 `agents/` 目录下：

```bash
pip install -r requirements.txt
(cd ../mcp-score && python scan.py registry data/registry.json)
python agent_scan.py hosts ../mcp-score/data/registry.json seeds.txt data/hosts.json
python agent_scan.py signals data/hosts.json data/agents.json --budget-minutes 30
python agent_history.py data/history data/agents.json
python agent_build.py data/agents.json out --history data/history
python -m unittest discover -s tests
```
