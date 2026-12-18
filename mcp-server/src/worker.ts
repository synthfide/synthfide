// Remote, no-install entry point (Cloudflare Workers): the same tools as the npm package over Streamable HTTP,
// plus plain HTTP GET endpoints for agents that cannot add an MCP server. Reads the same static data as the package.
// 免安装的远程入口（Cloudflare Workers）：与 npm 包相同的工具（Streamable HTTP），外加普通 HTTP GET 接口；读取同一份静态数据。
import { AsyncLocalStorage } from "node:async_hooks";
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { NotFound, ScoreClient } from "./data.js";
import { createServer } from "./server.js";
import { checkResult, locateTarget, serverSubject, SERVER_VERSION, withTicket } from "./tools.js";
import { d1Store, issue, network, record, type D1, type Input as OutcomeInput, type Keys } from "./outcome.js";
import { trimWs } from "./lookup.js";
import { check as delegationCheck, ERRORS as DELEGATION_ERRORS, rescan, type Deps as DelegationDeps, type ErrorCode } from "./delegation.js";
import type { DB } from "./claim.js";
import { claimRoutes, deps as claimDeps, type ClaimEnv } from "./claimhttp.js";
import { start as claimStart, verifyClaim } from "./claim.js";
import { INTENTS, status as feedbackStatus, submit, type Input, type Signal, type Store } from "./feedback.js";
import { classify, clientInfoName, counted, sessionClient, sessionToken, visitor, type Client } from "./visits.js";
import { dashboard } from "./stats.js";

type Limiter = { limit: (o: { key: string }) => Promise<{ success: boolean }> };
type Env = { SYNTHFIDE_API_BASE?: string; ASSETS?: { fetch: (req: Request) => Promise<Response> }; LIMITER?: Limiter; FEEDBACK_LIMITER?: Limiter; FEEDBACK?: Store;
  OUTCOMES?: D1; OUTCOME_LIMITER?: Limiter; OUTCOME_SECRET?: string; OUTCOME_SECRET_PREVIOUS?: string; OUTCOME_SOURCE_SECRET?: string; DELEGATION_LIMITER?: Limiter; STATS_KEY_SHA256?: string } & ClaimEnv;
type Ctx = { waitUntil: (p: Promise<unknown>) => void };
const LOOKUP = "https://lookup.assets/data"; // read from this Worker's own static assets (published as /data/...)
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "content-type, mcp-session-id, mcp-protocol-version, authorization", "access-control-allow-methods": "GET, POST, DELETE, OPTIONS", "access-control-expose-headers": "mcp-session-id" };
const SITE = "https://synthfide.com/mcp/";

// Cloudflare's free plan allows 50 subrequests per invocation. Every read this invocation makes is counted, static asset
// reads included, and the call stops with a clear message before the limit rather than failing halfway.
export const MAX_READS = 45;
const reads = new AsyncLocalStorage<{ n: number }>();
export class TooManyReads extends Error { constructor() { super("this call needs too many lookups at once; ask about fewer servers per call"); } }

// One client per isolate: its cache serves every request this isolate handles. Data is also kept in the edge cache.
let client: ScoreClient | undefined;
function scores(env: Env) {
  const get = (u: string, init?: RequestInit) => {
    const r = reads.getStore();
    if (r && ++r.n > MAX_READS) return Promise.reject(new TooManyReads());
    return read(u, init);
  };
  const read = (u: string, init?: RequestInit) => u.startsWith(LOOKUP + "/") && env.ASSETS
    ? env.ASSETS.fetch(new Request("https://assets.local" + u.slice("https://lookup.assets".length)))
    : fetch(u, { ...init, cf: { cacheTtl: 600, cacheEverything: true } } as RequestInit);
  return (client ??= new ScoreClient(env.SYNTHFIDE_API_BASE || undefined, get, undefined, env.ASSETS ? LOOKUP : undefined));
}

// Delegation statements live in the same D1 database as usage reports and claims (schema.sql).
const delegationDeps = (env: Env): DelegationDeps | null => (env.OUTCOMES ? { db: env.OUTCOMES as unknown as DB, fetch: (u, i) => fetch(u, i) } : null);
async function delegation(env: Env, from: Origin, principal: string, agent: string, action?: string | null): Promise<Awaited<ReturnType<typeof delegationCheck>> | { error: ErrorCode; status: number }> {
  const d = delegationDeps(env);
  if (!d || !env.DELEGATION_LIMITER) return { error: "unavailable", status: 503 };
  const ok = await env.DELEGATION_LIMITER.limit({ key: from.net }).then((r) => r.success, () => false); // fails closed: each call may read another site
  if (!ok) return { error: "too_many", status: 429 };
  return delegationCheck(d, principal, agent, action);
}
const refused = (code: ErrorCode, status: number) => json({ error: code, message: DELEGATION_ERRORS[code] }, status);

// no-store: an answer echoes the (redacted) query, which no shared cache should keep
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...CORS } });
const MAX_BODY = 64_000;

function about(origin: string) {
  return {
    name: "Synthfide MCP Transparency Score", version: SERVER_VERSION,
    mcp: `${origin}/mcp`,
    check: `${origin}/check?target=<Registry name, install command, package, GitHub URL or remote URL>&lang=en|zh`,
    search: `${origin}/search?q=<words>&limit=10`,
    data: `${origin}/data/find/<shard>.json, ${origin}/data/words/<shard>.json (static lookup files)`,
    docs: SITE, npm: "synthfide-mcp",
    delegation: `${origin}/delegation?principal=<the company's domain you already know>&agent=<Agent Card URL>&action=<optional action>: whether the domain publicly lists that agent (a public statement, not an authorization)`,
    outcome: `POST ${origin}/outcome with JSON {"ticket": "<report.ticket from /check or check_mcp>", "outcome": "worked|partly|failed", "stage": "install|connect|auth|call|result", "problem": "..."}, after you have used the server or agent`,
    feedback: `POST ${origin}/feedback with JSON {"message": "...", "kind": "broken|missing|confusing|idea|helpful|other"}; status: ${origin}/feedback/status?ref=<ref>`,
    note: "Free, no sign-up. Lookups are read-only; /feedback and the submit_feedback tool accept optional product feedback. The score measures public, verifiable project information; it is not a security audit.",
  };
}

// Usage counts: kept in memory by each isolate and written as one small batch at most every 30 minutes, so the free
// plan's daily write allowance is never at risk. Only tool, intent, outcome, a latency band and the kind of client
// (visits.ts: a few fixed words from the User-Agent or the MCP client's name) are counted; no query text, name,
// address or other client detail. For returning users each day of a batch also holds keyed hashes of the networks that
// made a counted call (visits.ts). Every call is filed under the UTC day it arrived. A day's data has a fixed end, the
// end of the 8th day after it: the store deletes it then, and this isolate drops it from memory (dropExpired), so no
// hash is kept longer than 9 days, whatever happens. Counts are approximate: a batch held by an isolate that is shut
// down is lost.
const FLUSH_MS = 30 * 60_000;
const SEEN_MAX = 5000; // network hashes held for one day by one isolate, and networks remembered between writes
export const HASH_DAYS = 9;
type DayCounts = { counts: Record<string, number>; seen: Set<string>; netFail: number };
type Batch = { id?: string; days: Record<string, DayCounts>; writeFail: number };
const newBatch = (): Batch => ({ days: {}, writeFail: 0 }); // the id is made at the first write (never at load time)
let batch = newBatch(), failed: Batch | undefined, since = Date.now(), pending = 0;
let netCache = new Map<string, string>(), cacheKey = ""; // network -> hash under one key, in memory, emptied at every write
const band = (ms: number) => (ms < 50 ? "<50ms" : ms < 300 ? "<300ms" : ms < 1000 ? "<1s" : ">=1s");
export const utcDay = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
const dayEnd = (day: string) => Date.parse(day + "T00:00:00Z") / 1000 + HASH_DAYS * 86400;
const netsOn = (env: Env) => !!env.OUTCOME_SOURCE_SECRET && env.OUTCOME_SOURCE_SECRET.length >= 32;
const dayOf = (b: Batch, day: string) => (b.days[day] ??= { counts: {}, seen: new Set(), netFail: 0 });

/** Everything one call needs to be counted, settled before the call runs: its day (when it arrived), its client, its
 * network's hash, and whether that hash should have been there but could not be made (miss). Counting itself (count)
 * is then synchronous, so a call's count, its network and any miss always land in the same batch and the same day. */
export type Visit = { day: string; client: Client; hash: string | null; miss?: boolean };
async function visit(env: Env, from: Origin, client: Client, day: string): Promise<Visit> {
  const v: Visit = { day, client, hash: null };
  if (!env.FEEDBACK || !netsOn(env) || !counted(client)) return v;
  if (from.net === "unknown") return { ...v, miss: true };
  const key = env.OUTCOME_SOURCE_SECRET!;
  if (cacheKey !== key) { netCache = new Map(); cacheKey = key; } // a new key never meets a hash made with the old one
  v.hash = netCache.get(from.net) ?? null;
  if (!v.hash) {
    v.hash = await visitor(key, from.net).catch(() => null);
    if (!v.hash) return { ...v, miss: true };
    if (netCache.size < SEEN_MAX) netCache.set(from.net, v.hash);
  }
  return v;
}
export function count(s: Signal, v: Visit | Client = "other"): void {
  const { day, client, hash, miss } = typeof v === "string" ? { day: utcDay(), client: v, hash: null, miss: false } : v;
  const d = dayOf(batch, day);
  const k = [s.tool, s.intent ?? "-", s.outcome, band(s.ms), client].join("|");
  d.counts[k] = (d.counts[k] ?? 0) + 1; pending++;
  if (s.tool === "mcp_initialize") return; // a network counts once it has made a call
  if (miss) d.netFail++;
  else if (hash) { if (d.seen.has(hash) || d.seen.size < SEEN_MAX) d.seen.add(hash); else d.netFail++; }
}
/** Adds one batch into another, within the same per-day limit; hashes past it are counted as misses. */
function merge(into: Batch, from: Batch): void {
  for (const [day, d] of Object.entries(from.days)) {
    const t = dayOf(into, day);
    for (const [k, n] of Object.entries(d.counts)) t.counts[k] = (t.counts[k] ?? 0) + n;
    for (const h of d.seen) { if (t.seen.has(h) || t.seen.size < SEEN_MAX) t.seen.add(h); else t.netFail++; }
    t.netFail += d.netFail;
  }
  into.writeFail += from.writeFail;
}
/** Drops the days whose fixed end has come (or is two minutes away): nothing of them is kept or written. */
function dropExpired(b: Batch, now = Date.now()): void {
  for (const day of Object.keys(b.days)) if (dayEnd(day) - now / 1000 <= 120) delete b.days[day];
}
export function flush(env: Env, ctx: Ctx | undefined, force = false): void {
  if (!env.FEEDBACK || !ctx || (!pending && !failed) || (!force && Date.now() - since < FLUSH_MS)) return;
  let out = batch; batch = newBatch(); since = Date.now(); pending = 0; netCache = new Map();
  if (failed) { merge(failed, out); out = failed; failed = undefined; } // same keys: a write that did land is overwritten, never counted twice
  dropExpired(out);
  out.id ??= crypto.randomUUID().slice(0, 12);
  const store = env.FEEDBACK, net = netsOn(env) ? "on" : "off", puts: Promise<void>[] = [];
  for (const [day, d] of Object.entries(out.days)) { // one write per day in the batch (two only around midnight)
    puts.push(store.put(`sig:${day}:${out.id}`, JSON.stringify({ counts: d.counts, seen: [...d.seen], net, fail: d.netFail, write_fail: out.writeFail }), { expiration: dayEnd(day) }));
  }
  if (!puts.length) return;
  ctx.waitUntil(Promise.all(puts).catch(() => { // tried again at the next write, under the same keys, and said so
    out.writeFail++;
    if (failed) merge(failed, out); else failed = out;
  }));
}
export const _signals = () => ({ batch, pending, failed }); // for tests

export function handle(request: Request, env: Env = {}, ctx?: Ctx): Promise<Response> {
  return reads.run({ n: 0 }, async () => { try { return await answer(request, env, ctx); } finally { flush(env, ctx); } });
}

const keysOf = (env: Env): Keys | undefined => (env.OUTCOME_SECRET && env.OUTCOME_SECRET.length >= 32 && env.OUTCOME_SOURCE_SECRET && env.OUTCOME_SOURCE_SECRET.length >= 32
  ? { current: env.OUTCOME_SECRET, previous: env.OUTCOME_SECRET_PREVIOUS || undefined, source: env.OUTCOME_SOURCE_SECRET } : undefined);
/** Where a request came from, read once from the request as it arrived (a rebuilt Request has no cf). */
type Origin = { net: string; asn: number | null };
const originOf = (req: Request): Origin => {
  const asn = (req as unknown as { cf?: { asn?: unknown } }).cf?.asn;
  return { net: network(req.headers.get("cf-connecting-ip")), asn: typeof asn === "number" && Number.isInteger(asn) ? asn : null };
};
const ticketer = (env: Env) => { const k = keysOf(env); return k && env.OUTCOMES ? (subject: string) => issue(k, subject) : undefined; };

/** One way in for usage reports (HTTP and the MCP tool). Stricter than feedback: a report counts toward a public
 * summary of someone else's project, so without the store, the key or a working limiter nothing is taken. */
async function takeOutcome(env: Env, from: Origin, body: OutcomeInput): Promise<{ ok: true; receipt: { en: string; zh: string } } | { ok: false; error: string; status: number }> {
  const keys = keysOf(env);
  if (!env.OUTCOMES || !keys || !env.OUTCOME_LIMITER) return { ok: false, error: "reports are not available right now; lookups still work", status: 503 };
  const ok = await env.OUTCOME_LIMITER.limit({ key: from.net }).then((r) => r.success, () => null);
  if (ok === null) return { ok: false, error: "reports are not available right now; lookups still work", status: 503 }; // a limiter fault never lets reports through
  if (!ok) return { ok: false, error: "too many reports from this network; try again in a minute", status: 429 };
  const r = await record(d1Store(env.OUTCOMES), keys, body, from.net, from.asn).catch(() => null);
  return r ?? { ok: false, error: "reports are not available right now; lookups still work", status: 503 };
}

async function outcome(req: Request, env: Env, from: Origin): Promise<Response> {
  if (req.method !== "POST") return json({ error: "send POST with a JSON body" }, 405);
  const text = await readCapped(req, 4_000);
  if (text == null) return json({ error: "request too large" }, 413);
  let body: OutcomeInput;
  try { body = JSON.parse(text); } catch { return json({ error: "send a JSON object" }, 400); }
  const r = await takeOutcome(env, from, body);
  return r.ok ? json({ recorded: true, receipt: r.receipt }, 201) : json({ error: r.error }, r.status);
}

async function feedback(req: Request, env: Env, path: string, url: URL): Promise<Response> {
  if (!env.FEEDBACK) return json({ error: "feedback is not available right now; try again later" }, 503);
  if (path === "/feedback/status") {
    if (req.method !== "GET") return json({ error: "method not allowed" }, 405);
    const refs = url.searchParams.getAll("ref").flatMap((r) => r.split(",")).map((r) => r.trim()).filter(Boolean);
    if (!refs.length || refs.length > 20) return json({ error: "ref is required (1 to 20 references)" }, 400);
    return json({ reports: await feedbackStatus(env.FEEDBACK, refs) });
  }
  if (req.method !== "POST") return json({ error: "send POST with a JSON body" }, 405);
  if (!(await reportAllowed(env, req))) return json({ error: TOO_MANY }, 429);
  const text = await readCapped(req, 16_000);
  if (text == null) return json({ error: "request too large" }, 413);
  let body: Input & { source?: unknown };
  try { body = JSON.parse(text); } catch { return json({ error: "send a JSON object" }, 400); }
  const source = body?.source === "web" ? "web" : body?.source === "agent" ? "agent" : "http";
  const r = await submit(env.FEEDBACK, body, source).catch(() => null);
  if (!r) return json({ error: "feedback is not available right now; try again later" }, 503);
  if (!r.ok) return json({ error: r.error }, 400);
  return json({ ref: r.ref, status: r.status, merged: r.merged, receipt: r.receipt, status_url: `${url.origin}/feedback/status?ref=${r.ref}` }, 201);
}

const TOO_MANY = "too many reports from this address; try again in a minute";
/** One limit for every way in (HTTP and the MCP tool): 10 reports a minute per address. */
async function reportAllowed(env: Env, req: Request): Promise<boolean> {
  if (!env.FEEDBACK_LIMITER) return true;
  return env.FEEDBACK_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then((r) => r.success, () => true);
}

/** Reads a body, stopping at the limit; null when it is larger. */
async function readCapped(req: Request, max: number): Promise<string | null> {
  if (Number(req.headers.get("content-length") ?? 0) > max) return null;
  const chunks: Uint8Array[] = []; let size = 0;
  for await (const c of (req.body ?? []) as unknown as AsyncIterable<Uint8Array>) { size += c.length; if (size > max) return null; chunks.push(c); }
  const body = new Uint8Array(size); let at = 0; for (const c of chunks) { body.set(c, at); at += c.length; }
  return new TextDecoder().decode(body);
}

async function answer(request: Request, env: Env, ctx?: Ctx): Promise<Response> {
  let req = request;
  const from = originOf(request); // before /mcp rebuilds the request
  const day = utcDay(); // a call is filed under the day it arrived
  const url = new URL(req.url), path = url.pathname.replace(/\/+$/, "") || "/";
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (env.LIMITER && path !== "/" && path !== "/health" && path !== "/claim/internal") { // the scan's own calls carry a key
    const ok = await env.LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then((r) => r.success, () => true); // a limiter fault never blocks
    if (!ok) return new Response(JSON.stringify({ error: "too many requests; try again in a minute" }), { status: 429, headers: { "content-type": "application/json; charset=utf-8", "retry-after": "60", ...CORS } });
  }
  try {
    if (path.startsWith("/stats/")) return await dashboard(env, path.slice("/stats/".length), url.searchParams.get("lang"));
    const claimed = await claimRoutes(req, env, path, url, (p) => ctx?.waitUntil(p));
    if (claimed) return claimed;
    if (path === "/feedback" || path === "/feedback/status") return await feedback(req, env, path, url);
    if (path === "/outcome") return await outcome(req, env, from);
    if (path === "/mcp") {
      const ua = req.headers.get("user-agent");
      let client = classify(ua, true), info: string | null = null;
      if (client === "mcp" && netsOn(env)) { // named at initialize, carried by the client in its session id
        client = (await sessionClient(env.OUTCOME_SOURCE_SECRET!, req.headers.get("mcp-session-id"))) ?? client;
      }
      if (req.method === "POST") { // refuse large bodies before the SDK parses them, and stop reading at the limit
        const body = await readCapped(req, MAX_BODY);
        if (body == null) return json({ error: "request too large" }, 413);
        req = new Request(req.url, { method: "POST", headers: req.headers, body });
        info = clientInfoName(body);
        if (info != null) client = classify(ua, true, info);
      }
      const v = await visit(env, from, client, day);
      const transport = new WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
      const store = env.FEEDBACK;
      await createServer(scores(env), {
        signals: (s: Signal) => count(s, v),
        ...(claimDeps(env) ? { claim: {
          start: (name: string) => claimStart(claimDeps(env)!, name, url.origin),
          verify: async (name: string, method: "file" | "dns" | "gist", gist?: string) => {
            const ok = !env.CLAIM_LIMITER || await env.CLAIM_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then((r) => r.success, () => true);
            if (!ok) throw new Error("too many requests; try again in a minute");
            return verifyClaim(claimDeps(env)!, name, method, "mcp", { gist });
          },
        } } : {}),
        ticket: ticketer(env),
        ...(delegationDeps(env) ? { delegation: async (pr: string, ag: string, ac?: string) => {
          const r = await delegation(env, from, pr, ag, ac);
          if ("status" in r && typeof r.status === "number") throw new Error(r.error); // the tool turns the code into the caller's language
          return r as Awaited<ReturnType<typeof delegationCheck>>;
        } } : {}),
        ...(env.OUTCOMES && keysOf(env) ? { outcome: async (i: OutcomeInput) => {
          const r = await takeOutcome(env, from, i);
          if (!r.ok) throw new Error(r.error);
          return r;
        } } : {}),
        ...(store ? { feedback: async (i: Input) => {
          if (!(await reportAllowed(env, req))) throw new Error(TOO_MANY);
          const r = await submit(store, i, "agent").catch(() => null);
          if (!r) throw new Error("feedback is not available right now; try again later");
          if (!r.ok) throw new Error(r.error);
          return r;
        } } : {}),
      }).connect(transport);
      const res = await transport.handleRequest(req);
      const h = new Headers(res.headers);
      if (info != null && res.ok && await initialized(res.clone())) { // counted only once the SDK accepted it
        count({ tool: "mcp_initialize", outcome: "ok", ms: 0 }, v);
        // the client's kind rides in its session id, which a client sends back with each later request (the server
        // stays stateless: any isolate reads it, nothing is stored)
        if (netsOn(env) && !h.has("mcp-session-id")) h.set("mcp-session-id", await sessionToken(env.OUTCOME_SOURCE_SECRET!, client));
      } for (const [k, v] of Object.entries(CORS)) h.set(k, v);
      return new Response(res.body, { status: res.status, headers: h });
    }
    if (req.method !== "GET" && req.method !== "HEAD") return json({ error: "method not allowed" }, 405);
    const lang = url.searchParams.get("lang") === "zh" ? "zh" : "en";
    if (path === "/check") {
      const target = trimWs(url.searchParams.get("target") ?? url.searchParams.get("q") ?? "");
      if (target.length < 2 || target.length > 4096) return json({ error: "target is required: a Registry name, install command, package, GitHub URL or remote URL (2 to 4096 characters)" }, 400);
      const v = await visit(env, from, classify(req.headers.get("user-agent"), false), day);
      const t0 = Date.now(), res = checkResult(scores(env), await locateTarget(scores(env), target), lang);
      const out = (await withTicket(res, serverSubject(res.structuredContent), ticketer(env), lang)).structuredContent;
      const st = out.status === "not_found" || out.status === "ambiguous" || out.status === "unscored" ? out.status : "ok";
      count({ tool: "http_check", ...(intentOf(url) ? { intent: intentOf(url) } : {}), outcome: st, ms: Date.now() - t0 }, v);
      return json(out);
    }
    if (path === "/delegation") {
      const p = url.searchParams;
      if (["principal", "agent", "action"].some((k) => p.getAll(k).length > 1)) return refused("repeated", 400);
      const r = await delegation(env, from, p.get("principal") ?? "", p.get("agent") ?? "", p.get("action"));
      if ("status" in r && typeof r.status === "number") return refused(r.error as ErrorCode, r.status);
      return json(r, "error" in r ? 400 : 200);
    }
    if (path === "/search") {
      const q = (url.searchParams.get("q") ?? "").trim(), limit = Math.max(1, Math.min(50, Number(url.searchParams.get("limit")) || 10));
      if (!q || q.length > 200) return json({ error: "q is required (1 to 200 characters)" }, 400);
      const s = scores(env); // until the lookup files are published, the index answers
      const v = await visit(env, from, classify(req.headers.get("user-agent"), false), day);
      const t0 = Date.now();
      const hits = await s.searchWords(q, limit).catch(async (e) => { if (!(e instanceof NotFound)) throw e; return (await s.search(q, limit)).map((h) => ({ name: h.name, score: h.score ?? null })); });
      count({ tool: "http_search", ...(intentOf(url) ? { intent: intentOf(url) } : {}), outcome: hits.length ? "ok" : "not_found", ms: Date.now() - t0 }, v);
      return json({ query: q, results: hits.map((h) => ({ name: h.name, score: h.score })), more: `${url.origin}/check?target=<name>` });
    }
    if (path === "/" || path === "/health") return json(about(url.origin));
    return json({ error: "not found", ...about(url.origin) }, 404);
  } catch { // (a plain GET reads at most 17 files, well inside the read budget)
    return json({ error: "temporarily unavailable, try again in a minute" }, 503); // internal details stay internal
  }
}

/** Whether an MCP answer accepted an initialize request (a result that names a protocol version). */
async function initialized(res: Response): Promise<boolean> {
  try {
    const b = await res.json() as unknown;
    return (Array.isArray(b) ? b : [b]).some((m) => !!m && typeof m === "object" && typeof (m as { result?: { protocolVersion?: unknown } }).result?.protocolVersion === "string");
  } catch { return false; }
}

const intentOf = (url: URL) => { const i = url.searchParams.get("intent"); return i && (INTENTS as readonly string[]).includes(i) ? i : undefined; };

export async function scheduled(env: Env): Promise<number> {
  const d = delegationDeps(env);
  return d ? rescan(d) : 0; // monitored domains re-read about once a day, a batch an hour
}
export default { fetch: (req: Request, env: Env, ctx: Ctx) => handle(req, env, ctx), scheduled: (_e: unknown, env: Env, ctx: Ctx) => ctx.waitUntil(scheduled(env)) };
