// Private usage page: callers told apart, returning networks counted without keeping them, the page shut to anyone
// without the key.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { classify, clientInfoName, counted, sessionClient, sessionToken, visitor } from "../src/visits.js";
import { allowed, dashboard, render } from "../src/stats.js";
import { _lost, _reset, board, COST_MAX, KEEP_DAYS, netOf, record, ROWS_MAX, rollup, type Board, type Row } from "../src/usage.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
/** The endpoint's database, in memory (the same schema). `down` makes every statement fail. */
function sqlite(): DB & { raw: DatabaseSync; down: boolean } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  const db = { raw, down: false } as DB & { raw: DatabaseSync; down: boolean };
  const ok = () => { if (db.down) throw new Error("down"); };
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => unknown } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T,>() => (ok(), (raw.prepare(sql).get(...(args as never[])) as T) ?? null),
    all: async <T,>() => (ok(), { results: raw.prepare(sql).all(...(args as never[])) as T[] }),
    run: async () => (ok(), { meta: { changes: Number(raw.prepare(sql).run(...(args as never[])).changes) } }),
    exec: () => (/^\s*SELECT/i.test(sql) ? { results: raw.prepare(sql).all(...(args as never[])) } : (raw.prepare(sql).run(...(args as never[])), { results: [] })),
  });
  db.prepare = (sql) => stmt(sql);
  db.batch = async (s: Stmt[]) => { ok(); raw.exec("BEGIN"); try { const out = s.map((x) => (x as never as { exec: () => unknown }).exec()); raw.exec("COMMIT"); return out; } catch (e) { raw.exec("ROLLBACK"); throw e; } };
  return db;
}
const rows = (db: ReturnType<typeof sqlite>, sql: string) => db.raw.prepare(sql).all() as Record<string, unknown>[];
const FIX = new URL("./fixtures/", import.meta.url);
const fixtures = async (url: string) => {
  const p = new URL(url).pathname.replace(/^\/mcp\//, ""), file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file) ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } }) : new Response("", { status: 404 });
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
    expect(classify("Mozilla/5.0 (Windows NT 10.0) Chrome/130", false)).toBe("browser");
    expect(classify("curl/8.5.0", false)).toBe("script");
    expect(classify("python-httpx/0.27", false)).toBe("script");
    expect(classify("node", true)).toBe("mcp");
    expect(classify(null, false)).toBe("other");
    expect(["bot", "self", "browser"].map((c) => counted(c as never))).toEqual([false, false, false]);
    expect(["agent:claude", "mcp", "script", "other"].map((c) => counted(c as never))).toEqual([true, true, true, true]);
  });
  it("reads clientInfo.name from initialize, alone or in a batch, and nothing else", () => {
    const init = { jsonrpc: "2.0", id: 1, method: "initialize", params: { clientInfo: { name: "Cursor", version: "1" } } };
    expect(clientInfoName(JSON.stringify(init))).toBe("Cursor");
    expect(clientInfoName(JSON.stringify([{ jsonrpc: "2.0", method: "notifications/x" }, init]))).toBe("Cursor");
    expect(clientInfoName(JSON.stringify({ ...init, params: {} }))).toBe("");
    expect(clientInfoName(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "initialize" } }))).toBeNull();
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
  afterEach(() => { _reset(); });
  const run = async (reqs: Request[], extra: Record<string, unknown> = {}) => {
    const w = await import("../src/worker.js"), waits: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    const db = sqlite(), env = { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET, ...extra };
    const res: Response[] = [];
    for (const r of reqs) res.push(await w.handle(r, env as never, ctx));
    await Promise.all(waits);
    return { db, res, usage: rows(db, "SELECT day, client, tool, outcome, n FROM usage ORDER BY client, tool"), nets: rows(db, "SELECT * FROM usage_nets"), gaps: rows(db, "SELECT * FROM usage_gaps") };
  };
  const get = (q: string, ua: string, ip = "198.51.100.7") => new Request(`https://w.example/check?target=${q}`, { headers: { "user-agent": ua, "cf-connecting-ip": ip } });
  const mcp = (body: unknown, ua = "node", ip = "198.51.100.7", sid?: string) => new Request("https://w.example/mcp", { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "user-agent": ua, "cf-connecting-ip": ip, ...(sid ? { "mcp-session-id": sid } : {}) }, body: typeof body === "string" ? body : JSON.stringify(body) });
  const INIT = (name: string) => ({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name, version: "1" } } });
  const CALL = { jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "check_mcp", arguments: { target: "io.github.nobody/x" } } };
  const today = () => new Date().toISOString().slice(0, 10);

  it("labels each call with its kind of caller and keeps networks only for real use", async () => {
    const { usage, nets, gaps } = await run([
      get("io.github.nobody/a", "curl/8"), get("io.github.nobody/b", "curl/8", "198.51.100.200"), // same /24: one network
      get("io.github.nobody/c", "Googlebot/2.1", "192.0.2.1"), get("io.github.nobody/d", "Mozilla/5.0 Chrome", "192.0.2.2"),
    ]);
    expect(usage.map((u) => [u.client, u.tool, u.n])).toEqual([["bot", "http_check", 1], ["browser", "http_check", 1], ["script", "http_check", 2]]);
    expect(usage.every((u) => u.day === today())).toBe(true);
    expect(nets).toEqual([{ day: today(), kid: (await visitor(SECRET, "kid|v1")).slice(0, 8), hash: await visitor(SECRET, "198.51.100.0/24") }]); // crawler and browser not kept
    expect(gaps).toEqual([]);
    expect(JSON.stringify([usage, nets])).not.toMatch(/198\.51|192\.0|nobody/);
  });
  it("says when networks could not be counted, instead of counting none", async () => {
    for (const extra of [{ OUTCOME_SOURCE_SECRET: undefined }, { OUTCOME_SOURCE_SECRET: "short" }]) {
      const { nets, gaps, usage } = await run([get("io.github.nobody/a", "curl/8")], extra);
      expect(usage).toHaveLength(1);
      expect(nets).toEqual([]);
      expect(gaps).toEqual([{ day: today(), nets: 1, lost: 0 }]);
    }
    const r = await run([new Request("https://w.example/check?target=io.github.nobody/a", { headers: { "user-agent": "curl/8" } })]); // no address
    expect(r.gaps).toEqual([{ day: today(), nets: 1, lost: 0 }]);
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
    const { usage, nets, gaps } = await run([mcp({}), mcp('{"method":"initialize"}'), mcp("initialize{")]);
    expect([usage, nets, gaps]).toEqual([[], [], []]);
  });
  it("a crawler named at initialize stays a crawler on its later calls, and another client on the same network does not", async () => {
    const { res } = await run([mcp(INIT("glama-inspector"))]);
    const sid = res[0].headers.get("mcp-session-id")!;
    expect(sid).toBe("sf1.bot");
    const { usage, nets } = await run([mcp(CALL, "node", "198.51.100.7", sid), mcp(CALL, "node", "198.51.100.8"), mcp(CALL, "claude-code/2.1", "198.51.100.7", sid)]);
    expect(usage.map((u) => [u.client, u.n])).toEqual([["bot", 2], ["mcp", 1]]); // also when its User-Agent names an AI app
    expect(nets).toHaveLength(1);
  });
  it("a session id names only a known kind; anything else is ignored", async () => {
    expect(sessionToken("agent:cursor")).toBe("sf1.agent:cursor");
    expect(sessionClient("sf1.agent:cursor")).toBe("agent:cursor");
    for (const bad of ["sf1.agent:nobody", "sf1.root", "sf1.bot.0123456789abcdef", "x", "", null]) expect(sessionClient(bad)).toBeNull();
    const { usage } = await run([mcp(CALL, "node", "198.51.100.7", "sf1.agent:nobody")]);
    expect(usage.map((u) => u.client)).toEqual(["mcp"]);
  });
  it("a browser speaking MCP is not real use", async () => {
    expect(classify("Mozilla/5.0 (X11) Chrome/130", true)).toBe("browser");
  });
  it("a failed write never stops the answer", async () => {
    const w = await import("../src/worker.js"), waits: Promise<unknown>[] = [];
    const db = sqlite(); db.down = true;
    const r = await w.handle(get("io.github.nobody/a", "curl/8"), { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET } as never, { waitUntil: (p) => waits.push(p) });
    await Promise.all(waits);
    expect(r.status).toBe(200);
  });
});

describe("usage store", () => {
  afterEach(() => { _reset(); vi.useRealTimers(); });
  const D = (s: string) => Date.parse(s + "T12:00:00Z");
  const net = async (n: string) => netOf(SECRET, n, "script");
  it("files a call under the day it arrived, also when it is written after midnight", async () => {
    const db = sqlite();
    vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date("2031-03-04T23:59:59.900Z"));
    const w = await import("../src/worker.js"), waits: Promise<unknown>[] = [];
    const slow = { ...db, batch: async (s: Stmt[]) => { vi.setSystemTime(new Date("2031-03-05T00:00:01Z")); return db.batch(s); } };
    await w.handle(new Request("https://w.example/check?target=io.github.nobody/a", { headers: { "user-agent": "curl/8", "cf-connecting-ip": "198.51.100.7" } }), { OUTCOMES: slow, OUTCOME_SOURCE_SECRET: SECRET } as never, { waitUntil: (p) => waits.push(p) });
    await Promise.all(waits);
    expect(rows(db, "SELECT day FROM usage")).toEqual([{ day: "2031-03-04" }]);
    expect(rows(db, "SELECT day FROM usage_nets")).toEqual([{ day: "2031-03-04" }]);
  });
  it("adds each call once, in one step with its network", async () => {
    const db = sqlite(), n = await net("198.51.100.0/24");
    await Promise.all(Array.from({ length: 50 }, () => record(db, "2031-03-04", "script", "check_mcp", "ok", n)));
    expect(rows(db, "SELECT n FROM usage")).toEqual([{ n: 50 }]);
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 1 }]);
  });
  it("stops writing once the day's row budget, shared by every isolate, is used up; a late call counts on the day it is written", async () => {
    const db = sqlite(), now = Date.parse("2031-03-05T00:00:30Z");
    db.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-05', ${ROWS_MAX - 8})`); // written by other isolates
    await record(db, "2031-03-05", "script", "check_mcp", "ok", await net("a"), now); // costs 6: fits
    await record(db, "2031-03-04", "script", "check_mcp", "ok", await net("b"), now); // yesterday's call, written today: charged today, does not fit
    await record(db, "2031-03-05", "bot", "check_mcp", "ok", null, now); // 3 more: does not fit
    expect(rows(db, "SELECT day, n FROM usage")).toEqual([{ day: "2031-03-05", n: 1 }]);
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 1 }]);
    expect(rows(db, "SELECT * FROM usage_budget")).toEqual([{ day: "2031-03-05", rows: ROWS_MAX - 2 }]);
    const b = await board(db, Date.parse("2031-03-06T09:00:00Z"), async () => { throw new Error("offline"); });
    expect(b.days[0]).toMatchObject({ day: "2031-03-05", full: true });
    expect(render(b, true, KEY)).toContain("（达到记录上限）");
    await rollup(db, Date.parse("2031-03-06T00:07:00Z"));
    expect(rows(db, "SELECT partial FROM usage_days WHERE day = '2031-03-05'")).toEqual([{ partial: 1 }]); // a full day may be short
    expect(COST_MAX).toBeGreaterThanOrEqual(3 + 3 + 3 * 2); // the most one call is charged, with two lost days to note
  });
  it("a lost write marks its day and the 7 days that count it, and only real use is noted as lost", async () => {
    const db = sqlite();
    for (const d of ["2031-03-09", "2031-03-10", "2031-03-16", "2031-03-17"]) await seed(db, d, "a");
    await rollup(db, D("2031-03-18"));
    db.down = true;
    await record(db, "2031-03-09", "script", "check_mcp", "ok", await net("a"));
    await record(db, "2031-03-09", "bot", "check_mcp", "ok", null); // not real use: not noted
    await record(db, "2031-03-09", "script", "mcp_initialize", "ok", null); // a bare connection: not noted
    expect(_lost()).toEqual({ "2031-03-09": 1 });
    db.down = false;
    await record(db, "2031-03-18", "bot", "check_mcp", "ok", null);
    expect(rows(db, "SELECT day, partial FROM usage_days WHERE day >= '2031-03-11' ORDER BY day")).toEqual([
      { day: "2031-03-11", partial: 1 }, { day: "2031-03-12", partial: 1 }, { day: "2031-03-13", partial: 1 }, { day: "2031-03-14", partial: 1 },
      { day: "2031-03-15", partial: 1 }, { day: "2031-03-16", partial: 1 }, { day: "2031-03-17", partial: 0 }]); // the 17th's week starts on the 10th
  });
  it("a first day whose every write failed still shows, as unknown networks", async () => {
    const db = sqlite();
    db.down = true;
    await record(db, "2031-03-08", "script", "check_mcp", "ok", await net("a"));
    db.down = false;
    await record(db, "2031-03-09", "bot", "check_mcp", "ok", null);
    await rollup(db, D("2031-03-10"));
    expect(rows(db, "SELECT day, networks, back, partial FROM usage_days ORDER BY day")).toEqual([
      { day: "2031-03-08", networks: null, back: null, partial: 1 }, { day: "2031-03-09", networks: 0, back: 0, partial: 1 }]);
    const b = await board(db, D("2031-03-10"), async () => { throw new Error("offline"); });
    expect(b.first).toBe("2031-03-08");
    expect(b.days[1]).toMatchObject({ day: "2031-03-08", missing: false, uses: 0, networks: null });
  });
  it("a gap on an earlier day does not make a later day's zero unknown", async () => {
    const db = sqlite();
    await record(db, "2031-03-07", "script", "check_mcp", "ok", "gap");
    await record(db, "2031-03-08", "bot", "check_mcp", "ok", null);
    await rollup(db, D("2031-03-09"));
    expect(rows(db, "SELECT networks, partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ networks: 0, partial: 1 }]);
  });
  it("never writes a hash for a day already cleaned up", async () => {
    const db = sqlite();
    await rollup(db, D("2031-03-20"));
    await record(db, "2031-03-10", "script", "check_mcp", "ok", await net("a"), D("2031-03-20")); // before purged_before
    await record(db, "2031-03-19", "script", "check_mcp", "ok", await net("a"), D("2031-03-20"));
    expect(rows(db, "SELECT day FROM usage_nets")).toEqual([{ day: "2031-03-19" }]);
    expect(rows(db, "SELECT count(*) AS c FROM usage")).toEqual([{ c: 2 }]); // the calls still count
  });
  it("a write that fails is noted with the next one that goes through, and marks its day incomplete", async () => {
    const db = sqlite(), n = await net("a");
    await seed(db, "2031-03-01", "a"); await seed(db, "2031-03-08", "a");
    await rollup(db, D("2031-03-09"));
    db.down = true;
    await record(db, "2031-03-08", "script", "check_mcp", "ok", n);
    await record(db, "2031-03-08", "script", "check_mcp", "ok", n);
    expect(_lost()).toEqual({ "2031-03-08": 2 });
    db.down = false;
    await record(db, "2031-03-09", "script", "check_mcp", "ok", n);
    expect(_lost()).toEqual({});
    expect(rows(db, "SELECT day, lost FROM usage_gaps")).toEqual([{ day: "2031-03-08", lost: 2 }]);
    expect(rows(db, "SELECT partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ partial: 1 }]);
  });
  it("a connection alone counts no network and no missing one", async () => {
    const db = sqlite();
    await record(db, "2031-03-04", "mcp", "mcp_initialize", "ok", "gap");
    await record(db, "2031-03-04", "mcp", "mcp_initialize", "ok", await net("a"));
    expect([rows(db, "SELECT * FROM usage_gaps"), rows(db, "SELECT * FROM usage_nets")]).toEqual([[], []]);
  });
  const seed = async (db: ReturnType<typeof sqlite>, day: string, ...ips: string[]) => {
    await record(db, day, "bot", "check_mcp", "ok", null);
    for (const ip of ips) await record(db, day, "script", "check_mcp", "ok", await net(ip));
  };
  it("works out each finished day once, with the networks that came back within 7 days", async () => {
    const db = sqlite();
    await seed(db, "2031-03-01", "a"); await seed(db, "2031-03-05", "a", "b"); await seed(db, "2031-03-08", "a", "b", "c");
    await rollup(db, D("2031-03-09"));
    const days = rows(db, "SELECT day, networks, back, partial FROM usage_days ORDER BY day");
    expect(days.find((d) => d.day === "2031-03-05")).toEqual({ day: "2031-03-05", networks: 2, back: 1, partial: 1 }); // 7 days before reach past the first day
    expect(days.find((d) => d.day === "2031-03-08")).toEqual({ day: "2031-03-08", networks: 3, back: 2, partial: 0 });
    expect(days.some((d) => d.day === "2031-03-09")).toBe(false); // today is not finished
    expect(days.some((d) => d.day < "2031-03-02")).toBe(false); // past the last week: never worked out from what is left
    await seed(db, "2031-03-08", "a"); // a late call from a network already counted: nothing changes
    expect(rows(db, "SELECT networks, partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ networks: 3, partial: 0 }]);
    await seed(db, "2031-03-08", "d"); // a late call from a new network
    await rollup(db, D("2031-03-09"));
    expect(rows(db, "SELECT networks, partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ networks: 3, partial: 1 }]); // kept, marked incomplete
  });
  it("a day on which no network could be told apart has no network count, not 0", async () => {
    const db = sqlite();
    for (let i = 0; i < 3; i++) await record(db, "2031-03-08", "script", "check_mcp", "ok", "gap");
    await rollup(db, D("2031-03-09"));
    expect(rows(db, "SELECT networks, back, partial FROM usage_days")).toEqual([{ networks: null, back: null, partial: 1 }]);
  });
  it("after a failed hour, a day whose week was already cleaned up is incomplete", async () => {
    const db = sqlite();
    await seed(db, "2031-03-01", "a"); await seed(db, "2031-03-08", "a");
    const broken = { ...db, prepare: (sql: string) => (sql.includes("INSERT OR IGNORE INTO usage_days") ? { bind: () => { throw new Error("x"); } } as never : db.prepare(sql)) };
    await expect(rollup(broken, D("2031-03-09"))).rejects.toThrow(); // 00:07 fails, the 1st is cleaned up all the same
    await rollup(db, Date.parse("2031-03-09T01:07:00Z"));
    expect(rows(db, "SELECT networks, back, partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ networks: 1, back: 0, partial: 1 }]);
    expect(rows(db, "SELECT v FROM usage_meta")).toEqual([{ v: "2031-03-02" }]);
  });
  it("deletes a day's network hashes once the day is 8 days old, even when working out a day fails", async () => {
    const db = sqlite();
    for (const d of ["2031-03-01", "2031-03-02", "2031-03-03"]) await seed(db, d, "a");
    await rollup(db, D(`2031-03-${String(1 + KEEP_DAYS).padStart(2, "0")}`));
    expect(rows(db, "SELECT DISTINCT day FROM usage_nets ORDER BY day")).toEqual([{ day: "2031-03-02" }, { day: "2031-03-03" }]);
    const broken = { ...db, prepare: (sql: string) => (sql.includes("INSERT OR IGNORE INTO usage_days") ? { bind: () => { throw new Error("x"); } } as never : db.prepare(sql)) };
    await expect(rollup(broken, D("2031-03-10"))).rejects.toThrow();
    expect(rows(db, "SELECT DISTINCT day FROM usage_nets")).toEqual([{ day: "2031-03-03" }]);
    expect(rows(db, "SELECT count(*) AS c FROM usage")).toEqual([{ c: 6 }]); // counts stay
    const b = await board(db, D("2031-03-20"), async () => { throw new Error("offline"); });
    expect(b.stale_hashes).toBe("2031-03-03"); // the page says when old hashes were not deleted in time
  });
  it("a day with a network that could not be hashed, or a key change in its week, is incomplete", async () => {
    const db = sqlite();
    await seed(db, "2031-03-01", "a");
    for (let d = 2; d <= 8; d++) await seed(db, `2031-03-0${d}`, "a");
    await record(db, "2031-03-08", "script", "check_mcp", "ok", "gap");
    await record(db, "2031-03-07", "script", "check_mcp", "ok", await netOf("t".repeat(40), "a", "script"));
    await rollup(db, D("2031-03-09"));
    expect(rows(db, "SELECT partial FROM usage_days WHERE day = '2031-03-08'")).toEqual([{ partial: 1 }]);
  });
});

describe("private page", () => {
  afterEach(() => { vi.useRealTimers(); });
  const noFetch = async () => { throw new Error("offline"); };
  it("opens only with the configured key", async () => {
    expect(await allowed({ STATS_KEY_SHA256: HASH }, KEY)).toBe(true);
    expect(await allowed({ STATS_KEY_SHA256: HASH.toUpperCase() }, KEY)).toBe(true);
    expect(await allowed({ STATS_KEY_SHA256: HASH }, KEY + "x")).toBe(false);
    expect(await allowed({}, KEY)).toBe(false);
    expect(await allowed({ STATS_KEY_SHA256: "" }, "")).toBe(false);
    expect(await allowed({ STATS_KEY_SHA256: createHash("sha256").update("short").digest("hex") }, "short")).toBe(false); // too short to be a key
    vi.stubGlobal("fetch", noFetch);
    const w = await import("../src/worker.js");
    const env = { OUTCOMES: sqlite(), STATS_KEY_SHA256: HASH };
    expect((await w.handle(new Request(`https://w.example/stats/${KEY}`), env as never)).status).toBe(200);
    for (const p of ["/stats/wrong-key-wrong-key-wrong-key", "/stats/", `/stats/${KEY}%00`, "/stats/%E0%A4%A"]) {
      const r = await w.handle(new Request("https://w.example" + p), env as never);
      expect(r.status).toBe(404);
      expect(await r.text()).not.toMatch(/使用情况|How Synthfide is used/);
    }
    vi.stubGlobal("fetch", fixtures);
  });
  it("reads the numbers from the database, by calendar day", async () => {
    const db = sqlite(), n = await netOf(SECRET, "a", "agent:claude");
    await record(db, "2026-12-18", "agent:claude", "check_mcp", "ok", n);
    await record(db, "2026-12-18", "agent:claude", "check_mcp", "not_found", n);
    await record(db, "2026-12-18", "agent:cursor", "mcp_initialize", "ok", null);
    await record(db, "2026-12-18", "bot", "check_mcp", "ok", null);
    await record(db, "2026-12-11", "script", "check_mcp", "ok", null); // 8 days before today: not in the last 7 days
    db.raw.exec("INSERT INTO usage_days VALUES ('2026-12-18', 17, 5, 0, 'x')");
    db.raw.exec("INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created) VALUES ('t', 's', 'x', 'worked', 'e', '2026-12-18T05:00:00Z')");
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), async (u) => (u.includes("npmjs") ? { downloads: 42 } : { stargazers_count: 7 }));
    expect(b.days[0]).toMatchObject({ day: "2026-12-18", uses: 2, found: 1, looked: 2, connects: 1, networks: 17, returning: 5, partial: false, reports: 1,
      agents: { claude: 2 }, connect_agents: { cursor: 1 }, by_kind: { agent: 2, bot: 1 } });
    expect(b.days[1]).toMatchObject({ day: "2026-12-17", missing: false, uses: 0 }); // counting had begun: a real 0
    expect(b.days[7]).toMatchObject({ day: "2026-12-11", uses: 1 });
    expect(b.days[8]).toEqual({ day: "2026-12-10", missing: true }); // before counting began
    expect(b).toMatchObject({ npm_week: 42, github_stars: 7, claimed: 0, early_held: 0, reports: true });
    const t = render(b, true, KEY);
    expect(t).toContain("2026-12-12 到 2026-12-18");
    expect(t).not.toContain("（7 天中有 1 天有数据）".replace("1", "2")); // the 11th is outside the week
  });
  it("keeps what was read when the counts cannot be read, and says so", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO outcomes (ticket_id, subject, source, outcome, evidence, created) VALUES ('t', 's', 'x', 'worked', 'e', '2026-12-18T05:00:00Z')");
    const real = db.prepare.bind(db);
    const half = { ...db, prepare: (sql: string) => (sql.includes("FROM usage") && !sql.includes("usage_") ? { bind: () => ({ first: async () => { throw new Error("x"); }, all: async () => { throw new Error("x"); } }) } as never : real(sql)) };
    const b = await board(half, Date.parse("2026-12-19T06:00:00Z"), async () => ({ downloads: 9 }));
    expect(b.usage).toBe(false);
    expect(b.npm_week).toBe(9);
    expect(b.days[0].reports).toBe(1);
    const t = render(b, true, KEY);
    expect(t).toContain("使用次数暂时读不到");
    expect(t).not.toContain("还没有数字");
    expect(t).toMatch(/暂时读不到<\/td>(<td>[^<]*<\/td>){4}<td>1<\/td><\/tr>/); // that day's reports still show
  });
  it("shows the worked-out networks also when the counts cannot be read", async () => {
    const t = render(page([{ day: "2026-12-18", missing: true, networks: 100, returning: 20 }], { usage: false }), true, KEY);
    expect(t).toMatch(/<div class="v">100<\/div><div class="l">昨天在用的网络/);
    expect(t).toContain("20%");
  });
  it("warns an hour after midnight when old network hashes were not deleted", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_nets VALUES ('2031-03-02', 'k', 'h')");
    const at = (iso: string) => board(db, Date.parse(iso), async () => { throw new Error("offline"); });
    expect((await at("2031-03-10T00:30:00Z")).stale_hashes).toBeUndefined(); // the 00:07 run may still be going
    expect((await at("2031-03-10T01:00:00Z")).stale_hashes).toBe("2031-03-02");
    expect((await at("2031-03-09T23:00:00Z")).stale_hashes).toBeUndefined();
  });
  it("leaves out what cannot be read, never shows it as zero", async () => {
    const db = sqlite(); db.down = true;
    const b = await board(db, Date.parse("2026-12-19T06:00:00Z"), noFetch);
    expect(b.reports).toBeUndefined();
    expect(b.npm_week).toBeUndefined();
    expect(b.claimed).toBeUndefined();
    expect(b.days.every((r) => r.missing)).toBe(true);
  });
  const page = (days: Row[], extra: Partial<Board> = {}): Board => {
    const all: Row[] = [];
    for (let i = 1; i <= 30; i++) { const day = new Date(Date.parse("2026-12-19") - i * 86400_000).toISOString().slice(0, 10); all.push(days.find((d) => d.day === day) ?? { day, missing: true }); }
    return { today: "2026-12-19", days: all, ...extra };
  };
  it("shows the numbers in Chinese or English, never caches, never indexes", async () => {
    vi.stubGlobal("fetch", noFetch);
    const zh = await dashboard({ OUTCOMES: sqlite(), STATS_KEY_SHA256: HASH }, KEY, null);
    expect(zh.headers.get("cache-control")).toBe("no-store");
    expect(zh.headers.get("x-robots-tag")).toContain("noindex");
    vi.stubGlobal("fetch", fixtures);
    const b = page([{ day: "2026-12-18", uses: 120, by_kind: { agent: 70, script: 50, bot: 900 }, agents: { claude: 60, cursor: 10 }, connects: 12, found: 90, looked: 100, networks: 17, returning: 5, reports: 2 }],
      { npm_week: 42, claimed: 3, early_held: 3, reports: true });
    const t = render(b, true, KEY);
    for (const s of ["昨天真实使用", "120", "90%", "17", "爬虫和目录网站的自动检查", "Claude", "还没开始记录", "42", "3 / 500"]) expect(t).toContain(s);
    const en = render(b, false, KEY);
    expect(en).toContain("Real uses yesterday");
    expect(en).not.toContain("昨天真实使用");
  });
  it("shows names from the data as text, never as markup", () => {
    const t = render(page([{ day: "2026-12-18", uses: 1, agents: { "<img src=x onerror=alert(1)>": 1 }, by_kind: { "<b>x</b>": 1 } }]), true, KEY);
    expect(t).not.toContain("<img");
    expect(t).not.toContain("<b>x");
  });
  it("yesterday without data says so, and never shows an older day as yesterday", () => {
    const t = render(page([{ day: "2026-12-17", uses: 120, networks: 10, returning: 4, found: 1, looked: 1 }]), true, KEY);
    const tiles = t.slice(0, t.indexOf("近 7 天谁在用"));
    expect(tiles).toContain("没有数据");
    expect(tiles).not.toContain("120");
    expect(t).toContain("（7 天中有 1 天有数据）");
  });
  it("shows the share that came back, and an unknown as unknown", () => {
    const t = render(page([{ day: "2026-12-18", uses: 5, networks: 20, returning: 5, partial: true }]), true, KEY);
    expect(t).toContain("25%");
    expect(t).toContain("（不完整）");
    const tiles = t.slice(0, t.indexOf("近 7 天谁在用"));
    expect(tiles).toMatch(/<div class="v">—<\/div><div class="l">近 7 天使用回报/); // reports that could not be read are not 0
    const n = render(page([{ day: "2026-12-18", uses: 5 }], { reports: true }), true, KEY);
    expect(n).toMatch(/<div class="v">—<\/div><div class="l">昨天在用的网络/); // not worked out yet
    expect(n).toMatch(/<div class="v">0<\/div><div class="l">近 7 天使用回报/);
  });
  it("says plainly when there is nothing yet", () => {
    expect(render(page([], { usage: true, first: null }), true, KEY)).toContain("还没有数字");
  });
});

describe("rules", () => {
  it("every caller gets one of the fixed labels, whatever its User-Agent or client name", async () => {
    const { AGENTS, CLASSES } = await import("../src/visits.js");
    const names = new Set(AGENTS.map(([n]) => `agent:${n}`));
    const parts = ["Mozilla/5.0", "curl/8", "node", "claude", "Bot", "synthfide", "<x>", "|", "\u0000", "é", " ", "Cursor", "python-requests", "GPTBot"];
    let seed = 7;
    const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    for (let i = 0; i < 5000; i++) {
      const pick = () => Array.from({ length: Math.floor(rnd() * 4) }, () => parts[Math.floor(rnd() * parts.length)]).join(rnd() < 0.5 ? " " : "");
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
        if (/\bcurl\b/.test(line) && (line.includes("$URL") || line.includes("mcp.synthfide.com")) && !line.includes("-A synthfide") && !line.trim().startsWith("get "))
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
    db.raw.exec("INSERT INTO usage_nets VALUES ('2001-01-01', 'k', 'h')");
    await w.scheduled({ OUTCOMES: db } as never, "23 * * * *");
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 1 }]);
    await w.scheduled({ OUTCOMES: db } as never, w.USAGE_CRON);
    expect(rows(db, "SELECT count(*) AS c FROM usage_nets")).toEqual([{ c: 0 }]);
  });
});
