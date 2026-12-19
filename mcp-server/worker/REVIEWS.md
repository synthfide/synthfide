# User reviews: data and restores / 用户评价：数据与恢复

**What is kept / 保存什么**

- A review: the server, the GitHub account number and username, the rating, the one line of text, the dates and a version number. No e-mail, no token, no address.
- A deleted review: its rating, text and username are cleared from the live database at once. The server, account number, version, hidden flag and dates stay so that an old request cannot bring the review back; the row is removed 30 days after the delete, or 180 days after its last change if it was hidden. D1 keeps its own history backups for up to 30 days.
- Daily post counts (`review_budget`, keyed by account number) are kept only for the current day's limit: the hourly run removes earlier days.
- 一条评价：服务器、GitHub 账号编号和用户名、评级、那一句话、日期和版本号。不存邮箱、token 或 IP 地址。
- 删除的评价：评级、文字和用户名立即从在线数据库清除。服务器、账号编号、版本、隐藏标记和日期会保留，用来防止旧请求让评价重新出现；删除满 30 天后清除这一行（被隐藏的，在最后一次改动满 180 天后清除）。D1 自带的历史备份最多保留 30 天。
- 每日发布计数（`review_budget`，按账号编号记录）只用于当天的上限：每小时任务会删除之前各天的计数。

**Restores / 恢复**

Reviews have a D1 database of their own, `synthfide-reviews`. Restoring `synthfide-outcomes` (claims, usage reports)
to an earlier time never touches reviews, so nothing needs to be done for reviews then.
评价有自己的 D1 数据库 `synthfide-reviews`。把 `synthfide-outcomes`（认领、使用回报）恢复到之前的时间点，完全不会影响评价，这时评价不需要任何操作。

`synthfide-reviews` itself is never restored to an earlier time and never rebuilt from a copy, because either could
bring back reviews their authors deleted or that were hidden. If it is ever lost or damaged, reviews are turned off:
add `REVIEWS_PAUSED = "1"` under `[vars]` in `wrangler.toml` and deploy. The deploy workflow then binds no reviews
database at all (so a missing database cannot stop the deploy), every review address answers 503, the card says
"Reviews can't be shown right now", and everything else works as before. Reviews open in two steps. First, after this is on main, start the "MCP remote endpoint" workflow by hand
on main with "Make the reviews database" ticked; it makes the database and prints its id, and binds nothing. Then save
that id in `mcp-server/worker/reviews-db-id`; reviews open on the deploy that follows. Only that exact database is
ever bound. A reviews database is made only while main has never had `reviews-db-id`, so a lost one is never made
again, re-runs of old workflow runs included: every deploy goes out with reviews off by itself. Bringing reviews
back after that is a separate decision, made then.

`synthfide-reviews` 本身从不恢复到之前的时间点，也从不从副本重建，因为这两种做法都可能让作者删掉的或被隐藏的评价重新出现。万一它丢失或损坏，就关闭评价：在 `wrangler.toml` 的 `[vars]` 加 `REVIEWS_PAUSED = "1"` 并部署。部署工作流这时完全不绑定评价库（缺失的库不会让部署失败）；开放评价分两步：先在 main 上手动运行 "MCP remote endpoint" 工作流并勾选"新建评价数据库"，这次运行只建库并打印 id，不绑定；再把这个 id 存进 `mcp-server/worker/reviews-db-id`，随后的部署开放评价。只会绑定这一个库。只有 main 从未有过 `reviews-db-id` 时才会建库，所以评价库丢失后不会再被新建（重跑旧的工作流也一样），之后每次部署都自动以关闭评价的方式进行。此后评价相关地址都返回 503，卡片显示"暂时看不到评价"，其他功能照常。之后是否以及如何重新开放评价，届时另行决定。

**Hiding a review / 隐藏一条评价**

Reports arrive in the daily feedback digest. To hide one: `POST https://mcp.synthfide.com/review/internal` with
`Authorization: Bearer <CLAIM_INTERNAL_KEY>` and `{"action": "hide", "subject": "server:<name>", "gh_id": <id>}`
(`"show"` undoes it). The flag stays through deletes and later edits by the author.
举报会出现在每日反馈汇总里。隐藏方法见上；隐藏标记在作者删除或修改后仍然有效。
