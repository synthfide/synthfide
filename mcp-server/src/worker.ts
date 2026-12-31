// Remote, no-install entry point (Cloudflare Workers): the same tools as the npm package over Streamable HTTP,
// plus plain HTTP GET endpoints for agents that cannot add an MCP server. Reads the same static data as the package.
// 免安装的远程入口（Cloudflare Workers）：与 npm 包相同的工具（Streamable HTTP），外加普通 HTTP GET 接口；读取同一份静态数据。
import { aiCatalog, CALL_PRIVACY, openapi, serverCard } from "./discovery.js";
import { claimOutcome, RateLimitedError } from "./tools.js";
import { did, parseJson } from "./identity.js";
import {
  activeLink,
  expireSites,
  history,
  historyRequest,
  legacyLinkRequest,
  observeSite,
  records,
  uploadReceipt,
  statement,
} from "./records.js";
import { identityCheck, websiteResult, type Lookup } from "./identitycheck.js";
import { AsyncLocalStorage } from "node:async_hooks";
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { NotFound, ScoreClient } from "./data.js";
import { collectStops, purgeCodes, events, gate, resourceMetadata, type Keys as HostedKeys } from "./hosted.js";
import { createServer } from "./server.js";
import { findInput } from "./find-tool.js";
import {
  AGENT_DISCLAIMER,
  checkResult,
  findResult,
  locateTarget,
  publicAgent,
  publicServer,
  serverSubject,
  SERVER_VERSION,
  withTicket,
} from "./tools.js";
import { agentResult, findAgent } from "./agentcheck.js";
import { NO_NOTE, purgeNudges } from "./retired-notes.js";
import { purgeSubmissions, queueDone, queueToScan, submitAgent, type SubmitDeps } from "./agent-queue.js";
import { validFields } from "./query-fields.js";
import type { IdentityQuery } from "./identitycheck.js";
import {
  d1Store,
  issue,
  network,
  record,
  REPORT_BODY_ERROR,
  REPORT_UNAVAILABLE,
  type D1,
  type Input as OutcomeInput,
  type Keys,
} from "./outcome.js";
import { trimWs } from "./lookup.js";
import {
  check as delegationCheck,
  ERRORS as DELEGATION_ERRORS,
  rescan,
  type Deps as DelegationDeps,
  type ErrorCode,
} from "./delegation.js";
import type { DB } from "./claim.js";
import {
  claimRoutes,
  deps as claimDeps,
  registrable as pslRegistrable,
  onlyRegistryName,
  type ClaimEnv,
} from "./claimhttp.js";
import { reviewRoutes, type ReviewEnv } from "./reviewhttp.js";
import { purge as reviewPurge } from "./review.js";
import { registryFacts, start as claimStart, verifyClaim } from "./claim.js";
import { INTENTS, REF, status as feedbackStatus, submit, type Input, type Signal, type Store } from "./feedback.js";
import { classify, clientInfoName, sessionClient, sessionToken, type Client } from "./visits.js";
import { channelOf, NUDGES, netOf, record as recordUse, rollup, type Channel } from "./usage.js";
import { PRIVATE, stats } from "./stats.js";
import { packageAt } from "./pack.js";

type Limiter = { limit: (o: { key: string }) => Promise<{ success: boolean }> };
type Env = {
  ROOMS?: { agent(token: string, input: Record<string, unknown>): Promise<Record<string, any>> };
  HOSTED?: string;
  HOSTED_KEYS?: HostedKeys;
  SYNTHFIDE_API_BASE?: string;
  ASSETS?: { fetch: (req: Request) => Promise<Response> };
  LIMITER?: Limiter;
  FEEDBACK_LIMITER?: Limiter;
  FEEDBACK?: Store;
  OUTCOMES?: D1;
  OUTCOME_LIMITER?: Limiter;
  OUTCOME_SECRET?: string;
  OUTCOME_SECRET_PREVIOUS?: string;
  OUTCOME_SOURCE_SECRET?: string;
  DELEGATION_LIMITER?: Limiter;
  BURST_LIMITER?: Limiter;
  STATS_OWNER_ID?: string;
} & ClaimEnv &
  ReviewEnv;
type Ctx = { waitUntil: (p: Promise<unknown>) => void };
const LOOKUP = "https://lookup.assets/data"; // read from this Worker's own static assets (published as /data/...)
const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "content-type, mcp-session-id, mcp-protocol-version, authorization",
  "access-control-allow-methods": "GET, POST, DELETE, OPTIONS",
  "access-control-expose-headers": "mcp-session-id, www-authenticate",
};
const SITE = "https://synthfide.com/mcp/";

// Cloudflare's free plan allows 50 subrequests per invocation. Every read this invocation makes is counted, static asset
// reads included, and the call stops with a clear message before the limit rather than failing halfway.
export const MAX_READS = 45;
const reads = new AsyncLocalStorage<{ n: number }>();
export class TooManyReads extends Error {
  constructor() {
    super("this call needs too many lookups at once; ask about fewer servers per call");
  }
}

// One client per isolate: its cache serves every request this isolate handles. Data is also kept in the edge cache.
let client: ScoreClient | undefined;
function scores(env: Env) {
  const get = (u: string, init?: RequestInit) => {
    const r = reads.getStore();
    if (r && ++r.n > MAX_READS) return Promise.reject(new TooManyReads());
    return read(u, init);
  };
  const read = (u: string, init?: RequestInit) =>
    u.startsWith(LOOKUP + "/") && env.ASSETS
      ? env.ASSETS.fetch(new Request("https://assets.local" + u.slice("https://lookup.assets".length)))
      : init?.cache === "no-store"
        ? fetch(u, init)
        : fetch(u, { ...init, cf: { cacheTtl: 600, cacheEverything: true } } as RequestInit);
  return (client ??= new ScoreClient(
    env.SYNTHFIDE_API_BASE || undefined,
    get,
    undefined,
    env.ASSETS ? LOOKUP : undefined,
    async (name) => {
      // A name that could also be a web address typed without https:// is never sent on. It is found after the next update
      // of the lookup files (529 of 111,347 names on 2026-12-30).
      if (!(await onlyRegistryName(env, name))) return undefined;
      return (await registryFacts(get, name)) ?? null;
    },
  ));
}

// Submissions live in the same D1 database (schema.sql, agent-queue.ts). Their keyed hashes use the claim secret under a
// purpose of their own.
const submitDeps = (env: Env): SubmitDeps | null =>
  env.OUTCOMES && env.CLAIM_SECRET
    ? {
        db: env.OUTCOMES as unknown as DB,
        secret: env.CLAIM_SECRET,
        registrable: (h) => pslRegistrable(env, h),
        profile: (id) => scores(env).agent(id),
      }
    : null;
async function submitted(env: Env, from: Origin, url: string) {
  const d = submitDeps(env);
  if (!d)
    return {
      error: "unavailable" as const,
      message: { en: "Submitting is not available right now. Try again later.", zh: "暂时无法提交，请稍后再试。" },
    };
  return submitAgent(d, url, from.net);
}

// Delegation statements live in the same D1 database as usage reports and claims (schema.sql).
const delegationDeps = (env: Env): DelegationDeps | null =>
  env.OUTCOMES ? { db: env.OUTCOMES as unknown as DB, fetch: (u, i) => fetch(u, i) } : null;
async function delegation(
  env: Env,
  from: Origin,
  principal: string,
  agent: string,
  action?: string | null,
): Promise<Awaited<ReturnType<typeof delegationCheck>> | { error: ErrorCode; status: number }> {
  const d = delegationDeps(env);
  if (!d || !env.DELEGATION_LIMITER) return { error: "unavailable", status: 503 };
  const ok = await env.DELEGATION_LIMITER.limit({ key: from.net }).then(
    (r) => r.success,
    () => false,
  ); // fails closed: each call may read another site
  if (!ok) return { error: "too_many", status: 429 };
  return delegationCheck(d, principal, agent, action);
}
const refused = (code: ErrorCode, status: number) => json({ error: code, message: DELEGATION_ERRORS[code] }, status);

// no-store: an answer echoes the (redacted) query, which no shared cache should keep
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...CORS },
  });
const MAX_BODY = 64_000;

/** Per-address limits, in plain words, with the ways to do bulk work that no limit applies to. */
export const LIMITS = {
  per_address:
    "40 requests in 10 seconds and 120 a minute from one address, on every path except / and /health. Approximate: they are counted per Cloudflare location.",
  when_limited:
    "HTTP 429 with Retry-After (10 or 60 seconds) and x-synthfide-limit (burst or minute). Wait that long and send the same request again; nothing is lost and nothing is held against you.",
  bulk: "For many servers at once, read the static files instead: they have no limit. Every server's score and tier: https://synthfide.com/mcp/api/index.json; one server: https://synthfide.com/mcp/api/<registry-name>.json; lookup shards: /data/find/<shard>.json and /data/words/<shard>.json on this host. compare_servers takes up to 5 servers in one call.",
};
function limitedAnswer(name: "burst" | "minute", wait: number, origin: string) {
  return {
    error: `Too many requests from your address. Wait ${wait} seconds (Retry-After) and retry. / 当前地址请求过于频繁，请等待 ${wait} 秒后重试。`,
    limit: name === "burst" ? "40 requests in 10 seconds" : "120 requests a minute",
    retry_after_seconds: wait,
    bulk: LIMITS.bulk.replace("/data/find/", `${origin}/data/find/`).replace("/data/words/", `${origin}/data/words/`),
  };
}

function about(origin: string) {
  return {
    name: "Synthfide MCP Transparency Score",
    version: SERVER_VERSION,
    mcp: `${origin}/mcp`,
    server_card: `${origin}/mcp/server-card`,
    openapi: `${origin}/openapi.json`,
    check: `${origin}/check?target=<Registry name, install command, package, GitHub URL or remote URL>&lang=en|zh`,
    find: `POST ${origin}/find {"need":"read a web page","read_only":true} · Find a tool / 按需求找工具`,
    search: `${origin}/search?q=<words>&limit=10`,
    agent: `POST ${origin}/agent {"agent":"<their number>","action":"connect","lang":"en"} returns signed records, outcomes, status and next step. 编号查询返回签名记录、结果、当前状态和下一步。GET ${origin}/agent?agent=<website or card or lookup code>&action=connect|share_data|pay&lang=en|zh returns the profile, who lists it, available contacts, status and next step. 网站查询返回档案、列出它的网站、可用联系方式、当前状态和下一步。Both accept confirmation=failed|key_only. 两种查询都可填写确认结果。`,
    submit_agent: `POST ${origin}/agents/submit with JSON {"agent_card_url": "<https Agent Card URL>"}: an agent with no profile yet is checked in the next daily scan`,
    data: `${origin}/data/find/<shard>.json, ${origin}/data/words/<shard>.json (static lookup files)`,
    docs: SITE,
    npm: "synthfide-mcp",
    delegation: `${origin}/delegation?principal=<that party's website domain you already know>&agent=<Agent Card URL>&action=<optional action>: whether the domain publicly lists that agent (a public statement, not an authorization)`,
    outcome: `Report only with separate user consent and a valid ticket from this check. Without one, skip reporting. Never request a replacement or substitute another report. Only then use POST ${origin}/outcome with report.ticket as ticket, user_agreed: true and either or both fields / 只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。满足条件时用 report.ticket 填写 ticket，带上 user_agreed: true，另填以下一项或两项。decision (installed|abandoned|switched|checking), outcome after use / 用后结果 (worked|partly|failed)`,
    reviews: `${origin}/reviews?subject=server:<Registry name>: reviews people left with a GitHub sign-in on the server's page (one per account; not part of the score)`,
    feedback: `POST ${origin}/feedback with JSON {"message": "...", "kind": "broken|missing|confusing|idea|helpful|other"}; status: ${origin}/feedback/status?ref=<ref>`,
    limits: LIMITS,
    call_records: CALL_PRIVACY,
    privacy: "https://synthfide.com/privacy/",
    note: "Free, no sign-up. Lookups are read-only; /feedback and the submit_feedback tool accept optional product feedback. The score measures public, verifiable project information; it is not a security audit.",
  };
}

// Reserve before touching KV. All isolates share D1's UTC clock. Failed operations still consume
// their reservation. A submission has at most two reads and two writes, a status request 20 reads.
async function reserve(db: D1 | undefined, kind: "submit" | "status" | "signals", units = 1): Promise<void> {
  const limit = { submit: 200, status: 1500, signals: 5000 }[kind];
  if (!db || units > limit) throw new Error("budget unavailable");
  const result = await db
    .prepare(
      `INSERT INTO feedback_budget(day, kind, n) VALUES(date('now'), ?1, ?2)
    ON CONFLICT(day, kind) DO UPDATE SET n = n + excluded.n WHERE n + excluded.n <= ?3`,
    )
    .bind(kind, units, limit)
    .run();
  if (result.meta.changes !== 1) throw new Error("daily limit");
}

// One UPSERT per batch of fixed categories. Count only the tool, intent, outcome and latency band.
// Evicted isolates and failed writes can lose counts. Neither case causes a retry or a KV write.
const FLUSH_MS = 30 * 60_000;
const band = (ms: number) => (ms < 50 ? "<50ms" : ms < 300 ? "<300ms" : ms < 1000 ? "<1s" : ">=1s");
export function signalBuffer() {
  let batches = new Map<string, Record<string, number>>(),
    since = Date.now();
  function count(s: Signal): void {
    const day = new Date().toISOString().slice(0, 10);
    const counts = batches.get(day) ?? {};
    const key = [s.tool, s.intent ?? "-", s.outcome, band(s.ms)].join("|");
    counts[key] = (counts[key] ?? 0) + 1;
    batches.set(day, counts);
  }
  async function save(db: D1, day: string, counts: Record<string, number>) {
    // Count the reservation itself too. Allowing two row writes per entry including its index
    // bounds the additional write load to 10,000 D1 rows a day.
    await reserve(db, "signals", 1 + Object.keys(counts).length);
    await db
      .prepare(
        `INSERT INTO digest_counts(day, category, n)
      SELECT ?1, key, value FROM json_each(?2) WHERE true
      ON CONFLICT(day, category) DO UPDATE SET n = n + excluded.n`,
      )
      .bind(day, JSON.stringify(counts))
      .run();
  }
  function flush(env: Env, ctx: Ctx | undefined, force = false): void {
    if (!batches.size || (!force && Date.now() - since < FLUSH_MS)) return;
    const out = batches;
    batches = new Map();
    since = Date.now();
    if (!env.OUTCOMES || !ctx) return;
    for (const [day, counts] of out) ctx.waitUntil(save(env.OUTCOMES, day, counts).catch(() => undefined));
  }
  return { count, flush, snapshot: () => Object.fromEntries(batches) };
}
export const { count, flush, snapshot: _signals } = signalBuffer();

/** Records an answered call on the private usage page (usage.ts), after the answer is sent. */
function use(
  env: Env,
  ctx: Ctx | undefined,
  client: Client,
  from: Origin,
  chan: Channel = null,
): (tool: string, outcome: string, subject?: string) => void {
  return (tool, outcome, subject) => {
    if (!env.OUTCOMES || !ctx) return;
    // a note for another agent is counted without the caller's network: who claimed it is never kept
    const net =
      outcome === "limited" || NUDGES.includes(tool)
        ? Promise.resolve(null)
        : netOf(env.OUTCOME_SOURCE_SECRET, from.net, client);
    const at = Date.now();
    try {
      ctx.waitUntil(
        net
          .then((n) => recordUse(env.OUTCOMES as unknown as DB, client, tool, outcome, n, at, chan, subject))
          .catch(() => undefined),
      );
    } catch {
      /* an unavailable execution context cannot affect the answer */
    }
  };
}

export function handle(request: Request, env: Env = {}, ctx?: Ctx): Promise<Response> {
  return reads.run({ n: 0 }, async () => {
    try {
      return privately(request, await answer(request, env, ctx));
    } finally {
      flush(env, ctx);
    }
  });
}
/** Every answer under /stats or /find, also a refusal, a limit or an error, is never stored by a cache. */
function privately(req: Request, res: Response): Response {
  if (!/^\/(stats|find)(\/|$)/.test(new URL(req.url).pathname)) return res;
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(PRIVATE)) out.headers.set(k, v);
  return out;
}

const keysOf = (env: Env): Keys | undefined =>
  env.OUTCOME_SECRET &&
  env.OUTCOME_SECRET.length >= 32 &&
  env.OUTCOME_SOURCE_SECRET &&
  env.OUTCOME_SOURCE_SECRET.length >= 32
    ? {
        current: env.OUTCOME_SECRET,
        previous: env.OUTCOME_SECRET_PREVIOUS || undefined,
        source: env.OUTCOME_SOURCE_SECRET,
      }
    : undefined;
/** Where a request came from, read once from the request as it arrived (a rebuilt Request has no cf). */
type Origin = { net: string; asn: number | null };
const originOf = (req: Request): Origin => {
  const asn = (req as unknown as { cf?: { asn?: unknown } }).cf?.asn;
  return {
    net: network(req.headers.get("cf-connecting-ip")),
    asn: typeof asn === "number" && Number.isInteger(asn) ? asn : null,
  };
};
const ticketer = (env: Env) => {
  const k = keysOf(env);
  return k && env.OUTCOMES ? (subject: string) => issue(k, subject) : undefined;
};

/** One way in for usage reports (HTTP and the MCP tool). Stricter than feedback: a report counts toward a public
 * summary of someone else's project, so without the store, the key or a working limiter nothing is taken. */
async function takeOutcome(
  env: Env,
  from: Origin,
  body: OutcomeInput,
  client: Client,
): Promise<{ ok: true; receipt: { en: string; zh: string } } | { ok: false; error: string; status: number }> {
  const keys = keysOf(env);
  const unavailable = { ok: false as const, error: REPORT_UNAVAILABLE, status: 503 };
  if (!env.OUTCOMES || !keys || !env.OUTCOME_LIMITER) return unavailable;
  const ok = await env.OUTCOME_LIMITER.limit({ key: from.net }).then(
    (r) => r.success,
    () => null,
  );
  if (ok === null) return unavailable; // a limiter fault never lets reports through
  if (!ok)
    return {
      ok: false,
      error: "Too many reports from this network. Try again in a minute. / 当前网络回报过于频繁，请一分钟后再试。",
      status: 429,
    };
  const r = await record(d1Store(env.OUTCOMES), keys, body, from.net, from.asn, Date.now(), {
    client,
    scores: scores(env),
  }).catch(() => null);
  return r ?? unavailable;
}

function requestClient(req: Request, mcp: boolean): Client {
  const client = classify(req.headers.get("user-agent"), mcp);
  const named = sessionClient(req.headers.get("mcp-session-id"));
  // Keep self and bot sessions excluded even when the user agent changes.
  return named && (named === "bot" || named === "self" || client === "mcp") ? named : client;
}

async function outcome(req: Request, env: Env, from: Origin): Promise<Response> {
  if (req.method !== "POST")
    return json({ error: "Send a POST request with a JSON body. / 请用 POST 请求提交 JSON 数据。" }, 405);
  const text = await readCapped(req, 4_000);
  if (text == null) return json({ error: "Request too large. / 请求内容过大。" }, 413);
  let body: OutcomeInput;
  try {
    body = JSON.parse(text);
  } catch {
    return json({ error: REPORT_BODY_ERROR }, 400);
  }
  const r = await takeOutcome(env, from, body, requestClient(req, false));
  return r.ok ? json({ recorded: true, receipt: r.receipt }, 201) : json({ error: r.error }, r.status);
}

const FEEDBACK_BUSY =
  "We couldn't confirm your feedback was saved. Keep your message and try again after 00:00 UTC. Lookups are still available. / 暂时无法确认反馈是否已保存。请保留内容，在下一个 UTC 00:00 后再提交。查询可继续使用。";
const STATUS_BUSY =
  "Keep your reference and check feedback status again later. / 反馈状态暂时无法读取，请保留编号，稍后再查。";

async function feedback(req: Request, env: Env, path: string, url: URL): Promise<Response> {
  if (!env.FEEDBACK) return json({ error: path === "/feedback/status" ? STATUS_BUSY : FEEDBACK_BUSY }, 503);
  if (path === "/feedback/status") {
    if (req.method !== "GET") return json({ error: "method not allowed" }, 405);
    const refs = [...new Set(url.searchParams.getAll("ref").flatMap((r) => r.split(",")))];
    if (!refs.length || refs.length > 20 || refs.some((r) => !REF.test(r)))
      return json({ error: "Enter 1 to 20 valid feedback references. / 请提供 1 到 20 个有效的反馈编号。" }, 400);
    try {
      const key = "status:" + (req.headers.get("cf-connecting-ip") ?? "unknown");
      if (env.FEEDBACK_LIMITER && !(await env.FEEDBACK_LIMITER.limit({ key })).success)
        return json(
          { error: "Too many status checks. Please try again in a minute. / 查询反馈状态过于频繁，请一分钟后再试。" },
          429,
        );
      await reserve(env.OUTCOMES, "status");
      return json({ reports: await feedbackStatus(env.FEEDBACK, refs) });
    } catch {
      return json({ error: STATUS_BUSY }, 503);
    }
  }
  if (req.method !== "POST") return json({ error: "send POST with a JSON body" }, 405);
  if (!(await reportAllowed(env, req))) return json({ error: TOO_MANY }, 429);
  const text = await readCapped(req, 16_000);
  if (text == null) return json({ error: "request too large" }, 413);
  let body: Input & { source?: unknown };
  try {
    body = JSON.parse(text);
  } catch {
    return json({ error: "send a JSON object" }, 400);
  }
  const source = body?.source === "web" ? "web" : body?.source === "agent" ? "agent" : "http";
  const r = await submit(env.FEEDBACK, body, source, new Date(), () => reserve(env.OUTCOMES, "submit")).catch(
    () => null,
  );
  if (!r) return json({ error: FEEDBACK_BUSY }, 503);
  if (!r.ok) return json({ error: r.error }, 400);
  return json(
    {
      ref: r.ref,
      status: r.status,
      merged: r.merged,
      receipt: r.receipt,
      status_url: `${url.origin}/feedback/status?ref=${r.ref}`,
    },
    201,
  );
}

const TOO_MANY = "too many reports from this address. Please wait one minute. / 当前地址反馈较多，请等一分钟再提交。";
/** One limit for every way in (HTTP and the MCP tool): 10 reports a minute per address. */
async function reportAllowed(env: Env, req: Request): Promise<boolean> {
  if (!env.FEEDBACK_LIMITER) return true;
  return env.FEEDBACK_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then(
    (r) => r.success,
    () => true,
  );
}

/** Reads a body, stopping at the limit; null when it is larger. */
async function readCapped(req: Request, max: number): Promise<string | null> {
  if (Number(req.headers.get("content-length") ?? 0) > max) return null;
  const chunks: Uint8Array[] = [];
  let size = 0;
  for await (const c of (req.body ?? []) as unknown as AsyncIterable<Uint8Array>) {
    size += c.length;
    if (size > max) return null;
    chunks.push(c);
  }
  const body = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) {
    body.set(c, at);
    at += c.length;
  }
  return new TextDecoder().decode(body);
}

const HTTP_TOOLS = new Map<string, string>([
  ["/check", "http_check"],
  ["/agent", "http_agent"],
  ["/search", "http_search"],
  ["/delegation", "http_delegation"],
  ["/agents/submit", "http_submit"],
  ["/agent/nudge", "http_nudge"],
  ["/feedback", "http_feedback"],
  ["/outcome", "http_outcome"],
  ["/claim/start", "http_claim_start"],
  ["/claim/verify", "http_claim_verify"],
]);

const NOT_RECORDED = "not_recorded";
type HttpObservation = (tool: string, outcome: string, subject?: string) => void;

// Hosted numbers are offered to everyone once HOSTED = "1" is set in worker/wrangler.toml. Until then only a client that
// sends this header, or connects to /mcp?bind, sees them, to try the live service. It is a switch for display, not a
// permission: the owner still signs in. /mcp?bind is the address for binding an app to a number, before and after that day.
const binds = (req: Request) => new URL(req.url).search === "?bind";
const preview = (env: Env, req: Request) =>
  env.HOSTED !== "1" && (req.headers.get("x-synthfide-preview") === "1" || binds(req));
const hosted = (env: Env, req: Request) =>
  (env.HOSTED === "1" || preview(env, req)) && env.OUTCOMES ? env.HOSTED_KEYS : undefined;
const lookupNumber =
  (env: Env): Lookup =>
  (query, lang, known) =>
    identityCheck(
      scores(env),
      query,
      lang,
      async (id, offset, history, card) =>
        records(env.OUTCOMES as unknown as DB, id, offset, Date.now(), history, card),
      known,
    );

async function identityRequest(req: Request, env: Env, path: string) {
  if (req.method !== "POST") return json({ error: "POST only / 请用 POST" }, 405);
  if (!env.OUTCOMES) return json({ error: "Try again later. / 请稍后再试。" }, 503);
  const text = await readCapped(req, 8192);
  if (!text) return json({ error: "Missing or too large / 内容为空或过长" }, 400);
  let body: unknown;
  try {
    body = parseJson(text);
  } catch {
    return json({ error: "Invalid format / 格式有误" }, 400);
  }
  const db = env.OUTCOMES as unknown as DB;
  if (path === "/identity/history") {
    const asked = historyRequest.safeParse(body);
    return asked.success
      ? json(await history(db, asked.data.id))
      : json({ error: "Check the number. / 请核对编号。" }, 400);
  }
  if (path === "/identity/links") {
    const result = await activeLink(db, body);
    if (result) return json(result);
    if (legacyLinkRequest.safeParse(body).success)
      return json(
        {
          error:
            "Update synthfide-mcp, then try again with the full original address. / 请更新 synthfide-mcp，再用原来的完整网址解除关联。",
        },
        400,
      );
    return json({ error: "Check the number and the full card address. / 请核对编号和完整的名片网址。" }, 400);
  }
  const result = path === "/identity" ? await statement(db, body) : await uploadReceipt(db, body);
  return result
    ? json(result === true ? { recorded: true } : result, 201)
    : json({ error: "Not saved. Check the statements, keys and version. / 未收录，请核对声明、钥匙和版本。" }, 409);
}

async function answer(request: Request, env: Env, ctx?: Ctx): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, "") || "/";
  const tool = HTTP_TOOLS.get(path);
  let result: string | undefined, subject: string | undefined;
  const observe: HttpObservation = (name, outcome, resolved) => {
    if (name === tool) {
      result = outcome;
      subject = resolved;
    }
  };
  let response: Response;
  try {
    response = await dispatch(request, env, ctx, observe);
  } catch {
    response = json({ error: "temporarily unavailable, try again in a minute" }, 503);
  }
  if (request.method === "OPTIONS") return response;
  // Public number lookups, and agent requests that never reached a lookup, stay out of usage records.
  // A POST to /agent may carry a number, so it is left out until its content is known to be a website or card lookup.
  if (result === NOT_RECORDED || (path === "/agent" && request.method === "POST" && result === undefined))
    return response;
  if (!tool && !(path === "/mcp" && response.status === 429)) return response;

  // Commit one observation only after the final response is known.
  try {
    let outcome: string;
    if (response.status === 429) outcome = "limited";
    else if (response.status >= 500) outcome = "error";
    else if (response.status === 409 || response.status === 403) outcome = "refused";
    else if (response.status === 404) outcome = "not_found";
    else if (!response.ok) outcome = "bad_input";
    else if (path === "/claim/start" || path === "/claim/verify") {
      const data = await response
        .clone()
        .json()
        .catch(() => null);
      outcome = data && typeof data === "object" ? claimOutcome(data as Record<string, unknown>) : "error";
    } else outcome = result && result !== "pending" ? result : "ok";

    const used = use(env, ctx, classify(request.headers.get("user-agent"), false), originOf(request), channelOf(url));
    used(tool ?? "mcp_request", outcome, response.ok && outcome !== "error" ? subject : undefined);
  } catch {
    /* A failed observation must not replace a valid business response. */
  }
  return response;
}

async function dispatch(request: Request, env: Env, ctx: Ctx | undefined, httpUse: HttpObservation): Promise<Response> {
  let req = request;
  const from = originOf(request); // before /mcp rebuilds the request
  const url = new URL(req.url),
    path = url.pathname.replace(/\/+$/, "") || "/";
  const reviews = path === "/reviews" || path === "/review" || path.startsWith("/review/");
  if (req.method === "OPTIONS" && !reviews) return new Response(null, { status: 204, headers: CORS }); // reviews answer with their own (credentialed) headers
  if (path !== "/" && path !== "/health" && path !== "/claim/internal" && path !== "/agents/internal") {
    // the scan's own calls carry a key
    // Two approximate limits per address: a 10-second burst limit and a per-minute limit. A limiter fault never blocks,
    // but is logged. The x-synthfide-limit header says which one answered, so the live check can tell them apart.
    const key = req.headers.get("cf-connecting-ip") ?? "unknown";
    const check = (l: Limiter | undefined, name: string) =>
      !l
        ? true
        : l.limit({ key }).then(
            (r) => r.success,
            (e) => {
              console.error(name === "burst" ? "burst failed" : "minute failed");
              return true;
            },
          );
    for (const [l, name, wait] of [
      [env.BURST_LIMITER, "burst", 10],
      [env.LIMITER, "minute", 60],
    ] as const) {
      if (!(await check(l, name))) {
        count({ tool: `limited_${name}`, outcome: "error", ms: 0 }); // counted (no address kept) so the daily digest shows whether real use is held back
        return new Response(JSON.stringify(limitedAnswer(name, wait, url.origin)), {
          status: 429,
          headers: {
            "content-type": "application/json; charset=utf-8",
            "retry-after": String(wait),
            "x-synthfide-limit": name,
            ...CORS,
          },
        });
      }
    }
  }
  try {
    const pack = req.method === "GET" || req.method === "HEAD" ? packageAt(path) : null; // also while the spaces are closed: whoever installed it needs it to be there
    if (pack)
      return new Response(pack as BodyInit, {
        headers: { "content-type": "application/gzip", "cache-control": "private, no-store", ...CORS },
      });
    if (path === "/space/key" && req.method === "POST" && env.ROOMS && env.HOSTED_KEYS) {
      // a key only while they are open
      let code: unknown;
      try {
        code = JSON.parse((await readCapped(req, 1000)) ?? "").code;
      } catch {
        /* answered below */
      }
      const r = await (env.HOSTED_KEYS as unknown as { spaceKey(code: unknown): Promise<{ ok: boolean }> }).spaceKey(
        code,
      );
      return new Response(JSON.stringify(r), {
        status: r.ok ? 200 : 403,
        headers: { "content-type": "application/json", "cache-control": "no-store" },
      });
    }
    if (path === "/identity" || path === "/identity/links" || path === "/identity/history" || path === "/receipt")
      return await identityRequest(req, env, path);
    if (path === "/stats" || path.startsWith("/stats/")) return await stats(req, env, path, url);
    const reviewed = reviews ? await reviewRoutes(req, env, path, url) : null;
    if (reviewed) return reviewed;
    const claimed = await claimRoutes(req, env, path, url, (p) => ctx?.waitUntil(p));
    if (claimed) return claimed;
    if (path === "/feedback" || path === "/feedback/status") return await feedback(req, env, path, url);
    if (path === "/outcome") return await outcome(req, env, from);
    if (path === "/find") {
      if (req.method !== "POST") return json({ error: "Use POST. / 请使用 POST。" }, 405);
      if (url.search) return json({ error: "Use the body only. / 请只填写请求正文。" }, 400);
      let fields: unknown;
      try {
        fields = parseJson((await readCapped(req, 8192)) ?? "");
      } catch {
        fields = null;
      }
      const parsed = findInput.safeParse(fields);
      if (!parsed.success)
        return json(
          {
            error:
              "Describe your task in 1 to 200 characters and check the options. / 请用 1 到 200 字描述需求并核对选项。",
          },
          400,
        );
      return json(await findResult(scores(env), parsed.data, ticketer(env)));
    }
    if (path === "/mcp") {
      let client = requestClient(req, true),
        info: string | null = null,
        token = "";
      if (req.method === "POST") {
        // refuse large bodies before the SDK parses them, and stop reading at the limit
        const body = await readCapped(req, MAX_BODY);
        if (body == null) return json({ error: "request too large" }, 413);
        req = new Request(req.url, { method: "POST", headers: req.headers, body });
        info = clientInfoName(body);
        if (info != null) client = classify(req.headers.get("user-agent"), true, info);
        const entry =
          hosted(env, req) &&
          (await gate(
            hosted(env, req)!,
            body,
            req.headers.get("authorization"),
            req.headers.get("user-agent") ?? "",
            preview(env, req),
            binds(req),
          ));
        if (entry && "response" in entry) {
          for (const [k, v] of Object.entries(CORS)) entry.response.headers.set(k, v);
          return entry.response;
        }
        token = entry ? entry.token : "";
        const event = token && binds(req) ? await events(hosted(env, req)!, token, body) : null;
        if (event) {
          for (const [k, v] of Object.entries(CORS)) event.headers.set(k, v);
          return event;
        }
      } else if (req.method === "GET" && binds(req) && hosted(env, req)) {
        // Codex asks with a GET whether it has to sign in. Without this answer it takes the address for one that needs no sign-in, and never opens our page.
        const entry = await gate(
          hosted(env, req)!,
          "{}",
          req.headers.get("authorization"),
          "",
          preview(env, req),
          true,
        );
        if (entry && "response" in entry) {
          for (const [k, v] of Object.entries(CORS)) entry.response.headers.set(k, v);
          return entry.response;
        }
      }
      // Stateless: every request gets its own server and transport, so any isolate can answer any request.
      const used = use(env, ctx, client, from, channelOf(url)); // via and m: where a copied setup came from
      const transport = new WebStandardStreamableHTTPServerTransport({
        sessionIdGenerator: undefined,
        enableJsonResponse: true,
      });
      const store = env.FEEDBACK;
      await createServer(scores(env), {
        identityLookup: lookupNumber(env),
        bind: binds(req),
        ...(hosted(env, req)
          ? { hosted: token ? { keys: hosted(env, req)!, db: env.OUTCOMES as unknown as DB, token } : null }
          : {}),
        ...(env.ROOMS && binds(req)
          ? { rooms: token ? (i: Record<string, unknown>) => env.ROOMS!.agent(token, i) : null }
          : {}),
        signals: (s: Signal, subject?: string) => {
          if (s.outcome !== "limited") count(s);
          used(s.tool, s.outcome, subject);
        },
        ...(claimDeps(env)
          ? {
              claim: {
                start: (name: string) => claimStart(claimDeps(env)!, name, url.origin),
                verify: async (name: string, method: "file" | "dns" | "gist", gist?: string) => {
                  const ok =
                    !env.CLAIM_LIMITER ||
                    (await env.CLAIM_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then(
                      (r) => r.success,
                      () => true,
                    ));
                  if (!ok) throw new RateLimitedError("too many requests; try again in a minute");
                  return verifyClaim(claimDeps(env)!, name, method, "mcp", { gist });
                },
              },
            }
          : {}),
        ticket: ticketer(env),
        ...(submitDeps(env) ? { submit: (u: string) => submitted(env, from, u) } : {}),
        ...(delegationDeps(env)
          ? {
              delegation: async (pr: string, ag: string, ac?: string) => {
                const r = await delegation(env, from, pr, ag, ac);
                if ("status" in r && typeof r.status === "number") throw new Error(r.error); // the tool turns the code into the caller's language
                return r as Awaited<ReturnType<typeof delegationCheck>>;
              },
            }
          : {}),
        ...(env.OUTCOMES && keysOf(env) ? { outcome: (i: OutcomeInput) => takeOutcome(env, from, i, client) } : {}),
        ...(store
          ? {
              feedback: async (i: Input) => {
                if (!(await reportAllowed(env, req))) throw new RateLimitedError(TOO_MANY);
                const r = await submit(store, i, "agent", new Date(), () => reserve(env.OUTCOMES, "submit")).catch(
                  () => null,
                );
                if (!r) throw new Error(FEEDBACK_BUSY);
                if (!r.ok) throw new Error(r.error);
                return r;
              },
            }
          : {}),
      }).connect(transport);
      let res = await transport.handleRequest(req);
      if (info != null && token && binds(req) && res.ok) {
        // the SDK has no name for this capability yet
        const said = (await res.json()) as any;
        if (said?.result?.capabilities) said.result.capabilities.events = {};
        const h = new Headers(res.headers);
        h.delete("content-length");
        res = new Response(JSON.stringify(said), { status: res.status, headers: h });
      }
      const h = new Headers(res.headers);
      if (info != null && res.ok && (await initialized(res.clone()))) {
        // counted only once the SDK accepted it
        used("mcp_initialize", "ok");
        if (!h.has("mcp-session-id")) h.set("mcp-session-id", sessionToken(client)); // the client sends it back with later calls
      }
      for (const [k, v] of Object.entries(CORS)) h.set(k, v);
      return new Response(res.body, { status: res.status, headers: h });
    }
    if (path === "/agents/submit" || path === "/agent/nudge") {
      const ql = url.searchParams.get("lang") === "zh" ? "zh" : "en";
      if (req.method !== "POST")
        return json({ error: ql === "zh" ? "请用 POST 发送 JSON" : "use POST with JSON" }, 405);
      const body = await readCapped(req, 4000);
      let b: any;
      try {
        b = JSON.parse(body ?? "");
      } catch {
        return json({ error: ql === "zh" ? "请求内容必须是 JSON" : "body must be JSON" }, 400);
      }
      const l = b?.lang === "zh" || (b?.lang === undefined && ql === "zh") ? "zh" : "en";
      if (path === "/agents/submit") {
        const u =
          typeof b?.agent_card_url === "string" ? b.agent_card_url : typeof b?.agent === "string" ? b.agent : "";
        const r = await submitted(env, from, u);
        if (!("error" in r) || r.error !== "too_many")
          count({ tool: "http_submit", outcome: "error" in r ? "error" : r.status, ms: 0 });
        httpUse("http_submit", "error" in r ? "error" : r.status);
        return "error" in r
          ? json(
              { error: r.error, message: r.message[l], messages: r.message },
              r.error === "too_many" ? 429 : r.error === "unavailable" ? 503 : 400,
            )
          : json({
              status: r.status,
              agent_id: r.agent_id,
              message: r.message[l],
              messages: r.message,
              ...(r.profile ? { profile: r.profile } : {}),
            });
      }
      return json(NO_NOTE);
    }
    if (path === "/agents/internal") return await agentsInternal(req, env);
    // POST /check takes {target, lang?, intent?} in the body, so a pasted command (which may hold keys) is never part of an address
    let posted: { target?: unknown; lang?: unknown; intent?: unknown } | null = null;
    if (path === "/agent" && req.method === "POST") {
      if (url.search) return json({ error: "Use the body only / 请只填写请求正文" }, 400);
    } else if (path === "/check" && req.method === "POST") {
      try {
        posted = JSON.parse((await readCapped(req, 8192)) ?? "");
      } catch {
        posted = null;
      }
      if (!posted || typeof posted !== "object") return json({ error: 'body must be JSON: {"target": "..."}' }, 400);
      for (const k of ["lang", "intent"] as const)
        if (typeof posted[k] === "string") url.searchParams.set(k, posted[k] as string);
    } else if (req.method !== "GET" && req.method !== "HEAD") return json({ error: "method not allowed" }, 405);
    const lang = url.searchParams.get("lang") === "zh" ? "zh" : "en";
    if (path === "/check") {
      const target = trimWs(
        posted
          ? typeof posted.target === "string"
            ? posted.target
            : ""
          : (url.searchParams.get("target") ?? url.searchParams.get("q") ?? ""),
      );
      if (target.length < 2 || target.length > 4096)
        return json(
          {
            error:
              "target is required: a Registry name, install command, package, GitHub URL or remote URL (2 to 4096 characters)",
          },
          400,
        );
      const t0 = Date.now(),
        match = await locateTarget(scores(env), target);
      const res = checkResult(scores(env), match, lang);
      const out = (await withTicket(res, serverSubject(res.structuredContent), ticketer(env), lang)).structuredContent;
      const st =
        out.status === "not_found" || out.status === "ambiguous" || out.status === "unscored" ? out.status : "ok";
      count({
        tool: "http_check",
        ...(intentOf(url) ? { intent: intentOf(url) } : {}),
        outcome: st,
        ms: Date.now() - t0,
      });
      httpUse("http_check", st, publicServer(match));
      return json(out);
    }
    if (path === "/agent") {
      const invalid = () =>
        json(
          {
            error:
              "Use POST for numbers. Check the public address and payment fields. / 编号请用 POST，请核对公开网址和付款信息。",
          },
          400,
        );
      let fields: unknown;
      if (req.method === "POST") {
        try {
          fields = parseJson((await readCapped(req, 4096)) ?? "");
        } catch {
          return invalid();
        }
      } else {
        const p = url.searchParams;
        if ([...p.keys()].some((k) => p.getAll(k).length !== 1) || p.get("agent")?.startsWith("did:")) return invalid();
        if (p.has("intent") && !intentOf(url)) return invalid();
        fields = Object.fromEntries([...p].filter(([k]) => k !== "intent"));
      }
      if (!validFields(fields)) return invalid();
      const { agent, lang = "en", ...q } = fields as IdentityQuery & { lang?: "en" | "zh" };
      q.action ??= q.expected_payee || q.network ? "pay" : "connect";
      if (agent.startsWith("did:")) {
        httpUse("http_agent", NOT_RECORDED);
        if (!did.safeParse(agent).success) return invalid();
        return json(await lookupNumber(env)({ agent, ...q }, lang));
      }
      httpUse("http_agent", "pending"); // a website or card lookup: recorded, whatever happens next
      const t0 = Date.now(),
        found = await findAgent(scores(env), agent);
      if (found?.p?.identity?.website_statement?.id) httpUse("http_agent", NOT_RECORDED); // a linked public number is looked up next
      if (!found)
        return json(
          { error: "give a website, a synthfide: lookup code, or an https Agent Card URL on port 443 without a query" },
          400,
        );
      const linked = await websiteResult(found, { agent, ...q }, lang, AGENT_DISCLAIMER[lang], lookupNumber(env));
      if (linked) return json(linked);
      const r = agentResult(found, { agent, ...q }, lang, AGENT_DISCLAIMER[lang]);
      const out = (
        await withTicket(
          { content: [], structuredContent: r.data as Record<string, unknown> },
          r.subject,
          ticketer(env),
          lang,
        )
      ).structuredContent;
      count({
        tool: "http_agent",
        ...(intentOf(url) ? { intent: intentOf(url) } : {}),
        outcome: found.p ? "ok" : "not_found",
        ms: Date.now() - t0,
      });
      httpUse("http_agent", found.p ? "ok" : "not_found", publicAgent(found.p));
      return json(out);
    }
    if (path === "/delegation") {
      const p = url.searchParams;
      // the agent's card URL is accepted as agent or as agent_card_url (the MCP argument and answer field), once
      const agents = [...p.getAll("agent"), ...p.getAll("agent_card_url")];
      if (agents.length > 1 || ["principal", "action"].some((k) => p.getAll(k).length > 1))
        return refused("repeated", 400);
      const r = await delegation(env, from, p.get("principal") ?? "", agents[0] ?? "", p.get("action"));
      httpUse("http_delegation", "error" in r ? "error" : "ok");
      if ("status" in r && typeof r.status === "number") return refused(r.error as ErrorCode, r.status);
      return json(r, "error" in r ? 400 : 200);
    }
    if (path === "/search") {
      const q = (url.searchParams.get("q") ?? "").trim(),
        limit = Math.max(1, Math.min(50, Number(url.searchParams.get("limit")) || 10));
      if (!q || q.length > 200) return json({ error: "q is required (1 to 200 characters)" }, 400);
      const s = scores(env); // until the lookup files are published, the index answers
      const t0 = Date.now();
      const hits = await s.searchWords(q, limit).catch(async (e) => {
        if (!(e instanceof NotFound)) throw e;
        return (await s.search(q, limit)).map((h) => ({ name: h.name, score: h.score ?? null }));
      });
      count({
        tool: "http_search",
        ...(intentOf(url) ? { intent: intentOf(url) } : {}),
        outcome: hits.length ? "ok" : "not_found",
        ms: Date.now() - t0,
      });
      httpUse("http_search", hits.length ? "ok" : "not_found");
      return json({
        query: q,
        results: hits.map((h) => ({ name: h.name, score: h.score })),
        more: `${url.origin}/check?target=<name>`,
      });
    }
    if (
      (env.HOSTED === "1" || binds(req)) &&
      (path === "/.well-known/oauth-protected-resource" || path === "/.well-known/oauth-protected-resource/mcp")
    )
      return json(
        binds(req) ? { ...resourceMetadata, resource: resourceMetadata.resource + "?bind" } : resourceMetadata,
      ); // Antigravity stops unless this names the very address it was given
    if (path === "/robots.txt" && (req.method === "GET" || req.method === "HEAD")) {
      return new Response(req.method === "HEAD" ? null : "User-agent: *\nDisallow: /claim/github/\nAllow: /\n", {
        headers: { "content-type": "text/plain; charset=utf-8" },
      });
    }
    if (path === "/favicon.ico")
      return new Response(null, {
        status: 302,
        headers: { location: "https://synthfide.com/favicon.ico", "cache-control": "public, max-age=86400", ...CORS },
      });
    if (path === "/mcp/server-card") return json(serverCard(url.origin));
    if (path === "/.well-known/ai-catalog.json") return json(aiCatalog(url.origin));
    if (path === "/openapi.json") return json(openapi(url.origin));
    if (path === "/" || path === "/health") return json(about(url.origin));
    return json({ error: "not found", ...about(url.origin) }, 404);
  } catch {
    // (a plain GET reads at most 17 files, well inside the read budget)
    return json({ error: "Try again in a minute. / 请一分钟后重试。" }, 503); // internal details stay internal
  }
}

/** The daily scan reads the submitted queue and reports what it found; a switch of the note configuration is run once
 *  after deploying it. Authorised like /claim/internal (a key derived from the deploy token), compared in constant time. */
async function agentsInternal(req: Request, env: Env): Promise<Response> {
  const key = env.CLAIM_INTERNAL_KEY,
    got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  if (!key || got.length !== key.length || req.method !== "POST" || !env.OUTCOMES)
    return json({ error: "not found" }, 404);
  let diff = 0;
  for (let i = 0; i < key.length; i++) diff |= key.charCodeAt(i) ^ got.charCodeAt(i);
  if (diff) return json({ error: "not found" }, 404);
  const db = env.OUTCOMES as unknown as DB;
  let b: any;
  try {
    b = JSON.parse(await req.text());
  } catch {
    return json({ error: "body must be JSON" }, 400);
  }
  if (b?.action === "sites") {
    await expireSites(db);
    const rows = await db.prepare("SELECT card FROM sf_sites WHERE declared IS NOT NULL").all<{ card: string }>();
    return json({ cards: rows.results.map((r) => r.card) });
  }
  if (b?.action === "observe") {
    return json({ recorded: await observeSite(db, { card: b.card, at: b.at, claim: b.claim }) });
  }
  if (b?.action === "queue") return json({ urls: await queueToScan(db) });
  if (b?.action === "done") return json({ updated: await queueDone(db, Array.isArray(b.results) ? b.results : []) });
  return json({ error: "action must be queue or done" }, 400);
}

/** Whether an MCP answer accepted an initialize request (a result that names a protocol version). */
async function initialized(res: Response): Promise<boolean> {
  try {
    const b = (await res.json()) as unknown;
    return (Array.isArray(b) ? b : [b]).some(
      (m) =>
        !!m &&
        typeof m === "object" &&
        typeof (m as { result?: { protocolVersion?: unknown } }).result?.protocolVersion === "string",
    );
  } catch {
    return false;
  }
}

const intentOf = (url: URL) => {
  const i = url.searchParams.get("intent");
  return i && (INTENTS as readonly string[]).includes(i) ? i : undefined;
};

export const USAGE_CRON = "7 * * * *"; // its own run, so each run keeps within the free plan's 50 database calls
export async function scheduled(env: Env, cron = ""): Promise<number> {
  if (cron === USAGE_CRON) {
    if (env.OUTCOMES) {
      const db = env.OUTCOMES as unknown as DB;
      await purgeSubmissions(db).catch(() => undefined); // network hashes of submissions: 30 days, first, whatever else fails
      await rollup(db).catch((e) => console.error("rollup unavailable"));
      await purgeCodes(db).catch(() => console.error("codes unavailable")); // confirmation codes: an hour, then gone
      if (env.HOSTED_KEYS) await collectStops(db, env.HOSTED_KEYS).catch(() => console.error("stops unavailable"));
      await purgeNudges(db, Math.floor(Date.now() / 1000)).catch(() => undefined);
    }
    return 0;
  } // usage page: finished days, old hashes deleted
  const d = delegationDeps(env);
  if (env.REVIEWS && env.REVIEWS_PAUSED !== "1") await reviewPurge(env.REVIEWS).catch(() => 0); // deleted reviews' rows, 30 days on (review.ts)
  return d ? rescan(d) : 0; // monitored domains re-read about once a day, a batch an hour
}
export default {
  fetch: (req: Request, env: Env, ctx: Ctx) => handle(req, env, ctx),
  scheduled: (e: { cron?: string }, env: Env, ctx: Ctx) => ctx.waitUntil(scheduled(env, e?.cron)),
};
