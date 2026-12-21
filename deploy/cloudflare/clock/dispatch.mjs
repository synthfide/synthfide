// The writer queue in Actions also covers a lost response and the independent GitHub schedule.
export async function dispatch(at, token, send = fetch, now = Date.now()) {
  const stamp = new Date(at).toISOString();
  const day = stamp.slice(0, 10);
  if (now < at || now - at >= 300000) return;
  if (stamp.slice(11, 16) !== "03:17") return;
  if (!token) throw new Error("Set the daily key. / 请设置每日任务密钥。");
  const response = await send("https://api.github.com/repos/synthfide/synthfide/actions/workflows/mcp-score.yml/dispatches", {
    method: "POST", redirect: "error", signal: AbortSignal.timeout(15000),
    headers: { "User-Agent": "synthfide-clock", Authorization: "Bearer " + token,
      Accept: "application/vnd.github+json", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main", inputs: { deploy: true } })
  });
  if (![200, 204].includes(response.status)) {
    throw new Error("GitHub did not accept the request. / GitHub 未接受请求。(" + response.status + ")");
  }
  console.log(day, "GitHub received the request. / GitHub 已收到请求。");
}
