// Channels: where a copied setup came from (via) and how (m), counted per network and week without keeping networks
// longer than 8 days; failed writes noted; reports only with the user's agreement.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { classify, clientInfoName, counted, sessionClient, sessionToken, visitor } from "../src/visits.js";
import { channelSection } from "../src/stats.js";
import { channelOf, channels, failKey, netOf, noteFail, record, ROWS_MAX, rollup, weekOf } from "../src/usage.js";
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


const kv = () => { const m = new Map<string, string>(); return { m, down: false, async put(k: string, v: string) { if (this.down) throw new Error("down"); m.set(k, v); }, async get(k: string) { if (this.down) throw new Error("down"); return m.get(k) ?? null; } }; };
const D = (s: string, t = "12:00:00") => Date.parse(`${s}T${t}Z`);
const chanRows = (db: ReturnType<typeof sqlite>) => rows(db, "SELECT week, via, m, ai FROM usage_chan ORDER BY via, m, ai");

describe("channel of a setup", () => {
  it("takes only the fixed words; anything else is unknown, and no words at all is no channel", () => {
    const u = (q: string) => channelOf(new URL("https://mcp.synthfide.com/mcp" + q));
    expect(u("")).toBeNull();
    expect(u("?via=badge&m=package")).toEqual({ via: "badge", m: "package" });
    expect(u("?via=share&m=prompt")).toEqual({ via: "share", m: "prompt" });
    expect(u("?via=direct")).toEqual({ via: "direct", m: "unknown" });
    expect(u("?via=evil.example&m=<script>")).toEqual({ via: "unknown", m: "unknown" });
    expect(u("?m=prompt")).toEqual({ via: "unknown", m: "prompt" });
  });
  it("weeks start on Monday (UTC)", () => {
    expect(["2031-03-03", "2031-03-04", "2031-03-09", "2031-03-10"].map(weekOf)).toEqual(["2031-03-03", "2031-03-03", "2031-03-03", "2031-03-10"]);
  });
});

describe("channel counts", () => {
  const net = (n: string) => netOf(SECRET, n, "agent:claude");
  const CH = { via: "badge", m: "prompt" };
  it("keeps a network once per week and channel, only for the two checks, and tells AI apps from scripts", async () => {
    const db = sqlite(), a = await net("a"), b = await netOf(SECRET, "b", "script");
    for (const t of ["2031-03-04", "2031-03-05"]) await record(db, "agent:claude", "check_mcp", "ok", a, D(t), CH);
    await record(db, "agent:claude", "check_agent", "ok", a, D("2031-03-05"), CH);
    await record(db, "agent:claude", "search_servers", "ok", a, D("2031-03-05"), { via: "share", m: "package" }); // not a check
    await record(db, "script", "check_mcp", "ok", b, D("2031-03-05"), CH);
    await record(db, "bot", "check_mcp", "ok", a, D("2031-03-05"), CH); // crawlers are never counted
    await record(db, "agent:claude", "check_mcp", "ok", null, D("2031-03-05"), CH); // no network, no channel row
    expect(chanRows(db)).toEqual([{ week: "2031-03-03", via: "badge", m: "prompt", ai: 0 }, { week: "2031-03-03", via: "badge", m: "prompt", ai: 1 }]);
    expect(JSON.stringify(rows(db, "SELECT * FROM usage_chan"))).not.toContain('"a"');
  });
  it("costs two more rows only when a channel row is written, and stops with the day's budget", async () => {
    const db = sqlite();
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"));
    expect(rows(db, "SELECT rows FROM usage_budget")).toEqual([{ rows: 14 }]);
    const full = sqlite();
    full.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04', ${ROWS_MAX - 7})`); // room for a plain call, not one with a channel
    await record(full, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    expect([rows(full, "SELECT * FROM usage"), chanRows(full)]).toEqual([[], []]);
  });
  it("keeps a finished week's count without any hash, and clears the hashes within 8 days", async () => {
    const db = sqlite();
    for (const n of ["a", "b", "c"]) await record(db, "agent:claude", "check_mcp", "ok", await net(n), D("2031-03-03", "00:00:05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", await net("d"), D("2031-03-10"), CH); // the next week
    await rollup(db, D("2031-03-09", "23:07:00")); // still the same week: nothing is kept or cleared yet
    expect(rows(db, "SELECT * FROM usage_chan_weeks")).toEqual([]);
    await rollup(db, D("2031-03-10", "00:07:00"));
    expect(rows(db, "SELECT week, via, m, ai, networks FROM usage_chan_weeks")).toEqual([{ week: "2031-03-03", via: "badge", m: "prompt", ai: 1, networks: 3 }]);
    expect(chanRows(db).map((r) => r.week)).toEqual(["2031-03-10"]);
    await rollup(db, D("2031-03-10", "01:07:00")); // runs again: the count is not doubled
    expect(rows(db, "SELECT networks FROM usage_chan_weeks")).toEqual([{ networks: 3 }]);
  });
});

describe("gaps", () => {
  it("notes a failed write under its day in a store of its own", async () => {
    const db = sqlite(), store = kv(); db.down = true;
    await expect(record(db, "agent:claude", "check_mcp", "ok", await netOf(SECRET, "a", "agent:claude"), D("2031-03-04"), null, store)).resolves.toBeUndefined();
    expect([...store.m.keys()]).toEqual([failKey("2031-03-04")]);
  });
  it("writes a fixed log line when the note itself cannot be written", async () => {
    const store = kv(); store.down = true;
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await noteFail(store, "2031-03-04");
    await noteFail(undefined, "2031-03-05");
    expect(log.mock.calls.map((c) => c[0])).toEqual(["usage_write_failed 2031-03-04", "usage_write_failed 2031-03-05"]);
    log.mockRestore();
  });
  it("lists noted days and days at the record limit as gaps, and says when the notes could not be read", async () => {
    const db = sqlite(), store = kv();
    store.m.set(failKey("2031-03-05"), "1");
    db.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-06', ${ROWS_MAX})`);
    const c = await channels(db, "2031-03-10", store);
    expect(c?.gaps).toEqual(["2031-03-05", "2031-03-06"]);
    expect(c?.gaps_unknown).toBeUndefined();
    store.down = true;
    expect((await channels(db, "2031-03-10", store))?.gaps_unknown).toBe(true);
    expect((await channels(db, "2031-03-10"))?.gaps_unknown).toBe(true); // no store: nothing is known
  });
  it("the page shows observed values: it never calls a week complete and never suggests stopping a channel", async () => {
    const T = (en: string, zh: string) => en, Z = (en: string, zh: string) => zh;
    const c = { weeks: [{ week: "2031-03-03", via: "badge", m: "prompt", ai: 1, networks: 0 }, { week: "2031-03-10", via: "direct", m: "package", ai: 1, networks: 2, live: true }], gaps: ["2031-03-05"] };
    const en = channelSection(c, T), zh = channelSection(c, Z);
    expect(en).toContain("2031-03-03 · known gap");
    expect(zh).toContain("2031-03-03 · 发现缺失");
    expect(zh).toContain("本周至今");
    for (const w of [/complete(?!\.)/i, /\bstop\b/i]) expect(en.replace("No week is known to be complete", "")).not.toMatch(w);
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
    expect(rows(db, "SELECT via, m, ai FROM usage_chan ORDER BY via")).toEqual([{ via: "badge", m: "prompt", ai: 1 }, { via: "unknown", m: "unknown", ai: 1 }]);
    expect(rows(db, "SELECT sum(n) AS n FROM usage")).toEqual([{ n: 4 }]);
  });
});
