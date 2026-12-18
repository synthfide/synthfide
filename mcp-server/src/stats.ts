// Private usage page: https://mcp.synthfide.com/stats/<key>. Only someone holding the key sees it; the Worker keeps
// only the key's SHA-256 (STATS_KEY_SHA256 in wrangler.toml), so the repository never holds the key itself. The
// numbers are read from the endpoint's database when the page opens (usage.ts).
// 私有使用看板：持有密钥的人才能打开；仓库里只有密钥的 SHA-256。数字在打开页面时从数据库读取。
import type { DB } from "./claim.js";
import { board, type Board, type Row } from "./usage.js";

type Env = { OUTCOMES?: unknown; STATS_KEY_SHA256?: string };

const NOT_FOUND = () => new Response(JSON.stringify({ error: "not found" }), { status: 404, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

async function sha256(s: string): Promise<string> {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** True only for the one key whose hash is configured; every other key, and a missing hash, is refused alike. */
export async function allowed(env: Env, key: string): Promise<boolean> {
  const want = (env.STATS_KEY_SHA256 ?? "").toLowerCase();
  if (!/^[0-9a-f]{64}$/.test(want) || key.length < 24 || key.length > 200) return false;
  const got = await sha256(key);
  let diff = 0;
  for (let i = 0; i < 64; i++) diff |= got.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

export async function dashboard(env: Env, key: string, lang: string | null): Promise<Response> {
  key = key.replace(/\/+$/, "");
  if (!/^[A-Za-z0-9_-]+$/.test(key) || !(await allowed(env, key))) return NOT_FOUND();
  const d = await board(env.OUTCOMES as DB | undefined);
  const zh = lang !== "en";
  return new Response(render(d, zh, key), { headers: {
    "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-robots-tag": "noindex, nofollow",
    "referrer-policy": "no-referrer", "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'",
  } });
}

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
const num = (n: number | null | undefined) => (typeof n === "number" && Number.isFinite(n) ? n.toLocaleString("en-US") : "—");
const pct = (a?: number, b?: number) => (typeof a === "number" && typeof b === "number" && b > 0 ? `${Math.round((a / b) * 100)}%` : "—");
const sum = (rows: Row[], f: (r: Row) => number | null | undefined) => rows.reduce((s, r) => s + (f(r) ?? 0), 0);

const AGENT_NAMES: Record<string, string> = { claude: "Claude", chatgpt: "ChatGPT", codex: "Codex", cursor: "Cursor", copilot: "VS Code / Copilot",
  windsurf: "Windsurf", cline: "Cline / Roo / Kilo", gemini: "Gemini", zed: "Zed", goose: "Goose", continue: "Continue", kiro: "Kiro", lmstudio: "LM Studio" };

export function render(d: Board, zh: boolean, key: string): string {
  const T = (en: string, z: string) => (zh ? z : en);
  // the last 30 calendar days before today (UTC), newest first: yesterday is rows[0] even when it has no data
  const rows = d.days, y = rows[0] && !rows[0].missing ? rows[0] : undefined;
  const week = rows.slice(0, 7).filter((r) => !r.missing), weekDays = rows.slice(0, 7);
  const rep = (r: Row) => (d.reports ? r.reports ?? 0 : undefined); // reports that could not be read show as unknown, never 0
  const weekReports = d.reports ? weekDays.reduce((s, r) => s + (r.reports ?? 0), 0) : undefined;
  const partial = (r?: Row) => (r?.partial ? T(" (incomplete)", "（不完整）") : "");
  const rpartial = partial;
  const days7 = week.length < 7 ? T(` (${week.length} of 7 days with data)`, `（7 天中有 ${week.length} 天有数据）`) : "";
  const tile = (label: string, value: string, note: string) => `<div class="t"><div class="v">${esc(value)}</div><div class="l">${esc(label)}</div><div class="n">${esc(note)}</div></div>`;
  const agents: Record<string, number> = {}, joined: Record<string, number> = {};
  for (const r of week) for (const [k, v] of Object.entries(r.agents ?? {})) agents[k] = (agents[k] ?? 0) + (typeof v === "number" ? v : 0);
  for (const r of week) for (const [k, v] of Object.entries(r.connect_agents ?? {})) joined[k] = (joined[k] ?? 0) + (typeof v === "number" ? v : 0);
  const kinds: Record<string, number> = {};
  for (const r of week) for (const [k, v] of Object.entries(r.by_kind ?? {})) kinds[k] = (kinds[k] ?? 0) + (typeof v === "number" ? v : 0);
  const KIND: Record<string, [string, string]> = {
    agent: ["Known AI apps", "认得出的 AI 应用"], mcp: ["Other MCP clients", "其他 MCP 客户端"], script: ["Scripts and agent web tools", "脚本和智能体的联网工具"],
    other: ["Unlabelled", "没有标识"], browser: ["Web browsers", "网页浏览器"], bot: ["Crawlers and directory checks", "爬虫和目录网站的自动检查"],
    self: ["Our own checks", "我们自己的检查"] };
  const counted = new Set(["agent", "mcp", "script", "other"]);
  const other = zh ? "?lang=en" : "?lang=zh";
  const full = (r?: Row) => (r?.full ? T(" (limit reached)", "（达到记录上限）") : "");
  const table = rows.map((r) => r.missing
    ? `<tr><td>${esc(r.day)}</td><td colspan="2" class="m">${d.usage === false ? T("could not be read", "暂时读不到") : T("before counting began", "还没开始记录")}</td><td>${num(r.networks)}${esc(partial(r))}</td><td>${num(r.returning)}${esc(rpartial(r))}</td><td>${pct(r.returning ?? undefined, r.networks ?? undefined)}${esc(rpartial(r))}</td><td>—</td><td>${num(rep(r))}</td></tr>`
    : `<tr><td>${esc(r.day)}</td><td>${num(r.uses)}${esc(full(r))}</td><td>${pct(r.found, r.looked)}</td><td>${num(r.networks)}${esc(partial(r))}</td><td>${num(r.returning)}${esc(rpartial(r))}</td><td>${pct(r.returning ?? undefined, r.networks ?? undefined)}${esc(rpartial(r))}</td><td>${num(r.connects)}</td><td>${num(rep(r))}</td></tr>`).join("");
  return `<!DOCTYPE html><html lang="${zh ? "zh-CN" : "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>${T("Usage · Synthfide", "使用情况 · Synthfide")}</title>
<style>body{font:15px/1.5 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f6f7f9;color:#1b1f24}
main{max-width:960px;margin:0 auto;padding:20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}
.s{color:#5b6470;font-size:13px}.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:16px}
.t{background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:14px}.v{font-size:28px;font-weight:700}.l{font-weight:600}.n{color:#5b6470;font-size:13px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ea;border-radius:12px;overflow:hidden;font-size:14px}
th,td{padding:8px 10px;text-align:right;border-bottom:1px solid #eef0f2}th:first-child,td:first-child{text-align:left}th{background:#fafbfc;font-weight:600}
.m{color:#8a929c;text-align:left}.warn{background:#fff4e5;border:1px solid #f5c98b;border-radius:10px;padding:10px 12px}.w{overflow-x:auto}a{color:#2456d6}ul{padding-left:18px}</style></head><body><main>
<p style="float:right"><a href="/stats/${esc(key)}${other}">${zh ? "English" : "中文"}</a></p>
<h1>${T("How Synthfide is used", "Synthfide 使用情况")}</h1>
<p class="s">${T(`Only you can open this page. Numbers run from ${esc(weekDays[weekDays.length - 1]?.day)} to the end of ${esc(rows[0]?.day)} (UTC), read when the page opens.`, `只有你能打开这个页面。数字是 ${esc(weekDays[weekDays.length - 1]?.day)} 到 ${esc(rows[0]?.day)}（UTC）的，打开页面时读取。`)}</p>
${d.usage === false ? `<p class="warn">${T("The usage counts could not be read just now; everything else on this page is current. Reload in a minute.", "使用次数暂时读不到，页面上其他数字是最新的。请过一分钟刷新。")}</p>` : ""}
${d.stale_hashes ? `<p class="warn">${T(`Network hashes from ${esc(d.stale_hashes)} are still stored: the hourly clean-up has not finished on time.`, `${esc(d.stale_hashes)} 的网络哈希还没删除：每小时的清理没有按时完成。`)}</p>` : ""}
${d.usage === true && !d.first ? `<p>${T("No numbers yet: the first ones appear after the first real use.", "还没有数字：有第一次真实使用后就会出现。")}</p>` : ""}
<div class="g">
${tile(T("Real uses yesterday", "昨天真实使用"), y ? num(y.uses) + full(y) : T("no data", "没有数据"), T("Lookups by agents and people's tools; crawlers and our own checks left out", "智能体和工具发起的查询，已去掉爬虫和我们自己的检查"))}
${tile(T("Found what they asked for", "查到了的比例"), pct(y?.found, y?.looked), T("Lookups that returned a server, yesterday", "昨天的查询里有结果的比例"))}
${tile(T("Networks using it yesterday", "昨天在用的网络"), num(rows[0]?.networks) + partial(rows[0]), T("Roughly how many different users", "大致相当于多少个不同的用户"))}
${tile(T("Came back within 7 days", "7 天内回来的比例"), pct(rows[0]?.returning ?? undefined, rows[0]?.networks ?? undefined) + rpartial(rows[0]), `${num(rows[0]?.returning)} ${T("of yesterday's networks also used it in the 7 days before", "个昨天的网络，前 7 天也用过")}`)}
${tile(T("Usage reports, 7 days", "近 7 天使用回报"), num(weekReports), T("Agents telling us how a server worked", "智能体回报用下来的结果"))}
${tile(T("Servers claimed", "已认领的服务器"), num(d.claimed), `${T("Early Claim places held", "早期认领名额")}: ${num(d.early_held)} / 500`)}
${tile(T("npm downloads, 7 days", "npm 近 7 天下载"), num(d.npm_week), T("The local package synthfide-mcp", "本地安装包 synthfide-mcp"))}
${tile(T("GitHub stars", "GitHub 星标"), num(d.github_stars), "synthfide/synthfide")}
</div>
<h2>${T("Who used it, last 7 days", "近 7 天谁在用")}${esc(days7)}</h2>
<div class="w"><table><tr><th>${T("Kind of caller", "调用方")}</th><th>${T("Calls", "次数")}</th><th>${T("Counted as real use", "算作真实使用")}</th></tr>
${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc((KIND[k] ?? [k, k])[zh ? 1 : 0])}</td><td>${num(v)}</td><td>${counted.has(k) ? T("yes", "是") : T("no", "否")}</td></tr>`).join("") || `<tr><td colspan="3" class="m">${T("none yet", "暂无")}</td></tr>`}
</table></div>
${Object.keys(agents).length || Object.keys(joined).length ? `<h2>${T("AI apps we recognise, last 7 days", "认得出的 AI 应用（近 7 天）")}</h2><ul>${[...new Set([...Object.keys(agents), ...Object.keys(joined)])].sort((a, b) => (agents[b] ?? 0) - (agents[a] ?? 0)).map((k) => `<li>${esc(AGENT_NAMES[k] ?? k)}: ${num(agents[k] ?? 0)} ${T("lookups", "次查询")}, ${num(joined[k] ?? 0)} ${T("connections", "次连接")}</li>`).join("")}</ul>` : ""}
<h2>${T("Day by day", "每天")}</h2>
<div class="w"><table><tr><th>${T("Day (UTC)", "日期（UTC）")}</th><th>${T("Real uses", "真实使用")}</th><th>${T("Found", "查到率")}</th><th>${T("Networks", "网络数")}</th><th>${T("Came back", "回访")}</th><th>${T("Came back, share", "回访率")}</th><th>${T("MCP connections", "MCP 连接")}</th><th>${T("Usage reports", "使用回报")}</th></tr>${table}</table></div>
<p class="s">${T("A day marked (limit reached) wrote as many usage rows as it may (kept well inside the database's free daily allowance), so later calls that day were not counted. A network is an IPv4 /24 or IPv6 /48 block, recognised by a keyed hash that is deleted from the database within 9 days (the database's automatic recovery copies keep it at most 7 days longer); no address or query text is kept. Networks and returns are worked out within an hour after a day ends; a day marked incomplete may be short.", "标着“达到记录上限”的日子，使用记录已写满当天的份额（远低于数据库每天的免费额度），之后的调用没有计入。网络指同一个 IPv4 /24 或 IPv6 /48 网段，用加密哈希识别，9 天内从数据库删除（数据库自动保留的恢复副本最多再留 7 天）；不保存任何地址或查询内容。网络数和回访在一天结束后的一小时内算出；标着“不完整”的日子数字可能偏少。")}</p>
</main></body></html>`;
}
