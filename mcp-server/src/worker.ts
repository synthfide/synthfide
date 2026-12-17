// Remote, no-install entry point (Cloudflare Workers): the same tools as the npm package over Streamable HTTP,
// plus plain HTTP GET endpoints for agents that cannot add an MCP server. Reads the same static data as the package.
// 免安装的远程入口（Cloudflare Workers）：与 npm 包相同的工具（Streamable HTTP），外加普通 HTTP GET 接口；读取同一份静态数据。
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { ScoreClient } from "./data.js";
import { createServer } from "./server.js";
import { checkResult, locateTarget, SERVER_VERSION } from "./tools.js";

type Env = { SYNTHFIDE_API_BASE?: string };
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "content-type, mcp-session-id, mcp-protocol-version, authorization", "access-control-allow-methods": "GET, POST, DELETE, OPTIONS", "access-control-expose-headers": "mcp-session-id" };
const SITE = "https://synthfide.com/mcp/";

// One client per isolate: its cache serves every request this isolate handles. Data is also kept in the edge cache.
let client: ScoreClient | undefined;
const edgeFetch = (u: string, init?: RequestInit) => fetch(u, { ...init, cf: { cacheTtl: 600, cacheEverything: true } } as RequestInit);
function scores(env: Env) { return (client ??= new ScoreClient(env.SYNTHFIDE_API_BASE || undefined, edgeFetch)); }

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": status === 200 ? "public, max-age=300" : "no-store", ...CORS } });

function about(origin: string) {
  return {
    name: "Synthfide MCP Transparency Score", version: SERVER_VERSION,
    mcp: `${origin}/mcp`,
    check: `${origin}/check?target=<Registry name, install command, package, GitHub URL or remote URL>&lang=en|zh`,
    search: `${origin}/search?q=<words>&limit=10`,
    docs: SITE, npm: "synthfide-mcp",
    note: "Free, no sign-up, read-only. The score measures public, verifiable project information; it is not a security audit.",
  };
}

export async function handle(req: Request, env: Env = {}): Promise<Response> {
  const url = new URL(req.url), path = url.pathname.replace(/\/+$/, "") || "/";
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  try {
    if (path === "/mcp") {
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
      const target = (url.searchParams.get("target") ?? url.searchParams.get("q") ?? "").trim();
      if (target.length < 2 || target.length > 300) return json({ error: "target is required: a Registry name, install command, package, GitHub URL or remote URL (2 to 300 characters)" }, 400);
      return json(checkResult(scores(env), await locateTarget(scores(env), target), lang).structuredContent);
    }
    if (path === "/search") {
      const q = (url.searchParams.get("q") ?? "").trim(), limit = Math.max(1, Math.min(50, Number(url.searchParams.get("limit")) || 10));
      if (!q || q.length > 200) return json({ error: "q is required (1 to 200 characters)" }, 400);
      const hits = await scores(env).searchWords(q, limit);
      return json({ query: q, results: hits.map((h) => ({ name: h.name, score: h.score })), more: `${url.origin}/check?target=<name>` });
    }
    if (path === "/" || path === "/health") return json(about(url.origin));
    return json({ error: "not found", ...about(url.origin) }, 404);
  } catch (e) {
    return json({ error: "temporarily unavailable", detail: (e as Error).message }, 503);
  }
}

export default { fetch: (req: Request, env: Env) => handle(req, env) };
