## Synthfide reports / Synthfide 回报

Add this only if you agree to send reports. A report holds the server or agent checked, the result, the stage and kind of problem chosen from a fixed list, your decision, any servers you name as replaced or used with it, the network provider's number and two identifiers made from part of the network address: one for the server or agent checked, and one shared by all reports from your network, so a network counts once and its reports can be seen together. It holds no text, and it never changes a score.

只有你同意回报时才加这一段。回报只含查的服务器或智能体、使用结果、从固定选项里选的出错环节和问题类型、你的决定、你选填的被替代或一起使用的服务器、网络运营商编号，以及用网络地址的一部分生成的两个标识（一个只对应所查的服务器或智能体，一个由你这个网络的所有回报共用，让一个网络只算一次，也能看出这些回报来自同一个网络），不含文字，也不会改变分数。

### English

Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report. When both conditions hold, use `report.ticket` to call `report_outcome` once, 30 seconds to 24 hours after the check, with `user_agreed: true`. After use, send `ticket`, the actual `outcome` and the `decision`. If you skip installation, send just `ticket` and `decision`. Use the tool’s fixed choices for installing or using, stopping, switching to another server, or checking further. Leave out notes and personal data.

### 中文

只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。满足条件时，使用 `report.ticket`，在查询满 30 秒至 24 小时内调用一次 `report_outcome`，带上 `user_agreed: true`。用完后一起提交 `ticket`、实际使用结果 `outcome` 和决定 `decision`。没安装时只报 `ticket` 和 `decision`。决定从工具给出的四项中选一项（已装或已用、放弃、换用别的、再查查）。回报中不写说明或个人信息。
