// Reviews by people: one per GitHub account and subject ("server:<Registry name>", later "agent:<profile id>"),
// shown on the subject's page next to the score and never read by anything that scores (score.py, tools.ts).
// 人的评价：每个 GitHub 账号对每个主体一条，显示在页面上，与分数分开；评分代码从不读取。
//
// Sign-in goes through the claim's GitHub OAuth App (claimhttp.ts). The callback checks the account once, with the
// token it then gives back, and sets an HttpOnly session cookie for this one subject; the page never holds a credential.
// Every row keeps a version: a create, an edit or a delete names the version it saw, so a late request from another tab
// never brings back a deleted review. A delete clears the content and keeps the row (no text), so a hidden review stays
// hidden. Limits: an account posts or edits at most ACCOUNT_DAY times a day and the site SITE_DAY times, both counted in
// D1 in the same statement as the write; the per-address limiter in front of it is approximate (Cloudflare counts per
// location). Deletes are never held back by either daily limit.
// Reviews have their own D1 database (worker/reviews.sql), so a restore of the other one never touches them. This one
// is never restored to an earlier time: if it is ever lost it is replaced by a new, empty one (worker/REVIEWS.md).
// Hides set by hand are also kept in the claim database (review_holds), so they outlive such a replacement.
import { gh, githubNamespace, registryEntry, sign, unsign, NAME, type DB, type Deps } from "./claim.js";

export const RATINGS = ["good", "ok", "low"] as const;
export type Rating = (typeof RATINGS)[number];
export const TEXT_MAX = 280;
export const MIN_AGE_DAYS = 30;
export const ACCOUNT_DAY = 20;
export const SITE_DAY = 3000;
export const SESSION_S = 1800;
export const LIST_MAX = 20;
export const COOKIE = "sf_rv";
export const ORIGINS = ["https://synthfide.com", "https://www.synthfide.com"];
const SUBJECT = /^(server:[A-Za-z0-9][A-Za-z0-9.-]{0,120}\/[A-Za-z0-9._-]{1,200}|agent:[a-z0-9][a-z0-9.-]{0,200}(?:\/[A-Za-z0-9._~-]{1,100}){0,4})$/;
export const isSubject = (s: unknown): s is string => typeof s === "string" && SUBJECT.test(s);

export type Note = { en: string; zh: string };
const N = (en: string, zh: string): Note => ({ en, zh });
// A deleted review keeps only its server, account number, version, hidden flag and times (no rating, text or username).
export const NOTES = {
  young: N(`This GitHub account is less than ${MIN_AGE_DAYS} days old, so it can't post reviews yet.`, `这个 GitHub 账号注册不满 ${MIN_AGE_DAYS} 天，暂时不能发布评价。`),
  maintainer: N("You can't review a server you maintain.", "不能评价自己参与维护的服务器。"),
  limit: N("You've reached today's limit. Please come back tomorrow.", "今天的发布次数已用完，明天再来。"),
  full: N("Reviews are very busy today. Please come back tomorrow.", "今天的评价已经很多了，明天再来。"),
  link: N("Please remove the link.", "请去掉链接。"),
  long: N(`Please keep it to ${TEXT_MAX} characters.`, `请控制在 ${TEXT_MAX} 字以内。`),
  rating: N("Please choose Works well, OK or Didn't work well.", "请选择好用、一般或不好用。"),
  conflict: N("It was changed elsewhere; refreshed.", "已在别处修改，已为你刷新。"),
  signin: N("Sign-in expired. Please try again.", "登录已过期，请再点一次。"),
  busy: N("Reviews can't be saved right now. Please try again in a minute.", "评价暂时保存不了，请过一分钟再试。"),
  many: N("Too many tries. Please wait a minute.", "操作太频繁，请过一分钟再试。"),
  repo: N("We couldn't verify this server's listed repository, so reviews can't be added or edited right now.", "暂时无法核验这个服务器登记的代码仓库，因此不能新增或修改评价。"),
  unsure: N("We couldn't check your connection to this server just now. Please sign in again in a minute.", "暂时无法核对你和这个服务器的关系，请过一分钟再登录一次。"),
};

// ------------------------------------------------------------------ text
// Format characters (bidi overrides, zero-width) and controls are removed; whitespace runs become one space.
const STRIP = /[\p{Cc}\p{Cf}\u2028\u2029]/gu;
const TLD = "com|net|org|io|dev|app|ai|co|xyz|me|info|top|cn|ru|cc|gg|ly|sh|to|link|site|online|club|biz|us|uk|de|jp|tk|ml|ga|cf|gq|pw|vip|shop|store|live|fun|icu|buzz|tv|so|gl|bit|page|run|cloud|tech";
const LINK = new RegExp(`(?:[a-z][a-z0-9+.-]*:\\/\\/|www\\.|\\b[a-z0-9-]+(?:\\.[a-z0-9-]+)*\\.(?:${TLD})(?![a-z0-9-])|\\b(?:\\d{1,3}\\.){3}\\d{1,3}\\b)`, "i");
export function cleanText(t: unknown): { ok: true; text: string | null } | { ok: false; note: Note } {
  if (t == null) return { ok: true, text: null };
  if (typeof t !== "string") return { ok: false, note: NOTES.rating };
  const s = t.normalize("NFKC").replace(STRIP, " ").replace(/\s+/g, " ").trim();
  if (!s) return { ok: true, text: null };
  if ([...s].length > TEXT_MAX) return { ok: false, note: NOTES.long };
  if (LINK.test(s)) return { ok: false, note: NOTES.link };
  return { ok: true, text: s };
}

// ------------------------------------------------------------------ session (HttpOnly cookie per sign-in, one subject)
// Each sign-in has its own cookie, sf_rv_<sid>. The page keeps the sid (not a credential: the cookie is) for its tab, so
// two tabs signed in to two servers, or as two accounts, never use each other's session.
// m: 0 not a maintainer, 1 a maintainer (may read and delete their own review, not post), 2 could not be checked now,
// 3 GitHub answered 404 for the listed repository (private, gone or moved: its maintainers cannot be told apart).
export type Session = { u: number; l: string; s: string; m: 0 | 1 | 2 | 3; a: number; i: string; exp: number };
export const SID = /^[A-Za-z0-9_-]{16,64}$/;
export async function openSession(secret: string, req: Request, sid: unknown, now = Date.now()): Promise<Session | null> {
  if (typeof sid !== "string" || !SID.test(sid)) return null;
  const raw = (req.headers.get("cookie") ?? "").split(/;\s*/).map((c) => c.split("=")).find(([k]) => k === COOKIE + "_" + sid)?.[1];
  const b = await unsign(secret, "review-session", raw, now);
  if (!b || typeof b.u !== "number" || typeof b.l !== "string" || !isSubject(b.s) || typeof b.a !== "number" || b.i !== sid) return null;
  return b as unknown as Session;
}
export const sessionCookie = (sid: string, tok: string) => `${COOKIE}_${sid}=${tok}; Path=/review; Max-Age=${SESSION_S}; HttpOnly; Secure; SameSite=Lax`;

/** What the callback learns about the signed-in account for this subject, with the token it then gives back. */
export async function account(d: Deps, subject: string, sid: string, token: string, now = Date.now()): Promise<Session | null> {
  const me = await gh(d, "/user", token);
  const id = me.body?.id, login = me.body?.login, made = Date.parse(String(me.body?.created_at ?? ""));
  if (me.status !== 200 || !Number.isInteger(id) || id <= 0 || typeof login !== "string" || !Number.isFinite(made)) return null;
  const m = await maintains(d, subject, id, login, token);
  return { u: id, l: login, s: subject, m: m === "yes" ? 1 : m === "no" ? 0 : m === "repo" ? 3 : 2, a: Math.floor(made / 1000), i: sid, exp: Math.floor(now / 1000) + SESSION_S };
}

/** Maintainer of this server, as far as the sign-in can tell: an active claim by this account, the user of an
 * io.github.<user> namespace, the owner of the listed repository, or anyone GitHub says can push to it. "unknown" when
 * the Registry or the repository could not be read now: the page then asks to try again rather than letting it pass. */
export async function maintains(d: Deps, subject: string, id: number, login: string, token: string): Promise<"yes" | "no" | "unknown" | "repo"> {
  if (!subject.startsWith("server:")) return "no";
  const name = subject.slice("server:".length), me = login.toLowerCase();
  if ((githubNamespace(name) ?? "").toLowerCase() === me) return "yes";
  let c: { owner_id: number | null } | null;
  try { c = await d.db.prepare("SELECT owner_id FROM claims WHERE name = ?1 AND status = 'active'").bind(name).first<{ owner_id: number | null }>(); } catch { return "unknown"; }
  if (c && c.owner_id === id) return "yes";
  const e = await registryEntry(d, name);
  if (e === "unknown") return "unknown";
  if (!e || !e.repo) return "no"; // no repository listed: nothing more to check
  if (e.repo.owner.toLowerCase() === me) return "yes";
  const r = await gh(d, `/repos/${encodeURIComponent(e.repo.owner)}/${encodeURIComponent(e.repo.repo)}`, token);
  if (r.status === 404) return "repo"; // 404: private, deleted or moved; who maintains it cannot be read
  const p = r.status === 200 ? r.body?.permissions : null;
  if (!p || typeof p !== "object") return "unknown";
  return p.admin === true || p.maintain === true || p.push === true ? "yes" : "no";
}

// ------------------------------------------------------------------ the table
export interface Row { subject: string; gh_id: number; login: string; rating: Rating | null; text: string | null; created: string; updated: string; version: number; deleted: number; hidden: number; rid: string | null }
const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");

export async function mine(db: DB, subject: string, id: number): Promise<Row | null> {
  return db.prepare("SELECT * FROM reviews WHERE subject = ?1 AND gh_id = ?2").bind(subject, id).first<Row>();
}

export type Public = { login: string; gh_id: number; rating: Rating; text: string | null; updated: string };
export async function list(db: DB, subject: string): Promise<{ counts: Record<Rating, number>; total: number; items: Public[] }> {
  const c = await db.prepare("SELECT rating, count(*) AS n FROM reviews WHERE subject = ?1 AND deleted = 0 AND hidden = 0 GROUP BY rating").bind(subject).all<{ rating: Rating; n: number }>();
  const counts = { good: 0, ok: 0, low: 0 } as Record<Rating, number>;
  for (const r of c.results) if (r.rating in counts) counts[r.rating] = Number(r.n);
  const items = await db.prepare("SELECT login, gh_id, rating, text, updated FROM reviews WHERE subject = ?1 AND deleted = 0 AND hidden = 0 ORDER BY updated DESC, gh_id LIMIT ?2")
    .bind(subject, LIST_MAX).all<Public>();
  return { counts, total: counts.good + counts.ok + counts.low, items: items.results.map((r) => ({ login: r.login, gh_id: r.gh_id, rating: r.rating, text: r.text, updated: r.updated.slice(0, 10) })) };
}

export type WriteInput = { rating?: unknown; text?: unknown; version?: unknown; delete?: unknown; rid?: unknown };
const RID = /^[A-Za-z0-9_-]{8,64}$/;
export type WriteResult = { ok: true; review: Row | null; changed: boolean } | { ok: false; status: number; code: keyof typeof NOTES; note: Note; review?: Row | null };
const refuse = (status: number, code: keyof typeof NOTES, review?: Row | null): WriteResult => ({ ok: false, status, code, note: NOTES[code], ...(review !== undefined ? { review } : {}) });

/** Create, edit or delete the session's own review. `version` is the one the page saw: 0 when there was no row. */
/** held: a hide set by hand for this account and server (review_holds, kept outside this database); the review is then
 * saved hidden, whatever happened to this database. */
export async function write(db: DB, s: Session, input: WriteInput, now = Date.now(), held = false): Promise<WriteResult> {
  const v = input.version;
  if (typeof v !== "number" || !Number.isInteger(v) || v < 0) return refuse(409, "conflict", await mine(db, s.s, s.u));
  const at = iso(now), day = at.slice(0, 10), rid = typeof input.rid === "string" && RID.test(input.rid) ? input.rid : null;
  if (input.delete === true) {
    const r = await db.prepare("UPDATE reviews SET login = '', rating = NULL, text = NULL, deleted = 1, version = version + 1, updated = ?4, rid = ?5 WHERE subject = ?1 AND gh_id = ?2 AND version = ?3 AND deleted = 0")
      .bind(s.s, s.u, v, at, rid).run();
    const row = await mine(db, s.s, s.u);
    if (r.meta.changes) return { ok: true, review: row, changed: true };
    return row?.deleted && row.version === v ? { ok: true, review: row, changed: false } : refuse(409, "conflict", row);
  }
  if (s.m === 1) return refuse(403, "maintainer");
  if (s.m === 3) return refuse(403, "repo");
  if (s.m !== 0) return refuse(503, "unsure");
  if (now / 1000 - s.a < MIN_AGE_DAYS * 86400) return refuse(403, "young");
  const rating = typeof input.rating === "string" && (RATINGS as readonly string[]).includes(input.rating) ? input.rating as Rating : null;
  if (!rating) return refuse(400, "rating");
  const t = cleanText(input.text);
  if (!t.ok) return { ok: false, status: 400, code: t.note === NOTES.link ? "link" : "long", note: t.note };
  const cur = await mine(db, s.s, s.u);
  if ((cur?.version ?? 0) !== v) return refuse(409, "conflict", cur);
  if (cur && !cur.deleted && cur.rating === rating && cur.text === t.text) return { ok: true, review: cur, changed: false }; // nothing to write, nothing counted (the page compares content)
  // the write goes in only while both daily counts are under their caps; triggers raise them on that write alone
  const under = "coalesce((SELECT n FROM review_budget WHERE day = ?6 AND key = 'site'), 0) < ?7 AND coalesce((SELECT n FROM review_budget WHERE day = ?6 AND key = ?11), 0) < ?8"; // the key is built here: a bound number may arrive as REAL ("gh:7.0")
  const r = v === 0
    ? await db.prepare(`INSERT INTO reviews (subject, gh_id, login, rating, text, created, updated, version, deleted, hidden, rid) SELECT ?1, ?2, ?3, ?4, ?5, ?9, ?9, 1, 0, ?12, ?10 WHERE ${under} ON CONFLICT(subject, gh_id) DO NOTHING`)
      .bind(s.s, s.u, s.l, rating, t.text, day, SITE_DAY, ACCOUNT_DAY, at, rid, `gh:${s.u}`, held ? 1 : 0).run()
    : await db.prepare(`UPDATE reviews SET login = ?3, rating = ?4, text = ?5, updated = ?9, version = version + 1, deleted = 0, rid = ?10, hidden = max(hidden, ?12) WHERE subject = ?1 AND gh_id = ?2 AND version = ?13 AND ${under}`)
      .bind(s.s, s.u, s.l, rating, t.text, day, SITE_DAY, ACCOUNT_DAY, at, rid, `gh:${s.u}`, held ? 1 : 0, v).run();
  const row = await mine(db, s.s, s.u);
  if (r.meta.changes) return { ok: true, review: row, changed: true };
  if ((row?.version ?? 0) !== v) return refuse(409, "conflict", row);
  const site = await db.prepare("SELECT n FROM review_budget WHERE day = ?1 AND key = 'site'").bind(day).first<{ n: number }>();
  return refuse(429, (site?.n ?? 0) >= SITE_DAY ? "full" : "limit", row);
}

/** The account's current login, on every review it has (identity is always the numeric id). */
export async function relabel(db: DB, id: number, login: string): Promise<void> {
  await db.prepare("UPDATE reviews SET login = ?2 WHERE gh_id = ?1 AND deleted = 0 AND login <> ?2").bind(id, login).run();
}

/** Holds (review_holds, in the claim database): set before the review is hidden, lifted before it is shown again. */
export const HOLD_DAYS = 180;
export async function isHeld(claims: DB, subject: string, id: number): Promise<boolean> {
  return !!(await claims.prepare("SELECT 1 AS x FROM review_holds WHERE subject = ?1 AND gh_id = ?2").bind(subject, id).first());
}
export async function setHold(claims: DB, subject: string, id: number, on: boolean, now = Date.now()): Promise<void> {
  await (on ? claims.prepare("INSERT INTO review_holds (subject, gh_id, at) VALUES (?1, ?2, ?3) ON CONFLICT(subject, gh_id) DO UPDATE SET at = ?3").bind(subject, id, iso(now))
    : claims.prepare("DELETE FROM review_holds WHERE subject = ?1 AND gh_id = ?2").bind(subject, id)).run();
}
export async function purgeHolds(claims: DB, now = Date.now()): Promise<number> {
  return (await claims.prepare("DELETE FROM review_holds WHERE at < ?1").bind(iso(now - HOLD_DAYS * 86400_000)).run()).meta.changes;
}

/** Hide or show one review (internal entry only). The flag stays through deletes and later edits. */
export async function setHidden(db: DB, subject: string, id: number, hidden: boolean): Promise<boolean> {
  return !!(await db.prepare("UPDATE reviews SET hidden = ?3 WHERE subject = ?1 AND gh_id = ?2").bind(subject, id, hidden ? 1 : 0).run()).meta.changes;
}

/** Deleted rows go 30 days after the delete; a hidden one 180 days after its last change. A request can be at most SESSION_S old, so
 * nothing can bring a purged review back. Rows still shown are never purged. */
export const KEEP_DELETED_DAYS = 30, KEEP_HIDDEN_DAYS = 180;
export async function purge(db: DB, now = Date.now()): Promise<number> {
  const a = iso(now - KEEP_DELETED_DAYS * 86400_000), b = iso(now - KEEP_HIDDEN_DAYS * 86400_000);
  return (await db.prepare("DELETE FROM reviews WHERE deleted = 1 AND ((hidden = 0 AND updated < ?1) OR (hidden = 1 AND updated < ?2))").bind(a, b).run()).meta.changes;
}

/** The review as its author sees it. */
export const own = (r: Row | null) => r ? { rating: r.deleted ? null : r.rating, text: r.deleted ? null : r.text, version: r.version, deleted: !!r.deleted, shown: !r.deleted && !r.hidden, rid: r.rid, updated: r.updated.slice(0, 10) }
  : { rating: null, text: null, version: 0, deleted: false, shown: false, rid: null, updated: null };

/** Where a review sign-in comes back to: the server's page (an address of ours, never one from the request). */
export const pageOf = (subject: string) => subject.startsWith("server:") && NAME.test(subject.slice(7)) ? `https://synthfide.com/mcp/s/${subject.slice(7)}/` : "https://synthfide.com/mcp/";

export { sign };
