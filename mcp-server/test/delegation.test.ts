// Delegation statements: input rules, strict parsing, safe reads, observation history and the HTTP/MCP entry points.
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { describe, expect, it } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import { agentOf, check, DAILY_NEW, diff, expiresOf, FRESH_S, MAX_BYTES, observe, parse, principalOf, read, rescan, type Answer, type Deps } from "../src/delegation.js";
import { handle } from "../src/worker.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
export function sqlite(): DB & { raw: DatabaseSync } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => { changes: number } } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T,>() => (raw.prepare(sql).get(...(args as never[])) as T) ?? null,
    all: async <T,>() => ({ results: raw.prepare(sql).all(...(args as never[])) as T[] }),
    run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...(args as never[])).changes) } }),
    exec: () => ({ changes: Number(raw.prepare(sql).run(...(args as never[])).changes) }),
  });
  return {
    raw, prepare: (sql) => stmt(sql),
    batch: async (s: Stmt[]) => { raw.exec("BEGIN"); try { const out = s.map((x) => (x as any).exec()); raw.exec("COMMIT"); return out; } catch (e) { raw.exec("ROLLBACK"); throw e; } },
  };
}

const AGENT = "https://agents.vendor.com/.well-known/agent-card.json";
const OTHER = "https://other.vendor.com/.well-known/agent-card.json";
const T0 = Date.parse("2026-12-01T08:00:00Z"), DAY = 86_400_000;
const file = (delegates: unknown, extra: object = {}) => JSON.stringify({ agents: [], ...extra, delegates });

/** A world where acme.com serves `body` (a string, a status number or a Response), and every URL read is logged. */
function world() {
  const w = { body: file([{ agent: AGENT, declared_actions: ["quote", "purchase"] }]) as string | number | (() => Response), t: T0, urls: [] as string[], db: sqlite() };
  const d: Deps = {
    db: w.db, now: () => w.t,
    fetch: async (u) => {
      w.urls.push(u);
      const b = w.body;
      return typeof b === "function" ? b() : typeof b === "number" ? new Response("x", { status: b }) : new Response(b, { status: 200 });
    },
  };
  return { w, d, ask: (action?: string, agent = AGENT) => check(d, "acme.com", agent, action) as Promise<Answer> };
}

describe("input", () => {
  it("takes only a bare public DNS name as the principal", () => {
    expect(principalOf("Acme.COM.")).toBe("acme.com");
    expect(principalOf("bücher.de")).toBe("xn--bcher-kva.de");
    for (const bad of ["https://acme.com", "acme.com:443", "acme.com/x", "user@acme.com", "127.0.0.1", "[::1]", "localhost", "intranet", "db.internal", "x.local", "a.test", "acme.com?x", "acme .com", "", "x".repeat(300) + ".com"])
      expect(principalOf(bad), bad).toBeNull();
  });
  it("takes only an https Agent Card URL without user, query or fragment", () => {
    expect(agentOf("https://Agents.Vendor.com:443/.well-known/agent-card.json")).toBe(AGENT);
    for (const bad of ["http://a.com/x", "https://a.com/x?token=1", "https://a.com/x#y", "https://u:p@a.com/x", "https://a.com:8443/x", "https://127.0.0.1/x", "https://localhost/x", "x"])
      expect(agentOf(bad), bad).toBeNull();
  });
  it("reads expiry as an instant: a date ends with its UTC day", () => {
    expect(expiresOf("2027-06-30")).toBe("2027-07-01T00:00:00.000Z");
    expect(expiresOf("2027-06-30T12:00:00+08:00")).toBe("2027-06-30T04:00:00.000Z");
    expect(expiresOf(null)).toBeNull();
    for (const bad of ["2027-02-30", "2027-06-30T12:00:00", "tomorrow", 5]) expect(expiresOf(bad), String(bad)).toBeUndefined();
  });
});

describe("the file", () => {
  it("is strict: one bad entry, a repeated key or a repeated agent makes the whole file invalid", () => {
    expect(parse(file([{ agent: AGENT, declared_actions: ["purchase", "quote", "quote"] }]))).toEqual({ kind: "list", entries: { [AGENT]: { declared_actions: ["purchase", "quote"], expires_at: null } } });
    expect(parse(JSON.stringify({ agents: [] })).kind).toBe("none");
    expect(parse(file([])).kind).toBe("list");
    expect(parse('{"delegates": [], "delegates": [{"agent": "x"}]}').kind).toBe("invalid");
    expect(parse(`{"delegates": [{"agent": "${AGENT}", "declared_actions": [], "agent": "${OTHER}"}]}`).kind).toBe("invalid");
    expect(parse(file([{ agent: AGENT, declared_actions: [] }, { agent: AGENT.replace("agents.vendor", "AGENTS.vendor"), declared_actions: [] }])).kind).toBe("invalid");
    expect(parse(file([{ agent: AGENT, declared_actions: ["Purchase!"] }])).kind).toBe("invalid");
    expect(parse(file([{ agent: AGENT }])).kind).toBe("invalid");
    expect(parse(file(Array.from({ length: 51 }, (_, i) => ({ agent: `https://a${i}.com/c`, declared_actions: [] })))).kind).toBe("invalid");
    expect(parse('{"k": "\\"delegates\\"", "delegates": []}').kind).toBe("list"); // a key inside a string is not a key
  });
  it("is read once from the domain itself: no redirect, size and status limits", async () => {
    const got = (r: Response) => read(async () => r, "acme.com");
    expect((await got(new Response(null, { status: 301, headers: { location: "https://evil.example/x" } }))).kind).toBe("error");
    expect(await got(new Response("x", { status: 404 }))).toEqual({ kind: "missing", status: 404 });
    expect((await got(new Response("x", { status: 503 }))).kind).toBe("error");
    expect((await got(new Response(" ".repeat(MAX_BYTES + 1) + "{}"))).kind).toBe("error");
    expect((await got(new Response(new Uint8Array([0xff, 0xfe])))).kind).toBe("error");
    let init: RequestInit | undefined, url = "";
    await read(async (u, i) => { url = u; init = i; return new Response("{}"); }, "acme.com");
    expect(url).toBe("https://acme.com/.well-known/synthfide.json");
    expect(init?.redirect).toBe("manual");
    expect(Object.keys(init?.headers as object).sort()).toEqual(["accept", "user-agent"]);
  });
  it("gives up on a slow answer", async () => {
    const slow = new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode("{")); } }); // never ends
    const r = await read(async () => new Response(slow), "acme.com"); // the body ignores the abort: the limit still holds
    expect(r.kind).toBe("error");
  }, 10_000);
});

describe("observations", () => {
  it("first observation: declared, first_observed, history unknown; the agent URL is never read", async () => {
    const { w, ask } = world();
    const a = await ask("purchase");
    expect(a).toMatchObject({ status: "declared", reason: "action_listed", declared_actions: ["purchase", "quote"], expires_at: null, first_observed_at: "2026-12-01T08:00:00.000Z",
      monitoring_status: "first_observation", request_identity_verified: false, authorization_verified: false, binding: "url_only", relationship: "unilateral_statement" });
    expect(a.change).toMatchObject({ type: "first_observed", changed_within_7d: null, detected_within_7d: true });
    expect(w.urls).toEqual(["https://acme.com/.well-known/synthfide.json"]);
    expect((await ask("refund")).status).toBe("not_declared");
    expect((await ask(undefined, OTHER)).reason).toBe("agent_not_listed");
  });

  it("serves a fresh list without reading again, and reports its age", async () => {
    const { w, ask } = world();
    await ask();
    w.t += (FRESH_S - 1) * 1000;
    const a = await ask();
    expect(w.urls).toHaveLength(1);
    expect(a.cache_age_seconds).toBe(FRESH_S - 1);
    w.t += 2000;
    await ask();
    expect(w.urls).toHaveLength(2);
  });

  it("a change seen 3 days after the last observation is recent; one seen after a 30-day gap is only detected", async () => {
    const { w, ask } = world();
    await ask();
    w.t += 3 * DAY; w.body = file([{ agent: AGENT, declared_actions: ["quote"] }]);
    let a = await ask("purchase");
    expect(a).toMatchObject({ status: "not_declared", reason: "action_not_listed", change: { type: "modified", changed_within_7d: true, affected_requested_action: true } });
    expect(a.first_observed_at).toBe("2026-12-01T08:00:00.000Z");
    expect(a.current_version_first_observed_at).toBe(a.change!.detected_at);
    w.t += 30 * DAY; w.body = file([{ agent: AGENT, declared_actions: ["quote", "purchase"] }]);
    a = await ask("quote");
    expect(a.change).toMatchObject({ type: "modified", detected_within_7d: true, changed_within_7d: null, affected_requested_action: false });
  });

  it("removal comes only from a valid list; a lost or broken file keeps the last list and records nothing", async () => {
    const { w, d, ask } = world();
    await ask();
    const events = () => w.db.raw.prepare("SELECT type FROM delegation_events ORDER BY id").all().map((r: any) => r.type);
    for (const [body, status, reason] of [[404, "not_declared", "no_file"], [JSON.stringify({ agents: [] }), "not_declared", "no_delegation_list"], [503, "unknown", "fetch_failed"], ["{bad", "unknown", "invalid_file"]] as const) {
      w.t += 2 * FRESH_S * 1000 + 8 * 3_600_000; // past the fresh window and any retry wait
      w.body = body;
      expect(await ask(), String(body)).toMatchObject({ status, reason });
      expect(events()).toEqual(["first_observed"]);
    }
    const row = w.db.raw.prepare("SELECT entries, list_seen_at FROM principals").get() as any;
    expect(JSON.parse(row.entries)[AGENT]).toBeTruthy();
    expect(row.list_seen_at).toBe("2026-12-01T08:00:00.000Z"); // failures never refresh the last list observation
    w.t += DAY; w.body = file([]);
    expect(await ask()).toMatchObject({ status: "not_declared", reason: "agent_not_listed", change: { type: "removed" } });
    w.t += DAY; w.body = file([{ agent: AGENT, declared_actions: ["quote"] }]);
    expect((await ask()).change?.type).toBe("restored");
    expect(events()).toEqual(["first_observed", "removed", "restored"]);
    void d;
  });

  it("a failed read is retried later, not on every query", async () => {
    const { w, ask } = world();
    w.body = 503;
    await ask();
    w.t += 1000;
    expect(await ask()).toMatchObject({ status: "unknown", reason: "retry_later" });
    expect(w.urls).toHaveLength(1);
  });

  it("an expired entry is not declared", async () => {
    const { w, ask } = world();
    w.body = file([{ agent: AGENT, declared_actions: ["quote"], expires_at: "2026-12-01T08:00:00Z" }]);
    expect(await ask()).toMatchObject({ status: "not_declared", reason: "expired", expires_at: "2026-12-01T08:00:00.000Z" });
  });

  it("stops reading new domains when the day's budget is spent", async () => {
    const { w, d } = world();
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES (?, 'new', ?)").run("2026-12-01", DAILY_NEW);
    expect(await check(d, "acme.com", AGENT)).toMatchObject({ status: "unknown", reason: "budget_exhausted" });
    expect(w.urls).toHaveLength(0);
  });

  it("an observation that lost a race writes no events over the newer one", async () => {
    const { w, d } = world();
    await observe(d, "acme.com");
    w.t += DAY; w.body = file([{ agent: AGENT, declared_actions: ["quote"] }]);
    const racing: Deps = { ...d, fetch: async (u, i) => { w.db.raw.prepare("UPDATE principals SET tok = 'newer'").run(); return d.fetch(u, i); } };
    await observe(racing, "acme.com");
    expect(w.db.raw.prepare("SELECT count(*) AS n FROM delegation_events").get()).toEqual({ n: 1 });
    expect(JSON.parse((w.db.raw.prepare("SELECT entries FROM principals").get() as any).entries)[AGENT].declared_actions).toEqual(["purchase", "quote"]);
  });

  it("the hourly run re-reads monitored domains not read for 20 hours", async () => {
    const { w, d, ask } = world();
    await ask();
    expect(await rescan(d)).toBe(0);
    w.t += 21 * 3_600_000;
    expect(await rescan(d)).toBe(1);
    expect(w.urls).toHaveLength(2);
    w.t += 3 * DAY;
    expect((await ask()).monitoring_status).toBe("daily");
  });

  it("diff names every kind of change", () => {
    const e = (a: string[]) => ({ declared_actions: a, expires_at: null });
    expect(diff("p", { a: e(["x"]), b: e(["y"]) }, { a: e(["x", "z"]), c: e([]), d: e([]) }, "t", "s", new Set(["d"])).map((x) => `${x.agent}:${x.type}`))
      .toEqual(["a:modified", "c:added", "d:restored", "b:removed"]);
  });
});

describe("entry points", () => {
  const H = "https://mcp.synthfide.com";
  const limiter = (ok: boolean) => ({ limit: async () => ({ success: ok }) });
  const env = () => ({ OUTCOMES: sqlite(), DELEGATION_LIMITER: limiter(true) });
  const get = (e: object, q: string) => handle(new Request(`${H}/delegation?${q}`, { headers: { "cf-connecting-ip": "203.0.113.9" } }), e as any);

  it("answers 503 without the store or limiter, 429 when limited, 400 on bad or repeated input, and never caches", async () => {
    const q = `principal=acme.com&agent=${encodeURIComponent(AGENT)}`;
    expect((await get({}, q)).status).toBe(503);
    expect((await get({ OUTCOMES: sqlite() }, q)).status).toBe(503);
    expect((await get({ ...env(), DELEGATION_LIMITER: limiter(false) }, q)).status).toBe(429);
    expect((await get(env(), `${q}&principal=evil.com`)).status).toBe(400);
    const bad = await get(env(), `principal=127.0.0.1&agent=${encodeURIComponent(AGENT)}`);
    expect(bad.status).toBe(400);
    expect(bad.headers.get("cache-control")).toBe("no-store");
  });

  it("lists check_delegation_statement on the remote endpoint only with the store", async () => {
    const list = async (e: object) => ((await (await handle(new Request(`${H}/mcp`, { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }) }), e as any)).json()) as any).result.tools.map((t: any) => t.name);
    expect(await list(env())).toContain("check_delegation_statement");
    expect(await list({})).not.toContain("check_delegation_statement");
  });
});
