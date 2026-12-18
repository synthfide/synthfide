# User reviews: data and restores / 用户评价：数据与恢复

**What is kept / 保存什么**

- A review: the server, the GitHub account number and username, the rating, the one line of text, the dates and a version number. No e-mail, no token, no address.
- A deleted review: its rating, text and username are cleared from the live database at once. The server, account number, version, hidden flag and dates stay so that an old request cannot bring the review back; the row is removed 30 days after the delete, or 180 days after its last change if it was hidden. D1 keeps its own history backups for up to 30 days.
- 一条评价：服务器、GitHub 账号编号和用户名、评级、那一句话、日期和版本号。不存邮箱、token 或 IP 地址。
- 删除的评价：评级、文字和用户名立即从在线数据库清除。服务器、账号编号、版本、隐藏标记和日期会保留，用来防止旧请求让评价重新出现；删除满 30 天后清除这一行（被隐藏的，在最后一次改动满 180 天后清除）。D1 自带的历史备份最多保留 30 天。

**Restoring D1 to an earlier time / 把 D1 恢复到之前的时间点**

A restore must never bring back a deleted or hidden review. The live review tables are the record: they are frozen,
saved, and put back after the restore. `KEY` below is `CLAIM_INTERNAL_KEY`; `I` is `https://mcp.synthfide.com/review/internal`.
恢复绝不能让已删除或已隐藏的评价重新出现。在线的评价表就是准绳：先冻结、导出，恢复后原样放回。

1. Pause: add `REVIEWS_PAUSED = "1"` under `[vars]` in `wrangler.toml` and deploy. Review addresses answer 503
   ("Reviews can't be shown right now"). Other features may slow down briefly while D1 is exported.
2. Freeze: `curl -X POST -H "authorization: Bearer $KEY" -d '{"action":"freeze"}' $I` answers `{"frozen":true}`. From
   here no statement can change a review, including one from a request that was already under way: every such
   statement checks the freeze row itself.
3. Save the review tables: `npx wrangler d1 export synthfide-outcomes --remote --table reviews --table review_budget --no-schema --output reviews.sql`.
   Keep `reviews.sql` on the operator's machine only and delete it when step 5 is done.
4. Restore D1: `npx wrangler d1 time-travel restore synthfide-outcomes --timestamp=<time>`. Note the bookmark it prints
   for the state before the restore.
5. Put the review tables back, frozen, in one go: make `put-back.sql` with
   `INSERT INTO review_state (k, v) VALUES ('frozen', 'restore') ON CONFLICT(k) DO NOTHING; DELETE FROM reviews; DELETE FROM review_budget;`
   followed by the contents of `reviews.sql`, and run `npx wrangler d1 execute synthfide-outcomes --remote --file put-back.sql`.
   Anything written between steps 4 and 5 is removed by the DELETE.
6. Check: `SELECT count(*), sum(deleted), sum(hidden) FROM reviews` matches the same query run before step 3.
7. Thaw (`{"action":"thaw"}`), remove `REVIEWS_PAUSED` and deploy.

If step 3 cannot be done: restore to the bookmark from step 4 (the newest state) and try step 3 again. If the newest
state cannot be read at all, stay paused and clear every restored review before thawing:
`UPDATE reviews SET login = '', rating = NULL, text = NULL, deleted = 1, version = version + 1` (their authors can post
again). A restored review is never made public again only because it looks fine.
如果第 3 步做不到：先用第 4 步记下的书签恢复到最新状态，再导出一次。最新状态也读不到时，保持暂停，并在解冻前清空所有恢复出来的评价（作者可以重新发布）；不能因为看起来没问题就让恢复出来的评价重新公开。

**Hiding a review / 隐藏一条评价**

Reports arrive in the daily feedback digest. To hide one: `POST https://mcp.synthfide.com/review/internal` with
`Authorization: Bearer <CLAIM_INTERNAL_KEY>` and `{"action": "hide", "subject": "server:<name>", "gh_id": <id>}`
(`"show"` undoes it). The flag stays through deletes and later edits by the author.
举报会出现在每日反馈汇总里。隐藏方法见上；隐藏标记在作者删除或修改后仍然有效。
