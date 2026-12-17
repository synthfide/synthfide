// Remote, no-install entry point (Cloudflare Workers): the same tools as the npm package over Streamable HTTP,
// plus plain HTTP GET endpoints for agents that cannot add an MCP server. Reads the same static data as the package.
// 免安装的远程入口（Cloudflare Workers）：与 npm 包相同的工具（Streamable HTTP），外加普通 HTTP GET 接口；读取同一份静态数据。
import { AsyncLocalStorage } from "node:async_hooks";
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { NotFound, ScoreClient } from "./data.js";
import { createServer } from "./server.js";
import { checkResult, locateTarget, SERVER_VERSION } from "./tools.js";
import { trimWs } from "./lookup.js";

type Env = { SYNTHFIDE_API_BASE?: string; ASSETS?: { fetch: (req: Request) => Promise<Response> }; LIMITER?: { limit: (o: { key: string }) => Promise<{ success: boolean }> } };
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
    note: "Free, no sign-up, read-only. The score measures public, verifiable project information; it is not a security audit.",
  };
}

export function handle(request: Request, env: Env = {}): Promise<Response> {
  return reads.run({ n: 0 }, () => answer(request, env));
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
      await createServer(scores(env)).connect(transport);
      const res = await transport.handleRequest(req);
      const h = new Headers(res.headers); for (const [k, v] of Object.entries(CORS)) h.set(k, v);
      return new Response(res.body, { status: res.status, headers: h });
    }
    if (req.method !== "GET" && req.method !== "HEAD") return json({ error: "method not allowed" }, 405);
    const lang = url.searchParams.get("lang") === "zh" ? "zh" : "en";
    if (path === "/check") {
      const target = trimWs(url.searchParams.get("target") ?? url.searchParams.get("q") ?? "");
      if (target.length < 2 || target.length > 4096) return json({ error: "target is required: a Registry name, install command, package, GitHub URL or remote URL (2 to 4096 characters)" }, 400);
      return json(checkResult(scores(env), await locateTarget(scores(env), target), lang).structuredContent);
    }
    if (path === "/search") {
      const q = (url.searchParams.get("q") ?? "").trim(), limit = Math.max(1, Math.min(50, Number(url.searchParams.get("limit")) || 10));
      if (!q || q.length > 200) return json({ error: "q is required (1 to 200 characters)" }, 400);
      const s = scores(env); // until the lookup files are published, the index answers
      const hits = await s.searchWords(q, limit).catch(async (e) => { if (!(e instanceof NotFound)) throw e; return (await s.search(q, limit)).map((h) => ({ name: h.name, score: h.score ?? null })); });
      return json({ query: q, results: hits.map((h) => ({ name: h.name, score: h.score })), more: `${url.origin}/check?target=<name>` });
    }
    if (path === "/" || path === "/health") return json(about(url.origin));
    return json({ error: "not found", ...about(url.origin) }, 404);
  } catch { // (a plain GET reads at most 17 files, well inside the read budget)
    return json({ error: "temporarily unavailable, try again in a minute" }, 503); // internal details stay internal
  }
}

export default { fetch: (req: Request, env: Env) => handle(req, env) };
