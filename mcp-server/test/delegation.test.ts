// Delegation statements: input rules, strict parsing, safe reads, budgets, observation history and the entry points.
import { describe, expect, it } from "vitest";
import {
  agentOf,
  check,
  DAILY_EVENTS,
  DAILY_NEW,
  diff,
  expiresOf,
  FRESH_S,
  MAX_BYTES,
  MONITOR_MAX,
  observe,
  parse,
  principalOf,
  read,
  rescan,
  SCHEDULED_BATCH,
  type Answer,
  type Deps,
} from "../src/delegation.js";
import { handle } from "../src/worker.js";

import { sqlite } from "./sqlite.js";

const AGENT = "https://agents.vendor.com/.well-known/agent-card.json";
const OTHER = "https://other.vendor.com/.well-known/agent-card.json";
const T0 = Date.parse("2026-12-01T08:00:00Z"),
  DAY = 86_400_000,
  PAST = (FRESH_S + 1) * 1000;
const file = (delegates: unknown, extra: object = {}) => JSON.stringify({ agents: [], ...extra, delegates });

/** A world where every domain serves `body` (a string, a status number or a function), and every URL read is logged. */
function world() {
  const w = {
    body: file([{ agent: AGENT, declared_actions: ["quote", "purchase"] }]) as
      string | number | ((u: string) => Response | Promise<Response>),
    t: T0,
    urls: [] as string[],
    db: sqlite(),
  };
  const d: Deps = {
    db: w.db,
    now: () => w.t,
    fetch: async (u) => {
      w.urls.push(u);
      const b = w.body;
      return typeof b === "function"
        ? b(u)
        : typeof b === "number"
          ? new Response("x", { status: b })
          : new Response(b, { status: 200 });
    },
  };
  const events = () =>
    w.db.raw
      .prepare("SELECT type FROM delegation_events ORDER BY id")
      .all()
      .map((r: any) => r.type);
  return {
    w,
    d,
    events,
    ask: (action?: string, agent = AGENT, p = "acme.com") => check(d, p, agent, action) as Promise<Answer>,
  };
}

describe("input", () => {
  it("takes only a bare public DNS name as the principal", () => {
    expect(principalOf("Acme.COM.")).toBe("acme.com");
    expect(principalOf("bücher.de")).toBe("xn--bcher-kva.de");
    for (const bad of [
      "https://acme.com",
      "acme.com:443",
      "acme.com/x",
      "user@acme.com",
      "127.0.0.1",
      "[::1]",
      "localhost",
      "intranet",
      "db.internal",
      "x.local",
      "a.test",
      "acme.com?x",
      "acme .com",
      "",
      "x".repeat(300) + ".com",
    ])
      expect(principalOf(bad), bad).toBeNull();
  });
  it("takes only an https Agent Card URL without user, query or fragment, not even an empty one", () => {
    expect(agentOf("https://Agents.Vendor.com:443/.well-known/agent-card.json")).toBe(AGENT);
    for (const bad of [
      "http://a.com/x",
      "https://a.com/x?token=1",
      "https://a.com/x#y",
      "https://a.com/card?",
      "https://a.com/card#",
      "https://u:p@a.com/x",
      "https://a.com:8443/x",
      "https://127.0.0.1/x",
      "https://localhost/x",
      "x",
    ])
      expect(agentOf(bad), bad).toBeNull();
  });
  it("reads expiry as an instant: a date ends with its UTC day; impossible dates and times are refused", () => {
    expect(expiresOf("2027-06-30")).toBe("2027-07-01T00:00:00.000Z");
    expect(expiresOf("2027-06-30T12:00:00+08:00")).toBe("2027-06-30T04:00:00.000Z");
    expect(expiresOf("2028-02-29T00:00:00Z")).toBe("2028-02-29T00:00:00.000Z");
    expect(expiresOf("0001-02-28")).toBe("0001-03-01T00:00:00.000Z"); // years 0-99 stay where they are
    expect(expiresOf("0099-12-31")).toBe("0100-01-01T00:00:00.000Z");
    expect(expiresOf(null)).toBeNull();
    for (const bad of [
      "2027-02-30",
      "2027-02-30T00:00:00Z",
      "2027-02-28T24:00:00Z",
      "2027-02-28T23:60:00Z",
      "2027-02-28T23:00:60Z",
      "2027-02-28T23:00:00+24:00",
      "2027-13-01",
      "2027-06-30T12:00:00",
      "tomorrow",
      5,
    ])
      expect(expiresOf(bad), String(bad)).toBeUndefined();
  });
});

describe("the file", () => {
  it("is strict: one bad entry, a repeated key or a repeated agent makes the whole file invalid", () => {
    expect(parse(file([{ agent: AGENT, declared_actions: ["purchase", "quote", "quote"] }]))).toEqual({
      kind: "list",
      entries: { [AGENT]: { declared_actions: ["purchase", "quote"], expires_at: null } },
    });
    expect(parse(JSON.stringify({ agents: [] })).kind).toBe("none");
    expect(parse(file([])).kind).toBe("list");
    expect(parse('{"delegates": [], "delegates": [{"agent": "x"}]}').kind).toBe("invalid");
    expect(parse(`{"delegates": [{"agent": "${AGENT}", "declared_actions": [], "agent": "${OTHER}"}]}`).kind).toBe(
      "invalid",
    );
    expect(
      parse(
        file([
          { agent: AGENT, declared_actions: [] },
          { agent: AGENT.replace("agents.vendor", "AGENTS.vendor"), declared_actions: [] },
        ]),
      ).kind,
    ).toBe("invalid");
    expect(parse(file([{ agent: AGENT, declared_actions: ["Purchase!"] }])).kind).toBe("invalid");
    expect(parse(file([{ agent: AGENT + "?", declared_actions: [] }])).kind).toBe("invalid");
    expect(parse(file([{ agent: AGENT, declared_actions: [], expires_at: "2027-02-30T00:00:00Z" }])).kind).toBe(
      "invalid",
    );
    expect(parse(file([{ agent: AGENT }])).kind).toBe("invalid");
    expect(
      parse(file(Array.from({ length: 51 }, (_, i) => ({ agent: `https://a${i}.com/c`, declared_actions: [] })))).kind,
    ).toBe("invalid");
    expect(parse('{"k": "\\"delegates\\"", "delegates": []}').kind).toBe("list"); // a key inside a string is not a key
  });
  it("is read once from the domain itself: no redirect, size and status limits", async () => {
    const got = (r: Response) => read(async () => r, "acme.com");
    expect((await got(new Response(null, { status: 301, headers: { location: "https://evil.example/x" } }))).kind).toBe(
      "error",
    );
    expect(await got(new Response("x", { status: 404 }))).toEqual({ kind: "missing", status: 404 });
    expect((await got(new Response("x", { status: 503 }))).kind).toBe("error");
    expect((await got(new Response(" ".repeat(MAX_BYTES + 1) + "{}"))).kind).toBe("error");
    expect((await got(new Response(new Uint8Array([0xff, 0xfe])))).kind).toBe("error");
    let init: RequestInit | undefined,
      url = "";
    await read(async (u, i) => {
      url = u;
      init = i;
      return new Response("{}");
    }, "acme.com");
    expect(url).toBe("https://acme.com/.well-known/synthfide.json");
    expect(init?.redirect).toBe("manual");
    expect(Object.keys(init?.headers as object).sort()).toEqual(["accept", "user-agent"]);
  });
  it("gives up on a slow answer", async () => {
    const slow = new ReadableStream({
      start(c) {
        c.enqueue(new TextEncoder().encode("{"));
      },
    }); // never ends
    expect((await read(async () => new Response(slow), "acme.com")).kind).toBe("error"); // the body ignores the abort: the limit still holds
  }, 10_000);
});

describe("observations", () => {
  it("first observation: declared, first_observed, history unknown; the agent URL is never read", async () => {
    const { w, ask } = world();
    const a = await ask("purchase");
    expect(a).toMatchObject({
      status: "declared",
      reason: "action_listed",
      declared_actions: ["purchase", "quote"],
      expires_at: null,
      first_observed_at: "2026-12-01T08:00:00.000Z",
      monitoring_status: "first_observation",
      request_identity_verified: false,
      authorization_verified: false,
      binding: "url_only",
      relationship: "unilateral_statement",
    });
    expect(a.explanation.zh).toContain("公开列出");
    expect(a.change).toMatchObject({ type: "first_observed", changed_within_7d: null, detected_within_7d: true });
    expect(w.urls).toEqual(["https://acme.com/.well-known/synthfide.json"]);
    expect((await ask("refund")).status).toBe("not_declared");
    expect((await ask(undefined, OTHER)).reason).toBe("agent_not_listed");
  });

  it("serves any fresh observation without reading again, a missing file included", async () => {
    const { w, ask } = world();
    await ask();
    w.t += (FRESH_S - 1) * 1000;
    expect((await ask()).cache_age_seconds).toBe(FRESH_S - 1);
    expect(w.urls).toHaveLength(1);
    w.t += 2000;
    await ask();
    expect(w.urls).toHaveLength(2);
    w.body = 404;
    w.t += PAST;
    for (let i = 0; i < 4; i++) expect((await ask()).reason).toBe("no_file");
    expect(w.urls).toHaveLength(3); // four 404 answers, one read
  });

  it("a change seen 3 days after the last observation is recent; one seen after a 30-day gap is only detected", async () => {
    const { w, ask } = world();
    await ask();
    w.t += 3 * DAY;
    w.body = file([{ agent: AGENT, declared_actions: ["quote"] }]);
    let a = await ask("purchase");
    expect(a).toMatchObject({
      status: "not_declared",
      reason: "action_not_listed",
      change: { type: "modified", changed_within_7d: true, affected_requested_action: true },
    });
    expect(a.first_observed_at).toBe("2026-12-01T08:00:00.000Z");
    expect(a.current_version_first_observed_at).toBe(a.change!.detected_at);
    w.t += 30 * DAY;
    w.body = file([{ agent: AGENT, declared_actions: ["quote", "purchase"] }]);
    a = await ask("quote");
    expect(a.change).toMatchObject({
      type: "modified",
      detected_within_7d: true,
      changed_within_7d: null,
      affected_requested_action: false,
    });
  });

  it("removal comes only from a valid list; a lost or broken file keeps the last list and records nothing", async () => {
    const { w, ask, events } = world();
    await ask();
    for (const [body, status, reason] of [
      [404, "not_declared", "no_file"],
      [JSON.stringify({ agents: [] }), "not_declared", "no_delegation_list"],
      [503, "unknown", "fetch_failed"],
      ["{bad", "unknown", "invalid_file"],
      [file([{ agent: AGENT, declared_actions: [], expires_at: "2027-02-30T00:00:00Z" }]), "unknown", "invalid_file"],
    ] as const) {
      w.t += 2 * DAY; // past the fresh window and any retry wait
      w.body = body;
      expect(await ask(), String(body)).toMatchObject({ status, reason });
      expect(events()).toEqual(["first_observed"]);
    }
    const row = w.db.raw.prepare("SELECT entries, list_seen_at FROM principals").get() as any;
    expect(JSON.parse(row.entries)[AGENT]).toBeTruthy();
    expect(row.list_seen_at).toBe("2026-12-01T08:00:00.000Z"); // failures never refresh the last list observation
    w.t += 2 * DAY;
    w.body = file([]);
    expect(await ask()).toMatchObject({
      status: "not_declared",
      reason: "agent_not_listed",
      change: { type: "removed" },
    });
    w.t += DAY;
    w.body = file([{ agent: AGENT, declared_actions: ["quote"] }]);
    expect((await ask()).change?.type).toBe("restored");
    expect(events()).toEqual(["first_observed", "removed", "restored"]);
  });

  it("a failed read is retried later, not on every query", async () => {
    const { w, ask } = world();
    w.body = 503;
    await ask();
    w.t += 200_000;
    expect(await ask()).toMatchObject({ status: "unknown", reason: "fetch_failed" }); // the stored failure, no new read
    expect(w.urls).toHaveLength(1);
    w.t += 450_000; // past the fresh window and the first wait (5 minutes)
    await ask();
    expect(w.urls).toHaveLength(2);
    w.t += 700_000; // the second wait is 30 minutes
    expect(await ask()).toMatchObject({ status: "unknown", reason: "retry_later" });
    expect(w.urls).toHaveLength(2);
  });

  it("judges expiry when it answers, not when the read started", async () => {
    const { w, ask } = world();
    w.body = () => {
      w.t += 3000;
      return new Response(file([{ agent: AGENT, declared_actions: ["quote"], expires_at: "2026-12-01T08:00:02Z" }]));
    };
    const a = await ask();
    expect(a).toMatchObject({
      status: "not_declared",
      reason: "expired",
      expires_at: "2026-12-01T08:00:02.000Z",
      served_at: "2026-12-01T08:00:03.000Z",
      observed_at: "2026-12-01T08:00:03.000Z",
    });
    expect(a.explanation.en).toContain("still lists this agent");
    expect(a.explanation.zh).toContain("仍列有这个智能体");
  });

  it("a first read that finds no list is not a first observation", async () => {
    const { w, ask } = world();
    w.body = 404;
    expect(await ask()).toMatchObject({ monitoring_status: "none", first_observed_at: null });
  });

  it("stops reading new domains when the day's budget is spent", async () => {
    const { w, d } = world();
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES (?, 'new', ?)").run("2026-12-01", DAILY_NEW);
    expect(await check(d, "acme.com", AGENT)).toMatchObject({ status: "unknown", reason: "budget_exhausted" });
    expect(w.urls).toHaveLength(0);
    expect(w.db.raw.prepare("SELECT count(*) AS n FROM principals").get()).toEqual({ n: 0 });
  });

  it("ten first queries of one domain at once make one read and take one new-domain place", async () => {
    const { w, d } = world();
    let open!: () => void;
    const gate = new Promise<void>((r) => (open = r));
    w.body = async () => {
      await gate;
      return new Response(file([{ agent: AGENT, declared_actions: [] }]));
    };
    const all = Promise.all(Array.from({ length: 10 }, () => check(d, "acme.com", AGENT)));
    await new Promise((r) => setTimeout(r, 20));
    open();
    const answers = (await all) as Answer[];
    expect(w.urls).toHaveLength(1);
    expect(w.db.raw.prepare("SELECT n FROM delegation_budget WHERE kind = 'new'").get()).toEqual({ n: 1 });
    expect(answers.filter((a) => a.status === "declared").length).toBeGreaterThanOrEqual(1);
    expect(answers.every((a) => a.status === "declared" || a.reason === "retry_later")).toBe(true);
  });

  it("one domain is read at most 48 times a day", async () => {
    const { w, ask } = world();
    w.body = 503;
    w.db.raw
      .prepare(
        "INSERT INTO principals (principal, state, state_at, tok, reads_day, reads_n) VALUES ('acme.com', 'error', '2026-11-01T00:00:00.000Z', 'x', '2026-12-01', 48)",
      )
      .run();
    expect(await ask()).toMatchObject({ status: "unknown", reason: "budget_exhausted" });
    expect(w.urls).toHaveLength(0);
  });

  it("an observation whose events do not fit today's event budget is not recorded at all", async () => {
    const { w, ask, events } = world();
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'events', ?)").run(DAILY_EVENTS);
    expect(await ask()).toMatchObject({ status: "unknown", reason: "budget_exhausted" });
    expect(events()).toEqual([]);
    // the read happened and is counted; no list and no event is recorded
    expect(w.db.raw.prepare("SELECT state, entries, reading_until, reads_n FROM principals").get()).toEqual({
      state: "pending",
      entries: null,
      reading_until: null,
      reads_n: 1,
    });
  });

  it("a read that lost a race writes nothing and answers from the write that won", async () => {
    const { w, d, ask, events } = world();
    await ask();
    w.t += DAY;
    // while this read is out, another reader stores a newer list (purchase removed)
    w.body = () => {
      w.db.raw
        .prepare(
          "UPDATE principals SET entries = ?, digest = 'newer', state = 'list', state_at = ?, list_seen_at = ?, tok = 'newer'",
        )
        .run(
          JSON.stringify({ [AGENT]: { declared_actions: ["quote"], expires_at: null } }),
          new Date(w.t).toISOString(),
          new Date(w.t).toISOString(),
        );
      return new Response(file([]));
    };
    const a = (await check(d, "acme.com", AGENT, "quote")) as Answer;
    expect(events()).toEqual(["first_observed"]); // the losing read's "removed" was not written
    expect(a).toMatchObject({ status: "declared", declared_actions: ["quote"] }); // the stored list, not the losing read
  });

  it("the monitored places never pass the limit, even when two domains take the last place at once", async () => {
    const { w, d } = world();
    const ins = w.db.raw.prepare(
      "INSERT INTO principals (principal, state, state_at, tok, monitored_since) VALUES (?, 'list', '2026-11-01T00:00:00.000Z', 'x', '2026-11-01T00:00:00.000Z')",
    );
    for (let i = 0; i < MONITOR_MAX - 1; i++) ins.run(`m${i}.com`);
    await Promise.all([observe(d, "one.com"), observe(d, "two.com")]);
    expect(w.db.raw.prepare("SELECT count(*) AS n FROM principals WHERE monitored_since IS NOT NULL").get()).toEqual({
      n: MONITOR_MAX,
    });
  });

  it("the hourly run re-reads due domains, moves every attempt forward, and stays within 50 D1 queries", async () => {
    const { w, d, ask } = world();
    await ask();
    expect(await rescan(d)).toBe(0);
    w.t += 21 * 3_600_000;
    expect(await rescan(d)).toBe(1);
    expect(w.urls).toHaveLength(2);
    w.t += 3 * DAY;
    expect((await ask()).monitoring_status).toBe("daily");

    // 41 due domains; all but the last always answer 404: every one is still reached, a batch at a time
    const many = world();
    const ins = many.w.db.raw.prepare(
      "INSERT INTO principals (principal, state, state_at, tok, monitored_since, next_scan_at) VALUES (?, 'list', '2026-11-01T00:00:00.000Z', 'x', '2026-11-01T00:00:00.000Z', ?)",
    );
    for (let i = 0; i < 41; i++)
      ins.run(`d${String(i).padStart(2, "0")}.com`, new Date(T0 - (100 - i) * 60_000).toISOString());
    many.w.body = (u) => (u.includes("d40.com") ? new Response(file([])) : new Response("x", { status: 404 }));
    const seen = new Set<string>();
    for (let run = 0; run < 4; run++) {
      many.w.db.calls = 0;
      await rescan(many.d);
      expect(many.w.db.calls).toBeLessThanOrEqual(50);
      many.w.urls.splice(0).forEach((u) => seen.add(new URL(u).hostname));
      many.w.t += 3_600_000;
    }
    expect(seen.size).toBe(41);
    expect(SCHEDULED_BATCH * 24).toBeGreaterThanOrEqual(MONITOR_MAX);
  });

  it("judges expiry after every read of the answer, the history included", async () => {
    const { w, d } = world();
    w.body = file([{ agent: AGENT, declared_actions: ["quote"], expires_at: "2026-12-01T08:00:02Z" }]);
    const slow: Deps = {
      ...d,
      db: {
        ...w.db,
        prepare: (sql: string) => {
          const st = w.db.prepare(sql);
          if (!sql.includes("FROM delegation_events WHERE principal")) return st;
          return {
            ...st,
            bind: (...v: unknown[]) => {
              const b = st.bind(...v);
              return {
                ...b,
                all: async <T>() => {
                  w.t += 3000;
                  return b.all<T>();
                },
              } as any;
            },
          } as any;
        },
      } as any,
    };
    expect(await check(slow, "acme.com", AGENT)).toMatchObject({
      status: "not_declared",
      reason: "expired",
      served_at: "2026-12-01T08:00:03.000Z",
    });
  });

  it("one freshness decision: just under the fresh window is served, never unknown", async () => {
    const { w, ask } = world();
    await ask();
    w.t += FRESH_S * 1000 - 400;
    expect(await ask()).toMatchObject({ status: "declared", cache_age_seconds: FRESH_S - 1 });
    expect(w.urls).toHaveLength(1);
  });

  it("an invalid file stays invalid_file when served again from the store", async () => {
    const { w, ask } = world();
    w.body = "{bad";
    expect((await ask()).reason).toBe("invalid_file");
    w.t += 1000;
    expect((await ask()).reason).toBe("invalid_file");
    expect(w.urls).toHaveLength(1);
  });

  it("refused new domains write nothing, and a read that never happened leaves no row behind", async () => {
    const { w, d } = world();
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'new', ?)").run(DAILY_NEW);
    const before = JSON.stringify(w.db.raw.prepare("SELECT * FROM delegation_budget").all());
    for (let i = 0; i < 20; i++) expect(((await check(d, "new.com", AGENT)) as Answer).reason).toBe("budget_exhausted");
    expect(JSON.stringify(w.db.raw.prepare("SELECT * FROM delegation_budget").all())).toBe(before);
    expect(w.db.raw.prepare("SELECT count(*) AS n FROM principals").get()).toEqual({ n: 0 });
    // the day's reads are spent: a new domain is refused with no placeholder left for tomorrow
    const other = world();
    other.w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'fetch', 2000)").run();
    expect(((await check(other.d, "new.com", AGENT)) as Answer).reason).toBe("budget_exhausted");
    expect(other.w.db.raw.prepare("SELECT count(*) AS n FROM principals").get()).toEqual({ n: 0 });
    // a placeholder left by a reader that stopped takes a new-domain place when it is first read
    other.w.t += DAY;
    other.w.db.raw
      .prepare(
        "INSERT INTO principals (principal, state, state_at, tok) VALUES ('left.com', 'pending', '2026-12-01T08:00:00.000Z', 'x')",
      )
      .run();
    other.w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-02', 'new', ?)").run(DAILY_NEW);
    expect(((await check(other.d, "left.com", AGENT)) as Answer).reason).toBe("budget_exhausted");
    expect(other.w.urls).toHaveLength(0);
    expect(other.w.db.raw.prepare("SELECT count(*) AS n FROM principals").get()).toEqual({ n: 0 });
  });

  it("when the event budget is spent the hourly queue still turns, within 50 D1 queries", async () => {
    const { w, d } = world();
    const ins = w.db.raw.prepare(
      "INSERT INTO principals (principal, entries, digest, state, state_at, list_first_at, list_seen_at, tok, monitored_since, next_scan_at) VALUES (?, ?, 'old', 'list', '2026-11-01T00:00:00.000Z', '2026-11-01T00:00:00.000Z', '2026-11-01T00:00:00.000Z', 'x', '2026-11-01T00:00:00.000Z', ?)",
    );
    for (let i = 0; i < SCHEDULED_BATCH + 1; i++)
      ins.run(
        `d${String(i).padStart(2, "0")}.com`,
        JSON.stringify({ [OTHER]: { declared_actions: [], expires_at: null } }),
        new Date(T0 - (100 - i) * 60_000).toISOString(),
      );
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'events', ?)").run(DAILY_EVENTS); // every list changed, no room
    const seen = new Set<string>();
    for (let run = 0; run < 2; run++) {
      w.db.calls = 0;
      await rescan(d);
      expect(w.db.calls).toBeLessThanOrEqual(50);
      w.urls.splice(0).forEach((u) => seen.add(new URL(u).hostname));
      w.t += 3_600_000;
    }
    expect(seen.size).toBe(SCHEDULED_BATCH + 1);
  });

  it("a read that cannot be recorded still counts: one domain stays within its daily reads and one new-domain place", async () => {
    const { w, ask } = world();
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'events', ?)").run(DAILY_EVENTS);
    for (let i = 0; i < 200; i++) {
      await ask();
      w.t += 60_000;
      if (new Date(w.t).toISOString() >= "2026-12-02") break;
    }
    expect(w.urls.length).toBeLessThanOrEqual(48);
    expect(w.db.raw.prepare("SELECT n FROM delegation_budget WHERE kind = 'new'").get()).toEqual({ n: 1 });
  });

  it("only a request that gets the read counts it: refused and concurrent requests take no read and no place", async () => {
    const { w, d } = world();
    w.db.raw.exec(
      "CREATE TABLE log (op TEXT); CREATE TRIGGER pi AFTER INSERT ON principals BEGIN INSERT INTO log VALUES ('insert'); END; CREATE TRIGGER pd AFTER DELETE ON principals BEGIN INSERT INTO log VALUES ('delete'); END;",
    );
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'new', ?)").run(DAILY_NEW - 1);
    let open!: () => void;
    const gate = new Promise<void>((r) => (open = r));
    w.body = async () => {
      await gate;
      return new Response(file([]));
    };
    const all = Promise.all(Array.from({ length: 10 }, (_, i) => check(d, `n${i}.com`, AGENT)));
    await new Promise((r) => setTimeout(r, 20));
    open();
    await all;
    expect(w.db.raw.prepare("SELECT op, count(*) AS n FROM log GROUP BY op").all()).toEqual([{ op: "insert", n: 1 }]); // one place, one row, no deletes
    expect(w.db.raw.prepare("SELECT kind, n FROM delegation_budget ORDER BY kind").all()).toEqual([
      { kind: "fetch", n: 1 },
      { kind: "new", n: DAILY_NEW },
    ]);
    // a domain at its own daily limit is refused without touching today's reads
    w.db.raw
      .prepare(
        "INSERT INTO principals (principal, state, state_at, tok, reads_day, reads_n) VALUES ('full.com', 'error', '2026-11-01T00:00:00.000Z', 'x', '2026-12-01', 48)",
      )
      .run();
    for (let i = 0; i < 10; i++) await check(d, "full.com", AGENT);
    expect(w.db.raw.prepare("SELECT n FROM delegation_budget WHERE kind = 'fetch'").get()).toEqual({ n: 1 });
  });

  it("a placeholder from an earlier day that cannot be read today is removed", async () => {
    const { w, d } = world();
    w.db.raw
      .prepare(
        "INSERT INTO principals (principal, state, state_at, tok, reading_until, reads_day, reads_n) VALUES ('left.com', 'pending', '2026-11-30T08:00:00.000Z', 'x', '2026-11-30T08:00:15.000Z', '2026-11-30', 1)",
      )
      .run();
    w.db.raw
      .prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'fetch', 2000), ('2026-12-01', 'new', ?)")
      .run(DAILY_NEW);
    expect(((await check(d, "left.com", AGENT)) as Answer).reason).toBe("budget_exhausted");
    expect(w.urls).toHaveLength(0);
    expect(w.db.raw.prepare("SELECT count(*) AS n FROM principals").get()).toEqual({ n: 0 });
  });

  it("a request still on yesterday's clock never moves or removes today's placeholder", async () => {
    for (const spent of [true, false]) {
      const { w, d } = world();
      w.t = Date.parse("2026-12-01T23:59:59.999Z");
      w.db.raw
        .prepare(
          "INSERT INTO principals (principal, state, state_at, tok, reads_day, reads_n) VALUES ('acme.com', 'pending', '2026-12-02T00:00:00.100Z', 'b', '2026-12-02', 1)",
        )
        .run();
      if (spent) w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'fetch', 2000)").run();
      expect(await check(d, "acme.com", AGENT)).toMatchObject({ status: "unknown", reason: "retry_later" }); // the domain belongs to a later day now
      expect(w.urls).toHaveLength(0);
      expect(w.db.raw.prepare("SELECT tok, reads_day, reads_n FROM principals").get()).toEqual({
        tok: "b",
        reads_day: "2026-12-02",
        reads_n: 1,
      });
    }
  });

  it("a first query that loses the race to a reader who has just recorded the domain answers from that record", async () => {
    const { w, d, ask } = world();
    expect((await ask()).status).toBe("declared");
    const late = await observe(d, "acme.com", { row: null }); // looked before the winner wrote, claims after
    expect(late).toMatchObject({ usable: true, row: { state: "list" } });
    expect(w.urls).toHaveLength(1);
  });

  it("a known domain keeps its monitoring and observation times while today's reads are spent", async () => {
    const { w, ask } = world();
    w.db.raw
      .prepare(
        "INSERT INTO principals (principal, entries, digest, state, state_at, list_first_at, list_seen_at, tok, monitored_since) VALUES ('acme.com', ?, 'd', 'list', '2026-12-01T07:00:00.000Z', '2026-11-30T08:00:00.000Z', '2026-12-01T07:00:00.000Z', 'x', '2026-11-30T08:00:00.000Z')",
      )
      .run(JSON.stringify({ [AGENT]: { declared_actions: [], expires_at: null } }));
    w.db.raw.prepare("INSERT INTO delegation_budget VALUES ('2026-12-01', 'fetch', 2000)").run();
    expect(await ask()).toMatchObject({
      status: "unknown",
      reason: "budget_exhausted",
      monitoring_status: "daily",
      observed_at: "2026-12-01T07:00:00.000Z",
    });
    expect(w.urls).toHaveLength(0);
  });

  it("domains at their daily read limit leave the hourly queue to others", async () => {
    const { w, d } = world();
    const ins = w.db.raw.prepare(
      "INSERT INTO principals (principal, entries, digest, state, state_at, list_first_at, list_seen_at, tok, monitored_since, next_scan_at, reads_day, reads_n) VALUES (?, '{}', 'old', 'list', '2026-11-01T00:00:00.000Z', '2026-11-01T00:00:00.000Z', '2026-11-01T00:00:00.000Z', 'x', '2026-11-01T00:00:00.000Z', ?, '2026-12-01', ?)",
    );
    for (let i = 0; i < SCHEDULED_BATCH; i++)
      ins.run(`full${String(i).padStart(2, "0")}.com`, new Date(T0 - (100 - i) * 60_000).toISOString(), 48);
    ins.run("open.com", new Date(T0 - 1000).toISOString(), 0);
    await rescan(d);
    expect(w.urls).toEqual(["https://open.com/.well-known/synthfide.json"]);
  });

  it("diff names every kind of change", () => {
    const e = (a: string[]) => ({ declared_actions: a, expires_at: null });
    expect(
      diff("p", { a: e(["x"]), b: e(["y"]) }, { a: e(["x", "z"]), c: e([]) }, "t", "s").map(
        (x) => `${x.agent}:${x.type}`,
      ),
    ).toEqual(["a:modified", "c:added", "b:removed"]);
  });
});

describe("entry points", () => {
  const H = "https://mcp.synthfide.com";
  const limiter = (ok: boolean) => ({ limit: async () => ({ success: ok }) });
  const env = () => ({ OUTCOMES: sqlite(), DELEGATION_LIMITER: limiter(true) });
  const get = (e: object, q: string) =>
    handle(new Request(`${H}/delegation?${q}`, { headers: { "cf-connecting-ip": "203.0.113.9" } }), e as any);
  const rpc = (e: object, body: unknown) =>
    handle(
      new Request(`${H}/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        body: JSON.stringify(body),
      }),
      e as any,
    );

  it("answers 503 without the store or limiter, 429 when limited, 400 on bad or repeated input, in both languages, and never caches", async () => {
    const q = `principal=acme.com&agent=${encodeURIComponent(AGENT)}`;
    expect((await get({}, q)).status).toBe(503);
    expect((await get({ OUTCOMES: sqlite() }, q)).status).toBe(503);
    expect((await get({ ...env(), DELEGATION_LIMITER: limiter(false) }, q)).status).toBe(429);
    expect((await get(env(), `${q}&principal=evil.com`)).status).toBe(400);
    const bad = await get(env(), `principal=127.0.0.1&agent=${encodeURIComponent(AGENT)}`);
    expect(bad.status).toBe(400);
    expect(bad.headers.get("cache-control")).toBe("no-store");
    expect(await bad.json()).toMatchObject({
      error: "bad_principal",
      message: { en: expect.any(String), zh: expect.stringContaining("域名") },
    });
    // the card URL is read as agent or as agent_card_url (the name the MCP tool and the answer use), but only once
    const named = await get(env(), `principal=acme.com&agent_card_url=${encodeURIComponent(AGENT)}&action=Bad!`);
    expect(await named.json()).toMatchObject({ error: "bad_action" }); // the agent was accepted; the next check refused
    expect(await (await get(env(), `principal=acme.com&agent_card_url=${AGENT}&action=Bad!`)).json()).toMatchObject({
      error: "bad_action",
    }); // unencoded too
    expect(await (await get(env(), `${q}&agent_card_url=${encodeURIComponent(AGENT)}`)).json()).toMatchObject({
      error: "repeated",
    });
  });

  it("lists check_delegation_statement only with the store, and answers errors in the caller's language", async () => {
    const list = async (e: object) =>
      ((await (await rpc(e, { jsonrpc: "2.0", id: 1, method: "tools/list" })).json()) as any).result.tools;
    const t = (await list(env())).find((x: any) => x.name === "check_delegation_statement");
    expect(t.description).toContain("当一个 AI 智能体自称代表某一方");
    expect((await list({})).map((x: any) => x.name)).not.toContain("check_delegation_statement");
    const r = (await (
      await rpc(env(), {
        jsonrpc: "2.0",
        id: 2,
        method: "tools/call",
        params: {
          name: "check_delegation_statement",
          arguments: { principal: "127.0.0.1", agent_card_url: AGENT, lang: "zh" },
        },
      })
    ).json()) as any;
    expect(r.result.isError).toBe(true);
    expect(r.result.content[0].text).toContain("必须是公开域名");
    const short = (await (
      await rpc(env(), {
        jsonrpc: "2.0",
        id: 3,
        method: "tools/call",
        params: { name: "check_delegation_statement", arguments: { principal: "x", agent_card_url: "y", lang: "zh" } },
      })
    ).json()) as any;
    expect(short.result.content[0].text).toContain("必须是公开域名"); // no English-only schema error comes first
    for (const args of [
      { principal: 123, agent_card_url: AGENT, lang: "zh" },
      { agent_card_url: AGENT, lang: "zh" },
      { principal: "acme.com", agent_card_url: AGENT, action: 5, lang: "zh" },
      { principal: "acme.com", agent_card_url: AGENT, action: null, lang: "zh" },
      { principal: null, agent_card_url: AGENT, lang: "zh" },
    ]) {
      const r2 = (await (
        await rpc(env(), {
          jsonrpc: "2.0",
          id: 4,
          method: "tools/call",
          params: { name: "check_delegation_statement", arguments: args },
        })
      ).json()) as any;
      expect(r2.result.isError, JSON.stringify(args)).toBe(true);
      expect(r2.result.content[0].text, JSON.stringify(args)).toMatch(/[一-龥]/);
    }
    expect(t.inputSchema.properties.principal.type).toBe("string");
  });
});
