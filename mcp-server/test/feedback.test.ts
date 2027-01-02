// Feedback: every channel shares one store; reports are scrubbed, merged per day, never change a score,
// and get an honest receipt and a status the reporter can follow.
// 反馈：所有渠道共用一个存储；去除密钥和个人信息、按天合并、绝不改分；回执如实，状态可查。
import { DatabaseSync } from "node:sqlite";
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import {
  clean,
  fit,
  quoteAfter,
  remoteSink,
  scrub,
  status,
  STATUS_PAGE,
  submit,
  type Signal,
  type Store,
} from "../src/feedback.js";
import { createServer } from "../src/server.js";
import { ScoreClient } from "../src/data.js";
import { outcomeOf } from "../src/tools.js";

function database() {
  const raw = new DatabaseSync(":memory:");
  raw.exec(readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8"));
  const db = {
    prepare: (sql: string) => ({
      bind: (...args: any[]) => ({
        run: async () => ({ meta: raw.prepare(sql).run(...args) }),
      }),
    }),
  } as any;
  return { db, raw };
}

function memStore() {
  const d = new Map<string, string>(),
    ttl = new Map<string, number | undefined>();
  let puts = 0;
  const s: Store & { d: typeof d; ttl: typeof ttl; puts: () => number } = {
    d,
    ttl,
    puts: () => puts,
    get: async (k) => d.get(k) ?? null,
    put: async (k, v, o) => {
      puts++;
      d.set(k, v);
      ttl.set(k, o?.expirationTtl);
    },
  };
  return s;
}
const FIX = new URL("./fixtures/", import.meta.url);
const fixtures = async (url: string) => {
  const p = new URL(url).pathname.replace(/^\/mcp\//, ""),
    file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file)
    ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } })
    : new Response("", { status: 404 });
};

describe("scrub", () => {
  it("removes keys, tokens, e-mail, phone numbers, URL credentials and query strings, and keeps the rest", () => {
    expect(
      scrub(
        "key sk-abcdefghijklmnopqrstuv and ghp_abcdefghijklmnopqrstuvwxyz0123 fail\nmail me a.b@example.com or +86 138 0013 8000 / 13800138000\nsee https://u:p@x.io/a?q=1 now",
      ),
    ).toBe("key [redacted] and [redacted] fail\nmail me [email] or [number] / [number]\nsee https://x.io/a now");
  });
  it("removes a whole line that carries a credential, whatever its form", () => {
    const R = "[removed: it looked like a credential]";
    const leaks = [
      '{"password":"one\\" twoXYZ"}',
      "pwd='one'' twoXYZ'",
      'token: Bearer "one twoXYZ"',
      'Bearer "abcdef1 twoXYZ"',
      "password=abc'defXYZ",
      "password=,twoXYZ",
      'key: password="one twoXYZ"',
      '{"Authorization":"Basic dTpw"}',
      'curl -H "Cookie: sid=abc; id=twoXYZ"',
      'auth: Digest username="u", response="twoXYZ"',
      "auth=ApiKey twoXYZ",
      "session_id=twoXYZ",
      "passphrase=twoXYZ",
      "token_id=twoXYZ",
      "Bearer abcdefgh",
      "Bearer abc123!twoXYZ",
      "--password twoXYZ",
      "password=“one twoXYZ”",
      "password：twoXYZ",
      "password%3DtwoXYZ",
      'password: ["one","twoXYZ"]',
      "X-Auth-Token: twoXYZ",
      "seen bEaReR ABCdefghijkl in the log",
      "BASIC dXNlcjpwYXNz1",
      "API key: twoXYZ",
      'config["password"] = "twoXYZ"',
      "Basic YWJjOmRl",
      "curl -u admin:MyPass123 https://example.com",
      "curl -ualice:Demo123 https://example.com",
      "mysql -uroot -pDemo123",
      "redis-cli -a Demo123",
      "PGPASSWORD=Demo123",
      "MYSQL_PWD=Demo123",
      "accessKeyId=Demo123",
      "secretAccessKey=Demo123",
      "密码：Demo123",
      "密钥：abc123",
      "助记词：apple banana",
      "my password is Demo123",
      "密码是 Demo123",
      "otp=123456",
      "验证码：123456",
      "%22password%22%3A%22Demo123%22",
      '{\\"password\\":\\"MyPass123\\"}',
    ];
    for (const l of leaks) expect(scrub(`search is slow\n${l}\n\nthanks`), l).toBe(`search is slow\n${R}\n\nthanks`);
    // continuation lines go with the removed line: an open quote, a YAML block, a folded header
    expect(scrub('before\npassword="one\ntwoXYZ"\n\nafter')).toBe(`before\n${R}\n\nafter`);
    expect(scrub("before\npassword: |\n  twoXYZ\n\nafter")).toBe(`before\n${R}\n\nafter`);
    expect(scrub("before\npassword: |\n  first\n\n  twoXYZ\n\nafter")).toBe(`before\n${R}\n\nafter`);
    expect(scrub('before\npassword="first\nit\'s still secret\nDemo123\n"\n\nafter')).toBe(`before\n${R}\n\nafter`);
    expect(scrub("before\npassword: 'it's\nsecretPart'\n\nafter")).toBe(`before\n${R}\n\nafter`);
    expect(scrub("before\npassword is 'Demo123\nsecretPart'\n\nafter")).toBe(`before\n${R}\n\nafter`);
    expect(scrub("before\npassword: 'one\ntwo\\' three\nsecretPart'\n\nafter")).toBe(`before\n${R}\n\nafter`);
    // quote tracking reads each character
    expect(quoteAfter(`password='abc"`, "")).toBe("'");
    expect(quoteAfter(`x\\\\"`, '"')).toBe(""); // an even run of backslashes leaves the quote unescaped
    expect(quoteAfter("ab''cd", "'")).toBe("'"); // a doubled quote stays inside
    expect(quoteAfter(`end" then "again`, '"')).toBe('"'); // closed, then opened again on the same line
    expect(quoteAfter("it's fine", "")).toBe("");
    expect(scrub(`before\npassword='abc"\nsecretPart"\nstill'\n\nafter`)).toBe(`before\n${R}\n\nafter`);
    expect(scrub(`before\npassword: x\n  more: "open\nsecretPart"\n\nafter`)).toBe(`before\n${R}\n\nafter`);
    expect(scrub(`before\npassword="a" b="c\nsecretPart"\n\nafter`)).toBe(`before\n${R}\n\nafter`);
    expect(scrub(`before\npassword="x\\\\"\n\nafter`)).toBe(`before\n${R}\n\nafter`);
    // a credential takes the rest of its paragraph with it
    for (const c of [
      "password=%22abc\nDemo123%22",
      "password=\nDemo123",
      "password=abc\\\nDemo123",
      "password=`abc\nDemo123`",
      "password=“abc\nDemo123”",
      "password:\n \u00a0Demo123",
      `users' password="ab' cd\nDemo123"`,
      "pin=1234",
      "PASSWORD IS Demo123",
    ])
      expect(scrub(`before\n\n${c}\n\nafter`), c).toBe(`before\n\n${R}\n\nafter`);
    expect(scrub('see https://x/?a=1&b="Demo123" ok')).toBe("see https://x/ ok");
    expect(scrub("mail abc%40example%2Ecom")).toBe("mail [email]");
    for (const c of [
      "「password」: Demo123",
      "密码是'abc\n\nDemo123'",
      "password=%22abc\n\nDemo123%22",
      "password:\n\nDemo123",
      "my password is sunshine",
      "access_key: Demo123",
      "password%253DDemo123",
    ])
      expect(scrub(`before\n\n${c}\n\nafter`), c).toBe(`before\n\n${R}\n\nafter`);
    for (const [i, o] of [
      ["https://user:Demo123%40localhost/", "https://localhost/"],
      ["138 001 38000", "[number]"],
      ["4155552671", "[number]"],
      ["%2B14155552671", "[number]"],
      ["glpat-abcdefghijklmnopqrst", "[redacted]"],
    ])
      expect(scrub(i), i).toBe(o);
    for (const c of ["password: `abc\n\nSecret123`", "password: “abc\n\nSecret123”", "密码：「abc\n\nSecret123」"])
      expect(scrub(`before\n\n${c}\n\nafter`), c).toBe(`before\n\n${R}\n\nafter`);
    expect(scrub("before\nAuthorization: Bearer\n twoXYZ\n\nafter")).toBe(`before\n${R}\n\nafter`);
    // a private key block goes whole, its short last line too
    expect(
      scrub(
        "secret=-----BEGIN PRIVATE KEY-----\nBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB\nYWJjZA==\n-----END PRIVATE KEY-----\nok",
      ),
    ).not.toMatch(/YWJjZA|BBBB|PRIVATE/);
  });
  it("removes credentials and personal data in URLs and addresses", () => {
    expect(scrub("//user:twoXYZ@localhost/path?x=twoXYZ")).toBe("//localhost/path");
    expect(scrub("GET /path?x=twoXYZ HTTP/1.1")).toBe("GET /path HTTP/1.1");
    expect(scrub("https://a:b@c@localhost/path")).toBe("https://localhost/path");
    expect(scrub("mail user@例子.中国 or a!b@example.org")).toBe("mail [email] or [email]");
    expect(scrub("call +1 (415) 555-0123")).toBe("call [number]");
    expect(scrub("call +14155550123.")).toBe("call [number].");
    expect(scrub("tel:+14155552671")).toBe("tel:[number]");
    for (const [i, o] of [
      ["/reset?abc123secret ok", "/reset ok"],
      ["key " + ["sk", "live", "1234567890abcdefghijklmn"].join("_"), "key [redacted]"],
      ["call (415) 555-0123", "call [number]"],
      ["tel:415-555-0123", "tel:[number]"],
      ["office 010-12345678 or 021-12345678", "office [number] or [number]"],
      ["cell 138.1234.5678", "cell [number]"],
      ["mail alice%40example.com", "mail [email]"],
      ["released 2026-12-17, v1.2.3, 12 of 30 checks", "released 2026-12-17, v1.2.3, 12 of 30 checks"],
    ])
      expect(scrub(i)).toBe(o);
  });
  it("keeps ordinary sentences about tokens, keys and basic features", () => {
    for (const t of [
      "basic search misses token limits",
      "Basic Settings page",
      "Token Usage is shown twice",
      "it's a bypass: the keyboard shortcut",
      "The pin icon is blurry",
      "The token is missing after login.",
      "密码是错的，登录不了",
      "my password was rejected",
      "the token count is wrong for this key",
      "API key setup docs are unclear",
      "Session pages load slowly",
    ])
      expect(scrub(t)).toBe(t);
  });
  it("stays fast on the longest input it accepts, however it is built", () => {
    for (const unit of [
      "%40",
      "a@",
      "a.",
      "?a=",
      "token ",
      "+1 ",
      "https://",
      "x@y.",
      '\\"',
      "password=\n",
      "'a",
      "\u00a0 ",
    ]) {
      const t0 = performance.now();
      scrub(unit.repeat(4000).slice(0, 4000));
      expect(performance.now() - t0, unit).toBeLessThan(150);
    }
  });
  it("gives the same result when run twice", () => {
    for (const t of ["password=x\nok a@b.co", "https://u:p@x.io/a?q=1 +86 138 0013 8000", "plain text"])
      expect(scrub(scrub(t))).toBe(scrub(t));
  });
  it("keeps ordinary text, dates, versions and Registry names", () => {
    const t = "check_mcp said io.github.a/b v1.2.3 failed on 2026-12-17 12:00:01, 3 times";
    expect(scrub(t)).toBe(t);
  });
  it("drops control and bidi characters", () => expect(scrub("a\u202eb\u0000c\ufeff")).toBe("abc"));
});

describe("clean", () => {
  it("needs something meaningful, never filler", () => {
    expect(clean({ message: "N/A" }, "agent").ok).toBe(false);
    expect(clean({ message: "test" }, "web").ok).toBe(false);
    expect(clean({ message: "  " }, "web").ok).toBe(false);
    expect(clean({ message: "Search ignores publisher names" }, "agent").ok).toBe(true);
  });
  it("accepts one tap without text: a vote, a request to add, a wrong check", () => {
    expect(clean({ vote: "useful", server: "io.github.a/b" }, "web").ok).toBe(true);
    expect(clean({ kind: "add_request", target: "npx -y @scope/pkg" }, "web")).toMatchObject({
      ok: true,
      fields: { target: "@scope/pkg" },
    });
    expect(
      clean({ kind: "wrong_data", server: "io.github.a/b", check: "license", check_status: "miss" }, "web").ok,
    ).toBe(true);
  });
  it("keeps only valid fields", () => {
    const r = clean(
      {
        message: "ok then it broke",
        server: "../../etc",
        check: "__proto__",
        check_status: "x",
        page: "https://evil.example/a?b",
        tool: "DROP TABLE",
        kind: "vote" as never,
      },
      "agent",
    );
    expect(r.ok).toBe(true);
    if (r.ok) {
      expect(r.fields).not.toHaveProperty("server");
      expect(r.fields).not.toHaveProperty("check");
      expect(r.fields).not.toHaveProperty("page");
      expect(r.fields).not.toHaveProperty("tool");
      expect(r.fields.kind).toBe("other");
    }
  });
  it("keeps the page path on synthfide.com only, without the query", () => {
    const r = clean({ message: "slow page here", page: "https://synthfide.com/mcp/s/a/b/?q=secret" }, "web");
    expect(r.ok && r.fields.page).toBe("/mcp/s/a/b/");
  });
  it("never echoes a pasted command's secrets in a request to add", () => {
    const r = clean({ kind: "add_request", target: "docker run -e TOKEN=abc123 ghcr.io/x/y" }, "web");
    expect(JSON.stringify(r)).not.toContain("abc123");
  });
  it("refuses an oversized message instead of storing it", () =>
    expect(clean({ message: "x".repeat(5000) }, "web").ok).toBe(false));
});

describe("web feedback steps", () => {
  const message = "the boat stopped moving";
  const steps = [
    [60, "turn", 999],
    [0, "turn", 1],
  ];
  it("takes at most 60 complete triples from the web alone", () => {
    const full = Array(30).fill(steps).flat();
    expect(clean({ message, steps: full }, "web")).toMatchObject({ fields: { steps: full } });
    for (const source of ["agent", "http"] as const)
      expect(clean({ message, steps }, source)).toEqual(clean({ message }, source));
    const rows = [
      null,
      [0, "turn"],
      [0, "turn", 1, "text"],
      [-1, "turn", 1],
      [61, "turn", 1],
      [0.1, "turn", 1],
      ["1", "turn", 1],
      [0, "turn", 0],
      [0, "turn", 1000],
      [0, "turn", 1.5],
      [0, "turn", "1"],
      ...["alice", "turn_left", "a", "A_", "a1", "a".repeat(21), ["turn"], "x.y"].map((k) => [0, k, 1]),
    ];
    for (const bad of [null, {}, [], [...full, steps[0]], ...rows.map((row) => [...steps, row])])
      expect(clean({ message, steps: bad }, "web")).toEqual(clean({ message }, "web"));
  });
  it("keeps web clicks separate and replaces steps on a follow-up without extending expiry", async () => {
    const s = memStore(),
      now = new Date("2026-12-17T10:00:00Z");
    const a = await submit(s, { message, steps }, "web", now);
    const b = await submit(s, { message }, "web", now);
    if (!a.ok || !b.ok) throw Error();
    expect(b.ref).not.toBe(a.ref);
    const ref = a.ref,
      key = "fb:" + ref,
      next = [[3, "board", 2]];
    expect(JSON.parse(s.d.get(key)!).steps).toEqual(steps);
    const result = await submit(s, { ref, message, steps: next }, "web", new Date(+now + 5000));
    expect(result).toMatchObject({ merged: true, ref });
    expect(JSON.parse(s.d.get(key)!).steps).toEqual(next);
    expect(s.ttl.get(key)).toBe(30 * 86400 - 5);
    expect([...s.d.keys()]).toEqual([key, "fb:" + b.ref]);
    expect(await status(s, [ref])).toEqual({ [ref]: { status: "received", updated: "2026-12-17T10:00:05.000Z" } });
    s.d.delete(key);
    expect(await status(s, [ref])).toEqual({ [ref]: { status: "unknown" } });
  });
});

describe("submit and status", () => {
  it("stores a report with a 30-day expiry and returns a receipt and a reference", async () => {
    const s = memStore();
    const r = await submit(
      s,
      { message: "compare_servers should show weekly change", kind: "idea" },
      "agent",
      new Date("2026-12-17T10:00:00Z"),
    );
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.ref).toMatch(/^fb_[a-z2-9]{12}$/);
    expect(r.receipt.en).toContain(r.ref);
    expect(s.ttl.get(`fb:${r.ref}`)).toBe(30 * 86400);
    expect(await status(s, [r.ref, "fb_zzzzzzzzzzzz", "bad"])).toEqual({
      [r.ref]: { status: "received", updated: "2026-12-17T10:00:00.000Z" },
      fb_zzzzzzzzzzzz: { status: "unknown" },
    });
  });
  it("merges the same report on the same day and counts it", async () => {
    const s = memStore(),
      day = new Date("2026-12-17T10:00:00Z");
    const a = await submit(s, { message: "Search ignores publisher names" }, "agent", day);
    const b = await submit(s, { message: "search  IGNORES publisher names" }, "http", day);
    expect(a.ok && b.ok).toBe(true);
    if (!a.ok || !b.ok) return;
    expect(b.ref).toBe(a.ref);
    expect(b.merged).toBe(true);
    expect(JSON.parse(s.d.get(`fb:${a.ref}`)!).count).toBe(2);
    const c = await submit(s, { message: "Search ignores publisher names" }, "agent", new Date("2026-12-18T10:00:00Z"));
    expect(c.ok && c.ref).not.toBe(a.ref);
  });
  it("status shows only the state and our note, never the report's text", async () => {
    const s = memStore();
    const r = await submit(s, { message: "my private project acme-internal is missing" }, "web");
    if (!r.ok) throw new Error();
    expect(JSON.stringify(await status(s, [r.ref]))).not.toContain("acme");
  });
  it("tells the truth about what happens next", async () => {
    const s = memStore();
    const w = await submit(s, { kind: "wrong_data", server: "io.github.a/b", check: "license" }, "web");
    const a = await submit(s, { kind: "add_request", target: "@x/y" }, "web");
    if (!w.ok || !a.ok) throw new Error();
    expect(w.receipt.en).toMatch(/re-read this evidence after the next daily scan/);
    expect(a.receipt.zh).toMatch(/官方 MCP Registry/);
  });
});

describe("usage counts", () => {
  it("read the outcome from the result itself", () => {
    expect(outcomeOf({ content: [], isError: true })).toBe("error");
    expect(outcomeOf({ content: [], structuredContent: { status: "not_found" } })).toBe("not_found");
    expect(outcomeOf({ content: [], structuredContent: { results: [] } })).toBe("not_found");
    expect(outcomeOf({ content: [], structuredContent: { status: "scored" } })).toBe("ok");
  });
});

async function connect(opts: Parameters<typeof createServer>[1], fetcher: (u: string) => Promise<Response> = fixtures) {
  const server = createServer(new ScoreClient("https://synthfide.com/mcp", fetcher), opts);
  const [a, b] = InMemoryTransport.createLinkedPair();
  const c = new Client({ name: "t", version: "0" });
  await Promise.all([server.connect(a), c.connect(b)]);
  return c;
}

describe("MCP tools", () => {
  it("submit_feedback is present with a sink, honestly annotated, and absent in read-only mode", async () => {
    const s = memStore();
    const c = await connect({
      feedback: async (i) => {
        const r = await submit(s, i, "agent");
        if (!r.ok) throw new Error(r.error);
        return r;
      },
    });
    const tools = (await c.listTools()).tools;
    const fb = tools.find((t) => t.name === "submit_feedback")!;
    expect(fb.annotations).toMatchObject({ readOnlyHint: false, destructiveHint: false });
    for (const t of tools.filter((t) => t.name !== "submit_feedback")) {
      expect(t.annotations?.readOnlyHint).toBe(true);
      if (t.name === "find_tool") expect(t.inputSchema.properties).not.toHaveProperty("intent");
      else expect(t.inputSchema.properties).toHaveProperty("intent");
    }
    const r = (await c.callTool({
      name: "submit_feedback",
      arguments: {
        message: "check_agent should accept a bare domain with a path",
        kind: "missing",
        impact: "workaround",
      },
    })) as any;
    expect(r.structuredContent.ref).toMatch(/^fb_/);
    expect(JSON.parse(s.d.get(`fb:${r.structuredContent.ref}`)!)).toMatchObject({
      source: "agent",
      kind: "missing",
      impact: "workaround",
    });
    const ro = await connect({});
    expect((await ro.listTools()).tools.map((t) => t.name)).not.toContain("submit_feedback");
  });
  it("a failed report is an error, never a hint to report it", async () => {
    const c = await connect({
      feedback: async () => {
        throw new Error("store down");
      },
    });
    const r = (await c.callTool({
      name: "submit_feedback",
      arguments: { message: "something specific broke" },
    })) as any;
    expect(r.isError).toBe(true);
    expect(r.content[0].text).not.toContain("submit_feedback");
  });
  it("only an unexpected error carries the hint; a normal 'not found' does not", async () => {
    const sink = async () => ({ ref: "fb_x", status: "received" as const, merged: false, receipt: { en: "", zh: "" } });
    const down = await connect({ feedback: sink }, async () => new Response("", { status: 503 }));
    const e = (await down.callTool({
      name: "get_mcp_transparency_score",
      arguments: { server: "io.github.github/github-mcp-server" },
    })) as any;
    expect(e.isError).toBe(true);
    expect(e.content[0].text).toContain("submit_feedback");
    const up = await connect({ feedback: sink });
    const nf = (await up.callTool({
      name: "check_mcp",
      arguments: { target: "io.github.nobody/nothing-here" },
    })) as any;
    expect(JSON.stringify(nf)).not.toContain("submit_feedback");
  });
  it("counts tool, intent and outcome, and never what was looked up (a private name must not be kept)", async () => {
    const seen: Signal[] = [];
    const c = await connect({ signals: (s) => seen.push(s) });
    await c.callTool({ name: "check_mcp", arguments: { target: "io.github.nobody/nothing-here", intent: "verify" } });
    await c.callTool({ name: "check_mcp", arguments: { target: "my secret thing" } });
    expect(seen[0]).toEqual({ tool: "check_mcp", intent: "verify", outcome: "not_found", ms: expect.any(Number) });
    expect(JSON.stringify(seen)).not.toMatch(/secret|nobody/);
  });
  it("rejects an unknown intent instead of storing it", async () => {
    const c = await connect({});
    const r = (await c.callTool({ name: "check_mcp", arguments: { target: "io.github.a/b", intent: "steal" } })) as any;
    expect(r.isError).toBe(true);
  });
});

describe("npm package sink", () => {
  it("posts to the public endpoint as an agent report and surfaces its error", async () => {
    const asked: any[] = [];
    const ok = remoteSink("https://f.example/feedback", (async (u: string, i: RequestInit) => {
      asked.push([u, JSON.parse(String(i.body))]);
      return Response.json(
        { ref: "fb_aaaaaaaaaaaa", status: "received", merged: false, receipt: { en: "ok", zh: "好" } },
        { status: 201 },
      );
    }) as typeof fetch);
    expect((await ok({ message: "hello there" })).ref).toBe("fb_aaaaaaaaaaaa");
    expect(asked[0][1].source).toBe("agent");
    const bad = remoteSink("https://f.example/feedback", (async () =>
      Response.json({ error: "message is required" }, { status: 400 })) as typeof fetch);
    await expect(bad({ message: "" })).rejects.toThrow("message is required");
  });
});

describe("remote endpoint", () => {
  vi.stubGlobal("fetch", fixtures);
  const post = async (w: any, body: unknown, env: any, headers: Record<string, string> = {}) =>
    w.handle(
      new Request("https://w.example/feedback", {
        method: "POST",
        headers: { "content-type": "application/json", ...headers },
        body: typeof body === "string" ? body : JSON.stringify(body),
      }),
      env,
    );
  it("accepts a web report, answers 201 with a status URL, and shows its status", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore();
    const { db: OUTCOMES } = database();
    const res = await post(
      w,
      { source: "web", vote: "useful", reason: "decided", server: "io.github.a/b", steps: [[4, "board", 1]] },
      { FEEDBACK, OUTCOMES },
    );
    expect(res.status).toBe(201);
    const b = await res.json();
    expect(b.status_url).toBe(`https://w.example/feedback/status?ref=${b.ref}`);
    expect(res.headers.get("access-control-allow-origin")).toBe("*");
    const st = await (await w.handle(new Request(b.status_url), { FEEDBACK, OUTCOMES })).json();
    expect(st.reports[b.ref].status).toBe("received");
    expect(JSON.parse(FEEDBACK.d.get(`fb:${b.ref}`)!)).toMatchObject({ source: "web", steps: [[4, "board", 1]] });
    expect(JSON.stringify([b, st])).not.toMatch(/steps|board/);
  });
  it("refuses bad input, large bodies, GET, and answers 503 without a store", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore();
    expect((await post(w, "{", { FEEDBACK })).status).toBe(400);
    expect((await post(w, { message: "x".repeat(20_000) }, { FEEDBACK })).status).toBe(413);
    expect((await w.handle(new Request("https://w.example/feedback"), { FEEDBACK })).status).toBe(405);
    expect((await post(w, { message: "a real problem here" }, {})).status).toBe(503);
    expect((await w.handle(new Request("https://w.example/feedback/status?ref="), { FEEDBACK })).status).toBe(400);
  });
  it("limits reports per address", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore();
    const FEEDBACK_LIMITER = { limit: async () => ({ success: false }) };
    expect((await post(w, { message: "a real problem here" }, { FEEDBACK, FEEDBACK_LIMITER })).status).toBe(429);
    expect(FEEDBACK.puts()).toBe(0);
  });
  it("lists submit_feedback over MCP only when the store exists", async () => {
    const w = await import("../src/worker.js");
    const list = async (env: any) =>
      (
        await (
          await w.handle(
            new Request("https://w.example/mcp", {
              method: "POST",
              headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
              body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }),
            }),
            env,
          )
        ).json()
      ).result.tools.map((t: any) => t.name);
    expect(await list({ FEEDBACK: memStore() })).toContain("submit_feedback");
    expect(await list({})).not.toContain("submit_feedback");
  });
  it("keeps 48 half-hour batches from each of 25 isolates out of KV, including retries and missing D1", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore(),
      { db: OUTCOMES, raw } = database();
    const get = vi.spyOn(FEEDBACK, "get"),
      waits: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      vi.setSystemTime(Date.parse("2031-03-04T00:00:00Z"));
      const isolates = Array.from({ length: 25 }, () => w.signalBuffer());
      for (let slot = 0; slot < 48; slot++) {
        for (const isolate of isolates) {
          for (let i = 0; i < 80; i++) isolate.count({ tool: "check_mcp", intent: "verify", outcome: "ok", ms: 31 });
        }
        vi.setSystemTime(Date.now() + 30 * 60_000);
        for (const isolate of isolates) {
          isolate.flush({ OUTCOMES, FEEDBACK }, ctx);
          isolate.flush({ OUTCOMES, FEEDBACK }, ctx);
        }
        await Promise.all(waits.splice(0));
      }
      expect(raw.prepare("SELECT * FROM digest_counts").all()).toEqual([
        { day: "2031-03-04", category: "check_mcp|verify|ok|<50ms", n: 96000 },
      ]);
      const isolated = w.signalBuffer();
      isolated.count({ tool: "http_check", outcome: "error", ms: 399 });
      isolated.flush({ FEEDBACK }, ctx, true);
      await Promise.all(waits);
      expect(FEEDBACK.puts()).toBe(0);
      expect(get).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
      raw.close();
    }
  });
  it("counts the lookup without its target and keeps answering when D1 refuses statistics", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore(),
      { db: OUTCOMES, raw } = database();
    const waits: Promise<unknown>[] = [],
      ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    const query = () =>
      w.handle(
        new Request("https://w.example/check?target=io.github.nobody/nothing-here&intent=verify"),
        { FEEDBACK, OUTCOMES },
        ctx,
      );
    expect((await query()).status).toBe(200);
    w.flush({ FEEDBACK, OUTCOMES }, ctx, true);
    await Promise.all(waits);
    const counts = JSON.stringify(raw.prepare("SELECT * FROM digest_counts").all());
    expect(counts).toContain("http_check|verify|not_found|");
    expect(counts).not.toContain("nobody");
    raw.exec("UPDATE feedback_budget SET n=5000 WHERE kind='signals'");
    for (const down of [false, true]) {
      if (down) raw.exec("DROP TABLE feedback_budget");
      expect((await query()).status).toBe(200);
      w.flush({ FEEDBACK, OUTCOMES }, ctx, true);
      await Promise.all(waits);
      expect(JSON.stringify(raw.prepare("SELECT * FROM digest_counts").all())).toBe(counts);
    }
    expect(FEEDBACK.puts()).toBe(0);
    raw.close();
  });
  it("bounds feedback writes across independent callers and shares the last slot with MCP", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore(),
      { db: OUTCOMES, raw } = database();
    const responses = await Promise.all(
      Array.from({ length: 600 }, (_, i) =>
        post(w, { message: "a distinct feedback report number " + i }, { FEEDBACK, OUTCOMES }),
      ),
    );
    expect(responses.filter((r) => r.status === 201)).toHaveLength(200);
    expect(responses.filter((r) => r.status === 503)).toHaveLength(400);
    expect(FEEDBACK.puts()).toBe(400);
    const call = {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "submit_feedback", arguments: { message: "search is slow today" } },
    };
    const response = await w.handle(
      new Request("https://w.example/mcp", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          accept: "application/json, text/event-stream",
        },
        body: JSON.stringify(call),
      }),
      { FEEDBACK, OUTCOMES },
    );
    const { result } = await response.json();
    expect(result.isError).toBe(true);
    expect(result.content[0].text).toMatch(/00:00 UTC.*请保留/);
    expect(FEEDBACK.puts()).toBe(400);
    raw.exec("UPDATE feedback_budget SET day='2000-01-01'");
    expect((await post(w, { message: "next day feedback" }, { FEEDBACK, OUTCOMES })).status).toBe(201);
    raw.close();
  });
  it("rejects invalid batches before charging and reads repeated references only once", async () => {
    const w = await import("../src/worker.js"),
      store = memStore(),
      { db: OUTCOMES, raw } = database();
    const get = vi.fn(store.get),
      limit = vi.fn(async () => ({ success: true }));
    const check = (refs: string) =>
      w.handle(new Request("https://w.example/feedback/status?ref=" + refs), {
        FEEDBACK: { ...store, get },
        OUTCOMES,
        FEEDBACK_LIMITER: { limit },
      });
    const ref = "fb_aaaaaaaaaaaa";
    for (const bad of ["bad", ref + ",", ref + "&ref=bad", "fb_aaaaaaaaaaa0", ref + "%20"])
      expect((await check(bad)).status).toBe(400);
    const budget = raw.prepare("SELECT n FROM feedback_budget WHERE kind='status'");
    expect(budget.get()).toBeUndefined();
    expect(limit).not.toHaveBeenCalled();
    expect(get).not.toHaveBeenCalled();
    expect((await check(ref + "," + ref + "&ref=" + ref)).status).toBe(200);
    expect(budget.get()).toEqual({ n: 1 });
    expect(get).toHaveBeenCalledTimes(1);
    expect(store.puts()).toBe(0);
    raw.close();
  });
  it("limits status checks separately per address before charging the daily budget", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore(),
      { db: OUTCOMES, raw } = database();
    const counts = new Map<string, number>();
    const FEEDBACK_LIMITER = {
      limit: async ({ key }: { key: string }) => {
        const n = (counts.get(key) ?? 0) + 1;
        counts.set(key, n);
        return { success: n <= 10 };
      },
    };
    const env = { FEEDBACK, OUTCOMES, FEEDBACK_LIMITER };
    const check = (ip: string) =>
      w.handle(
        new Request("https://w.example/feedback/status?ref=fb_aaaaaaaaaaaa", { headers: { "cf-connecting-ip": ip } }),
        env,
      );
    const ip = "192.0.2.1";
    for (let i = 0; i < 10; i++) expect((await check(ip)).status).toBe(200);
    expect((await check(ip)).status).toBe(429);
    expect(raw.prepare("SELECT n FROM feedback_budget WHERE kind='status'").get()).toEqual({ n: 10 });
    expect((await check("192.0.2.2")).status).toBe(200);
    expect((await post(w, { message: "the screen went blank" }, env, { "cf-connecting-ip": ip })).status).toBe(201);
    raw.close();
  });
  it("keeps status reads available during a KV write block and stops before the daily read limit", async () => {
    const w = await import("../src/worker.js"),
      store = memStore(),
      { db: OUTCOMES, raw } = database();
    const FEEDBACK = {
      get: vi.fn(store.get),
      put: async () => {
        throw Error("quota");
      },
    };
    const env = { FEEDBACK, OUTCOMES };
    expect((await post(w, { source: "web", message: "the screen went blank" }, env)).status).toBe(503);
    const ref = "fb_aaaaaaaaaaaa";
    store.d.set("fb:" + ref, JSON.stringify({ status: "received" }));
    const get = () => w.handle(new Request("https://w.example/feedback/status?ref=" + ref), env);
    expect((await (await get()).json()).reports[ref].status).toBe("received");
    raw.exec("UPDATE feedback_budget SET n=1500 WHERE kind='status'");
    expect((await get()).status).toBe(503);
    expect(FEEDBACK.get).toHaveBeenCalledTimes(1);
    raw.close();
  });
  it("preserves receipts if only deduplication fails, and explains unavailable status", async () => {
    const w = await import("../src/worker.js"),
      store = memStore(),
      { db: OUTCOMES, raw } = database();
    const FEEDBACK: Store = {
      get: store.get,
      put: async (k, v, o) => {
        if (k.startsWith("dd:")) throw Error("quota");
        return store.put(k, v, o);
      },
    };
    const res = await post(w, { message: "a saved report" }, { FEEDBACK, OUTCOMES });
    expect(res.status).toBe(201);
    const b = await res.json();
    expect(store.d.has("fb:" + b.ref)).toBe(true);
    const down = await w.handle(new Request(b.status_url), {
      OUTCOMES,
      FEEDBACK: {
        ...FEEDBACK,
        get: async () => {
          throw Error("private");
        },
      },
    });
    expect(down.status).toBe(503);
    expect((await down.json()).error).toMatch(/reference.*编号/);
    raw.close();
  });
});

describe("agent report of a wrong check", () => {
  it("becomes wrong_data with the check, so the daily run can answer it", async () => {
    const s = memStore();
    const c = await connect({
      feedback: async (i) => {
        const r = await submit(s, i, "agent");
        if (!r.ok) throw new Error(r.error);
        return r;
      },
    });
    const r = (await c.callTool({
      name: "submit_feedback",
      arguments: { message: "LICENSE exists at the repository root", server: "io.github.a/b", check: "license" },
    })) as any;
    expect(JSON.parse(s.d.get(`fb:${r.structuredContent.ref}`)!)).toMatchObject({
      kind: "wrong_data",
      server: "io.github.a/b",
      check: "license",
      source: "agent",
    });
  });
});

describe("regressions (before launch)", () => {
  it("never keeps a lone surrogate, even after cutting to the limit", async () => {
    expect(fit("a\uD83D")).toBe("a");
    expect(fit("\uDE00b")).toBe("\uFFFDb");
    expect(fit("x😀y", 2)).toBe("x");
    const s = memStore(),
      r = await submit(s, { message: "z".repeat(1999) + "😀 tail" }, "agent");
    if (!r.ok) throw new Error();
    const kept = JSON.parse(s.d.get(`fb:${r.ref}`)!).message as string;
    expect(kept).toBe(kept.toWellFormed());
  });
  it("dedups on the whole text, not its first 300 characters", async () => {
    const s = memStore(),
      head = "a".repeat(300);
    const a = await submit(s, { message: head + " first" }, "agent"),
      b = await submit(s, { message: head + " second" }, "agent");
    expect(a.ok && b.ok && a.ref !== b.ref).toBe(true);
  });
  it("adds a reason or sentence to one's own site report instead of counting it again", async () => {
    const s = memStore(),
      now = new Date("2026-12-17T10:00:00Z");
    const v = await submit(s, { kind: "vote", vote: "useful", server: "io.github.a/b" }, "web", now);
    const w = await submit(s, { kind: "vote", vote: "useful", server: "io.github.a/b" }, "web", now);
    if (!v.ok || !w.ok) throw new Error();
    expect(v.ref).not.toBe(w.ref); // two people, two reports: a follow-up never lands on someone else's
    const m = await submit(
      s,
      { ref: v.ref, kind: "vote", vote: "useful", reason: "decided", server: "io.github.a/b" },
      "web",
      now,
    );
    const n = await submit(
      s,
      { ref: v.ref, kind: "vote", vote: "useful", message: "saved me an hour", server: "io.github.a/b" },
      "web",
      now,
    );
    expect(m.ok && n.ok && m.ref === v.ref && n.ref === v.ref).toBe(true);
    const r = JSON.parse(s.d.get(`fb:${v.ref}`)!);
    expect(r).toMatchObject({ count: 1, reason: "decided", message: "saved me an hour" });
    expect([...s.d.keys()].filter((k) => k.startsWith("fb:"))).toHaveLength(2);
    const late = await submit(
      s,
      { ref: v.ref, kind: "vote", vote: "useful", message: "later" },
      "web",
      new Date("2026-12-19T10:00:00Z"),
    );
    expect(late.ok).toBe(false);
    const agent = await submit(s, { message: "agent report one" }, "agent", now);
    if (!agent.ok) throw new Error();
    expect((await submit(s, { ref: agent.ref, message: "changed" }, "agent", now)).ok).toBe(false);
  });
  it("promises a re-check only when it can happen, and always gives agents a status link", async () => {
    const s = memStore();
    const full = await submit(s, { kind: "wrong_data", server: "io.github.a/b", check: "license" }, "agent");
    const bare = await submit(s, { kind: "wrong_data", message: "the score for my server looks off" }, "agent");
    if (!full.ok || !bare.ok) throw new Error();
    expect(full.receipt.en).toMatch(/re-read/);
    expect(full.receipt.en).toContain(STATUS_PAGE);
    expect(bare.receipt.en).not.toMatch(/re-read/);
    expect(bare.receipt.en).toContain(STATUS_PAGE);
    const web = await submit(s, { kind: "wrong_data", server: "io.github.a/b", check: "license" }, "web");
    if (!web.ok) throw new Error();
    expect(web.receipt.en).not.toContain("http");
  });
  it("the npm package scrubs before anything leaves the machine", async () => {
    let sent = "";
    const sink = remoteSink("https://x.example/feedback", (async (_u: unknown, init: { body: string }) => {
      sent = init.body;
      return new Response(
        JSON.stringify({ ref: "fb_aaaaaaaaaaaa", status: "received", merged: false, receipt: { en: "", zh: "" } }),
        { status: 201 },
      );
    }) as unknown as typeof fetch);
    await sink({ message: "fails with token=sk-live-abcdefghijklmnop and mail me a@b.co" });
    expect(sent).not.toMatch(/sk-live|a@b\.co/);
    await sink({ message: "wrong score", server: "my private repo at corp.example token=x" });
    expect(sent).not.toMatch(/corp\.example|server/);
  });
  it("the MCP tool shares the HTTP report limit", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = memStore();
    const FEEDBACK_LIMITER = { limit: async () => ({ success: false }) };
    const call = {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "submit_feedback", arguments: { message: "search is slow today" } },
    };
    const res = await w.handle(
      new Request("https://w.example/mcp", {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        body: JSON.stringify(call),
      }),
      { FEEDBACK, FEEDBACK_LIMITER } as any,
    );
    const body = (await res.json()) as any;
    expect(body.result.isError).toBe(true);
    expect(JSON.stringify(body)).toMatch(/too many reports/);
    expect([...FEEDBACK.d.keys()].filter((k) => k.startsWith("fb:"))).toHaveLength(0);
  });
  it("answers 503, not a crash, when storage refuses a write", async () => {
    const w = await import("../src/worker.js"),
      FEEDBACK = {
        ...memStore(),
        put: async () => {
          throw new Error("quota");
        },
      };
    const res = await w.handle(
      new Request("https://w.example/feedback", {
        method: "POST",
        body: JSON.stringify({ message: "something is broken" }),
      }),
      { FEEDBACK, OUTCOMES: database().db },
    );
    expect(res.status).toBe(503);
    expect((await res.json()).error).toMatch(/00:00 UTC.*请保留/);
  });
});

describe("votes on agent pages", () => {
  it("keeps an agent profile id and never a malformed one", async () => {
    const s = memStore();
    const ok = await submit(s, { kind: "vote", vote: "useful", agent: "grithgate.com" }, "web");
    const path = await submit(
      s,
      { kind: "vote", vote: "not_useful", reason: "unclear", agent: "agents.example.com/a/bot" },
      "web",
    );
    const bad = await submit(s, { kind: "vote", vote: "useful", agent: "<script>x</script>" }, "web");
    if (!ok.ok || !path.ok || !bad.ok) throw new Error();
    expect(JSON.parse(s.d.get(`fb:${ok.ref}`)!).agent).toBe("grithgate.com");
    expect(JSON.parse(s.d.get(`fb:${path.ref}`)!)).toMatchObject({
      agent: "agents.example.com/a/bot",
      reason: "unclear",
    });
    expect(JSON.parse(s.d.get(`fb:${bad.ref}`)!)).not.toHaveProperty("agent");
  });
});
