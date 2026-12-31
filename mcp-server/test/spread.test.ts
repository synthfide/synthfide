// Submitting a card for the check queue (spread.ts): D1 is SQLite in memory with
// the same schema. Each test pins one rule of the published design.
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { describe, expect, it } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import type { AgentProfile } from "../src/agents.js";
import {
  cardAddress,
  KEEP_NOTES_S,
  purgeNudges,
  purgeSubmissions,
  queueDone,
  queueToScan,
  submitAgent,
  type SubmitDeps,
} from "../src/spread.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
function db(): DB & { raw: DatabaseSync } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => { changes: number } } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T>() => (raw.prepare(sql).get(...(args as any[])) as T) ?? null,
    all: async <T>() => ({ results: raw.prepare(sql).all(...(args as any[])) as T[] }),
    run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...(args as any[])).changes) } }),
    exec: () => ({ changes: Number(raw.prepare(sql).run(...(args as any[])).changes) }),
  });
  return {
    raw,
    prepare: (sql) => stmt(sql),
    batch: async (s: Stmt[]) => {
      raw.exec("BEGIN");
      try {
        const out = s.map((x) => (x as any).exec());
        raw.exec("COMMIT");
        return out;
      } catch (e) {
        raw.exec("ROLLBACK");
        throw e;
      }
    },
  };
}
const T0 = Date.parse("2026-12-18T00:00:00Z");
const prof = (o: Partial<AgentProfile> = {}): AgentProfile => ({
  id: "example.com/a",
  url: "https://example.com/a.json",
  page: "https://synthfide.com/agents/a/example.com/a/",
  identity: { domain_claim: "unverified" },
  ...o,
});

describe("submit_agent", () => {
  const sd = (d = db(), profiles: Record<string, AgentProfile> = {}): SubmitDeps & { db: ReturnType<typeof db> } => ({
    db: d,
    secret: "k".repeat(32),
    registrable: async (h) => h.split(".").slice(-2).join("."),
    profile: async (id) => profiles[id] ?? null,
  });

  it("accepts only card-like addresses", () => {
    for (const u of [
      "https://example.com/about",
      "https://example.com/a.json?x=1",
      "https://1.2.3.4/a.json",
      "http://example.com/a.json",
      "https://example.com:8443/a.json",
      "https://u@example.com/a.json",
      "https://example.com/token/a.json",
    ])
      expect(cardAddress(u), u).toBeNull();
    expect(cardAddress("https://Example.com:443/.well-known/agent-card.json")).toBe(
      "https://example.com/.well-known/agent-card.json",
    );
    expect(cardAddress("https://example.com/agents/a.json")).toBe("https://example.com/agents/a.json");
  });
  it("queues once per canonical address, and never a second card for an id", async () => {
    const d = sd();
    expect((await submitAgent(d, "https://example.com/a.json", "n1", T0)) as any).toMatchObject({
      status: "queued",
      agent_id: "example.com/a",
    });
    expect((await submitAgent(d, "https://example.com:443/a.json", "n2", T0)) as any).toMatchObject({
      status: "already_queued",
    });
    expect(d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_queue").get()).toEqual({ n: 1 });
    const other = await submitAgent(d, "https://EXAMPLE.com/a.json", "n3", T0);
    expect("error" in other).toBe(false);
  });
  it("does not touch a profile that already exists", async () => {
    const d = sd(db(), { "example.com/a": prof() });
    expect(await submitAgent(d, "https://example.com:443/a.json", "n1", T0)).toMatchObject({
      status: "already_listed",
    });
    expect(d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_queue").get()).toEqual({ n: 0 });
  });
  it("refuses a different card under an id already taken", async () => {
    const d = sd(db(), {
      "example.com": prof({ id: "example.com", url: "https://example.com/.well-known/agent-card.json" }),
    });
    expect(await submitAgent(d, "https://example.com/.well-known/agent.json", "n1", T0)).toMatchObject({
      error: "taken",
    });
  });
  it("limits one network to 20 new addresses a day", async () => {
    const d = sd();
    for (let i = 0; i < 20; i++)
      expect(await submitAgent(d, `https://s${i}.example${i}.org/a.json`, "n1", T0)).toMatchObject({
        status: "queued",
      });
    expect(await submitAgent(d, "https://late.example99.org/a.json", "n1", T0)).toMatchObject({ error: "too_many" });
    expect(await submitAgent(d, "https://late.example99.org/a.json", "n2", T0)).toMatchObject({ status: "queued" });
  });
  it("limits one site to 20 new addresses a day", async () => {
    const d = sd();
    for (let i = 0; i < 20; i++) await submitAgent(d, `https://h${i}.example.com/a.json`, `n${i}`, T0);
    expect(await submitAgent(d, "https://h99.example.com/a.json", "nx", T0)).toMatchObject({ error: "too_many" });
  });
  it("keeps a network's hash at most 30 days", async () => {
    const d = sd();
    await submitAgent(d, "https://a.one.org/a.json", "n1", Date.parse("2026-01-01T00:01:00Z"));
    await purgeSubmissions(d.db, Date.parse("2026-01-29T23:59:00Z"));
    expect((d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_submissions").get() as any).n).toBe(1);
    await purgeSubmissions(d.db, Date.parse("2026-01-30T00:07:00Z")); // 29 days and 6 minutes: inside 30 days
    expect((d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_submissions").get() as any).n).toBe(0);
  });
  it("asking for addresses others added never uses up a network's own limit", async () => {
    const d = sd();
    for (let i = 0; i < 20; i++) await submitAgent(d, `https://s${i}.example${i}.org/a.json`, "other", T0);
    for (let i = 0; i < 20; i++)
      expect(await submitAgent(d, `https://s${i}.example${i}.org/a.json`, "me", T0)).toMatchObject({
        status: "already_queued",
      });
    expect(await submitAgent(d, "https://mine.example77.org/a.json", "me", T0)).toMatchObject({ status: "queued" });
  });
  it("two networks adding the same address at once: only the one that queued it counts it", async () => {
    const d = sd();
    await Promise.all([
      submitAgent(d, "https://same.one.org/a.json", "p1", T0),
      submitAgent(d, "https://same.one.org/a.json", "p2", T0),
    ]);
    expect((d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_submissions WHERE first = 1").get() as any).n).toBe(1);
  });
  it("two submissions at once never pass a limit or share an id", async () => {
    const d = sd();
    for (let i = 0; i < 19; i++) await submitAgent(d, `https://h${i}.example.com/a.json`, `n${i}`, T0);
    const two = await Promise.all([
      submitAgent(d, "https://x1.example.com/a.json", "p1", T0),
      submitAgent(d, "https://x2.example.com/a.json", "p2", T0),
    ]);
    expect(two.filter((r) => "status" in r && r.status === "queued")).toHaveLength(1);
    expect((d.db.raw.prepare("SELECT COUNT(*) AS n FROM agent_queue").get() as any).n).toBe(20);
    const e = sd();
    const same = await Promise.all([
      submitAgent(e, "https://one.org/.well-known/agent-card.json", "p1", T0),
      submitAgent(e, "https://one.org/.well-known/agent.json", "p2", T0),
    ]);
    expect(same.filter((r) => "status" in r && r.status === "queued")).toHaveLength(1);
    expect(same.filter((r) => "error" in r && r.error === "taken")).toHaveLength(1);
  });
  it("a card that cannot be read again is tried after 1, 2 and 4 days, then leaves the queue", async () => {
    const d = sd(),
      u = "https://r.one.org/a.json",
      D = 86_400_000;
    await submitAgent(d, u, "n1", T0);
    let t = Date.parse("2026-12-18T06:00:00Z");
    for (const wait of [1, 2, 4]) {
      // read again on days 1, 3 and 7
      await queueDone(d.db, [{ url: u, status: "retry" }], t);
      expect(await queueToScan(d.db, t + wait * D - 60_000)).toEqual([]);
      t += wait * D;
      expect(await queueToScan(d.db, t)).toEqual([u]);
    }
    await queueDone(d.db, [{ url: u, status: "retry" }], t); // the fourth miss
    expect((d.db.raw.prepare("SELECT status FROM agent_queue").get() as any).status).toBe("failed");
    expect(await queueToScan(d.db, t + 30 * D)).toEqual([]);
  });
  it("a failed address can be queued again; without the site list nothing new is queued", async () => {
    const d = sd();
    await submitAgent(d, "https://a.one.org/a.json", "n1", T0);
    await queueDone(d.db, [{ url: "https://a.one.org/a.json", status: "failed" }]);
    expect(await submitAgent(d, "https://a.one.org/a.json", "n2", T0 + 86_400_000)).toMatchObject({ status: "queued" });
    expect(await queueToScan(d.db)).toEqual(["https://a.one.org/a.json"]);
    const e = { ...sd(), registrable: async () => null };
    expect(await submitAgent(e, "https://b.two.org/b.json", "n1", T0)).toMatchObject({ error: "unavailable" });
  });
  it("orders the queue by distinct networks, one network counted once", async () => {
    const d = sd();
    await submitAgent(d, "https://a.one.org/a.json", "n1", T0);
    await submitAgent(d, "https://a.one.org/a.json", "n1", T0 + 86_400_000);
    await submitAgent(d, "https://a.one.org/a.json", "n1", T0 + 2 * 86_400_000);
    await submitAgent(d, "https://b.two.org/b.json", "n1", T0);
    await submitAgent(d, "https://b.two.org/b.json", "n2", T0);
    expect(await queueToScan(d.db)).toEqual(["https://b.two.org/b.json", "https://a.one.org/a.json"]);
    await queueDone(d.db, [{ url: "https://b.two.org/b.json", status: "failed" }]);
    expect(await queueToScan(d.db)).toEqual(["https://a.one.org/a.json"]);
  });
  it("keeps no network, only a keyed hash", async () => {
    const d = sd();
    await submitAgent(d, "https://a.one.org/a.json", "203.0.113.0/24", T0);
    expect(JSON.stringify(d.db.raw.prepare("SELECT * FROM agent_submissions").all())).not.toContain("203.0.113");
  });
});

describe("notes for another agent are no longer given out", () => {
  it("what earlier claims left goes 180 days after the latest claim, not before", async () => {
    const d = db();
    d.raw.exec("INSERT INTO nudges VALUES ('old', 0, 1, 1000), ('new', 0, 2, 2000)");
    const keys = () =>
      d.raw
        .prepare("SELECT cooldown_key AS k FROM nudges ORDER BY k")
        .all()
        .map((r) => (r as { k: string }).k);
    await purgeNudges(d, 1000 + KEEP_NOTES_S - 1);
    expect(keys()).toEqual(["new", "old"]);
    await purgeNudges(d, 1000 + KEEP_NOTES_S);
    expect(keys()).toEqual(["new"]);
  });
});
