# Synthfide MCP 透明度分

[English](README.md)

为[官方 MCP Registry](https://registry.modelcontextprotocol.io) 中的每个服务器免费、公开评分，依据 12 项任何人都能核验的检查。只在其他目录（mcp.so、Docker MCP Registry、awesome-mcp-servers）里登记的服务器也一并评分，见下文。每个服务器都有页面 `https://synthfide.com/mcp/s/<名字>/`，和 JSON 数据；已出分的服务器还显示等级奖章，已生成分数卡的会一并展示。

本分数衡量可公开核验的项目信息，不是安全审计、背书或可靠性保证。

## 检查项（规则 v1.1）

| 维度 | 检查项 | 分值 |
|---|---|---:|
| 身份与来源 | 发布命名空间已由 MCP Registry 验证 | 10 |
| 身份与来源 | 已提供源码或主页链接 | 5 |
| 身份与来源 | 源码归属已交叉核对（`io.github` 命名空间的所有者拥有该仓库；或仓库在 server.json、package.json 的 `mcpName` 或 README 的 `mcp-name:` 中声明了完全相同的 Registry 名称；或远程端点位于命名空间域名下） | 15 |
| 透明度 | 找到使用文档（README；远程服务为可访问且提到 MCP 的文档页） | 10 |
| 透明度 | 已声明许可证（LICENSE 文件或包元数据） | 5 |
| 透明度 | 已公开版本记录（2 个以上版本或 CHANGELOG） | 5 |
| 透明度 | 找到安全问题报告渠道（SECURITY.md；远程服务为符合 RFC 9116、含 Contact 和未过期 Expires 的 security.txt） | 5 |
| 发布与可用性 | 包已找到，或已声明 HTTPS 地址（npm、PyPI、GHCR） | 10 |
| 发布与可用性 | 声明的包版本已发布 | 10 |
| 发布与可用性 | 安装或连接步骤完整 | 10 |
| 维护状态 | 状态为活跃、未归档 | 5 |
| 维护状态 | 近期有维护记录（6 个月内 10 分，12 个月内 7 分，24 个月内 4 分，更早 2 分） | 10 |

- 每项检查的结果为 **已核实**、**尚未满足**、**不适用**（从总分中剔除）或 **尚未完成检查**（显示为待检查分数）。
- 分数 = 已获得分值 ÷ 已完成且适用的检查总分值 × 100。暂未完成的检查不会算作项目的不足，只标为待检查；只有所有适用检查都已核实才显示 100 分。
- 证据覆盖率达到 80% 后才公布分数。
- Stars、下载量、品牌大小、认领页面、购买任何 Synthfide 服务都不加分。
- 评分只使用公开项目信息。另设的[试一试](https://synthfide.com/mcp/try/?lang=zh)用[固定题目](trials/tasks.json)查公开文档。建立连接后，每台服务器读取一次工具清单，每题最多调用一次只读工具，每次限 15 秒和 1,000,000 字节。只核对文字，回复中的链接不会打开。每日快照保存输入、要找的原文和结果。没有调用时，记录停在哪一步和原因。完整扫描当天会安排练习。当天的完整发布流程完成后，可以在世界标准时间午夜前再做一次练习。时间充足才开始。`history.py --trials-file` 只保存工具清单和各题时间都属于扫描当天的结果。时间不符时，只保存当天评分，跳过这次练习记录。名单外的工具不显示练习提示。名单里还没有结果的工具显示“在公开练习名单里，首次结果还没出来”。已有练习记录时，缺少结果的那道题显示“未验证”。服务器要求等待时，相关题目显示没有调用和原因。重做练习沿用原来的评分时间、分数和各项结果。手动使用 `--trials` 时只允许 UTC 当天的日期。练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。新版发布后，可在[每日记录](https://synthfide.com/mcp/archive/)中选择早前版本，查看当时的清单、签名和已有的时间证明。

## 等级与分数卡

| 等级 | 分数 |
|---|---|
| 钻石 · 银河 | 100 分，且在同一规则下连续 30 天保持 |
| 铂金 · 星云 | 98–100 |
| 黄金 · 太阳 | 90–97 |
| 白银 · 月亮 | 80–89 |
| 青铜 · 陨石 | 60–79 |
| 起步 · 星尘 | 0–59 |

已完成的检查覆盖适用总分的 80% 后显示分数。在此之前，页面显示“分数即将公布”，并列出尚待完成的检查；JSON 里的 `pending_checks` 是同一份清单，`pending_note` 给出中英文说明。这些检查会在下一次每日扫描时自动重新进行，完成后立即显示分数。项目方无需任何操作；保持 Registry 条目里登记的仓库和网址公开、可访问，有助于更快完成。每个服务器的 JSON 含 `tier`（等级）、`percentile`（分数严格低于它的已评分服务器占比）和 `weekly_change`（与 7 天前同一规则下的记录相比的变化，有记录时才提供）。问你的智能体“我现在多少分”，它可以直接展示你的分数卡：1200×630 图片，不超过 100KB，分享页面时也用它做预览图。已认领的服务器优先生成分数卡，其余按分数先后生成。

## 认领你的页面

在 Registry 条目所列的仓库中添加 `.github/synthfide.json`（使用自有域名的服务也可以放在 `https://<域名>/.well-known/synthfide.json`）：

```json
{ "servers": ["io.github.you/your-server"] }
```

- 只认官方 Registry 条目所列的仓库。fork 和仅出现在包元数据里的仓库不算。
- 每个服务单独核验。一个账号可以认领任意数量的服务。
- 认领绑定仓库和所有者的 GitHub ID，改名不影响。每次扫描都会逐个服务复查：从文件中删掉该服务，认领立即结束；文件被删除时，间隔至少 20 小时的两次扫描确认缺失后认领结束。真正的所有者随时可以用同样方式重新认领。
- 认领不影响透明度评分、常规排名或搜索排序，只显示一条链接到该文件的“已核实认领声明”。
- 认领多少个都不会带来任何好处。真正有意义的是分数，而分数只来自公开证据。
- 早期认领：最先完成认领的 500 位所有者，可在自己的一个服务器上获得带编号的早期认领徽记并列入名单。每位所有者（GitHub 账号或组织，或一个注册域名）、每个仓库、每个服务器各限一个名额；面向上线时已在 Registry 中的服务器；名额不会重新开放。标识仅纪念早期参与，不影响透明度评分、常规排名或搜索排序。剩余名额和名单：https://synthfide.com/mcp/early/（数据：`/mcp/api/early.json`）。
- 可以交给你的编程智能体来做：每个页面都有一段可复制的提示。

## 官方 Registry 之外的服务器

在其他公开目录里登记、但不在官方 MCP Registry 里的服务器，也会评分：

| 目录 | 读取方式 |
|---|---|
| [mcp.so](https://mcp.so/) | 读取 robots.txt 允许的站点地图和服务器页面：大约每秒一页，只读新增或有变化的页面，每天最多一小时；遇到 403 或 429 当天停止读取 |
| [Docker MCP Registry](https://github.com/docker/mcp-registry)（MIT） | 每个服务器的 `source.project` |
| [awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers)（MIT）和 [wong2/awesome-mcp-servers](https://github.com/wong2/awesome-mcp-servers)（MIT） | 清单里的仓库链接 |

- 我们只从目录里取它列出的 GitHub 仓库地址，另外从 MIT 许可的清单里取一句话简介。每一分都来自我们自己对 GitHub、npm、PyPI 的读取，和 Registry 服务器一样。
- 只有没有任何 Registry 条目列出的仓库才会加入。它的名字是小写的 `github.com/<所有者>/<仓库>`，页面上写明发现来源，并链接到每个目录里的对应条目。
- 评分：发布到官方 MCP Registry 后即满足命名空间一项；归属核对和声明版本不适用；只有 npm 或 PyPI 上的包信息反过来指向同一个仓库时才算找到包；其他检查完全相同。这类服务器与 Registry 服务器分开排名。
- 某个目录读不到，或者列表一下子少了一半以上时，沿用它上一次完整的列表。

## 证据多久读取一次

分数每天重新计算。以下情况发生时，当天就会重新读取该服务器的证据：Registry 条目有变化；仓库默认分支有新提交，或仓库改名、转移、归档；认领文件有变化。已认领的服务器每天核对。其余证据至少每周重新读取一次。每个服务器页面都会显示证据最近一次读取的日期。

## 每日历史记录

完整记录公开最近 3 个 UTC 自然日，以最新一次完整扫描日为准。早期指纹、签名和时间证明永久公开。私有副本核对通过后才移走记录，备份延迟时保留公开文件。[保存与手动清理](RETENTION.md)

Full daily records are public for the latest three UTC dates, ending on the newest full scan. Earlier fingerprints, signatures and time proofs stay public. A date moves only after its private copy checks out. A delayed backup leaves the public files in place. [Storage and manual cleanup](RETENTION.md)

名录中每台服务器首次出现时只记录当时的情况。服务器页面和 `check_mcp` 展示最近 30 天的变化和前后值，变化记录保留 90 天。安装来源或已知仓库所有者更换，或同名远程工具增删参数时，`check_mcp` 会建议重新确认，并给出最近一次发现这类变化的日期。仅更新版本号不会触发这条提醒。

我们每天向能读取的网络地址问一次，看它有没有回应，不带登录信息，也不调用工具。累计满 7 次后，服务器页面和 `check_mcp` 会显示近 30 天检测了几次、其中几次有正常回应。要求先登录、先付款或慢一点，也算正常回应。隔至少 10 分钟的两次尝试都失败，才记为没有正常回应。结果不明确的不计入次数，例如对方可能只拒绝我们的机器。记录从第一次检测那天开始，不影响分数。每天的结果保存在 `mcp-uptime` 分支。

我们比较完整公开工具清单中每个工具的第一层参数名。若新增参数的名称或说明提到路径、网址、命令或代码，页面会特别标出可能接收的内容。这项提示依据公开措辞判断。我们不运行工具，也不保存说明原文。格式不符合展示要求的名称用 `#` 开头的短编号代替。

[核实某一天的文件](https://synthfide.com/mcp/archive/)，也可以用 Python 3.12 安装 `cryptography` 50 或更高版本后运行 `python verify_daily.py YYYY-MM-DD`。日期可以换成留存的清单文件名。已有完整的 `mcp-data` 分支时，保留文件原有换行符，加上 `--ledger 目录` 即可查本地文件。有私有仓库的完整 Git 副本时，加上 `--private 目录` 可核实当天四份原件。加上 `--key ed25519.pub` 可要求签名必须与之前留存的公钥匹配。

发布后，Synthfide 会请求[互联网档案馆](https://help.archive.org/help/save-pages-in-the-wayback-machine/)保存当天已签名的清单、签名、每日清单汇总和公钥。每次尝试的结果都记在 `mcp-data` 分支的 `archive/mirrors.jsonl`。存档页只展示回读时与发布文件一致的副本链接。四个链接齐全时，运行 `python verify_daily.py YYYY-MM-DD --mirror URL`，把 URL 换成当天清单的第三方副本地址。脚本会从保存记录中查找另外三个地址。页面命令直接带上四个地址，逐份按实际保存时间读取。脚本从 GitHub 读取更早的记录、历史文件和时间证明。分支新增记录只与副本汇总比较，脚本不检查网站同步状态。

`/mcp/archive/` 下的 `YYYY-MM-DD.json` 列出规则版本、数据所在的 Git 版本、当天压缩快照和 latest.json.gz、events.jsonl、manifest.jsonl 的 SHA-256、上一份清单的 SHA-256（首日为空）及公钥的 SHA-256（未签名时为空）。文件路径相对 `history/`。`chain.jsonl` 每行完整保留一份清单，使用 UTF-8 紧凑 JSON，字段按名称排序，末尾有一个 LF。签名时生成的 `.json.sig` 是这些字节的 Ed25519 签名，`ed25519.pub` 是原始公钥的 Base64 文本。

脚本会核实已有的时间证明。加上 `--time` 后，至少一份证明核实通过才算成功。时间戳显示服务记录的时间。只有签名中注明了误差范围，脚本才会加上这段误差，显示清单最迟何时已存在。补到的证明可能晚于扫描日。

- RFC 3161 时间戳服务收到清单的 SHA-256 文件指纹。脚本用 OpenSSL 和证书链（`.json.tsa.pem`）核实服务返回的时间戳（`.json.tsr`）。
- 已签名的清单会连同文件指纹、签名和公钥交给 [Sigstore Rekor](https://rekor.sigstore.dev) 核实原有的 Ed25519 签名。公开透明日志记录文件指纹、签名和公钥。`.json.rekor` 文件保存条目编号、日志位置、带签名的时间和条目已收录的证明。
- 缺少证明时仍会发布，后续完整运行会自动补。仓库变量或环境变量 `SYNTHFIDE_TSA_URLS` 可按优先顺序填写多个 RFC 3161 地址，以逗号或空白分隔，默认使用 `https://freetsa.org/tsr`。脚本信任 FreeTSA 根证书和本机信任的根证书。新增服务需在响应里附上签名证书和所需的中间证书。
- 已有的 `.json.ots` 文件继续保留。只有完整核实这类旧证明时才需要额外安装 `ots` 客户端。

扫描程序每天为每个已评分的服务器保存一份完整记录（规则版本、12 项检查结果、分数、版本、仓库），并列出与前一天相比的变化。每天的文件通过 SHA-256 哈希链与之前所有日期相连，过去的记录无法被悄悄改写。你可以用 `python history.py verify <目录>` 自己核验。此外，哈希链的最新一行（`mcp-data` 分支上的 `history/manifest.jsonl`）每天都会通过 GitHub 构件证明签名，并写入公开的 Sigstore 透明日志，给每一天一个独立的时间证据：`gh attestation verify manifest.jsonl -R synthfide/synthfide`。只有在 7 天前存在同一规则下的可比记录时，才显示一周内的分数变化。

## 一键补齐缺少的文件

每个服务器页面都会列出能补上未通过检查的文件，内容按它在 Registry 的登记信息填好：`SECURITY.md`（写明在哪里私下报告）、`CHANGELOG.md`、`README.md` 或给已有 README 加的安装步骤（只在登记信息里有按声明版本查到的包、或登记了服务地址时提供）、`server.json`（发布时的条目），以及 `LICENSE`（GitHub 的许可证选择页）。知道默认分支、且文件不太长（能放进 GitHub 链接）时，新文件会在 GitHub 上打开已填好的内容，直接保存即可（否则可复制或下载）；给已有 README 加的安装步骤、以及写着别的名称的 server.json，会在 GitHub 上打开那个文件供修改；许可证会打开 GitHub 的许可证选择页（不知道分支时打开 choosealicense.com）。有内容的文件都能复制或下载，还有一段可复制的话，让编程智能体一次全部加好。每个文件旁的数字是按公开公式算出的提分；还有检查没读完时标 ≈，表示估算。同样的列表在每个服务器 JSON 的 `fixes` 字段里。Synthfide 不会往任何仓库写入内容。

## 改进记录

每个服务器的 `/mcp/api/<name>.json` 都有 `improvements` 列表。它对比评分规则相同、日期相邻的两份每日记录，按扫描发现改进的日期从新到旧排列。`checks` 列出新通过的检查，`improved` 列出得分提高但还没拿满分的检查。分数上升时，`from` 和 `to` 给出前后分数。等级提升时，`tier_from` 和 `tier_to` 给出前后等级，包括连续 30 天满分升到钻石。仅完成待检查项不会生成改进记录。原有的变化记录仍会显示下降情况。

有改进时，服务器页就会显示这张卡片。认领后，点击复制按钮即可获取与页面语言一致、带日期的最近一次改进链接，直接粘贴到 README。扫描发现有缺项的服务器默认分支有新提交，或发现登记信息更新时，会优先复查该服务器。

## 本周进步榜

[synthfide.com/mcp/improved](https://synthfide.com/mcp/improved/) 感谢上一个完整周（周一到周日，UTC）分数涨得最多的官方 Registry 服务器：比较两个周日的每日记录，规则版本相同。至少有一项检查从未满足变成满足（或得分提高）才会上榜；之前只是还没读到的检查不算，两项维护类检查（“近期有维护记录”和“状态为活跃、未归档”）也不算，它们可能在项目没有改动时变化。只比较之前记录里每项检查都已读完的服务器。每周一更新，数据在 `/mcp/api/improved.json`。上榜不改变分数、排名或搜索排序。

## 给智能体的数据接口

- 单个服务器：`https://synthfide.com/mcp/api/<名字>.json`
- 全部服务器：`https://synthfide.com/mcp/api/index.json`
- 生态报告：[synthfide.com/mcp/report](https://synthfide.com/mcp/report/)，数字见 `https://synthfide.com/mcp/report/data.json`。每天由与单个服务器文件相同的记录重新生成；用 `python report.py verify` 核对（加 `--full` 会读取每个服务器的文件，重算全部数字）。

## 自己运行

```bash
python scan.py registry data/registry.json
python sources.py fetch data/sources --budget-minutes 60   # optional: other directories
python sources.py merge data/registry.json data/sources
python scan.py signals data/registry.json data/signals.json [--github-api] [--budget-minutes 240]
python build.py data/registry.json data/signals.json _site --only-scanned --sources data/sources
```

以上命令只需 Python 3.10 或更高版本自带的工具。运行测试需要 Python 3.11 或更高版本。数据有误？[提交 issue](https://github.com/synthfide/synthfide/issues/new?labels=mcp-score)。
