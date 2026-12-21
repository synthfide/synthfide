# Lookup privacy checks / 查询隐私清单

Production unverified / 生产环境未验证

Run `python -X utf8 mcp-server/scripts/check_privacy.py` locally. Use `--write-doc` to regenerate this checklist. Store evidence separately in a restricted location.
本机运行上述命令核对仓库。加上 `--write-doc` 重新生成清单。证据单独存放在受限位置。

POST keeps the number out of the request URL and ordinary URL-based access logs. Bodies and linked events still need live checks. Website GET requests still include the public website in the URL. A rejection cannot remove an address already logged upstream.
POST 让编号避开网址及按网址记录的访问日志。正文和可关联事件仍需线上检查。网站 GET 查询仍会在网址中包含公开网站。上游已经记录的网址无法靠拒绝请求撤回。

- [ ] Send a unique test phrase in the body of POST /find and through find_tool. Try a match, no match, invalid fields, broken JSON, an oversized body, rate limits and a failed file read. Check each item below for the phrase and its encoded forms as well as the test number. Verify no-store on every /find response and check static file requests and cache keys.\
  用专用测试短语分别调用 POST /find（只填正文）和 find_tool。测试有匹配、无匹配、字段错误、正文损坏、正文过大、限流和文件读取失败。以下各项同时查测试短语、编码形式和测试编号。核对每个 /find 响应都禁止缓存，并检查静态文件请求和缓存键。

- [ ] Use a dedicated test number and two controlled networks. Record UTC time, release and settings. Send a normal check, a failed confirmation, a malformed body and a controlled database error through POST /agent and check_agent. Never put the number in a URL.\
  用专用测试编号和两个受控网络，记录世界时间、版本和配置。分别通过 POST /agent 和 check_agent 测试正常查询、确认失败、正文损坏及受控数据库异常。编号只放正文。

- [ ] Inspect deployed Worker settings, invocation logs, traces, sampling, live tails, error reporting and third-party destinations. Search for the test number, encoded forms and request IDs. Check bodies, headers, exception details and response samples.\
  核对线上 Worker 配置、调用日志、追踪、抽样、实时日志、错误上报和外部接收方。搜索测试编号、编码形式及请求编号，检查正文、请求头、异常细节和响应样本。

- [ ] Check CDN, security events, request filters, rate limits, access logs, exports and origin subrequests. Try joining the number to source IP, network, client, referral or time by request ID and timestamp.\
  检查 CDN、安全事件、请求过滤、限流、访问日志、导出和回源请求。按请求编号、时间尝试将查询对象与来源地址、网络、客户端或引荐信息关联。

- [ ] Compare D1 schemas and row changes, database query logs and parameters, KV, analytics, caches and feedback before and after each probe. Separate existing public records, consented reports and submissions from checks. Confirm the hourly cleanup and oldest network entry.\
  逐次对比 D1 表结构及行变化、数据库查询日志和参数、键值存储、统计、缓存和反馈。区分已有公开记录、经同意的回报、提交和查询。核对每小时清理情况及最旧网络记录。

- [ ] List retention, access and deletion settings for backups, point-in-time recovery, exports, incident archives and log receivers. Verify an isolated restore and recheck after expiry. Keep only redacted evidence with operator, time, location, retention and result. Any unexplained join or inaccessible store stays open.\
  列出备份、按时间恢复、导出、事故存档和日志接收方的保留期、访问权限及删除设置。隔离恢复抽查，到期后复查。证据只留脱敏版，写明执行人、时间、位置、保留期和结果。发现未知关联或无法查看的位置时保持未验证。
