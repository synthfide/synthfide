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

`synthfide-reviews` itself is not restored to an earlier time with its content, because that would bring back reviews
their authors deleted or that were hidden. If it is ever damaged and must be restored:
`synthfide-reviews` 本身不带内容回退到之前的时间点，因为那会让作者删掉的或被隐藏的评价重新出现。如果它损坏、必须恢复：

1. Add `REVIEWS_PAUSED = "1"` under `[vars]` in `wrangler.toml` and deploy: every review address answers 503 and the
   card says reviews can't be shown right now. / 在 `wrangler.toml` 的 `[vars]` 加 `REVIEWS_PAUSED = "1"` 并部署。
2. Restore: `npx wrangler d1 time-travel restore synthfide-reviews --timestamp=<time>`.
3. Clear every restored review in one statement, which also raises each version so that no request made before can
   change anything: `npx wrangler d1 execute synthfide-reviews --remote --command "UPDATE reviews SET login = '', rating = NULL, text = NULL, deleted = 1, version = version + 1"`.
   一条语句清空所有恢复出来的评价，同时提升版本号，之前发出的任何请求都改不了它们。
4. Remove `REVIEWS_PAUSED` and deploy. Authors can post again; no restored review is ever shown again.
   去掉 `REVIEWS_PAUSED` 再部署。作者可以重新发布；恢复出来的评价不会再公开。

No copy of the review tables is made outside D1 at any step.
整个过程不在 D1 之外复制评价数据。

**Hiding a review / 隐藏一条评价**

Reports arrive in the daily feedback digest. To hide one: `POST https://mcp.synthfide.com/review/internal` with
`Authorization: Bearer <CLAIM_INTERNAL_KEY>` and `{"action": "hide", "subject": "server:<name>", "gh_id": <id>}`
(`"show"` undoes it). The flag stays through deletes and later edits by the author.
举报会出现在每日反馈汇总里。隐藏方法见上；隐藏标记在作者删除或修改后仍然有效。
