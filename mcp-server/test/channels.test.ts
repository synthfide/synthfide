// Channels: where a copied setup came from (via) and how (m), counted per network and week without keeping networks
// longer than 8 days; failed writes noted; reports only with the user's agreement.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { classify, clientInfoName, counted, sessionClient, sessionToken, visitor } from "../src/visits.js";
import { channelSection } from "../src/stats.js";
import { channelOf, channels, FAIL_PREFIX, failedDays, HEAVY, netOf, noteFail, record, ROWS_MAX, rollup, weekOf } from "../src/usage.js";
import { DECISION_HINT, REPORT_HOW } from "../src/outcome.js";
import { SERVER_INSTRUCTIONS as INSTRUCTIONS } from "../src/tools.js";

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


const kv = () => { const m = new Map<string, string>(); return { m, down: false,
  async put(k: string, v: string) { if (this.down) throw new Error("down"); m.set(k, v); },
  async get(k: string) { if (this.down) throw new Error("down"); return m.get(k) ?? null; },
  async list(o: { prefix: string }) { if (this.down) throw new Error("down"); return { keys: [...m.keys()].filter((k) => k.startsWith(o.prefix)).map((name) => ({ name })), list_complete: true }; } }; };
const D = (s: string, t = "12:00:00") => Date.parse(`${s}T${t}Z`);
const chanRows = (db: ReturnType<typeof sqlite>) => rows(db, "SELECT week, via, m, ai, n FROM usage_chan ORDER BY via, m, ai");

describe("channel of a setup", () => {
  it("takes only the fixed words; anything else is unknown, and no words at all is no channel", () => {
    const u = (q: string) => channelOf(new URL("https://mcp.synthfide.com/mcp" + q));
    expect(u("")).toBeNull();
    expect(u("?via=badge&m=package")).toEqual({ via: "badge", m: "package" });
    expect(u("?via=share&m=prompt")).toEqual({ via: "share", m: "prompt" });
    expect(u("?via=direct")).toEqual({ via: "direct", m: "unknown" });
    expect(u("?via=evil.example&m=<script>")).toEqual({ via: "unknown", m: "unknown" });
    expect(u("?via=none&m=none")).toEqual({ via: "unknown", m: "unknown" }); // "none" is ours, never the caller's
  });
  it("weeks start on Monday (UTC)", () => {
    expect(["2031-03-03", "2031-03-04", "2031-03-09", "2031-03-10"].map(weekOf)).toEqual(["2031-03-03", "2031-03-03", "2031-03-03", "2031-03-10"]);
  });
});

describe("channel counts", () => {
  const net = (n: string) => netOf(SECRET, n, "agent:claude");
  const CH = { via: "badge", m: "prompt" };
  it("keeps each checking network once per week and channel with its number of checks, also without a channel", async () => {
    const db = sqlite(), a = await net("a"), b = await netOf(SECRET, "b", "script");
    for (const t of ["2031-03-04", "2031-03-05"]) await record(db, "agent:claude", "check_mcp", "ok", a, D(t), CH);
    await record(db, "agent:claude", "check_agent", "ok", a, D("2031-03-05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", a, D("2031-03-05")); // the same network, set up another way
    await record(db, "agent:claude", "search_servers", "ok", a, D("2031-03-05"), { via: "share", m: "package" }); // not a check
    await record(db, "script", "check_mcp", "ok", b, D("2031-03-05"), CH);
    await record(db, "bot", "check_mcp", "ok", a, D("2031-03-05"), CH); // crawlers are never counted
    await record(db, "agent:claude", "check_mcp", "ok", null, D("2031-03-05"), CH); // no network, no channel row
    expect(chanRows(db)).toEqual([{ week: "2031-03-03", via: "badge", m: "prompt", ai: 0, n: 1 }, { week: "2031-03-03", via: "badge", m: "prompt", ai: 1, n: 3 },
      { week: "2031-03-03", via: "none", m: "none", ai: 1, n: 1 }]);
  });
  it("costs two more rows for a check, and marks a day where a call may not have fit as a gap", async () => {
    const db = sqlite();
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    await record(db, "agent:claude", "search_servers", "ok", await net("a"), D("2031-03-04"));
    expect(rows(db, "SELECT rows FROM usage_budget")).toEqual([{ rows: 14 }]);
    const full = sqlite();
    full.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04', ${ROWS_MAX - 6})`); // room for a plain call, not for a check
    await record(full, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    expect([rows(full, "SELECT * FROM usage"), chanRows(full)]).toEqual([[], []]);
    const c = await channels(full, "2031-03-05", kv());
    expect(c?.gap_days).toEqual(["2031-03-04"]);
    expect(c?.weeks[0]).toMatchObject({ week: "2031-03-03", state: "gap", live: true });
  });
  it("keeps a finished week's counts once, each network once in the total, very frequent ones apart, and no hash", async () => {
    const db = sqlite();
    for (const n of ["a", "b", "c"]) await record(db, "agent:claude", "check_mcp", "ok", await net(n), D("2031-03-03", "00:00:05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04")); // a again, another way
    db.raw.exec(`UPDATE usage_chan SET n = ${HEAVY + 1} WHERE hash = '${(await net("c"))!.hash}'`);
    await record(db, "agent:claude", "check_mcp", "ok", await net("d"), D("2031-03-10"), CH); // the next week
    await rollup(db, D("2031-03-09", "23:07:00")); // still the same week
    expect(rows(db, "SELECT * FROM usage_chan_weeks")).toEqual([]);
    await rollup(db, D("2031-03-10", "00:07:00"));
    expect(rows(db, "SELECT via, m, ai, networks, heavy FROM usage_chan_weeks ORDER BY via")).toEqual([
      { via: "*", m: "*", ai: 1, networks: 2, heavy: 1 }, { via: "badge", m: "prompt", ai: 1, networks: 2, heavy: 1 }, { via: "none", m: "none", ai: 1, networks: 1, heavy: 0 }]);
    expect(chanRows(db).map((r) => r.week)).toEqual(["2031-03-10"]);
    await rollup(db, D("2031-03-10", "01:07:00")); // runs again: nothing doubled
    expect(rows(db, "SELECT sum(networks) AS n FROM usage_chan_weeks")).toEqual([{ n: 5 }]);
  });
  it("clears the hashes and marks the week as a gap when its counts cannot be kept", async () => {
    const db = sqlite();
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    db.raw.exec("DROP TABLE usage_chan_weeks"); // the counts cannot be written
    await rollup(db, D("2031-03-10", "00:07:00")).catch(() => undefined);
    expect(chanRows(db)).toEqual([]);
    expect(rows(db, "SELECT count(*) AS n, min(day) AS a, max(day) AS b FROM usage_gaps")).toEqual([{ n: 7, a: "2031-03-03", b: "2031-03-09" }]);
  });
  it("writes no new channel row while an earlier week's rows are still there after its Monday", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_chan VALUES ('2031-03-03', 'badge', 'prompt', 1, 'k', 'old', 1)");
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-10"), CH); // Monday: last week may still be there
    await record(db, "agent:claude", "check_mcp", "ok", await net("b"), D("2031-03-11"), CH); // Tuesday: the clean-up is late
    expect(chanRows(db).map((r) => r.week)).toEqual(["2031-03-03", "2031-03-10"]);
    expect((await channels(db, "2031-03-11", kv()))?.stale).toBe("2031-03-03");
  });
});

describe("gaps", () => {
  it("notes each failed write under its own key, so ten failures are not one", async () => {
    const db = sqlite(), store = kv(); db.down = true;
    for (let i = 0; i < 3; i++) await expect(record(db, "agent:claude", "check_mcp", "ok", await netOf(SECRET, "a", "agent:claude"), D("2031-03-04"), null, store)).resolves.toBeUndefined();
    expect([...store.m.keys()].length).toBe(3);
    expect([...store.m.keys()].every((k) => k.startsWith(FAIL_PREFIX + "2031-03-04:"))).toBe(true);
    expect(await failedDays(store)).toEqual(new Set(["2031-03-04"]));
  });
  it("a statement that cannot even be prepared is noted too", async () => {
    const db = sqlite(), store = kv();
    db.prepare = () => { throw new Error("broken"); };
    await record(db, "agent:claude", "check_mcp", "ok", await netOf(SECRET, "a", "agent:claude"), D("2031-03-04"), null, store);
    expect(store.m.size).toBe(1);
  });
  it("writes a fixed log line when the note itself cannot be written", async () => {
    const store = kv(); store.down = true;
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await noteFail(store, "2031-03-04");
    await noteFail(undefined, "2031-03-05");
    expect(log.mock.calls.map((c) => c[0])).toEqual(["usage_write_failed 2031-03-04", "usage_write_failed 2031-03-05"]);
    log.mockRestore();
  });
  it("lists every week of the page; a week is a gap, unknown or no known gap, never complete", async () => {
    const db = sqlite(), store = kv();
    store.m.set(FAIL_PREFIX + "2031-03-05:x", "1");
    db.raw.exec("INSERT INTO usage_chan_weeks VALUES ('2031-02-24', '*', '*', 1, 4, 0), ('2031-03-03', '*', '*', 1, 22, 0)");
    const c = (await channels(db, "2031-03-11", store))!;
    expect(c.weeks.map((w) => [w.week, w.state])).toEqual([["2031-03-10", "no_known_gap"], ["2031-03-03", "gap"], ["2031-02-24", "no_known_gap"],
      ["2031-02-17", "no_known_gap"], ["2031-02-10", "no_known_gap"], ["2031-02-03", "no_known_gap"]]);
    store.down = true;
    expect((await channels(db, "2031-03-11", store))!.weeks.map((w) => w.state)).toEqual(Array(6).fill("unknown"));
    expect((await channels(db, "2031-03-11"))!.weeks[0].state).toBe("unknown"); // no store: nothing is known
  });
  it("the page shows no number for a gap week, never calls a week complete and never suggests stopping", async () => {
    const T = (en: string) => en, Z = (_: string, zh: string) => zh;
    const row = (week: string, networks: number, via = "*", m = "*") => ({ week, via, m, ai: 1, networks, heavy: 0 });
    const c = { gap_days: ["2031-03-05"], weeks: [
      { week: "2031-03-10", live: true, state: "no_known_gap" as const, rows: [row("2031-03-10", 9), row("2031-03-10", 3, "badge", "prompt")] },
      { week: "2031-03-03", live: false, state: "gap" as const, rows: [row("2031-03-03", 22), row("2031-03-03", 5, "badge", "prompt")] },
      { week: "2031-02-24", live: false, state: "no_known_gap" as const, rows: [row("2031-02-24", 4)] },
      { week: "2031-02-17", live: false, state: "no_known_gap" as const, rows: [row("2031-02-17", 2)] }] };
    const en = channelSection(c, T), zh = channelSection(c, Z);
    expect(en).not.toMatch(/>22<|>5</);
    expect(en).toMatch(/2031-03-03 · known gap<\/td><td>unknown</);
    expect(en).toMatch(/2031-02-24 · no known gap<\/td><td>4<\/td><td>\+100%/);
    expect(zh).toContain("本周至今");
    expect(zh).toMatch(/2031-03-03 · 发现缺失<\/td><td>未知/);
    expect(en.replace("No week is known to be complete", "")).not.toMatch(/\bcomplete\b|\bstop\b/i);
    expect(zh).not.toMatch(/已完整|停掉/);
    expect(zh).toContain("看到零也不代表没人用");
    expect(channelSection(undefined, Z)).toContain("暂时读不到");
  });
});

describe("reports need the user's agreement", () => {
  it("says so wherever reporting is mentioned, in both languages", () => {
    for (const t of [REPORT_HOW.en, DECISION_HINT, INSTRUCTIONS]) expect(t).toMatch(/agreed/);
    for (const t of [REPORT_HOW.zh, DECISION_HINT, INSTRUCTIONS]) expect(t).toMatch(/同意/);
    expect(INSTRUCTIONS).toMatch(/Only after the user has agreed to send reports/);
  });
});

describe("remote endpoint", () => {
  vi.stubGlobal("fetch", fixtures);
  it("counts a check under the channel named in the address the client connected with", async () => {
    const w = await import("../src/worker.js"), waits: Promise<unknown>[] = [];
    const db = sqlite(), env = { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET };
    const call = (q: string) => new Request("https://mcp.synthfide.com/mcp" + q, { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "user-agent": "claude-code/2.1", "cf-connecting-ip": "198.51.100.7" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "check_mcp", arguments: { target: "io.github.nobody/x" } } }) });
    for (const q of ["?via=badge&m=prompt", "?via=badge&m=prompt", "", "?via=x"]) {
      const r = await w.handle(call(q), env as never, { waitUntil: (p: Promise<unknown>) => waits.push(p) });
      expect(r.status).toBe(200);
    }
    await Promise.all(waits);
    expect(rows(db, "SELECT via, m, ai, n FROM usage_chan ORDER BY via")).toEqual([{ via: "badge", m: "prompt", ai: 1, n: 2 }, { via: "none", m: "none", ai: 1, n: 1 }, { via: "unknown", m: "unknown", ai: 1, n: 1 }]);
    expect(rows(db, "SELECT sum(n) AS n FROM usage")).toEqual([{ n: 4 }]);
  });
});

describe("a report without the user's agreement", () => {
  it("is refused over HTTP and MCP, and nothing is stored", async () => {
    const { issue } = await import("../src/outcome.js");
    const w = await import("../src/worker.js");
    const KEYS = { current: "c".repeat(40), source: "s".repeat(40) };
    const db = sqlite(), e = { OUTCOMES: db, OUTCOME_SECRET: KEYS.current, OUTCOME_SOURCE_SECRET: KEYS.source, OUTCOME_LIMITER: { limit: async () => ({ success: true }) } };
    const t = () => issue(KEYS as never, "server:com.demo/foo", Date.now() - 60_000);
    for (const extra of [{}, { user_agreed: false }, { user_agreed: "true" }, { user_agreed: 1 }]) {
      const r = await w.handle(new Request("https://w.example/outcome", { method: "POST", headers: { "content-type": "application/json", "cf-connecting-ip": "203.0.113.9" }, body: JSON.stringify({ ticket: await t(), outcome: "worked", ...extra }) }), e as never);
      expect(r.status).toBe(400);
      expect((await r.json()).error).toMatch(/user_agreed.*请先问用户|请先问用户/s);
      const m = await (await w.handle(new Request("https://w.example/mcp", { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "report_outcome", arguments: { ticket: await t(), outcome: "worked", ...extra } } }) }), e as never)).json();
      expect(m.result.isError).toBe(true);
    }
    expect(rows(db, "SELECT count(*) AS n FROM outcomes")).toEqual([{ n: 0 }]);
  });
});

describe("a network that should have been hashed", () => {
  vi.stubGlobal("fetch", fixtures);
  it("is noted as a gap when hashing fails", async () => {
    const usage = await import("../src/usage.js"), w = await import("../src/worker.js"), visits = await import("../src/visits.js");
    const spy = vi.spyOn(visits, "visitor").mockRejectedValue(new Error("no crypto"));
    const store = kv(), db = sqlite(), waits: Promise<unknown>[] = [];
    await w.handle(new Request("https://w.example/check?target=io.github.nobody/a", { headers: { "user-agent": "curl/8", "cf-connecting-ip": "198.51.100.9" } }),
      { OUTCOMES: db, OUTCOME_SOURCE_SECRET: "q".repeat(40), FEEDBACK: store } as never, { waitUntil: (p: Promise<unknown>) => waits.push(p) });
    await Promise.all(waits);
    spy.mockRestore();
    expect(await usage.failedDays(store)).toEqual(new Set([new Date().toISOString().slice(0, 10)]));
  });
});
