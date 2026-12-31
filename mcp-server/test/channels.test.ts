// Channels: where a copied setup came from (via) and how (m), counted per AI-app network and week without keeping
// networks longer than 8 days; reports only with the user's agreement.
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { describe, expect, it, vi } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { channelSection } from "../src/stats.js";
import { board, channelOf, channels, netOf, record, ROWS_MAX, rollup, weekOf } from "../src/usage.js";
import { DECISION_HINT, REPORT_HOW } from "../src/outcome.js";
import { SERVER_INSTRUCTIONS as INSTRUCTIONS } from "../src/tools.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
/** The endpoint's database, in memory (the same schema). `down` makes every statement fail. */
function sqlite(started = true): DB & { raw: DatabaseSync; down: boolean } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  if (started) raw.exec("INSERT INTO chan_start VALUES (1, '2031-01-01')"); // counting began long before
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
const D = (s: string, t = "12:00:00") => Date.parse(`${s}T${t}Z`);
const chanRows = (db: ReturnType<typeof sqlite>) => rows(db, "SELECT day, via, m FROM chan_nets ORDER BY day, via, m");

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
    expect(["2031-03-03", "2031-03-04", "2031-03-09", "2031-03-10"].map(weekOf)).toEqual([
      "2031-03-03",
      "2031-03-03",
      "2031-03-03",
      "2031-03-10",
    ]);
  });
});

describe("channel counts", () => {
  const net = (n: string) => netOf(SECRET, n, "agent:claude");
  const CH = { via: "badge", m: "prompt" };
  it("keeps each AI-app network that checks once a day and channel, also without a channel", async () => {
    const db = sqlite(),
      a = await net("a"),
      b = await netOf(SECRET, "b", "script");
    for (let i = 0; i < 3; i++) await record(db, "agent:claude", "check_mcp", "ok", a, D("2031-03-04"), CH);
    await record(db, "agent:claude", "check_agent", "ok", a, D("2031-03-05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", a, D("2031-03-05")); // the same network, set up another way
    await record(db, "agent:claude", "search_servers", "ok", a, D("2031-03-05"), { via: "share", m: "package" }); // not a check
    await record(db, "script", "check_mcp", "ok", b, D("2031-03-05"), CH); // not an AI app
    await record(db, "bot", "check_mcp", "ok", a, D("2031-03-05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", null, D("2031-03-05"), CH); // no network, no channel row
    expect(chanRows(db)).toEqual([
      { day: "2031-03-04", via: "badge", m: "prompt" },
      { day: "2031-03-05", via: "badge", m: "prompt" },
      { day: "2031-03-05", via: "none", m: "none" },
    ]);
  });
  it("reserves the membership index and marks a day where a channel check may not have fit", async () => {
    const db = sqlite();
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    await record(db, "agent:claude", "search_servers", "ok", await net("a"), D("2031-03-04"));
    expect(rows(db, "SELECT rows FROM usage_budget")).toEqual([{ rows: 21 }]);
    const full = sqlite();
    full.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04', ${ROWS_MAX - 9})`); // room for a plain call, not for a check
    await record(full, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-04"), CH);
    expect([rows(full, "SELECT * FROM usage"), chanRows(full)]).toEqual([[], []]);
    expect((await channels(full, "2031-03-05"))?.weeks[0]).toMatchObject({
      week: "2031-03-03",
      full: true,
      live: true,
    });
    const own = sqlite(); // the project's own share being used up says nothing about people's calls
    own.raw.exec(`INSERT INTO usage_budget VALUES ('2031-03-04#other', ${ROWS_MAX})`);
    expect((await channels(own, "2031-03-05"))?.weeks[0]).toMatchObject({ week: "2031-03-03", full: false });
    expect((await board(full, D("2031-03-05"), async () => ({}))).days.find((d) => d.day === "2031-03-04")?.full).toBe(
      true,
    ); // the daily table too
  });
  it("keeps last week once, each network once per channel and once in all, and clears old hashes in the same step", async () => {
    const db = sqlite();
    for (const n of ["a", "b"])
      await record(db, "agent:claude", "check_mcp", "ok", await net(n), D("2031-03-03", "00:00:05"), CH);
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-09")); // a again, another way
    await record(db, "agent:claude", "check_mcp", "ok", await net("d"), D("2031-03-10"), CH); // the next week
    await rollup(db, D("2031-03-09", "23:07:00")); // still the same week
    expect(rows(db, "SELECT * FROM chan_weeks")).toEqual([]);
    await rollup(db, D("2031-03-10", "00:07:00"));
    expect(rows(db, "SELECT via, m, networks FROM chan_weeks ORDER BY via")).toEqual([
      { via: "*", m: "*", networks: 2 },
      { via: "badge", m: "prompt", networks: 2 },
      { via: "none", m: "none", networks: 1 },
    ]);
    await record(db, "agent:claude", "check_mcp", "ok", await net("e"), D("2031-03-08"), CH); // a late write changes nothing kept
    await record(db, "agent:claude", "check_mcp", "ok", await net("f"), D("2031-03-08"), {
      via: "share",
      m: "package",
    }); // nor a new channel
    await rollup(db, D("2031-03-10", "01:07:00"));
    expect(rows(db, "SELECT via, networks FROM chan_weeks ORDER BY via")).toEqual([
      { via: "*", networks: 2 },
      { via: "badge", networks: 2 },
      { via: "none", networks: 1 },
    ]);
    await rollup(db, D("2031-03-12", "00:07:00"));
    expect(rows(db, "SELECT min(day) AS d FROM chan_nets")).toEqual([{ d: "2031-03-08" }]);
  });
  it("keeps a week with no checks as zero, and every week left over after days without a run", async () => {
    const db = sqlite();
    await rollup(db, D("2031-03-10", "00:07:00"));
    expect(rows(db, "SELECT week, via, networks FROM chan_weeks")).toEqual([
      { week: "2031-03-03", via: "*", networks: 0 },
    ]);
    const late = sqlite();
    for (const day of ["2031-02-24", "2031-03-03", "2031-03-08"])
      late.raw.exec(`INSERT INTO chan_nets VALUES ('${day}', 'badge', 'prompt', 'k', 'a')`);
    late.down = true;
    for (const day of ["2031-03-10", "2031-03-11"]) await expect(rollup(late, D(day, "00:07:00"))).rejects.toThrow();
    late.down = false;
    await rollup(late, D("2031-03-12", "00:07:00")); // Wednesday: 03-03 is past the 8 days, its records are still there
    expect(rows(late, "SELECT week, networks FROM chan_weeks WHERE via = '*' ORDER BY week")).toEqual([
      { week: "2031-02-24", networks: 1 },
      { week: "2031-03-03", networks: 1 },
    ]);
    expect(rows(late, "SELECT day FROM chan_nets")).toEqual([{ day: "2031-03-08" }]);
    expect(rows(late, "SELECT day FROM chan_paused")).toEqual([]); // those weeks are whole
    late.raw.exec("INSERT INTO chan_nets VALUES ('2031-03-11', 'badge', 'prompt', 'k', 'a')");
    late.raw.exec("DELETE FROM chan_nets");
    expect(rows(late, "SELECT day FROM chan_paused")).toEqual([{ day: "2031-03-11" }]); // cleared before its week was kept, by whatever program: noted
  });
  it("never shows a week before counting began as zero, nor a week it only partly covered", async () => {
    const db = sqlite(false);
    await rollup(db, D("2031-03-10", "00:07:00")); // first run, on a Monday
    await rollup(db, D("2031-03-17", "00:07:00")); // the week of the first run began before it: not kept
    expect(rows(db, "SELECT * FROM chan_weeks")).toEqual([]);
    await rollup(db, D("2031-03-24", "00:07:00")); // the first full week
    expect(rows(db, "SELECT week, via, networks FROM chan_weeks")).toEqual([
      { week: "2031-03-17", via: "*", networks: 0 },
    ]);
    const c = (await channels(db, "2031-03-24"))!;
    expect(c.since).toBe("2031-03-10");
    expect(c.weeks.map((w) => w.rows?.length ?? null)).toEqual([1, 1, null, null, null, null]);
    const fresh = sqlite(false);
    fresh.raw.exec("INSERT INTO usage_nets VALUES ('2031-03-01', 'k', 'old')"); // even with an old record still there
    await record(fresh, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-11"), CH); // before the first run: not kept
    expect([chanRows(fresh), rows(fresh, "SELECT * FROM chan_paused")]).toEqual([[], []]);
    fresh.raw.exec("DELETE FROM usage_nets");
    expect((await channels(fresh, "2031-03-11"))!.weeks.every((w) => w.rows === null)).toBe(true); // nothing at all before the first run
    await rollup(fresh, D("2031-03-11", "13:07:00"));
    await record(fresh, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-11", "14:00:00"), CH);
    expect(chanRows(fresh).length).toBe(1);
  });
  it("holds back channel records while an old network record is still there, and marks those days", async () => {
    const db = sqlite();
    db.raw.exec("INSERT INTO usage_nets VALUES ('2031-03-01', 'k', 'old')");
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-11"), CH);
    expect(chanRows(db)).toEqual([]);
    expect(rows(db, "SELECT day FROM chan_paused")).toEqual([{ day: "2031-03-11" }]);
    const c = (await channels(db, "2031-03-12"))!;
    expect(c.stale).toBe("2031-03-01");
    expect(c.weeks[0]).toMatchObject({ week: "2031-03-10", paused: true });
    const full = sqlite();
    full.raw.exec(
      `INSERT INTO usage_nets VALUES ('2031-03-01', 'k', 'old'); INSERT INTO usage_budget VALUES ('2031-03-11', ${ROWS_MAX - 6})`,
    );
    await record(full, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-11"), CH);
    expect(rows(full, "SELECT * FROM chan_paused")).toEqual([]); // no room: nothing written, the day shows as full
    db.raw.exec("DELETE FROM usage_nets");
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-11"), CH);
    expect(chanRows(db).length).toBe(1);
  });
  it("clears no hash when last week cannot be kept, so the next run can still keep it", async () => {
    const db = sqlite();
    await record(db, "agent:claude", "check_mcp", "ok", await net("a"), D("2031-03-01"), CH);
    db.raw.exec("DROP TABLE chan_weeks");
    await expect(rollup(db, D("2031-03-10", "00:07:00"))).rejects.toThrow();
    expect(chanRows(db).length).toBe(1);
  });
  it("lists every week of the page; a finished week that was not kept has no rows, not zero", async () => {
    const db = sqlite();
    db.raw.exec(
      "INSERT INTO chan_weeks VALUES ('2031-02-24', '*', '*', 4), ('2031-03-03', '*', '*', 0), ('2031-02-17', 'badge', 'prompt', 3)",
    );
    db.raw.exec(
      "INSERT INTO chan_nets VALUES ('2031-03-10', 'badge', 'prompt', 'k', 'a'), ('2031-03-11', 'badge', 'prompt', 'k', 'a')",
    );
    const c = (await channels(db, "2031-03-11"))!;
    expect(c.weeks.map((w) => [w.week, w.rows?.find((r) => r.via === "*")?.networks ?? null])).toEqual([
      ["2031-03-10", 1],
      ["2031-03-03", 0],
      ["2031-02-24", 4],
      ["2031-02-17", null],
      ["2031-02-10", null],
      ["2031-02-03", null],
    ]);
    expect(c.stale).toBeUndefined();
    db.raw.exec("INSERT INTO chan_nets VALUES ('2031-03-01', 'badge', 'prompt', 'k', 'z')");
    expect((await channels(db, "2031-03-11"))?.stale).toBe("2031-03-01");
  });
  it("returns nothing rather than a wrong number when a read fails, even before it starts", async () => {
    const db = sqlite();
    db.prepare = () => {
      throw new Error("no table");
    };
    await expect(channels(db, "2031-03-11")).resolves.toBeUndefined();
    for (const table of ["chan_weeks", "chan_nets", "usage_budget", "chan_paused", "chan_start", "usage_nets"]) {
      // any one part
      const one = sqlite();
      one.raw.exec(`DROP TABLE ${table}`);
      await expect(channels(one, "2031-03-11"), table).resolves.toBeUndefined();
    }
  });
  it("the page shows no number for a week that was not kept, and no change next to a week whose day was full", () => {
    const T = (en: string) => en,
      Z = (_: string, zh: string) => zh;
    const r = (networks: number, via = "*", m = "*") => ({ via, m, networks });
    const c = {
      weeks: [
        { week: "2031-03-10", live: true, full: false, paused: false, rows: [r(9), r(3, "badge", "prompt")] },
        { week: "2031-03-03", live: false, full: false, paused: false, rows: null },
        { week: "2031-02-24", live: false, full: false, paused: false, rows: [r(4)] },
        { week: "2031-02-17", live: false, full: true, paused: false, rows: [r(2)] },
        { week: "2031-02-10", live: false, full: false, paused: true, rows: [r(1)] },
      ],
      since: "2031-01-01",
    };
    const en = channelSection(c, T),
      zh = channelSection(c, Z);
    expect(en).toMatch(/2031-03-03<\/td><td>not counted<\/td><td>—/);
    expect(en).toMatch(/2031-02-24<\/td><td>4<\/td><td>—/); // the week before was full
    expect(en).toMatch(/2031-02-17 · daily limit reached, count may be low<\/td><td>2<\/td><td>—/);
    expect(zh).toContain("有一天记录已满，可能偏少");
    expect(zh).toContain("项目介绍页上的徽章");
    expect(zh).toContain("把说明发给 AI");
    expect(en).toContain("Project page badge");
    expect(en).toContain("Sent instructions to AI");
    expect(zh).toContain("同一组每周查多少次都只算一组");
    expect(zh).toContain("不能把各行相加当作总人数");
    expect(en).toContain("these numbers cannot be added together");
    expect(en).toMatch(/2031-03-10 \(so far\)<\/td><td>9<\/td><td>—/);
    for (const s of [en, zh]) {
      const visible = s.replace(/<[^>]*>/g, " ");
      expect(visible).not.toMatch(
        /\b(?:check_mcp|check_agent|networks?|hash(?:es)?|UTC|kid|via|ticket|ROWS|MCP|README)\b/i,
      );
      expect(visible).not.toMatch(/网络数|接入地址|NaN|Infinity/);
    }
    expect(zh).toContain("本周至今");
    expect(zh).toMatch(/2031-03-03<\/td><td>没有统计到/);
    expect(
      channelSection(
        { since: "2031-01-01", weeks: [c.weeks[2], { ...c.weeks[4], paused: false, week: "2031-02-17" }] },
        T,
      ),
    ).toMatch(/<td>4<\/td><td>\+300%/);
    expect(en).toMatch(/2031-02-10 · counting paused, count may be low<\/td><td>1<\/td><td>—/);
    expect(zh).toContain("暂停过记录，可能偏少");
    expect(channelSection({ since: null, weeks: [] }, Z)).toContain("还没开始统计");
    expect(channelSection({ since: null, weeks: [] }, T)).toContain("Counting has not started yet");
    expect(channelSection(undefined, Z)).toContain("暂时读不到");
    expect(channelSection(undefined, T)).toContain("could not read the weekly figures");
    const stale = { ...c, stale: "2031-02-01" };
    expect(channelSection(stale, Z)).toContain("清理完成前暂停记录新的渠道数据");
    expect(channelSection(stale, T)).toContain("New channel records are paused");
  });

  it("explains all setup routes without exposing internal names or untrusted text", () => {
    const T = (en: string) => en,
      Z = (_: string, zh: string) => zh;
    const c = {
      since: "2031-01-01",
      weeks: [
        {
          week: "2031-03-03",
          live: false,
          full: false,
          paused: false,
          rows: [
            { via: "*", m: "*", networks: 9 },
            { via: "direct", m: "package", networks: 5 },
            { via: "badge", m: "prompt", networks: 3 },
            { via: "share", m: "prompt", networks: 2 },
            { via: "none", m: "none", networks: 1 },
            { via: "unknown", m: "unknown", networks: 1 },
            { via: "<img src=x>", m: "<script>", networks: 1 },
          ],
        },
      ],
    };
    const zh = channelSection(c, Z),
      en = channelSection(c, T);
    for (const text of [
      "直接打开网站",
      "复制安装文件",
      "项目介绍页上的徽章",
      "把说明发给 AI",
      "别人分享的链接",
      "没有填写来源",
      "没有填写方式",
      "无法判断来源",
      "无法判断方式",
    ])
      expect(zh).toContain(text);
    for (const text of [
      "Opened the website directly",
      "Copied the setup files",
      "Shared link",
      "No source given",
      "No method given",
      "Unknown source",
      "Unknown method",
    ])
      expect(en).toContain(text);
    expect(zh).toMatch(/2031-03-03<\/td><td>9<\/td><td>—/);
    for (const s of [zh, en]) {
      expect(s).not.toContain("<img");
      expect(s).not.toContain("<script>");
      expect(s).not.toContain("undefined");
    }
  });

  it("shows growth from zero and suppresses comparisons across incomplete weeks", () => {
    const T = (en: string) => en,
      Z = (_: string, zh: string) => zh;
    const week = (date: string, n: number) => ({
      week: date,
      live: false,
      full: false,
      paused: false,
      rows: [{ via: "*", m: "*", networks: n }],
    });
    const a = week("2031-03-03", 5),
      b = week("2031-02-24", 0);
    const c = { since: "2031-01-01", weeks: [a, b] };
    expect(channelSection(c, Z)).toContain("从零开始增长");
    expect(channelSection(c, T)).toContain("Up from zero");
    expect(channelSection({ ...c, weeks: [week(a.week, 0), b] }, T)).toContain("<td>0%</td>");
    for (const previous of [
      { ...b, paused: true },
      { ...b, full: true },
      { ...b, rows: null },
    ]) {
      const t = channelSection({ ...c, weeks: [a, previous] }, T);
      expect(t).toMatch(/2031-03-03<\/td><td>5<\/td><td>—/);
      expect(t).not.toContain("Up from zero");
    }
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
    const w = await import("../src/worker.js"),
      waits: Promise<unknown>[] = [];
    const db = sqlite(),
      env = { OUTCOMES: db, OUTCOME_SOURCE_SECRET: SECRET };
    const call = (q: string) =>
      new Request("https://mcp.synthfide.com/mcp" + q, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          accept: "application/json, text/event-stream",
          "user-agent": "claude-code/2.1",
          "cf-connecting-ip": "198.51.100.7",
        },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 2,
          method: "tools/call",
          params: { name: "check_mcp", arguments: { target: "io.github.nobody/x" } },
        }),
      });
    for (const q of ["?via=badge&m=prompt", "?via=badge&m=prompt", "", "?via=x"]) {
      const r = await w.handle(call(q), env as never, { waitUntil: (p: Promise<unknown>) => waits.push(p) });
      expect(r.status).toBe(200);
    }
    await Promise.all(waits);
    expect(rows(db, "SELECT via, m FROM chan_nets ORDER BY via")).toEqual([
      { via: "badge", m: "prompt" },
      { via: "none", m: "none" },
      { via: "unknown", m: "unknown" },
    ]);
    expect(rows(db, "SELECT sum(n) AS n FROM usage")).toEqual([{ n: 4 }]);
  });
});

describe("a report without the user's agreement", () => {
  it("is refused over HTTP and MCP, and nothing is stored", async () => {
    const { issue } = await import("../src/outcome.js");
    const w = await import("../src/worker.js");
    const KEYS = { current: "c".repeat(40), source: "s".repeat(40) };
    const db = sqlite(),
      e = {
        OUTCOMES: db,
        OUTCOME_SECRET: KEYS.current,
        OUTCOME_SOURCE_SECRET: KEYS.source,
        OUTCOME_LIMITER: { limit: async () => ({ success: true }) },
      };
    const t = () => issue(KEYS as never, "server:com.demo/foo", Date.now() - 60_000);
    for (const extra of [{}, { user_agreed: false }, { user_agreed: "true" }, { user_agreed: 1 }]) {
      const r = await w.handle(
        new Request("https://w.example/outcome", {
          method: "POST",
          headers: { "content-type": "application/json", "cf-connecting-ip": "203.0.113.9" },
          body: JSON.stringify({ ticket: await t(), outcome: "worked", ...extra }),
        }),
        e as never,
      );
      expect(r.status).toBe(400);
      expect((await r.json()).error).toMatch(/user_agreed.*请先问用户|请先问用户/s);
      const m = await (
        await w.handle(
          new Request("https://w.example/mcp", {
            method: "POST",
            headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
            body: JSON.stringify({
              jsonrpc: "2.0",
              id: 1,
              method: "tools/call",
              params: { name: "report_outcome", arguments: { ticket: await t(), outcome: "worked", ...extra } },
            }),
          }),
          e as never,
        )
      ).json();
      expect(m.result.isError).toBe(true);
    }
    expect(rows(db, "SELECT count(*) AS n FROM outcomes")).toEqual([{ n: 0 }]);
  });
  it("with the agreement, a forged ticket is refused for the ticket itself (the deploy check relies on this)", async () => {
    const w = await import("../src/worker.js");
    const e = {
      OUTCOMES: sqlite(),
      OUTCOME_SECRET: "c".repeat(40),
      OUTCOME_SOURCE_SECRET: "s".repeat(40),
      OUTCOME_LIMITER: { limit: async () => ({ success: true }) },
    };
    const r = await w.handle(
      new Request("https://w.example/outcome", {
        method: "POST",
        headers: { "content-type": "application/json", "cf-connecting-ip": "203.0.113.9" },
        body: JSON.stringify({
          ticket: "t1.00000000.e30.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
          user_agreed: true,
          outcome: "worked",
        }),
      }),
      e as never,
    );
    expect(r.status).toBe(400);
    expect(await r.text()).toContain("Invalid ticket");
    const yml = readFileSync(new URL("../../.github/workflows/mcp-worker.yml", import.meta.url), "utf8");
    expect(yml).toContain('"user_agreed":true,"outcome":"worked"');
    expect(yml).toContain("grep -q 'Invalid ticket'");
  });
});
