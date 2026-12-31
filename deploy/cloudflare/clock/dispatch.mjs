// The writer queue in Actions also covers a lost response and the independent GitHub schedule.
export async function dispatch(at, token, send = fetch, now = Date.now()) {
  const stamp = new Date(at).toISOString();
  const day = stamp.slice(0, 10);
  if (now < at || now - at >= 300000) return;
  const minute = stamp.slice(14, 16);
  if (minute[1] !== "7") return;
  if (!token) throw new Error("Set the daily key. / 请设置每日任务密钥。");
  // Every ten minutes the branches are looked at, every hour the daily allowances, and once a day the full run starts as well.
  // One that fails does not hold up the others.
  // 每 10 分钟检查一次分支，每小时检查一次当天的额度，每天启动一次正式任务。其中一个失败，不影响其他。
  const due = [["branch-check.yml", {}]];
  if (minute === "17") due.push(["cloudflare-usage.yml", {}]);
  if (stamp.slice(11, 16) === "03:17") due.push(["mcp-score.yml", { deploy: true }]);
  const done = await Promise.allSettled(due.map(([workflow, inputs]) => start(workflow, inputs, token, send)));
  const failed = done.find((d) => d.status === "rejected");
  if (failed) throw failed.reason;
  console.log(day, "GitHub received the request. / GitHub 已收到请求。");
}

async function start(workflow, inputs, token, send) {
  const response = await send(
    "https://api.github.com/repos/synthfide/synthfide/actions/workflows/" + workflow + "/dispatches",
    {
      method: "POST",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
      headers: {
        "User-Agent": "synthfide-clock",
        Authorization: "Bearer " + token,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    },
  );
  if (![200, 204].includes(response.status)) {
    throw new Error("GitHub did not accept the request. / GitHub 未接受请求。(" + response.status + ")");
  }
}
