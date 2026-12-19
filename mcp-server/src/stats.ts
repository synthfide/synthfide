// Private usage page: https://mcp.synthfide.com/stats#<key>. The key stays after the # so it never reaches the server
// in an address (or any request log): the page's script sends it in a header to /stats/data, which answers only the one
// key whose SHA-256 is configured (STATS_KEY_SHA256 in wrangler.toml). The repository never holds the key itself.
// 私有使用看板：密钥放在 # 后面，不会出现在任何请求地址或日志里；页面脚本用请求头发送密钥。仓库里只有密钥的 SHA-256。
import type { DB } from "./claim.js";
import { board, type Board, type Row } from "./usage.js";

type Env = { OUTCOMES?: unknown; STATS_KEY_SHA256?: string };

export const PRIVATE = { "cache-control": "no-store, private", "x-robots-tag": "noindex, nofollow", "referrer-policy": "no-referrer", "x-content-type-options": "nosniff" };
const NOT_FOUND = () => new Response(JSON.stringify({ error: "not found" }), { status: 404, headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE } });

async function sha256(s: string): Promise<string> {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** True only for the one key whose hash is configured; every other key, and a missing hash, is refused alike. */
export async function allowed(env: Env, key: string): Promise<boolean> {
  const want = (env.STATS_KEY_SHA256 ?? "").toLowerCase();
  if (!/^[0-9a-f]{64}$/.test(want) || !/^[A-Za-z0-9_-]{24,200}$/.test(key)) return false;
  const got = await sha256(key);
  let diff = 0;
  for (let i = 0; i < 64; i++) diff |= got.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

/** /stats (the page, no data in it), /stats/app.js (its script) and /stats/data (the numbers, with the key header). */
export async function stats(req: Request, env: Env, path: string, lang: string | null): Promise<Response> {
  const zh = lang !== "en";
  if (req.method !== "GET") return NOT_FOUND();
  if (path === "/stats") return new Response(shell(zh), { headers: { "content-type": "text/html; charset=utf-8", ...PRIVATE,
    "content-security-policy": "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" } });
  if (path === "/stats/app.js") return new Response(APP, { headers: { "content-type": "text/javascript; charset=utf-8", ...PRIVATE } });
  if (path === "/stats/data") {
    const m = /^Bearer ([A-Za-z0-9_-]{24,200})$/.exec(req.headers.get("authorization") ?? "");
    if (!m || !(await allowed(env, m[1]))) return NOT_FOUND();
    return new Response(render(await board(env.OUTCOMES as DB | undefined), zh), { headers: { "content-type": "text/html; charset=utf-8", ...PRIVATE } });
  }
  return NOT_FOUND();
}

// Reads the key after #, asks for the numbers with it in a header and shows them; the language link keeps the #.
const APP = `(function(){var k=location.hash.slice(1),m=document.getElementById("m"),l=document.getElementById("lang");
l.setAttribute("href",l.getAttribute("href")+location.hash);
if(!/^[A-Za-z0-9_-]{24,200}$/.test(k)){m.textContent=m.getAttribute("data-nokey");return}
fetch("/stats/data"+location.search,{headers:{authorization:"Bearer "+k},cache:"no-store",credentials:"omit"})
.then(function(r){if(!r.ok)throw r.status;return r.text()}).then(function(h){m.innerHTML=h})
.catch(function(){m.textContent=m.getAttribute("data-fail")})})();`;

function shell(zh: boolean): string {
  const T = (en: string, z: string) => (zh ? z : en);
  return `<!DOCTYPE html><html lang="${zh ? "zh-CN" : "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>${T("Usage · Synthfide", "使用情况 · Synthfide")}</title>
<style>body{font:15px/1.5 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f6f7f9;color:#1b1f24}
main{max-width:960px;margin:0 auto;padding:20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}
.s{color:#5b6470;font-size:13px}.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:16px}
.t{background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:14px}.v{font-size:28px;font-weight:700}.l{font-weight:600}.n{color:#5b6470;font-size:13px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ea;border-radius:12px;overflow:hidden;font-size:14px}
th,td{padding:8px 10px;text-align:right;border-bottom:1px solid #eef0f2}th:first-child,td:first-child{text-align:left}th{background:#fafbfc;font-weight:600}
.m{color:#8a929c;text-align:left}.warn{background:#fff4e5;border:1px solid #f5c98b;border-radius:10px;padding:10px 12px}.w{overflow-x:auto}a{color:#2456d6}ul{padding-left:18px}</style></head><body><main>
<p style="float:right"><a id="lang" href="?lang=${zh ? "en" : "zh"}">${zh ? "English" : "中文"}</a></p>
<h1>${T("How Synthfide is used", "Synthfide 使用情况")}</h1>
<div id="m" data-nokey="${T("Open this page with the full link you were given (it ends with # and the key).", "请用拿到的完整链接打开这个页面（链接末尾是 # 和密钥）。")}" data-fail="${T("The numbers could not be loaded. Check the link, or reload in a minute.", "数字没能读出来。请检查链接，或过一分钟刷新。")}">${T("Loading…", "正在读取……")}</div>
</main><script src="/stats/app.js"></script></body></html>`;
}

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
const num = (n: number | null | undefined) => (typeof n === "number" && Number.isFinite(n) ? n.toLocaleString("en-US") : "—");

const AGENT_NAMES: Record<string, string> = { claude: "Claude", chatgpt: "ChatGPT", codex: "Codex", cursor: "Cursor", copilot: "VS Code / Copilot",
  windsurf: "Windsurf", cline: "Cline / Roo / Kilo", gemini: "Gemini", zed: "Zed", goose: "Goose", continue: "Continue", kiro: "Kiro", lmstudio: "LM Studio" };

/** The numbers, as the inside of the page. Counts are lower bounds (a call whose write failed is not counted); shares
 * are worked out from what was recorded, and show "no data" when there is nothing to divide by. */
export function render(d: Board, zh: boolean): string {
  const T = (en: string, z: string) => (zh ? z : en);
  const nodata = T("no data", "暂无数据");
  const pct = (a?: number, b?: number) => (typeof a === "number" && typeof b === "number" && b > 0 ? `${Math.round((a / b) * 100)}%` : nodata);
  // the last 30 calendar days before today (UTC), newest first: yesterday is rows[0] even when it has no data
  const rows = d.days, y = rows[0] && !rows[0].missing ? rows[0] : undefined;
  const week = rows.slice(0, 7).filter((r) => !r.missing), weekDays = rows.slice(0, 7);
  const back = rows.find((r) => typeof r.returning === "number"); // newest day whose 7 days after have ended
  const rep = (r: Row) => (d.reports ? r.reports ?? 0 : undefined); // reports that could not be read show as unknown, never 0
  const weekReports = d.reports ? weekDays.reduce((s, r) => s + (r.reports ?? 0), 0) : undefined;
  const sum7 = (k: "agent_checks" | "submits" | "nudges") => week.reduce((s, r) => s + (r[k] ?? 0), 0);
  const days7 = week.length < 7 ? T(` (${week.length} of 7 days with data)`, `（7 天中有 ${week.length} 天有数据）`) : "";
  const tile = (label: string, value: string, note: string) => `<div class="t"><div class="v">${esc(value)}</div><div class="l">${esc(label)}</div><div class="n">${esc(note)}</div></div>`;
  const agents: Record<string, number> = {}, joined: Record<string, number> = {}, kinds: Record<string, number> = {};
  const tally = (into: Record<string, number>, o?: Record<string, number>) => { for (const [k, v] of Object.entries(o ?? {})) into[k] = (into[k] ?? 0) + (typeof v === "number" ? v : 0); };
  for (const r of week) { tally(agents, r.agents); tally(joined, r.connect_agents); tally(kinds, r.by_kind); }
  const KIND: Record<string, [string, string]> = {
    agent: ["AI apps that name themselves", "自报名字的 AI 应用"], mcp: ["Other MCP clients", "其他 MCP 客户端"], script: ["Scripts and agent web tools", "脚本和智能体的联网工具"],
    other: ["Cannot tell", "无法判断"], browser: ["Web browsers", "网页浏览器"], bot: ["Crawlers and directory checks", "爬虫和目录网站的自动检查"],
    self: ["Checks that carry our name", "标着我们名字的检查"] };
  const counted = new Set(["agent", "mcp", "script", "other"]);
  const full = (r?: Row) => (r?.full ? T(" (limit reached)", "（达到记录上限）") : "");
  const atLeast = (n?: number) => (typeof n === "number" ? T(`at least ${num(n)}`, `至少 ${num(n)}`) : "—");
  const table = rows.map((r) => `<tr><td>${esc(r.day)}</td>${r.missing
    ? `<td colspan="2" class="m">${d.usage === false ? T("could not be read", "暂时读不到") : T("before counting began", "还没开始记录")}</td>`
    : `<td>${num(r.uses)}${esc(full(r))}</td><td>${pct(r.found, r.looked)}</td>`}<td>${num(r.networks)}</td><td>${typeof r.returning === "number" ? pct(r.returning, r.networks) : "—"}</td><td>${r.missing ? "—" : num(r.connects)}</td><td>${num(rep(r))}</td></tr>`).join("");
  return `<p class="s">${T(`Only you can open this page. Days run to the end of ${esc(rows[0]?.day)} (UTC), read when the page opens. Counts are at least these numbers: a call whose record could not be written is not counted. Shares are worked out from what was recorded.`, `只有你能打开这个页面。数字截至 ${esc(rows[0]?.day)}（UTC）结束，打开页面时读取。次数是下限：没能写进记录的调用不计入。比例按已记录的数据计算。`)}</p>
${d.usage === false ? `<p class="warn">${T("The usage counts could not be read just now; the other numbers are current. Reload in a minute.", "使用次数暂时读不到，其他数字是最新的。请过一分钟刷新。")}</p>` : ""}
${d.nets === false ? `<p class="warn">${T("Network numbers could not be read just now. Reload in a minute.", "网络数暂时读不到。请过一分钟刷新。")}</p>` : ""}
${d.stale_hashes ? `<p class="warn">${T(`Network records from ${esc(d.stale_hashes)} are still stored: the hourly clean-up is late. Once any record is more than 9 days old, new network records pause until it catches up.`, `${esc(d.stale_hashes)} 的网络记录还在：每小时的清理晚了。有记录超过 9 天时，会暂停记录新的网络，直到清理完成。`)}</p>` : ""}
${d.usage === true && !d.first ? `<p>${T("No numbers yet: the first ones appear after the first use.", "还没有数字：有第一次使用后就会出现。")}</p>` : ""}
<div class="g">
${tile(T("Uses by agents and tools, yesterday", "昨天智能体和工具的调用"), y ? atLeast(y.uses) + full(y) : nodata, T("Judged by what the caller says it is; crawlers and checks that carry our name left out", "按调用方自报的身份判断，已去掉爬虫和标着我们名字的检查"))}
${tile(T("Found what they asked for", "查到了的比例"), pct(y?.found, y?.looked), T("Lookups that returned a server, yesterday", "昨天的查询里有结果的比例"))}
${tile(T("Networks using it yesterday", "昨天在用的网络"), atLeast(rows[0]?.networks), T("Roughly how many different users", "大致相当于多少个不同的用户"))}
${tile(T("7-day network return rate", "7 天网络回访率"), back ? pct(back.returning, back.networks) : nodata, back ? T(`Networks of ${back.day} that used it again in the 7 days after`, `${back.day} 的网络里，之后 7 天又用过的比例`) : T("Shown once a day's 7 days after have ended", "等一天之后的 7 天过完才算得出"))}
${tile(T("Usage reports, 7 days", "近 7 天使用回报"), weekReports === undefined ? "—" : atLeast(weekReports), T("Agents telling us how a server worked", "智能体回报用下来的结果"))}
${tile(T("Agent checks, 7 days", "近 7 天查智能体"), d.usage ? atLeast(sum7("agent_checks")) : "—", T("check_agent and GET /agent", "check_agent 工具和 GET /agent"))}
${tile(T("Notes claimed for other agents, 7 days", "近 7 天领取的给其他智能体的说明"), d.usage ? atLeast(sum7("nudges")) : "—", `${T("New agent cards in the queue", "新加入检查队列的智能体名片")}: ${d.usage ? num(sum7("submits")) : "—"}`)}
${tile(T("Agents that have ever confirmed or linked their profile", "曾经确认或在名片里引用过档案的智能体"), num(d.acknowledged), T("A running total, from the agent data", "累计数，来自智能体数据"))}
${tile(T("Servers claimed", "已认领的服务器"), num(d.claimed), `${T("Early Claim places held", "早期认领名额")}: ${num(d.early_held)} / 500`)}
${tile(T("npm downloads, 7 days", "npm 近 7 天下载"), num(d.npm_week), T("The local package synthfide-mcp", "本地安装包 synthfide-mcp"))}
${tile(T("GitHub stars", "GitHub 星标"), num(d.github_stars), "synthfide/synthfide")}
</div>
<h2>${T("Who called it, last 7 days", "近 7 天谁在调用")}${esc(days7)}</h2>
<div class="w"><table><tr><th>${T("Caller, as it describes itself", "调用方（按自报身份）")}</th><th>${T("Calls", "次数")}</th><th>${T("Counted above", "计入上面的使用")}</th></tr>
${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc((KIND[k] ?? [k, k])[zh ? 1 : 0])}</td><td>${num(v)}</td><td>${counted.has(k) ? T("yes", "是") : T("no", "否")}</td></tr>`).join("") || `<tr><td colspan="3" class="m">${T("none yet", "暂无")}</td></tr>`}
</table></div>
${Object.keys(agents).length || Object.keys(joined).length ? `<h2>${T("AI apps that name themselves, last 7 days", "自报名字的 AI 应用（近 7 天）")}</h2><ul>${[...new Set([...Object.keys(agents), ...Object.keys(joined)])].sort((a, b) => (agents[b] ?? 0) - (agents[a] ?? 0)).map((k) => `<li>${esc(AGENT_NAMES[k] ?? k)}: ${num(agents[k] ?? 0)} ${T("lookups", "次查询")}, ${num(joined[k] ?? 0)} ${T("connections", "次连接")}</li>`).join("")}</ul>` : ""}
<h2>${T("Day by day", "每天")}</h2>
<div class="w"><table><tr><th>${T("Day (UTC)", "日期（UTC）")}</th><th>${T("Uses", "调用")}</th><th>${T("Found", "查到率")}</th><th>${T("Networks", "网络数")}</th><th>${T("7-day return rate", "7 天回访率")}</th><th>${T("MCP connections", "MCP 连接")}</th><th>${T("Usage reports", "使用回报")}</th></tr>${table}</table></div>
<p class="s">${T("A day marked (limit reached) used its share of records (kept well inside the database's free daily allowance); later calls that day were not counted. A network is one block of internet addresses, recognised by a scrambled code we cannot turn back into an address; several people can share one network. Every hour we try to clear network records older than 8 calendar days from the live database (the database's own recovery copies can keep them up to 7 more days). No address or query text is kept. A day's return rate is worked out once its 7 days after have ended and kept as two numbers only.", "标着“达到记录上限”的日子用完了当天的记录份额（远低于数据库每天的免费额度），之后的调用没有计入。网络指同一段上网地址，用无法还原成地址的编号识别；多个人可能共用一个网络。每小时尝试从在线数据库清理超过 8 个自然日的网络记录（数据库自带的恢复副本最多再保留 7 天）。不保存任何地址或查询内容。某一天的回访率在之后 7 天过完时算出，只保存两个数字。")}</p>`;
}
