// Private usage page: https://mcp.synthfide.com/stats. Only the site owner's GitHub account (STATS_OWNER_ID in
// wrangler.toml, the numeric id, so a renamed or re-registered login changes nothing) can sign in and see it. The owner
// can make one read-only token for an agent: it reads the numbers as JSON at GET /stats/data and nothing else, and the
// owner can replace or revoke it on the page at any time. Only its SHA-256 is stored.
// 私有使用看板：只有网站主人的 GitHub 账号（按数字 id）登录后能看；主人可生成一个只读令牌给智能体，只能 GET /stats/data
// 读数字，随时可在页面上换掉或撤销。数据库里只存令牌的 SHA-256。
import { gh, sign, unsign, type DB, type Deps } from "./claim.js";
import { clearLogin, cookieOf, deps, githubLogin, onSignIn, rand, type ClaimEnv } from "./claimhttp.js";
import { board, channels, HEAVY, DAYS, decisions, experience, TARGETS, type Board, type Channels, type Decisions, type Week, type Experience, type FailNote, type Row } from "./usage.js";

type Env = ClaimEnv & { STATS_OWNER_ID?: string; FEEDBACK?: FailNote };

export const PRIVATE = { "cache-control": "no-store, private", "x-robots-tag": "noindex, nofollow", "referrer-policy": "same-origin", "x-content-type-options": "nosniff" };
const CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";
const NOT_FOUND = () => new Response(JSON.stringify({ error: "not found" }), { status: 404, headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE } });
const html = (body: string, status = 200, extra: [string, string][] = []) => {
  const h = new Headers({ "content-type": "text/html; charset=utf-8", ...PRIVATE, "content-security-policy": CSP });
  for (const [k, v] of extra) h.append(k, v);
  return new Response(body, { status, headers: h });
};
const go = (to: string, extra: [string, string][] = []) => {
  const h = new Headers({ location: to, ...PRIVATE });
  for (const [k, v] of extra) h.append(k, v);
  return new Response(null, { status: 303, headers: h });
};

export const COOKIE = "sf_stats", SESSION_S = 7 * 86400, TOKEN = /^sfro_[A-Za-z0-9_-]{43}$/;
const sessionCookie = (v: string, age: number) => `${COOKIE}=${v}; Path=/stats; Max-Age=${age}; HttpOnly; Secure; SameSite=Lax`;

/** The owner's GitHub id, or null: with none configured nobody can sign in. */
export const ownerId = (env: Env): number | null => (/^[1-9]\d{0,11}$/.test(env.STATS_OWNER_ID ?? "") ? Number(env.STATS_OWNER_ID) : null);

/** Signed in as the owner in this browser: a signed cookie that names the owner's id and has not expired. */
export async function isOwner(env: Env, d: Deps | null, req: Request, now = Date.now()): Promise<boolean> {
  const id = ownerId(env);
  if (!id || !d) return false;
  const b = await unsign(d.secret, "stats-session", cookieOf(req, COOKIE), now);
  return !!b && b.u === id;
}

async function sha256(s: string): Promise<string> {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}
type Token = { created: string; used: string | null };
export const USED_EVERY_MS = 10 * 60_000, BOARD_KEEP_MS = 60_000;
/** The read-only token: the one stored hash, made by the owner configured now (a token outlives no change of owner).
 * When it was last read is written at most every 10 minutes, so reads cost the shared database almost no writes. */
export async function readerOk(env: Env, db: DB | undefined, header: string | null, now = Date.now()): Promise<boolean> {
  const m = /^Bearer (\S+)$/.exec(header ?? ""), owner = ownerId(env);
  if (!db || !owner || !m || !TOKEN.test(m[1])) return false;
  const hash = await sha256(m[1]);
  const t = await db.prepare("SELECT used FROM stats_token WHERE id = 1 AND hash = ?1 AND owner = ?2").bind(hash, owner).first<{ used: string | null }>();
  if (!t) return false;
  const since = new Date(now - USED_EVERY_MS).toISOString(); // in the statement itself, so reads at the same moment write once
  if (!t.used || t.used < since)
    await db.prepare("UPDATE stats_token SET used = ?1 WHERE id = 1 AND hash = ?2 AND owner = ?3 AND (used IS NULL OR used < ?4)")
      .bind(new Date(now).toISOString(), hash, owner, since).run().catch(() => undefined);
  return true;
}
/** The numbers for token reads, kept a minute in this Worker instance for each database: repeated reads do not repeat
 * the queries, and a read never gets another database's numbers. */
let kept = new WeakMap<DB, { at: number; b: Board }>();
export async function boardForReader(db: DB, now = Date.now(), make: (db: DB, now: number) => Promise<Board> = board): Promise<Board> {
  const k = kept.get(db);
  if (k && now - k.at <= BOARD_KEEP_MS && now >= k.at) return k.b;
  const b = await make(db, now);
  kept.set(db, { at: now, b });
  return b;
}
export const forgetKept = () => { kept = new WeakMap(); };

// GitHub sign-in ends here (the callback is shared with claims and reviews, claimhttp.ts). Only the owner's id gets a session.
onSignIn("stats", async (d, st, nonce, token, fail, env) => {
  const zh = st.z === 1, clear: [string, string] = ["set-cookie", clearLogin(nonce)];
  if (!token) return html(shell(zh, notice(zh, fail === "cancelled" ? "cancelled" : "busy")), 200, [clear]);
  const me = await gh(d, "/user", token);
  if (me.status !== 200 || !Number.isInteger(me.body?.id)) return html(shell(zh, notice(zh, "busy")), 200, [clear]);
  const id = ownerId(env as Env);
  if (!id || me.body.id !== id) return html(shell(zh, notice(zh, "other")), 403, [clear]);
  const s = await sign(d.secret, "stats-session", { u: id, exp: Math.floor(Date.now() / 1000) + SESSION_S });
  return go(`/stats${zh ? "" : "?lang=en"}`, [clear, ["set-cookie", sessionCookie(s, SESSION_S)]]);
});

/** /stats (sign-in, or the numbers for the owner), /stats/login, /stats/token, /stats/token/revoke, /stats/signout
 * (the owner's forms, from this page only), /stats/app.js (the copy button) and /stats/data (JSON, read-only token). */
export async function stats(req: Request, env: Env, path: string, url: URL): Promise<Response> {
  const zh = url.searchParams.get("lang") !== "en", q = zh ? "" : "?lang=en", db = env.OUTCOMES as DB | undefined;
  if (path === "/stats/data") {
    if (req.method !== "GET" || !db || !(await readerOk(env, db, req.headers.get("authorization")))) return NOT_FOUND();
    const b = await boardForReader(db);
    return new Response(JSON.stringify({ read_only: true, ...b, channels: await channels(db, b.today, env.FEEDBACK) ?? null }), { headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE } });
  }
  if (path === "/stats/app.js" && req.method === "GET") return new Response(APP, { headers: { "content-type": "text/javascript; charset=utf-8", ...PRIVATE } });
  const d = deps(env);
  if (path === "/stats/login" && req.method === "GET") {
    if (!d?.github || !ownerId(env)) return html(shell(zh, notice(zh, "busy")), 503);
    return githubLogin(d, url.origin, { p: "stats", z: zh ? 1 : 0 });
  }
  const owner = await isOwner(env, d, req);
  if (path === "/stats" && req.method === "GET") {
    if (!owner) return html(shell(zh, signIn(zh)));
    const data = await board(db);
    const [trial, choices, chans] = await Promise.all([experience(db, data.today), decisions(db, data.today), channels(db, data.today, env.FEEDBACK)]);
    return html(shell(zh, render(data, zh, trial, choices, chans) + await reader(zh, db, q, ownerId(env)!), true));
  }
  // the owner's forms: a POST from this site's own page with the owner's session; anything else is not found
  if (req.method !== "POST" || !owner || req.headers.get("origin") !== url.origin || !db) return NOT_FOUND();
  if (path === "/stats/signout") return go(`/stats${q}`, [["set-cookie", sessionCookie("", 0)]]);
  if (path === "/stats/token/revoke") { await db.prepare("DELETE FROM stats_token WHERE id = 1").bind().run(); return go(`/stats${q}#reader`); }
  if (path === "/stats/token") {
    const t = "sfro_" + rand(32);
    await db.prepare("INSERT INTO stats_token (id, hash, owner, created, used) VALUES (1, ?1, ?3, ?2, NULL) ON CONFLICT(id) DO UPDATE SET hash = ?1, owner = ?3, created = ?2, used = NULL")
      .bind(await sha256(t), new Date().toISOString(), ownerId(env)).run();
    return html(shell(zh, made(zh, t, url.origin, q), true));
  }
  return NOT_FOUND();
}

// The copy buttons: copies the text of the element named by data-copy and says so on the button.
const APP = `document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("[data-copy]");if(!b)return;
var t=document.getElementById(b.getAttribute("data-copy")).textContent;navigator.clipboard.writeText(t).then(function(){b.textContent=b.getAttribute("data-done")})});`;

const NOTICE = {
  cancelled: ["Sign-in was cancelled.", "已取消登录。"],
  busy: ["Sign-in is not available right now. Please try again in a minute.", "登录暂时不可用，请过一分钟再试。"],
  other: ["This GitHub account cannot open this page. Only the site owner can.", "这个 GitHub 账号不能打开这个页面，只有网站主人可以。"],
} as const;
function notice(zh: boolean, k: keyof typeof NOTICE): string {
  return `<p class="warn">${esc(NOTICE[k][zh ? 1 : 0])}</p>${signIn(zh)}`;
}
function signIn(zh: boolean): string {
  const T = (en: string, z: string) => (zh ? z : en);
  return `<p>${T("Only the site owner can see this page. Sign in with GitHub to open it.", "这个页面只有网站主人能看。用 GitHub 登录后打开。")}</p>
<p><a class="b" href="/stats/login${zh ? "" : "?lang=en"}">${T("Sign in with GitHub", "用 GitHub 登录")}</a></p>`;
}
const when = (iso: string | null | undefined, zh: boolean) => (iso ? `${iso.slice(0, 16).replace("T", " ")} UTC` : zh ? "还没有" : "not yet");
/** The owner's controls for the read-only token: make one, replace it, revoke it. */
async function reader(zh: boolean, db: DB | undefined, q: string, owner: number): Promise<string> {
  const T = (en: string, z: string) => (zh ? z : en);
  // "unknown" when the token could not be read: the page then says so and still offers to revoke, never "no token"
  const t: Token | null | "unknown" = db ? await db.prepare("SELECT created, used FROM stats_token WHERE id = 1 AND owner = ?1").bind(owner).first<Token>().catch(() => "unknown" as const) : "unknown";
  const btn = (to: string, label: string) => `<form method="post" action="${to}${q}"><button>${esc(label)}</button></form>`;
  return `<h2 id="reader">${T("Let Claude read it (read-only)", "让 Claude 只读查看")}</h2>
<p>${T("Make a read-only token and give it to Claude: it can read these numbers and change nothing. You can revoke it at any time.", "生成一个只读令牌发给 Claude：它能读这些数字，改不了任何东西。随时可以撤销。")}</p>
${t === "unknown" ? `<p class="warn">${T("Whether a token is active could not be read just now. Reload in a minute; you can revoke any token below.", "暂时读不到是否有令牌在用。请过一分钟刷新；下面可以直接撤销任何令牌。")}</p>
<div class="row">${btn("/stats/token/revoke", T("Revoke", "撤销"))}</div>`
    : t ? `<p>${T("A token is active.", "有一个令牌在用。")} ${T("Made", "生成于")} ${esc(when(t.created, zh))}${T(", last read", "，最近一次读取")} ${esc(when(t.used, zh))}.</p>
<div class="row">${btn("/stats/token", T("Replace with a new token", "换一个新令牌"))}${btn("/stats/token/revoke", T("Revoke", "撤销"))}</div>`
    : `<div class="row">${btn("/stats/token", T("Make a read-only token", "生成只读令牌"))}</div>`}
<div class="row" style="margin-top:28px">${btn("/stats/signout", T("Sign out", "退出登录"))}</div>`;
}
/** A new token, shown this once, inside a message ready to paste to Claude. */
function made(zh: boolean, t: string, origin: string, q: string): string {
  const T = (en: string, z: string) => (zh ? z : en);
  const msg = T(`Please read my Synthfide usage dashboard (read-only): send GET ${origin}/stats/data with the header "Authorization: Bearer ${t}". It answers JSON. This token can only read, and I can revoke it at any time; do not share it.`,
    `请只读查看我的 Synthfide 使用看板：向 ${origin}/stats/data 发 GET 请求，带请求头 "Authorization: Bearer ${t}"，返回的是 JSON。这个令牌只能读，我随时可以撤销，请不要外传。`);
  return `<h2>${T("Your new read-only token", "新的只读令牌")}</h2>
<p>${T("Copy this message and send it to Claude. The token is shown only this once; any earlier token no longer works.", "复制下面这段话发给 Claude。令牌只显示这一次；之前的令牌已经失效。")}</p>
<pre id="msg" class="t">${esc(msg)}</pre>
<p><button data-copy="msg" data-done="${T("Copied", "已复制")}">${T("Copy message for Claude", "复制给 Claude 的话")}</button></p>
<p><a href="/stats${q}">${T("Back to the numbers", "回到看板")}</a></p>`;
}

function shell(zh: boolean, inner: string, signedIn = false): string {
  const T = (en: string, z: string) => (zh ? z : en);
  return `<!DOCTYPE html><html lang="${zh ? "zh-CN" : "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>${T("Usage · Synthfide", "使用情况 · Synthfide")}</title>
<style>body{font:15px/1.5 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f6f7f9;color:#1b1f24}
main{max-width:960px;margin:0 auto;padding:20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}
.s{color:#5b6470;font-size:13px}.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:16px}
.t{background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:14px}.v{font-size:28px;font-weight:700}.l{font-weight:600}.n{color:#5b6470;font-size:13px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ea;border-radius:12px;overflow:hidden;font-size:14px}
th,td{padding:8px 10px;text-align:right;border-bottom:1px solid #eef0f2}th:first-child,td:first-child{text-align:left}th{background:#fafbfc;font-weight:600}
.m{color:#8a929c;text-align:left}.warn{background:#fff4e5;border:1px solid #f5c98b;border-radius:10px;padding:10px 12px}.w{overflow-x:auto}a{color:#2456d6}ul{padding-left:18px}
pre.t{white-space:pre-wrap;word-break:break-all;font-size:14px}.row{display:flex;gap:10px;flex-wrap:wrap}
button,a.b{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #c9ced6;background:#fff;color:#1b1f24;cursor:pointer;text-decoration:none;display:inline-block}a.b{background:#1b1f24;color:#fff;border-color:#1b1f24}</style></head><body><main>
<p style="float:right"><a href="/stats${zh ? "?lang=en" : ""}">${zh ? "English" : "中文"}</a></p>
<h1>${T("How Synthfide is used", "Synthfide 使用情况")}</h1>
${inner}
</main>${signedIn ? `<script src="/stats/app.js"></script>` : ""}</body></html>`;
}

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
const num = (n: number | null | undefined) => (typeof n === "number" && Number.isFinite(n) ? n.toLocaleString("en-US") : "—");

const AGENT_NAMES: Record<string, string> = { claude: "Claude", chatgpt: "ChatGPT", codex: "Codex", cursor: "Cursor", copilot: "VS Code / Copilot",
  windsurf: "Windsurf", cline: "Cline / Roo / Kilo", gemini: "Gemini", zed: "Zed", goose: "Goose", continue: "Continue", kiro: "Kiro", lmstudio: "LM Studio" };

/** The numbers, as the inside of the page. Counts are lower bounds (a call whose write failed is not counted); shares
 * are worked out from what was recorded, and show "no data" when there is nothing to divide by. */
const VIA: Record<string, [string, string]> = { direct: ["Opened the site directly", "直接打开网站"], badge: ["From a README badge", "从 README 徽章进来"],
  share: ["From a shared link", "从分享的链接进来"], none: ["Set up another way (no source in the address)", "用别的方式接入（地址里没有来源）"], unknown: ["Unknown", "无法判断"] };
const WAY: Record<string, [string, string]> = { package: ["copied the files", "复制了文件"], prompt: ["sent the text to their agent", "把那段话发给了智能体"], none: ["—", "—"], unknown: ["unknown", "无法判断"] };
/** Networks that checked, per week: the total over channels (main number) and each channel. Observed values only; a
 * week with a known gap shows no number. */
export function channelSection(c: Channels | undefined, T: (en: string, zh: string) => string): string {
  const head = `<h2>${T("Networks checking each week, and where their setup came from", "每周在查的网络，以及接入从哪里来")}</h2>`;
  if (!c) return head + `<p class="warn">${T("Channel numbers could not be read just now. Reload in a minute.", "渠道数字暂时读不到，请过一分钟刷新。")}</p>`;
  const zh = T("en", "zh") === "zh", name = (m: Record<string, [string, string]>, k: string) => (m[k] ?? [k, k])[zh ? 1 : 0];
  const unknown = T("unknown", "未知");
  const shown = (w: Week, n: number | undefined) => (w.state === "gap" ? unknown : num(n ?? 0));
  const total = (w: Week) => w.rows.find((r) => r.via === "*" && r.ai === 1);
  const label = (w: Week) => `${esc(w.week)}${w.live ? T(" (so far)", "（本周至今）") : ""}${w.state === "gap" ? T(" · known gap", " · 发现缺失") : w.state === "unknown" ? T(" · gaps not readable", " · 缺失情况读不到") : T(" · no known gap", " · 未发现缺失")}`;
  const main = c.weeks.map((w, i) => {
    const prev = c.weeks[i + 1], a = total(w)?.networks ?? 0, b = prev ? total(prev)?.networks ?? 0 : undefined;
    const change = w.live || !prev || w.state === "gap" || prev.state === "gap" || b === undefined ? "—" : b === 0 ? (a > 0 ? T("new", "新出现") : "0") : `${a >= b ? "+" : ""}${Math.round(((a - b) / b) * 100)}%`;
    return `<tr><td>${label(w)}</td><td>${shown(w, a)}</td><td>${esc(change)}</td><td>${w.state === "gap" ? unknown : num(total(w)?.heavy ?? 0)}</td></tr>`;
  }).join("");
  const rows = c.weeks.flatMap((w) => w.rows.filter((r) => r.via !== "*").map((r) => `<tr><td>${label(w)}</td><td>${esc(name(VIA, r.via))}</td><td>${esc(name(WAY, r.m))}</td><td>${r.ai ? T("AI app", "AI 应用") : T("script or unknown", "脚本或无法判断")}</td><td>${shown(w, r.networks)}</td></tr>`)).join("");
  return head + `<p class="s">${T("Observed values, for check_mcp and check_agent. The source and the app are what the caller says, so these numbers point the way but prove nothing; look at real repositories before putting more into a channel. A week with a known gap lost some records and shows no number. No week is known to be complete, and a zero does not mean nobody uses a channel. A network with more than " + HEAVY + " checks in a week is counted apart.", "观测值，统计 check_mcp 和 check_agent。来源和应用都是调用方自报的，这些数字只作参考，不能证明什么；加大投入前请先看几个真实的仓库。发现缺失的周有记录丢失，不显示数字。没有哪一周能确认完整，看到零也不代表没人用这个渠道。一周内查询超过 " + HEAVY + " 次的网络单独计数。")}</p>
${c.stale ? `<p class="warn">${T(`Channel records from the week of ${esc(c.stale)} are still stored: the hourly clean-up is late. New channel records pause until it catches up.`, `${esc(c.stale)} 那一周的渠道记录还在：每小时的清理晚了。清理完成前暂停记录新的渠道数据。`)}</p>` : ""}
<div class="w"><table><tr><th>${T("Week (Monday, UTC)", "周（周一，UTC）")}</th><th>${T("AI app networks", "AI 应用网络数")}</th><th>${T("Change on the week before", "比上一周")}</th><th>${T("Counted apart (very frequent)", "单独计数（异常频繁）")}</th></tr>${main}</table></div>
<div class="w"><table><tr><th>${T("Week (Monday, UTC)", "周（周一，UTC）")}</th><th>${T("Came from", "来源")}</th><th>${T("How", "接入方式")}</th><th>${T("Client", "客户端")}</th><th>${T("Networks", "网络数")}</th></tr>${rows || `<tr><td colspan="5" class="m">${T("none observed yet", "还没有观测到")}</td></tr>`}</table></div>`;
}

export function render(d: Board, zh: boolean, trial?: Experience, choices?: Decisions, chans?: Channels): string {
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
  const status = (met: boolean) => met ? T("Target met", "已达标") : T("Below target", "未达标");
  const goal = (n: number, target: number) => `≥ ${target} · ${status(n >= target)}`;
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
<h2>${T(`Experience trial, last ${DAYS} days`, `经验试验（近 ${DAYS} 天）`)}</h2>
${trial ? `<p>${T("Overall", "整体")} · ${status(trial.reached)} · ${T("Only reports from identifiable external networks count. A network counts once across tools and apps.", "只统计能区分来源的外部回报。同一网络换工具或客户端仍算一个来源。")}</p>
<div class="g">
${tile(T("Distinct external networks", "外部可区分来源数"), num(trial.sources), goal(trial.sources, TARGETS.sources))}
${tile(T("Valid reports", "有效回报数"), num(trial.reports), goal(trial.reports, TARGETS.reports))}
${tile(T("Reports with experience", "带经验字段的回报数"), num(trial.with_experience), T("Named a replaced server or a server used alongside", "填写了被替代或一起使用的服务器"))}
${tile(T("Reproduced replacements", "被其他来源复现的经验条数"), num(trial.reproduced), goal(trial.reproduced, TARGETS.reproduced))}
</div><p>${T("Each switch counts once when at least two networks report that the same replacement worked.", "至少两个网络回报从同一个工具换到同一个新工具后可用，这种替换算一条。")}</p>` :
  `<p class="warn">${T("Trial counts are unavailable. Reload in a minute.", "试验数字暂时读不到，请过一分钟刷新。")}</p>`}
<h2>${T(`Decisions after checking, last ${DAYS} days`, `查后决定（近 ${DAYS} 天）`)}</h2>
${choices ? `<p>${T("Each external network counts once per choice across apps. The share counts networks that stopped or switched once, even if they did both, out of all networks that reported a decision.", "每个外部网络在每项决定中只算一次，换客户端也一样。比例按回报过决定的网络计算，既放弃过又换用过的网络只算一次。")}</p>
<div class="g">
${tile(T("Abandoned or switched after checking", "查后放弃或换用的比例"), pct(choices.abandoned_or_switched, choices.sources), `${num(choices.abandoned_or_switched)} / ${num(choices.sources)} ${T("networks", "个网络")}`)}
${tile(T("Installed or used", "继续安装或使用"), num(choices.installed), T("Networks", "网络数"))}
${tile(T("Abandoned", "放弃"), num(choices.abandoned), T("Networks", "网络数"))}
${tile(T("Switched", "换用别的"), num(choices.switched), T("Networks", "网络数"))}
${tile(T("Still checking", "再查查"), num(choices.checking), T("Networks", "网络数"))}
</div>` : `<p class="warn">${T("Decision counts are unavailable. Reload in a minute.", "暂时读不到决定数量，请过一分钟刷新。")}</p>`}
${channelSection(chans, T)}
<h2>${T("Who called it, last 7 days", "近 7 天谁在调用")}${esc(days7)}</h2>
<div class="w"><table><tr><th>${T("Caller, as it describes itself", "调用方（按自报身份）")}</th><th>${T("Calls", "次数")}</th><th>${T("Counted above", "计入上面的使用")}</th></tr>
${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<tr><td>${esc((KIND[k] ?? [k, k])[zh ? 1 : 0])}</td><td>${num(v)}</td><td>${counted.has(k) ? T("yes", "是") : T("no", "否")}</td></tr>`).join("") || `<tr><td colspan="3" class="m">${T("none yet", "暂无")}</td></tr>`}
</table></div>
${Object.keys(agents).length || Object.keys(joined).length ? `<h2>${T("AI apps that name themselves, last 7 days", "自报名字的 AI 应用（近 7 天）")}</h2><ul>${[...new Set([...Object.keys(agents), ...Object.keys(joined)])].sort((a, b) => (agents[b] ?? 0) - (agents[a] ?? 0)).map((k) => `<li>${esc(AGENT_NAMES[k] ?? k)}: ${num(agents[k] ?? 0)} ${T("lookups", "次查询")}, ${num(joined[k] ?? 0)} ${T("connections", "次连接")}</li>`).join("")}</ul>` : ""}
<h2>${T("Day by day", "每天")}</h2>
<div class="w"><table><tr><th>${T("Day (UTC)", "日期（UTC）")}</th><th>${T("Uses", "调用")}</th><th>${T("Found", "查到率")}</th><th>${T("Networks", "网络数")}</th><th>${T("7-day return rate", "7 天回访率")}</th><th>${T("MCP connections", "MCP 连接")}</th><th>${T("Usage reports", "使用回报")}</th></tr>${table}</table></div>
<p class="s">${T("A day marked (limit reached) used its share of records (kept well inside the database's free daily allowance); later calls that day were not counted. A network is one block of internet addresses, recognised by a scrambled code we cannot turn back into an address; several people can share one network. Every hour we try to clear network records older than 8 calendar days from the live database (the database's own recovery copies can keep them up to 7 more days). No address or query text is kept. A day's return rate is worked out once its 7 days after have ended and kept as two numbers only.", "标着“达到记录上限”的日子用完了当天的记录份额（远低于数据库每天的免费额度），之后的调用没有计入。网络指同一段上网地址，用无法还原成地址的编号识别；多个人可能共用一个网络。每小时尝试从在线数据库清理超过 8 个自然日的网络记录（数据库自带的恢复副本最多再保留 7 天）。不保存任何地址或查询内容。某一天的回访率在之后 7 天过完时算出，只保存两个数字。")}</p>`;
}
