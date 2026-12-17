// Feedback: every channel shares one store; reports are scrubbed, merged per day, never change a score,
// and get an honest receipt and a status the reporter can follow.
// 反馈：所有渠道共用一个存储；去除密钥和个人信息、按天合并、绝不改分；回执如实，状态可查。
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { clean, publicIdentifier, remoteSink, scrub, status, submit, type Signal, type Store } from "../src/feedback.js";
import { createServer } from "../src/server.js";
import { ScoreClient } from "../src/data.js";
import { outcomeOf } from "../src/tools.js";

function memStore() {
  const d = new Map<string, string>(), ttl = new Map<string, number | undefined>(); let puts = 0;
  const s: Store & { d: typeof d; ttl: typeof ttl; puts: () => number } = {
    d, ttl, puts: () => puts,
    get: async (k) => d.get(k) ?? null,
    put: async (k, v, o) => { puts++; d.set(k, v); ttl.set(k, o?.expirationTtl); },
  };
  return s;
}
const FIX = new URL("./fixtures/", import.meta.url);
const fixtures = async (url: string) => {
  const p = new URL(url).pathname.replace(/^\/mcp\//, ""), file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file) ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } }) : new Response("", { status: 404 });
};

describe("scrub", () => {
  it("removes keys, tokens, e-mail, phone numbers, URL credentials and query strings", () => {
    const s = scrub("key sk-abcdefghijklmnopqrstuv and ghp_abcdefghijklmnopqrstuvwxyz0123 mail me a.b@example.com or +86 138 0013 8000 / 13800138000 https://u:p@x.io/a?token=1 password=hunter2 Bearer abc.def");
    for (const bad of ["sk-abc", "ghp_", "a.b@example.com", "138 0013", "13800138000", "u:p@", "token=1", "hunter2", "abc.def"]) expect(s).not.toContain(bad);
    expect(s).toContain("https://x.io/a");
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
    expect(clean({ kind: "add_request", target: "npx -y @scope/pkg" }, "web")).toMatchObject({ ok: true, fields: { target: "@scope/pkg" } });
    expect(clean({ kind: "wrong_data", server: "io.github.a/b", check: "license", check_status: "miss" }, "web").ok).toBe(true);
  });
  it("keeps only valid fields", () => {
    const r = clean({ message: "ok then it broke", server: "../../etc", check: "__proto__", check_status: "x", page: "https://evil.example/a?b", tool: "DROP TABLE", kind: "vote" as never }, "agent");
    expect(r.ok).toBe(true);
    if (r.ok) { expect(r.fields).not.toHaveProperty("server"); expect(r.fields).not.toHaveProperty("check"); expect(r.fields).not.toHaveProperty("page"); expect(r.fields).not.toHaveProperty("tool"); expect(r.fields.kind).toBe("other"); }
  });
  it("keeps the page path on synthfide.com only, without the query", () => {
    const r = clean({ message: "slow page here", page: "https://synthfide.com/mcp/s/a/b/?q=secret" }, "web");
    expect(r.ok && r.fields.page).toBe("/mcp/s/a/b/");
  });
  it("never echoes a pasted command's secrets in a request to add", () => {
    const r = clean({ kind: "add_request", target: "docker run -e TOKEN=abc123 ghcr.io/x/y" }, "web");
    expect(JSON.stringify(r)).not.toContain("abc123");
  });
  it("refuses an oversized message instead of storing it", () => expect(clean({ message: "x".repeat(5000) }, "web").ok).toBe(false));
});

describe("submit and status", () => {
  it("stores a report with a 30-day expiry and returns a receipt and a reference", async () => {
    const s = memStore();
    const r = await submit(s, { message: "compare_servers should show weekly change" , kind: "idea" }, "agent", new Date("2026-12-17T10:00:00Z"));
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.ref).toMatch(/^fb_[a-z2-9]{12}$/);
    expect(r.receipt.en).toContain(r.ref);
    expect(s.ttl.get(`fb:${r.ref}`)).toBe(30 * 86400);
    expect(await status(s, [r.ref, "fb_zzzzzzzzzzzz", "bad"])).toEqual({ [r.ref]: { status: "received", updated: "2026-12-17T10:00:00.000Z" }, fb_zzzzzzzzzzzz: { status: "unknown" } });
  });
  it("merges the same report on the same day and counts it", async () => {
    const s = memStore(), day = new Date("2026-12-17T10:00:00Z");
    const a = await submit(s, { message: "Search ignores publisher names" }, "agent", day);
    const b = await submit(s, { message: "search  IGNORES publisher names" }, "web", day);
    expect(a.ok && b.ok).toBe(true);
    if (!a.ok || !b.ok) return;
    expect(b.ref).toBe(a.ref); expect(b.merged).toBe(true);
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
  it("count only public-looking identifiers as 'not found', never free text", () => {
    expect(publicIdentifier("io.github.a/b")).toBe("io.github.a/b");
    expect(publicIdentifier("@scope/pkg")).toBe("@scope/pkg");
    expect(publicIdentifier("https://github.com/a/b")).toBe("https://github.com/a/b");
    expect(publicIdentifier("my secret project")).toBeUndefined();
    expect(publicIdentifier("https://internal.corp/mcp?key=1")).toBeUndefined();
    expect(publicIdentifier("npx -y foo")).toBeUndefined();
  });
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
    const c = await connect({ feedback: async (i) => { const r = await submit(s, i, "agent"); if (!r.ok) throw new Error(r.error); return r; } });
    const tools = (await c.listTools()).tools;
    const fb = tools.find((t) => t.name === "submit_feedback")!;
    expect(fb.annotations).toMatchObject({ readOnlyHint: false, destructiveHint: false });
    for (const t of tools.filter((t) => t.name !== "submit_feedback")) { expect(t.annotations?.readOnlyHint).toBe(true); expect(t.inputSchema.properties).toHaveProperty("intent"); }
    const r = await c.callTool({ name: "submit_feedback", arguments: { message: "check_agent should accept a bare domain with a path", kind: "missing", impact: "workaround" } }) as any;
    expect(r.structuredContent.ref).toMatch(/^fb_/);
    expect(JSON.parse(s.d.get(`fb:${r.structuredContent.ref}`)!)).toMatchObject({ source: "agent", kind: "missing", impact: "workaround" });
    const ro = await connect({});
    expect((await ro.listTools()).tools.map((t) => t.name)).not.toContain("submit_feedback");
  });
  it("a failed report is an error, never a hint to report it", async () => {
    const c = await connect({ feedback: async () => { throw new Error("store down"); } });
    const r = await c.callTool({ name: "submit_feedback", arguments: { message: "something specific broke" } }) as any;
    expect(r.isError).toBe(true);
    expect(r.content[0].text).not.toContain("submit_feedback");
  });
  it("only an unexpected error carries the hint; a normal 'not found' does not", async () => {
    const sink = async () => ({ ref: "fb_x", status: "received" as const, merged: false, receipt: { en: "", zh: "" } });
    const down = await connect({ feedback: sink }, async () => new Response("", { status: 503 }));
    const e = await down.callTool({ name: "get_mcp_transparency_score", arguments: { server: "io.github.github/github-mcp-server" } }) as any;
    expect(e.isError).toBe(true);
    expect(e.content[0].text).toContain("submit_feedback");
    const up = await connect({ feedback: sink });
    const nf = await up.callTool({ name: "check_mcp", arguments: { target: "io.github.nobody/nothing-here" } }) as any;
    expect(JSON.stringify(nf)).not.toContain("submit_feedback");
  });
  it("counts tool, intent and outcome, with not-found names only when they look public", async () => {
    const seen: Signal[] = [];
    const c = await connect({ signals: (s) => seen.push(s) });
    await c.callTool({ name: "check_mcp", arguments: { target: "io.github.nobody/nothing-here", intent: "verify" } });
    await c.callTool({ name: "check_mcp", arguments: { target: "my secret thing" } });
    expect(seen[0]).toMatchObject({ tool: "check_mcp", intent: "verify", outcome: "not_found", missing: "io.github.nobody/nothing-here" });
    expect(seen[1]).not.toHaveProperty("missing");
    expect(JSON.stringify(seen)).not.toContain("secret");
  });
  it("rejects an unknown intent instead of storing it", async () => {
    const c = await connect({});
    const r = await c.callTool({ name: "check_mcp", arguments: { target: "io.github.a/b", intent: "steal" } }) as any;
    expect(r.isError).toBe(true);
  });
});

describe("npm package sink", () => {
  it("posts to the public endpoint as an agent report and surfaces its error", async () => {
    const asked: any[] = [];
    const ok = remoteSink("https://f.example/feedback", (async (u: string, i: RequestInit) => { asked.push([u, JSON.parse(String(i.body))]); return Response.json({ ref: "fb_aaaaaaaaaaaa", status: "received", merged: false, receipt: { en: "ok", zh: "好" } }, { status: 201 }); }) as typeof fetch);
    expect((await ok({ message: "hello there" })).ref).toBe("fb_aaaaaaaaaaaa");
    expect(asked[0][1].source).toBe("agent");
    const bad = remoteSink("https://f.example/feedback", (async () => Response.json({ error: "message is required" }, { status: 400 })) as typeof fetch);
    await expect(bad({ message: "" })).rejects.toThrow("message is required");
  });
});

describe("remote endpoint", () => {
  vi.stubGlobal("fetch", fixtures);
  const post = async (w: any, body: unknown, env: any, headers: Record<string, string> = {}) => w.handle(new Request("https://w.example/feedback", { method: "POST", headers: { "content-type": "application/json", ...headers }, body: typeof body === "string" ? body : JSON.stringify(body) }), env);
  it("accepts a web report, answers 201 with a status URL, and shows its status", async () => {
    const w = await import("../src/worker.js"), FEEDBACK = memStore();
    const res = await post(w, { source: "web", vote: "useful", reason: "decided", server: "io.github.a/b" }, { FEEDBACK });
    expect(res.status).toBe(201);
    const b = await res.json();
    expect(b.status_url).toBe(`https://w.example/feedback/status?ref=${b.ref}`);
    expect(res.headers.get("access-control-allow-origin")).toBe("*");
    const st = await (await w.handle(new Request(b.status_url), { FEEDBACK })).json();
    expect(st.reports[b.ref].status).toBe("received");
    expect(JSON.parse(FEEDBACK.d.get(`fb:${b.ref}`)!).source).toBe("web");
  });
  it("refuses bad input, large bodies, GET, and answers 503 without a store", async () => {
    const w = await import("../src/worker.js"), FEEDBACK = memStore();
    expect((await post(w, "{", { FEEDBACK })).status).toBe(400);
    expect((await post(w, { message: "x".repeat(20_000) }, { FEEDBACK })).status).toBe(413);
    expect((await w.handle(new Request("https://w.example/feedback"), { FEEDBACK })).status).toBe(405);
    expect((await post(w, { message: "a real problem here" }, {})).status).toBe(503);
    expect((await w.handle(new Request("https://w.example/feedback/status?ref="), { FEEDBACK })).status).toBe(400);
  });
  it("limits reports per address", async () => {
    const w = await import("../src/worker.js"), FEEDBACK = memStore();
    const FEEDBACK_LIMITER = { limit: async () => ({ success: false }) };
    expect((await post(w, { message: "a real problem here" }, { FEEDBACK, FEEDBACK_LIMITER })).status).toBe(429);
    expect(FEEDBACK.puts()).toBe(0);
  });
  it("lists submit_feedback over MCP only when the store exists", async () => {
    const w = await import("../src/worker.js");
    const list = async (env: any) => (await (await w.handle(new Request("https://w.example/mcp", { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }) }), env)).json()).result.tools.map((t: any) => t.name);
    expect(await list({ FEEDBACK: memStore() })).toContain("submit_feedback");
    expect(await list({})).not.toContain("submit_feedback");
  });
  it("batches usage counts and writes at most one batch per isolate per half hour", async () => {
    const w = await import("../src/worker.js"), FEEDBACK = memStore(), waits: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    await w.handle(new Request("https://w.example/check?target=io.github.nobody/nothing-here&intent=verify"), { FEEDBACK }, ctx);
    w.flush({ FEEDBACK }, ctx, true);
    await Promise.all(waits);
    const keys = [...FEEDBACK.d.keys()].filter((k) => k.startsWith("sig:"));
    expect(keys).toHaveLength(1);
    const b = JSON.parse(FEEDBACK.d.get(keys[0])!);
    expect(Object.keys(b.counts)[0]).toMatch(/^http_check\|verify\|not_found\|/);
    expect(b.missing).toEqual({ "io.github.nobody/nothing-here": 1 });
    await w.handle(new Request("https://w.example/check?target=io.github.nobody/again"), { FEEDBACK }, ctx);
    expect([...FEEDBACK.d.keys()].filter((k) => k.startsWith("sig:"))).toHaveLength(1); // not again within 30 minutes
  });
});

describe("agent report of a wrong check", () => {
  it("becomes wrong_data with the check, so the daily run can answer it", async () => {
    const s = memStore();
    const c = await connect({ feedback: async (i) => { const r = await submit(s, i, "agent"); if (!r.ok) throw new Error(r.error); return r; } });
    const r = await c.callTool({ name: "submit_feedback", arguments: { message: "LICENSE exists at the repository root", server: "io.github.a/b", check: "license" } }) as any;
    expect(JSON.parse(s.d.get(`fb:${r.structuredContent.ref}`)!)).toMatchObject({ kind: "wrong_data", server: "io.github.a/b", check: "license", source: "agent" });
  });
});
