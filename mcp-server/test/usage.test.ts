// Private usage page: callers told apart, returning networks counted without keeping them, the page shut to anyone
// without the key.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { classify, clientInfoName, counted, sessionClient, sessionToken, visitor } from "../src/visits.js";
import { render } from "../src/stats.js";
import { TOOL_NAMES } from "../src/usage-records.js";
import {
  board,
  decisions,
  experience,
  KEEP_DAYS,
  netOf,
  OTHER_ROWS_MAX,
  record,
  ROWS_MAX,
  rollup,
  type Board,
  type Row,
} from "../src/usage.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
/** The endpoint's database, in memory (the same schema). `down` makes every statement fail. */
function sqlite(): DB & { raw: DatabaseSync; down: boolean } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  const db = { raw, down: false } as DB & { raw: DatabaseSync; down: boolean };
  const ok = () => {
    if (db.down) throw new Error("down");
  };
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => unknown } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T>() => (ok(), (raw.prepare(sql).get(...(args as never[])) as T) ?? null),
    all: async <T>() => (ok(), { results: raw.prepare(sql).all(...(args as never[])) as T[] }),
    run: async () => (ok(), { meta: { changes: Number(raw.prepare(sql).run(...(args as never[])).changes) } }),
    exec: () =>
      /^\s*SELECT/i.test(sql)
        ? { results: raw.prepare(sql).all(...(args as never[])) }
        : (raw.prepare(sql).run(...(args as never[])), { results: [] }),
  });
  db.prepare = (sql) => stmt(sql);
  db.batch = async (s: Stmt[]) => {
    ok();
    raw.exec("BEGIN");
    try {
      const out = s.map((x) => (x as never as { exec: () => unknown }).exec());
      raw.exec("COMMIT");
      return out;
    } catch (e) {
      raw.exec("ROLLBACK");
      throw e;
    }
  };
  return db;
}
const rows = (db: ReturnType<typeof sqlite>, sql: string) => db.raw.prepare(sql).all() as Record<string, unknown>[];
const FIX = new URL("./fixtures/", import.meta.url);
const fixtures = async (url: string) => {
  const p = new URL(url).pathname.replace(/^\/mcp\//, ""),
    file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file)
    ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } })
    : new Response("", { status: 404 });
};
const SECRET = "s".repeat(40);
const KEY = "k3y-for-tests_0123456789abcdefXYZ";
const HASH = createHash("sha256").update(KEY).digest("hex");

describe("callers", () => {
  it("names known AI apps, crawlers, our own checks, browsers and scripts", () => {
    expect(classify("Claude-User (claude-code/2.1)", true)).toBe("agent:claude");
    expect(classify("node", true, "claude-ai")).toBe("agent:claude");
    expect(classify("node", true, "Cursor")).toBe("agent:cursor");
    expect(classify("openai-mcp/1.0", true)).toBe("agent:chatgpt");
    expect(classify("Mozilla/5.0 (compatible; ClaudeBot/1.0)", false)).toBe("bot"); // a crawler, though its name says Claude
    expect(classify("GPTBot/1.1", false)).toBe("bot");
    expect(classify("node", true, "glama-inspector")).toBe("bot");
    expect(classify("synthfide-usage-board", false)).toBe("self");
    expect(classify("node", true, "synthfide-compat")).toBe("self"); // named only in the MCP handshake
    expect(classify("Mozilla/5.0 (Windows NT 10.0) Chrome/130", false)).toBe("browser");
    expect(classify("curl/8.5.0", false)).toBe("script");
    expect(classify("python-httpx/0.27", false)).toBe("script");
    expect(classify("node", true)).toBe("mcp");
    expect(classify(null, false)).toBe("other");
    expect(["bot", "self", "browser"].map((c) => counted(c as never))).toEqual([false, false, false]);
    expect(["agent:claude", "mcp", "script", "other"].map((c) => counted(c as never))).toEqual([
      true,
      true,
      true,
      true,
    ]);
  });
  it("reads clientInfo.name from initialize, alone or in a batch, and nothing else", () => {
    const init = {
      jsonrpc: "2.0",
      id: 1,
      method: "initialize",
      params: { clientInfo: { name: "Cursor", version: "1" } },
    };
    expect(clientInfoName(JSON.stringify(init))).toBe("Cursor");
    expect(clientInfoName(JSON.stringify([{ jsonrpc: "2.0", method: "notifications/x" }, init]))).toBe("Cursor");
    expect(clientInfoName(JSON.stringify({ ...init, params: {} }))).toBe("");
    expect(
      clientInfoName(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "initialize" } })),
    ).toBeNull();
    expect(clientInfoName("initialize{not json")).toBeNull();
  });
  it("hashes a network the same way each time, with the key, and never shows it", async () => {
    const a = await visitor(SECRET, "203.0.113.0/24");
    expect(a).toMatch(/^[0-9a-f]{16}$/);
    expect(await visitor(SECRET, "203.0.113.0/24")).toBe(a);
    expect(await visitor("t".repeat(40), "203.0.113.0/24")).not.toBe(a);
    expect(await visitor(SECRET, "203.0.114.0/24")).not.toBe(a);
  });
});

describe("remote endpoint counts", () => {
  vi.stubGlobal("fetch", fixtures);
  const run = async (reqs: Request[], extra: Record<string, unknown> = {}) => {
    const w = await import("../src/worker.js"),
      waits: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    const db = sqlite(),
      env = { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET, ...extra };
    const res: Response[] = [];
    for (const r of reqs) res.push(await w.handle(r, env as never, ctx));
    await Promise.all(waits);
    return {
      db,
      res,
      usage: rows(db, "SELECT day, client, tool, outcome, n FROM usage ORDER BY client, tool"),
      nets: rows(db, "SELECT * FROM usage_nets"),
    };
  };
  const get = (q: string, ua: string, ip = "198.51.100.7") =>
    new Request(`https://w.example/check?target=${q}`, { headers: { "user-agent": ua, "cf-connecting-ip": ip } });
  const mcp = (body: unknown, ua = "node", ip = "198.51.100.7", sid?: string) =>
    new Request("https://w.example/mcp", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        accept: "application/json, text/event-stream",
        "user-agent": ua,
        "cf-connecting-ip": ip,
        ...(sid ? { "mcp-session-id": sid } : {}),
      },
      body: typeof body === "string" ? body : JSON.stringify(body),
    });
  const INIT = (name: string) => ({
    jsonrpc: "2.0",
    id: 1,
    method: "initialize",
    params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name, version: "1" } },
  });
  const CALL = {
    jsonrpc: "2.0",
    id: 2,
    method: "tools/call",
    params: { name: "check_mcp", arguments: { target: "io.github.nobody/x" } },
  };
  const today = () => new Date().toISOString().slice(0, 10);

  it("3: keeps route-level refusals outside normal use and grouping", async () => {
    const deny = { limit: async () => ({ success: false }) };
    const post = (path: string) =>
      new Request("https://w.example" + path, {
        method: "POST",
        body: "{}",
        headers: { "cf-connecting-ip": "198.51.100.7" },
      });
    const { db, res, usage, nets } = await run(
      [
        post("/feedback"),
        post("/outcome"),
        new Request("https://w.example/delegation?principal=a.example&agent=b.example"),
        post("/agents/submit"),
      ],
      {
        FEEDBACK: {},
        FEEDBACK_LIMITER: deny,
        OUTCOME_SECRET: SECRET,
        OUTCOME_LIMITER: deny,
        DELEGATION_LIMITER: deny,
      },
    );
    expect(res.slice(0, 3).map((r) => r.status)).toEqual([429, 429, 429]);
    expect(rows(db, "SELECT tool FROM usage_denied ORDER BY slot").map((x) => x.tool)).toEqual(
      expect.arrayContaining(["http_feedback", "http_outcome", "http_delegation"]),
    );
    expect(usage.some((x) => ["http_feedback", "http_outcome", "http_delegation"].includes(String(x.tool)))).toBe(
      false,
    );
    expect(
      rows(
        db,
        "SELECT count(*) AS n FROM usage_events WHERE tool IN ('http_feedback','http_outcome','http_delegation')",
      ),
    ).toEqual([{ n: 0 }]);
    expect(nets.every((n) => n.day === today())).toBe(true);
  });

  it("3: rejected requests alone cannot consume any normal budget", async () => {
    const { db, usage, nets } = await run(
      [
        new Request("https://w.example/feedback", { method: "POST", body: "{}" }),
        new Request("https://w.example/outcome", { method: "POST", body: "{}" }),
        new Request("https://w.example/delegation?principal=a&agent=b"),
      ],
      {
        FEEDBACK: {},
        OUTCOME_SECRET: SECRET,
        FEEDBACK_LIMITER: { limit: async () => ({ success: false }) },
        OUTCOME_LIMITER: { limit: async () => ({ success: false }) },
        DELEGATION_LIMITER: { limit: async () => ({ success: false }) },
      },
    );
    expect(usage).toEqual([]);
    expect(nets).toEqual([]);
    for (const table of ["usage_budget", "usage_events", "usage_marks", "chan_nets"])
      expect(rows(db, `SELECT * FROM ${table}`)).toEqual([]);
    expect(rows(db, "SELECT count(*) AS n FROM usage_denied")).toEqual([{ n: 3 }]);
  });

  it("4: counts validation exits and claim routes exactly once", async () => {
    const name = "io.github.nobody/x";
    const { db, res } = await run(
      [
        new Request("https://w.example/delegation?principal=a&principal=b&agent=c"),
        new Request("https://w.example/check?target=x"),
        new Request("https://w.example/claim/start?name=" + encodeURIComponent(name)),
        new Request("https://w.example/claim/verify", {
          method: "POST",
          body: JSON.stringify({ name, method: "invalid" }),
        }),
      ],
      { CLAIM_SECRET: SECRET },
    );
    expect(res.map((r) => r.status)).toEqual([400, 400, 200, 400]);
    expect(rows(db, "SELECT tool,outcome FROM usage_events ORDER BY tool")).toEqual([
      { tool: "http_check", outcome: "bad_input" },
      { tool: "http_claim_start", outcome: "not_found" },
      { tool: "http_claim_verify", outcome: "bad_input" },
      { tool: "http_delegation", outcome: "bad_input" },
    ]);
  });

  it("records website lookups sent by POST and leaves out every lookup of a linked public number", async () => {
    const agents = await import("../src/agentcheck.js");
    const plain = {
      id: "demo.example",
      url: "https://demo.example/.well-known/agent.json",
      checked_at: new Date().toISOString(),
      identity: { domain_claim: "verified" },
      reliability: { reachable: true },
    };
    const linked = {
      ...plain,
      id: "linked.example",
      url: "https://linked.example/.well-known/agent.json",
      identity: {
        domain_claim: "verified",
        website_statement: { id: "did:key:z6Mkexample", fingerprint: "a".repeat(64) },
      },
    };
    const spy = vi
      .spyOn(agents, "findAgent")
      .mockImplementation(
        async (_c: unknown, q: string) => ({ id: q, p: q === "linked.example" ? linked : plain, gone: false }) as never,
      );
    const post = (agent: string) =>
      new Request("https://w.example/agent", {
        method: "POST",
        headers: { "content-type": "application/json", "user-agent": "curl/8", "cf-connecting-ip": "198.51.100.7" },
        body: JSON.stringify({ agent }),
      });
    try {
      const { db } = await run([
        post("demo.example"),
        post("linked.example"),
        new Request("https://w.example/agent?agent=linked.example", { headers: { "user-agent": "curl/8" } }),
        mcp({ ...CALL, params: { name: "check_agent", arguments: { agent: "linked.example" } } }),
        mcp({ ...CALL, params: { name: "check_agent", arguments: { agent: "demo.example" } } }),
      ]);
      expect(rows(db, "SELECT tool,subject FROM usage_events ORDER BY tool")).toEqual([
        { tool: "check_agent", subject: "demo.example" },
        { tool: "http_agent", subject: "demo.example" },
      ]);
    } finally {
      spy.mockRestore();
    }
  });

  it("4: records one system failure for each throwing lookup", async () => {
    const tools = await import("../src/tools.js");
    const agents = await import("../src/agentcheck.js");
    const { ScoreClient } = await import("../src/data.js");
    const failure = new Error("read failed");
    const a = vi.spyOn(tools, "locateTarget").mockRejectedValue(failure);
    const b = vi.spyOn(agents, "findAgent").mockRejectedValue(failure);
    const c = vi.spyOn(ScoreClient.prototype, "searchWords").mockRejectedValue(failure);
    try {
      const { db, res } = await run([
        get("io.github.example/test", "curl/8"),
        new Request("https://w.example/agent?agent=demo.example"),
        new Request("https://w.example/search?q=example"),
      ]);
      expect(res.map((r) => r.status)).toEqual([503, 503, 503]);
      expect(rows(db, "SELECT tool,outcome,subject FROM usage_events ORDER BY tool")).toEqual([
        { tool: "http_agent", outcome: "error", subject: null },
        { tool: "http_check", outcome: "error", subject: null },
        { tool: "http_search", outcome: "error", subject: null },
      ]);
    } finally {
      a.mockRestore();
      b.mockRestore();
      c.mockRestore();
    }
  });

  it("5: retains the failed start outcome through the MCP tool wrapper", async () => {
    const { db } = await run(
      [
        mcp({
          ...CALL,
          params: {
            name: "claim_server",
            arguments: {
              name: "io.github.nobody/x",
              action: "start",
            },
          },
        }),
      ],
      { CLAIM_SECRET: SECRET },
    );
    expect(rows(db, "SELECT tool,outcome,subject FROM usage_events")).toEqual([
      { tool: "claim_server", outcome: "not_found", subject: null },
    ]);
  });

  it("keeps only resolved public names across HTTP and MCP calls", async () => {
    const known = "io.github.github/github-mcp-server";
    const { db } = await run([
      get(known + "&via=badge&m=prompt", "curl/8"),
      get("io.github.private/never-published&via=private-token&m=secret", "curl/8"),
      mcp({ ...CALL, params: { name: "check_mcp", arguments: { target: known } } }),
      mcp({ ...CALL, params: { name: "get_mcp_transparency_score", arguments: { server: known } } }),
      mcp({
        ...CALL,
        params: { name: "compare_servers", arguments: { names: [known, "io.github.private/no-such-server"] } },
      }),
      mcp({ ...CALL, params: { name: "search_servers", arguments: { query: "private-search-text" } } }),
    ]);
    const events = rows(db, "SELECT * FROM usage_events ORDER BY rowid");
    expect(events).toHaveLength(6);
    expect(Object.keys(events[0]).sort()).toEqual(["client", "m", "outcome", "subject", "tool", "ts", "via"]);
    // Writes finish in any order, so match each call by its tool rather than by position.
    const by = (tool: string) => events.filter((e) => e.tool === tool);
    expect(by("http_check")).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ subject: known, via: "badge", m: "prompt" }),
        expect.objectContaining({ subject: null, via: "unknown", m: "unknown" }),
      ]),
    );
    for (const tool of ["check_mcp", "get_mcp_transparency_score", "compare_servers"])
      expect(by(tool).map((e) => e.subject)).toEqual([known]);
    expect(by("search_servers").map((e) => e.subject)).toEqual([null]);
    expect(JSON.stringify(events)).not.toMatch(/private|secret|198\.51|no-such|never-published|search-text/);
  });

  it("takes an agent domain exclusively from its public card", async () => {
    const { publicAgent, publicServer } = await import("../src/tools.js");
    expect(publicAgent({ url: "https://agent.example.com/.well-known/agent-card.json" })).toBe("agent.example.com");
    expect(publicAgent({ url: "https://example.com:443/cards/public.json" })).toBe("example.com");
    expect(publicAgent({ url: "https://example.com/card.json?token=secret" })).toBeUndefined();
    expect(publicAgent({ url: "https://198.51.100.7/card.json" })).toBeUndefined();
    expect(publicAgent({ url: "https://user:secret@example.com/card.json" })).toBeUndefined();
    expect(publicAgent({ url: "(address hidden 0123456789abcdef)" })).toBeUndefined();
    expect(publicAgent(null)).toBeUndefined();
    for (const status of ["ambiguous", "not_found"] as const) {
      expect(publicServer({ status, query: "private-query", candidates: [] })).toBeUndefined();
    }
  });

  it("labels each call with its kind of caller and keeps networks only for real use", async () => {
    const { usage, nets } = await run([
      get("io.github.nobody/a", "curl/8"),
      get("io.github.nobody/b", "curl/8", "198.51.100.200"), // same /24: one network
      get("io.github.nobody/c", "Googlebot/2.1", "192.0.2.1"),
      get("io.github.nobody/d", "Mozilla/5.0 Chrome", "192.0.2.2"),
    ]);
    expect(usage.map((u) => [u.client, u.tool, u.n])).toEqual([
      ["bot", "http_check", 1],
      ["browser", "http_check", 1],
      ["script", "http_check", 2],
    ]);
    expect(usage.every((u) => u.day === today())).toBe(true);
    expect(nets).toEqual([
      {
        day: today(),
        kid: (await visitor(SECRET, "kid|v1")).slice(0, 8),
        hash: await visitor(SECRET, "198.51.100.0/24"),
      },
    ]); // crawler and browser not kept
    expect(JSON.stringify([usage, nets])).not.toMatch(/198\.51|192\.0|nobody/);
  });
  it("still counts the call when its network cannot be hashed", async () => {
    for (const extra of [{ OUTCOME_SOURCE_SECRET: undefined }, { OUTCOME_SOURCE_SECRET: "short" }]) {
      const { nets, usage } = await run([get("io.github.nobody/a", "curl/8")], extra);
      expect(usage).toHaveLength(1);
      expect(nets).toEqual([]);
    }
    const r = await run([
      new Request("https://w.example/check?target=io.github.nobody/a", { headers: { "user-agent": "curl/8" } }),
    ]); // no address
    expect([r.usage.length, r.nets.length]).toEqual([1, 0]);
  });
  it("counts an MCP connection by the client's own name, once the server accepted it, and keeps the name for later calls", async () => {
    const first = await run([mcp(INIT("claude-ai"))]);
    const sid = first.res[0].headers.get("mcp-session-id");
    expect(sid).toBe("sf1.agent:claude");
    expect(first.usage.map((u) => [u.client, u.tool])).toEqual([["agent:claude", "mcp_initialize"]]);
    expect(first.nets).toEqual([]); // a network counts once it has made a call
    const { usage, nets } = await run([mcp(CALL, "node", "198.51.100.7", sid!)]);
    expect(usage.map((u) => [u.client, u.tool])).toEqual([["agent:claude", "check_mcp"]]);
    expect(nets).toHaveLength(1);
  });
  it("counts nothing for a request the server refused", async () => {
    const { usage, nets } = await run([mcp({}), mcp('{"method":"initialize"}'), mcp("initialize{")]);
    expect([usage, nets]).toEqual([[], []]);
  });
  it("a crawler named at initialize stays a crawler on its later calls, and another client on the same network does not", async () => {
    const { res } = await run([mcp(INIT("glama-inspector"))]);
    const sid = res[0].headers.get("mcp-session-id")!;
    expect(sid).toBe("sf1.bot");
    const { usage, nets } = await run([
      mcp(CALL, "node", "198.51.100.7", sid),
      mcp(CALL, "node", "198.51.100.8"),
      mcp(CALL, "claude-code/2.1", "198.51.100.7", sid),
    ]);
    expect(usage.map((u) => [u.client, u.n])).toEqual([
      ["bot", 2],
      ["mcp", 1],
    ]); // also when its User-Agent names an AI app
    expect(nets).toHaveLength(1);
  });
  it("a session id names only a known kind; anything else is ignored", async () => {
    expect(sessionToken("agent:cursor")).toBe("sf1.agent:cursor");
    expect(sessionClient("sf1.agent:cursor")).toBe("agent:cursor");
    for (const bad of ["sf1.agent:nobody", "sf1.root", "sf1.bot.0123456789abcdef", "x", "", null])
      expect(sessionClient(bad)).toBeNull();
    const { usage } = await run([mcp(CALL, "node", "198.51.100.7", "sf1.agent:nobody")]);
    expect(usage.map((u) => u.client)).toEqual(["mcp"]);
  });
  it("a request that names nothing at all is 'cannot tell', not an MCP client", () => {
    expect(classify(null, true, null)).toBe("other");
    expect(classify("", true, "")).toBe("other");
    expect(classify("node", true, "")).toBe("mcp");
  });
  it("counts only one-target lookups in the found share", async () => {
    const db = sqlite(),
      at = Date.parse("2026-12-18T05:00:00Z");
    await record(db, "script", "compare_servers", "ok", null, at); // nothing to say whether its targets were found
    await record(db, "script", "check_delegation_statement", "ok", null, at);
    await record(db, "script", "check_mcp", "not_found", null, at);
    await record(db, "script", "http_check", "unscored", null, at);
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), async () => {
      throw new Error("offline");
    });
    expect(b.days[0]).toMatchObject({ uses: 4, looked: 2, found: 1 });
  });
  it("shows website lookups and misses apart from use, without the calls pages make by themselves", async () => {
    const db = sqlite(),
      at = Date.parse("2031-03-10T05:00:00Z");
    for (const o of ["ok", "ambiguous", "not_found", "bad_input"])
      await record(db, "browser", "http_check", o, null, at);
    await record(db, "browser", "http_agent", "not_found", null, at); // an agent's page asks this when it opens
    await record(db, "bot", "http_check", "not_found", null, at);
    await record(db, "script", "http_check", "not_found", null, at);
    const b = await board(db, Date.parse("2031-03-11T06:00:00Z"), async () => {
      throw new Error("offline");
    });
    expect(b.days[0]).toMatchObject({ web_looked: 3, web_missed: 1, uses: 1, looked: 1, found: 0 });
    const t = render(b, true);
    expect(t).toMatch(/<div class="v">至少 3<\/div><div class="l">近 7 天在网页上查工具的次数/);
    expect(t).toMatch(/<div class="v">至少 1<\/div><div class="l">近 7 天在网页上没查到的次数/);
    const { readRecords } = await import("../src/usage-records.js");
    const records = async (metric: string) =>
      (await readRecords(db, new URLSearchParams({ metric }), Date.parse("2031-03-11T06:00:00Z")))?.records.map(
        (r) => r.outcome,
      );
    expect(await records("web_looked")).toEqual(["not_found", "ambiguous", "ok"]); // the records match the figure
    expect(await records("web_missed")).toEqual(["not_found"]);
  });
  it("a browser speaking MCP is not real use", async () => {
    expect(classify("Mozilla/5.0 (X11) Chrome/130", true)).toBe("browser");
  });
  it("a failed write never stops the answer", async () => {
    const w = await import("../src/worker.js"),
      waits: Promise<unknown>[] = [];
    const db = sqlite();
    db.down = true;
    const r = await w.handle(
      get("io.github.nobody/a", "curl/8"),
      { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET } as never,
      { waitUntil: (p) => waits.push(p) },
    );
    await Promise.all(waits);
    expect(r.status).toBe(200);
  });
});

describe("usage store", () => {
  const D = (s: string, t = "12:00:00") => Date.parse(`${s}T${t}Z`);
  const net = async (n: string) => netOf(SECRET, n, "script");
  const days = (db: ReturnType<typeof sqlite>) => rows(db, "SELECT day, networks, back FROM usage_days ORDER BY day");
  it("adds each call once, under the day it is written, in one step with its network", async () => {
    const db = sqlite(),
      n = await net("a");
    await Promise.all(Array.from({ length: 50 }, () => record(db, "script", "check_mcp", "ok", n, D("2031-03-04"))));
    await record(db, "script", "check_mcp", "ok", n, D("2031-03-05", "00:00:01"));
    expect(rows(db, "SELECT day, n FROM usage ORDER BY day")).toEqual([
      { day: "2031-03-04", n: 50 },
      { day: "2031-03-05", n: 1 },
    ]);
    expect(rows(db, "SELECT day FROM usage_nets ORDER BY day")).toEqual([{ day: "2031-03-04" }, { day: "2031-03-05" }]);
    expect(rows(db, "SELECT day, rows FROM usage_budget ORDER BY day")).toEqual([
      { day: "2031-03-04", rows: 450 },
      { day: "2031-03-05", rows: 9 },
    ]);
    expect(rows(db, "SELECT count(*) AS n FROM usage_events")).toEqual([{ n: 51 }]);
  });
  it("a write that fails is simply not counted, and never throws", async () => {
    const db = sqlite();
    db.down = true;
    await expect(record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-04"))).resolves.toBeUndefined();
    db.down = false;
    expect(rows(db, "SELECT * FROM usage")).toEqual([]);
  });
  it("stops writing once the day's budget is used up, and starts again the next day", async () => {
    const db = sqlite();
    db.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04', ${ROWS_MAX})`);
    await record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-04"));
    expect([rows(db, "SELECT * FROM usage"), rows(db, "SELECT * FROM usage_nets")]).toEqual([[], []]);
    expect(rows(db, "SELECT rows FROM usage_budget")).toEqual([{ rows: ROWS_MAX }]); // the budget line stops too
    await record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-05"));
    expect(rows(db, "SELECT day FROM usage")).toEqual([{ day: "2031-03-05" }]);
  });
  it("never goes over the budget: the last call that fits brings it to the limit exactly", async () => {
    const db = sqlite();
    db.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04', ${ROWS_MAX - 12})`);
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04")); // twelve rows fit
    await record(db, "agent:claude", "check_mcp", "ok", await net("b"), D("2031-03-04")); // no room
    expect(rows(db, "SELECT rows FROM usage_budget")).toEqual([{ rows: ROWS_MAX }]);
    expect(rows(db, "SELECT count(*) AS n FROM usage_events")).toEqual([{ n: 1 }]);
    expect(rows(db, "SELECT n FROM usage")).toEqual([{ n: 1 }]);
    const b = await board(db, D("2031-03-05"), async () => {
      throw new Error("offline");
    });
    expect(b.days[0].full).toBe(true); // no room for one more call
  });
  it("own checks, crawlers and web pages never use up the room for people's calls", async () => {
    const db = sqlite(),
      day = "2031-03-04",
      at = D(day);
    // A flood of each fills only their shared share, and stops there exactly.
    db.raw.exec(`INSERT INTO usage_budget VALUES ('${day}#other', ${OTHER_ROWS_MAX - 18})`);
    for (let i = 0; i < 5; i++)
      for (const c of ["self", "bot", "browser"] as const) await record(db, c, "http_check", "ok", null, at);
    expect(rows(db, "SELECT client, n FROM usage ORDER BY client")).toEqual([
      { client: "bot", n: 1 },
      { client: "browser", n: 1 },
      { client: "self", n: 1 },
    ]);
    expect(rows(db, "SELECT count(*) AS n FROM usage_events")).toEqual([{ n: 3 }]);
    // People's calls are still counted in full, and the day is not marked as full.
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), at);
    await record(db, "script", "check_mcp", "ok", await net("b"), at);
    expect(rows(db, "SELECT day, rows FROM usage_budget ORDER BY day")).toEqual([
      { day, rows: 21 },
      { day: day + "#other", rows: OTHER_ROWS_MAX },
    ]);
    const b = await board(db, D("2031-03-05"), async () => {
      throw new Error("offline");
    });
    expect(b.days[0]).toMatchObject({ day, uses: 2, networks: 2 });
    expect(b.days[0].full).toBeUndefined();
    // Both shares together stay within 40% of the database's free daily writes.
    expect(ROWS_MAX + OTHER_ROWS_MAX).toBeLessThanOrEqual(40_000);
  });
  it("rolls back the daily count and budget if the event insert fails", async () => {
    const db = sqlite();
    db.raw.exec("DROP TABLE usage_events");
    await expect(record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-04"))).resolves.toBeUndefined();
    for (const table of ["usage", "usage_budget", "usage_nets"]) expect(rows(db, `SELECT * FROM ${table}`)).toEqual([]);
  });

  it("expires events at the 30-day second boundary without deleting daily totals", async () => {
    const db = sqlite(),
      now = D("2031-03-11"),
      cut = now - 30 * 86400_000;
    for (const at of [cut - 1000, cut, cut + 1000]) await record(db, "script", "http_check", "ok", null, at);
    await rollup(db, now);
    expect(rows(db, "SELECT ts FROM usage_events ORDER BY ts")).toEqual([{ ts: cut / 1000 }, { ts: cut / 1000 + 1 }]);
    expect(rows(db, "SELECT sum(n) AS n FROM usage")).toEqual([{ n: 3 }]);
  });

  it("names every tool and web request there is, so each count can be opened", () => {
    const read = (f: string) => readFileSync(new URL("../src/" + f, import.meta.url), "utf8");
    const names = [
      ...(read("tools.ts") + read("hosted.ts")).matchAll(/\b(?:reg|registerTool)\(\s*"([a-z_]+)"/g),
      ...read("worker.ts").matchAll(/^  \["\/[a-z/]+", "(http_[a-z_]+)"\],$/gm),
    ].map((m) => m[1]);
    expect(names).toEqual(
      expect.arrayContaining(["find_tool", "check_mcp", "my_number", "http_check", "http_claim_verify"]),
    );
    expect(names.filter((name) => !Object.hasOwn(TOOL_NAMES, name))).toEqual([]);
  });

  it("reads the public list once for all its pages, each id once and in order", async () => {
    const { readRecords } = await import("../src/usage-records.js");
    const ids = Array.from({ length: 250 }, (_, i) => `a${String((i * 7) % 250).padStart(3, "0")}.example`);
    const get = vi.fn(async () => Response.json({ ids: [...ids, ids[0]] }));
    vi.stubGlobal("fetch", get);
    try {
      const db = sqlite(),
        seen: unknown[] = [];
      for (let cursor: string | null | undefined, page = 0; page < 20; page++) {
        const r = (await readRecords(
          db,
          new URLSearchParams("metric=acknowledged" + (cursor ? "&cursor=" + cursor : "")),
          D("2031-03-11"),
          SECRET,
        ))!;
        seen.push(...r.records.map((x) => x.subject));
        cursor = r.next_cursor;
        if (!cursor) break;
      }
      expect(seen).toEqual([...ids].sort());
      expect(get).toHaveBeenCalledTimes(1);
      // Two readers who began at different times take turns: one more reading for the second, and none for any later page.
      const page = async (cursor: string | null, now: number) =>
        (await readRecords(
          db,
          new URLSearchParams("metric=acknowledged" + (cursor ? "&cursor=" + cursor : "")),
          now,
          SECRET,
        ))!.next_cursor!;
      let a = await page(null, D("2031-03-11")),
        b = await page(null, D("2031-03-11") + 5000);
      get.mockClear();
      for (let i = 0; i < 2; i++) {
        a = await page(a, D("2031-03-11"));
        b = await page(b, D("2031-03-11") + 5000);
      }
      expect(get).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("uses the same filters for calls, matches, submissions and feedback", async () => {
    const { readRecords } = await import("../src/usage-records.js");
    const db = sqlite(),
      now = D("2031-03-11"),
      at = D("2031-03-10");
    const add = (tool: string, outcome: string) =>
      record(db, "agent:claude", tool, outcome, null, at, { via: "badge", m: "prompt" });
    await add("check_mcp", "ok");
    await add("http_check", "not_found");
    await add("check_mcp", "ambiguous");
    await add("check_mcp", "error");
    await add("mcp_initialize", "ok");
    await add("check_agent", "not_found");
    await add("submit_agent", "queued");
    await add("submit_agent", "already_queued");
    await add("get_agent_nudge", "ok");
    await record(db, "bot", "check_mcp", "ok", null, at);
    const list = async (query: string) => (await readRecords(db, new URLSearchParams(query), now))!.records;
    expect(await list("metric=uses")).toHaveLength(8);
    expect(await list("metric=kind&kind=bot")).toHaveLength(1);
    expect(await list("metric=uses&tool=check_mcp")).toHaveLength(3);
    expect(await list("metric=uses&client=agent%3Aclaude")).toHaveLength(8);
    expect(await list("metric=looked")).toHaveLength(3);
    expect(await list("metric=found")).toHaveLength(2);
    expect(await list("metric=connects")).toHaveLength(1);
    expect(await list("metric=agent_checks")).toHaveLength(1);
    expect(await list("metric=submits")).toHaveLength(1);
    expect(await list("metric=channel&week=2031-03-10&via=badge&m=prompt")).toHaveLength(0);
    expect(await list("metric=channel&week=2031-03-10&via=none&m=none")).toHaveLength(0);
    db.raw.exec(`
      INSERT INTO outcomes(ticket_id,subject,source,evidence,created,outcome,stage,problem,experience_source,decision)
      VALUES('private-id','server:example/tool','private-net','L1','2031-03-10T12:00:00.000Z','failed','auth','timeout','private-group','abandoned');
      INSERT INTO decisions(ticket_id,subject,created,experience_source,decision)
      VALUES('private-choice','agent:demo.example','2031-03-10T11:00:00.000Z','private-group','switched');
    `);
    expect(await list("metric=reports")).toHaveLength(1);
    expect(await list("metric=recent")).toHaveLength(2);
    expect(await list("metric=decisions")).toHaveLength(2);
    expect(await list("metric=switched")).toHaveLength(1);
    const reports = await list("metric=reports&day=2031-03-10");
    expect(reports[0]).toMatchObject({ stage: "auth", problem: "timeout" });
    expect(Object.keys(reports[0]).sort()).toEqual([
      "created",
      "decision",
      "external",
      "instead_of",
      "outcome",
      "problem",
      "stage",
      "subject",
      "used_with",
    ]);
    expect(JSON.stringify(reports)).not.toMatch(/private-|experience_source|ticket_id|asn/);
  });

  it("keeps networks only for real use, not for a bare connection or a crawler", async () => {
    const db = sqlite(),
      at = D("2031-03-04");
    await record(db, "bot", "check_mcp", "ok", await netOf(SECRET, "a", "bot"), at);
    await record(db, "mcp", "mcp_initialize", "ok", await netOf(SECRET, "a", "mcp"), at);
    expect(await netOf(SECRET, "a", "bot")).toBeNull();
    expect(rows(db, "SELECT * FROM usage_nets")).toEqual([]);
    expect(rows(db, "SELECT count(*) AS c FROM usage")).toEqual([{ c: 2 }]);
  });
  it("pauses new network records while records older than 9 days are still there", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_nets VALUES ('2031-03-01', 'k', 'old')");
    await record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-10")); // 9 days: still fine
    await record(db, "script", "check_mcp", "ok", await net("b"), D("2031-03-11")); // 10 days: paused
    expect(rows(db, "SELECT day FROM usage_nets ORDER BY day")).toEqual([{ day: "2031-03-01" }, { day: "2031-03-10" }]);
    expect(rows(db, "SELECT day, n FROM usage ORDER BY day")).toEqual([
      { day: "2031-03-10", n: 1 },
      { day: "2031-03-11", n: 1 },
    ]); // calls still counted
  });
  it("keeps each day's networks and returns in the 7 days after, then clears records older than 8 days, in one step", async () => {
    const db = sqlite();
    for (const [day, ips] of [
      ["2031-03-01", ["a", "b", "c", "d"]],
      ["2031-03-02", ["a"]],
      ["2031-03-03", ["a"]],
      ["2031-03-08", ["b"]],
      ["2031-03-09", ["c"]],
    ] as const)
      for (const ip of ips) await record(db, "script", "check_mcp", "ok", await net(ip), D(day));
    await rollup(db, D("2031-03-09", "00:07:00")); // the 1st: its 7 days after (2nd to 8th) have ended
    expect(days(db)).toEqual([{ day: "2031-03-01", networks: 4, back: 2 }]); // a and b came back; c only on the 9th
    expect(rows(db, "SELECT min(day) AS d FROM usage_nets")).toEqual([{ d: "2031-03-01" }]); // 8 days old: not cleared yet
    await rollup(db, D("2031-03-10", "00:07:00"));
    expect(days(db)).toEqual([
      { day: "2031-03-01", networks: 4, back: 2 },
      { day: "2031-03-02", networks: 1, back: 1 },
    ]);
    expect(rows(db, "SELECT min(day) AS d FROM usage_nets")).toEqual([{ d: "2031-03-02" }]);
    db.raw.exec("DELETE FROM usage_nets WHERE day = '2031-03-01'"); // already kept: never read or worked out again
    await rollup(db, D("2031-03-10", "01:07:00")); // every hour: nothing worked out twice
    expect(days(db)).toHaveLength(2);
    expect(JSON.stringify(days(db))).not.toMatch(/[0-9a-f]{16}/); // kept without any hash
  });
  it("two calls around midnight written in the other order: totals and the calls behind them agree", async () => {
    const db = sqlite(),
      app = async (ip: string) => netOf(SECRET, ip, "agent:claude");
    db.raw.exec("INSERT OR IGNORE INTO chan_start VALUES (1, '2031-02-01')");
    await record(db, "agent:claude", "check_mcp", "ok", await app("a"), D("2031-03-04", "00:00:01"));
    await record(db, "agent:claude", "check_mcp", "ok", await app("a"), D("2031-03-03", "23:59:59"));
    await record(db, "agent:claude", "check_mcp", "ok", await app("b"), D("2031-03-03", "23:59:59"));
    await record(db, "agent:claude", "check_mcp", "ok", await app("b"), D("2031-03-04", "00:00:01"));
    await rollup(db, D("2031-03-12", "00:07:00"));
    for (const { day, networks, back } of days(db) as { day: string; networks: number; back: number }[]) {
      expect(
        rows(
          db,
          `SELECT count(*) AS n FROM usage_marks m JOIN usage_events e ON e.rowid = m.event WHERE m.daily = 1 AND date(e.ts, 'unixepoch') = '${day}'`,
        ),
      ).toEqual([{ n: networks }]);
      expect(rows(db, `SELECT count(*) AS n FROM usage_marks WHERE back_day = '${day}'`)).toEqual([{ n: back }]);
    }
    expect(days(db)).toEqual([
      { day: "2031-03-03", networks: 1, back: 1 },
      { day: "2031-03-04", networks: 2, back: 0 },
    ]);
    expect(rows(db, "SELECT sum(weekly) AS n FROM usage_marks")).toEqual(
      rows(db, "SELECT networks AS n FROM chan_weeks WHERE via = '*'"),
    );
  });
  it("a day whose count is kept already gets no return added to the calls behind it", async () => {
    const db = sqlite(),
      app = async (ip: string) => netOf(SECRET, ip, "agent:claude");
    await record(db, "agent:claude", "check_mcp", "ok", await app("a"), D("2031-03-03"));
    await rollup(db, D("2031-03-11", "00:07:00"));
    await record(db, "agent:claude", "check_mcp", "ok", await app("a"), D("2031-03-10", "23:59:59")); // written after midnight's clean-up
    for (const { day, back } of days(db) as { day: string; back: number }[])
      expect(rows(db, `SELECT count(*) AS n FROM usage_marks WHERE back_day = '${day}'`)).toEqual([{ n: back }]);
  });
  it("a failed hour changes nothing, and the next hour catches up", async () => {
    const db = sqlite();
    await record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-01"));
    db.down = true;
    await expect(rollup(db, D("2031-03-10"))).rejects.toThrow();
    db.down = false;
    expect(days(db)).toEqual([]);
    await rollup(db, D("2031-03-10", "01:07:00"));
    expect(days(db)).toEqual([{ day: "2031-03-01", networks: 1, back: 0 }]);
    expect(rows(db, "SELECT * FROM usage_nets")).toEqual([]);
  });
  it("a network seen with another key is not taken for the same one", async () => {
    const db = sqlite();
    await record(db, "script", "check_mcp", "ok", await net("a"), D("2031-03-01"));
    await record(db, "script", "check_mcp", "ok", await netOf("t".repeat(40), "a", "script"), D("2031-03-02"));
    await rollup(db, D("2031-03-09"));
    expect(days(db)).toEqual([{ day: "2031-03-01", networks: 1, back: 0 }]);
  });
});

describe("record selection and retention", () => {
  const at = Date.parse("2031-03-11T12:00:00.000Z");
  const open = async (db: ReturnType<typeof sqlite>, query: string, now = at) => {
    const { readRecords } = await import("../src/usage-records.js");
    return readRecords(db, new URLSearchParams(query), now, SECRET);
  };
  const next = (query: string, token: string) => query + "&cursor=" + encodeURIComponent(token);
  const report = (
    db: ReturnType<typeof sqlite>,
    id: string,
    created: string,
    subject = "server:demo/tool",
    source = "group-a",
  ) => {
    db.raw
      .prepare(
        `INSERT INTO outcomes
      (ticket_id,subject,source,asn,outcome,evidence,created,experience_source,decision,instead_of)
      VALUES (?,?,'private-source',64512,'worked','L1',?,?,'installed','demo/old')`,
      )
      .run(id, subject, created, source);
  };

  it("1: enforces the exact rolling feedback boundary without cleanup", async () => {
    const db = sqlite();
    const now = Date.parse("2026-12-20T01:00:00.000Z");
    report(db, "old", "2026-11-19T20:00:00.000Z", "server:expired/a");
    report(db, "before", "2026-11-20T00:59:59.999Z", "server:expired/b");
    report(db, "edge", "2026-11-20T01:00:00.000Z", "server:valid/a");
    db.raw.exec(`INSERT INTO decisions VALUES
      ('old-decision','agent:expired.test','2026-11-20T00:59:59.999Z','private','installed',NULL)`);
    const expired = await open(db, "metric=reports&day=2026-11-19", now);
    expect(expired?.records).toEqual([]);
    expect(expired?.history).toContain("30");
    for (const query of [
      "metric=reports&day=2026-11-20",
      "metric=recent",
      "metric=eligible",
      "metric=decisions",
      "metric=installed",
    ]) {
      const page = await open(db, query, now);
      expect(page?.records.map((r) => r.subject)).toEqual(["server:valid/a"]);
      expect(JSON.stringify(page)).not.toMatch(/expired|private-source|64512|old-decision/);
    }
    expect((await open(db, "metric=eligible", now))?.figures?.reports).toBe(1);
    expect((await open(db, "metric=decisions", now))?.figures?.sources).toBe(1);
  });

  it("1: a cursor cannot keep an expired report readable", async () => {
    const db = sqlite();
    report(db, "a", "2031-02-09T12:00:01.000Z", "server:edge/a");
    report(db, "b", "2031-03-10T12:00:00.000Z", "server:new/b");
    const query = "metric=recent&limit=1";
    const first = await open(db, query);
    expect(first?.more).toBe(true);
    const second = await open(db, next(query, first!.next_cursor!), at + 2000);
    expect(second?.records).toEqual([]);
  });

  it("2: traverses tied calls without OFFSET and seeks into the time index", async () => {
    const db = sqlite();
    const ts = Math.floor(at / 1000) - 86400;
    const insert = db.raw.prepare(`INSERT INTO usage_events(ts,client,tool,outcome,subject)
      VALUES (?,'script','http_check','ok',?)`);
    for (let i = 0; i < 351; i++) insert.run(ts, `demo/${i}`);
    const prepare = vi.spyOn(db, "prepare");
    const query = "metric=uses&limit=25";
    const subjects: string[] = [];
    let page = await open(db, query);
    while (page) {
      subjects.push(...page.records.map((r) => String(r.subject)));
      if (!page.more) break;
      page = await open(db, next(query, page.next_cursor!));
    }
    expect(subjects).toEqual(Array.from({ length: 351 }, (_, i) => `demo/${350 - i}`));
    const sql = prepare.mock.calls.map(([s]) => s).join("\n");
    expect(sql).not.toMatch(/\bOFFSET\b/i);
    expect(sql).toContain("INDEXED BY usage_events_time");
    expect(sql).toContain("t.ts = ? AND t.rowid <= ?");
    const plan = rows(
      db,
      `EXPLAIN QUERY PLAN SELECT ts, rowid FROM usage_events
      INDEXED BY usage_events_time WHERE ts = ${ts} AND rowid <= 100
      ORDER BY ts DESC,rowid DESC LIMIT 26`,
    );
    expect(JSON.stringify(plan)).toMatch(/SEARCH.*usage_events_time/i);
    expect(JSON.stringify(plan)).not.toMatch(/TEMP B-TREE/i);
    expect(await open(db, "metric=uses&page=2")).toBeNull();
  });

  it("2: reuses feedback totals and binds cursors to their original filters", async () => {
    const db = sqlite();
    for (let i = 0; i < 7; i++) {
      report(db, String(i), "2031-03-10T12:00:00.000Z", `server:demo/${i}`, `group-${i}`);
    }
    const prepare = vi.spyOn(db, "prepare");
    for (const metric of ["eligible", "decisions"]) {
      const query = `metric=${metric}&limit=2`;
      const a = await open(db, query);
      const b = await open(db, next(query, a!.next_cursor!));
      const c = await open(db, next(query, b!.next_cursor!));
      expect(b?.figures).toEqual(a?.figures);
      expect(c?.figures).toEqual(a?.figures);
      expect(await open(db, next("metric=recent&limit=2", a!.next_cursor!))).toBeNull();
      expect(await open(db, next(query, a!.next_cursor! + "x"))).toBeNull();
      expect(await open(db, next(query, a!.next_cursor!), at + 86400_000)).toBeNull();
    }
    const sql = prepare.mock.calls.map(([s]) => s);
    expect(sql.filter((s) => /WITH eligible AS/.test(s))).toHaveLength(1);
    expect(sql.filter((s) => /WITH choices AS/.test(s))).toHaveLength(1);
    expect(sql.join(" ")).not.toMatch(/\bOFFSET\b/i);
  });

  it("2: finds qualifying replacement reports without repeating the aggregate query", async () => {
    const db = sqlite();
    const date = "2031-03-10T01:00:00.000Z";
    report(db, "a", date, "server:demo/a", "g1");
    report(db, "b", date, "server:demo/a", "g2");
    report(db, "c", date, "server:demo/b", "g1");
    report(db, "d", date, "server:demo/b", "g1");
    const query = "metric=reproduced&limit=1";
    const prepare = vi.spyOn(db, "prepare");
    const a = await open(db, query);
    const b = await open(db, next(query, a!.next_cursor!));
    expect(a?.figures?.reproduced).toBe(1);
    expect([a?.records[0].subject, b?.records[0].subject]).toEqual(["server:demo/a", "server:demo/a"]);
    expect(b?.more).toBe(false);
    expect(prepare.mock.calls.filter(([sql]) => sql.includes("WITH eligible AS"))).toHaveLength(1);
  });

  it("3: caps refusal writes separately and resets the cap the next day", async () => {
    const db = sqlite();
    const { DENIED_MAX, recordDenied } = await import("../src/usage.js");
    for (let i = 0; i < DENIED_MAX + 50; i++) await recordDenied(db, "http_feedback", at);
    expect(rows(db, "SELECT count(*) AS n FROM usage_denied")).toEqual([{ n: DENIED_MAX }]);
    await recordDenied(db, "http_outcome", at + 86400_000);
    expect(rows(db, "SELECT count(*) AS n FROM usage_denied")).toEqual([{ n: DENIED_MAX + 1 }]);
    expect(rows(db, "SELECT * FROM usage_budget")).toEqual([]);
    await record(db, "script", "http_check", "ok", null, at);
    expect(rows(db, "SELECT n FROM usage")).toEqual([{ n: 1 }]);
    const denied = await open(db, "metric=limited&day=2031-03-11");
    expect(denied?.records).toHaveLength(DENIED_MAX);
    expect(JSON.stringify(denied)).not.toMatch(/198\.51|ticket_id|experience_source|hash/);
    await rollup(db, at + 32 * 86400_000);
    expect(rows(db, "SELECT * FROM usage_denied")).toEqual([]);
  });

  it("5: maps every claim result explicitly and fails closed on unknown results", async () => {
    const { claimOutcome, outcomeOf } = await import("../src/tools.js");
    for (const [status, expected] of [
      ["verified", "ok"],
      ["not_verified", "not_verified"],
      ["busy", "busy"],
      ["ineligible", "ineligible"],
      ["unexpected", "error"],
    ]) {
      expect(outcomeOf({ content: [], structuredContent: { claim_status: status } })).toBe(expected);
    }
    expect(claimOutcome({ status: "not_found" })).toBe("not_found");
    expect(claimOutcome({ status: "inactive" })).toBe("ineligible");
    expect(claimOutcome({ status: "unknown" })).toBe("error");
    expect(claimOutcome({ status: "ok" })).toBe("ok");
    expect(claimOutcome({})).toBe("error");
  });

  it("6: excludes unrelated calls and keeps exactly one anonymous return contribution", async () => {
    const db = sqlite();
    const day = (n: number) => Date.parse(`2031-03-${String(n).padStart(2, "0")}T10:00:00Z`);
    const a = await netOf(SECRET, "a", "script"),
      b = await netOf(SECRET, "b", "script");
    await record(db, "script", "http_check", "ok", a, day(1), null, "demo/a");
    await record(db, "script", "http_check", "ok", a, day(1) + 1000, null, "demo/repeat");
    await record(db, "script", "http_check", "ok", b, day(2), null, "demo/b");
    await record(db, "script", "http_check", "ok", null, day(3), null, "demo/no-group");
    await rollup(db, day(9));
    const zero = await open(db, "metric=returns&day=2031-03-01");
    expect(zero?.figures).toEqual({ groups: 1, returned: 0 });
    expect(zero?.records).toEqual([]);
    expect((await open(db, "metric=groups&day=2031-03-01"))?.records.map((r) => r.subject)).toEqual(["demo/a"]);

    const other = sqlite();
    await record(other, "script", "http_check", "ok", a, day(1), null, "demo/first");
    await record(other, "script", "http_check", "ok", b, day(2), null, "demo/unrelated");
    await record(other, "script", "http_check", "ok", a, day(4), null, "demo/return");
    await record(other, "script", "http_check", "ok", a, day(4) + 2000, null, "demo/again");
    await record(other, "script", "http_check", "ok", a, day(5), null, "demo/later");
    await rollup(other, day(11));
    const one = await open(other, "metric=returns&day=2031-03-01");
    expect(one?.figures?.returned).toBe(1);
    expect(one?.records.map((r) => r.subject)).toEqual(["demo/return"]);
    expect(JSON.stringify(one)).not.toContain(a!.hash);
    expect(JSON.stringify(rows(other, "SELECT * FROM usage_marks"))).not.toContain(a!.hash);
    other.raw.exec("DELETE FROM usage_events");
    expect(rows(other, "SELECT * FROM usage_marks")).toEqual([]);
  });

  it("6: distinguishes weekly totals from per-channel contributions and excludes pauses", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO chan_start VALUES (1,'2031-02-01')");
    const net = await netOf(SECRET, "a", "agent:claude");
    const start = Date.parse("2031-03-03T10:00:00Z");
    const add = (i: number, via: string, n: typeof net, name: string) =>
      record(db, "agent:claude", "check_mcp", "ok", n, start + i * 1000, { via, m: "prompt" }, name);
    await add(1, "badge", net, "demo/first");
    await add(2, "badge", net, "demo/repeat");
    await add(3, "share", net, "demo/share");
    await add(4, "badge", null, "demo/missing");
    db.raw.exec("INSERT INTO chan_nets VALUES ('2031-01-01','badge','prompt','old','old')");
    await add(5, "badge", await netOf(SECRET, "b", "agent:claude"), "demo/paused");
    db.raw.exec("DELETE FROM chan_nets WHERE day='2031-01-01'");
    await rollup(db, Date.parse("2031-03-10T00:07:00Z"));
    const query = "metric=channel&week=2031-03-03";
    const all = await open(db, query);
    const badge = await open(db, query + "&via=badge&m=prompt");
    const share = await open(db, query + "&via=share&m=prompt");
    expect(all?.figures?.groups).toBe(1);
    expect(all?.records.map((r) => r.subject)).toEqual(["demo/first"]);
    expect(badge?.records.map((r) => r.subject)).toEqual(["demo/first"]);
    expect(share?.records.map((r) => r.subject)).toEqual(["demo/share"]);
    expect(JSON.stringify(all)).not.toMatch(/demo\/(?:paused|missing|repeat)/);
    expect(JSON.stringify(all)).not.toContain(net!.hash);
  });

  it("7: uses the same seven daily download rows for the board and details", async () => {
    const db = sqlite();
    const days = Array.from({ length: 7 }, (_, i) => ({
      day: `2031-03-${String(i + 4).padStart(2, "0")}`,
      downloads: i + 1,
    }));
    const get = async (url: string) => (url.includes("npmjs") ? { downloads: days } : { stargazers_count: 0 });
    const b = await board(db, at, get);
    expect(b.npm_week).toBe(28);
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => Response.json(await get(String(input))));
    try {
      const query = "metric=downloads&limit=4";
      const a = await open(db, query);
      const c = await open(db, next(query, a!.next_cursor!));
      expect([...a!.records, ...c!.records]).toEqual(days);
      expect(a?.figures?.downloads).toBe(b.npm_week);
      expect(a?.url).toContain("/range/2031-03-04:2031-03-10/");
      expect(c?.more).toBe(false);
      fetcher.mockResolvedValue(Response.json({ downloads: days.slice(1) }));
      expect((await open(db, "metric=downloads"))?.unavailable).toBe(true);
    } finally {
      fetcher.mockRestore();
    }
  });

  it("7: requests star timestamps, follows pagination and discards account data", async () => {
    const db = sqlite();
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        Response.json([{ starred_at: "2031-03-01T01:02:03Z", user: { login: "private-user", id: 42 } }], {
          headers: { link: '<https://api.github.com/example?page=2>; rel="next"' },
        }),
      )
      .mockResolvedValueOnce(Response.json([{ starred_at: "2031-03-02T01:02:03Z", user: { login: "another" } }]))
      .mockResolvedValueOnce(new Response("forbidden", { status: 403 }));
    try {
      const query = "metric=github_stars&limit=1";
      const a = await open(db, query);
      expect(a?.records).toEqual([{ starred_at: "2031-03-01T01:02:03Z" }]);
      expect(JSON.stringify(a)).not.toMatch(/private-user|login|"id"/);
      const headers = new Headers(fetcher.mock.calls[0][1]?.headers);
      expect(headers.get("accept")).toBe("application/vnd.github.star+json");
      const b = await open(db, next(query, a!.next_cursor!));
      expect(b?.records).toEqual([{ starred_at: "2031-03-02T01:02:03Z" }]);
      expect(String(fetcher.mock.calls[1][0])).toContain("page=2");
      expect(b?.more).toBe(false);
      const failed = await open(db, "metric=github_stars");
      expect(failed?.unavailable).toBe(true);
      expect(failed?.records).toEqual([]);
    } finally {
      fetcher.mockRestore();
    }
  });

  it("8 and 12: preserves subject type and eligibility in both languages without tool identifiers", async () => {
    const { renderRecords } = await import("../src/stats.js");
    const db = sqlite();
    report(db, "1", "2031-03-10T10:00:00.000Z", "server:demo.test/tool");
    report(db, "2", "2031-03-10T11:00:00.000Z", "agent:demo.test/tool");
    report(db, "3", "2031-03-10T09:00:00.000Z", "server:demo.test/tool");
    db.raw.exec("UPDATE outcomes SET experience_source=NULL WHERE ticket_id='3'");
    const feedback = (await open(db, "metric=recent"))!;
    const zh = renderRecords(feedback, new URLSearchParams(), true);
    const en = renderRecords(feedback, new URLSearchParams(), false);
    expect(zh).toContain("服务器： demo.test/tool");
    expect(zh).toContain("智能体： demo.test/tool");
    expect(zh).toContain("<td>计入</td>");
    expect(zh).toContain("不计入");
    expect(en).toContain("Server: demo.test/tool");
    expect(en).toContain("Agent: demo.test/tool");
    expect(en).toContain("Counts toward outside feedback?");
    expect(en).toContain("<td>Yes</td>");
    expect(en).toContain("unknown source");
    expect(en).not.toMatch(/\bnetworks?\b/i);
    for (const tool of ["http_check", "mcp_initialize", "get_mcp_transparency_score"]) {
      await record(db, "script", tool, "ok", null, at - 86400_000);
    }
    const calls = (await open(db, "metric=all"))!;
    expect(calls.records.map((r) => r.tool)).toContain("http_check");
    for (const language of [true, false]) {
      const html = renderRecords(calls, new URLSearchParams(), language);
      expect(html).not.toMatch(/http_check|mcp_initialize|get_mcp_transparency_score/);
    }
  });

  it("9: keeps an ordered snapshot across inserts, deletes and midnight", async () => {
    const db = sqlite();
    const time = Date.parse("2031-03-11T23:59:59.000Z");
    for (const [i, name] of ["D", "C", "B", "A"].entries()) {
      report(db, name, `2031-03-10T12:00:0${i}.000Z`, `server:demo/${name}`);
    }
    const query = "metric=recent&limit=2";
    const first = await open(db, query, time);
    expect(first?.records.map((r) => r.subject)).toEqual(["server:demo/A", "server:demo/B"]);
    report(db, "X", "2031-03-11T23:59:59.000Z", "server:demo/X");
    report(db, "Y", "2031-03-10T12:00:00.500Z", "server:demo/Y");
    db.raw.exec("DELETE FROM outcomes WHERE ticket_id='A'");
    const second = await open(db, next(query, first!.next_cursor!), time + 3000);
    expect(second?.records.map((r) => r.subject)).toEqual(["server:demo/C", "server:demo/D"]);
    expect(second?.until).toEqual(first?.until);
    expect(second?.more).toBe(false);
  });

  it("9: merges equal timestamps from both feedback tables without duplicates", async () => {
    const db = sqlite();
    const stamp = "2031-03-10T11:00:00.000Z";
    for (let i = 0; i < 3; i++) {
      report(db, `r${i}`, stamp, `server:demo/r${i}`);
      db.raw
        .prepare(`INSERT INTO decisions VALUES (?,?,?,'source','installed',NULL)`)
        .run(`d${i}`, `agent:d${i}.example`, stamp);
    }
    const query = "metric=recent&limit=2";
    const a = await open(db, query);
    const b = await open(db, next(query, a!.next_cursor!));
    const c = await open(db, next(query, b!.next_cursor!));
    const all = [...a!.records, ...b!.records, ...c!.records];
    expect(all.map((r) => r.subject)).toEqual([
      "agent:d2.example",
      "agent:d1.example",
      "agent:d0.example",
      "server:demo/r2",
      "server:demo/r1",
      "server:demo/r0",
    ]);
    expect(c?.more).toBe(false);
    expect(JSON.stringify(all)).not.toMatch(/_seq|_part|_key|ticket_id|experience_source/);
  });

  it("9: freezes the seven-day call window and excludes backfilled calls", async () => {
    const db = sqlite();
    const start = Date.parse("2031-03-11T23:59:59.000Z");
    for (let i = 0; i < 4; i++)
      await record(db, "script", "http_check", "ok", null, start - 86400_000 + i, null, `demo/${i}`);
    const query = "metric=uses&limit=2";
    const first = await open(db, query, start);
    await record(db, "script", "http_check", "ok", null, start - 2 * 86400_000, null, "demo/new");
    db.raw.exec("DELETE FROM usage_events WHERE subject='demo/3'");
    const second = await open(db, next(query, first!.next_cursor!), start + 3000);
    expect(second?.until).toEqual(first?.until);
    expect(second?.records.map((r) => r.subject)).toEqual(["demo/1", "demo/0"]);
    expect(second?.more).toBe(false);
  });

  it("10: publishes consistent bilingual retention notices on every discovery route", async () => {
    const { handle } = await import("../src/worker.js");
    for (const path of ["/", "/health", "/mcp/server-card", "/openapi.json"]) {
      const response = await handle(new Request("https://w.example" + path));
      const data = JSON.stringify(await response.json());
      expect(data).toContain("30 days");
      expect(data).toContain("30 天");
      expect(data).toContain("https://synthfide.com/privacy/");
      expect(data).toContain("no query text");
      expect(data).toContain("查询原文");
      expect(data).toContain("public server name");
      expect(data).toContain("回报票据");
      expect(data).not.toMatch(/只统计原因|only the reason is counted/i);
    }
  });
});

describe("private page", () => {
  afterEach(async () => {
    vi.useRealTimers();
    (await import("../src/stats.js")).forgetKept();
  });
  const noFetch = async () => {
    throw new Error("offline");
  };
  const data = (key?: string, q = "") =>
    new Request(`https://w.example/stats/data${q}`, { headers: key ? { authorization: `Bearer ${key}` } : {} });
  const OWNER = 268643215,
    O = "https://mcp.example";
  const env = (over: Record<string, unknown> = {}) =>
    ({
      OUTCOMES: sqlite(),
      CLAIM_SECRET: SECRET,
      GITHUB_CLIENT_ID: "cid",
      GITHUB_CLIENT_SECRET: "cs",
      STATS_OWNER_ID: String(OWNER),
      ...over,
    }) as any;
  const setCookies = (r: Response) => r.headers.getSetCookie?.() ?? [r.headers.get("set-cookie") ?? ""];
  /** The whole GitHub sign-in through the Worker, GitHub answering that the account has this id. */
  async function signIn(e: any, id: number, lang = "") {
    const w = await import("../src/worker.js"),
      revoked: string[] = [];
    vi.stubGlobal("fetch", async (u: string, init?: RequestInit) => {
      if (u.startsWith("https://github.com/login/oauth/access_token"))
        return new Response(JSON.stringify({ access_token: "tok" }));
      if (u === "https://api.github.com/user")
        return new Response(JSON.stringify({ id, login: id === OWNER ? "adventurousness" : "someone" }));
      if (u.includes("/applications/cid/token")) {
        revoked.push(String(init?.body));
        return new Response(null, { status: 204 });
      }
      throw new Error("offline");
    });
    const start = await w.handle(new Request(`${O}/stats/login${lang}`), e);
    expect(start.status).toBe(302);
    const loc = new URL(start.headers.get("location")!);
    expect(loc.origin + loc.pathname).toBe("https://github.com/login/oauth/authorize");
    expect(loc.searchParams.get("scope")).toBe("");
    const st = loc.searchParams.get("state")!,
      login = setCookies(start)[0].split(";")[0],
      waits: Promise<unknown>[] = [];
    const cb = await w.handle(
      new Request(`${O}/claim/github/callback?code=c&state=${encodeURIComponent(st)}`, { headers: { cookie: login } }),
      e,
      { waitUntil: (p: Promise<unknown>) => waits.push(p) } as never,
    );
    await Promise.all(waits);
    expect(revoked).toEqual([JSON.stringify({ access_token: "tok" })]); // the GitHub token is given back whoever signed in
    expect(setCookies(cb).some((c) => c.startsWith(login.split("=")[0] + "=;"))).toBe(true);
    const sess = setCookies(cb).find((c) => c.startsWith("sf_stats="));
    vi.stubGlobal("fetch", noFetch);
    return { cb, sess, cookie: sess ? sess.split(";")[0] : "" };
  }
  const get = async (e: any, path: string, headers: Record<string, string> = {}) =>
    (await import("../src/worker.js")).handle(new Request(O + path, { headers }), e);
  const post = async (e: any, path: string, headers: Record<string, string> = {}) =>
    (await import("../src/worker.js")).handle(new Request(O + path, { method: "POST", headers }), e);
  const NUMBERS =
    /只有你能打开|Only you can open|至少|at least|收集到了多少有用的使用经验|How much useful feedback|class="lead"/;

  it("only the owner's GitHub account signs in; anyone else sees a sign-in button and no numbers", async () => {
    vi.stubGlobal("fetch", noFetch);
    const e = env();
    const anon = await get(e, "/stats");
    expect(anon.status).toBe(200);
    const page = await anon.text();
    expect(page).toContain('href="/stats/login"');
    expect(page).not.toMatch(NUMBERS);
    // the owner
    const me = await signIn(e, OWNER);
    expect(me.cb.status).toBe(303);
    expect(me.cb.headers.get("location")).toBe("/stats");
    expect(me.sess).toMatch(/^sf_stats=[^;]+; Path=\/stats; Max-Age=604800; HttpOnly; Secure; SameSite=Lax$/);
    const mine = await (await get(e, "/stats", { cookie: me.cookie })).text();
    expect(mine).toContain("只有你能打开这个页面");
    expect(mine).toContain("收集到了多少有用的使用经验");
    expect(mine).toContain("查后放弃或换用的比例");
    expect(mine).toContain("整体未达标");
    expect(mine).toContain("生成只读口令");
    expect(mine).toContain('<p class="lead">');
    expect(mine).toContain("每周有多少组在查，使用者从哪里来");
    expect((await signIn(e, OWNER, "?lang=en")).cb.headers.get("location")).toBe("/stats?lang=en");
    // anyone else: refused, no session
    const other = await signIn(e, 999);
    expect(other.cb.status).toBe(403);
    expect(other.sess).toBeUndefined();
    expect(await other.cb.text()).toContain("只有网站主人可以");
    // a session made for the owner opens nothing once the owner is someone else, or nobody
    for (const over of [{ STATS_OWNER_ID: "999" }, { STATS_OWNER_ID: "" }, { STATS_OWNER_ID: "adventurousness" }]) {
      const e2 = { ...e, ...over };
      expect(await (await get(e2, "/stats", { cookie: me.cookie })).text()).not.toMatch(NUMBERS);
    }
    expect((await get({ ...e, STATS_OWNER_ID: undefined }, "/stats/login")).status).toBe(503); // no owner configured: no sign-in at all
  });
  it("a session cannot be forged, borrowed from reviews or kept past its time", async () => {
    vi.stubGlobal("fetch", noFetch);
    const e = env(),
      { sign } = await import("../src/claim.js"),
      { isOwner } = await import("../src/stats.js"),
      { deps } = await import("../src/claimhttp.js");
    const exp = Math.floor(Date.now() / 1000) + 3600;
    for (const v of [
      await sign("x".repeat(40), "stats-session", { u: OWNER, exp }),
      await sign(SECRET, "review-session", { u: OWNER, exp }),
      await sign(SECRET, "stats-session", { u: OWNER, exp: Math.floor(Date.now() / 1000) - 1 }),
      await sign(SECRET, "stats-session", { u: String(OWNER), exp }),
      "junk",
    ])
      expect(await (await get(e, "/stats", { cookie: `sf_stats=${v}` })).text()).not.toMatch(NUMBERS);
    const ok = await sign(SECRET, "stats-session", { u: OWNER, exp });
    const req = new Request(O + "/stats", { headers: { cookie: `sf_stats=${ok}` } });
    expect(await isOwner(e, deps(e), req)).toBe(true);
    expect(await isOwner(e, deps(e), req, (exp + 1) * 1000)).toBe(false);
  });
  it("protects both record routes, validates parameters, paginates and escapes output", async () => {
    vi.useFakeTimers({ toFake: ["Date"] }).setSystemTime(new Date("2031-03-11T12:00:00Z"));
    const e = env(),
      db = e.OUTCOMES as ReturnType<typeof sqlite>;
    const { cookie } = await signIn(e, OWNER);
    const token = "sfro_" + "a".repeat(43);
    db.raw
      .prepare("INSERT INTO stats_token (id,hash,owner,created) VALUES (1,?,?,'x')")
      .run(createHash("sha256").update(token).digest("hex"), OWNER);
    const bearer = { authorization: `Bearer ${token}` };
    const page = "/stats/records",
      api = "/stats/data/records";
    for (const path of [page, api]) {
      expect((await get(e, path)).status).toBe(404);
      expect((await get(e, path, { authorization: `Bearer sfro_${"b".repeat(43)}` })).status).toBe(404);
      expect((await post(e, path, { cookie, ...bearer })).status).toBe(404);
    }
    expect((await get(e, page, bearer)).status).toBe(404);
    expect((await get(e, api, { cookie })).status).toBe(404);
    expect((await get(e, api + "?token=" + token)).status).toBe(404);

    for (const q of [
      "metric=unknown",
      "metric=uses&metric=all",
      "metric=uses&limit=201",
      "metric=uses&page=0",
      "metric=uses&page=-1",
      "metric=uses&limit=1.5",
      "metric=uses&day=2031-02-29",
      "metric=uses&tool=unknown",
      "metric=uses&client=agent%3Aprivate",
      "metric=reports&tool=check_mcp",
      "metric=channel&week=2031-03-10&via=badge&m=evil",
      "metric=channel&week=2031-03-11",
      "metric=uses&source=private",
      "metric=uses&day=2031-03-10%27%20OR%201%3D1",
    ]) {
      expect((await get(e, api + "?" + q, bearer)).status).toBe(404);
      expect((await get(e, page + "?" + q, { cookie })).status).toBe(404);
    }

    const ts = Date.parse("2031-03-10T10:00:00Z") / 1000;
    db.raw.prepare("UPDATE usage_event_start SET ts = ? WHERE k = 1").run(ts);
    const insert = db.raw.prepare(
      "INSERT INTO usage_events(ts,client,tool,outcome,subject) VALUES (?,'script','http_check','ok',?)",
    );
    for (let i = 0; i <= 200; i++) insert.run(ts, i === 200 ? "<img src=x onerror=alert(1)>&" : "demo/" + i);
    const q = "?metric=uses&day=2031-03-10&limit=200";
    const json = await get(e, api + q, bearer);
    expect(json.status).toBe(200);
    expect(json.headers.get("cache-control")).toBe("no-store, private");
    const text = await json.text(),
      first = JSON.parse(text);
    expect(text).not.toContain("<img");
    expect(first.records).toHaveLength(200);
    expect(first.more).toBe(true);
    expect(first.records[0].subject).toContain("<img");
    expect(first.records[199].subject).toBe("demo/1");
    expect(first.next_cursor).toEqual(expect.any(String));
    const second = await (await get(e, api + q + "&cursor=" + encodeURIComponent(first.next_cursor), bearer)).json();
    expect(second.records).toHaveLength(1);
    expect(second.records[0].subject).toBe("demo/0");
    expect(second.more).toBe(false);

    const response = await get(e, page + q, { cookie });
    expect(response.status).toBe(200);
    expect(response.headers.get("content-security-policy")).toContain("default-src 'none'");
    const markup = await response.text();
    expect(markup).toContain("&lt;img src=x onerror=alert(1)&gt;&amp;");
    expect(markup).not.toContain("<img");
    expect(markup).toContain("下一页");
    expect(markup).toContain("2031-03-10 10:00:00");

    const old = await get(e, page + "?metric=uses&day=2031-03-09", { cookie });
    expect(await old.text()).toContain("这一天之前只存了合计数");
    const expired = await (await get(e, api + "?metric=uses&day=2031-01-01", bearer)).json();
    expect(expired.records).toEqual([]);
    expect(expired.history).toContain("30 天");

    db.raw.exec("DELETE FROM stats_token");
    expect((await get(e, api + q, bearer)).status).toBe(404);
  });

  it("links each dashboard metric to its corresponding records", async () => {
    const db = sqlite(),
      at = Date.parse("2031-03-10T06:00:00Z");
    await record(db, "agent:claude", "check_mcp", "ok", null, at);
    const b = await board(db, Date.parse("2031-03-11T06:00:00Z"), noFetch);
    const markup = render(b, true);
    for (const metric of [
      "uses",
      "kind",
      "looked",
      "found",
      "web_looked",
      "web_missed",
      "reports",
      "agent_checks",
      "submits",
      "connects",
      "recent",
    ])
      expect(markup).toContain(`/stats/records?metric=${metric}`);
    expect(markup).toContain("tool=check_mcp");
    expect(markup).toContain("client=agent%3Aclaude");
    expect(markup).toContain("day=2031-03-10");
    expect(markup).toContain("查看记录");
    expect(render(b, false)).toContain("View records");
  });

  it("the old key link and old key header open nothing", async () => {
    vi.stubGlobal("fetch", noFetch);
    const e = env({ STATS_KEY_SHA256: HASH });
    for (const r of [
      await get(e, "/stats/data", { authorization: `Bearer ${KEY}` }),
      await get(e, `/stats/data?key=${KEY}`),
      await get(e, `/stats/${KEY}`),
      await get(e, "/stats/%E0%A4%A"),
    ]) {
      expect(r.status).toBe(404);
      expect(await r.text()).not.toMatch(NUMBERS);
    }
    expect(await (await get(e, `/stats#${KEY}`)).text()).not.toMatch(NUMBERS);
  });
  it("the read-only token: made, replaced and revoked by the owner on this page only; it reads JSON and nothing else", async () => {
    vi.stubGlobal("fetch", noFetch);
    const e = env(),
      { cookie } = await signIn(e, OWNER),
      own = { cookie, origin: O };
    // the owner's forms refuse anything but a POST from this site with the owner's session
    for (const [h, m] of [
      [{ cookie }, "POST"],
      [{ cookie, origin: "https://evil.example" }, "POST"],
      [{ origin: O }, "POST"],
      [own, "GET"],
    ] as const) {
      const r = m === "POST" ? await post(e, "/stats/token", h) : await get(e, "/stats/token", h);
      expect(r.status).toBe(404);
    }
    expect(rows(e.OUTCOMES, "SELECT * FROM stats_token")).toEqual([]);
    const made = await post(e, "/stats/token", own);
    expect(made.status).toBe(200);
    const text = await made.text(),
      t = /sfro_[A-Za-z0-9_-]{43}/.exec(text)![0];
    expect(text).toContain("复制给 Claude 的话");
    expect(text).toContain(`${O}/stats/data`);
    expect(made.headers.get("content-security-policy")).toContain("form-action 'self'");
    expect(JSON.stringify(rows(e.OUTCOMES, "SELECT * FROM stats_token"))).not.toContain(t); // only its hash is kept
    const bearer = { authorization: `Bearer ${t}` };
    const data = await get(e, "/stats/data", bearer);
    expect(data.status).toBe(200);
    expect(data.headers.get("content-type")).toContain("application/json");
    const j = await data.json();
    expect(j.read_only).toBe(true);
    // the token reads the same report details as the owner's page, never a network or ticket id
    expect(j.recent_reports).toEqual([]);
    expect(JSON.stringify(j)).not.toMatch(/experience_source|"source"|asn|ticket_id/);
    expect(Array.isArray(j.days)).toBe(true);
    expect(await (await get(e, "/stats", { cookie })).text()).toMatch(
      /最近一次读取 \d{4}-\d\d-\d\d \d\d:\d\d（世界标准时间）/,
    );
    // the token reads, and only reads: no page, no forms, no other method
    expect(await (await get(e, "/stats", bearer)).text()).not.toMatch(NUMBERS);
    for (const p of ["/stats/token", "/stats/token/revoke", "/stats/signout", "/stats/data"])
      expect((await post(e, p, { ...bearer, origin: O })).status).toBe(404);
    expect(rows(e.OUTCOMES, "SELECT COUNT(*) AS n FROM stats_token")).toEqual([{ n: 1 }]);
    expect((await get(e, "/stats/data", { authorization: `Bearer ${t.slice(0, -1)}x` })).status).toBe(404);
    // replaced: the old one stops working
    const t2 = /sfro_[A-Za-z0-9_-]{43}/.exec(await (await post(e, "/stats/token", own)).text())![0];
    expect(t2).not.toBe(t);
    expect((await get(e, "/stats/data", bearer)).status).toBe(404);
    expect((await get(e, "/stats/data", { authorization: `Bearer ${t2}` })).status).toBe(200);
    // revoked: nothing works
    const rv = await post(e, "/stats/token/revoke", own);
    expect(rv.status).toBe(303);
    expect((await get(e, "/stats/data", { authorization: `Bearer ${t2}` })).status).toBe(404);
    expect(await (await get(e, "/stats", { cookie })).text()).toContain("生成只读口令");
    // a token reads only while the owner who made it is the configured owner
    const t3 = /sfro_[A-Za-z0-9_-]{43}/.exec(await (await post(e, "/stats/token", own)).text())![0],
      b3 = { authorization: `Bearer ${t3}` };
    expect((await get(e, "/stats/data", b3)).status).toBe(200);
    for (const o of ["999", "", undefined])
      expect((await get({ ...e, STATS_OWNER_ID: o }, "/stats/data", b3)).status).toBe(404);
    // when the token cannot be read, the page says so and still offers to revoke (never "no token")
    e.OUTCOMES.down = true;
    const blind = await (await get(e, "/stats", { cookie })).text();
    e.OUTCOMES.down = false;
    expect(blind).toContain("暂时读不到是否有口令在用");
    expect(blind).toContain('action="/stats/token/revoke"');
    expect(blind).not.toContain("生成只读口令");
    // signing out clears the session cookie
    const out = await post(e, "/stats/signout", own);
    expect(setCookies(out)[0]).toMatch(/^sf_stats=; Path=\/stats; Max-Age=0/);
  });
  it("every answer under /stats is kept out of caches, also a refusal, a limit or an error", async () => {
    const w = await import("../src/worker.js");
    const busy = { limit: async () => ({ success: false }) };
    const t = "sfro_" + "a".repeat(43);
    for (const [req, env] of [
      [new Request("https://w.example/stats/data", { method: "OPTIONS" }), {}],
      [data(t), { LIMITER: busy }],
      [
        data(t),
        {
          OUTCOMES: {
            prepare: () => {
              throw new Error("x");
            },
          },
        },
      ],
    ] as const) {
      const r = await w.handle(req, env as never);
      expect(r.headers.get("cache-control")).toBe("no-store, private");
    }
    expect(
      (await w.handle(new Request("https://w.example/health"), {} as never)).headers.get("cache-control"),
    ).not.toBe("no-store, private");
  });
  it("a token read writes its time at most every 10 minutes", async () => {
    const { readerOk, USED_EVERY_MS } = await import("../src/stats.js");
    const e = env(),
      t = "sfro_" + "b".repeat(43),
      at = Date.parse("2026-12-19T06:00:00Z");
    e.OUTCOMES.raw
      .prepare("INSERT INTO stats_token (id, hash, owner, created) VALUES (1, ?, ?, 'x')")
      .run(createHash("sha256").update(t).digest("hex"), OWNER);
    const used = () => rows(e.OUTCOMES, "SELECT used FROM stats_token")[0].used;
    expect(await readerOk(e, e.OUTCOMES, `Bearer ${t}`, at)).toBe(true);
    expect(used()).toBe("2026-12-19T06:00:00.000Z");
    expect(await readerOk(e, e.OUTCOMES, `Bearer ${t}`, at + USED_EVERY_MS - 1)).toBe(true);
    expect(used()).toBe("2026-12-19T06:00:00.000Z");
    expect(await readerOk(e, e.OUTCOMES, `Bearer ${t}`, at + USED_EVERY_MS + 1)).toBe(true);
    expect(used()).not.toBe("2026-12-19T06:00:00.000Z");
  });
  it("reads at the same moment write the time once, and kept numbers never cross databases", async () => {
    const { readerOk, boardForReader } = await import("../src/stats.js");
    const e = env(),
      t = "sfro_" + "c".repeat(43),
      at = Date.parse("2026-12-19T06:00:00Z");
    e.OUTCOMES.raw
      .prepare("INSERT INTO stats_token (id, hash, owner, created) VALUES (1, ?, ?, 'x')")
      .run(createHash("sha256").update(t).digest("hex"), OWNER);
    let writes = 0;
    const prep = e.OUTCOMES.prepare;
    e.OUTCOMES.prepare = (sql: string) => {
      const st = prep(sql);
      if (!/^UPDATE/.test(sql)) return st;
      return {
        ...st,
        bind: (...v: unknown[]) => {
          const b = st.bind(...v);
          return {
            ...b,
            run: async () => {
              const r = await b.run();
              writes += r.meta.changes;
              return r;
            },
          };
        },
      } as never;
    };
    expect(await Promise.all([1, 2, 3].map(() => readerOk(e, e.OUTCOMES, `Bearer ${t}`, at)))).toEqual([
      true,
      true,
      true,
    ]);
    expect(writes).toBe(1);
    const a = sqlite(),
      b = sqlite(),
      made: unknown[] = [];
    const make = async (db: DB) => {
      made.push(db);
      return { today: db === a ? "A" : "B" } as never as Board;
    };
    expect((await boardForReader(a, at, make)).today).toBe("A");
    expect((await boardForReader(b, at + 1, make)).today).toBe("B");
    expect((await boardForReader(a, at + 2, make)).today).toBe("A");
    expect(made).toEqual([a, b]); // a's numbers were kept, and b got its own
    expect((await boardForReader(a, at + 61_000, make)).today).toBe("A");
    expect(made.length).toBe(3); // after a minute they are read again
  });
  it("the page holds no key, needs no script to show the numbers and runs only its own copy-button script", async () => {
    vi.stubGlobal("fetch", noFetch);
    const e = env(),
      { cookie } = await signIn(e, OWNER);
    for (const [lang, q] of [
      [null, ""],
      ["en", "?lang=en"],
    ] as const) {
      const r = await get(e, "/stats" + q, { cookie });
      const t = await r.text();
      expect(r.headers.get("cache-control")).toBe("no-store, private");
      expect(r.headers.get("x-robots-tag")).toContain("noindex");
      // its own forms POST with the page's origin: "no-referrer" would make the browser send "Origin: null" and refuse them
      expect(r.headers.get("referrer-policy")).toBe("same-origin");
      expect(r.headers.get("content-security-policy")).toContain("script-src 'self'");
      expect(t).toContain(lang ? "How Synthfide is used" : "使用情况");
      expect(t).toMatch(lang ? /at least/ : /至少/);
      expect(t).toContain(lang ? 'href="/stats"' : 'href="/stats?lang=en"');
    }
    const js = await (await get(e, "/stats/app.js")).text();
    expect(js).toContain("clipboard");
    expect(js).not.toMatch(/fetch|location/);
  });
  it("shows individual reports only to the owner, with translated labels and escaped names", async () => {
    vi.useFakeTimers({ toFake: ["Date"] }).setSystemTime(new Date("2026-12-20T12:00:00Z"));
    const db = sqlite(),
      e = env({ OUTCOMES: db }),
      { cookie } = await signIn(e, OWNER);
    db.raw.exec(`
      INSERT INTO outcomes (ticket_id, subject, source, asn, experience_source, evidence, created, outcome, stage, problem, decision, instead_of, used_with)
      VALUES ('private-ticket', 'server:demo/<img>&', 'private-source', 6451234, 'private-group', 'L1',
        '2026-12-19T09:05:00.000Z', 'partly', 'auth', 'timeout', 'checking', 'old/<b>', '["side/<script>", "side/second"]'),
        ('t2', 'server:demo/ok', 's', NULL, NULL, 'L1', '2026-12-18T10:00:00.000Z', 'worked', NULL, NULL, 'installed', NULL, NULL),
        ('t3', 'server:demo/bad', 's', NULL, NULL, 'L1', '2026-12-17T10:00:00.000Z', 'failed', 'call', 'wrong_result', 'abandoned', NULL, 'bad json');
      INSERT INTO decisions (ticket_id, subject, created, experience_source, decision, instead_of)
      VALUES ('private-choice', 'agent:demo.latest', '2026-12-20T08:00:00.000Z', 'private-net', 'switched', 'demo/previous');
    `);

    const zh = await (await get(e, "/stats", { cookie })).text();
    const en = await (await get(e, "/stats?lang=en", { cookie })).text();

    for (const html of [zh, en]) {
      expect(html).not.toMatch(/private-(ticket|source|group|choice|net)|6451234|ticket_id|experience_source|\basn\b/);
      expect(html).not.toMatch(/server:demo|agent:demo|<img>|<b>|<script>|bad json/);
      for (const name of [
        "demo.latest",
        "demo/previous",
        "demo/&lt;img&gt;&amp;",
        "old/&lt;b&gt;",
        "side/&lt;script&gt;",
        "side/second",
      ])
        expect(html).toContain(name);
      expect(html.indexOf("demo.latest")).toBeLessThan(html.indexOf("demo/&lt;img&gt;"));
      expect(html.indexOf("demo/&lt;img&gt;")).toBeLessThan(html.indexOf("demo/ok"));
      expect(html.indexOf("demo/ok")).toBeLessThan(html.indexOf("demo/bad"));
    }

    for (const value of [
      "最近收到的反馈",
      "2026-12-19 09:05（世界标准时间）",
      "没说结果",
      "部分能用",
      "登录或授权时",
      "等了太久也没收到回复",
      "还在考虑",
      "替代了",
      "一起使用",
      "<td>能用</td>",
      "<td>不能用</td>",
      "使用工具时",
      "结果不对",
      "已安装或使用",
      "决定放弃",
    ])
      expect(zh).toContain(value);
    expect(zh).toMatch(/<td>没说结果<\/td><td>—<\/td>\s*<td>—<\/td><td>换用其他工具<\/td>/);

    for (const value of [
      "Recent reports",
      "2026-12-19 09:05 (Greenwich time)",
      "No result reported",
      "partly worked",
      "Signing in or granting access",
      "Waited too long for a reply",
      "Still looking into it",
      "Replaced old/",
      "Used with side/",
      "<td>worked</td>",
      "<td>failed</td>",
      "The result was wrong",
      "Chose another tool",
    ])
      expect(en).toContain(value);

    // Decision-only reports appear in the list without inflating usage feedback totals.
    expect(zh).toContain('<div class="v">3</div><div class="l">近 7 天收到的使用反馈');
    expect(en).toContain('<div class="v">3</div><div class="l">Usage feedback in 7 days');
    expect(zh).not.toContain('至少 3</div><div class="l">近 7 天收到的使用反馈');
    expect(en).not.toContain('at least 3</div><div class="l">Usage feedback in 7 days');

    // Anonymous visitors never see individual reports; the owner's read-only token reads the same details as JSON.
    const token = "sfro_" + "a".repeat(43);
    db.raw
      .prepare("INSERT INTO stats_token (id, hash, owner, created) VALUES (1, ?, ?, 'x')")
      .run(createHash("sha256").update(token).digest("hex"), OWNER);
    const prepare = vi.spyOn(db, "prepare");
    expect(await (await get(e, "/stats")).text()).not.toMatch(/最近收到的反馈|demo\.latest/);
    const data = await get(e, "/stats/data", { authorization: `Bearer ${token}` });
    expect(data.status).toBe(200);
    const body = await data.text(),
      j = JSON.parse(body);
    expect(body).not.toMatch(/private-|6451234|experience_source|ticket_id|"source"|"asn"/);
    expect(j.recent_reports.map((r: { subject: string }) => r.subject)).toEqual([
      "agent:demo.latest",
      "server:demo/<img>&",
      "server:demo/ok",
      "server:demo/bad",
    ]);
    expect(j.recent_reports[1]).toMatchObject({
      outcome: "partly",
      stage: "auth",
      problem: "timeout",
      decision: "checking",
      instead_of: "old/<b>",
    });
    expect(prepare.mock.calls.length).toBeGreaterThan(0);
    const detail = await get(e, "/stats/data/records?metric=reports&day=2026-12-19", {
      authorization: `Bearer ${token}`,
    });
    const detailText = await detail.text();
    expect(detail.status).toBe(200);
    expect(detailText).not.toMatch(/private-|6451234|experience_source|ticket_id|"source"|"asn"|<img>|<script>/);
    const details = JSON.parse(detailText);
    expect(details.records).toHaveLength(1);
    expect(details.records[0]).toEqual(j.recent_reports[1]);
    const ownerDetail = await (await get(e, "/stats/records?metric=reports&day=2026-12-19", { cookie })).text();
    expect(ownerDetail).toContain("登录或授权时");
    expect(ownerDetail).toContain("等了太久也没收到回复");
    expect(ownerDetail).toContain("demo/&lt;img&gt;&amp;");
    expect(ownerDetail).not.toMatch(/private-|6451234|<img>|<script>|<b>/);
  });

  it("says whether each report is about a server or an agent with the same name", async () => {
    vi.useFakeTimers({ toFake: ["Date"] }).setSystemTime(new Date("2026-12-20T12:00:00Z"));
    const db = sqlite(),
      e = env({ OUTCOMES: db }),
      { cookie } = await signIn(e, OWNER);
    db.raw.exec(`
      INSERT INTO outcomes (ticket_id, subject, source, evidence, created, outcome)
      VALUES ('a1', 'agent:demo.test/tool', 's', 'L1', '2026-12-19T10:00:00.000Z', 'worked'),
        ('s1', 'server:demo.test/tool', 's', 'L1', '2026-12-18T10:00:00.000Z', 'failed');
    `);
    const zh = await (await get(e, "/stats", { cookie })).text();
    const en = await (await get(e, "/stats?lang=en", { cookie })).text();
    expect(zh).toContain("服务器或智能体");
    expect(zh).toContain("智能体： demo.test/tool");
    expect(zh).toContain("服务器： demo.test/tool");
    expect(en).toContain("Server or agent");
    expect(en).toContain("Agent: demo.test/tool");
    expect(en).toContain("Server: demo.test/tool");
    expect(zh.indexOf("智能体： demo.test/tool")).toBeLessThan(zh.indexOf("服务器： demo.test/tool"));
  });

  it("distinguishes an empty list from failed reads, including synchronous errors", async () => {
    const db = sqlite(),
      e = env({ OUTCOMES: db }),
      { cookie } = await signIn(e, OWNER);
    const page = async (q = "") => {
      const response = await get(e, "/stats" + q, { cookie });
      expect(response.status).toBe(200);
      return response.text();
    };

    expect(await page()).toContain("近 30 天还没有收到反馈");
    expect(await page("?lang=en")).toContain("No reports received in the last 30 days");

    db.down = true;
    expect(await page("?lang=en")).toContain("We can’t read recent reports right now.");
    db.down = false;

    const prepare = db.prepare.bind(db);
    db.prepare = (sql: string) => {
      if (/ORDER BY created DESC LIMIT 50/.test(sql)) throw new Error("offline");
      return prepare(sql);
    };
    const partial = await page();
    expect(partial).toContain("暂时读不到最近的反馈");
    expect(partial).toContain('<div class="v">0</div><div class="l">近 7 天收到的使用反馈');
    expect(partial).not.toContain("还没有收到反馈");

    db.prepare = () => {
      throw new Error("offline");
    };
    const html = await page();
    expect(html).toContain("暂时读不到最近的反馈");
    expect(html).not.toContain("还没有收到反馈");
  });

  it("limits the combined list to the newest 50 reports within 30 days", async () => {
    const { recentReports } = await import("../src/usage.js");
    const db = sqlite(),
      now = Date.parse("2026-12-20T12:00:00Z"),
      start = now - 30 * 86400_000;
    const add = db.raw.prepare(
      "INSERT INTO decisions (ticket_id, subject, created, decision) VALUES (?, ?, ?, 'checking')",
    );

    for (const time of [start - 1, start, now + 1])
      add.run(String(time), "agent:demo.test", new Date(time).toISOString());

    const boundary = await recentReports(db, now);
    expect(boundary).toHaveLength(1);
    expect(boundary?.[0].created).toBe(new Date(start).toISOString());
    expect(boundary?.[0].outcome).toBeNull();

    for (let i = 1; i <= 50; i++) add.run(String(i), "server:demo/" + i, new Date(now - i).toISOString());

    db.raw
      .prepare(
        "INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created) VALUES ('t', 'server:demo/new', 's', 'worked', 'L1', ?)",
      )
      .run(new Date(now).toISOString());

    const list = await recentReports(db, now);
    expect(list).toHaveLength(50);
    expect(list?.[0]).toEqual({
      subject: "server:demo/new",
      created: new Date(now).toISOString(),
      outcome: "worked",
      stage: null,
      problem: null,
      decision: null,
      instead_of: null,
      used_with: null,
      external: 0,
    });
    expect(list?.[49].subject).toBe("server:demo/49");
    expect(await recentReports(undefined, now)).toBeUndefined();
  });

  it("shows distinct decision counts and the union share over 30 finished days only", async () => {
    const db = sqlite(),
      today = "2026-12-19",
      data = await board(db, Date.parse(today), noFetch);
    const page = async (zh: boolean) => render(data, zh, undefined, await decisions(db, today));
    expect(await page(false)).toContain('no data</div><div class="l">Abandoned or switched after checking');
    const insert = db.raw.prepare(`INSERT INTO decisions (ticket_id, subject, created, experience_source, decision)
      VALUES (?, 'server:com.demo/current', ?, ?, ?)`);
    insert.run("1", "2026-11-19", "a", "installed");
    insert.run("2", "2026-12-18", "b", "abandoned");
    insert.run("3", "2026-12-18", "b", "switched");
    insert.run("4", "2026-12-18", "c", "checking");
    insert.run("5", "2026-11-18", "d", "abandoned");
    insert.run("6", today, "e", "switched");
    expect(await decisions(db, today)).toEqual({
      installed: 1,
      abandoned: 1,
      switched: 1,
      checking: 1,
      sources: 3,
      abandoned_or_switched: 1,
    });
    const zh = await page(true);
    expect(zh).toContain('33%</div><div class="l">查后放弃或换用的比例');
    expect(zh).toContain("在反馈了决定的 3 组中，有 1 组放弃或换用了别的工具");
    expect(zh).toContain("两种都做过也只算一次");
    expect(await page(false)).toContain("1 of 3 groups that reported a decision stopped or switched");
    db.down = true;
    expect(await page(true)).toContain("暂时读不到决定数量");
  });
  it("shows the four trial counts and all three inclusive targets over the last 30 finished days", async () => {
    const db = sqlite(),
      today = "2026-12-19",
      data = await board(db, Date.parse(today), noFetch);
    const insert = db.raw
      .prepare(`INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created, experience_source, instead_of, used_with)
      VALUES (?, 'server:com.demo/current', 'subject-hash', 'worked', 'L1', ?, ?, ?, ?)`);
    let i = 0;
    const add = (source: string | null, old: string | null = null, withOthers = false, day = "2026-12-18") =>
      insert.run(String(++i), day + "T00:00:00Z", source, old, withOthers ? '["com.demo/other"]' : null);
    add(null); // before migration
    add("future", "com.demo/c", false, today);
    add("past", "com.demo/c", false, "2026-11-18");
    for (const s of ["0", "1"]) {
      add(s, "com.demo/a", true, "2026-11-19");
      add(s, "com.demo/b");
    }
    add("0", "com.demo/c");
    add("1", null, true);
    for (let n = 0; n < 23; n++) add(String(n % 9));
    const before = await experience(db, today);
    expect(before).toEqual({ sources: 9, reports: 29, with_experience: 6, reproduced: 2, reached: false });
    const below = render(data, true, before);
    expect(below.match(/未达标/g)).toHaveLength(4);
    expect(below).toContain("目标 10 组，还差 1 组");
    expect(below).toContain("目标 30 份，还差 1 份");
    expect(below).toContain("目标 3 条，还差 1 条");
    const belowEn = render(data, false, before);
    expect(belowEn).toContain("Target 10. 1 more needed.");
    expect(belowEn).toContain("Target 30. 1 more needed.");
    expect(belowEn).toContain("Target 3. 1 more needed.");
    add("9", "com.demo/c");
    const after = await experience(db, today);
    expect(after).toEqual({ sources: 10, reports: 30, with_experience: 7, reproduced: 3, reached: true });
    const zh = render(data, true, after);
    for (const [n, label] of [
      [10, "提供反馈的使用者组数"],
      [30, "收到的有效反馈"],
      [7, "提到替代或搭配工具的反馈"],
      [3, "多组使用者都换成功的方案"],
    ])
      expect(zh).toContain(`<div class="v">${n}</div><div class="l">${label}</div>`);
    expect(zh.match(/已达标/g)).toHaveLength(4);
    expect(render(data, false, after)).toContain("All three targets met.");
    expect(zh).not.toContain("还差");
    const above = render(data, true, { sources: 15, reports: 50, with_experience: 20, reproduced: 6, reached: true });
    expect(above.match(/已达标/g)).toHaveLength(4);
    expect(above).not.toContain("还差");
    const empty = render(data, true, { sources: 0, reports: 0, with_experience: 0, reproduced: 0, reached: false });
    expect(empty).toContain("目标 10 组，还差 10 组");
    expect(empty).toContain("目标 30 份，还差 30 份");
    expect(empty).toContain("目标 3 条，还差 3 条");
    for (const change of ["experience_source = '1'", "experience_source = NULL", "outcome = 'partly'"]) {
      db.raw.exec(`SAVEPOINT less; UPDATE outcomes SET ${change} WHERE ticket_id = '${i}'`);
      expect((await experience(db, today))?.reached).toBe(false);
      db.raw.exec("ROLLBACK TO less; RELEASE less");
    }
    db.down = true;
    const unavailable = render(data, true, await experience(db, today));
    expect(unavailable).toContain("使用经验数据暂时读不到");
    expect(unavailable).not.toContain("还差");
    expect(unavailable).not.toContain("未达标");
  });
  it("reads the numbers from the database, by calendar day", async () => {
    const db = sqlite(),
      n = await netOf(SECRET, "a", "agent:claude"),
      at = Date.parse("2026-12-18T05:00:00Z");
    await record(db, "agent:claude", "check_mcp", "ok", n, at);
    await record(db, "agent:claude", "check_mcp", "not_found", n, at);
    await record(db, "agent:cursor", "mcp_initialize", "ok", null, at);
    await record(db, "bot", "check_mcp", "ok", null, at);
    await record(db, "script", "check_mcp", "ok", null, Date.parse("2026-12-11T05:00:00Z")); // 8 days before today: not in the last 7 days
    db.raw.exec("INSERT INTO usage_days VALUES ('2026-12-10', 17, 5, 'x')");
    db.raw.exec(
      "INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created) VALUES ('t', 's', 'x', 'worked', 'e', '2026-12-18T05:00:00Z')",
    );
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), async (u) =>
      u.includes("npmjs")
        ? { downloads: Array.from({ length: 7 }, (_, i) => ({ day: `2026-12-${12 + i}`, downloads: 6 })) }
        : { stargazers_count: 7 },
    );
    expect(b.days[0]).toMatchObject({
      day: "2026-12-18",
      uses: 2,
      found: 1,
      looked: 2,
      connects: 1,
      networks: 1,
      reports: 1,
      agents: { claude: 2 },
      connect_agents: { cursor: 1 },
      by_kind: { agent: 2, bot: 1 },
    });
    expect(b.days[1]).toMatchObject({ day: "2026-12-17", missing: false, uses: 0 }); // counting had begun: a real 0
    expect(b.days[7]).toMatchObject({ day: "2026-12-11", uses: 1 });
    expect(b.days[8]).toEqual({ day: "2026-12-10", missing: true, networks: 17, returning: 5 }); // before counting began
    expect(b).toMatchObject({
      npm_week: 42,
      github_stars: 7,
      claimed: 0,
      early_held: 0,
      reports: true,
      nets: true,
      usage: true,
    });
    const t = render(b, true);
    expect(t).toContain("截至 2026-12-18");
    expect(t).toContain("2026-12-10 使用过的组中，之后 7 天又来使用的比例");
    expect(t).toMatch(/<div class="v">29%<\/div><div class="l">7 天内回来使用的比例/);
    expect(t).toMatch(/<div class="v">至少 2<\/div><div class="l">昨天使用了多少次/);
    expect(t).toContain("近 7 天各类工具合计至少使用了 2 次");
  });
  it("shows how agents pass Synthfide on: agent checks, submitted cards and confirmed agents; notes given out earlier are not shown", async () => {
    const db = sqlite(),
      at = Date.parse("2026-12-18T05:00:00Z");
    for (const [tool, outcome] of [
      ["check_agent", "ok"],
      ["http_agent", "not_found"],
      ["submit_agent", "queued"],
      ["http_submit", "already_listed"],
      ["http_submit", "error"],
      ["get_agent_nudge", "ok"],
      ["http_nudge", "ok"],
      ["http_nudge", "not_found"],
    ])
      await record(db, "agent:claude", tool, outcome, null, at);
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), async (u) =>
      u.includes("acknowledged") ? { ids: ["a", "b", "c"] } : {},
    );
    expect(b.days[0]).toMatchObject({ agent_checks: 2, submits: 1 });
    expect(b.acknowledged).toBe(3);
    const t = render(b, false);
    expect(t).not.toContain("Instructions collected");
    expect(t).toMatch(/<div class="v">at least 1<\/div><div class="l">New AI profiles submitted in 7 days/);
    expect(t).toMatch(/<div class="v">3<\/div><div class="l">AI assistants that confirmed or linked their profile/);
    expect(t).toMatch(/<div class="v">at least 2<\/div><div class="l">AI assistant checks in 7 days/);
  });
  it("each part is read on its own: one that fails says so and leaves the others", async () => {
    const db = sqlite();
    db.raw.exec(
      "INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created) VALUES ('t', 's', 'x', 'worked', 'e', '2026-12-18T05:00:00Z')",
    );
    db.raw.exec("INSERT INTO usage_days VALUES ('2026-12-10', 100, 20, 'x')");
    const real = db.prepare.bind(db);
    const failing = (bad: RegExp) => ({
      ...db,
      prepare: (sql: string) =>
        bad.test(sql)
          ? ({
              bind: () => ({
                all: async () => {
                  throw new Error("x");
                },
              }),
            } as never)
          : real(sql),
    });
    const b = await board(failing(/FROM usage WHERE|FROM usage$/), Date.parse("2026-12-19T06:00:00Z"), async () => ({
      downloads: Array.from({ length: 7 }, (_, i) => ({ day: `2026-12-${12 + i}`, downloads: i === 0 ? 3 : 1 })),
    }));
    expect([b.usage, b.nets, b.npm_week, b.days[0].reports]).toEqual([false, true, 9, 1]);
    const t = render(b, true);
    expect(t).toContain("使用次数暂时读不到");
    expect(t).not.toContain("还没有数字");
    expect(t).toContain("20%");
    const c = await board(failing(/usage_days/), Date.parse("2026-12-19T06:00:00Z"), noFetch);
    expect([c.usage, c.nets]).toEqual([true, false]);
    expect(render(c, true)).toContain("使用者组数和回访比例暂时读不到");
    expect(render(c, false)).toContain("User group counts and return rates could not be read");
  });
  it("warns an hour after midnight when old network records were not cleared", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_nets VALUES ('2031-03-01', 'k', 'h')");
    const at = (iso: string) =>
      board(db, Date.parse(iso), async () => {
        throw new Error("offline");
      });
    expect((await at("2031-03-09T23:00:00Z")).stale_hashes).toBeUndefined(); // 8 days old: kept until the 10th
    expect((await at("2031-03-10T00:30:00Z")).stale_hashes).toBeUndefined(); // the 00:07 run may still be going
    expect((await at("2031-03-10T01:00:00Z")).stale_hashes).toBe("2031-03-01");
    expect(render(await at("2031-03-10T01:00:00Z"), true)).toContain("每小时的清理晚了");
  });
  it("leaves out what cannot be read, never shows it as zero", async () => {
    const db = sqlite();
    db.down = true;
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), noFetch);
    expect([b.reports, b.npm_week, b.claimed, b.usage, b.nets]).toEqual([
      undefined,
      undefined,
      undefined,
      false,
      false,
    ]);
    expect(b.days.every((r) => r.missing)).toBe(true);
  });
  const page = (days: Row[], extra: Partial<Board> = {}): Board => {
    const all: Row[] = [];
    for (let i = 1; i <= 30; i++) {
      const day = new Date(Date.parse("2026-12-19") - i * 86400_000).toISOString().slice(0, 10);
      all.push(days.find((d) => d.day === day) ?? { day, missing: true });
    }
    return { today: "2026-12-19", days: all, usage: true, nets: true, first: "2026-12-01", ...extra };
  };
  it("summarises finished weeks and the last seven finished days in both languages", () => {
    const days = Array.from({ length: 8 }, (_, i) => ({
      day: `2026-12-${18 - i}`,
      uses: i === 7 ? 999 : i + 1,
      networks: 40,
    }));
    const b = page(days);
    const week = (date: string, n: number, live = false) => ({
      week: date,
      live,
      full: false,
      paused: false,
      rows: [
        { via: "*", m: "*", networks: n },
        { via: "badge", m: "prompt", networks: n },
        { via: "share", m: "package", networks: n },
      ],
    });
    const c = {
      since: "2026-11-01",
      weeks: [week("2026-12-14", 99, true), week("2026-12-07", 12), week("2026-11-30", 8)],
    };
    const zh = render(b, true, undefined, undefined, c);
    const en = render(b, false, undefined, undefined, c);
    const lead = (s: string) => s.match(/<p class="lead">([^<]+)<\/p>/)?.[1] ?? "";
    expect(zh).toMatch(/^<p class="lead">/);
    expect(lead(zh)).toContain("上周记录到 12 组使用者");
    expect(lead(zh)).toContain("比前一周多 4 组");
    expect(lead(zh)).toContain("近 7 天各类工具合计至少使用了 28 次");
    expect(lead(zh)).not.toMatch(/99|999|280|36 组/);
    expect(lead(en)).toContain("Last week we recorded 12 user groups");
    expect(lead(en)).toContain("4 more than the week before");
    expect(lead(en)).toContain("at least 28 uses");
    expect(zh).toContain("同一个家庭或公司共用上网连接时，可能只算一组");
    expect(zh.indexOf("每周有多少组在查")).toBeLessThan(zh.indexOf("收集到了多少有用的使用经验"));
    expect(zh.indexOf("每周有多少组在查")).toBeLessThan(zh.indexOf("查看近 30 天的每日明细"));
    expect(zh).toContain("<details>");
    expect(en).not.toMatch(/[\u4e00-\u9fff]/);
  });

  it("summarises declines, unchanged counts and growth from zero without dividing by zero", () => {
    const b = page([{ day: "2026-12-18", uses: 2 }]);
    const week = (date: string, n: number) => ({
      week: date,
      live: false,
      full: false,
      paused: false,
      rows: [{ via: "*", m: "*", networks: n }],
    });
    const show = (a: number, p: number, zh = true) =>
      render(b, zh, undefined, undefined, {
        since: "2026-11-01",
        weeks: [week("2026-12-07", a), week("2026-11-30", p)],
      });
    expect(show(3, 7)).toContain("比前一周少 4 组");
    expect(show(3, 7, false)).toContain("4 fewer than the week before");
    expect(show(5, 5)).toContain("和前一周持平");
    expect(show(5, 5, false)).toContain("That matches the week before (0% change).");
    for (const [n, zh, en] of [
      [999, "下降不足 1%", "down less than 1%"],
      [1000, "0%", "0%"],
      [1001, "增长不足 1%", "up less than 1%"],
      [995, "下降不足 1%", "down less than 1%"],
      [1005, "增长不足 1%", "up less than 1%"],
      [990, "-1%", "-1%"],
      [1010, "+1%", "+1%"],
      [1015, "+2%", "+2%"],
    ] as const) {
      for (const chinese of [true, false]) {
        const html = show(n, 1000, chinese);
        const rate = chinese ? zh : en;
        expect(html.split("</p>")[0]).toContain(chinese ? `（${rate}）` : `(${rate}`);
        expect(html).toContain(`<td>${rate}</td>`);
      }
    }
    expect(show(0, 0)).toContain("和前一周持平");
    expect(show(0, 0)).toContain("<td>0%</td>");
    expect(show(4, 0)).toContain("比前一周多 4 组");
    expect(show(4, 0)).toContain("从零开始增长");
    expect(show(4, 0, false)).toContain("Up from zero");
    expect(show(0, 4)).toContain("比前一周少 4 组");
    expect(show(0, 4)).toContain("-100%");
    expect(show(4, 0)).not.toMatch(/Infinity|NaN/);
  });

  it("does not invent a trend when weekly records are missing, paused or full", () => {
    const b = page([{ day: "2026-12-18", uses: 9 }]);
    const w = (date: string, n: number) => ({
      week: date,
      live: false,
      full: false,
      paused: false,
      rows: [{ via: "*", m: "*", networks: n }],
    });
    const last = w("2026-12-07", 12),
      prev = w("2026-11-30", 4);
    const lead = (s: string) => s.match(/<p class="lead">([^<]+)<\/p>/)?.[1] ?? "";
    for (const weeks of [
      [{ ...last, full: true }, prev],
      [{ ...last, paused: true }, prev],
      [last, { ...prev, full: true }],
      [last, { ...prev, paused: true }],
      [last, { ...prev, rows: null }],
      [last],
    ]) {
      const t = lead(render(b, true, undefined, undefined, { since: "2026-11-01", weeks }));
      expect(t).toContain("暂时不能比较");
      expect(t).not.toMatch(/比前一周多|比前一周少|持平/);
      expect(t).toContain("至少使用了 9 次");
    }
    const missing = lead(
      render(b, true, undefined, undefined, {
        since: "2026-11-01",
        weeks: [{ ...last, rows: null }, prev],
      }),
    );
    expect(missing).toContain("没有统计到");
    expect(missing).not.toContain("上周记录到 0 组");
    expect(lead(render(b, true))).toContain("暂时读不到");
    expect(lead(render(b, false))).toContain("We could not read last week");
    expect(lead(render(b, true, undefined, undefined, { since: null, weeks: [] }))).toContain("还没开始统计");
  });

  it("distinguishes partial coverage, zero activity and an unreadable source in the summary", () => {
    const lead = (s: string) => s.match(/<p class="lead">([^<]+)<\/p>/)?.[1] ?? "";
    const partial = lead(render(page([{ day: "2026-12-18", uses: 5, full: true }]), true));
    expect(partial).toContain("至少使用了 5 次");
    expect(partial).toContain("仅 1 天有数据");
    expect(partial).toContain("记录已满");
    const zero = lead(render(page([{ day: "2026-12-18", uses: 0 }]), true));
    expect(zero).toContain("至少使用了 0 次");
    const empty = lead(render(page([], { usage: true, first: null }), true));
    expect(empty).toContain("近 7 天暂无使用次数记录");
    expect(empty).not.toContain("至少使用了 0 次");
    const unavailable = lead(render(page([], { usage: false }), true));
    expect(unavailable).toContain("使用次数暂时读不到");
    expect(unavailable).not.toContain("使用了 0 次");
  });

  it("shows the numbers in Chinese or English: counts as lower bounds, shares from what was recorded", () => {
    const b = page(
      [
        {
          day: "2026-12-18",
          uses: 120,
          by_kind: { agent: 70, script: 50, bot: 900, other: 3 },
          agents: { claude: 60, cursor: 10 },
          connects: 12,
          found: 90,
          looked: 100,
          networks: 17,
          reports: 2,
        },
      ],
      { npm_week: 42, claimed: 3, early_held: 3, reports: true },
    );
    const t = render(b, true);
    for (const s of [
      "昨天使用了多少次",
      "至少 120",
      "90%",
      "至少 17",
      "网站自动巡查和收录程序",
      "无法判断",
      "Claude",
      "42",
      "3 / 500",
      "还剩 497 个",
      "按已记录的数据计算",
      "每小时尝试清理超过 8 个自然日",
    ])
      expect(t).toContain(s);
    for (const word of [
      "IPv4",
      "IPv6",
      "哈希",
      "/24",
      "check_mcp",
      "check_agent",
      "UTC",
      "MCP",
      "npm",
      "网络数",
      "调用方",
      "客户端",
    ])
      expect(t).not.toContain(word);
    expect(t).not.toContain("至少 90%");
    const en = render(b, false);
    for (const s of [
      "Uses yesterday",
      "at least 120",
      "Cannot tell",
      "try to clear temporary codes older than 8 calendar days",
      "497 remain",
    ])
      expect(en).toContain(s);
    expect(t).toContain("每天统计使用的组数和随后 7 天内回访的组数");
    expect(t).toContain("超过 8 个自然日的临时编号");
    expect(en).toContain("anonymous marks show which calls contributed");
    expect(en).toContain("and the number that came back within 7 days");
    for (const s of [t, en]) {
      const visible = s.replace(/<[^>]*>/g, " ");
      expect(visible).not.toMatch(
        /\b(?:check_mcp|check_agent|networks?|hash(?:es)?|UTC|kid|via|ticket|ROWS|MCP|npm)\b/i,
      );
      expect(visible).not.toMatch(/NaN|Infinity|undefined/);
    }
    expect(en).not.toContain("昨天");
  });
  it("describes decisions and returns as shares of groups with and without return data", () => {
    const choices = { installed: 1, abandoned: 1, switched: 0, checking: 0, sources: 2, abandoned_or_switched: 1 };
    for (const ready of [true, false]) {
      const b = page(ready ? [{ day: "2026-12-11", networks: 10, returning: 3 }] : []);
      const en = render(b, false, undefined, choices);
      const zh = render(b, true, undefined, choices);
      expect(en).toContain("a larger share of these groups stopped or switched");
      expect(en).toContain(
        ready ? "a larger share of those groups returned" : "a larger share of that day’s groups returned",
      );
      expect(zh).toContain("反馈放弃或换用的组占比越大");
      expect(zh).toContain(ready ? "回来使用的组占比越大" : "回来的使用者占比越大");
    }
  });
  it("shows names from the data as text, never as markup", () => {
    const t = render(
      page([{ day: "2026-12-18", uses: 1, agents: { "<img src=x onerror=alert(1)>": 1 }, by_kind: { "<b>x</b>": 1 } }]),
      true,
    );
    expect(t).not.toContain("<img");
    expect(t).not.toContain("<b>x");
  });
  it("yesterday without data says so, and never shows an older day as yesterday", () => {
    const t = render(page([{ day: "2026-12-17", uses: 120, networks: 10, found: 1, looked: 1 }]), true);
    const tiles = t.slice(t.indexOf("有多少组在用，用完还会回来吗？"), t.indexOf("每周有多少组在查"));
    expect(tiles).toContain("暂无数据");
    expect(tiles).not.toContain("120");
    expect(t).toContain("（7 天中有 1 天有数据）");
    expect(t).toContain("近 7 天各类工具合计至少使用了 120 次");
  });
  it("a share with nothing to divide by says no data; reports that could not be read are not 0", () => {
    const t = render(page([{ day: "2026-12-18", uses: 5, found: 0, looked: 0, networks: 0 }]), true);
    expect(t).toMatch(/<div class="v">暂无数据<\/div><div class="l">昨天查到结果的比例/);
    expect(t).toMatch(/<div class="v">暂无数据<\/div><div class="l">7 天内回来使用的比例/);
    expect(t).toMatch(/<div class="v">暂时读不到<\/div><div class="l">近 7 天收到的使用反馈/);
    expect(render(page([{ day: "2026-12-18", uses: 5 }], { reports: true }), true)).toMatch(
      /<div class="v">0<\/div><div class="l">近 7 天收到的使用反馈/,
    );
    expect(render(page([{ day: "2026-12-18", uses: 5 }], { reports: true }), false)).toMatch(
      /<div class="v">0<\/div><div class="l">Usage feedback in 7 days/,
    );
    expect(t).not.toMatch(/NaN|Infinity/);
  });
  it("a day that used up its records says so", () => {
    expect(render(page([{ day: "2026-12-18", uses: 5, full: true }]), true)).toContain("至少 5（当天记录已满）");
  });
  it("says plainly when there is nothing yet", () => {
    const t = render(page([], { usage: true, first: null }), true);
    expect(t).toContain("还没有使用记录");
    expect(t).toContain("近 7 天暂无使用次数记录");
    expect(t).not.toContain("近 7 天各类工具合计至少使用了 0 次");
  });
});

describe("rules", () => {
  it("every caller gets one of the fixed labels, whatever its User-Agent or client name", async () => {
    const { AGENTS, CLASSES } = await import("../src/visits.js");
    const names = new Set(AGENTS.map(([n]) => `agent:${n}`));
    const parts = [
      "Mozilla/5.0",
      "curl/8",
      "node",
      "claude",
      "Bot",
      "synthfide",
      "<x>",
      "|",
      "\u0000",
      "é",
      " ",
      "Cursor",
      "python-requests",
      "GPTBot",
    ];
    let seed = 7;
    const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    for (let i = 0; i < 5000; i++) {
      const pick = () =>
        Array.from({ length: Math.floor(rnd() * 4) }, () => parts[Math.floor(rnd() * parts.length)]).join(
          rnd() < 0.5 ? " " : "",
        );
      const c = classify(rnd() < 0.1 ? null : pick(), rnd() < 0.5, rnd() < 0.5 ? pick() : undefined);
      expect((CLASSES as readonly string[]).includes(c) || names.has(c)).toBe(true);
      expect(c).not.toContain("|"); // a label never breaks the count key
    }
  });
  it("our own calls to the endpoint from the workflows name themselves, so they are never counted as real use", async () => {
    const { readdirSync } = await import("node:fs");
    const dir = new URL("../../.github/workflows/", import.meta.url);
    for (const f of readdirSync(dir)) {
      const text = readFileSync(new URL(f, dir), "utf8");
      if (!text.includes("mcp.synthfide.com") && !text.includes("workers.dev")) continue;
      for (const line of text.split("\n")) {
        if (
          /\bcurl\b/.test(line) &&
          (line.includes("$URL") || line.includes("mcp.synthfide.com")) &&
          !line.includes("-A synthfide") &&
          !line.trim().startsWith("get ")
        )
          throw new Error(`${f}: a call to the endpoint without a synthfide User-Agent: ${line.trim()}`);
      }
    }
  });
});

describe("hourly run", () => {
  it("the usage run has its own schedule, and the schedule is in the deploy settings", async () => {
    const w = await import("../src/worker.js");
    expect(readFileSync(new URL("../worker/wrangler.toml", import.meta.url), "utf8")).toContain(`"${w.USAGE_CRON}"`);
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_nets VALUES ('2001-01-01', 'k', 'h')"); // long past: worked out, then cleared
    await w.scheduled({ OUTCOMES: db } as never, "23 * * * *");
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 1 }]);
    await w.scheduled({ OUTCOMES: db } as never, w.USAGE_CRON);
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 0 }]);
  });
});
