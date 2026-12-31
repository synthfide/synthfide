// Usage reports: tickets, sources, the D1 store (real SQL through node:sqlite), the remote endpoint and the rule that
// reports never change a score or a check_agent status.
import { readFileSync, existsSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { AjvJsonSchemaValidator } from "@modelcontextprotocol/sdk/validation/ajv";
import { describe, expect, it, vi } from "vitest";
import {
  d1Store,
  issue,
  network,
  record,
  sourceOf,
  verify,
  DAILY_CAP,
  PROBLEMS,
  STAGES,
  OUTCOMES,
  SUBJECT,
  TICKET_TTL,
  TICKET_WAIT,
  type D1,
} from "../src/outcome.js";
import { assess, type AgentProfile } from "../src/agents.js";
import { addDays, decisions, experience, utcDay } from "../src/usage.js";

const KEYS = { current: "k".repeat(40), source: "s".repeat(40) };
const T0 = Date.parse("2026-12-18T00:00:00Z");
const later = (s: number) => T0 + s * 1000;

/** D1's prepare/bind/first/run over node:sqlite, so the store's SQL is the SQL that runs. */
export function sqliteD1(): D1 & { db: DatabaseSync } {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8"));
  return {
    db,
    prepare: (sql: string) => ({
      bind: (...v: unknown[]) => ({
        first: async <T>() => (db.prepare(sql).get(...(v as never[])) ?? null) as T | null,
        run: async () => ({ meta: { changes: Number(db.prepare(sql).run(...(v as never[])).changes) } }),
      }),
    }),
  };
}

describe("tickets", () => {
  it("round-trips the subject and refuses early, late, forged and other-key tickets", async () => {
    const t = await issue(KEYS, "server:io.github.a/b", T0);
    expect(await verify(KEYS, t, later(TICKET_WAIT - 1))).toMatchObject({
      ok: false,
      error: expect.stringContaining("too early"),
    });
    expect(await verify(KEYS, t, later(TICKET_WAIT))).toMatchObject({
      ok: true,
      t: { subject: "server:io.github.a/b" },
    });
    expect(await verify(KEYS, t, later(TICKET_TTL + 1))).toMatchObject({
      ok: false,
      error: expect.stringContaining("expired"),
    });
    expect((await verify({ ...KEYS, current: "x".repeat(40) }, t, later(60))).ok).toBe(false);
    const [v, k, body, sig] = t.split(".");
    const other = Buffer.from(
      JSON.stringify({ ...JSON.parse(Buffer.from(body, "base64url").toString()), s: "server:io.github.evil/x" }),
    ).toString("base64url");
    expect((await verify(KEYS, [v, k, other, sig].join("."), later(60))).ok).toBe(false); // subject changed, signature kept
    expect((await verify(KEYS, t.slice(0, -2) + (t.endsWith("AA") ? "AB" : "AA"), later(60))).ok).toBe(false);
    for (const junk of [undefined, 1, "", "t1", "t1.a.b.c", "x".repeat(2000)])
      expect((await verify(KEYS, junk, later(60))).ok).toBe(false);
  });
  it("still accepts tickets signed with the previous key after a rotation, and a network stays one source", async () => {
    const t = await issue(KEYS, "agent:example.com", T0),
      rotated = { ...KEYS, current: "n".repeat(40), previous: KEYS.current };
    expect((await verify(rotated, t, later(60))).ok).toBe(true);
    const d = sqliteD1(),
      net = "203.0.113.0/24";
    await record(d1Store(d), KEYS, { user_agreed: true, ticket: t, outcome: "worked" }, net, 1, later(60));
    await record(
      d1Store(d),
      rotated,
      { user_agreed: true, ticket: await issue(rotated, "agent:example.com", T0), outcome: "failed" },
      net,
      1,
      later(60),
    );
    expect(d.db.prepare("SELECT count(DISTINCT source) AS n, count(*) AS rows FROM outcomes").get()).toEqual({
      n: 1,
      rows: 2,
    });
  });
  it("waits the full 30 seconds, to the millisecond", async () => {
    const t = await issue(KEYS, "agent:example.com", T0 + 999);
    expect((await verify(KEYS, t, T0 + 999 + TICKET_WAIT * 1000 - 1)).ok).toBe(false);
    expect((await verify(KEYS, t, T0 + 999 + TICKET_WAIT * 1000)).ok).toBe(true);
  });
  it("every ticket has its own id", async () => {
    const ids = new Set(
      await Promise.all(
        Array.from(
          { length: 50 },
          async () => ((await verify(KEYS, await issue(KEYS, "agent:example.com", T0), later(60))) as any).t.id,
        ),
      ),
    );
    expect(ids.size).toBe(50);
  });
  it("is issued only for a well-formed subject", async () => {
    for (const s of [
      "server:io.github.a/b",
      "server:com.example/a/b",
      "agent:example.com",
      "agent:example.com/agents/x~ab12",
    ])
      expect(SUBJECT.test(s)).toBe(true);
    for (const s of [
      "server:a",
      "server:a/../b",
      "server:a//b",
      "server:a/b/",
      "agent:localhost",
      "agent:example.com/..",
      "agent:Example.com",
      "x:a/b",
      "",
    ]) {
      expect(SUBJECT.test(s)).toBe(false);
      await expect(issue(KEYS, s)).rejects.toThrow();
    }
  });
});

describe("sources", () => {
  it("are networks: IPv4 /24 and IPv6 /48", () => {
    expect(network("203.0.113.7")).toBe("203.0.113.0/24");
    expect(network("203.0.113.200")).toBe(network("203.0.113.1"));
    expect(network("2001:db8:abcd:12::1")).toBe("2001:db8:abcd::/48");
    expect(network("2001:db8:abcd:ffff:1:2:3:4")).toBe(network("2001:0db8:abcd::9"));
    expect(network("::ffff:198.51.100.4")).toBe("198.51.100.0/24");
    expect(network(null)).toBe("unknown");
    expect(network("::ffff:c633:6404")).toBe("198.51.100.0/24"); // the same IPv4-mapped address in hex
    expect(network("::ffff:0:198.51.100.4")).not.toBe("198.51.100.0/24"); // IPv4-translated, not mapped: an IPv6 network
    expect(network("2001:db8:1::203.0.113.5")).toBe("2001:db8:1::/48");
    expect(network("::1")).toBe("0:0:0::/48");
    expect(network("fe80::1%eth0")).toBe("fe80:0:0::/48");
    for (const bad of [
      "1:2:3:4:5:6:7:8:9",
      "1::2::3",
      "gggg::1",
      "999.1.1.1",
      "1.2.3",
      "::ffff:300.1.1.1",
      "1:2:3:4:5:6:7",
    ])
      expect(network(bad), bad).toBe("unknown");
  });
  it("are hashed per subject: one network is a different source for each subject, and no address is kept", async () => {
    const a = await sourceOf(KEYS, "server:io.github.a/b", "203.0.113.0/24"),
      b = await sourceOf(KEYS, "server:io.github.a/c", "203.0.113.0/24");
    expect(a).not.toBe(b);
    expect(a).toMatch(/^[0-9a-f]{32}$/);
    expect(a).not.toContain("203");
  });
});

describe("recording a report (real SQL)", () => {
  const ok = async (
    d: ReturnType<typeof sqliteD1>,
    input: Record<string, unknown>,
    net = "203.0.113.0/24",
    at = later(60),
  ) => record(d1Store(d), KEYS, input, net, 13335, at);
  it("stores one row per ticket: a replayed ticket, also on a later day or at the same moment, counts once", async () => {
    const d = sqliteD1(),
      t = await issue(KEYS, "server:io.github.a/b", later(36_000)); // 10:00
    const [x, y] = await Promise.all([
      ok(d, { user_agreed: true, ticket: t, outcome: "worked" }, undefined, later(36_060)),
      ok(
        d,
        { user_agreed: true, ticket: t, outcome: "failed", stage: "auth", problem: "auth_error" },
        undefined,
        later(36_060),
      ),
    ]);
    expect([x.ok, y.ok].sort()).toEqual([false, true]);
    expect(
      await ok(d, { user_agreed: true, ticket: t, outcome: "worked" }, "198.51.100.0/24", later(90_000)),
    ).toMatchObject({ ok: false, status: 409 }); // the next UTC day
    expect(d.db.prepare("SELECT day, n FROM budget").all()).toEqual([{ day: "2026-12-18", n: 1 }]); // replays used no budget
    const rows = d.db.prepare("SELECT * FROM outcomes").all() as any[];
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ subject: "server:io.github.a/b", asn: 13335, evidence: "L1" });
    expect(JSON.stringify(rows)).not.toContain("203.0.113");
  });
  it("takes the subject from the ticket only", async () => {
    const d = sqliteD1(),
      t = await issue(KEYS, "agent:example.com", T0);
    expect(
      await ok(d, {
        user_agreed: true,
        ticket: t,
        outcome: "worked",
        subject: "server:io.github.evil/x",
        server: "io.github.evil/x",
      } as any),
    ).toMatchObject({ ok: true, subject: "agent:example.com" });
  });
  it("validates every field", async () => {
    const d = sqliteD1(),
      t = await issue(KEYS, "server:io.github.a/b", T0);
    for (const bad of [
      { user_agreed: true, ticket: t },
      { user_agreed: true, ticket: t, outcome: "great" },
      { user_agreed: true, ticket: t, outcome: "failed", stage: "deploy" },
      { user_agreed: true, ticket: t, outcome: "failed", problem: "slow" },
      { user_agreed: true, ticket: t, outcome: "worked", problem: "timeout" },
      { outcome: "worked" },
      null,
    ])
      expect((await ok(d, bad as any)).ok).toBe(false);
    expect(d.db.prepare("SELECT count(*) AS n FROM outcomes").get()).toEqual({ n: 0 });
  });
  it("stops at the daily cap, and a refused report writes nothing", async () => {
    const d = sqliteD1();
    d.db.prepare("INSERT INTO budget(day, n) VALUES (?, ?)").run("2026-12-18", DAILY_CAP - 1);
    expect(
      (await ok(d, { user_agreed: true, ticket: await issue(KEYS, "server:io.github.a/b", T0), outcome: "worked" })).ok,
    ).toBe(true);
    for (let i = 0; i < 3; i++)
      expect(
        await ok(d, { user_agreed: true, ticket: await issue(KEYS, "server:io.github.a/b", T0), outcome: "worked" }),
      ).toMatchObject({ ok: false, status: 503 });
    expect(d.db.prepare("SELECT n FROM budget").get()).toEqual({ n: DAILY_CAP });
    expect(d.db.prepare("SELECT count(*) AS n FROM outcomes").get()).toEqual({ n: 1 });
  });
});

describe("the tool's enums are the daily summary's enums", () => {
  it("outcomes.py lists the same outcomes, stages and problems", () => {
    const py = readFileSync(new URL("../../mcp-score/outcomes.py", import.meta.url), "utf8");
    const list = (name: string) =>
      JSON.parse(
        new RegExp(`^${name} = (\\([^)]*\\))$`, "m")
          .exec(py)![1]
          .replace(/\(/, "[")
          .replace(/,?\s*\)$/, "]")
          .replace(/'/g, '"'),
      );
    expect(list("OUTCOMES")).toEqual([...OUTCOMES]);
    expect(list("STAGES")).toEqual([...STAGES]);
    expect(list("PROBLEMS")).toEqual([...PROBLEMS]);
  });
});

describe("reports never change a check_agent status", () => {
  it("assess() gives the same answer with any usage_30d", () => {
    const p: AgentProfile = {
      id: "example.com",
      url: "https://example.com/.well-known/agent-card.json",
      checked_at: new Date(T0).toISOString(),
      reliability: { reachable: true },
      identity: { domain_claim: "verified", card_signature: "verified" },
      continuity: { first_seen: "2026-01-01", changes_30d: 0 },
    };
    const base = assess(p, { action: "connect" }, T0);
    for (const u of [
      null,
      { sources: 999, worked: 999, partly: 0, failed: 0 },
      { sources: 999, worked: 0, partly: 0, failed: 999, problems: { unexpected_action: 999 } },
    ])
      for (const action of ["connect", "share_data", "pay"] as const)
        expect(assess({ ...p, usage_30d: u }, { action }, T0)).toEqual(assess(p, { action }, T0));
    expect(base.status).toBeDefined();
  });
});

// The remote endpoint, end to end: a check returns a ticket, the ticket buys one report.
const FIX = new URL("./fixtures/", import.meta.url);
const SMALL = JSON.parse(readFileSync(new URL("lookup_small.json", FIX), "utf8"));
vi.stubGlobal("fetch", async (url: string) => {
  const p = new URL(url).pathname.replace(/^\/mcp\//, "");
  const m = /^\/?(?:api|data)\/(find|words)\/([0-9a-f]{3})\.json$/.exec(p);
  if (m) return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
  const file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file)
    ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } })
    : new Response("", { status: 404 });
});
const { handle } = await import("../src/worker.js");
const H = "https://w.example";
const limiter = (ok: boolean | "throw") => ({
  limit: async () => {
    if (ok === "throw") throw new Error("down");
    return { success: ok };
  },
});

describe("remote endpoint", () => {
  const env = () => ({
    OUTCOMES: sqliteD1(),
    OUTCOME_SECRET: KEYS.current,
    OUTCOME_SOURCE_SECRET: KEYS.source,
    OUTCOME_LIMITER: limiter(true),
  });
  const post = (e: object, body: unknown, ip = "203.0.113.9") =>
    handle(
      new Request(`${H}/outcome`, {
        method: "POST",
        headers: { "content-type": "application/json", "cf-connecting-ip": ip },
        body: JSON.stringify(body),
      }),
      e as any,
    );
  const rpc = (e: object, body: unknown) =>
    handle(
      new Request(`${H}/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        body: JSON.stringify(body),
      }),
      e as any,
    );

  const report = async (e: object, args: object) =>
    (
      await (
        await rpc(e, {
          jsonrpc: "2.0",
          id: 1,
          method: "tools/call",
          params: { name: "report_outcome", arguments: args },
        })
      ).json()
    ).result;
  const freshTicket = () => issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);

  it("both published schemas accept the same report combinations as HTTP and MCP", async () => {
    const e = env(),
      validator = new AjvJsonSchemaValidator();
    const api = await (await handle(new Request(H + "/openapi.json"), e as any)).json();
    const list = await (await rpc(e, { jsonrpc: "2.0", id: 1, method: "tools/list" })).json();
    const http = validator.getValidator(api.paths["/outcome"].post.requestBody.content["application/json"].schema);
    const mcp = validator.getValidator(list.result.tools.find((t: any) => t.name === "report_outcome").inputSchema);
    const cases: [object, boolean][] = [
      [{}, false],
      [{ decision: "checking", stage: "auth" }, false],
      [{ decision: "checking", problem: "timeout" }, false],
      [{ decision: "checking", used_with: ["com.notion/mcp"] }, false],
      [{ decision: "checking", stage: null }, false],
      [{ outcome: "partly", problem: null }, false],
      [{ outcome: "worked", stage: "auth" }, false],
      [{ outcome: "worked", problem: "timeout" }, false],
      [{ decision: "abandoned" }, true],
      [{ decision: "switched", instead_of: "com.notion/mcp" }, true],
      [{ outcome: "worked", used_with: ["com.notion/mcp"] }, true],
      [{ outcome: "failed", stage: "auth", problem: "auth_error" }, true],
      [{ decision: "installed", outcome: "partly", stage: "call" }, true],
    ];
    for (const [fields, valid] of cases) {
      const args = { user_agreed: true, ticket: await freshTicket(), ...fields };
      const status = (await post(e, args)).status;
      const result = await report(e, { ...args, ticket: await freshTicket() });
      expect(status).toBe(valid ? 201 : 400);
      expect(valid ? result.structuredContent?.recorded : result.isError).toBe(true);
      expect.soft(http(args).valid, "OpenAPI " + JSON.stringify(fields)).toBe(valid);
      expect.soft(mcp(args).valid, "MCP " + JSON.stringify(fields)).toBe(valid);
    }
  });

  it.each([
    [409, /already been used/i, /票据已使用/],
    [503, /daily limit/i, /今日回报额度已用完/],
  ] as const)("explains decision report failures in both languages over HTTP and MCP (%i)", async (status, en, zh) => {
    const e = env(),
      decision = "abandoned",
      ticket = await freshTicket();
    expect((await post(e, { user_agreed: true, ticket, decision })).status).toBe(201);
    if (status === 503) e.OUTCOMES.db.prepare("UPDATE budget SET n = ?").run(DAILY_CAP);
    const args = { user_agreed: true, ticket: status === 409 ? ticket : await freshTicket(), decision };
    const response = await post(e, args);
    expect(response.status).toBe(status);
    const error = (await response.json()).error;
    expect.soft(error).toMatch(en);
    expect.soft(error).toMatch(zh);
    for (const lang of ["zh", "en"]) {
      const result = await report(e, { ...args, lang });
      expect(result.isError).toBe(true);
      expect.soft(result.content[0].text).toMatch(zh);
      expect.soft(result.content[0].text).toMatch(en);
    }
  });

  it("keeps ticket, field and network errors bilingual on both transports", async () => {
    const e = env(),
      ticket = await freshTicket();
    const cases: [object, object, number, RegExp][] = [
      [e, { user_agreed: true, ticket: "invalid", decision: "checking" }, 400, /Invalid ticket.*票据无效/],
      [e, { user_agreed: true, ticket, outcome: "failed", stage: "unknown" }, 400, /valid stage.*有效的 stage/],
      [e, { user_agreed: true, ticket, outcome: "failed", problem: "unknown" }, 400, /valid problem.*有效的 problem/],
      [
        { ...e, OUTCOME_LIMITER: limiter(false) },
        { user_agreed: true, ticket, decision: "checking" },
        429,
        /minute.*一分钟/,
      ],
      [
        { ...e, OUTCOME_LIMITER: limiter("throw") },
        { user_agreed: true, ticket, decision: "checking" },
        503,
        /unavailable.*暂时无法回报/,
      ],
    ];
    for (const [config, args, status, message] of cases) {
      const response = await post(config, args);
      expect(response.status).toBe(status);
      expect((await response.json()).error).toMatch(message);
      const result = await report(config, { ...args, lang: "zh" });
      expect(result.isError).toBe(true);
      expect(result.content[0].text).toMatch(message);
    }
    const args = { user_agreed: true, ticket, decision: "checking" };
    const limited = await post({ ...e, BURST_LIMITER: limiter(false) }, args);
    expect(limited.status).toBe(429);
    expect((await limited.json()).error).toMatch(/10 seconds.*10 秒/);
    const invalidLang = await report(e, { ...args, lang: "other" });
    expect(invalidLang.isError).toBe(true);
    expect(invalidLang.content[0].text).toMatch(/en or zh.*en 或 zh/);
  });

  it("only accepts exact indexed names, without using up a ticket on a refusal", async () => {
    const e = env(),
      ticket = await issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);
    const other = "com.notion/mcp",
      companions = ["com.demo/Foo", "io.github.alice/pg", "ai.condux/mcp"];
    for (const fields of [
      ...[
        "https://com.notion/mcp",
        "note",
        null,
        1,
        [other],
        "",
        "com.demo/foo",
        "com.unknown/tool",
        "Com.notion/mcp",
        " " + other,
      ].map((instead_of) => ({ instead_of })),
      ...[
        null,
        other,
        [],
        [1],
        [other, null],
        ["other/tool"],
        ["free text"],
        [other, "https://example.org"],
        [...companions, other],
      ].map((used_with) => ({ used_with })),
    ]) {
      const r = await post(e, { user_agreed: true, ticket, outcome: "worked", ...fields });
      expect(r.status).toBe(400);
      expect((await r.json()).error).toMatch(/Registry.*名称/);
    }
    expect(e.OUTCOMES.db.prepare("SELECT * FROM budget").all()).toEqual([]);
    const data = { user_agreed: true, ticket, outcome: "worked", instead_of: other, used_with: companions };
    const r = await post(e, data);
    expect(r.status).toBe(201);
    expect(await r.text()).not.toMatch(/experience|instead_of|used_with|reproduced|com.notion/);
    expect((await post(e, { ...data, instead_of: companions[0] }, "198.51.100.9")).status).toBe(409);
    expect(e.OUTCOMES.db.prepare("SELECT instead_of, used_with FROM outcomes").all()).toEqual([
      { instead_of: other, used_with: JSON.stringify(companions) },
    ]);
    expect(e.OUTCOMES.db.prepare("SELECT n FROM budget").get()).toEqual({ n: 1 });
    e.OUTCOMES.db.exec(`UPDATE budget SET n = ${DAILY_CAP}`);
    expect(
      (await post(e, { ...data, ticket: await issue(KEYS, "agent:example.org", Date.now() - 60_000) })).status,
    ).toBe(503);
    expect(e.OUTCOMES.db.prepare("SELECT count(*) AS n FROM outcomes").get()).toEqual({ n: 1 });
  });
  it("keeps plain reports independent of lookup availability and refuses unchecked experience", async () => {
    const d = sqliteD1(),
      facts = vi.fn(async () => {
        throw new Error("offline");
      });
    const send = (extra: object) =>
      record(
        d1Store(d),
        KEYS,
        { user_agreed: true, ticket, outcome: "worked", ...extra },
        "192.0.2.0/24",
        null,
        later(60),
        { client: "mcp", scores: { facts } },
      );
    const ticket = await issue(KEYS, "agent:example.org", T0);
    expect(await send({ instead_of: "com.example/tool" })).toMatchObject({
      ok: false,
      status: 503,
      error: expect.stringContaining("稍后"),
    });
    expect(await send({})).toMatchObject({ ok: true });
    expect(facts).toHaveBeenCalledTimes(1);
    expect(d.db.prepare("SELECT decision, instead_of, used_with, experience_source FROM outcomes").get()).toEqual({
      decision: null,
      instead_of: null,
      used_with: null,
      experience_source: expect.stringMatching(/^[a-f0-9]{32}$/),
    });
  });
  it("accepts a switch with an indexed replacement name and no usage claim", async () => {
    const e = env(),
      ticket = await issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);
    expect((await post(e, { user_agreed: true, ticket, decision: "switched", instead_of: "notes" })).status).toBe(400);
    const response = await post(e, { user_agreed: true, ticket, decision: "switched", instead_of: "com.notion/mcp" });
    expect(response.status).toBe(201);
    expect((await response.json()).receipt).toEqual({ en: "Decision recorded. Thank you.", zh: "已记录决定，谢谢。" });
    expect(e.OUTCOMES.db.prepare("SELECT subject, decision, instead_of FROM decisions").all()).toEqual([
      { subject: "server:com.demo/foo", decision: "switched", instead_of: "com.notion/mcp" },
    ]);
    expect(e.OUTCOMES.db.prepare("SELECT * FROM outcomes").all()).toEqual([]);
  });
  it("takes only fixed decisions and shares the ticket and budget with usage reports", async () => {
    const e = env(),
      db = e.OUTCOMES.db;
    const fresh = () => issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);
    const ticket = await fresh();
    for (const decision of ["notes", "installed ", "Installed", "", 0, null, ["checking"], {}]) {
      const r = await post(e, { user_agreed: true, ticket, decision, outcome: "worked" });
      expect(r.status).toBe(400);
      expect((await r.json()).error).toMatch(/decision.*决定/);
    }
    for (const extra of [
      { stage: "auth" },
      { problem: "timeout" },
      { used_with: ["com.notion/mcp"] },
      { outcome: null },
    ])
      expect((await post(e, { user_agreed: true, ticket, decision: "checking", ...extra })).status).toBe(400);
    expect((await post(e, { user_agreed: true, ticket, decision: "abandoned", note: "private" })).status).toBe(201);
    expect((await post(e, { user_agreed: true, ticket, outcome: "worked" })).status).toBe(409);
    expect(db.prepare("SELECT * FROM outcomes").all()).toEqual([]);
    expect(JSON.stringify(db.prepare("SELECT * FROM decisions").all())).not.toContain("private");
    const used = await fresh();
    expect((await post(e, { user_agreed: true, ticket: used, outcome: "worked", decision: "installed" })).status).toBe(
      201,
    );
    expect((await post(e, { user_agreed: true, ticket: used, decision: "checking" })).status).toBe(409);
    expect(db.prepare("SELECT decision FROM outcomes").get()).toEqual({ decision: "installed" });
    expect(db.prepare("SELECT n FROM budget").get()).toEqual({ n: 2 });
    db.prepare("UPDATE budget SET n = ?").run(DAILY_CAP);
    expect((await post(e, { user_agreed: true, ticket: await fresh(), decision: "checking" })).status).toBe(503);
    expect(db.prepare("SELECT decision FROM decisions").all()).toEqual([{ decision: "abandoned" }]);
  });
  it("deduplicates decisions across MCP and HTTP, excluding self, bots and unknown networks", async () => {
    const e = env(),
      totals = () => decisions(e.OUTCOMES as any, addDays(utcDay(), 1));
    const fresh = () => issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);
    const call = async (ticket: string, decision: string, session = "sf1.agent:cursor", ip = "203.0.113.7") => {
      const headers = {
        "content-type": "application/json",
        accept: "application/json, text/event-stream",
        "mcp-session-id": session,
        "cf-connecting-ip": ip,
        "user-agent": "Cursor",
      };
      const body = JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "tools/call",
        params: { name: "report_outcome", arguments: { user_agreed: true, ticket, decision } },
      });
      return (await (await handle(new Request(H + "/mcp", { method: "POST", headers, body }), e as any)).json()).result;
    };
    for (const id of ["sf1.self", "sf1.bot"])
      expect((await call(await fresh(), "checking", id)).structuredContent.recorded).toBe(true);
    expect((await post(e, { user_agreed: true, ticket: await fresh(), decision: "installed" }, "")).status).toBe(201);
    expect((await totals())?.sources).toBe(0);
    const t = await fresh();
    expect((await call(t, "notes")).isError).toBe(true);
    expect((await call(t, "abandoned")).structuredContent.recorded).toBe(true);
    expect((await post(e, { user_agreed: true, ticket: await fresh(), decision: "abandoned" })).status).toBe(201);
    expect(
      (
        await post(e, {
          user_agreed: true,
          ticket: await fresh(),
          decision: "switched",
          outcome: "worked",
          instead_of: "com.notion/mcp",
        })
      ).status,
    ).toBe(201);
    expect(
      (await post(e, { user_agreed: true, ticket: await fresh(), decision: "checking" }, "192.0.2.9")).status,
    ).toBe(201);
    expect(
      (await post(e, { user_agreed: true, ticket: await fresh(), outcome: "worked" }, "198.51.100.1")).status,
    ).toBe(201);
    expect(await totals()).toEqual({
      installed: 0,
      switched: 1,
      abandoned: 1,
      checking: 1,
      sources: 2,
      abandoned_or_switched: 1,
    });
  });
  it("describes the optional fields and sends the same checked experience over MCP for an agent ticket", async () => {
    const e = env(),
      ticket = await issue(KEYS, "agent:example.org", Date.now() - 60_000);
    const list = await (await rpc(e, { jsonrpc: "2.0", id: 1, method: "tools/list" })).json();
    const tool = list.result.tools.find((t: any) => t.name === "report_outcome");
    expect(tool.description).toMatch(/Optional.*少走弯路/);
    const api = await (await handle(new Request(H + "/openapi.json"), e as any)).json();
    const http = api.paths["/outcome"].post.requestBody.content["application/json"].schema;
    expect(tool.description).toMatch(/whether or not you install.*无论装不装/);
    expect(http.anyOf).toEqual([{ required: ["decision"] }, { required: ["outcome"] }]);
    for (const schema of [tool.inputSchema, http]) {
      expect(schema.required).toEqual(["ticket", "user_agreed"]);
      expect(schema.properties.decision.enum).toEqual(["installed", "abandoned", "switched", "checking"]);
      expect(schema.properties.instead_of.description).toMatch(/Optional.*可选/);
      expect(schema.properties.used_with).toMatchObject({ maxItems: 3, type: "array" });
    }
    const call = async (fields: object) =>
      (
        await (
          await rpc(e, {
            jsonrpc: "2.0",
            id: 2,
            method: "tools/call",
            params: { name: "report_outcome", arguments: { user_agreed: true, ticket, outcome: "partly", ...fields } },
          })
        ).json()
      ).result;
    for (const bad of [
      { instead_of: "com.unknown/foo" },
      { instead_of: null },
      { used_with: [1] },
      { used_with: ["a", "b", "c", "d"] },
    ]) {
      const r = await call(bad);
      expect(r.isError).toBe(true);
      expect(r.content[0].text).toMatch(/Registry.*名称/);
    }
    const fields = { instead_of: "com.notion/mcp", used_with: ["com.demo/Foo"], decision: "switched" };
    expect((await call(fields)).structuredContent.recorded).toBe(true);
    expect(e.OUTCOMES.db.prepare("SELECT decision FROM outcomes").get()).toEqual({ decision: "switched" });
    expect(e.OUTCOMES.db.prepare("SELECT subject, instead_of, used_with FROM outcomes").get()).toEqual({
      subject: "agent:example.org",
      instead_of: fields.instead_of,
      used_with: JSON.stringify(fields.used_with),
    });
  });
  it.each(["sf1.self", "sf1.bot"])(
    "excludes %s from HTTP experience totals even with a curl user agent",
    async (session) => {
      const e = env();
      const report = async (ip: string, id?: string) => {
        const ticket = await issue(KEYS, "server:com.demo/foo", Date.now() - 60_000);
        const headers = new Headers({
          "content-type": "application/json",
          "cf-connecting-ip": ip,
          "user-agent": "curl",
        });
        if (id) headers.set("mcp-session-id", id);
        const body = JSON.stringify({
          user_agreed: true,
          ticket,
          outcome: "worked",
          decision: "switched",
          instead_of: "com.notion/mcp",
        });
        const res = await handle(new Request(H + "/outcome", { method: "POST", headers, body }), e as any);
        expect(res.status).toBe(201);
      };
      const totals = () => experience(e.OUTCOMES as any, addDays(utcDay(), 1));
      await report("192.0.2.1", session);
      expect((await decisions(e.OUTCOMES as any, addDays(utcDay(), 1)))?.sources).toBe(0);
      expect(await totals()).toEqual({ sources: 0, reports: 0, with_experience: 0, reproduced: 0, reached: false });
      await report("203.0.113.9");
      expect(await totals()).toEqual({ sources: 1, reports: 1, with_experience: 1, reproduced: 0, reached: false });
    },
  );
  it("counts only external report networks, once across subjects and clients, and a successful direction once", async () => {
    const e = env(),
      old = "com.notion/mcp",
      current = "com.demo/foo",
      other = "com.demo/Foo";
    const send = async (
      ip: string,
      ua: string,
      target = current,
      instead_of = old,
      outcome = "worked",
      session?: string,
    ) => {
      const args = {
        user_agreed: true,
        ticket: await issue(KEYS, "server:" + target, Date.now() - 60_000),
        outcome,
        instead_of,
      };
      const headers = { "cf-connecting-ip": ip, "user-agent": ua, "content-type": "application/json" };
      if (session) {
        const res = await handle(
          new Request(H + "/mcp", {
            method: "POST",
            headers: { ...headers, "mcp-session-id": session, accept: "application/json, text/event-stream" },
            body: JSON.stringify({
              jsonrpc: "2.0",
              method: "tools/call",
              id: 1,
              params: { name: "report_outcome", arguments: args },
            }),
          }),
          e as any,
        );
        expect((await res.json()).result.structuredContent.recorded).toBe(true);
      } else {
        const res = await handle(
          new Request(H + "/outcome", { method: "POST", headers, body: JSON.stringify(args) }),
          e as any,
        );
        expect(res.status).toBe(201);
      }
      return args;
    };
    const totals = () => experience(e.OUTCOMES as any, addDays(utcDay(), 1));
    for (const ua of ["synthfide-deploy-check", "crawler", "Mozilla/5.0"]) await send("192.0.2.1", ua);
    await send("192.0.2.1", "Cursor", current, old, "worked", "sf1.self");
    await send("", "curl");
    expect(await totals()).toEqual({ sources: 0, reports: 0, with_experience: 0, reproduced: 0, reached: false });
    const first = await send("203.0.113.9", "curl");
    expect((await post(e, first, "198.51.100.8")).status).toBe(409);
    await send("203.0.113.7", "Cursor", current, old, "worked", "sf1.agent:cursor");
    await send("203.0.113.2", "curl", other);
    expect(await totals()).toMatchObject({ sources: 1, reports: 3, with_experience: 3, reproduced: 0 });
    await send("198.51.100.9", "curl", current, old, "failed");
    await send("198.51.100.9", "curl", current, old, "partly");
    await send("198.51.100.9", "curl", old, current);
    expect(await totals()).toMatchObject({ sources: 2, reports: 6, reproduced: 0 });
    await send("198.51.100.9", "curl");
    await send("2001:db8:1::1", "curl");
    expect(await totals()).toMatchObject({ sources: 3, reports: 8, with_experience: 8, reproduced: 1 });
    await send("2001:db8:1:2::1", "curl", other);
    expect(await totals()).toMatchObject({ sources: 3, reports: 9, reproduced: 2 });
    expect(JSON.stringify(e.OUTCOMES.db.prepare("SELECT * FROM outcomes").all())).not.toMatch(
      /curl|Cursor|synthfide|203\.0\.113|2001:db8/,
    );
  });
  it("GET /check returns a ticket for an exact server; the report is stored once", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(T0);
    try {
      const e = env();
      const c = await (
        await handle(new Request(`${H}/check?target=https://github.com/github/github-mcp-server`), e as any)
      ).json();
      expect(c).toMatchObject({ status: "scored", report: { tool: "report_outcome", expires_in: TICKET_TTL } });
      expect(c.report.how).toContain("decision alone");
      expect(c.usage_30d).toBeNull();
      vi.setSystemTime(later(5));
      expect((await post(e, { user_agreed: true, ticket: c.report.ticket, outcome: "worked" })).status).toBe(400); // too early
      vi.setSystemTime(later(120));
      const r = await post(e, {
        user_agreed: true,
        ticket: c.report.ticket,
        outcome: "failed",
        stage: "auth",
        problem: "auth_error",
      });
      expect(r.status).toBe(201);
      expect((await r.json()).receipt.zh).toContain("永远不会改变分数");
      expect(
        (await post(e, { user_agreed: true, ticket: c.report.ticket, outcome: "worked" }, "198.51.100.1")).status,
      ).toBe(409);
      expect(e.OUTCOMES.db.prepare("SELECT subject, outcome FROM outcomes").all()).toEqual([
        { subject: "server:io.github.github/github-mcp-server", outcome: "failed" },
      ]);
    } finally {
      vi.useRealTimers();
    }
  });
  it("no ticket for a query that names no single server", async () => {
    const c = await (await handle(new Request(`${H}/check?target=zzzz-nothing-matches-this`), env() as any)).json();
    expect(c.report).toBeUndefined();
  });
  it("without the store, the key or a working limiter, no report is taken and lookups still work", async () => {
    const t = await issue(KEYS, "server:io.github.a/b", Date.now() - 60_000);
    for (const e of [
      {},
      { ...env(), OUTCOMES: undefined },
      { ...env(), OUTCOME_SECRET: "short" },
      { ...env(), OUTCOME_SOURCE_SECRET: undefined },
      { ...env(), OUTCOME_LIMITER: undefined },
      { ...env(), OUTCOME_LIMITER: limiter("throw") },
    ]) {
      expect((await post(e, { user_agreed: true, ticket: t, outcome: "worked" })).status).toBe(503);
      expect((await handle(new Request(`${H}/check?target=io.github.github/github-mcp-server`), e as any)).status).toBe(
        200,
      );
    }
    expect(
      (await post({ ...env(), OUTCOME_LIMITER: limiter(false) }, { user_agreed: true, ticket: t, outcome: "worked" }))
        .status,
    ).toBe(429);
  });
  it("check_mcp over MCP carries the ticket in text and data, and report_outcome takes it with the caller's network operator", async () => {
    const e = env();
    const rpc = (e: object, body: unknown) =>
      handle(
        Object.assign(
          new Request(`${H}/mcp`, {
            method: "POST",
            headers: {
              "content-type": "application/json",
              accept: "application/json, text/event-stream",
              "cf-connecting-ip": "203.0.113.9",
            },
            body: JSON.stringify(body),
          }),
          { cf: { asn: 64501 } },
        ),
        e as any,
      );
    const list = await (await rpc(e, { jsonrpc: "2.0", id: 1, method: "tools/list" })).json();
    expect(list.result.tools.map((t: any) => t.name)).toContain("report_outcome");
    const r = await (
      await rpc(e, {
        jsonrpc: "2.0",
        id: 2,
        method: "tools/call",
        params: { name: "check_mcp", arguments: { target: "io.github.github/github-mcp-server", lang: "zh" } },
      })
    ).json();
    const ticket = r.result.structuredContent.report.ticket;
    expect(r.result.content[0].text).toContain(ticket);
    expect(r.result.content[0].text).toContain("report_outcome");
    expect(r.result.structuredContent.report.how).toContain("只报决定");
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(Date.now() + 60_000);
    try {
      const s = await (
        await rpc(e, {
          jsonrpc: "2.0",
          id: 3,
          method: "tools/call",
          params: { name: "report_outcome", arguments: { user_agreed: true, ticket, outcome: "worked" } },
        })
      ).json();
      expect(s.result.structuredContent).toMatchObject({ recorded: true });
      const again = await (
        await rpc(e, {
          jsonrpc: "2.0",
          id: 4,
          method: "tools/call",
          params: { name: "report_outcome", arguments: { user_agreed: true, ticket, outcome: "worked" } },
        })
      ).json();
      expect(again.result.isError).toBe(true);
      expect(e.OUTCOMES.db.prepare("SELECT asn FROM outcomes").all()).toEqual([{ asn: 64501 }]); // read from the request as it arrived
    } finally {
      vi.useRealTimers();
    }
  });
  it("without a store there is neither a ticket nor a report_outcome tool", async () => {
    const list = await (await rpc({}, { jsonrpc: "2.0", id: 1, method: "tools/list" })).json();
    expect(list.result.tools.map((t: any) => t.name)).not.toContain("report_outcome");
    const r = await (
      await rpc(
        {},
        {
          jsonrpc: "2.0",
          id: 2,
          method: "tools/call",
          params: { name: "check_mcp", arguments: { target: "io.github.github/github-mcp-server" } },
        },
      )
    ).json();
    expect(r.result.structuredContent.report).toBeUndefined();
  });
});
