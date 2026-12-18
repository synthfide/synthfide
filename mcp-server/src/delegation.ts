// Delegation statements: does a domain publicly list an AI agent (by its Agent Card URL) under "delegates" in its
// /.well-known/synthfide.json, with which declared actions, and when did Synthfide first observe it and last detect a
// change? This is a public, one-sided statement by the domain. It does not authenticate a requester, does not verify
// any authorization, and Synthfide issues and holds no credential.
// 委托声明：某个域名是否在 /.well-known/synthfide.json 的 "delegates" 中公开列出某个智能体（按名片地址）及其声明的操作，
// Synthfide 何时首次观察到、最近何时检测到变化。这是域名单方面的公开声明：不验证请求方身份，不确认任何授权，不签发也不保管凭证。
//
// Rules:
// - principal is a bare public DNS name, given by the asker from a trusted source (never inferred from a company name);
//   only https://<principal>/.well-known/synthfide.json is read: no redirect, 64 KB, 5 s for the whole response.
//   No parent or child domain is read and the agent URL is never fetched.
// - Only a 200 with valid JSON and a valid "delegates" list is a list observation; only list observations replace the
//   stored list or create events. A file without "delegates" or a 404/410 is "not declared" now and records nothing;
//   any other answer is unknown and keeps the last list untouched.
// - Times are observation times: a change is detected when it is seen; when it happened is only known to lie after
//   the observation before it (previous_at).
import type { DB, Fetch } from "./claim.js";

export const RULES = "delegation-1";
export const FILE = "/.well-known/synthfide.json";
export const MAX_BYTES = 65_536;
export const TIMEOUT_MS = 5_000;
export const MAX_ENTRIES = 50;
export const MAX_ACTIONS = 20;
export const MAX_URL = 512;
export const FRESH_S = 600;            // a list observed this recently is served without reading again
export const RETRY_S = [300, 1800, 7200, 21600, 86400]; // wait after 1, 2, 3, ... failed reads in a row
export const DAILY_FETCHES = 3000;     // reads a day, for all domains (the free plan's other work keeps its room)
export const DAILY_NEW = 200;          // domains read for the first time a day
export const MONITOR_MAX = 900;        // domains re-read daily by the scheduled run
export const SCHEDULED_BATCH = 40;     // reads a scheduled run makes (the free plan allows 50 subrequests)
export const RECENT_DAYS = 7;
export const UA = "Synthfide-delegation/1 (+https://synthfide.com/agents/delegation/)";

export type Status = "declared" | "not_declared" | "unknown";
export type Reason = "action_listed" | "agent_listed" | "agent_not_listed" | "action_not_listed" | "expired" | "no_delegation_list" | "no_file"
  | "fetch_failed" | "invalid_file" | "budget_exhausted" | "retry_later";
export type EventType = "first_observed" | "added" | "modified" | "removed" | "restored";
export type Entry = { declared_actions: string[]; expires_at: string | null };
export type Entries = Record<string, Entry>;
type Note = { en: string; zh: string };

// ------------------------------------------------------------------ input
const RESERVED = /(^|\.)(localhost|local|internal|intranet|private|corp|home|lan|test|example|invalid|onion|arpa|alt)$/;
/** The canonical principal (lowercase ASCII, Punycode for IDN), or null for anything but a bare public DNS name. */
export function principalOf(input: string): string | null {
  const s = input.trim().replace(/\.$/, "");
  if (!s || s.length > 253 || /[\s/:?#@\\[\]%]/.test(s)) return null; // no scheme, port, path, user, query or fragment
  let host: string;
  try { host = new URL(`https://${s}/`).hostname; } catch { return null; }
  if (!/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$/.test(host)) return null; // also refuses IP literals
  return RESERVED.test(host) ? null : host;
}

/** The canonical Agent Card URL: absolute https, default port, no user, query or fragment; null otherwise. */
export function agentOf(input: string): string | null {
  if (typeof input !== "string" || input.length > MAX_URL) return null;
  let u: URL;
  try { u = new URL(input.trim()); } catch { return null; }
  if (u.protocol !== "https:" || u.username || u.password || u.search || u.hash || (u.port && u.port !== "443")) return null;
  if (!principalOf(u.hostname)) return null;
  return u.href;
}

export const ACTION = /^[a-z0-9][a-z0-9_.:-]{0,39}$/;
export const actionOf = (s: string): string | null => (ACTION.test(s.trim()) ? s.trim() : null);

/** RFC 3339 time with an offset (or a date, meaning the end of that UTC day) as an ISO instant; null if invalid. */
export function expiresOf(v: unknown): string | null | undefined {
  if (v == null) return null;
  if (typeof v !== "string") return undefined;
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) {
    const d = new Date(`${v}T00:00:00Z`);
    return isNaN(+d) || d.toISOString().slice(0, 10) !== v ? undefined : new Date(+d + 86_400_000).toISOString();
  }
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$/i.test(v)) return undefined;
  const d = new Date(v);
  return isNaN(+d) ? undefined : d.toISOString();
}

// ------------------------------------------------------------------ the file
/** Throws on a repeated key in any object: two readers must never see different documents. */
export function noDuplicateKeys(text: string): void {
  const stack: Set<string>[] = [], ctx: ("o" | "a")[] = [];
  let i = 0, expectKey = false;
  while (i < text.length) {
    const c = text[i];
    if (c === '"') {
      let j = i + 1;
      while (j < text.length && text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
      if (expectKey && ctx[ctx.length - 1] === "o") {
        const k = JSON.parse(text.slice(i, j + 1)) as string, seen = stack[stack.length - 1];
        if (seen.has(k)) throw new Error(`repeated key "${k}"`);
        seen.add(k); expectKey = false;
      }
      i = j + 1; continue;
    }
    if (c === "{") { stack.push(new Set()); ctx.push("o"); expectKey = true; }
    else if (c === "[") { ctx.push("a"); }
    else if (c === "}") { stack.pop(); ctx.pop(); }
    else if (c === "]") { ctx.pop(); }
    else if (c === ",") { expectKey = ctx[ctx.length - 1] === "o"; }
    i++;
  }
}

export type Parsed = { kind: "list"; entries: Entries } | { kind: "none" } | { kind: "invalid"; why: string };
/** The "delegates" list of a synthfide.json, strictly: one bad entry makes the whole file invalid. */
export function parse(text: string): Parsed {
  let doc: unknown;
  try { noDuplicateKeys(text); doc = JSON.parse(text); } catch (e) { return { kind: "invalid", why: `not valid JSON: ${(e as Error).message}`.slice(0, 120) }; }
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return { kind: "invalid", why: "the file is not a JSON object" };
  if (!("delegates" in doc)) return { kind: "none" };
  const list = (doc as { delegates: unknown }).delegates;
  if (!Array.isArray(list)) return { kind: "invalid", why: '"delegates" is not a list' };
  if (list.length > MAX_ENTRIES) return { kind: "invalid", why: `more than ${MAX_ENTRIES} delegates` };
  const entries: Entries = {};
  for (const [n, e] of list.entries()) {
    if (!e || typeof e !== "object" || Array.isArray(e)) return { kind: "invalid", why: `delegate ${n + 1} is not an object` };
    const o = e as Record<string, unknown>;
    const agent = typeof o.agent === "string" ? agentOf(o.agent) : null;
    if (!agent) return { kind: "invalid", why: `delegate ${n + 1}: "agent" must be an https Agent Card URL without query or fragment` };
    if (agent in entries) return { kind: "invalid", why: `delegate ${n + 1}: the same agent is listed twice` };
    const acts = o.declared_actions;
    if (!Array.isArray(acts) || acts.length > MAX_ACTIONS || acts.some((a) => typeof a !== "string" || !ACTION.test(a)))
      return { kind: "invalid", why: `delegate ${n + 1}: "declared_actions" must be a list of up to ${MAX_ACTIONS} words (a-z 0-9 _ . : -, up to 40 characters)` };
    const exp = expiresOf(o.expires_at);
    if (exp === undefined) return { kind: "invalid", why: `delegate ${n + 1}: "expires_at" must be an RFC 3339 time with an offset, or a date` };
    entries[agent] = { declared_actions: [...new Set(acts as string[])].sort(), expires_at: exp };
  }
  return { kind: "list", entries };
}

const canon = (v: unknown): string => JSON.stringify(v, (_k, x) => (x && typeof x === "object" && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).sort(([a], [b]) => (a < b ? -1 : 1))) : x));
export async function digest(principal: string, v: unknown): Promise<string> {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canon({ rules: RULES, principal, v })));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export type Read = { kind: "list"; entries: Entries } | { kind: "none" } | { kind: "missing"; status: number } | { kind: "error"; why: string };
/** Reads the file once, with fixed headers, no redirect, and the size and time limits over the whole response. */
export async function read(fetch: Fetch, principal: string): Promise<Read> {
  const url = `https://${principal}${FILE}`;
  const ac = new AbortController(), timer = setTimeout(() => ac.abort(), TIMEOUT_MS);
  try {
    const r = await fetch(url, { redirect: "manual", signal: ac.signal, headers: { accept: "application/json", "user-agent": UA } });
    if (r.status === 404 || r.status === 410) { await r.body?.cancel(); return { kind: "missing", status: r.status }; }
    if (r.status !== 200) { await r.body?.cancel(); return { kind: "error", why: `answered ${r.status}` }; }
    if (!r.body) return { kind: "error", why: "empty answer" };
    const reader = r.body.getReader(), parts: Uint8Array[] = [];
    const stop = new Promise<never>((_, no) => { if (ac.signal.aborted) no(new Error("timeout")); ac.signal.addEventListener("abort", () => no(new Error("timeout"))); });
    stop.catch(() => undefined);
    let n = 0;
    for (;;) {
      const { done, value } = await Promise.race([reader.read(), stop]).catch(async (e) => { await reader.cancel().catch(() => undefined); throw e; });
      if (done) break;
      n += value.byteLength;
      if (n > MAX_BYTES) { await reader.cancel(); return { kind: "error", why: `larger than ${MAX_BYTES} bytes` }; }
      parts.push(value);
    }
    const buf = new Uint8Array(n); let o = 0;
    for (const p of parts) { buf.set(p, o); o += p.byteLength; }
    let text: string;
    try { text = new TextDecoder("utf-8", { fatal: true }).decode(buf); } catch { return { kind: "error", why: "not UTF-8" }; }
    const p = parse(text);
    return p.kind === "invalid" ? { kind: "error", why: p.why } : p;
  } catch (e) {
    return { kind: "error", why: ac.signal.aborted ? `no full answer within ${TIMEOUT_MS / 1000} s` : "could not connect" };
  } finally { clearTimeout(timer); }
}

// ------------------------------------------------------------------ store
type Row = { principal: string; entries: string | null; digest: string | null; list_first_at: string | null; list_seen_at: string | null;
  state: string; state_at: string; fails: number; next_try_at: string | null; monitored_since: string | null; tok: string };
export type Ev = { principal: string; agent: string; type: EventType; detected_at: string; previous_at: string | null; before: Entry | null; after: Entry | null };

/** Events from the last list to a new list. first: the domain's first list (every agent is first_observed). */
export function diff(principal: string, prev: Entries | null, next: Entries, at: string, prevAt: string | null, removedBefore: Set<string>): Ev[] {
  const out: Ev[] = [];
  const e = (agent: string, type: EventType, before: Entry | null, after: Entry | null): Ev => ({ principal, agent, type, detected_at: at, previous_at: prevAt, before, after });
  for (const [agent, after] of Object.entries(next).sort()) {
    const before = prev?.[agent];
    if (!prev) out.push(e(agent, "first_observed", null, after));
    else if (!before) out.push(e(agent, removedBefore.has(agent) ? "restored" : "added", null, after));
    else if (canon(before) !== canon(after)) out.push(e(agent, "modified", before, after));
  }
  for (const [agent, before] of Object.entries(prev ?? {}).sort()) if (!(agent in next)) out.push(e(agent, "removed", before, null));
  return out;
}

export interface Deps { db: DB; fetch: Fetch; now?: () => number }
const iso = (ms: number) => new Date(ms).toISOString();
const tokOf = () => crypto.randomUUID();

/** Counts one read against today's budget; false when the day's budget is spent. */
async function take(db: DB, day: string, kind: "fetch" | "new", cap: number): Promise<boolean> {
  const r = await db.prepare("INSERT INTO delegation_budget (day, kind, n) VALUES (?1, ?2, 1) ON CONFLICT (day, kind) DO UPDATE SET n = n + 1 WHERE n < ?3")
    .bind(day, kind, cap).run();
  return r.meta.changes > 0;
}

export type Observation = { row: Row | null; read: Read | null; at: number; why?: "budget_exhausted" | "retry_later" };

/** Reads the domain unless its list is fresh, a retry is not due, or the budget is spent, and records what it saw. */
export async function observe(d: Deps, principal: string, opts: { force?: boolean; monitor?: boolean } = {}): Promise<Observation> {
  const now = (d.now ?? Date.now)(), at = iso(now), day = at.slice(0, 10);
  const row = await d.db.prepare("SELECT * FROM principals WHERE principal = ?1").bind(principal).first<Row>();
  if (!opts.force && row?.state === "list" && row.list_seen_at && now - Date.parse(row.list_seen_at) < FRESH_S * 1000) return { row, read: null, at: now };
  if (!opts.force && row?.next_try_at && Date.parse(row.next_try_at) > now) return { row, read: null, at: now, why: "retry_later" };
  if (!row && !(await take(d.db, day, "new", DAILY_NEW))) return { row, read: null, at: now, why: "budget_exhausted" };
  if (!(await take(d.db, day, "fetch", DAILY_FETCHES))) return { row, read: null, at: now, why: "budget_exhausted" };
  const got = await read(d.fetch, principal);
  const tok = tokOf();
  const stmts = [];
  if (got.kind === "list") {
    const dg = await digest(principal, got.entries), prev = row?.entries ? (JSON.parse(row.entries) as Entries) : null;
    const removed = new Set((await d.db.prepare("SELECT agent FROM delegation_events WHERE principal = ?1 AND type = 'removed'").bind(principal).all<{ agent: string }>()).results.map((r) => r.agent));
    const evs = prev && row?.digest === dg ? [] : diff(principal, prev, got.entries, at, row?.list_seen_at ?? null, removed);
    const monitored = row?.monitored_since ?? (opts.monitor !== false && (await d.db.prepare("SELECT count(*) AS n FROM principals WHERE monitored_since IS NOT NULL").first<{ n: number }>())!.n < MONITOR_MAX ? at : null);
    stmts.push(row
      ? d.db.prepare("UPDATE principals SET entries = ?2, digest = ?3, list_first_at = coalesce(list_first_at, ?4), list_seen_at = ?4, state = 'list', state_at = ?4, fails = 0, next_try_at = NULL, monitored_since = ?5, tok = ?6 WHERE principal = ?1 AND tok = ?7")
        .bind(principal, JSON.stringify(got.entries), dg, at, monitored, tok, row.tok)
      : d.db.prepare("INSERT INTO principals (principal, entries, digest, list_first_at, list_seen_at, state, state_at, monitored_since, tok) VALUES (?1, ?2, ?3, ?4, ?4, 'list', ?4, ?5, ?6) ON CONFLICT (principal) DO NOTHING")
        .bind(principal, JSON.stringify(got.entries), dg, at, monitored, tok));
    for (const e of evs) // written only if this observation's own row write took effect (same transaction)
      stmts.push(d.db.prepare("INSERT INTO delegation_events (principal, agent, type, detected_at, previous_at, before, after) SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7 WHERE (SELECT tok FROM principals WHERE principal = ?1) = ?8")
        .bind(e.principal, e.agent, e.type, e.detected_at, e.previous_at, e.before && JSON.stringify(e.before), e.after && JSON.stringify(e.after), tok));
  } else {
    const fails = got.kind === "error" ? (row?.fails ?? 0) + 1 : 0;
    const next = fails ? iso(now + RETRY_S[Math.min(fails, RETRY_S.length) - 1] * 1000) : null;
    stmts.push(row
      ? d.db.prepare("UPDATE principals SET state = ?2, state_at = ?3, fails = ?4, next_try_at = ?5, tok = ?6 WHERE principal = ?1 AND tok = ?7").bind(principal, got.kind, at, fails, next, tok, row.tok)
      : d.db.prepare("INSERT INTO principals (principal, state, state_at, fails, next_try_at, tok) VALUES (?1, ?2, ?3, ?4, ?5, ?6) ON CONFLICT (principal) DO NOTHING").bind(principal, got.kind, at, fails, next, tok));
  }
  await d.db.batch(stmts);
  return { row: await d.db.prepare("SELECT * FROM principals WHERE principal = ?1").bind(principal).first<Row>(), read: got, at: now };
}

// ------------------------------------------------------------------ answer
export type Answer = {
  principal: string; agent_card_url: string; action: string | null;
  status: Status; reason: Reason; declared_actions: string[] | null; expires_at: string | null;
  first_observed_at: string | null; current_version_first_observed_at: string | null; observed_at: string | null;
  change: null | { type: EventType; detected_at: string; previous_observed_at: string | null; detected_within_7d: boolean; changed_within_7d: boolean | null; affected_requested_action: boolean | null };
  monitoring_status: "daily" | "interrupted" | "on_demand" | "first_observation" | "none";
  evidence: string; evidence_type: "domain_published_statement"; relationship: "unilateral_statement"; binding: "url_only";
  request_identity_verified: false; authorization_verified: false; principal_legal_identity_verified: false;
  served_at: string; cache_age_seconds: number | null; detail?: string; rules: string; note: Note;
};

export const NOTE: Note = {
  en: "This shows only what the domain publicly lists. It does not authenticate the requester, does not verify authorization for any transaction, and does not confirm who owns the domain. Use the domain you already know for this company (contract, customer record), never one the requester gives you.",
  zh: "这里只显示该域名公开列出的内容。它不验证请求方身份，不确认任何交易已获授权，也不确认域名归谁所有。请使用你已从合同或客户档案中掌握的该公司域名，不要使用请求方自己提供的域名。",
};

export async function check(d: Deps, principalIn: string, agentIn: string, actionIn?: string | null): Promise<Answer | { error: string }> {
  const principal = principalOf(principalIn);
  if (!principal) return { error: "principal must be a bare public domain name, such as example.com (no https://, port, path or IP address)" };
  const agent = agentOf(agentIn);
  if (!agent) return { error: "agent_card_url must be an https Agent Card URL without query or fragment" };
  const action = actionIn == null || actionIn === "" ? null : actionOf(actionIn);
  if (actionIn && !action) return { error: "action must be one word: a-z 0-9 _ . : - (up to 40 characters)" };

  const ob = await observe(d, principal);
  const now = ob.at, row = ob.row;
  const evs = (await d.db.prepare("SELECT type, detected_at, previous_at, before, after FROM delegation_events WHERE principal = ?1 AND agent = ?2 ORDER BY id")
    .bind(principal, agent).all<{ type: EventType; detected_at: string; previous_at: string | null; before: string | null; after: string | null }>()).results;
  const base = {
    principal, agent_card_url: agent, action, declared_actions: null, expires_at: null,
    first_observed_at: evs.find((e) => e.type !== "removed")?.detected_at ?? null,
    current_version_first_observed_at: null as string | null,
    observed_at: null as string | null, change: null as Answer["change"],
    monitoring_status: monitoring(row, now),
    evidence: `https://${principal}${FILE}`, evidence_type: "domain_published_statement" as const, relationship: "unilateral_statement" as const, binding: "url_only" as const,
    request_identity_verified: false as const, authorization_verified: false as const, principal_legal_identity_verified: false as const,
    served_at: iso(now), cache_age_seconds: null as number | null, rules: RULES, note: NOTE,
  };
  const last = evs[evs.length - 1];
  if (last) {
    const before = last.before ? (JSON.parse(last.before) as Entry) : null, after = last.after ? (JSON.parse(last.after) as Entry) : null;
    const has = (e: Entry | null) => !!(action && e?.declared_actions.includes(action));
    base.change = {
      type: last.type, detected_at: last.detected_at, previous_observed_at: last.previous_at,
      detected_within_7d: now - Date.parse(last.detected_at) <= RECENT_DAYS * 86_400_000,
      // it happened after previous_at; only when that is also within 7 days is the change itself known to be recent
      changed_within_7d: last.type === "first_observed" || !last.previous_at ? null : now - Date.parse(last.previous_at) <= RECENT_DAYS * 86_400_000 ? true : null,
      affected_requested_action: action ? has(before) !== has(after) : null,
    };
    if (last.type !== "removed") base.current_version_first_observed_at = last.detected_at;
  }
  const out = (status: Status, reason: Reason, extra: Partial<Answer> = {}): Answer => ({ ...base, status, reason, ...extra });

  // what the domain says now: this read, or a fresh list, or nothing
  const r = ob.read;
  if (!r) {
    if (row?.state === "list" && row.list_seen_at && now - Date.parse(row.list_seen_at) < FRESH_S * 1000)
      return judge(out, JSON.parse(row.entries!) as Entries, agent, action, now, row.list_seen_at);
    return out("unknown", ob.why ?? "retry_later", { observed_at: row?.state_at ?? null, detail: ob.why === "budget_exhausted" ? "today's read budget is spent; try again tomorrow" : "the domain could not be read recently; it is retried later" });
  }
  if (r.kind === "list") return judge(out, r.entries, agent, action, now, iso(now));
  if (r.kind === "none") return out("not_declared", "no_delegation_list", { observed_at: iso(now), detail: 'the file has no "delegates" list' });
  if (r.kind === "missing") return out("not_declared", "no_file", { observed_at: iso(now), detail: `the file answered ${r.status}` });
  return out("unknown", r.why.startsWith("not valid") || r.why.includes("delegate") || r.why.includes("JSON") ? "invalid_file" : "fetch_failed", { observed_at: iso(now), detail: r.why });
}

function judge(out: (s: Status, r: Reason, x?: Partial<Answer>) => Answer, entries: Entries, agent: string, action: string | null, now: number, seen: string): Answer {
  const x = { observed_at: seen, cache_age_seconds: Math.max(0, Math.round((now - Date.parse(seen)) / 1000)) };
  const e = entries[agent];
  if (!e) return out("not_declared", "agent_not_listed", x);
  const listed = { ...x, declared_actions: e.declared_actions, expires_at: e.expires_at };
  if (e.expires_at && Date.parse(e.expires_at) <= now) return out("not_declared", "expired", listed);
  if (action && !e.declared_actions.includes(action)) return out("not_declared", "action_not_listed", listed);
  return out("declared", action ? "action_listed" : "agent_listed", listed);
}

function monitoring(row: Row | null, now: number): Answer["monitoring_status"] {
  if (!row) return "none";
  if (row.monitored_since) return row.list_seen_at && now - Date.parse(row.list_seen_at) <= 48 * 3_600_000 ? (row.list_first_at === row.list_seen_at ? "first_observation" : "daily") : "interrupted";
  return row.list_first_at === row.list_seen_at ? "first_observation" : "on_demand";
}

/** The scheduled re-read: monitored domains whose list is oldest, a batch at a time. */
export async function rescan(d: Deps, max = SCHEDULED_BATCH): Promise<number> {
  const now = (d.now ?? Date.now)(), cutoff = iso(now - 20 * 3_600_000);
  const due = (await d.db.prepare("SELECT principal FROM principals WHERE monitored_since IS NOT NULL AND (list_seen_at IS NULL OR list_seen_at < ?1) AND (next_try_at IS NULL OR next_try_at <= ?2) ORDER BY list_seen_at LIMIT ?3")
    .bind(cutoff, iso(now), max).all<{ principal: string }>()).results;
  for (const { principal } of due) await observe(d, principal, { force: true });
  return due.length;
}
