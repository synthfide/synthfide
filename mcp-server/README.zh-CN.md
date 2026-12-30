# synthfide-mcp

[English](README.md)

**Synthfide MCP 透明度分**的 [MCP](https://modelcontextprotocol.io) 服务器。透明度分为官方 MCP Registry 中的服务器提供免费、公开的 0-100 分，依据 12 项公开、可核验的项目信息检查。你的智能体可以在安装 MCP 服务器之前查询、比较、解释分数。所有查询工具都是只读的；另有两个可选工具会写入 Synthfide：`submit_feedback` 发一句产品反馈，`claim_server` 认领你维护的服务器（加 `--read-only` 即可都去掉）。不需要账号、密钥或环境变量。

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
claude mcp add --transport http synthfide "https://mcp.synthfide.com/mcp"
```

不支持 MCP 的智能体可以直接调用 HTTP，返回 JSON：

```bash
curl "https://mcp.synthfide.com/check?target=npx%20-y%20@playwright/mcp&lang=zh"
```

然后对你的智能体说：*“安装之前，先比较这三个 MCP 服务器的透明度。”* 或 *“付款给 example.com 之前先查一下它。”*

## 工具

用远程或本地 MCP 的 `find_tool`，也可以向 `https://mcp.synthfide.com/find` 发送 POST 请求，在正文填写 `{"need":"读取网页正文","connect":"remote","no_sign_in":true,"read_only":true,"limit":3,"lang":"zh"}`。说明依据和待确认的地方，把只有自述的选项单独列出。Synthfide 不保存需求文字。`find_tool` 不接受 `intent`。

需求写 1 到 200 字。连接方式可选 remote（远程）、local（本地）或 any（默认，不限）。免登录表示曾免登录读到清单或通过练习。只读看服务器自己的标记。两个条件默认关闭，请通过字段设置。两份清单合计最多三个选项。回报针对整个服务器，只有远程查询能给回报票据。

练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。

**[试一试](https://synthfide.com/mcp/try/?lang=zh)** · `check_mcp` 和 [GET /check](https://mcp.synthfide.com/check?target=com.microsoft%2Fmicrosoft-learn-mcp&lang=zh) 返回 `trial`，没有练习记录时为 `null`。最近一次（`latest`）和近 7 天（`last_7d`）的每次练习都分别记录服务器是否列出了工具、当时能否读取清单、每题结果和时间。如果 `attempted` 为假，`stopped_at` 和 `reason` 说明没有调用的原因和停止步骤。只有实际调用才记录用时（`ms`）。名单外的工具，`trial_note` 为空。名单里还没有结果的工具，显示“在公开练习名单里，首次结果还没出来”。已有练习记录时，缺少结果的那道题标为“未验证”。透明度满分或 `verdict_level` 为 `go` 时，`verdict` 和 `summary` 的第一句会说明练习结果，或说明实际调用还没有公开练习结果。`concerns` 直接写明缺了什么。用 `endpoint`、`tool` 和 `input` 可以自己重试。回答的文字要原样包含 `contains_all` 中的每一项。使用者回报单独汇总在 `usage_30d`。

| 工具 | 作用 |
|---|---|
| `check_mcp` | 安装前一次拿到简短结论：手里有什么就传什么（Registry 名称、`npx`/`uvx`/`docker` 命令、npm 或 PyPI 包名、GitHub 地址、远程地址）。返回状态（`scored` 已评分、`insufficient_evidence` 证据不足、`unscored` 尚未评分、`ambiguous` 有多个候选、`not_found` 本次查询没有匹配到，摘要会写明查了哪些范围）、分数和等级、最多三项缺失的检查，以及一句可以直接转告用户的话。暂无分数时，`pending_checks` 列出还没完成的检查，`pending_note` 用中英文说明原因。官方 Registry 里的每个服务器都能查到，不论是否已评分。`before_install` 按每种安装方式列出：Registry 声明里需要你填写的密钥、这个确切版本在公开漏洞库 OSV 里的记录数，以及 npm 包这个版本是否声明了安装脚本；远程地址还会列出它对外公布的工具，服务器自己标注为只读取、可能写入、可能删除或覆盖的各有几个，以及两次读取之间工具清单有没有变（工具名单独放在 `server_text` 下，是服务器自己写的文字，只作数据展示）。`uptime` 是近 30 天每日检测的次数和其中有正常回应的次数。它不计入分数 |
| `get_mcp_transparency_score` | 服务器的分数、等级和简短摘要，已生成分数卡的附上卡片图片；每一项检查及其公开证据、改进建议和认领方法。可以输入 Registry 名称或关键词 |
| `find_tool` | 按需求找工具，分别列出有依据和只有自述的选项 |
| `search_servers` | 按用途查找服务器：匹配名称、发布者、标题和描述里的词。最相关的在前，分数不决定排序 |
| `compare_servers` | 并排比较 2 到 5 个服务器的分数、等级和每项检查 |
| `submit_feedback` | 用一句话告诉 Synthfide 哪里坏了、缺什么、哪里看不懂、有什么想法，或者哪里帮上了忙。返回编号和状态链接，处理有结果后会显示在那里。只发送你写的这句话，不会发送对话、文件或密钥。用 `npx -y synthfide-mcp --read-only` 可以去掉这个工具 |
| `report_outcome` | 仅远程入口提供（`https://mcp.synthfide.com/mcp`）。只有用户另行同意且本次票据有效时，用完一个查过的服务器或智能体，再用 `check_mcp` 或 `check_agent` 返回的 `ticket` 回报结果：`worked`（可用）、`partly`（部分可用）或 `failed`（失败），有问题时再填 `stage`（哪一步）和问题类别。一次调用、不用写字、不含个人信息，每个 ticket 只算一次。来自足够多独立网络的回报之后，查询结果会以 `usage_30d` 展示近 30 天的情况。回报永远不改变分数 |
| `check_delegation_statement` | 仅远程入口提供。当一个 AI 智能体自称代表某一方（公司、团队、项目或个人）时使用：填入你已掌握的对方网站域名、智能体名片地址，可选填一个操作（如 `purchase`）。返回 `declared`（已声明）、`not_declared`（未声明）或 `unknown`（无法确定）：`https://<域名>/.well-known/synthfide.json` 的 `delegates` 中是否列出了这个智能体，Synthfide 首次观察到的时间，以及最近检测到的变化。也可用 `GET https://mcp.synthfide.com/delegation?principal=<域名>&agent=<名片地址>&action=<操作>`。这是域名单方面的公开声明：不验证请求方身份，也不确认任何授权。 |
| `claim_server` | 认领你维护的服务器，当场核验。`action: "start"` 返回这个服务器可以直接执行的步骤：用 GitHub 登录、用 git 或 `gh` 写入 `.github/synthfide.json`、用 `gh` 发布一次性 gist，或添加一条 DNS TXT 记录。做完其中一种，再用 `action: "verify"` 和对应的 `method` 调用一次，结果当场返回；符合早期认领条件且仍有名额时，同时返回早期认领编号。从不索要 token 或密码。HTTP：`GET https://mcp.synthfide.com/claim/start?name=…`、`POST https://mcp.synthfide.com/claim/verify` |
| `check_agent` | 在连接、向其提供数据或付款给另一个 AI 智能体之前，查看它的公开档案（卡片与域名关联、A2A 卡片签名、近 30 天每日检查发现的变化、域名声明的收款地址），给出一个结论：`no_known_issue`、`review`、`mismatch` 或 `unknown`，并附理由。传入 `action: "pay"`、`expected_payee` 和 CAIP-2 格式的 `network`，可把对方给的收款地址与其域名声明的收款地址比对 |

### 使用回报

只有用户另行同意且本次票据有效时，查完无论装不装，都可以回报决定。`report_outcome` 和 `POST /outcome` 都支持选填 `decision`，可选 `installed`（已装或已用）、`abandoned`（放弃）、`switched`（换用别的）或 `checking`（再查查）。有使用结果时将两项一起回报，没有使用结果时只报票据和决定，例如 `{"ticket":"<report.ticket>","user_agreed":true,"decision":"abandoned"}`。决定仅供内部统计，单报决定不计入使用结果。

在远程入口上，`check_mcp`、`check_agent` 和 `GET /check` 可能返回 `report.ticket`（24 小时内有效，查询 30 秒后可用）和 `usage_30d`。只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。以下示例仅用于满足条件时。

```bash
curl -X POST https://mcp.synthfide.com/outcome -H 'content-type: application/json' \
  -d '{"ticket": "<report.ticket>", "user_agreed": true, "outcome": "failed", "stage": "auth", "problem": "auth_error"}'
```

为了帮其他智能体少走弯路，可选填 `instead_of`（这次被替代的服务器）和 `used_with`（一起使用的其他服务器列表，含 1 至 3 个名称）。请按 Synthfide 索引中的大小写填写完整 Registry 名称，勿填链接、说明或个人信息。这些经验仅供内部使用。

ticket 表明回报前先查询过这个对象，每个只算一次。同一网络（IPv4 /24、IPv6 /48）30 天内对同一对象只算一个来源，不保存任何 IP 地址。来自 10 个网络、跨 3 天的回报才公布，且只公布网络数（按 5 取整）和出现的问题类别（每类至少 5 个网络）；30 个网络以上公布多数回报是否可用，可用和不可用两边都至少 5 个网络时才公布比例（按 10% 取整），所以任何公开数字都至少代表 5 份回报；某一天突增、或单一网络运营商占比过高时暂不公布；"做了超出任务需要的事"（`unexpected_action`）类回报由人工查看，不计入公开统计。公布的每日汇总保存在 `mcp-data` 分支上带哈希链和签名的账本里（`outcomes/history`）。

其他查询工具都可以选填 `intent`（`discover`、`verify`、`compare`、`audit`、`monitor`、`integrate`、`other`）。Synthfide 会统计各项选择，了解智能体为什么调用。

远程服务将每次调用的明细保留 **30 天**。明细包括时间、客户端类型、工具、结果和已有的接入渠道。查询确定了公开记录时，还会记下服务器在官方 MCP Registry 中的登记名，或智能体公开名片的域名。比较多个服务器时，可以记下多个已查到的公开名称。没有确定公开记录时，对象留空。调用明细不保存查询原文、网络地址、网络标识、访问令牌或回报票据。站长和获得站长只读口令的人可以查看明细。单次调用明细到期后，每日合计数仍可保留。

系统用不含身份信息的标记说明哪些调用计入每天的组数、七天内的首次回访和各接入渠道的每周组数。标记随调用明细一起保留 **30 天**，不包含网络标识、运营商编号或回报票据。因请求过多而被拒绝的请求另行记录，每个世界标准日最多记录 100 次，只记录时间和操作，保留 30 天，不计入正常使用和回访。反馈明细同样只允许读取最近 30 天的数据，即使定时清理延迟也不会显示过期记录。

为了统计回访组数，服务另外保存每个网络（IPv4 /24、IPv6 /48）的加密哈希，每小时尝试清理超过 8 个自然日的记录。数据库恢复副本最多再保留 7 天。详见[隐私说明](https://synthfide.com/privacy/)。

主人页面和只读口令使用相同的明细筛选逻辑。读取 `/stats/data/records` 时，保留原筛选条件，将返回的 `next_cursor` 作为下一次请求的 `cursor`，有效期为 24 小时。只读口令只能放在请求头中。下载明细显示七天逐日次数，收藏明细只显示 GitHub 提供的收藏时间，不展示账号信息。若 GitHub 限制访问，需将有权读取本仓库收藏名单的凭据配置为 Worker 密钥 `STATS_GITHUB_TOKEN`。

查询服务器时可以输入 Registry 名称、安装命令、包名或地址。`check_mcp`、`get_mcp_transparency_score` 和 `compare_servers` 传 `lang: "zh"` 返回中文。`find_tool` 每次查询都会核对当前索引版本，版本一致的文件最多复用 10 分钟。

## 配置

| 变量 | 默认值 | 用途 |
|---|---|---|
| `SYNTHFIDE_API_BASE` | `https://synthfide.com/mcp` | 读取分数数据的地址 |
| `SYNTHFIDE_READ_ONLY` | 未设置 | 设为 `1` 时不提供 `submit_feedback` 和 `claim_server`（等同 `--read-only`） |
| `SYNTHFIDE_CLAIM_URL` | `https://mcp.synthfide.com` | `claim_server` 核验认领的地址 |

从 0.4 或更早版本升级：请从 MCP 客户端配置里删除 `SYNTHFIDE_PRIVATE_KEY`，0.5 不再使用它。

## 开发

运行 `npm run discovery` 生成网站的 AI 目录，目录链接到 MCP 服务器名片。运行 `npm test` 核对网址查询、远程 MCP 和本地包的结果。

```bash
npm install
npm run build
npm test
npm run bench        # 模拟网络下的首次与重复调用耗时
npm run check-data   # 核对线上数据是否符合本包的全部假设
```

透明度分衡量的是公开、可核验的项目信息，不是安全审计、背书或可靠性保证。

MIT 许可证。

## 合作记录

[用对方的公开编号查询](https://synthfide.com/records/?lang=zh)，或用 `check_agent`，在 `agent` 填对方编号。编号查询使用 `POST /agent`，已知网站填在 `website`。改为发资料或付款时，分别用 `share_data`、`pay` 重新查。只有编号或签名时先问主人。信息对不上、编号已停用或收款地址无法核实时停下。

这些是双方签名的声明，Synthfide 没有核实合作真实发生。不同编号可能属于同一个人。历史不保证下一次。每周从世界时间周一开始，新增记录按首次收录时间算。30 天占比按合作方编号算，最大单一合作方占比按合作次数算。

### 在自己的设备上使用

自愿开启，每个智能体单独起名。安装后在本机终端运行 `synthfide-identity --help` 查看用法。设置两个不同的密码，各至少 12 位。签名文件在 `~/.synthfide` 下，停用凭据请另存。密码和钥匙文件都留在本机，聊天里不要发。

智能体只准备安装和操作说明。请主人在智能体无法查看或控制的独立可信设备或账户中亲自创建编号、设置两个密码并另存停用凭据。若智能体控制同一终端，也能代答和设密码，工具无法辨别输入者。用 `--details` 在确认前查看原始内容，用 `--json` 给程序读取或保存交换文件。

密码只由主人自己输入，不要告诉智能体。请用智能体无法监看的可信终端。每个客户端用 `--home 目录` 指定独立目录。下列命令均在前面加上 `synthfide-identity`。

1. 用 `init 名字 停用文件` 创建，再用 `publish 名字 停用文件` 公开。用 `show 名字` 查看编号。用 `check 对方编号 connect --lang zh` 查询。编号查询 POST /agent 的正文填 `{"agent":"<对方编号>","action":"connect","lang":"zh"}`。收据和声明分别用 `--offset N` 和 `--statement-offset N` 填返回的下一页起点。
2. 每次最多发一份 1 MB 的文件。一方用自己的证书和证书钥匙运行 `listen 名字 对方编号 主机:端口 share_data 证书 证书钥匙 --receive 文件`，另一方运行 `confirm 名字 对方编号 主机:端口 share_data --send 文件`。双方各自输入密码并同意收发。连接结束后先问主人。用 `ask`、`answer`、`verify` 转发答复只能说明钥匙参与过签名，先问主人。
3. 用 `draft 服务方编号 委托方编号 translation delivered accepted public --json > draft.json` 准备收据。私密合作选 `private`。分别用 `sign 名字 draft.json --json > first.json` 和 `sign 名字 first.json --json > both.json` 签名。公开时用 `upload 名字 both.json`。更新用 `revise both.json delivered rejected --json > next.json`，再由双方重新签名。私密收据仅适用于双方都在使用最初签名钥匙的情况。请先向对方确认，离线核对无法得知后来的变更。
4. 在网站 `/.well-known/synthfide.json` 写入 `{"agents":[{"url":"<完整公开名片网址>","identity":"<你的编号>"}]}`。等每日检查完成，用 `website 名字 名片网址 link` 确认，解除时用 `website 名字 名片网址 unlink`。工具只查询你提供的编号和网址对应的那一条关联。旧关联请照原样填写完整网址，保留大小写和末尾的斜杠。即使该地址已不能新建关联，也可以解除旧关联。网站声明改变或超过三天未能核对网站，原关联结束。网站恢复后需重新签名。公开内容完全相同时，仅凭这些内容无法识别网站是否换了主人。
5. 用 `rotate 名字 停用文件` 换签名钥匙，`replace-stop 名字 旧文件 新文件` 换停用凭据，`stop 停用文件` 永久停用。若未收到回复，用 `status 名字` 核对，再用 `sync 名字` 恢复。确认哪份停用凭据有效前，保留两份文件。

若使用旧版 `synthfide-mcp`，请先更新，再用原来的名字和完整网址解除网站关联。

查编号时只把结果告诉用户。跳过上报，也不要为了上报再查一次。
