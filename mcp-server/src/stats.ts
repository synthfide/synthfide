// Private usage page: https://mcp.synthfide.com/stats/<key>. Only someone holding the key sees it; the Worker keeps
// only the key's SHA-256 (STATS_KEY_SHA256 in wrangler.toml), so the repository never holds the key itself. The
// numbers are written once a day by mcp-score/feedback_daily.py (usage_board.py) into the feedback store as "dash".
// 私有使用看板：持有密钥的人才能打开；仓库里只有密钥的 SHA-256。数据每天由 feedback_daily.py 写入。
import type { Store } from "./feedback.js";

type Env = { FEEDBACK?: Store; STATS_KEY_SHA256?: string };
type Row = { day: string; missing?: boolean; uses?: number; by_kind?: Record<string, number>; agents?: Record<string, number>; connects?: number;
  found?: number; looked?: number; networks?: number | null; returning?: number | null; networks_partial?: boolean; returning_partial?: boolean; write_fail?: number; connect_agents?: Record<string, number> };
type Dash = { updated?: string; days?: Row[]; npm_week?: number; github_stars?: number; reports_by_day?: Record<string, number>; claimed?: number; early_held?: number };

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
  let d: Dash = {};
  try { d = JSON.parse((await env.FEEDBACK?.get("dash")) ?? "{}") as Dash; } catch { d = {}; }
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

export function render(d: Dash, zh: boolean, key: string, now = Date.now()): string {
  const T = (en: string, z: string) => (zh ? z : en);
  // rows are the last 30 calendar days, newest first: yesterday is rows[0] even when it has no data
  const rows = (d.days ?? []).filter((r) => r && typeof r.day === "string");
  const yday = new Date(now - 86400_000).toISOString().slice(0, 10);
  const stale = rows.length > 0 && rows[0].day !== yday; // the daily update did not run: no older day is shown as yesterday
  const y = !stale && rows[0] && !rows[0].missing ? rows[0] : undefined;
  const week = rows.slice(0, 7).filter((r) => !r.missing), weekDays = rows.slice(0, 7);
  const reports = d.reports_by_day; // absent when the reports could not be read: shown as unknown, never as 0
  const rep = (r: Row) => (reports ? reports[r.day] ?? 0 : undefined);
  const weekReports = reports ? weekDays.reduce((s, r) => s + (reports[r.day] ?? 0), 0) : undefined;
  const partial = (r?: Row) => (r?.networks_partial ? T(" (incomplete)", "（不完整）") : "");
  const rpartial = (r?: Row) => (r?.returning_partial ? T(" (incomplete)", "（不完整）") : "");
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
    self: ["Our own checks", "我们自己的检查"], unknown: ["Before sorting began", "开始分类之前"] };
  const counted = new Set(["agent", "mcp", "script", "other"]);
  const other = zh ? "?lang=en" : "?lang=zh";
  const table = rows.map((r) => r.missing
    ? `<tr><td>${esc(r.day)}</td><td colspan="7" class="m">${T("no data", "没有数据")}</td></tr>`
    : `<tr><td>${esc(r.day)}</td><td>${num(r.uses)}</td><td>${pct(r.found, r.looked)}</td><td>${num(r.networks)}${esc(partial(r))}</td><td>${num(r.returning)}</td><td>${pct(r.returning ?? undefined, r.networks ?? undefined)}${esc(rpartial(r))}</td><td>${num(r.connects)}</td><td>${num(rep(r))}</td></tr>`).join("");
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
<p class="s">${T("Only you can open this page. Numbers run to the end of yesterday (UTC) and update once a day.", "只有你能打开这个页面。数字截至昨天（UTC），每天更新一次。")}${d.updated ? ` ${T("Updated", "更新于")} ${esc(d.updated.slice(0, 16).replace("T", " "))} UTC` : ""}</p>
${stale ? `<p class="warn">${T(`The daily update has not run since ${esc(rows[0].day)}; the newest numbers are below, by date.`, `每日更新从 ${esc(rows[0].day)} 之后没有运行；下面按日期列出已有的数字。`)}</p>` : ""}
${rows.length ? `<div class="g">
${tile(T("Real uses yesterday", "昨天真实使用"), y ? num(y.uses) : T("no data", "没有数据"), T("Lookups by agents and people's tools; crawlers and our own checks left out", "智能体和工具发起的查询，已去掉爬虫和我们自己的检查"))}
${tile(T("Found what they asked for", "查到了的比例"), pct(y?.found, y?.looked), T("Lookups that returned a server, yesterday", "昨天的查询里有结果的比例"))}
${tile(T("Networks using it yesterday", "昨天在用的网络"), num(y?.networks) + partial(y), T("Roughly how many different users", "大致相当于多少个不同的用户"))}
${tile(T("Came back within 7 days", "7 天内回来的比例"), pct(y?.returning ?? undefined, y?.networks ?? undefined) + rpartial(y), `${num(y?.returning)} ${T("of yesterday's networks also used it in the 7 days before", "个昨天的网络，前 7 天也用过")}`)}
${tile(T("Usage reports, 7 days", "近 7 天使用回报"), num(weekReports), T("Agents telling us how a server worked", "智能体回报用下来的结果"))}
${tile(T("Servers claimed", "已认领的服务器"), num(d.claimed), `${T("Early Claim places held", "早期认领名额")}: ${num(d.early_held)} / 500`)}
${tile(T("npm downloads, 7 days", "npm 近 7 天下载"), num(d.npm_week), T("The local package synthfide-mcp", "本地安装包 synthfide-mcp"))}
${tile(T("GitHub stars", "GitHub 星标"), num(d.github_stars), "synthfide/synthfide")}
</div>` : `<p>${T("No numbers yet: the first ones appear the day after the update goes live.", "还没有数字：更新上线后的第二天开始出现。")}</p>`}
<h2>${T("Who used it, last 7 days", "近 7 天谁在用")}${esc(days7)}</h2>
<div class="w"><table><tr><th>${T("Kind of caller", "调用方")}</th><th>${T("Calls", "次数")}</th><th>${T("Counted as real use", "算作真实使用")}</th></tr>
${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc((KIND[k] ?? [k, k])[zh ? 1 : 0])}</td><td>${num(v)}</td><td>${counted.has(k) ? T("yes", "是") : T("no", "否")}</td></tr>`).join("") || `<tr><td colspan="3" class="m">${T("none yet", "暂无")}</td></tr>`}
</table></div>
${Object.keys(agents).length || Object.keys(joined).length ? `<h2>${T("AI apps we recognise, last 7 days", "认得出的 AI 应用（近 7 天）")}</h2><ul>${[...new Set([...Object.keys(agents), ...Object.keys(joined)])].sort((a, b) => (agents[b] ?? 0) - (agents[a] ?? 0)).map((k) => `<li>${esc(AGENT_NAMES[k] ?? k)}: ${num(agents[k] ?? 0)} ${T("lookups", "次查询")}, ${num(joined[k] ?? 0)} ${T("connections", "次连接")}</li>`).join("")}</ul>` : ""}
<h2>${T("Day by day", "每天")}</h2>
<div class="w"><table><tr><th>${T("Day (UTC)", "日期（UTC）")}</th><th>${T("Real uses", "真实使用")}</th><th>${T("Found", "查到率")}</th><th>${T("Networks", "网络数")}</th><th>${T("Came back", "回访")}</th><th>${T("Came back, share", "回访率")}</th><th>${T("MCP connections", "MCP 连接")}</th><th>${T("Usage reports", "使用回报")}</th></tr>${table}</table></div>
${week.some((r) => (r.write_fail ?? 0) > 0) ? `<p class="s">${T("Some counts in the last 7 days were written on a second try.", "近 7 天有部分数字是第二次才写入成功的。")}</p>` : ""}
<p class="s">${T("A network is an IPv4 /24 or IPv6 /48 block, recognised by a keyed hash that is deleted within 9 days; no address or query text is kept.", "网络指同一个 IPv4 /24 或 IPv6 /48 网段，用加密哈希识别，9 天内删除；不保存任何地址或查询内容。")}</p>
</main></body></html>`;
}
