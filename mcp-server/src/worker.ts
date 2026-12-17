// Remote, no-install entry point (Cloudflare Workers): the same tools as the npm package over Streamable HTTP,
// plus plain HTTP GET endpoints for agents that cannot add an MCP server. Reads the same static data as the package.
// 免安装的远程入口（Cloudflare Workers）：与 npm 包相同的工具（Streamable HTTP），外加普通 HTTP GET 接口；读取同一份静态数据。
import { AsyncLocalStorage } from "node:async_hooks";
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { NotFound, ScoreClient } from "./data.js";
import { createServer } from "./server.js";
import { checkResult, locateTarget, SERVER_VERSION } from "./tools.js";
import { trimWs } from "./lookup.js";
import { INTENTS, publicIdentifier, status as feedbackStatus, submit, type Input, type Signal, type Store } from "./feedback.js";

type Limiter = { limit: (o: { key: string }) => Promise<{ success: boolean }> };
type Env = { SYNTHFIDE_API_BASE?: string; ASSETS?: { fetch: (req: Request) => Promise<Response> }; LIMITER?: Limiter; FEEDBACK_LIMITER?: Limiter; FEEDBACK?: Store };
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
    feedback: `POST ${origin}/feedback with JSON {"message": "...", "kind": "broken|missing|confusing|idea|helpful|other"}; status: ${origin}/feedback/status?ref=<ref>`,
    note: "Free, no sign-up. Lookups are read-only; /feedback and the submit_feedback tool accept optional product feedback. The score measures public, verifiable project information; it is not a security audit.",
  };
}

// Usage counts: kept in memory by each isolate and written as one small batch at most every 30 minutes, so the free
// plan's daily write allowance is never at risk. Only tool, intent, outcome, a latency band and public names that were
// not found are counted; no query text, address or client detail.
const FLUSH_MS = 30 * 60_000, MAX_MISSING = 200;
let batch: { counts: Record<string, number>; missing: Record<string, number> } = { counts: {}, missing: {} }, since = Date.now(), pending = 0;
const band = (ms: number) => (ms < 50 ? "<50ms" : ms < 300 ? "<300ms" : ms < 1000 ? "<1s" : ">=1s");
export function count(s: Signal): void {
  const k = [s.tool, s.intent ?? "-", s.outcome, band(s.ms)].join("|");
  batch.counts[k] = (batch.counts[k] ?? 0) + 1; pending++;
  if (s.missing && (s.missing in batch.missing || Object.keys(batch.missing).length < MAX_MISSING)) batch.missing[s.missing] = (batch.missing[s.missing] ?? 0) + 1;
}
export function flush(env: Env, ctx: Ctx | undefined, force = false): void {
  if (!env.FEEDBACK || !ctx || !pending || (!force && Date.now() - since < FLUSH_MS)) return;
  const out = batch, day = new Date().toISOString().slice(0, 10), id = crypto.randomUUID().slice(0, 12);
  batch = { counts: {}, missing: {} }; since = Date.now(); pending = 0;
  ctx.waitUntil(env.FEEDBACK.put(`sig:${day}:${id}`, JSON.stringify(out), { expirationTtl: 14 * 86400 }).catch(() => undefined)); // a lost batch only loses counts
}
export const _signals = () => ({ batch, pending }); // for tests

export function handle(request: Request, env: Env = {}, ctx?: Ctx): Promise<Response> {
  return reads.run({ n: 0 }, async () => { try { return await answer(request, env); } finally { flush(env, ctx); } });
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
  if (env.FEEDBACK_LIMITER) {
    const ok = await env.FEEDBACK_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then((r) => r.success, () => true);
    if (!ok) return json({ error: "too many reports from this address; try again in a minute" }, 429);
  }
  const text = await readCapped(req, 16_000);
  if (text == null) return json({ error: "request too large" }, 413);
  let body: Input & { source?: unknown };
  try { body = JSON.parse(text); } catch { return json({ error: "send a JSON object" }, 400); }
  const source = body?.source === "web" ? "web" : body?.source === "agent" ? "agent" : "http";
  const r = await submit(env.FEEDBACK, body, source);
  if (!r.ok) return json({ error: r.error }, 400);
  return json({ ref: r.ref, status: r.status, merged: r.merged, receipt: r.receipt, status_url: `${url.origin}/feedback/status?ref=${r.ref}` }, 201);
}

/** Reads a body, stopping at the limit; null when it is larger. */
async function readCapped(req: Request, max: number): Promise<string | null> {
  if (Number(req.headers.get("content-length") ?? 0) > max) return null;
  const chunks: Uint8Array[] = []; let size = 0;
  for await (const c of (req.body ?? []) as unknown as AsyncIterable<Uint8Array>) { size += c.length; if (size > max) return null; chunks.push(c); }
  const body = new Uint8Array(size); let at = 0; for (const c of chunks) { body.set(c, at); at += c.length; }
  return new TextDecoder().decode(body);
}

async function answer(request: Request, env: Env): Promise<Response> {
  let req = request;
  const url = new URL(req.url), path = url.pathname.replace(/\/+$/, "") || "/";
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (env.LIMITER && path !== "/" && path !== "/health") {
    const ok = await env.LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then((r) => r.success, () => true); // a limiter fault never blocks
    if (!ok) return new Response(JSON.stringify({ error: "too many requests; try again in a minute" }), { status: 429, headers: { "content-type": "application/json; charset=utf-8", "retry-after": "60", ...CORS } });
  }
  try {
    if (path === "/feedback" || path === "/feedback/status") return await feedback(req, env, path, url);
    if (path === "/mcp") {
      if (req.method === "POST") { // refuse large bodies before the SDK parses them, and stop reading at the limit
        if (Number(req.headers.get("content-length") ?? 0) > MAX_BODY) return json({ error: "request too large" }, 413);
        const chunks: Uint8Array[] = []; let size = 0;
        for await (const c of (req.body ?? []) as unknown as AsyncIterable<Uint8Array>) {
          size += c.length; if (size > MAX_BODY) return json({ error: "request too large" }, 413); chunks.push(c);
        }
        const body = new Uint8Array(size); let at = 0; for (const c of chunks) { body.set(c, at); at += c.length; }
        req = new Request(req.url, { method: "POST", headers: req.headers, body });
      }
      // Stateless: every request gets its own server and transport, so any isolate can answer any request.
      const transport = new WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
      const store = env.FEEDBACK;
      await createServer(scores(env), {
        signals: count,
        ...(store ? { feedback: async (i: Input) => { const r = await submit(store, i, "agent"); if (!r.ok) throw new Error(r.error); return r; } } : {}),
      }).connect(transport);
      const res = await transport.handleRequest(req);
      const h = new Headers(res.headers); for (const [k, v] of Object.entries(CORS)) h.set(k, v);
      return new Response(res.body, { status: res.status, headers: h });
    }
    if (req.method !== "GET" && req.method !== "HEAD") return json({ error: "method not allowed" }, 405);
    const lang = url.searchParams.get("lang") === "zh" ? "zh" : "en";
    if (path === "/check") {
      const target = trimWs(url.searchParams.get("target") ?? url.searchParams.get("q") ?? "");
      if (target.length < 2 || target.length > 4096) return json({ error: "target is required: a Registry name, install command, package, GitHub URL or remote URL (2 to 4096 characters)" }, 400);
      const t0 = Date.now(), out = checkResult(scores(env), await locateTarget(scores(env), target), lang).structuredContent;
      const st = out.status === "not_found" || out.status === "ambiguous" || out.status === "unscored" ? out.status : "ok", missing = st === "not_found" ? publicIdentifier(target) : undefined;
      count({ tool: "http_check", ...(intentOf(url) ? { intent: intentOf(url) } : {}), outcome: st, ms: Date.now() - t0, ...(missing ? { missing } : {}) });
      return json(out);
    }
    if (path === "/search") {
      const q = (url.searchParams.get("q") ?? "").trim(), limit = Math.max(1, Math.min(50, Number(url.searchParams.get("limit")) || 10));
      if (!q || q.length > 200) return json({ error: "q is required (1 to 200 characters)" }, 400);
      const s = scores(env); // until the lookup files are published, the index answers
      const t0 = Date.now();
      const hits = await s.searchWords(q, limit).catch(async (e) => { if (!(e instanceof NotFound)) throw e; return (await s.search(q, limit)).map((h) => ({ name: h.name, score: h.score ?? null })); });
      count({ tool: "http_search", ...(intentOf(url) ? { intent: intentOf(url) } : {}), outcome: hits.length ? "ok" : "not_found", ms: Date.now() - t0 });
      return json({ query: q, results: hits.map((h) => ({ name: h.name, score: h.score })), more: `${url.origin}/check?target=<name>` });
    }
    if (path === "/" || path === "/health") return json(about(url.origin));
    return json({ error: "not found", ...about(url.origin) }, 404);
  } catch { // (a plain GET reads at most 17 files, well inside the read budget)
    return json({ error: "temporarily unavailable, try again in a minute" }, 503); // internal details stay internal
  }
}

const intentOf = (url: URL) => { const i = url.searchParams.get("intent"); return i && (INTENTS as readonly string[]).includes(i) ? i : undefined; };

export default { fetch: (req: Request, env: Env, ctx: Ctx) => handle(req, env, ctx) };
