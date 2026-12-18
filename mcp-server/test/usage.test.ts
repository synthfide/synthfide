// Private usage page: callers told apart, returning networks counted without keeping them, the page shut to anyone
// without the key.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import type { Store } from "../src/feedback.js";
import { classify, clientInfoName, counted, visitor } from "../src/visits.js";
import { allowed, dashboard, render } from "../src/stats.js";

function memStore() {
  const d = new Map<string, string>(), ttl = new Map<string, number | undefined>(), exp = new Map<string, number | undefined>();
  const s: Store & { d: typeof d; ttl: typeof ttl; exp: typeof exp } = { d, ttl, exp, get: async (k) => d.get(k) ?? null, put: async (k, v, o) => { d.set(k, v); ttl.set(k, o?.expirationTtl); exp.set(k, o?.expiration); } };
  return s;
}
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
  const fresh = async () => {
    const w = await import("../src/worker.js"), waits: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p) };
    w.flush({ FEEDBACK: memStore() } as never, ctx, true); // start from an empty batch
    await Promise.all(waits);
    return { w, ctx, waits };
  };
  const run = async (reqs: Request[], env: Record<string, unknown>) => {
    const { w, ctx, waits } = await fresh();
    for (const r of reqs) await w.handle(r, env as never, ctx);
    w.flush(env as never, ctx, true);
    await Promise.all(waits);
    const store = env.FEEDBACK as ReturnType<typeof memStore>;
    const k = [...store.d.keys()].find((x) => x.startsWith("sig:"));
    const b = k ? JSON.parse(store.d.get(k)!) : null;
    return { counts: b ? b.counts : {}, vis: b ? { seen: b.seen, net: b.net, fail: b.fail } : null, exp: k && store.exp.get(k), store };
  };
  const get = (q: string, ua: string, ip = "198.51.100.7") => new Request(`https://w.example/check?target=${q}`, { headers: { "user-agent": ua, "cf-connecting-ip": ip } });
  const mcp = (body: unknown, ua = "node", ip = "198.51.100.7") => new Request("https://w.example/mcp", { method: "POST", headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "user-agent": ua, "cf-connecting-ip": ip }, body: typeof body === "string" ? body : JSON.stringify(body) });
  const INIT = (name: string) => ({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name, version: "1" } } });
  const CALL = { jsonrpc: "2.0", id: 2, method: "tools/call", params: { name: "check_mcp", arguments: { target: "io.github.nobody/x" } } };
  it("labels each call with its kind of caller and keeps networks only for real use", async () => {
    const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
    const { counts, vis, exp } = await run([
      get("io.github.nobody/a", "curl/8"), get("io.github.nobody/b", "curl/8", "198.51.100.200"), // same /24: one network
      get("io.github.nobody/c", "Googlebot/2.1", "192.0.2.1"), get("io.github.nobody/d", "Mozilla/5.0 Chrome", "192.0.2.2"),
    ], env);
    const keys = Object.keys(counts);
    expect(keys.some((k) => k.endsWith("|script") && counts[k] === 2)).toBe(true);
    expect(keys.some((k) => k.endsWith("|bot"))).toBe(true);
    expect(keys.some((k) => k.endsWith("|browser"))).toBe(true);
    expect(vis.seen).toEqual([await visitor(SECRET, "198.51.100.0/24")]); // crawler and browser not kept
    expect(vis.net).toBe("on");
    expect(JSON.stringify([counts, vis])).not.toMatch(/198\.51|192\.0|nobody/);
    const day = new Date().toISOString().slice(0, 10);
    expect(exp).toBe(Date.parse(day + "T00:00:00Z") / 1000 + 9 * 86400); // a fixed end, at most 9 days after the call
  });
  it("says when networks could not be counted, instead of counting none", async () => {
    const { vis } = await run([get("io.github.nobody/a", "curl/8")], { FEEDBACK: memStore() });
    expect(vis).toEqual({ seen: [], net: "off", fail: 0 });
  });
  it("a batch waiting to be written again never grows past the per-day limit", async () => {
    const { w, ctx, waits } = await fresh();
    const down = { get: async () => null, put: async () => { throw new Error("down"); } };
    const day = w.utcDay();
    for (let round = 0; round < 3; round++) {
      for (let i = 0; i < 4000; i++) w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, { day, client: "script", hash: (round * 4000 + i).toString(16).padStart(16, "0") });
      w.flush({ FEEDBACK: down } as never, ctx, true);
      await Promise.all(waits).catch(() => undefined);
    }
    const f = w._signals().failed!;
    expect(f.days[day].seen.size).toBe(5000);
    expect(f.days[day].netFail).toBe(7000);
    expect(f.writeFail).toBe(3);
  });
  const session = async (env: Record<string, unknown>, init: Request) => {
    const w = await import("../src/worker.js");
    return (await w.handle(init, env as never)).headers.get("mcp-session-id");
  };
  it("counts an MCP connection by the client's own name, once the server accepted it, and keeps the name for later calls", async () => {
    const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
    const sid = await session({ OUTCOME_SOURCE_SECRET: SECRET }, mcp(INIT("claude-ai")));
    expect(sid).toMatch(/^sf1\.agent:claude\.[0-9a-f]{16}$/);
    const call = mcp(CALL); call.headers.set("mcp-session-id", sid!);
    const { counts, vis } = await run([mcp(INIT("claude-ai")), call], env);
    expect(counts["mcp_initialize|-|ok|<50ms|agent:claude"]).toBe(1);
    expect(Object.keys(counts).some((k) => k.startsWith("check_mcp|") && k.endsWith("|agent:claude"))).toBe(true);
    expect(vis.seen).toHaveLength(1);
  });
  it("counts nothing for a request the server refused", async () => {
    const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
    const { counts, vis } = await run([mcp({}), mcp('{"method":"initialize"}'), mcp("initialize{")], env);
    expect(counts).toEqual({});
    expect(vis).toBeNull();
  });
  it("a crawler named at initialize stays a crawler on its later calls, and another client on the same network does not", async () => {
    const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
    const sid = await session({ OUTCOME_SOURCE_SECRET: SECRET }, mcp(INIT("glama-inspector"), "node", "203.0.113.9"));
    const bot = mcp(CALL, "node", "203.0.113.9"); bot.headers.set("mcp-session-id", sid!);
    const other = mcp(CALL, "node", "203.0.113.10"); // same network and User-Agent, no session id: its own kind
    const { counts, vis } = await run([bot, other], env);
    expect(Object.keys(counts).filter((k) => k.endsWith("|bot"))).toHaveLength(1);
    expect(Object.keys(counts).filter((k) => k.endsWith("|mcp"))).toHaveLength(1);
    expect(vis.seen).toHaveLength(1);
  });
  it("a session id that was made up or made with another key is ignored", async () => {
    const { sessionClient, sessionToken } = await import("../src/visits.js");
    const t = await sessionToken(SECRET, "bot");
    expect(await sessionClient(SECRET, t)).toBe("bot");
    expect(await sessionClient("u".repeat(40), t)).toBeNull();
    expect(await sessionClient(SECRET, t.replace("bot", "self"))).toBeNull();
    expect(await sessionClient(SECRET, "sf1.agent:claude.0000000000000000")).toBeNull();
    expect(await sessionClient(SECRET, "sf1.agent:nobody." + t.slice(-16))).toBeNull();
    expect(await sessionClient(SECRET, null)).toBeNull();
  });
  it("a browser speaking MCP is not real use", async () => {
    expect(classify("Mozilla/5.0 Chrome/130", true)).toBe("browser");
  });
  it("files each call under the day it arrived, keeps misses with their own day, and drops days past their end", async () => {
    const { w, ctx, waits } = await fresh();
    const FEEDBACK = memStore();
    const today = w.utcDay(), yday = w.utcDay(Date.now() - 86400_000), old = w.utcDay(Date.now() - 10 * 86400_000);
    w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, { day: yday, client: "script", hash: "00000000000000aa", miss: false });
    w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, { day: today, client: "script", hash: null, miss: true });
    w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, { day: old, client: "script", hash: "00000000000000bb" });
    w.flush({ FEEDBACK } as never, ctx, true);
    await Promise.all(waits);
    const sig = [...FEEDBACK.d.keys()].filter((k) => k.startsWith("sig:")).sort();
    expect(sig.map((k) => k.slice(4, 14))).toEqual([yday, today].sort());
    const get = (day: string) => JSON.parse(FEEDBACK.d.get(sig.find((k) => k.includes(day))!)!);
    expect([get(yday).fail, get(today).fail]).toEqual([0, 1]); // the miss belongs to today only
    expect(JSON.stringify([...FEEDBACK.d.values()])).not.toContain("00000000000000bb");
  });
  it("a call that arrives just before midnight is filed under that day", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      vi.setSystemTime(new Date("2031-03-04T23:59:59.900Z"));
      const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
      const slow = new Request("https://w.example/check?target=io.github.nobody/x", { headers: { "user-agent": "curl/8", "cf-connecting-ip": "198.51.100.7" } });
      const { w, ctx, waits } = await fresh();
      const p = w.handle(slow, env as never, ctx);
      vi.setSystemTime(new Date("2031-03-05T00:00:01Z"));
      await p;
      w.flush(env as never, ctx, true);
      await Promise.all(waits);
      expect([...env.FEEDBACK.d.keys()].filter((k) => k.startsWith("sig:")).map((k) => k.slice(4, 14))).toEqual(["2031-03-04"]);
    } finally { vi.useRealTimers(); }
  });
  it("a network that cannot be told apart is counted as a miss, not as no network", async () => {
    const env = { FEEDBACK: memStore(), OUTCOME_SOURCE_SECRET: SECRET };
    const { vis } = await run([new Request("https://w.example/check?target=io.github.nobody/x", { headers: { "user-agent": "curl/8" } })], env);
    expect(vis).toEqual({ seen: [], net: "on", fail: 1 });
  });
  it("a batch whose write failed is written again under the same keys", async () => {
    const { w, ctx, waits } = await fresh();
    const FEEDBACK = memStore();
    let fail = true;
    const flaky = { ...FEEDBACK, put: async (k: string, v: string, o?: { expirationTtl?: number; expiration?: number }) => { if (fail) throw new Error("down"); return FEEDBACK.put(k, v, o); } };
    w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, "script");
    w.flush({ FEEDBACK: flaky } as never, ctx, true);
    await Promise.all(waits).catch(() => undefined);
    expect(w._signals().failed).toBeTruthy();
    fail = false;
    w.count({ tool: "check_mcp", outcome: "ok", ms: 1 }, "script");
    w.flush({ FEEDBACK: flaky } as never, ctx, true);
    await Promise.all(waits);
    const sig = [...FEEDBACK.d.keys()].filter((k) => k.startsWith("sig:"));
    expect(sig).toHaveLength(1);
    const b = JSON.parse(FEEDBACK.d.get(sig[0])!);
    expect(Object.values(b.counts)).toEqual([2]);
    expect(b.write_fail).toBe(1); // the page can say a write had to be repeated
    expect(w._signals().failed).toBeUndefined();
  });
});

describe("private page", () => {
  it("opens only with the configured key", async () => {
    expect(await allowed({ STATS_KEY_SHA256: HASH }, KEY)).toBe(true);
    expect(await allowed({ STATS_KEY_SHA256: HASH.toUpperCase() }, KEY)).toBe(true);
    expect(await allowed({ STATS_KEY_SHA256: HASH }, KEY + "x")).toBe(false);
    expect(await allowed({}, KEY)).toBe(false);
    expect(await allowed({ STATS_KEY_SHA256: "" }, "")).toBe(false);
    expect(await allowed({ STATS_KEY_SHA256: createHash("sha256").update("short").digest("hex") }, "short")).toBe(false); // too short to be a key
    const w = await import("../src/worker.js");
    const env = { FEEDBACK: memStore(), STATS_KEY_SHA256: HASH };
    expect((await w.handle(new Request(`https://w.example/stats/${KEY}`), env as never)).status).toBe(200);
    for (const p of ["/stats/wrong-key-wrong-key-wrong-key", "/stats/", `/stats/${KEY}%00`, "/stats/%E0%A4%A"]) {
      const r = await w.handle(new Request("https://w.example" + p), env as never);
      expect(r.status).toBe(404);
      expect(await r.text()).not.toMatch(/使用情况|How Synthfide is used/);
    }
  });
  it("shows the numbers in Chinese or English, never caches, never indexes", async () => {
    const FEEDBACK = memStore();
    await FEEDBACK.put("dash", JSON.stringify({ updated: "2026-12-19T01:00:00Z", npm_week: 42, claimed: 3, early_held: 3, reports_by_day: { "2026-12-18": 2 },
      days: [{ day: "2026-12-18", uses: 120, by_kind: { agent: 70, script: 50, bot: 900 }, agents: { claude: 60, cursor: 10 }, connects: 12, found: 90, looked: 100, networks: 17, returning: 5 },
        { day: "2026-12-17", missing: true }] }));
    vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date("2026-12-19T06:00:00Z"));
    const zh = await dashboard({ FEEDBACK, STATS_KEY_SHA256: HASH }, KEY, null);
    vi.useRealTimers();
    expect(zh.headers.get("cache-control")).toBe("no-store");
    expect(zh.headers.get("x-robots-tag")).toContain("noindex");
    const t = await zh.text();
    for (const s of ["昨天真实使用", "120", "90%", "17", "爬虫和目录网站的自动检查", "Claude", "没有数据", "42", "3 / 500"]) expect(t).toContain(s);
    const en = await (await dashboard({ FEEDBACK, STATS_KEY_SHA256: HASH }, KEY, "en")).text();
    expect(en).toContain("Real uses yesterday");
    expect(en).not.toContain("昨天真实使用");
  });
  it("shows names from the data as text, never as markup", () => {
    const t = render({ days: [{ day: "2026-12-18", uses: 1, agents: { "<img src=x onerror=alert(1)>": 1 }, by_kind: { "<b>x</b>": 1 } }] }, true, KEY);
    expect(t).not.toContain("<img");
    expect(t).not.toContain("<b>x");
  });
  const NOW = Date.parse("2026-12-19T06:00:00Z");
  it("an update that did not run never shows an older day as yesterday", () => {
    const t = render({ days: [{ day: "2026-12-17", uses: 120, networks: 10, returning: 4, found: 1, looked: 1 }] }, true, KEY, NOW);
    const tiles = t.slice(0, t.indexOf("近 7 天谁在用"));
    expect(tiles).toContain("每日更新从 2026-12-17 之后没有运行");
    expect(tiles).toContain("没有数据");
    expect(tiles).not.toContain(">120<");
  });
  it("yesterday without data says so, and never shows an older day as yesterday", () => {
    const t = render({ days: [{ day: "2026-12-18", missing: true }, { day: "2026-12-17", uses: 120, networks: 10, returning: 4, found: 1, looked: 1 }] }, true, KEY, NOW);
    const tiles = t.slice(0, t.indexOf("近 7 天谁在用"));
    expect(tiles).toContain("没有数据");
    expect(tiles).not.toContain("120");
    expect(t).toContain("（7 天中有 1 天有数据）");
  });
  it("shows the share that came back, and an unknown as unknown", () => {
    const t = render({ days: [{ day: "2026-12-18", uses: 5, networks: 20, returning: 5, networks_partial: true, returning_partial: true }] }, true, KEY, NOW);
    expect(t).toContain("25%");
    expect(t).toContain("（不完整）");
    const tiles = t.slice(0, t.indexOf("近 7 天谁在用"));
    expect(tiles).toMatch(/<div class="v">—<\/div><div class="l">近 7 天使用回报/); // reports that could not be read are not 0
    const n = render({ days: [{ day: "2026-12-18", uses: 5, networks: null, returning: null }], reports_by_day: {} }, true, KEY, NOW);
    expect(n).toMatch(/<div class="v">—<\/div><div class="l">昨天在用的网络/);
    expect(n).toMatch(/<div class="v">0<\/div><div class="l">近 7 天使用回报/);
  });
  it("says plainly when there is nothing yet", () => {
    expect(render({}, true, KEY)).toContain("还没有数字");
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
});
