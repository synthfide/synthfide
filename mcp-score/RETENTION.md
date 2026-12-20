# 每日记录的保存与核实 / Keeping and checking daily records

## 设置 / Setup

1. 建立私有 GitHub 仓库 `synthfide/synthfide-ledger`。如用其他仓库，在源仓库的 Actions 变量 `LEDGER_REPOSITORY` 填入 `owner/repo`。目标仓库的 `ledger` 分支由流程创建和维护，始终保持私有。
   Create a private GitHub repository named `synthfide/synthfide-ledger`, or set the source repository's Actions variable `LEDGER_REPOSITORY` to `owner/repo`. The workflow creates and maintains the destination's `ledger` branch. Keep that repository private.
2. 在目标仓库添加专用 SSH 部署公钥并允许写入。把对应私钥保存为源仓库的 Actions 机密 `LEDGER_PRIVATE_KEY`。没有该机密时，完整扫描在摘要中提示一行，保留全部公开文件。
   Give a dedicated SSH deploy key write access on the destination. Store its private key as the source Actions secret `LEDGER_PRIVATE_KEY`. Without it, the full run writes one summary line and retains all public files.

## 文件与用途 / Files and readers

| 路径 / Path | 范围与用途 / Scope and readers |
| --- | --- |
| `history`, `agents/history`, `outcomes/history`, `delegations/history` | 四套记录的每日快照、逐日事件和最新值。评分卡、周榜、智能体身份与可用性、使用汇总和授权列表分别读取这些记录。 / Daily snapshots, events and latest values feed score cards, weekly improvements, agent identity and availability, usage summaries and delegations. |
| `history/changes.json.gz` | 当前目录基线、最近出现的项目和变化。私有副本恢复历史，公开文件只保留窗口内的项目和变化。 / Registry baseline, last sightings and changes. The private copy restores history. The public file retains recent entries and changes. |
| `*/manifest.jsonl`, `*/window.json`, `archive/` | 永久保留每日指纹、前后关系、已保存版本、签名、公钥和时间证明。正式发布后，请求互联网档案馆保存已签名的每日清单、签名、清单汇总和公钥。完整发布当天未签名时只请求保存清单汇总。不会提交历史原件。 / Permanent fingerprints, links, backup references, signatures, public key and time proofs. After deployment, the Internet Archive receives requests for the signed manifest, its signature, the daily list and the public key. For unsigned days a full deployment requests only the daily list. The original history files stay out of these requests. |
| `claims.json`, `claims-live.json`, `early-snapshot.json`, `agents/history/acknowledged.json`, `tools-enabled`, `last-full-success.json` | 认领状态、启动名单、确认标记及扫描进度原样保留。 / Claim state, launch eligibility, acknowledgement IDs and scan progress stay in place. |

完整扫描以最新 MCP 清单的 UTC 日期和前两日为公开范围，漏扫日也计入。流程将当时的分支及其历史接入私有分支，在空目录重新取回，逐日比对签名清单中的四个文件指纹，并核对四套历史的原始字节与历史链。早于首份签名清单的日期按原历史链和文件字节核对。任一步未完成都保留公开文件。构建只在临时目录恢复历史。无法读取私有记录时，仅用公开范围，缺少对比日期的周榜留空。

The public window covers the newest MCP manifest's UTC date and the two preceding calendar days, including gaps. The full run saves the branch and its ancestry privately, fetches into an empty directory, checks the four digests per archived date and compares all four histories byte for byte and against their chains. Days before the first archive use the history chain and original bytes. An incomplete check leaves public files intact. Builds restore history in temporary storage. Without private access they use recent public records and omit weekly comparisons with missing dates.

### 延迟补录 / Delayed records

补录按本次扫描的 UTC 日期计算公开范围。超过范围的新记录先在独立的私有目录中保存并回读，未通过核对就不更新公开清单。智能体撤下后，`agents/history/removed.json` 保留 ID、撤下时间和确认标记。服务改名关系随目录变化文件保留，用于恢复旧事件。

Backfills use the UTC scan date. Older additions go directly to private storage and must pass readback before the public manifest advances. The removal index retains agent IDs, removal times and acknowledgement flags. The registry change file also carries dated renames so restored events follow the service.

缺少基线时，`outcomes/waiting.json` 和 `agents/waiting.json` 记录未完成日期，工作流不写当天成功标记。恢复后，使用汇总从上次发布日逐日重算，发布成功后再清理原始回报。智能体从对应 Actions 运行下载加密的 `agent-pending-*` 附件，逐日核对指纹、解密并回放。附件缺失、过期或密钥变化导致无法解密时，保留待补日期，不能用新扫描代替旧读数。

When a baseline is missing, the two waiting files list incomplete dates and the full run stays unmarked. Usage replays each day before pruning. Agent replay checks and decrypts each run's encrypted scan artifact in order. An expired, missing or unreadable artifact leaves its date pending.

## 核实与手动清理 / Verification and manual cleanup

`python mcp-score/verify_daily.py YYYY-MM-DD` 核实指纹、清单顺序、签名状态和可用的时间证明。加 `--time` 要求至少一份证明通过核实。RFC 3161 需要 OpenSSL，Sigstore Rekor 可独立核实，旧版证明可用 `ots` 核实。用 `git clone --branch ledger git@github.com:synthfide/synthfide-ledger.git` 获取完整私有副本，加 `--private synthfide-ledger` 核实原件。离线比对时另加 `--ledger 本地公开分支目录`。

The command above checks fingerprints, linked lists, signature status and available time proofs. Add `--time` to require a verified proof. RFC 3161 uses OpenSSL. Sigstore Rekor can be checked independently. The optional `ots` client verifies legacy proofs. Clone the private branch with the command above, keeping its entire history, and add `--private synthfide-ledger` to check the originals. For local comparison also pass `--ledger PUBLIC_CHECKOUT`.

存档页列出四份副本后，可用 `--mirror URL` 指定当天清单的互联网档案馆地址，也可同时用 `--private` 比对原件。`--mirror` 和 `--ledger` 不能同时使用。分支若有更新，结果只说明它比副本新。

Once the archive page lists all four copies, pass the manifest’s Wayback URL with `--mirror URL`. Use `--private` alongside it to check the originals. Choose either `--mirror` or `--ledger`. In mirror mode, newer records on the branch are relative to the saved list.

早于首份存档的日期，使用后续签名覆盖的历史清单核实快照和事件指纹。时间证明仅对应后续清单。在线核实时公开窗口或历史清单持续变化会返回退出码 2，表示无法核实。

For earlier days, a later signature covers the snapshot and event fingerprints in the history manifest. Any time proof belongs to that later manifest. Repeated changes to the public window or manifest during online verification give exit code 2 (inconclusive).

在完整扫描成功移走旧记录后，打开 Actions → **Clean mcp-data history / 清理公开分支旧历史** → Run workflow，选择 `main`，勾选确认并运行。流程重新保存并取回私有副本，核对通过后，使用当前文件树创建无父版本的新历史。只在远端版本未变时替换 `mcp-data`。分支保护需允许该操作。每次后续移走都会留下新的旧版本，可按需再次手动清理。其他人已保存的副本、旧链接缓存及其他引用可能继续存在。

After a successful move, open Actions → **Clean mcp-data history / 清理公开分支旧历史** → Run workflow. Select `main`, tick the confirmation box and run. The job saves and fetches the private copy again, verifies it, then starts a new history from the unchanged current tree. It replaces only `mcp-data` if its remote tip still matches. Branch protection must allow the update. Later moves leave new historical versions, so repeat manually as needed. Existing downloads, caches and other references may remain accessible.
