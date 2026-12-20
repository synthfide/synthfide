## Synthfide reports / Synthfide 回报

Add this only if you agree to send reports. A report holds the server name, the result, your decision and any servers you name as replaced or used with it. It holds no text and no personal data, and it never changes a score.

只有你同意回报时才加这一段。回报只含服务器名、使用结果、你的决定，以及你选填的被替代或一起使用的服务器，不含文字和个人信息，也不会改变分数。

### English

With a `report.ticket`, call `report_outcome` once, 30 seconds to 24 hours after the check, with `user_agreed: true`. After use, send `ticket`, the actual `outcome` and the `decision`. If you skip installation, send just `ticket` and `decision`. Use the tool’s fixed choices for installing or using, stopping, switching to another server, or checking further. Leave out notes and personal data.

### 中文

拿到 `report.ticket` 后，在查询满 30 秒至 24 小时内调用一次 `report_outcome`，带上 `user_agreed: true`。用完后一起提交 `ticket`、实际使用结果 `outcome` 和决定 `decision`。没安装时只报 `ticket` 和 `decision`。决定从工具给出的四项中选一项（已装或已用、放弃、换用别的、再查查）。回报中不写说明或个人信息。
