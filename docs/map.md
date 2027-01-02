# Where things are / 功能地图

What each part does and which files to open. Each name is one file in the folder of its section; its first lines say more. The Lint check keeps this page complete.
每个功能要打开哪些文件。名字就是该节文件夹里的文件，开头几行有更多说明。Lint 检查会保证这页不缺不多。

## Answering agents / 回答智能体的服务: `mcp-server/src/`

| What / 功能 | Files / 文件 |
| --- | --- |
| Where a call comes in: the live endpoint, the npm package, the number tool / 入口：线上服务、npm 包、编号工具 | `worker.ts` `index.ts` `server.ts` `identity-cli.ts` |
| The list of tools / 工具清单 | `tools.ts` `discovery.ts` |
| Look up and compare MCP servers, one plain verdict / 查和比较 MCP 服务器，给一句结论 | `lookup.ts` `normalize.js` `data.ts` `verdict.ts` |
| Find a tool for a task / 按需求找工具 | `find-tool.ts` `find-index.js` `query-fields.js` |
| Check an agent, submit one / 查智能体、提交智能体 | `agentcheck.ts` `agents.ts` `agent-queue.ts` `reach.ts` `delegation.ts` |
| Agents' numbers: signing, meeting, records / 智能体编号：签名、互相确认、记录 | `identity.ts` `identitycheck.ts` `session.ts` `local.ts` `records.ts` `cooperation-decision.ts` `owner-view.ts` `retired-notes.ts` |
| Numbers whose keys we keep, and the spaces' tools / 代管钥匙的编号、空间的工具 | `hosted.ts` `rooms.ts` `pack.ts` |
| Claim a server / 认领服务器 | `claim.ts` `claimhttp.ts` `verified-owner.ts` |
| Reviews, feedback, usage reports / 评价、反馈、使用回报 | `review.ts` `reviewhttp.ts` `feedback.ts` `outcome.ts` |
| Daily exercises / 每日试用 | `trial.ts` `trial-catalog.generated.ts` |
| Usage numbers, for the site owner / 使用统计，只给站长看 | `stats.ts` `usage.ts` `usage-records.ts` `visits.ts` `reports-page.ts` `first-report.ts` `first-page.ts` |

## Scores and their pages / 透明度分和页面: `mcp-score/`

| What / 功能 | Files / 文件 |
| --- | --- |
| Collect public facts / 收集公开资料 | `scan.py` `sources.py` `tool_list.py` `uptime.py` `directory_snapshot.py` `changes.py` |
| Score, and an independent audit / 打分、独立核对 | `score.py` `audit.py` |
| Build the pages / 生成页面 | `build.py` `directory.py` `site_search.py` `tools_nav.py` `sitemap.py` `check_first.py` `project_guides.py` `report.py` `improved.py` `privacy.py` |
| On a server's page: picture, badge, install, fixes / 单个服务器页：分数图、徽章、安装、改进办法 | `card.py` `verify_cards.py` `badge.py` `install.py` `before_install.py` `fixes.py` |
| Files the live service reads / 给线上服务读的文件 | `lookup.py` `find_tool.py` `claim_assets.py` |
| Claims, reports, statements: daily sync / 认领、回报、声明的每日同步 | `claims.py` `claim_sync.py` `outcomes.py` `delegations.py` `feedback_daily.py` `visits.py` |
| The signed daily record / 每日签名记录 | `daily.py` `daily_archive.py` `daily_proofs.py` `history.py` `verify_daily.py` `mirror_daily.py` `retention.py` `rebuild_store.py` |
| Running each day / 每天的运行 | `due.py` `completion.py` `publication.py` `retry_run.py` `trial_refresh.py` `check_sample.py` |

## Agent profiles / 智能体档案: `agents/`

| What / 功能 | Files / 文件 |
| --- | --- |
| Find cards, read them, score them / 找名片、读名片、打分 | `agent_queue.py` `agent_scan.py` `agent_card.py` `agent_score.py` `reach.py` |
| Keep the history / 保存历史 | `agent_history.py` `agent_pending.py` `cache_crypt.py` |
| Build and check the pages / 生成和检查页面 | `agent_build.py` `site_check.py` `stats.py` |

## Everything else / 其他

| What / 功能 | Where / 位置 |
| --- | --- |
| Home pages / 首页 | `site/build.py`, words and examples beside it / 文字和例子在旁边 |
| Looks shared by the pages / 各页面共用的样式 | `assets/dawn.css`, `mcp-score/static/`, `agents/dawn.css` |
| Going live / 上线 | `.github/workflows/site-cloudflare.yml`, `.github/workflows/mcp-worker.yml`, `deploy/cloudflare/` |
| Each day's run / 每日运行 | `.github/workflows/mcp-score.yml` |
| The spaces: which version is live / 空间：线上是哪个版本 | `deploy/space-version`, `deploy/space.sh` |
| Going back to an earlier moment, and practising it / 退回到之前某一刻，以及演练 | `deploy/cloudflare/rescue.py`, `.github/workflows/rescue.yml` |
| How many spaces there are, by email to the owner / 空间数目，发给站长 | `deploy/cloudflare/spaces.py`, `.github/workflows/spaces-count.yml` |
| Checks / 检查 | `tools/verify.mjs`, `tools/lint/` |
| How to write code here / 怎么写代码 | `docs/writing-code.md` |
