# User reviews: data and restores / 用户评价：数据与恢复

**What is kept / 保存什么**

- A review: the server, the GitHub account number and username, the rating, the one line of text, the dates and a version number. No e-mail, no token, no address.
- A deleted review: its rating, text and username are cleared from the live database at once. The server, account number, version, hidden flag and dates stay so that an old request cannot bring the review back; the row is removed 30 days after the delete, or 180 days after its last change if it was hidden. D1 keeps its own history backups for up to 30 days.
- 一条评价：服务器、GitHub 账号编号和用户名、评级、那一句话、日期和版本号。不存邮箱、token 或 IP 地址。
- 删除的评价：评级、文字和用户名立即从在线数据库清除。服务器、账号编号、版本、隐藏标记和日期会保留，用来防止旧请求让评价重新出现；删除满 30 天后清除这一行（被隐藏的，在最后一次改动满 180 天后清除）。D1 自带的历史备份最多保留 30 天。

**Restores / 恢复**

Reviews have a D1 database of their own, `synthfide-reviews`. Restoring `synthfide-outcomes` (claims, usage reports)
to an earlier time never touches reviews, so nothing needs to be done for reviews then.
评价有自己的 D1 数据库 `synthfide-reviews`。把 `synthfide-outcomes`（认领、使用回报）恢复到之前的时间点，完全不会影响评价，这时评价不需要任何操作。

`synthfide-reviews` itself is never restored to an earlier time, because that would bring back reviews their authors
deleted. If it is ever lost or damaged, it is replaced by a new, empty database:
`synthfide-reviews` 本身从不恢复到之前的时间点，因为那会让作者删掉的评价重新出现。万一它丢失或损坏，就换成一个新的空数据库：

1. In `.github/workflows/mcp-worker.yml`, change the reviews database's name (for example `synthfide-reviews` to
   `synthfide-reviews-2`) and deploy. The workflow creates it, applies `reviews.sql` and binds it; nothing is copied
   from the old one. / 在部署工作流里把评价库的名字换成新名字并部署：工作流会新建、建表并绑定，旧库的内容一条也不搬。
2. Delete the old database in the Cloudflare dashboard once the deploy is live.
   新部署生效后，在 Cloudflare 后台删除旧库。

All reviews start again from empty; authors can post again. Hides set by hand are kept in `synthfide-outcomes`
(`review_holds`), so a hidden review posted again by the same account is hidden at once. A request made before the
switch can change nothing in the new database: an edit or a delete names a version that no row there has.
所有评价从空开始，作者可以重新发布。手动隐藏的记录保存在 `synthfide-outcomes` 的 `review_holds` 里，所以同一账号重新发布的被隐藏评价会立即隐藏。切换前发出的请求改不了新库里的任何东西：修改和删除带的版本号在新库里不存在。

**Hiding a review / 隐藏一条评价**

Reports arrive in the daily feedback digest. To hide one: `POST https://mcp.synthfide.com/review/internal` with
`Authorization: Bearer <CLAIM_INTERNAL_KEY>` and `{"action": "hide", "subject": "server:<name>", "gh_id": <id>}`
(`"show"` undoes it). The flag stays through deletes and later edits by the author, and the hold
(`review_holds` in `synthfide-outcomes`) lasts until it is lifted or for 180 days.
举报会出现在每日反馈汇总里。隐藏方法见上；隐藏标记在作者删除或修改后仍然有效。
