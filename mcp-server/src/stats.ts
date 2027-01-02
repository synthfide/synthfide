// Private usage page: https://mcp.synthfide.com/stats. Only the site owner's GitHub account (STATS_OWNER_ID in
// wrangler.toml, the numeric id, so a renamed or re-registered login changes nothing) can sign in and see it. The owner
// can make one read-only token for an agent. It reads the dashboard and record pages as JSON.
// The owner can replace or revoke it at any time. Only its SHA-256 is stored.
import { readRecords, TOOL_NAMES, type RecordPage } from "./usage-records.js";
import { firstSection } from "./first-page.js";
import { reportsSection } from "./reports-page.js";
import {
  countPeople,
  judge,
  likeTotals,
  linkDays,
  reportsOf,
  type Likes,
  type LinkDay,
  type People,
} from "./hosted.js";
import { gh, sign, unsign, type DB, type Deps } from "./claim.js";
import { clearLogin, cookieOf, deps, githubLogin, onSignIn, rand, type ClaimEnv } from "./claimhttp.js";
import {
  board,
  channels,
  DAYS,
  decisions,
  experience,
  recentReports,
  TARGETS,
  type Board,
  type Channels,
  type Decisions,
  type Week,
  type Experience,
  type RecentReport,
  type Row,
} from "./usage.js";

type Env = ClaimEnv & { STATS_OWNER_ID?: string; STATS_GITHUB_TOKEN?: string; HOSTED_KEYS?: unknown };

export const PRIVATE = {
  "cache-control": "no-store, private",
  "x-robots-tag": "noindex, nofollow",
  "referrer-policy": "same-origin",
  "x-content-type-options": "nosniff",
};
const CSP =
  "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";
const NOT_FOUND = () =>
  new Response(JSON.stringify({ error: "not found" }), {
    status: 404,
    headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE },
  });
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

export const COOKIE = "sf_stats",
  SESSION_S = 7 * 86400,
  TOKEN = /^sfro_[A-Za-z0-9_-]{43}$/;
const sessionCookie = (v: string, age: number) =>
  `${COOKIE}=${v}; Path=/stats; Max-Age=${age}; HttpOnly; Secure; SameSite=Lax`;

/** The owner's GitHub id, or null: with none configured nobody can sign in. */
export const ownerId = (env: Env): number | null =>
  /^[1-9]\d{0,11}$/.test(env.STATS_OWNER_ID ?? "") ? Number(env.STATS_OWNER_ID) : null;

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
export const USED_EVERY_MS = 10 * 60_000,
  BOARD_KEEP_MS = 60_000;
/** The read-only token: the one stored hash, made by the owner configured now (a token outlives no change of owner).
 * When it was last read is written at most every 10 minutes, so reads cost the shared database almost no writes. */
export async function readerOk(
  env: Env,
  db: DB | undefined,
  header: string | null,
  now = Date.now(),
): Promise<boolean> {
  const m = /^Bearer (\S+)$/.exec(header ?? ""),
    owner = ownerId(env);
  if (!db || !owner || !m || !TOKEN.test(m[1])) return false;
  const hash = await sha256(m[1]);
  const t = await db
    .prepare("SELECT used FROM stats_token WHERE id = 1 AND hash = ?1 AND owner = ?2")
    .bind(hash, owner)
    .first<{ used: string | null }>();
  if (!t) return false;
  const since = new Date(now - USED_EVERY_MS).toISOString(); // in the statement itself, so reads at the same moment write once
  if (!t.used || t.used < since)
    await db
      .prepare(
        "UPDATE stats_token SET used = ?1 WHERE id = 1 AND hash = ?2 AND owner = ?3 AND (used IS NULL OR used < ?4)",
      )
      .bind(new Date(now).toISOString(), hash, owner, since)
      .run()
      .catch(() => undefined);
  return true;
}
/** The numbers for token reads, kept a minute in this Worker instance for each database: repeated reads do not repeat
 * the queries, and a read never gets another database's numbers. */
let kept = new WeakMap<DB, { at: number; b: Board }>();
export async function boardForReader(
  db: DB,
  now = Date.now(),
  make: (db: DB, now: number) => Promise<Board> = board,
): Promise<Board> {
  const k = kept.get(db);
  if (k && now - k.at <= BOARD_KEEP_MS && now >= k.at) return k.b;
  const b = await make(db, now);
  kept.set(db, { at: now, b });
  return b;
}
export const forgetKept = () => {
  kept = new WeakMap();
};

// The shared GitHub callback grants a session only to the owner's account.
onSignIn("stats", async (d, st, nonce, token, fail, env) => {
  const zh = st.z === 1,
    clear: [string, string] = ["set-cookie", clearLogin(nonce)];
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
  const zh = url.searchParams.get("lang") !== "en",
    q = zh ? "" : "?lang=en",
    db = env.OUTCOMES as DB | undefined;
  if (path === "/stats/data" || path === "/stats/data/records") {
    if (req.method !== "GET" || !db || !(await readerOk(env, db, req.headers.get("authorization")))) return NOT_FOUND();
    if (path === "/stats/data/records") {
      const result = await readRecords(db, url.searchParams, Date.now(), env.CLAIM_SECRET, env.STATS_GITHUB_TOKEN);
      if (!result) return NOT_FOUND();
      return new Response(
        JSON.stringify({ read_only: true, ...result })
          .replace(/</g, "\\u003c")
          .replace(/>/g, "\\u003e")
          .replace(/&/g, "\\u0026"),
        { headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE } },
      );
    }
    const b = await boardForReader(db);
    const [chans, recent, links, people, likes, told] = await Promise.all([
      channels(db, b.today),
      recentReports(db),
      linkDays(env.HOSTED_KEYS),
      countPeople(env.HOSTED_KEYS, ownerId(env)),
      likeTotals(env.HOSTED_KEYS),
      reportsOf(env.HOSTED_KEYS),
    ]); // recent: the same fields as the owner's page, no network or ticket ids
    return new Response(
      JSON.stringify({
        read_only: true,
        ...b,
        channels: chans ?? null,
        recent_reports: recent ?? null,
        id_links: links,
        id_people: people,
        likes,
        space_reports_waiting: told?.n ?? null,
      }),
      { headers: { "content-type": "application/json; charset=utf-8", ...PRIVATE } },
    );
  }
  if (path === "/stats/app.js" && req.method === "GET")
    return new Response(APP, { headers: { "content-type": "text/javascript; charset=utf-8", ...PRIVATE } });
  const d = deps(env);
  if (path === "/stats/login" && req.method === "GET") {
    if (!d?.github || !ownerId(env)) return html(shell(zh, notice(zh, "busy")), 503);
    return githubLogin(d, url.origin, { p: "stats", z: zh ? 1 : 0 });
  }
  const owner = await isOwner(env, d, req);
  if (path === "/stats/records") {
    if (!owner || !db || req.method !== "GET") return NOT_FOUND();
    const result = await readRecords(db, url.searchParams, Date.now(), env.CLAIM_SECRET, env.STATS_GITHUB_TOKEN);
    if (!result) return NOT_FOUND();
    return html(shell(zh, renderRecords(result, url.searchParams, zh), true));
  }
  if (path === "/stats" && req.method === "GET") {
    if (!owner) return html(shell(zh, signIn(zh)));
    const data = await board(db);
    const [trial, choices, chans, recent, links, people, likes, told] = await Promise.all([
      experience(db, data.today, new Date(Date.now() - DAYS * 86400_000).toISOString()),
      decisions(db, data.today, new Date(Date.now() - DAYS * 86400_000).toISOString()),
      channels(db, data.today),
      recentReports(db),
      linkDays(env.HOSTED_KEYS),
      countPeople(env.HOSTED_KEYS, ownerId(env)),
      likeTotals(env.HOSTED_KEYS),
      reportsOf(env.HOSTED_KEYS),
    ]);
    return html(
      shell(
        zh,
        reportsSection(told, zh, esc, url.searchParams.get("report")) +
          render(data, zh, trial, choices, chans, recent, links, people, likes) +
          (await reader(zh, db, q, ownerId(env)!)),
        true,
      ),
    );
  }
  // the owner's forms: a POST from this site's own page with the owner's session; anything else is not found
  if (req.method !== "POST" || !owner || req.headers.get("origin") !== url.origin || !db) return NOT_FOUND();
  if (path === "/stats/signout") return go(`/stats${q}`, [["set-cookie", sessionCookie("", 0)]]);
  if (path === "/stats/report") {
    const f = new URLSearchParams((await req.text()).slice(0, 500)),
      v = f.get("v");
    if (v !== "yes" && v !== "no") return NOT_FOUND();
    const r = await judge(env.HOSTED_KEYS, f.get("id") ?? "", v === "yes");
    return go(`/stats${q}${q ? "&" : "?"}report=${r}#space-reports`);
  }
  if (path === "/stats/token/revoke") {
    await db.prepare("DELETE FROM stats_token WHERE id = 1").bind().run();
    return go(`/stats${q}#reader`);
  }
  if (path === "/stats/token") {
    const t = "sfro_" + rand(32);
    await db
      .prepare(
        "INSERT INTO stats_token (id, hash, owner, created, used) VALUES (1, ?1, ?3, ?2, NULL) ON CONFLICT(id) DO UPDATE SET hash = ?1, owner = ?3, created = ?2, used = NULL",
      )
      .bind(await sha256(t), new Date().toISOString(), ownerId(env))
      .run();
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
  other: [
    "This GitHub account cannot open this page. Only the site owner can.",
    "这个 GitHub 账号不能打开这个页面，只有网站主人可以。",
  ],
} as const;
function notice(zh: boolean, k: keyof typeof NOTICE): string {
  return `<p class="warn">${esc(NOTICE[k][zh ? 1 : 0])}</p>${signIn(zh)}`;
}
function signIn(zh: boolean): string {
  const T = (en: string, z: string) => (zh ? z : en);
  return `<p>${T("Only the site owner can see this page. Sign in with GitHub to open it.", "这个页面只有网站主人能看。用 GitHub 登录后打开。")}</p>
<p><a class="b" href="/stats/login${zh ? "" : "?lang=en"}">${T("Sign in with GitHub", "用 GitHub 登录")}</a></p>`;
}

type Translate = (en: string, zh: string) => string;

const when = (iso: string | null | undefined, zh: boolean) =>
  iso
    ? `${iso.slice(0, 16).replace("T", " ")}${zh ? "（世界标准时间）" : " (Greenwich time)"}`
    : zh
      ? "还没有"
      : "not yet";

/** The owner's controls for the read-only token: make one, replace it, revoke it. */
async function reader(zh: boolean, db: DB | undefined, q: string, owner: number): Promise<string> {
  const T: Translate = (en, z) => (zh ? z : en);
  // An unreadable token must still be revocable.
  const t: Token | null | "unknown" = db
    ? await Promise.resolve()
        .then(() =>
          db.prepare("SELECT created, used FROM stats_token WHERE id = 1 AND owner = ?1").bind(owner).first<Token>(),
        )
        .catch(() => "unknown" as const)
    : "unknown";
  const btn = (to: string, label: string) =>
    `<form method="post" action="${to}${q}"><button>${esc(label)}</button></form>`;
  return `<h2 id="reader">${T("Let Claude read the numbers", "让 Claude 帮你看数据")}</h2>
<p>${T(
    "Create a private access code and send it to Claude. Anyone with the code can read the figures, individual calls and feedback, including public names and times. They cannot change the data. You can cancel access at any time.",
    "生成专用口令发给 Claude。拿到口令的人可以查看统计数字、每次调用和反馈明细，包括公开名称和时间，无法修改数据。你随时可以取消授权。",
  )}</p>
${
  t === "unknown"
    ? `<p class="warn">${T("We could not check whether an access code is active. Try again in a minute, or cancel any existing code below.", "暂时读不到是否有口令在用。请过一分钟刷新，也可以直接取消已有授权。")}</p>
<div class="row">${btn("/stats/token/revoke", T("Cancel access", "取消授权"))}</div>`
    : t
      ? `<p>${T("An access code is active.", "已有一个可用的口令。")} ${T("Created", "生成于")} ${esc(when(t.created, zh))}${T(", last read", "，最近一次读取")} ${esc(when(t.used, zh))}${T(".", "。")}</p>
<div class="row">${btn("/stats/token", T("Replace the access code", "更换口令"))}${btn("/stats/token/revoke", T("Cancel access", "取消授权"))}</div>`
      : `<div class="row">${btn("/stats/token", T("Create a read-only access code", "生成只读口令"))}</div>`
}
<div class="row" style="margin-top:28px">${btn("/stats/signout", T("Sign out", "退出登录"))}</div>`;
}

/** Keep the machine instructions intact and separate from the owner's instructions. */
function made(zh: boolean, t: string, origin: string, q: string): string {
  const T: Translate = (en, z) => (zh ? z : en);
  const msg = T(
    `Please read my Synthfide usage dashboard (read-only): send GET ${origin}/stats/data with the header "Authorization: Bearer ${t}". It answers JSON. This token can only read, and I can revoke it at any time; do not share it.`,
    `请只读查看我的 Synthfide 使用看板：向 ${origin}/stats/data 发 GET 请求，带请求头 "Authorization: Bearer ${t}"，返回的是 JSON。这个令牌只能读，我随时可以撤销，请不要外传。`,
  );
  return `<h2>${T("Your new access code is ready", "新的只读口令已生成")}</h2>
<p>${T(
    "Copy the message and send it to Claude. It contains your private code. You can only see it this once. Any earlier code has stopped working.",
    "点击下面的按钮，把复制的内容发给 Claude。里面有你的专用口令，只显示这一次。之前的口令已经失效。",
  )}</p>
<p><button data-copy="msg" data-done="${T("Copied", "已复制")}">${T("Copy message for Claude", "复制给 Claude 的话")}</button></p>
<details><summary>${T("Show the message Claude will receive", "查看发给 Claude 的完整内容")}</summary>
<pre id="msg" class="t">${esc(
    msg +
      T(
        ` To read individual calls, send the same header to ${origin}/stats/data/records?metric=uses. Use metric=reports for usage results, metric=recent for recent feedback and metric=limited for refused requests. Add day=YYYY-MM-DD for one day. When more is true, keep the same filters and send next_cursor as cursor on the next request. Never put the access code in a URL.`,
        ` 查看调用明细时，向 ${origin}/stats/data/records?metric=uses 发送相同的请求头。metric=reports 查看使用结果，metric=recent 查看最近反馈，metric=limited 查看因请求过多而被拒绝的记录。加 day=YYYY-MM-DD 指定一天。more 为 true 时保留原筛选条件，将返回的 next_cursor 作为下一次请求的 cursor。请始终把口令放在请求头里。`,
      ),
  )}</pre></details>
<p><a href="/stats${q}">${T("Back to the numbers", "回到看板")}</a></p>`;
}

function shell(zh: boolean, inner: string, signedIn = false): string {
  const T: Translate = (en, z) => (zh ? z : en);
  return `<!DOCTYPE html><html lang="${zh ? "zh-CN" : "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>${T("Usage · Synthfide", "使用情况 · Synthfide")}</title>
<style>
*{box-sizing:border-box}
body{font:15px/1.65 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f5f7fa;color:#1b2735}
main{max-width:1040px;margin:0 auto;padding:24px 20px 48px}
h1{font-size:24px;margin:0 0 14px}h2{font-size:20px;margin:32px 0 8px}
h3{font-size:16px;margin:20px 0 6px}p{margin:8px 0 12px}
.lead{clear:both;background:#e9f2ff;border-left:4px solid #2759bc;border-radius:10px;padding:18px 20px;font-size:18px;font-weight:600;line-height:1.8}
.s,.n,.m{color:#526171;font-size:14px}.n{margin-top:6px}.m{text-align:left}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px;margin:14px 0}
.t,details{background:#fff;border:1px solid #dfe5ec;border-radius:12px;padding:16px}
.v{font-size:26px;font-weight:700;line-height:1.35;color:#163c70;overflow-wrap:anywhere}
.l{font-weight:600;margin-top:5px}
details{margin-top:14px}summary{cursor:pointer;font-weight:600;font-size:16px}
details[open]>summary{margin-bottom:12px}
details h2{margin-top:12px;font-size:18px}
table{width:100%;border-collapse:collapse;background:#fff;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:10px 12px;text-align:right;border-bottom:1px solid #e6ebf1;vertical-align:top}
th:first-child,td:first-child{text-align:left}
th{background:#edf2f8;font-weight:600}
.w{overflow-x:auto;border:1px solid #dfe5ec;border-radius:10px;margin:12px 0}
.w td:first-child{min-width:120px}
.warn{background:#fff4df;border:1px solid #efca89;border-radius:10px;padding:10px 14px;color:#714400}
a{color:#2456c8}ul{padding-left:20px}
pre.t{white-space:pre-wrap;word-break:break-all;font-size:14px}
.row{display:flex;gap:10px;flex-wrap:wrap}
button,a.b{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #c9ced6;background:#fff;color:#1b1f24;cursor:pointer;text-decoration:none;display:inline-block}
a.b{background:#1b1f24;color:#fff;border-color:#1b1f24}
.lang{float:right;margin:2px 0 8px 16px}
@media(max-width:560px){main{padding:16px 12px 36px}h1{font-size:21px}h2{font-size:18px}.lead{font-size:16px;padding:14px}.v{font-size:24px}th,td{padding:8px}}
</style></head><body><main>
<p class="lang"><a href="/stats${zh ? "?lang=en" : ""}">${zh ? "English" : "中文"}</a></p>
<h1>${T("How Synthfide is used", "Synthfide 使用情况")}</h1>
${inner}
</main>${signedIn ? `<script src="/stats/app.js"></script>` : ""}</body></html>`;
}

const esc = (s: unknown) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!,
  );
const num = (n: number | null | undefined) =>
  typeof n === "number" && Number.isFinite(n) ? n.toLocaleString("en-US") : "—";

const AGENT_NAMES: Record<string, string> = {
  claude: "Claude",
  chatgpt: "ChatGPT",
  codex: "Codex",
  cursor: "Cursor",
  copilot: "VS Code / Copilot",
  windsurf: "Windsurf",
  cline: "Cline / Roo / Kilo",
  gemini: "Gemini",
  zed: "Zed",
  goose: "Goose",
  continue: "Continue",
  kiro: "Kiro",
  lmstudio: "LM Studio",
};

type Labels = Record<string, [string, string]>;

const VIA: Labels = {
  direct: ["Opened the website directly", "直接打开网站"],
  badge: ["Project page badge", "项目介绍页上的徽章"],
  share: ["Shared link", "别人分享的链接"],
  none: ["No source given", "没有填写来源"],
  unknown: ["Unknown source", "无法判断来源"],
};

const WAY: Labels = {
  package: ["Copied the setup files", "复制安装文件"],
  prompt: ["Sent instructions to AI", "把说明发给 AI"],
  none: ["No method given", "没有填写方式"],
  unknown: ["Unknown method", "无法判断方式"],
};

const KIND: Labels = {
  agent: ["Recognised AI apps", "能识别名称的 AI 应用"],
  mcp: ["Other connected apps", "其他连接进来的应用"],
  script: ["Automated tools and AI web tools", "自动运行的工具和 AI 联网工具"],
  other: ["Cannot tell", "无法判断"],
  browser: ["Visits from a web browser", "用浏览器访问"],
  bot: ["Automated website checks", "网站自动巡查和收录程序"],
  self: ["Checks identified as our own", "标明来自本站的检查"],
};

function translated(map: Labels, key: string, T: Translate): string {
  return Object.hasOwn(map, key) ? T(...map[key]) : T("Cannot tell", "无法判断");
}

function recordsLink(T: Translate, metric: string, filters: Record<string, string> = {}, label?: string) {
  const params = new URLSearchParams({ metric, ...filters });
  if (T("en", "zh") === "en") params.set("lang", "en");
  return ` <a class="s" href="${esc("/stats/records?" + params.toString())}">${esc(label ?? T("View records", "查看记录"))}</a>`;
}

const tile = (label: string, value: string, note: string, link = "") =>
  `<div class="t"><div class="v">${esc(value)}</div><div class="l">${esc(label)}</div><div class="n">${esc(note)}</div>${link}</div>`;

const warning = (message: string) => `<p class="warn">${esc(message)}</p>`;
const explanation = (message: string) => `<p class="s">${esc(message)}</p>`;

function table(headers: string[], body: string, empty: string): string {
  const headings = headers.map((h) => `<th scope="col">${esc(h)}</th>`).join("");
  return `<div class="w"><table><thead><tr>${headings}</tr></thead><tbody>${body || `<tr><td colspan="${headers.length}" class="m">${esc(empty)}</td></tr>`}</tbody></table></div>`;
}

/** How many people have an ID, and how many are new each day. */
function peopleSection(p: People | null, zh: boolean, day: string): string {
  const T: Translate = (en, z) => (zh ? z : en),
    head = `<h2>${T("How many people have an ID?", "一共多少人领了编号？")}</h2>`;
  if (!p)
    return (
      head +
      warning(T("These figures could not be read. Try again in a minute.", "这些数字暂时读不到，请过一分钟刷新。"))
    );
  const since = (n: number) => {
    const from = new Date(Date.parse(day) - n * 86400_000).toISOString().slice(0, 10);
    return p.days.reduce((s, r) => s + (r.day > from && r.day <= day ? r.n : 0), 0);
  };
  return `${head}<div class="g">
${tile(p.own ? T("People with an ID", "领了编号的人") : T("People with an ID, perhaps you too", "领了编号的人（可能包含你）"), num(p.total), T("Everyone who signed in and has an ID in use, since the first day. Each person counts once.", "从第一天到现在，登录过、编号还在用的人。每人只算一次，全部停用的不算。"))}
${tile(T("New today", "今天新增"), num(since(1)), T("Days follow UTC, like the rest of this page.", "和这一页其他数字一样，按 UTC 日期算。"))}
${tile(T("New in 7 days", "近 7 天新增"), num(since(7)), T("Today included.", "包括今天。"))}
${tile(T("Temporary IDs right now", "现在的临时编号"), num(p.temporary), T("Got without signing in, and counted only here. Whoever signs in and had no ID yet then counts as a person with an ID, from the day they got this one. Otherwise it is deleted after 30 days.", "没登录先领的，只算在这里。登录后，如果原来没有编号，就算进“领了编号的人”，日期按领到这个编号那天。30 天没登录会删除。"))}
${tile(T("Explorers", "探奇用户"), num(p.explorers), T("The same number as on the Explorers page, you included. An owner becomes one on the next visit to their card, so it can be lower.", "和展示页的总人数相同，包含你自己。主人再次打开自己的卡时才会得到探奇编号，所以可能比上面少。"))}
</div>${
    p.own
      ? explanation(
          T(
            "Your own ID and those we opened to try the site are left out of all but the Explorers.",
            "除了探奇用户那一项，都已排除你自己的编号和我们试用时开的编号。",
          ),
        )
      : warning(
          T(
            "Your own ID was not recognised, so it may still be counted. Add the GitHub account you use here as a way to sign in to your ID, and it will be left out.",
            "没认出你自己的编号，所以总数里可能还包含你。在你的编号里，把登录看板用的这个 GitHub 账号加为登录方式，就会自动排除。",
          ),
        )
  }
<details><summary>${T("Day by day", "每天的数字")}</summary>${table([T("Date", "日期"), T("New people with an ID", "新领编号的人")], p.days.map((r) => `<tr><td>${esc(r.day)}</td><td>${num(r.n)}</td></tr>`).join(""), T("Nobody new in 30 days", "近 30 天没有新人"))}</details>`;
}

/** What people like, for deciding what to build next. Every choice is compared only with others of its own kind. */
const LIKES: [title: [string, string], words: Labels][] = [
  [
    ["What people use", "大家用哪些功能"],
    {
      visit: ["Opened their card or space", "打开过编号卡或空间"],
      space: ["Went into a space", "进入空间"],
      look: ["Changed their agent's look", "给智能体换装"],
      check: ["Looked something up", "查询"],
      bind: ["Connected an agent", "绑定智能体"],
      invite: ["Made an invitation", "发起邀请"],
      pair: ["Teamed up", "结伴成功"],
      agent: ["Their agent worked in a space", "智能体在空间里做事"],
      done: ["Finished something together", "一起完成一件事"],
    },
  ],
  [
    ["Which space", "选哪种空间"],
    { "space:blank": ["Empty space", "玩新空间"], "space:blocks": ["Block space", "方块空间"] },
  ],
  [
    ["How much they build", "搭了多少"],
    { "space:most": ["Used 80% or more of the blocks in a space", "一个空间的方块用到八成以上"] },
  ],
  [
    ["Alone or with a friend", "一个人还是和朋友"],
    {
      alone: ["In a space of their own", "自己的空间"],
      friend: ["In a space shared with a friend", "和朋友共用的空间"],
    },
  ],
  [
    ["What they do in a space", "在空间里做什么"],
    {
      build: ["Build", "搭建"],
      place: ["Place things", "摆放物品"],
      wear: ["Dress up", "换装"],
      say: ["Tell the agent what to do", "给智能体交代事情"],
      chat: ["Chat", "聊天"],
    },
  ],
  [
    ["What they place", "爱摆什么"],
    {
      "thing:house": ["House", "房子"],
      "thing:windmill": ["Windmill", "风车"],
      "thing:chest": ["Chest", "箱子"],
      "thing:mushroom": ["Mushroom", "蘑菇"],
      "thing:tree": ["Tree", "树"],
      "thing:flower": ["Flower", "花"],
      "thing:crate": ["Crate", "木箱"],
      "thing:hill": ["Hill", "小山"],
      "thing:own": ["Made themselves", "自己做的"],
    },
  ],
  [
    ["What agents make", "智能体做什么"],
    {
      "agent:build": ["Build with blocks", "用方块搭建"],
      "agent:draw": ["Draw shapes", "画造型"],
      "agent:hand": ["Hand in work", "交出成果"],
    },
  ],
  [
    ["Style of what agents draw", "智能体画的风格"],
    {
      "style:soft": ["Soft", "柔和"],
      "style:flat": ["Flat", "平面"],
      "style:glow": ["Glowing", "发光"],
      "style:pencil": ["Pencil", "铅笔"],
    },
  ],
  [
    ["What they finish together", "一起完成的是什么"],
    {
      "done:plan": ["Plan", "计划"],
      "done:writing": ["Writing", "写作"],
      "done:translation": ["Translation", "翻译"],
      "done:design": ["Design", "设计"],
      "done:research": ["Research", "调研"],
      "done:software": ["Software", "软件"],
      "done:other": ["Something else", "其他"],
    },
  ],
  [
    ["Which app they connect", "绑定哪个应用"],
    {
      "app:claude": ["Claude", "Claude"],
      "app:claude_code": ["Claude Code", "Claude Code"],
      "app:chatgpt": ["ChatGPT", "ChatGPT"],
      "app:codex": ["Codex", "Codex"],
      "app:deepseek": ["DeepSeek", "DeepSeek"],
      "app:other": ["Another app", "其他应用"],
    },
  ],
  [["Phone or computer", "手机还是电脑"], { phone: ["Phone", "手机"], computer: ["Computer", "电脑"] }],
  [["Language", "中文还是英文"], { zh: ["Chinese", "中文"], en: ["Others", "其他语言"] }],
];
function likeSection(l: Likes | null, zh: boolean): string {
  const T: Translate = (en, z) => (zh ? z : en),
    head = `<h2>${T("What do people like?", "大家更喜欢什么？")}</h2>`;
  if (!l)
    return (
      head +
      warning(T("These figures could not be read. Try again in a minute.", "这些数字暂时读不到，请过一分钟刷新。"))
    );
  const count = (n = 0) => (n < 0 ? T("fewer than 5", "少于 5") : num(n));
  // A share needs enough people behind it: below 20 it would swing with every single one.
  const share = ([n, of]: [number, number] = [0, 0]) =>
    of < 20
      ? T("too few people yet", "人数还不够")
      : n < 0
        ? T(`under ${Math.ceil(500 / of)}%`, `不到 ${Math.ceil(500 / of)}%`)
        : `${Math.round((n / of) * 100)}%`;
  const rows = (words: Labels, cells: (w: string) => string[]) =>
    Object.entries(words)
      .map(
        ([w, name]) =>
          `<tr><td>${esc(T(...name))}</td>${cells(w)
            .map((c) => `<td>${esc(c)}</td>`)
            .join("")}</tr>`,
      )
      .join("");
  const rank = (n = 0) => (n < 0 ? 1 : n); // "fewer than 5" comes before nobody
  const byUse = (words: Labels) =>
      Object.fromEntries(Object.entries(words).sort(([a], [b]) => rank(l.used[b]) - rank(l.used[a]))),
    names: Labels = Object.assign({}, ...LIKES.map(([, w]) => w));
  const steps: Labels = {
    start: ["Signed in", "登录"],
    look: names.look,
    bind: names.bind,
    space: names.space,
    invite: names.invite,
    pair: names.pair,
    done: names.done,
  };
  const liked = Object.fromEntries(
    Object.entries(l.liked)
      .filter(([w, [, of]]) => names[w] && of >= 20)
      .sort(([, a], [, b]) => b[0] / b[1] - a[0] / a[1])
      .slice(0, 12)
      .map(([w]) => [w, names[w]]),
  );
  return `${firstSection(l.first, T, esc)}${head}${explanation(T("Each person counts once a day for each thing they did, so someone who came on three days counts three times. Compare the lines within one table. With fewer than 100, wait before deciding.", "每人每天每项只算一次，来了三天就算三次。请在同一张表里比较，不满 100 时先别急着下结论。"))}
<div class="g">
${tile(T("New people back the next day", "新人第二天回来的比例"), share(l.back.next), T("Of those who signed in for the first time.", "按第一次登录的人计算。"))}
${tile(T("Back in the second week", "新人第二周回来的比例"), share(l.back.week), T("Back 7 to 13 days later. The best sign that they like it.", "登录后第 7 到 13 天又来过。最能说明是不是真喜欢。"))}
${tile(T("Back after about a month", "新人一个月后回来的比例"), share(l.back.month), T("Back 24 to 30 days later.", "登录后第 24 到 30 天又来过。"))}
</div>
${LIKES.slice(0, 3).map(section).join("\n")}
<h3>${T("Do they like what they made together?", "一起做完，喜欢吗？")}</h3>${table(
    [T("Answer", "回答"), T("Last 90 days", "近 90 天")],
    rows({ good: ["Like it", "喜欢"], ok: ["It is all right", "一般"], bad: ["Do not like it", "不喜欢"] }, (w) => [
      count(l.feel[w]),
    ]),
    "",
  )}
<details><summary>${T("More: what they place, styles, apps, how long they stay", "更多：爱摆什么、风格、应用、停留多久")}</summary>
${LIKES.slice(3).map(section).join("\n")}
<h3>${T("How long they stay in a space in a day", "一天里在空间停留多久")}</h3>${table(
    [T("Time", "时长"), T("Last 30 days", "近 30 天")],
    rows(
      {
        under5: ["Under 5 minutes", "不到 5 分钟"],
        under15: ["5 to 15 minutes", "5 到 15 分钟"],
        under60: ["15 minutes to an hour", "15 分钟到 1 小时"],
        over60: ["Over an hour", "1 小时以上"],
      },
      (w) => [count(l.stay[w])],
    ),
    "",
  )}
</details>
<details><summary>${T("How far new people get, and what those who come back had used", "新人走到哪一步，回来的人用过什么")}</summary>
<h3>${T("How far new people get in their first month", "新人第一个月走到哪一步")}</h3>${table(
    [T("Step", "步骤"), T("People, last 13 weeks", "近 13 周的人数")],
    rows(steps, (w) => [count(l.step[w])]),
    "",
  )}
<h3>${T("What those who come back had used", "回来的人一开始用过什么")}</h3>${table(
    [T("Used in the first two days", "头两天用过"), T("Back in the second week", "第二周回来的比例")],
    rows(liked, (w) => [share(l.liked[w])]),
    T("Too few people yet", "人数还不够"),
  )}
${explanation(T("This shows what goes together with coming back. It does not prove that one causes the other.", "这里只说明两件事常一起出现，不能证明是它让人回来的。"))}
</details>
${explanation(T("Only totals are kept. Guests, whoever turned this off, you and the numbers we opened to try the site are left out.", "只留总数。临时编号、关掉统计的人、你自己和我们试用时开的编号都不算在内。"))}`;
  function section([title, words]: (typeof LIKES)[number]) {
    return (
      `<h3>${esc(T(...title))}</h3>` +
      table(
        [T("What", "内容"), T("Last 30 days", "近 30 天"), T("30 days before", "再之前 30 天")],
        rows(byUse(words), (w) => [count(l!.used[w]), count(l!.before[w])]),
        "",
      )
    );
  }
}

/** How one person's link brings the next: opened, pressed, got an ID, connected an agent, passed it on. */
function linkSection(links: LinkDay[] | null, zh: boolean): string {
  const T: Translate = (en, z) => (zh ? z : en),
    kinds = ["open", "press", "new", "bound", "passed"];
  const n = (kind: string, day?: string) =>
    (links ?? []).reduce((s, r) => s + (r.kind === kind && (!day || r.day === day) ? r.n : 0), 0);
  const names = [
    T("Links opened", "链接被打开"),
    T("Pressed “Get mine”", "点了“我也领一个”"),
    T("Got an ID", "领到编号"),
    T("Connected an agent", "绑定了智能体"),
    T("Their own link was opened", "自己的链接也被打开"),
  ];
  const rate = n("open") ? `${Math.round((n("new") / n("open")) * 100)}` : "—",
    days = [...new Set((links ?? []).map((r) => r.day))];
  return (
    `<h2>${T("Does one person bring the next?", "一个人会带来下一个人吗？")}</h2>` +
    (links
      ? `<div class="g">
${tile(T("New IDs for every 100 opens, last 30 days", "近 30 天，每打开 100 次带来几个新编号"), rate, T("The higher, the better links bring in new people. Wait for 100 opens before judging.", "越高，说明链接越能带来新人。满 100 次打开后再看才准。"))}
${names.map((name, i) => tile(name, num(n(kinds[i])), T("Total of the last 30 days.", "近 30 天合计。"))).join("\n")}
</div>${explanation(T("Only totals are kept, never who or whose link. The last two count people within 7 days of getting their ID.", "只记总数，不记是谁，也不记是谁的链接。最后两项只算领到编号后 7 天内的人。"))}
<details><summary>${T("Day by day", "每天的数字")}</summary>${table([T("Date", "日期"), ...names], days.map((d) => `<tr><td>${esc(d)}</td>${kinds.map((k) => `<td>${num(n(k, d))}</td>`).join("")}</tr>`).join(""), T("No links opened yet", "还没有人打开过链接"))}</details>`
      : warning(T("These figures could not be read. Try again in a minute.", "这些数字暂时读不到，请过一分钟刷新。")))
  );
}

/** Only the aggregate row counts each group once across all channels. */
function total(w?: Week): number | undefined {
  return w?.rows?.find((r) => r.via === "*")?.networks;
}

/** Both the summary and the table use the same eligibility rules. */
function change(w: Week | undefined, p: Week | undefined, T: Translate, brief = false): string {
  const a = total(w),
    b = total(p);
  if (!w || w.live || a === undefined || !p || p.live || b === undefined || w.full || w.paused || p.full || p.paused)
    return brief ? T("There are not two complete weeks to compare.", "两周记录不全，暂时不能比较。") : "—";

  if (a === b) return brief ? T("That matches the week before (0% change).", "和前一周持平（0%）。") : "0%";

  const up = a > b,
    diff = Math.abs(a - b);
  const pct = b === 0 ? null : Math.max(1, Math.round((diff * 100) / b)); // rounded only from 1% up
  const rate =
    pct === null
      ? T(brief ? "up from zero" : "Up from zero", "从零开始增长")
      : diff * 100 < b
        ? up
          ? T("up less than 1%", "增长不足 1%")
          : T("down less than 1%", "下降不足 1%")
        : `${up ? "+" : "-"}${pct}%`;
  if (!brief) return rate;

  const n = num(diff);
  return up
    ? T(`That is ${n} more than the week before (${rate}).`, `比前一周多 ${n} 组（${rate}）。`)
    : T(`That is ${n} fewer than the week before (${rate}).`, `比前一周少 ${n} 组（${rate}）。`);
}

/** Compare consecutive finished calendar weeks. Daily counts cannot establish weekly unique users. */
function summary(d: Board, c: Channels | undefined, T: Translate): string {
  const [last, prev] = c?.weeks.filter((w) => !w.live) ?? [];
  const n = total(last);
  const incomplete = last?.full || last?.paused;
  const lead = !c
    ? T("We could not read last week’s AI usage.", "上周用 AI 应用查询的组数暂时读不到。")
    : !c.since
      ? T("Weekly counting has not started yet.", "每周使用组数还没开始统计。")
      : n === undefined
        ? T("Last week’s total was not recorded.", "上周用 AI 应用查询的组数没有统计到。")
        : T(
            `Last week we recorded ${num(n)} user ${n === 1 ? "group" : "groups"} checking tools or AI assistants through AI apps${incomplete ? " (some may be missing)" : ""}.`,
            `上周记录到 ${num(n)} 组使用者通过 AI 应用查询工具或 AI 助手${incomplete ? "（记录不全，可能偏少）" : ""}。`,
          );

  const trend =
    n === undefined || !c?.since
      ? T("We cannot compare weeks yet.", "暂时不能比较两周变化。")
      : change(last, prev, T, true);

  const days = d.days.slice(0, 7);
  const known = days.filter((r) => !r.missing && typeof r.uses === "number");
  const uses = known.reduce((s, r) => s + (r.uses ?? 0), 0);
  const partial = known.length < 7;
  const full = days.some((r) => r.full);
  const activity = !d.usage
    ? T("We could not read usage counts.", "使用次数暂时读不到。")
    : !known.length
      ? T("No usage figures are available for the last 7 days.", "近 7 天暂无使用次数记录。")
      : T(
          `In the last 7 days we recorded at least ${num(uses)} ${uses === 1 ? "use" : "uses"} across all tools${partial ? ` (${known.length} of 7 days with data)` : ""}${full ? " (daily limit reached, some uses may be missing)" : ""}.`,
          `近 7 天各类工具合计至少使用了 ${num(uses)} 次${partial ? `（仅 ${known.length} 天有数据）` : ""}${full ? "（有一天记录已满，次数可能偏少）" : ""}。`,
        );

  return (
    `<p class="lead">${esc([lead, trend, activity].join(T(" ", "")))}</p>` +
    `<p>${last && n !== undefined ? recordsLink(T, "channel", { week: last.week }, T("View last week's checks", "查看上周查询记录")) : ""}` +
    `${last && prev && n !== undefined ? recordsLink(T, "trend", { week: last.week }, T("Compare both weeks", "查看两周记录")) : ""}` +
    `${recordsLink(T, "uses", {}, T("View seven days of use", "查看近七天使用记录"))}</p>`
  );
}

/** Weekly totals and channel breakdowns remain separate because a group can use several channels. */
export function channelSection(c: Channels | undefined, T: Translate): string {
  const head = `<h2>${T("Weekly use and where people came from", "每周有多少组在查，使用者从哪里来")}</h2>`;
  if (!c)
    return (
      head +
      warning(T("We could not read the weekly figures. Try again in a minute.", "每周数据暂时读不到，请过一分钟刷新。"))
    );

  const label = (w: Week) =>
    `${esc(w.week)}${w.live ? T(" (so far)", "（本周至今）") : ""}${w.full ? T(" · daily limit reached, count may be low", " · 有一天记录已满，可能偏少") : ""}${w.paused ? T(" · counting paused, count may be low", " · 暂停过记录，可能偏少") : ""}`;

  const main = c.weeks
    .map((w, i) => {
      const a = total(w);
      const delta = change(w, c.weeks[i + 1], T);
      const links =
        a === undefined
          ? ""
          : recordsLink(T, "channel", { week: w.week }) +
            (delta === "—" ? "" : recordsLink(T, "trend", { week: w.week }, T("View both weeks", "查看两周记录")));
      return `<tr><td>${label(w)}</td><td>${a === undefined ? T("not counted", "没有统计到") : num(a)}</td><td>${esc(delta)}</td><td>${links}</td></tr>`;
    })
    .join("");

  const rows = c.weeks
    .flatMap((w) =>
      (w.rows ?? [])
        .filter((r) => r.via !== "*")
        .sort((a, b) => b.networks - a.networks)
        .map(
          (r) =>
            `<tr><td>${label(w)}</td><td>${esc(translated(VIA, r.via, T))}</td><td>${esc(translated(WAY, r.m, T))}</td><td>${num(r.networks)}</td><td>${recordsLink(T, "channel", { week: w.week, via: r.via, m: r.m })}</td></tr>`,
        ),
    )
    .join("");

  const start = c.since
    ? explanation(
        T(
          `Counting began on ${c.since}. Finished weeks before the first full week have no total.`,
          `从 ${c.since} 开始统计。第一个完整周之前的已结束周没有总数。`,
        ),
      )
    : explanation(
        T(
          "Counting has not started yet. It starts the next time the hourly task runs.",
          "还没开始统计。下一次每小时自动统计时开始记录。",
        ),
      );

  const stale = c.stale
    ? warning(
        T(
          `Old records from ${c.stale} are still waiting to be cleared. New channel records are paused until they are cleared. Affected weeks are marked below.`,
          `${c.stale} 的旧记录还没有清理。清理完成前暂停记录新的渠道数据，受影响的周会标出来。`,
        ),
      )
    : "";

  const empty = T("No channel details recorded yet", "暂时没有渠道明细");

  return (
    head +
    explanation(
      T(
        "Only checks made through recognised AI apps count here. Each group counts once per week, even if it checks many times. More groups means broader use.",
        "这里只统计能识别名称的 AI 应用发起的工具或 AI 助手查询。同一组每周查多少次都只算一组。组数增加，说明有更多不同的使用者在查。",
      ),
    ) +
    start +
    stale +
    table(
      [
        T("Week starting Monday", "哪一周（周一开始）"),
        T("User groups", "使用者组数"),
        T("Change from previous week", "比前一周增减"),
        T("Records", "记录"),
      ],
      main,
      T("No weekly totals yet", "暂无每周总数"),
    ) +
    explanation(
      T(
        "We divide the change in groups by the previous week’s count and round to the nearest whole percent. A plus means growth and a minus means a drop. Only equal counts show 0%. A dash means the week is still in progress or the records are incomplete.",
        "用两周相差的组数除以前一周的组数，再把百分比四舍五入到整数。加号表示增长，减号表示下降。只有两周组数相同才显示 0%。“—”表示本周还没结束，或两周记录不全，暂时不能比较。",
      ),
    ) +
    `<h3>${T("Which sources brought people in?", "哪些渠道带来了使用者？")}</h3>` +
    explanation(
      T(
        "The source and setup method come from the link used to get started. A larger count means more groups checked through that route. One group can appear under several routes, so these numbers cannot be added together.",
        "来源和使用方式取自最初设置时的链接。组数越多，说明通过这个渠道查询的使用者越多。同一组可能用过多个渠道，不能把各行相加当作总人数。",
      ),
    ) +
    table(
      [
        T("Week starting Monday", "哪一周（周一开始）"),
        T("Where they came from", "从哪里来"),
        T("How they got started", "怎么开始使用"),
        T("User groups", "使用者组数"),
        T("Records", "记录"),
      ],
      rows,
      empty,
    ) +
    explanation(
      T(
        "These links give an indication of where people came from. Check actual examples before increasing spending on a channel.",
        "链接只能帮助判断来源。决定增加渠道投入前，建议再看看实际使用的项目。",
      ),
    )
  );
}

/** Show the remaining gap in the same unit as the target. */
function goal(n: number, target: number, T: Translate, unit: string): string {
  const gap = Math.max(0, target - n);
  return gap === 0
    ? T(`Target ${num(target)}. Target met.`, `目标 ${num(target)} ${unit}，已达标。`)
    : T(
        `Target ${num(target)}. ${num(gap)} more needed.`,
        `目标 ${num(target)} ${unit}，还差 ${num(gap)} ${unit}，未达标。`,
      );
}

function experienceSection(trial: Experience | undefined, T: Translate): string {
  const head = `<h2>${T(`How much useful feedback do we have in the last ${DAYS} days?`, `近 ${DAYS} 天，收集到了多少有用的使用经验？`)}</h2>`;
  if (!trial)
    return (
      head +
      warning(
        T("We could not read the feedback totals. Try again in a minute.", "使用经验数据暂时读不到，请过一分钟刷新。"),
      )
    );

  const status = trial.reached
    ? T("All three targets met.", "三个目标全部完成，整体已达标。")
    : T("Some targets are still outstanding.", "还有目标没有完成，整体未达标。");

  return (
    head +
    `<p><strong>${status}</strong></p>` +
    explanation(
      T(
        "Only feedback from identifiable groups outside Synthfide counts here. Each group counts once in the first figure, even if it uses several apps. All three targets must be met together.",
        "这里只统计能区分来源的外部使用反馈。同一组换了应用或工具，仍只算一个来源。三个目标都完成才算整体达标。",
      ),
    ) +
    `<div class="g">
${tile(
  T("Groups that sent feedback", "提供反馈的使用者组数"),
  num(trial.sources),
  T(
    "Each group counts once. More groups give a wider range of experience. ",
    "每组只算一次。来源越多，经验覆盖面越广。",
  ) + goal(trial.sources, TARGETS.sources, T, "组"),
  recordsLink(T, "eligible"),
)}
${tile(
  T("Feedback reports", "收到的有效反馈"),
  num(trial.reports),
  T(
    "Each eligible report counts once. More reports give us more examples to learn from. ",
    "每收到一份符合条件的反馈就算一份。越多，可参考的实际经历越多。",
  ) + goal(trial.reports, TARGETS.reports, T, "份"),
  recordsLink(T, "eligible"),
)}
${tile(
  T("Reports naming other tools", "提到替代或搭配工具的反馈"),
  num(trial.with_experience),
  T(
    "These reports name a tool that was replaced or used alongside another. More give us more details about how people use tools together.",
    "每份写明替换了什么工具，或和什么工具一起用的反馈算一份。越多，了解的实际用法越丰富。",
  ),
  recordsLink(T, "with_experience"),
)}
${tile(
  T("Tool switches that worked for several groups", "多组使用者都换成功的方案"),
  num(trial.reproduced),
  T(
    "A switch counts once when at least two different groups say the same change worked. More means more replacements have worked repeatedly. ",
    "至少两组使用者都说从同一个旧工具换到同一个新工具后能用，这种方案算一条。越多，可重复成功的方案越多。",
  ) + goal(trial.reproduced, TARGETS.reproduced, T, "条"),
  recordsLink(T, "reproduced"),
)}
</div>`
  );
}

function decisionSection(choices: Decisions | undefined, T: Translate): string {
  const head = `<h2>${T(`What people decided after checking in the last ${DAYS} days`, `近 ${DAYS} 天，查完以后大家怎么选？`)}</h2>`;
  if (!choices)
    return (
      head +
      warning(T("We could not read the decisions. Try again in a minute.", "暂时读不到决定数量，请过一分钟刷新。"))
    );

  const share =
    choices.sources > 0
      ? `${Math.round((choices.abandoned_or_switched / choices.sources) * 100)}%`
      : T("no data", "暂无数据");

  const base = T(
    `${num(choices.abandoned_or_switched)} of ${num(choices.sources)} groups that reported a decision stopped or switched. Each group counts once even if it did both.`,
    `在反馈了决定的 ${num(choices.sources)} 组中，有 ${num(choices.abandoned_or_switched)} 组放弃或换用了别的工具。两种都做过也只算一次。`,
  );

  return (
    head +
    explanation(
      T(
        "These are decisions people reported. Each group counts once per choice. The same group can make different choices on different occasions. No single choice is always best.",
        "这里只统计使用者主动反馈的决定。每种决定中，同一组只算一次。同一组在不同时候可能做过不同选择。要结合具体情况判断哪种选择更好。",
      ),
    ) +
    `<div class="g">
${tile(
  T("Abandoned or switched after checking", "查后放弃或换用的比例"),
  share,
  base +
    T(
      " A higher percentage means a larger share of these groups stopped or switched.",
      "比例越高，说明反馈放弃或换用的组占比越大。",
    ),
  recordsLink(T, "abandoned_or_switched") + recordsLink(T, "decisions", {}, T("All decisions", "全部决定")),
)}
${tile(
  T("Installed or kept using it", "继续安装或使用"),
  num(choices.installed),
  T(
    "Groups that said they installed or used the tool. More means more groups went ahead.",
    "反馈继续安装或使用原工具的组数。越多，说明继续使用的组越多。",
  ),
  recordsLink(T, "installed"),
)}
${tile(
  T("Decided against it", "决定放弃"),
  num(choices.abandoned),
  T(
    "Groups that said they gave up on the tool. Check their reasons when this rises.",
    "反馈放弃原工具的组数。增加时，值得查看他们放弃的原因。",
  ),
  recordsLink(T, "abandoned"),
)}
${tile(
  T("Chose another tool", "换用其他工具"),
  num(choices.switched),
  T(
    "Groups that chose another tool. More means switching was reported more often across groups.",
    "反馈换用其他工具的组数。增加时，可以关注他们选择了哪些替代工具。",
  ),
  recordsLink(T, "switched"),
)}
${tile(
  T("Still looking into it", "还在考虑"),
  num(choices.checking),
  T(
    "Groups that said they needed more information. An increase may be worth following up.",
    "反馈还需要继续了解的组数。增加时，可以看看他们还想了解什么。",
  ),
  recordsLink(T, "checking"),
)}
</div>`
  );
}

const RESULTS: Labels = {
  worked: ["worked", "能用"],
  partly: ["partly worked", "部分能用"],
  failed: ["failed", "不能用"],
};
const STAGES: Labels = {
  install: ["Installing", "安装时"],
  connect: ["Connecting", "连接时"],
  auth: ["Signing in or granting access", "登录或授权时"],
  call: ["Using the tool", "使用工具时"],
  result: ["Getting the result", "获取结果时"],
};
const PROBLEMS: Labels = {
  install_error: ["Could not install it", "安装失败"],
  auth_error: ["Could not sign in or get access", "登录失败或没有权限"],
  timeout: ["Waited too long for a reply", "等了太久也没收到回复"],
  error_response: ["The server reported an error", "服务器提示出错"],
  wrong_result: ["The result was wrong", "结果不对"],
  missing_feature: ["A needed feature was missing", "缺少需要的功能"],
  unexpected_action: ["The tool did something unexpected", "工具做了意料之外的操作"],
  unavailable: ["The service was unavailable", "服务暂时用不了"],
  other: ["Another problem", "其他问题"],
};
const CHOICES: Labels = {
  installed: ["Installed or used it", "已安装或使用"],
  abandoned: ["Decided against it", "决定放弃"],
  switched: ["Chose another tool", "换用其他工具"],
  checking: ["Still looking into it", "还在考虑"],
};

function usedWith(raw: string | null): string[] {
  if (!raw) return [];
  try {
    const names: unknown = JSON.parse(raw);
    return Array.isArray(names) ? names.filter((n) => typeof n === "string" && n.trim()) : [];
  } catch {
    return [];
  }
}

function reportSubject(subject: string, T: Translate): string {
  const kind = subject.startsWith("agent:") ? T("Agent:", "智能体：") : T("Server:", "服务器：");
  return `${kind} ${subject.replace(/^(server|agent):/, "")}`;
}

function outsideFeedback(external: number, T: Translate): string {
  return external
    ? T("Yes", "计入")
    : T("No, our own test, an automated visit or an unknown source", "不计入，自己测试、自动程序或来源不明");
}

function recentSection(reports: RecentReport[] | undefined, zh: boolean, T: Translate): string {
  const head = `<h2>${T("Recent reports", "最近收到的反馈")}</h2>${recordsLink(T, "recent")}`;
  if (!reports) return head + warning(T("We can’t read recent reports right now.", "暂时读不到最近的反馈。"));
  if (!reports.length)
    return head + explanation(T(`No reports received in the last ${DAYS} days.`, `近 ${DAYS} 天还没有收到反馈。`));

  const label = (labels: Labels, key: string | null) => (key ? translated(labels, key, T) : "—");
  // The list and the detail page share the same subject and eligibility labels.
  const body = reports
    .map((r) => {
      const names = usedWith(r.used_with);
      const replaced = r.instead_of ? explanation(T(`Replaced ${r.instead_of}`, `替代了 ${r.instead_of}`)) : "";
      const together = names.length
        ? explanation(T(`Used with ${names.join(", ")}`, `一起使用的服务器有 ${names.join("、")}`))
        : "";
      const result = r.outcome === null ? T("No result reported", "没说结果") : label(RESULTS, r.outcome);
      return `<tr><td>${esc(when(r.created, zh))}</td>
<td class="m">${esc(reportSubject(r.subject, T))}${replaced}${together}</td>
<td>${esc(result)}</td><td>${esc(label(STAGES, r.stage))}</td>
<td>${esc(label(PROBLEMS, r.problem))}</td><td>${esc(label(CHOICES, r.decision))}</td>
<td>${esc(outsideFeedback(r.external, T))}</td></tr>`;
    })
    .join("");

  return (
    head +
    explanation(
      T(
        `Up to 50 reports from the last ${DAYS} days, newest first. Only reports with a result count toward the feedback totals. The outside-feedback goals count reports from recognised apps whose sources can be distinguished. The last column shows which ones count.`,
        `近 ${DAYS} 天最多显示 50 条，最新的排在前面。只有写了使用结果的反馈才计入反馈份数。外部反馈目标只统计能分清来源的外部使用者，最后一列标明每份是否计入。`,
      ),
    ) +
    table(
      [
        T("Received", "收到时间"),
        T("Server or agent", "服务器或智能体"),
        T("Result", "使用结果"),
        T("When it went wrong", "出错环节"),
        T("What went wrong", "问题类型"),
        T("Decision", "决定"),
        T("Counts toward outside feedback?", "算外部反馈吗"),
      ],
      body,
      "",
    )
  );
}

const CALL_RESULTS: Labels = {
  ok: ["Completed", "完成"],
  error: ["Error", "出错"],
  bad_input: ["Invalid input", "输入不符合要求"],
  limited: ["Too many requests", "请求过多，已拒绝"],
  not_verified: ["Verification failed", "核验未通过"],
  busy: ["Verification temporarily unavailable", "暂时无法核验"],
  ineligible: ["Not eligible", "不符合认领条件"],
  refused: ["Request declined", "未能办理"],
  not_found: ["No match", "没有找到"],
  ambiguous: ["Several possible matches", "有多个候选"],
  unscored: ["Listed without a score", "已收录，尚未评分"],
  queued: ["Added to the queue", "已加入待检查名单"],
  already_queued: ["Already queued", "已在待检查名单中"],
  already_listed: ["Already listed", "已有公开档案"],
};

const FIGURES: Labels = {
  groups: ["Groups", "使用者组数"],
  downloads: ["Downloads over seven days", "七天下载次数"],
  returned: ["Returned", "回来使用的组数"],
  previous: ["Previous week", "前一周组数"],
  sources: ["Groups reporting", "提供反馈的组数"],
  reports: ["Reports", "反馈份数"],
  with_experience: ["Reports naming other tools", "提到其他工具的反馈份数"],
  reproduced: ["Repeated successful replacements", "多组换成功的方案数"],
  installed: ["Installed or used", "安装或使用"],
  abandoned: ["Abandoned", "放弃"],
  switched: ["Switched", "换用"],
  checking: ["Still considering", "还在考虑"],
  abandoned_or_switched: ["Abandoned or switched", "放弃或换用"],
};

export function renderRecords(data: RecordPage, params: URLSearchParams, zh: boolean): string {
  const T: Translate = (en, z) => (zh ? z : en);
  const pageLink = (cursor: string | undefined, text: string) => {
    const p = new URLSearchParams(params);
    p.delete("page");
    if (cursor) p.set("cursor", cursor);
    else p.delete("cursor");
    return `<a href="${esc("/stats/records?" + p.toString())}">${esc(text)}</a>`;
  };
  const empty = T("No matching records in this period.", "这个时段没有符合条件的记录。");
  const cells = (values: unknown[]) =>
    `<tr>${values.map((v) => `<td>${esc(v === null || v === undefined || v === "" ? "—" : v)}</td>`).join("")}</tr>`;
  const time = (v: unknown) => (typeof v === "string" ? v.slice(0, 19).replace("T", " ") : "—");
  const label = (labels: Labels, v: unknown) => (typeof v === "string" && v ? translated(labels, v, T) : "—");
  const client = (v: unknown) => {
    const s = String(v ?? "");
    if (s.startsWith("agent:")) {
      const name = s.slice(6);
      return Object.hasOwn(AGENT_NAMES, name) ? AGENT_NAMES[name] : T("Other AI app", "其他 AI 应用");
    }
    return translated(KIND, s, T);
  };
  let body = `<p><a href="/stats${zh ? "" : "?lang=en"}">${T("Back to the dashboard", "返回看板")}</a></p>`;
  body += `<h2>${T("Records", "查看记录")}</h2>`;
  if (data.from && data.until) {
    body += explanation(
      T(
        `From ${data.from} to ${data.until}, Greenwich time.`,
        `从 ${data.from} 到 ${data.until}，按世界标准时间显示。`,
      ),
    );
  }
  if (data.history) body += warning(data.history);
  if (data.note) body += explanation(data.note);
  if (data.figures) {
    body += explanation(
      Object.entries(data.figures)
        .map(([k, v]) => `${translated(FIGURES, k, T)} ${num(v)}`)
        .join(T(" · ", " · ")),
    );
  }
  if (data.url)
    body += `<p><a href="${esc(data.url)}" rel="noreferrer">${T("Open the published data", "查看公开数据来源")}</a></p>`;

  if (data.kind === "calls") {
    if (data.metric === "looked") {
      const day = params.get("day");
      body += recordsLink(T, "found", day ? { day } : {}, T("Only matches", "只看查到结果的记录"));
    }
    body += explanation(
      T(
        "A blank name means this call did not identify a public record. A search or submission can finish successfully without identifying one.",
        "对象留空表示这次调用没有确定对应的公开记录。搜索和提交也可能成功完成，但没有确定对应对象。",
      ),
    );
    body += table(
      [
        T("Time", "时间"),
        T("Client", "客户端"),
        T("Tool", "工具"),
        T("Public server or agent", "公开服务器或智能体"),
        T("Result", "结果"),
        T("Where they came from", "渠道"),
        T("Setup method", "接入方式"),
      ],
      data.records
        .map((r) =>
          cells([
            typeof r.ts === "number" ? time(new Date(r.ts * 1000).toISOString()) : null,
            client(r.client),
            typeof r.tool === "string" ? translated(TOOL_NAMES, r.tool, T) : T("Other activity", "其他操作"),
            r.subject,
            label(CALL_RESULTS, r.outcome),
            r.via === null ? null : label(VIA, r.via),
            r.m === null ? null : label(WAY, r.m),
          ]),
        )
        .join(""),
      empty,
    );
  } else if (data.kind === "feedback") {
    body += table(
      [
        T("Received", "收到时间"),
        T("Server or agent", "服务器或智能体"),
        T("Result", "使用结果"),
        T("When it went wrong", "出错环节"),
        T("What went wrong", "问题类型"),
        T("Decision", "决定"),
        T("Replaced", "替代的服务器"),
        T("Used together", "一起使用的服务器"),
        T("Counts toward outside feedback?", "算外部反馈吗"),
      ],
      data.records
        .map((r) =>
          cells([
            time(r.created),
            reportSubject(String(r.subject ?? ""), T),
            r.outcome === null ? T("No result reported", "没说结果") : label(RESULTS, r.outcome),
            label(STAGES, r.stage),
            label(PROBLEMS, r.problem),
            label(CHOICES, r.decision),
            r.instead_of,
            usedWith(typeof r.used_with === "string" ? r.used_with : null).join(T(", ", "、")),
            outsideFeedback(Number(r.external), T),
          ]),
        )
        .join(""),
      empty,
    );
  } else if (data.kind === "profiles") {
    body += table(
      [T("Public name", "公开名称"), T("Time", "时间"), T("Early place", "早期名额")],
      data.records.map((r) => cells([r.subject, time(r.created), r.early_no])).join(""),
      empty,
    );
  } else {
    if (data.unavailable) {
      body += warning(T("The records could not be loaded.", "暂时读不到明细。"));
    } else if (data.metric === "downloads") {
      body += table(
        [T("Day", "日期"), T("Downloads", "下载次数")],
        data.records.map((r) => cells([r.day, r.downloads])).join(""),
        empty,
      );
    } else {
      body += table(
        [T("Time starred", "收藏时间")],
        data.records.map((r) => cells([time(r.starred_at)])).join(""),
        empty,
      );
    }
  }

  body += `<p>${data.page > 1 ? pageLink(undefined, T("First page", "回到第一页")) : ""}
    ${esc(T(`Page ${data.page}`, `第 ${data.page} 页`))}
    ${data.more && data.next_cursor ? pageLink(data.next_cursor, T("Next", "下一页")) : ""}</p>`;
  return body;
}

export function render(
  d: Board,
  zh: boolean,
  trial?: Experience,
  choices?: Decisions,
  chans?: Channels,
  recent?: RecentReport[],
  links?: LinkDay[] | null,
  people?: People | null,
  likes?: Likes | null,
): string {
  const T: Translate = (en, z) => (zh ? z : en);
  const nodata = T("no data", "暂无数据");
  const unreadable = T("could not be read", "暂时读不到");

  const pct = (a?: number, b?: number) =>
    typeof a === "number" && typeof b === "number" && b > 0 ? `${Math.round((a / b) * 100)}%` : nodata;

  const atLeast = (n?: number) => (typeof n === "number" ? T(`at least ${num(n)}`, `至少 ${num(n)}`) : nodata);

  const available = (n?: number) => (typeof n === "number" ? num(n) : unreadable);

  // Keep yesterday fixed even when earlier days have usable data.
  const rows = d.days;
  const y = rows[0] && !rows[0].missing ? rows[0] : undefined;
  const weekDays = rows.slice(0, 7);
  const week = weekDays.filter((r) => !r.missing);
  const back = rows.find((r) => typeof r.returning === "number");

  // Report availability is independent of usage availability.
  const rep = (r: Row) => (d.reports ? (r.reports ?? 0) : undefined);
  const weekReports = d.reports ? weekDays.reduce((s, r) => s + (r.reports ?? 0), 0) : undefined;
  const sum7 = (k: "agent_checks" | "submits" | "web_looked" | "web_missed") =>
    week.reduce((s, r) => s + (r[k] ?? 0), 0);

  const days7 =
    week.length < 7 ? T(` (${week.length} of 7 days with data)`, `（7 天中有 ${week.length} 天有数据）`) : "";

  const weekValue = (k: "agent_checks" | "submits" | "web_looked" | "web_missed") =>
    !d.usage ? unreadable : week.length ? atLeast(sum7(k)) : nodata;

  const full = (r?: Row) => (r?.full ? T(" (daily record limit reached)", "（当天记录已满）") : "");

  const agents: Record<string, number> = Object.create(null);
  const joined: Record<string, number> = Object.create(null);
  const kinds: Record<string, number> = Object.create(null);
  const tools: Record<string, number> = Object.create(null);

  const tally = (into: Record<string, number>, o?: Record<string, number>) => {
    for (const [k, v] of Object.entries(o ?? {})) into[k] = (into[k] ?? 0) + (typeof v === "number" ? v : 0);
  };

  for (const r of week) {
    tally(agents, r.agents);
    tally(joined, r.connect_agents);
    tally(kinds, r.by_kind);
    tally(tools, r.by_tool);
  }

  const counted = new Set(["agent", "mcp", "script", "other"]);
  const kindRows = Object.entries(kinds)
    .sort((a, b) => b[1] - a[1])
    .map(
      ([k, v]) =>
        `<tr><td>${esc(translated(KIND, k, T))}</td><td>${num(v)}${recordsLink(T, "kind", { kind: k })}</td><td>${counted.has(k) ? T("Yes", "是") : T("No", "否")}</td></tr>`,
    )
    .join("");

  const appRows = [...new Set([...Object.keys(agents), ...Object.keys(joined)])]
    .sort((a, b) => (agents[b] ?? 0) - (agents[a] ?? 0))
    .map((k) => {
      const name = Object.hasOwn(AGENT_NAMES, k) ? AGENT_NAMES[k] : T("Other AI app", "其他 AI 应用");
      const filter = { client: `agent:${k}` };
      return `<tr><td>${esc(name)}</td><td>${num(agents[k] ?? 0)}${recordsLink(T, "uses", filter)}</td><td>${num(joined[k] ?? 0)}${recordsLink(T, "connects", filter)}</td></tr>`;
    })
    .join("");

  const daily = rows
    .map((r) => {
      const missing = d.usage === false ? unreadable : T("counting had not started", "还没开始记录");
      const networkCount =
        d.nets === false
          ? unreadable
          : typeof r.networks === "number"
            ? num(r.networks)
            : T("not counted", "没有统计到");
      const returnRate =
        d.nets === false ? unreadable : typeof r.returning === "number" ? pct(r.returning, r.networks) : "—";
      return `<tr><td>${esc(r.day)}</td>${
        r.missing
          ? `<td colspan="2" class="m">${esc(missing)}</td>`
          : `<td>${num(r.uses)}${esc(full(r))}${recordsLink(T, "uses", { day: r.day })}</td><td>${pct(r.found, r.looked)}${recordsLink(T, "looked", { day: r.day })}</td>`
      }
<td>${esc(networkCount)}${typeof r.networks === "number" ? recordsLink(T, "groups", { day: r.day }) : ""}</td>
<td>${esc(returnRate)}${typeof r.returning === "number" ? recordsLink(T, "returns", { day: r.day }) : ""}</td>
<td>${r.missing ? "—" : num(r.connects) + recordsLink(T, "connects", { day: r.day })}</td>
<td>${d.reports ? num(rep(r)) + recordsLink(T, "reports", { day: r.day }) : esc(unreadable)}</td></tr>`;
    })
    .join("");

  const groupNote = T(
    "A group is an estimate of distinct users. People sharing the same internet connection, such as a family or company, may count as one group. A person using different connections may count more than once.",
    "使用者按上网地址分组估算。同一个家庭或公司共用上网连接时，可能只算一组。同一个人换地方上网，也可能算成多组。",
  );

  const dateNote = rows[0]
    ? T(
        `Daily figures include finished days through ${rows[0].day}. Each day starts at midnight Greenwich time. This week’s figures include the current day.`,
        `每日数据截至 ${rows[0].day} 结束，每天按北京时间早上 8 点分界。本周至今包含今天已经记录的数据。`,
      )
    : T("No daily figures are available yet.", "暂无每日数据。");

  const notices = [
    d.usage === false
      ? warning(T("Usage counts could not be read. Try again in a minute.", "使用次数暂时读不到，请过一分钟刷新。"))
      : "",
    d.nets === false
      ? warning(
          T(
            "User group counts and return rates could not be read. Try again in a minute.",
            "使用者组数和回访比例暂时读不到，请过一分钟刷新。",
          ),
        )
      : "",
    !d.reports
      ? warning(
          T(
            "Usage feedback could not be read. Missing feedback counts are shown as unavailable.",
            "使用反馈暂时读不到，相关数字会显示为暂时读不到。",
          ),
        )
      : "",
    d.stale_hashes
      ? warning(
          T(
            `Old user records from ${d.stale_hashes} are still waiting to be cleared. If any are more than 9 days old, new user groups stop being recorded until the old records are cleared.`,
            `${d.stale_hashes} 的使用者旧记录还在，每小时的清理晚了。有记录超过 9 天时，会暂停记录新的使用者组数，直到清理完成。`,
          ),
        )
      : "",
    d.usage === true && !d.first
      ? explanation(
          T(
            "There are no usage records yet. Figures will appear after the first recorded use.",
            "还没有使用记录。第一次使用被记录后就会出现数字。",
          ),
        )
      : "",
    weekDays.some((r) => r.full)
      ? warning(
          T(
            "At least one of the last 7 days reached its daily record limit. Some later uses may be missing from these figures.",
            "近 7 天中有一天或多天的记录已满，之后的部分使用可能没有计入。",
          ),
        )
      : "",
  ].join("");

  const returnNote = back
    ? T(
        `This shows what percentage of groups that used Synthfide on ${back.day} came back in the next 7 days. A higher percentage means a larger share of those groups returned.`,
        `${back.day} 使用过的组中，之后 7 天又来使用的比例。越高，说明回来使用的组占比越大。`,
      )
    : T(
        "We need 7 full days after a day of use to calculate this percentage. A higher percentage means a larger share of that day’s groups returned.",
        "要等使用当天之后的 7 天全部结束，才能计算回访比例。比例越高，回来的使用者占比越大。",
      );

  const activityHead = `<h2>${T("How many groups used it, and did they come back?", "有多少组在用，用完还会回来吗？")}</h2>`;

  const activity = `<div class="g">
${tile(
  T("User groups yesterday", "昨天有多少组在用"),
  d.nets === false ? unreadable : atLeast(rows[0]?.networks),
  T(
    "Each group that used a tool counts once yesterday. More groups means wider use.",
    "昨天使用过工具的每组只算一次。组数越多，说明使用范围越广。",
  ),
  rows[0] ? recordsLink(T, "groups", { day: rows[0].day }) : "",
)}
${tile(
  T("Came back within 7 days", "7 天内回来使用的比例"),
  d.nets === false ? unreadable : back ? pct(back.returning, back.networks) : nodata,
  returnNote,
  back ? recordsLink(T, "returns", { day: back.day }) : "",
)}
${tile(
  T("Uses yesterday", "昨天使用了多少次"),
  d.usage === false ? unreadable : y ? atLeast(y.uses) + full(y) : nodata,
  T(
    "Each recorded use by an app or tool counts once. Repeat uses count again. More uses indicate more activity.",
    "应用和工具每使用一次就算一次，重复使用也算。次数越多，说明使用越频繁。",
  ),
  y ? recordsLink(T, "uses", { day: y.day }) : "",
)}
${tile(
  T("Lookups with a result yesterday", "昨天查到结果的比例"),
  d.usage === false ? unreadable : pct(y?.found, y?.looked),
  T(
    "Lookups that found a matching tool divided by all lookups with a known result. Higher means more searches found a match.",
    "查询单个工具时，查到结果的次数除以有明确查询结果的总次数。比例越高，说明越容易查到。",
  ),
  y
    ? recordsLink(T, "looked", { day: y.day }) + recordsLink(T, "found", { day: y.day }, T("Matches", "查到的记录"))
    : "",
)}
${tile(
  T("Tool lookups on the website in 7 days", "近 7 天在网页上查工具的次数"),
  weekValue("web_looked"),
  T(
    "Lookups the website sends to our service. An exact name opens its page directly and is not counted here. These are not part of the uses above.",
    "网页发给我们查询的次数。名字完全对上时会直接打开页面，不算在这里。这些次数不计入上面的使用次数。",
  ),
  recordsLink(T, "web_looked"),
)}
${tile(
  T("Website lookups without a result in 7 days", "近 7 天在网页上没查到的次数"),
  weekValue("web_missed"),
  T("Website lookups that found no tool. Fewer is better.", "网页查询里没有找到工具的次数，越少越好。"),
  recordsLink(T, "web_missed"),
)}
</div>`;

  const participation = `<details><summary>${T("How people use and share Synthfide", "使用反馈、AI 助手查询和推广情况")}</summary>
<h3>${T("Activity in the last 7 days", "近 7 天的使用情况")}${esc(days7)}</h3>
${explanation(
  T(
    "The coverage shown above applies to tool use. Feedback is counted separately over all 7 days.",
    "上面的天数表示工具使用记录覆盖的天数。使用反馈单独统计完整的 7 天。",
  ),
)}
<div class="g">
${tile(
  T("Usage feedback in 7 days", "近 7 天收到的使用反馈"),
  available(weekReports),
  T(
    "Each report about how a tool worked counts once. More reports give us more real experiences to learn from.",
    "每收到一份工具使用结果就算一份。越多，可参考的使用经历越多。",
  ),
  recordsLink(T, "reports"),
)}
${tile(
  T("AI assistant checks in 7 days", "近 7 天查询 AI 助手的次数"),
  weekValue("agent_checks"),
  T(
    "Each request to check an AI assistant counts once. More means people are checking assistants more often.",
    "每查一次 AI 助手的资料就算一次。越多，说明这项功能使用越频繁。",
  ),
  recordsLink(T, "agent_checks"),
)}
${tile(
  T("New AI profiles submitted in 7 days", "近 7 天新提交的 AI 助手资料"),
  weekValue("submits"),
  T(
    "Only new profiles accepted for checking count. Repeated submissions are left out. More means more new profiles to check.",
    "只计算新进入待检查名单的 AI 助手资料，重复提交不算。越多，说明新提交的资料越多。",
  ),
  recordsLink(T, "submits"),
)}
</div>
<h3>${T("Profiles and interest in the project", "资料认领和项目关注情况")}</h3>
<div class="g">
${tile(
  T("AI assistants that confirmed or linked their profile", "确认或引用过自己档案的 AI 助手"),
  available(d.acknowledged),
  T(
    "All AI assistants recorded as having confirmed or linked their profile. A larger total means more have done so.",
    "累计统计确认过档案或在自己资料中引用过档案的 AI 助手。越多，说明参与确认的助手越多。",
  ),
  recordsLink(T, "acknowledged"),
)}
${tile(
  T("Tools claimed by their owners", "已被主人认领的工具"),
  available(d.claimed),
  T(
    "Each tool with an active ownership claim counts once. More means more tools have an identified owner.",
    "每个当前认领有效的工具算一个。越多，说明有更多工具已经确认了主人。",
  ),
  recordsLink(T, "claimed"),
)}
${tile(
  T("Early places currently held", "已占用的早期认领名额"),
  typeof d.early_held === "number" ? `${num(d.early_held)} / 500` : unreadable,
  typeof d.early_held === "number"
    ? T(
        `Of 500 places, ${num(Math.max(0, 500 - d.early_held))} remain. A larger number held means more places are taken.`,
        `总共 500 个名额，还剩 ${num(Math.max(0, 500 - d.early_held))} 个。占用越多，剩余名额越少。`,
      )
    : T("There are 500 places. We could not read how many are taken.", "共有 500 个名额，暂时读不到已占用数量。"),
  recordsLink(T, "early_held"),
)}
${tile(
  T("Installation downloads in 7 days", "近 7 天安装包下载次数"),
  available(d.npm_week),
  T(
    "The download service counts downloads of the Synthfide installation package. More means more downloads. One person can download several times.",
    "安装包平台统计的 Synthfide 下载次数。越多，说明下载越频繁。同一个人可以重复下载。",
  ),
  recordsLink(T, "downloads"),
)}
${tile(
  T("GitHub stars", "在 GitHub 上收藏项目的数量"),
  available(d.github_stars),
  T(
    "The current number of stars on the Synthfide project. More stars indicate more people have marked the project for interest.",
    "Synthfide 项目当前收到的星标总数。越多，说明有更多人收藏或关注了项目。",
  ),
  recordsLink(T, "github_stars"),
)}
</div></details>`;

  const callers = `<details><summary>${T("Which apps and tools used Synthfide in the last 7 days?", "近 7 天，哪些应用和工具在用？")}${esc(days7)}</summary>
${explanation(
  T(
    "Apps and tools are grouped by how they identify themselves. Each use counts once. The last column tells you whether it contributes to the usage total. The groups that do not count share a separate daily record limit. Once it is reached they stop increasing for the day, and real use is still recorded.",
    "根据应用和工具提供的名称分类，每使用一次算一次。最后一列标明是否计入看板上的使用总次数。不计入的几类共用一份单独的每日记录额度，记满后当天不再增加，不影响真实使用的统计。",
  ),
)}
${table(
  [
    T("Type of app or tool", "应用或工具类型"),
    T("Times used", "使用次数"),
    T("Included in usage total", "计入使用总次数"),
  ],
  kindRows,
  d.usage === false ? unreadable : T("No activity recorded yet", "暂无使用记录"),
)}
${explanation(
  T(
    "Higher counts in included categories mean more activity. Automated website checks, browser visits and our own checks are shown for context.",
    "计入总数的类别，次数越多说明使用越频繁。网站自动巡查、浏览器访问和本站自己的检查单独列出，方便了解情况。",
  ),
)}
<h3>${T("Tools used in the last 7 days", "近 7 天各工具的使用次数")}</h3>
${table(
  [T("Tool", "工具"), T("Times used", "使用次数")],
  Object.entries(tools)
    .sort((a, b) => b[1] - a[1])
    .map(
      ([name, n]) =>
        `<tr><td>${esc(translated(TOOL_NAMES, name, T))}</td><td>${num(n)}${recordsLink(T, "uses", { tool: name })}</td></tr>`,
    )
    .join(""),
  d.usage === false ? unreadable : T("No recorded tool use", "暂无工具使用记录"),
)}
${explanation(
  T(
    "These counts include calls that contribute to the usage total. You can also inspect calls from browsers, automated checks and connections.",
    "这里按工具列出计入使用总次数的调用。也可以查看浏览器、自动巡查和建立连接的记录。",
  ),
)}
${recordsLink(T, "all", {}, T("View all recorded calls", "查看全部调用记录"))}
${recordsLink(T, "limited", {}, T("View requests refused for arriving too often", "查看因请求过多而被拒绝的记录"))}
<h3>${T("Recognised AI apps", "能识别名称的 AI 应用")}</h3>
${table(
  [T("AI app", "AI 应用"), T("Times used", "使用次数"), T("Connections started", "建立连接次数")],
  appRows,
  d.usage === false ? unreadable : T("No recognised AI apps recorded yet", "暂时没有识别到 AI 应用"),
)}
${explanation(
  T(
    "Uses count actions taken after connecting. A connection counts each time an app starts a connection. More uses show more activity. A connection alone does not confirm that a tool was used.",
    "使用次数统计连接后实际发起的操作。应用每次建立连接单独算一次。使用次数越多，说明操作越频繁。只建立连接还无法确定是否使用了工具。",
  ),
)}
</details>`;

  const history = `<details><summary>${T(`Daily figures for the last ${DAYS} days`, `查看近 ${DAYS} 天的每日明细`)}</summary>
${explanation(
  T(
    "Each line is one finished day. Compare days to see whether use, successful searches and repeat visits are growing.",
    "每行是已经结束的一天。可以逐日比较使用次数、查到结果的比例和回访比例有没有提高。",
  ),
)}
${table(
  [
    T("Date", "日期"),
    T("Uses", "使用次数"),
    T("Found a result", "查到结果的比例"),
    T("User groups", "使用者组数"),
    T("Returned within 7 days", "7 天内回访比例"),
    T("Connections", "建立连接次数"),
    T("Feedback reports", "反馈份数"),
  ],
  daily,
  T("No daily figures yet", "暂无每日数据"),
)}
${explanation(
  T(
    "Each group counts once per day. Return rates use the 7 days after that date. A dash means the figure is not available yet. A zero means a measured count was zero.",
    "使用者每天按组去重。回访比例看当天使用过的组在之后 7 天有没有再来。“—”表示暂时没有可用数字。显示 0 表示统计到的数量为零。",
  ),
)}
${explanation(
  T(
    "Connections count each time an app connects. Feedback counts each report received. More feedback gives us more evidence about how tools worked.",
    "应用每建立一次连接算一次。每收到一份使用结果算一份反馈。反馈越多，可参考的实际经历越多。",
  ),
)}
${explanation(
  T(
    "A day marked as full reached its daily recording allowance. Some later uses that day may be missing. Percentages use only recorded activity.",
    "标有“当天记录已满”的日期已经用完当天的记录额度，之后的部分使用可能没有计入。比例只按已记录的数据计算。",
  ),
)}
</details>`;

  const privacy = `<details><summary>${T("How these figures are counted and protected", "这些数字怎么算，记录保留多久？")}</summary>
${explanation(groupNote)}
${explanation(
  T(
    "For 30 days, each recorded call shows the time, type of app, tool, result, setup channel and any public server name or AI profile domain found. They never include what was typed or where the request came from. You and anyone you give the read-only code can view them.",
    "每次记录到的调用保留 30 天，包含时间、应用类型、工具、结果、接入渠道，以及查到的公开服务器名称或智能体名片域名。明细不包含查询原文或网络地址。你和获得只读口令的人可以查看。",
  ),
)}
${explanation(
  T(
    "A group is recognised using a temporary code that cannot be turned back into the original address. We do not save the address or the text of a query.",
    "系统用临时编号区分使用者，无法从编号还原上网地址。不保存上网地址或查询内容。",
  ),
)}
${explanation(
  T(
    "We count the groups that used Synthfide each day and the number that came back within 7 days. For 30 days, anonymous marks show which calls contributed to these figures. Every hour we try to clear temporary codes older than 8 calendar days. Recovery copies may retain them for up to 7 more days.",
    "每天统计使用的组数和随后 7 天内回访的组数。哪些调用计入这些数字，会用不含身份信息的标记保留 30 天。每小时尝试清理超过 8 个自然日的临时编号。恢复用的备份最多再保留 7 天。",
  ),
)}
${explanation(
  T(
    "Usage totals exclude browser visits, automatic website checks and checks identified as our own. A use that could not be recorded is missing from the totals. Tool use counts are lower bounds and percentages use recorded data.",
    "使用总次数不包含浏览器访问、网站自动巡查和标明来自本站的检查。没有成功记录的使用不会计入，所以实际次数可能更多，比例按已记录的数据计算。",
  ),
)}
</details>`;

  return (
    summary(d, chans, T) +
    explanation(groupNote) +
    explanation(
      T(
        "Only you can open this page. " +
          dateNote +
          " Tool use counts show at least what was recorded. Each usage report counts once. Ratios use the recorded figures.",
        "只有你能打开这个页面。" +
          dateNote +
          "工具至少使用了页面显示的次数。使用反馈按实际收到的份数统计，比例按已记录的数据计算。",
      ),
    ) +
    notices +
    (people === undefined ? "" : peopleSection(people, zh, d.today)) +
    (likes === undefined ? "" : likeSection(likes, zh)) +
    activityHead +
    activity +
    channelSection(chans, T) +
    experienceSection(trial, T) +
    decisionSection(choices, T) +
    recentSection(recent, zh, T) +
    (links === undefined ? "" : linkSection(links, zh)) +
    participation +
    callers +
    history +
    privacy
  );
}
