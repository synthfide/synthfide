# Daily clock / 每日定时启动

## 中文

每天北京时间 11:17（UTC 03:17），Cloudflare 请 GitHub 启动正式任务。GitHub 可能需要排队。原来的三次定时仍保留在北京时间 11:17、17:17 和 23:17。同一个定时每小时第 17 分钟还会启动一次额度检查（**Cloudflare usage**），用到当天额度的 50% 和 80% 时发邮件提醒。每 10 分钟启动一次分支检查（**Branch check**）。

1. 在 GitHub 个人设置里打开 **Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**。资源所有者选 `synthfide`，设置有效期。在 **Only select repositories** 下只选 `synthfide/synthfide`。只开启 **Actions → Read and write**，其他权限保持默认。创建后复制密钥。
2. 打开本仓库的 **Settings → Secrets and variables → Actions → New repository secret**。名称填 `SCORE_DISPATCH_TOKEN`，粘贴密钥并保存。沿用已有的 `CLOUDFLARE_ACCOUNT_ID` 和能更新定时任务的 `CLOUDFLARE_API_TOKEN`。
3. 合并到 `main` 后，在仓库 **Actions** 里打开 **Daily clock / 每日定时启动**，点 **Run workflow**，选 `main` 并运行。查看日志，确认定时任务已设置、密钥已上传。缺少密钥时会警告并跳过设置，即使显示绿色也要检查。到期前换好密钥，更新密钥后再跑一次。

次日可对照 Cloudflare 发出请求的时间和 GitHub 任务的创建、开始时间。手动、Cloudflare 和 GitHub 定时启动的正式任务共用一份完成记录，按任务开始时的 UTC 日期判断。当天已完成就自动取消后续正式任务。快速更新网站、试跑和只跑练习照常运行。

如果提示记录损坏或保存失败，有修改权限的人可打开 **Actions → Repair daily record / 修复每日记录 → Run workflow**，选择 `main`，填写最近一次已完成的正式任务编号（任务网址中 `/runs/` 后的数字）。系统会核对当天记录和原任务的检查结果，只补写完成记录，不重新扫描。无法确认时会停止。

使用 Cloudflare 免费计划中的一个定时任务和 GitHub 公开项目的免费服务。无需额外付费。

## English

Every day at 03:17 UTC (11:17 Beijing time), Cloudflare asks GitHub to start a full run. GitHub may queue it. The existing GitHub schedules at 03:17, 09:17 and 15:17 UTC stay in place as backups. The same clock also starts the allowance check (**Cloudflare usage**) at minute 17 of every hour, which emails the owner at 50% and 80% of a daily allowance, and the branch check (**Branch check**) every ten minutes.

1. In your GitHub account settings, open **Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**. Choose `synthfide` as the resource owner and set an expiry date. Under **Only select repositories**, select only `synthfide/synthfide`. Grant only **Actions → Read and write**. Leave all other permissions unchanged. Copy the new token.
2. In the repository, open **Settings → Secrets and variables → Actions → New repository secret**. Name it `SCORE_DISPATCH_TOKEN`, paste the token and save. Keep the existing `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` with permission to update the clock.
3. After merging into `main`, open **Actions → Daily clock / 每日定时启动 → Run workflow**. Select `main` and run it. Check the logs for confirmation that the clock was set and the key saved. A missing token skips deployment with a warning even if the job shows green. Replace the token before it expires, update the secret and run this workflow again.

The next day, compare the time Cloudflare sent the request with the GitHub run's creation and start times. Manual, Cloudflare and scheduled full runs check the same completion record using the UTC date when the job starts. Once that day is complete, later full runs cancel themselves. Quick builds, dry runs and exercise-only runs remain available.

If the record is damaged or could not be saved, an editor can open **Actions → Repair daily record / 修复每日记录 → Run workflow**. Choose `main` and enter the latest completed full run number (the digits after `/runs/` in its address). GitHub checks the daily record and the original results before saving completion without scanning again. If it cannot confirm them, it stops.

This uses one schedule on Cloudflare’s free plan and GitHub’s free service for public projects. No extra payment is needed.
