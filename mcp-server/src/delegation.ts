// Delegation statements: does a domain publicly list an AI agent (by its Agent Card URL) under "delegates" in its
// /.well-known/synthfide.json, with which declared actions, and when did Synthfide first observe it and last detect a
// change? This is a public, one-sided statement by the domain. It does not authenticate a requester, does not verify
// any authorization, and Synthfide issues and holds no credential.
// 委托声明：某个域名是否在 /.well-known/synthfide.json 的 "delegates" 中公开列出某个智能体（按名片地址）及其声明的操作，
// Synthfide 何时首次观察到、最近何时检测到变化。这是域名单方面的公开声明：不验证请求方身份，不确认任何授权，不签发也不保管凭证。
//
// Rules:
// - principal is a bare public DNS name, given by the asker from a trusted source (never inferred from a name);
//   only https://<principal>/.well-known/synthfide.json is read: no redirect, 64 KB, 5 s for the whole response.
//   No parent or child domain is read and the agent URL is never fetched.
// - Only a 200 with valid JSON and a valid "delegates" list is a list observation; only list observations replace the
//   stored list or create events. A file without "delegates" or a 404/410 is "not declared" now and records nothing;
//   any other answer is unknown and keeps the last list untouched.
// - One read of a domain at a time, at most READS_PER_DOMAIN a day, at most DAILY_FETCHES reads and DAILY_NEW new
//   domains a day in all, and at most DAILY_EVENTS event rows a day: an observation whose events do not fit is not
//   recorded at all (never a list without its events).
// - Times are observation times, taken when the whole file has been read; an answer judges expiry at its own time.
//   A change is detected when it is seen; when it happened is only known to lie after the observation before it.
import type { DB, Fetch, Stmt } from "./claim.js";

export const RULES = "delegation-1";
export const FILE = "/.well-known/synthfide.json";
export const MAX_BYTES = 65_536;
export const TIMEOUT_MS = 5_000;
export const MAX_ENTRIES = 50;
export const MAX_ACTIONS = 20;
export const MAX_URL = 512;
export const FRESH_S = 600; // any observation this recent is served without reading again
export const RETRY_S = [300, 1800, 7200, 21600, 86400]; // wait after 1, 2, 3, ... failed reads in a row
export const LOCK_S = 15; // one read of a domain at a time
export const READS_PER_DOMAIN = 48; // reads of one domain a day
export const DAILY_FETCHES = 2000; // reads a day, for all domains
export const DAILY_NEW = 200; // domains read for the first time a day
export const DAILY_EVENTS = 5000; // event rows a day (each is 2 row writes with its index; D1 free plan: 100,000)
export const SCAN_EVERY_S = 20 * 3600; // a monitored domain is re-read about once a day
export const SCHEDULED_BATCH = 16; // domains a scheduled run reads: 1 + up to 3 D1 queries each (claim, event budget, record), within the free plan's 50
export const MONITOR_MAX = 250; // monitored domains: 16 an hour (384 a day) covers them daily
export const RECENT_DAYS = 7;
export const UA = "Synthfide-delegation/1 (+https://synthfide.com/agents/delegation/)";

export type Status = "declared" | "not_declared" | "unknown";
export type Reason =
  | "action_listed"
  | "agent_listed"
  | "agent_not_listed"
  | "action_not_listed"
  | "expired"
  | "no_delegation_list"
  | "no_file"
  | "fetch_failed"
  | "invalid_file"
  | "budget_exhausted"
  | "retry_later";
export type EventType = "first_observed" | "added" | "modified" | "removed" | "restored";
export type Entry = { declared_actions: string[]; expires_at: string | null };
export type Entries = Record<string, Entry>;
export type Note = { en: string; zh: string };

// ------------------------------------------------------------------ input
export const ERRORS = {
  bad_principal: {
    en: "principal must be a bare public domain name, such as example.com (no https://, port, path or IP address)",
    zh: "principal 必须是公开域名本身，例如 example.com（不要带 https://、端口、路径，也不能是 IP 地址）",
  },
  bad_agent: {
    en: "agent_card_url must be an https Agent Card URL without query or fragment",
    zh: "agent_card_url 必须是 https 智能体名片地址，不能带查询参数（?）或片段（#）",
  },
  bad_action: {
    en: "action must be one word: a-z 0-9 _ . : - (up to 40 characters)",
    zh: "action 必须是一个词，只能用 a-z 0-9 _ . : -（最多 40 个字符）",
  },
  repeated: {
    en: "give each of principal, agent and action at most once",
    zh: "principal、agent、action 每个参数最多给一次",
  },
  unavailable: {
    en: "delegation statements cannot be checked right now; try again later",
    zh: "现在无法查询委托声明，请稍后再试",
  },
  too_many: { en: "too many requests; try again in a minute", zh: "请求太频繁，请一分钟后再试" },
} satisfies Record<string, Note>;
export type ErrorCode = keyof typeof ERRORS;
export type Refusal = { error: ErrorCode; message: Note };
const refuse = (c: ErrorCode): Refusal => ({ error: c, message: ERRORS[c] });

const RESERVED = /(^|\.)(localhost|local|internal|intranet|private|corp|home|lan|test|example|invalid|onion|arpa|alt)$/;
/** The canonical principal (lowercase ASCII, Punycode for IDN), or null for anything but a bare public DNS name. */
export function principalOf(input: string): string | null {
  const s = input.trim().replace(/\.$/, "");
  if (!s || s.length > 253 || /[\s/:?#@\\[\]%]/.test(s)) return null; // no scheme, port, path, user, query or fragment
  let host: string;
  try {
    host = new URL(`https://${s}/`).hostname;
  } catch {
    return null;
  }
  if (!/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$/.test(host))
    return null; // also refuses IP literals
  return RESERVED.test(host) ? null : host;
}

/** The canonical Agent Card URL: absolute https, default port, no user, query or fragment (not even an empty one). */
export function agentOf(input: string): string | null {
  if (typeof input !== "string" || input.length > MAX_URL || /[?#]/.test(input)) return null;
  let u: URL;
  try {
    u = new URL(input.trim());
  } catch {
    return null;
  }
  if (u.protocol !== "https:" || u.username || u.password || u.search || u.hash || (u.port && u.port !== "443"))
    return null;
  if (!principalOf(u.hostname)) return null;
  return u.href;
}

export const ACTION = /^[a-z0-9][a-z0-9_.:-]{0,39}$/;
export const actionOf = (s: string): string | null => (ACTION.test(s.trim()) ? s.trim() : null);

/** A UTC date by calendar fields (Date.UTC maps years 0-99 to 1900-1999; setUTCFullYear does not). */
const utc = (y: number, m: number, d: number) => {
  const t = new Date(0);
  t.setUTCFullYear(y, m - 1, d);
  return t;
};
const realDate = (y: number, m: number, d: number) => m >= 1 && m <= 12 && d >= 1 && d <= utc(y, m + 1, 0).getUTCDate();
/** RFC 3339 time with an offset (or a date, meaning the end of that UTC day) as an ISO instant; undefined if invalid. */
export function expiresOf(v: unknown): string | null | undefined {
  if (v == null) return null;
  if (typeof v !== "string") return undefined;
  let m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (m) return realDate(+m[1], +m[2], +m[3]) ? utc(+m[1], +m[2], +m[3] + 1).toISOString() : undefined;
  m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,9})?(?:Z|([+-])(\d{2}):(\d{2}))$/i.exec(v);
  if (
    !m ||
    !realDate(+m[1], +m[2], +m[3]) ||
    +m[4] > 23 ||
    +m[5] > 59 ||
    +m[6] > 59 ||
    (m[9] && (+m[9] > 23 || +m[10] > 59))
  )
    return undefined;
  const d = new Date(v);
  return isNaN(+d) ? undefined : d.toISOString();
}

// ------------------------------------------------------------------ the file
/** Throws on a repeated key in any object: two readers must never see different documents. */
export function noDuplicateKeys(text: string): void {
  const stack: Set<string>[] = [],
    ctx: ("o" | "a")[] = [];
  let i = 0,
    expectKey = false;
  while (i < text.length) {
    const c = text[i];
    if (c === '"') {
      let j = i + 1;
      while (j < text.length && text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
      if (expectKey && ctx[ctx.length - 1] === "o") {
        const k = JSON.parse(text.slice(i, j + 1)) as string,
          seen = stack[stack.length - 1];
        if (seen.has(k)) throw new Error(`repeated key "${k}"`);
        seen.add(k);
        expectKey = false;
      }
      i = j + 1;
      continue;
    }
    if (c === "{") {
      stack.push(new Set());
      ctx.push("o");
      expectKey = true;
    } else if (c === "[") {
      ctx.push("a");
    } else if (c === "}") {
      stack.pop();
      ctx.pop();
    } else if (c === "]") {
      ctx.pop();
    } else if (c === ",") {
      expectKey = ctx[ctx.length - 1] === "o";
    }
    i++;
  }
}

export type Parsed = { kind: "list"; entries: Entries } | { kind: "none" } | { kind: "invalid"; why: string };
/** The "delegates" list of a synthfide.json, strictly: one bad entry makes the whole file invalid. */
export function parse(text: string): Parsed {
  let doc: unknown;
  try {
    noDuplicateKeys(text);
    doc = JSON.parse(text);
  } catch (e) {
    return { kind: "invalid", why: `not valid JSON: ${(e as Error).message}`.slice(0, 120) };
  }
  if (!doc || typeof doc !== "object" || Array.isArray(doc))
    return { kind: "invalid", why: "the file is not a JSON object" };
  if (!("delegates" in doc)) return { kind: "none" };
  const list = (doc as { delegates: unknown }).delegates;
  if (!Array.isArray(list)) return { kind: "invalid", why: '"delegates" is not a list' };
  if (list.length > MAX_ENTRIES) return { kind: "invalid", why: `more than ${MAX_ENTRIES} delegates` };
  const entries: Entries = {};
  for (const [n, e] of list.entries()) {
    if (!e || typeof e !== "object" || Array.isArray(e))
      return { kind: "invalid", why: `delegate ${n + 1} is not an object` };
    const o = e as Record<string, unknown>;
    const agent = typeof o.agent === "string" ? agentOf(o.agent) : null;
    if (!agent)
      return {
        kind: "invalid",
        why: `delegate ${n + 1}: "agent" must be an https Agent Card URL without query or fragment`,
      };
    if (agent in entries) return { kind: "invalid", why: `delegate ${n + 1}: the same agent is listed twice` };
    const acts = o.declared_actions;
    if (!Array.isArray(acts) || acts.length > MAX_ACTIONS || acts.some((a) => typeof a !== "string" || !ACTION.test(a)))
      return {
        kind: "invalid",
        why: `delegate ${n + 1}: "declared_actions" must be a list of up to ${MAX_ACTIONS} words (a-z 0-9 _ . : -, up to 40 characters)`,
      };
    const exp = expiresOf(o.expires_at);
    if (exp === undefined)
      return {
        kind: "invalid",
        why: `delegate ${n + 1}: "expires_at" must be an RFC 3339 time with an offset, or a date`,
      };
    entries[agent] = { declared_actions: [...new Set(acts as string[])].sort(), expires_at: exp };
  }
  return { kind: "list", entries };
}

const canon = (v: unknown): string =>
  JSON.stringify(v, (_k, x) =>
    x && typeof x === "object" && !Array.isArray(x)
      ? Object.fromEntries(Object.entries(x).sort(([a], [b]) => (a < b ? -1 : 1)))
      : x,
  );
export async function digest(principal: string, v: unknown): Promise<string> {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canon({ rules: RULES, principal, v })));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export type Read =
  | { kind: "list"; entries: Entries }
  | { kind: "none" }
  | { kind: "missing"; status: number }
  | { kind: "error"; why: string; invalid?: boolean };
/** Reads the file once, with fixed headers, no redirect, and the size and time limits over the whole response. */
export async function read(fetch: Fetch, principal: string): Promise<Read> {
  const url = `https://${principal}${FILE}`;
  const ac = new AbortController(),
    timer = setTimeout(() => ac.abort(), TIMEOUT_MS);
  try {
    const r = await fetch(url, {
      redirect: "manual",
      signal: ac.signal,
      headers: { accept: "application/json", "user-agent": UA },
    });
    if (r.status === 404 || r.status === 410) {
      await r.body?.cancel();
      return { kind: "missing", status: r.status };
    }
    if (r.status !== 200) {
      await r.body?.cancel();
      return { kind: "error", why: `answered ${r.status}` };
    }
    if (!r.body) return { kind: "error", why: "empty answer" };
    const reader = r.body.getReader(),
      parts: Uint8Array[] = [];
    const stop = new Promise<never>((_, no) => {
      if (ac.signal.aborted) no(new Error("timeout"));
      ac.signal.addEventListener("abort", () => no(new Error("timeout")));
    });
    stop.catch(() => undefined);
    let n = 0;
    for (;;) {
      const { done, value } = await Promise.race([reader.read(), stop]).catch(async (e) => {
        await reader.cancel().catch(() => undefined);
        throw e;
      });
      if (done) break;
      n += value.byteLength;
      if (n > MAX_BYTES) {
        await reader.cancel();
        return { kind: "error", why: `larger than ${MAX_BYTES} bytes` };
      }
      parts.push(value);
    }
    const buf = new Uint8Array(n);
    let o = 0;
    for (const p of parts) {
      buf.set(p, o);
      o += p.byteLength;
    }
    let text: string;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(buf);
    } catch {
      return { kind: "error", why: "not UTF-8", invalid: true };
    }
    const p = parse(text);
    return p.kind === "invalid" ? { kind: "error", why: p.why, invalid: true } : p;
  } catch {
    return {
      kind: "error",
      why: ac.signal.aborted ? `no full answer within ${TIMEOUT_MS / 1000} s` : "could not connect",
    };
  } finally {
    clearTimeout(timer);
  }
}

// ------------------------------------------------------------------ store
export type Row = {
  principal: string;
  entries: string | null;
  digest: string | null;
  list_first_at: string | null;
  list_seen_at: string | null;
  state: string;
  state_at: string;
  fails: number;
  next_try_at: string | null;
  monitored_since: string | null;
  next_scan_at: string | null;
  reading_until: string | null;
  reads_day: string | null;
  reads_n: number;
  tok: string;
};
export type Ev = {
  principal: string;
  agent: string;
  type: EventType;
  detected_at: string;
  previous_at: string | null;
  before: Entry | null;
  after: Entry | null;
};

/** Events from the last list to a new list. prev null: the domain's first list (every agent is first_observed).
 *  "added" becomes "restored" when stored (an earlier "removed" of the same agent exists). */
export function diff(principal: string, prev: Entries | null, next: Entries, at: string, prevAt: string | null): Ev[] {
  const out: Ev[] = [];
  const e = (agent: string, type: EventType, before: Entry | null, after: Entry | null): Ev => ({
    principal,
    agent,
    type,
    detected_at: at,
    previous_at: prevAt,
    before,
    after,
  });
  for (const [agent, after] of Object.entries(next).sort()) {
    const before = prev?.[agent];
    if (!prev) out.push(e(agent, "first_observed", null, after));
    else if (!before) out.push(e(agent, "added", null, after));
    else if (canon(before) !== canon(after)) out.push(e(agent, "modified", before, after));
  }
  for (const [agent, before] of Object.entries(prev ?? {}).sort())
    if (!(agent in next)) out.push(e(agent, "removed", before, null));
  return out;
}

export interface Deps {
  db: DB;
  fetch: Fetch;
  now?: () => number;
}
const iso = (ms: number) => new Date(ms).toISOString();
const tokOf = () => crypto.randomUUID();
const SELECT_ROW = "SELECT * FROM principals WHERE principal = ?1";

/** Adds k to today's count of a kind when it stays within cap; false when it would not. One statement. */
async function take(db: DB, day: string, kind: "fetch" | "new" | "events", cap: number, k = 1): Promise<boolean> {
  const r = await db
    .prepare(
      "INSERT INTO delegation_budget (day, kind, n) SELECT ?1, ?2, ?4 WHERE ?4 <= ?3 ON CONFLICT (day, kind) DO UPDATE SET n = n + ?4 WHERE n + ?4 <= ?3",
    )
    .bind(day, kind, cap, k)
    .run();
  return r.meta.changes > 0;
}

/** usable: row holds an observation fresh enough to answer from (this read's own write, or a fresh stored one). */
export type Observation = {
  row: Row | null;
  read: Read | null;
  usable: boolean;
  why?: "budget_exhausted" | "retry_later";
};
const freshAt = (row: Row | null, t: number) =>
  !!row && row.state !== "pending" && t - Date.parse(row.state_at) < FRESH_S * 1000;

/** The wait before the next read after an attempt that ended as `kind`. */
function nextTry(kind: Read["kind"], fails: number, now: number): string | null {
  if (kind === "error") return iso(now + RETRY_S[Math.min(fails, RETRY_S.length) - 1] * 1000);
  return kind === "list" ? null : iso(now + FRESH_S * 1000); // a missing file or list is read again after the fresh window
}

/** Reads the domain unless an observation is fresh, a retry is not due, it is being read, or a budget is spent, and
 *  records what it saw. row is what is stored afterwards (another reader's write when this one lost a race). */
export async function observe(
  d: Deps,
  principal: string,
  opts: { force?: boolean; row?: Row | null; reread?: boolean } = {},
): Promise<Observation> {
  const clock = d.now ?? Date.now,
    t0 = clock(),
    day = iso(t0).slice(0, 10),
    reread = opts.reread !== false;
  const row = opts.row !== undefined ? opts.row : await d.db.prepare(SELECT_ROW).bind(principal).first<Row>();
  if (!opts.force && freshAt(row, t0)) return { row, read: null, usable: true };
  if (!opts.force && row?.next_try_at && Date.parse(row.next_try_at) > t0)
    return { row, read: null, usable: false, why: "retry_later" };
  const lockUntil = iso(t0 + LOCK_S * 1000),
    tok = tokOf(),
    scan0 = iso(t0 + SCAN_EVERY_S * 1000);
  const used = (kind: string) => `coalesce((SELECT n FROM delegation_budget WHERE day = ?3 AND kind = '${kind}'), 0)`;
  // The claim, in one transaction: the domain's read lock, its own daily count, a read from today's budget and, for a
  // domain not yet counted today as new, a new-domain place. Every budget row moves only if this claim took the lock
  // (tok), so a refused request writes nothing and two requests never both count.
  const claim = row
    ? d.db
        .prepare(
          `UPDATE principals SET reading_until = ?2, reads_n = CASE WHEN reads_day = ?3 THEN reads_n + 1 ELSE 1 END, reads_day = ?3, tok = ?4 ` +
            `WHERE principal = ?1 AND tok = ?5 AND (reading_until IS NULL OR reading_until < ?6) AND (reads_day IS NULL OR reads_day <= ?3) AND (reads_day IS NOT ?3 OR reads_n < ?7) AND ${used("fetch")} < ?8 ` +
            `AND (state <> 'pending' OR reads_day = ?3 OR ${used("new")} < ?9)`,
        )
        .bind(principal, lockUntil, day, tok, row.tok, iso(t0), READS_PER_DOMAIN, DAILY_FETCHES, DAILY_NEW)
    : d.db
        .prepare(
          `INSERT INTO principals (principal, state, state_at, tok, reading_until, reads_day, reads_n) SELECT ?1, 'pending', ?6, ?4, ?2, ?3, 1 ` +
            `WHERE ${used("fetch")} < ?8 AND ${used("new")} < ?9 ON CONFLICT (principal) DO NOTHING`,
        )
        .bind(principal, lockUntil, day, tok, null, iso(t0), null, DAILY_FETCHES, DAILY_NEW);
  // a pending row (no observation yet) counts as a new domain once a day: the first claim of its day takes the place
  const isNew = row ? (row.state === "pending" && row.reads_day !== day ? 1 : 0) : 1;
  const bump = (kind: string, when: number) =>
    d.db
      .prepare(
        "INSERT INTO delegation_budget (day, kind, n) SELECT ?1, ?2, 1 WHERE ?3 = 1 AND (SELECT tok FROM principals WHERE principal = ?4) = ?5 " +
          "ON CONFLICT (day, kind) DO UPDATE SET n = n + 1",
      )
      .bind(day, kind, when, principal, tok);
  const got0 = (await d.db.batch([claim, bump("fetch", 1), bump("new", isNew)])) as {
    meta?: { changes?: number };
    changes?: number;
  }[];
  if (!((got0[0]?.meta?.changes ?? got0[0]?.changes ?? 0) > 0)) {
    if (!reread) return { row: null, read: null, usable: false, why: "retry_later" };
    const now = await d.db.prepare(SELECT_ROW).bind(principal).first<Row>();
    // another reader may have just recorded a fresh observation: that answers this request
    if (freshAt(now, clock())) return { row: now, read: null, usable: true };
    const busy =
      !!now &&
      ((now.reading_until != null && Date.parse(now.reading_until) > t0) ||
        (!!row && now.tok !== row.tok) ||
        (!row && now.state === "pending") ||
        (now.reads_day != null && now.reads_day > day)); // a request still on an earlier day's clock
    if (busy) return { row: now, read: null, usable: false, why: "retry_later" };
    // a placeholder left from an earlier day that cannot be read today goes away (it holds no observation); the SQL
    // itself checks that it is still that placeholder, unlocked and from before today
    if (now?.state === "pending") {
      await d.db
        .prepare(
          "DELETE FROM principals WHERE principal = ?1 AND tok = ?2 AND state = 'pending' AND (reading_until IS NULL OR reading_until < ?3) " +
            "AND (reads_day IS NULL OR reads_day < ?4)",
        )
        .bind(principal, now.tok, iso(t0), day)
        .run();
      return { row: null, read: null, usable: false, why: "budget_exhausted" };
    }
    // a domain with earlier observations keeps them (monitoring, times) while today's budget is spent
    return { row: now, read: null, usable: false, why: "budget_exhausted" };
  }
  // A read that cannot be recorded (the event budget is spent) keeps everything that happened: the domain's row and
  // its count of reads stay; only the lock is released, and a monitored domain moves to its next scan.
  const release = async (why: Observation["why"]): Promise<Observation> => {
    await d.db
      .prepare(
        "UPDATE principals SET reading_until = NULL, next_scan_at = CASE WHEN monitored_since IS NULL THEN next_scan_at ELSE ?3 END WHERE principal = ?1 AND tok = ?2",
      )
      .bind(principal, tok, scan0)
      .run();
    const now = reread ? await d.db.prepare(SELECT_ROW).bind(principal).first<Row>() : null;
    return { row: now, read: null, usable: false, why };
  };
  const got = await read(d.fetch, principal);
  const t1 = clock(),
    at = iso(t1); // the observation time: the whole file has been read
  const scan = iso(t1 + SCAN_EVERY_S * 1000),
    next = tokOf();
  // a monitored place is given in the same statement that counts the places (no race past MONITOR_MAX)
  const monitor = `CASE WHEN monitored_since IS NOT NULL THEN monitored_since WHEN (SELECT count(*) FROM principals WHERE monitored_since IS NOT NULL) < ${MONITOR_MAX} THEN ?4 ELSE NULL END`;
  const stmts: Stmt[] = [];
  if (got.kind === "list") {
    const dg = await digest(principal, got.entries),
      prev = row?.entries ? (JSON.parse(row.entries) as Entries) : null;
    const evs = prev && row?.digest === dg ? [] : diff(principal, prev, got.entries, at, row?.list_seen_at ?? null);
    if (evs.length && !(await take(d.db, at.slice(0, 10), "events", DAILY_EVENTS, evs.length)))
      return release("budget_exhausted"); // all or nothing
    stmts.push(
      d.db
        .prepare(
          `UPDATE principals SET entries = ?2, digest = ?3, list_first_at = coalesce(list_first_at, ?4), list_seen_at = ?4, state = 'list', state_at = ?4, fails = 0, next_try_at = NULL, monitored_since = ${monitor}, next_scan_at = ?5, reading_until = NULL, tok = ?6 WHERE principal = ?1 AND tok = ?7`,
        )
        .bind(principal, JSON.stringify(got.entries), dg, at, scan, next, tok),
    );
    // the day's last valid-list observation of this domain (empty lists included), for the daily ledger
    stmts.push(
      d.db
        .prepare(
          "INSERT INTO delegation_seen (principal, day, seen_at, digest) SELECT ?1, ?2, ?3, ?4 WHERE (SELECT tok FROM principals WHERE principal = ?1) = ?5 " +
            "ON CONFLICT (principal, day) DO UPDATE SET seen_at = excluded.seen_at, digest = excluded.digest",
        )
        .bind(principal, at.slice(0, 10), at, dg, next),
    );
    for (const e of evs)
      // written only if this observation's own row write took effect (same transaction)
      stmts.push(
        d.db
          .prepare(
            "INSERT INTO delegation_events (principal, agent, type, detected_at, previous_at, before, after) " +
              "SELECT ?1, ?2, CASE WHEN ?3 = 'added' AND EXISTS (SELECT 1 FROM delegation_events WHERE principal = ?1 AND agent = ?2 AND type = 'removed') THEN 'restored' ELSE ?3 END, ?4, ?5, ?6, ?7 " +
              "WHERE (SELECT tok FROM principals WHERE principal = ?1) = ?8",
          )
          .bind(
            e.principal,
            e.agent,
            e.type,
            e.detected_at,
            e.previous_at,
            e.before && JSON.stringify(e.before),
            e.after && JSON.stringify(e.after),
            next,
          ),
      );
  } else {
    const fails = got.kind === "error" ? (row?.fails ?? 0) + 1 : 0;
    const state = got.kind === "error" ? (got.invalid ? "invalid" : "error") : got.kind; // the kind of failure is kept with it
    stmts.push(
      d.db
        .prepare(
          "UPDATE principals SET state = ?2, state_at = ?3, fails = ?4, next_try_at = ?5, next_scan_at = CASE WHEN monitored_since IS NULL THEN NULL ELSE ?6 END, reading_until = NULL, tok = ?7 WHERE principal = ?1 AND tok = ?8",
        )
        .bind(principal, state, at, fails, nextTry(got.kind, fails, t1), scan, next, tok),
    );
  }
  const res = (await d.db.batch(stmts)) as { meta?: { changes?: number }; changes?: number }[];
  const applied = (res[0]?.meta?.changes ?? res[0]?.changes ?? 0) > 0;
  if (!reread) return { row: null, read: applied ? got : null, usable: false };
  // only what was stored is answered: a read that lost a race answers from the write that won, if that is fresh
  const now = await d.db.prepare(SELECT_ROW).bind(principal).first<Row>();
  return {
    row: now,
    read: applied ? got : null,
    usable: applied || freshAt(now, clock()),
    why: applied ? undefined : "retry_later",
  };
}

// ------------------------------------------------------------------ answer
export type Answer = {
  principal: string;
  agent_card_url: string;
  action: string | null;
  status: Status;
  reason: Reason;
  explanation: Note;
  declared_actions: string[] | null;
  expires_at: string | null;
  first_observed_at: string | null;
  current_version_first_observed_at: string | null;
  observed_at: string | null;
  change: null | {
    type: EventType;
    detected_at: string;
    previous_observed_at: string | null;
    detected_within_7d: boolean;
    changed_within_7d: boolean | null;
    affected_requested_action: boolean | null;
  };
  monitoring_status: "daily" | "interrupted" | "on_demand" | "first_observation" | "none";
  evidence: string;
  evidence_type: "domain_published_statement";
  relationship: "unilateral_statement";
  binding: "url_only";
  request_identity_verified: false;
  authorization_verified: false;
  principal_legal_identity_verified: false;
  served_at: string;
  cache_age_seconds: number | null;
  detail?: string;
  rules: string;
  note: Note;
};

export const NOTE: Note = {
  en: "This shows only what the domain publicly lists. It does not authenticate the requester, does not verify authorization for any transaction, and does not confirm who owns the domain. Use the website domain you already know for the party it says it acts for (a contract, a customer record or your past messages), never one the requester gives you.",
  zh: "这里只显示该域名公开列出的内容。它不验证请求方身份，不确认任何交易已获授权，也不确认域名归谁所有。请使用你已掌握的、它所说代表的那一方的网站域名（来自合同、客户档案或以往往来），不要使用请求方自己提供的域名。",
};

/** One sentence for each reason, in both languages, with the domain and action named. */
export function explain(r: Reason, p: string, act: string | null): Note {
  const a = act ? ` with the action "${act}"` : "",
    az = act ? `及操作“${act}”` : "";
  const m: Record<Reason, Note> = {
    action_listed: { en: `${p} publicly lists this agent${a}.`, zh: `${p} 公开列出了这个智能体${az}。` },
    agent_listed: { en: `${p} publicly lists this agent.`, zh: `${p} 公开列出了这个智能体。` },
    agent_not_listed: {
      en: `${p}'s delegates list does not include this agent.`,
      zh: `${p} 的 delegates 列表中没有这个智能体。`,
    },
    action_not_listed: {
      en: `${p} lists this agent, but not the action "${act}".`,
      zh: `${p} 列出了这个智能体，但没有列出操作“${act}”。`,
    },
    expired: {
      en: `${p} still lists this agent, but its listing has expired.`,
      zh: `${p} 仍列有这个智能体，但这条声明已经到期。`,
    },
    no_delegation_list: {
      en: `${p}'s synthfide.json has no delegates list.`,
      zh: `${p} 的 synthfide.json 中没有 delegates 列表。`,
    },
    no_file: { en: `${p} has no /.well-known/synthfide.json.`, zh: `${p} 没有 /.well-known/synthfide.json 文件。` },
    fetch_failed: { en: `${p}'s file could not be read just now.`, zh: `刚才无法读取 ${p} 的文件。` },
    invalid_file: {
      en: `${p}'s file is not valid, so it cannot be read as a statement.`,
      zh: `${p} 的文件格式不正确，无法作为声明读取。`,
    },
    budget_exhausted: {
      en: "Today's read limit is reached; try again tomorrow.",
      zh: "今天的读取次数已用完，请明天再试。",
    },
    retry_later: { en: `${p} could not be read just now; try again later.`, zh: `现在无法读取 ${p}，请稍后再试。` },
  };
  return m[r];
}

export async function check(
  d: Deps,
  principalIn: string,
  agentIn: string,
  actionIn?: string | null,
): Promise<Answer | Refusal> {
  const principal = principalOf(principalIn);
  if (!principal) return refuse("bad_principal");
  const agent = agentOf(agentIn);
  if (!agent) return refuse("bad_agent");
  const action = actionIn == null || actionIn === "" ? null : actionOf(actionIn);
  if (actionIn && !action) return refuse("bad_action");

  const ob = await observe(d, principal);
  const row = ob.row;
  const evs = (
    await d.db
      .prepare(
        "SELECT type, detected_at, previous_at, before, after FROM delegation_events WHERE principal = ?1 AND agent = ?2 ORDER BY id",
      )
      .bind(principal, agent)
      .all<{
        type: EventType;
        detected_at: string;
        previous_at: string | null;
        before: string | null;
        after: string | null;
      }>()
  ).results;
  const now = (d.now ?? Date.now)(); // the answer's own time, after every read: expiry, age and served_at are judged now
  const base = {
    principal,
    agent_card_url: agent,
    action,
    declared_actions: null,
    expires_at: null,
    first_observed_at: evs.find((e) => e.type !== "removed")?.detected_at ?? null,
    current_version_first_observed_at: null as string | null,
    observed_at: null as string | null,
    change: null as Answer["change"],
    monitoring_status: monitoring(row, now),
    evidence: `https://${principal}${FILE}`,
    evidence_type: "domain_published_statement" as const,
    relationship: "unilateral_statement" as const,
    binding: "url_only" as const,
    request_identity_verified: false as const,
    authorization_verified: false as const,
    principal_legal_identity_verified: false as const,
    served_at: iso(now),
    cache_age_seconds: null as number | null,
    rules: RULES,
    note: NOTE,
  };
  const last = evs[evs.length - 1];
  if (last) {
    const before = last.before ? (JSON.parse(last.before) as Entry) : null,
      after = last.after ? (JSON.parse(last.after) as Entry) : null;
    const has = (e: Entry | null) => !!(action && e?.declared_actions.includes(action));
    base.change = {
      type: last.type,
      detected_at: last.detected_at,
      previous_observed_at: last.previous_at,
      detected_within_7d: now - Date.parse(last.detected_at) <= RECENT_DAYS * 86_400_000,
      // it happened after previous_at; only when that is also within 7 days is the change itself known to be recent
      changed_within_7d:
        last.type === "first_observed" || !last.previous_at
          ? null
          : now - Date.parse(last.previous_at) <= RECENT_DAYS * 86_400_000
            ? true
            : null,
      affected_requested_action: action ? has(before) !== has(after) : null,
    };
    if (last.type !== "removed") base.current_version_first_observed_at = last.detected_at;
  }
  const out = (status: Status, reason: Reason, extra: Partial<Answer> = {}): Answer => ({
    ...base,
    status,
    reason,
    explanation: explain(reason, principal, action),
    ...extra,
  });

  // Answer only from what is stored: the stored state when it is fresh (this read, or another reader's), else unknown.
  // whether the stored observation is fresh enough was decided once, by observe (in milliseconds)
  if (!row || !ob.usable)
    return out("unknown", ob.why ?? "retry_later", {
      observed_at: row && row.state !== "pending" ? row.state_at : null,
    });
  const x = {
    observed_at: row.state_at,
    cache_age_seconds: Math.max(0, Math.floor((now - Date.parse(row.state_at)) / 1000)),
  };
  if (row.state === "list") {
    const e = (JSON.parse(row.entries!) as Entries)[agent];
    if (!e) return out("not_declared", "agent_not_listed", x);
    const listed = { ...x, declared_actions: e.declared_actions, expires_at: e.expires_at };
    if (e.expires_at && Date.parse(e.expires_at) <= now) return out("not_declared", "expired", listed);
    if (action && !e.declared_actions.includes(action)) return out("not_declared", "action_not_listed", listed);
    return out("declared", action ? "action_listed" : "agent_listed", listed);
  }
  if (row.state === "none") return out("not_declared", "no_delegation_list", x);
  if (row.state === "missing") return out("not_declared", "no_file", x);
  const err = ob.read?.kind === "error" ? ob.read : null;
  return out("unknown", row.state === "invalid" ? "invalid_file" : "fetch_failed", {
    ...x,
    ...(err ? { detail: err.why } : {}),
  });
}

function monitoring(row: Row | null, now: number): Answer["monitoring_status"] {
  if (!row?.list_first_at || !row.list_seen_at) return "none"; // no valid list ever observed
  if (row.monitored_since)
    return now - Date.parse(row.list_seen_at) <= 48 * 3_600_000
      ? row.list_first_at === row.list_seen_at
        ? "first_observation"
        : "daily"
      : "interrupted";
  return row.list_first_at === row.list_seen_at ? "first_observation" : "on_demand";
}

/** The scheduled re-read: monitored domains due soonest, a batch at a time (1 + up to 3 D1 queries a domain, no re-read). */
export async function rescan(d: Deps, max = SCHEDULED_BATCH): Promise<number> {
  const now = (d.now ?? Date.now)();
  // only domains that can be read now: not being read, and with reads left today (a domain at its daily limit is due again tomorrow)
  const due = (
    await d.db
      .prepare(
        "SELECT * FROM principals WHERE monitored_since IS NOT NULL AND (next_scan_at IS NULL OR next_scan_at <= ?1) " +
          "AND (reading_until IS NULL OR reading_until < ?1) AND (reads_day IS NOT ?3 OR reads_n < ?4) ORDER BY next_scan_at LIMIT ?2",
      )
      .bind(iso(now), max, iso(now).slice(0, 10), READS_PER_DOMAIN)
      .all<Row>()
  ).results;
  for (const row of due) await observe(d, row.principal, { force: true, row, reread: false });
  return due.length;
}
