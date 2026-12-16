// Every test here pins a behaviour that broke or changed once. Fixtures are real records from the score build.
// 每条测试都对应一次修过或改过的行为；fixtures 是透明度分构建产出的真实记录。
import { readFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { namePath, ScoreClient, text } from "../src/data.js";
import { summary } from "../src/tools.js";

const BASE = "https://synthfide.com/mcp";
const FIX = new URL("./fixtures/", import.meta.url);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3]);

function makeFetch(opts: { cardStatus?: number; arrayIndex?: boolean; fail?: number; cardType?: string; cardBytes?: number; noIndex?: boolean; wrongName?: boolean } = {}) {
  const calls: string[] = [];
  let failures = opts.fail ?? 0;
  const f = async (url: string) => {
    calls.push(url);
    if (failures > 0) { failures--; return new Response("", { status: 503 }); }
    if (url.includes("/card/")) return opts.cardStatus ? new Response("", { status: opts.cardStatus }) : new Response(opts.cardBytes ? new Uint8Array(opts.cardBytes) : JPEG, { headers: { "content-type": opts.cardType ?? "image/jpeg" } });
    if (opts.noIndex && url.endsWith("/index.json")) return new Response("", { status: 404 });
    const p = new URL(url).pathname.replace(/^\/mcp\//, "");
    const file = new URL(decodeURIComponent(p), FIX);
    if (!existsSync(file)) return new Response("", { status: 404 });
    let body = readFileSync(file, "utf8");
    if (opts.arrayIndex && p.endsWith("index.json")) { const j = JSON.parse(body); body = JSON.stringify(j.servers.map((r: unknown[]) => Object.fromEntries(j.fields.map((k: string, i: number) => [k, r[i]])))); }
    if (opts.wrongName && !p.endsWith("index.json")) body = body.replace(/"name": ?"[^"]+"/, '"name": "io.github.someone/else"');
    return new Response(body, { headers: { "content-type": "application/json" } });
  };
  return { f, calls };
}

async function connect(opts?: Parameters<typeof makeFetch>[0]) {
  const { f, calls } = makeFetch(opts);
  const client = new ScoreClient(BASE, f);
  const server = createServer(client);
  const [a, b] = InMemoryTransport.createLinkedPair();
  const c = new Client({ name: "t", version: "0" });
  await Promise.all([server.connect(a), c.connect(b)]);
  const call = (name: string, args: Record<string, unknown>) => c.callTool({ name, arguments: args }) as Promise<any>;
  return { c, call, calls, client };
}
const textOf = (r: any) => r.content.filter((x: any) => x.type === "text").map((x: any) => x.text).join("\n");

describe("tool surface", () => {
  it("has exactly three read-only tools", async () => {
    const { c } = await connect();
    const { tools } = await c.listTools();
    expect(tools.map((t) => t.name).sort()).toEqual(["compare_servers", "get_mcp_transparency_score", "search_servers"]);
    for (const t of tools) expect(t.annotations?.readOnlyHint).toBe(true);
  });
});

describe("score card tool", () => {
  it("returns the card image, tier and summary for an exact Registry name", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server" });
    expect(r.content[0]).toMatchObject({ type: "image", mimeType: "image/jpeg" });
    expect(textOf(r)).toContain("95/100, Gold");
    expect(textOf(r)).toContain("Early Claim label: yes.");
    expect(r.structuredContent.tier).toBe("gold");
  });

  it("uses the card URL from the JSON, with its ?v= version", async () => {
    const { call, calls } = await connect();
    await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server", lang: "zh" });
    expect(calls.some((u) => /github-mcp-server\.zh\.jpg\?v=/.test(u))).toBe(true);
  });

  it("falls back to a text link when the card image fails", async () => {
    const { call } = await connect({ cardStatus: 404 });
    const r = await call("get_mcp_transparency_score", { server: "ai.condux/mcp" });
    expect(r.content.every((x: any) => x.type === "text")).toBe(true);
    expect(textOf(r)).toMatch(/!\[Score card\]\(https:\/\/synthfide\.com\/mcp\/card\/ai\.condux\/mcp\.jpg\?v=/);
  });

  it("sends text only when the server has no card", async () => {
    const { call, calls } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.EmeroAI/emero" });
    expect(r.content).toHaveLength(1);
    expect(calls.some((u) => u.includes("/card/"))).toBe(false);
  });

  it("shows pending, not a number or tier, when coverage is below 80%", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "com.vitkilabs/vitkilabs-anvil", lang: "zh" });
    expect(textOf(r)).toContain("分数待定");
    expect(r.structuredContent.score).toBeNull();
    expect(r.structuredContent.tier).toBeNull();
  });

  it("never claims more points available than 100 minus the score (58 + tips of 43)", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "ai.nullary/nullary" });
    expect(textOf(r)).toContain("42 points available");
  });

  it("resolves a search word that matches one server, and lists choices when several match", async () => {
    const { call } = await connect();
    expect(textOf(await call("get_mcp_transparency_score", { server: "condux" }))).toContain("ai.condux/mcp: MCP Transparency Score 100/100");
    expect(textOf(await call("get_mcp_transparency_score", { server: "mcp" }))).toContain("Several servers match");
  });

  it("reads bilingual evidence in the asked language", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server", lang: "zh" });
    expect(r.structuredContent.checks.find((k: any) => k.id === "ownership").evidence).toContain("仓库所有者一致");
  });

  it("gives the current claim file format and the badge markdown", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.EmeroAI/emero" });
    expect(r.structuredContent.claim).toContain('{"servers": ["io.github.EmeroAI/emero"]}');
    expect(r.structuredContent.badge_markdown).toBe("[![Synthfide MCP Transparency Score](https://synthfide.com/mcp/badge/io.github.EmeroAI/emero.svg)](https://synthfide.com/mcp/s/io.github.EmeroAI/emero/)");
  });

  it("answers unknown names with a clear error, not a crash", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.nobody/nothing" });
    expect(textOf(r)).toMatch(/No server found|No such server/);
  });
});

describe("search and compare", () => {
  it("accepts both index formats (rows with fields, and plain objects)", async () => {
    for (const arrayIndex of [false, true]) {
      const { call } = await connect({ arrayIndex });
      const r = await call("search_servers", { query: "mcp" });
      expect(r.structuredContent.results.map((x: any) => x.name)).toEqual(["ai.condux/mcp", "io.github.github/github-mcp-server"]);
    }
  });

  it("puts an exact name first and unscored servers last", async () => {
    const { call } = await connect();
    const r = await call("search_servers", { query: "." });
    const names = r.structuredContent.results.map((x: any) => x.name);
    expect(names.at(-1)).toBe("com.vitkilabs/vitkilabs-anvil");
    const exact = await call("search_servers", { query: "ai.nullary/nullary" });
    expect(exact.structuredContent.results[0].name).toBe("ai.nullary/nullary");
  });

  it("handles Registry names that differ only by letter case (9 such pairs in real data)", async () => {
    const rows = [["io.github.ddter/roamdial", "A", 50, 1, 2], ["io.github.DDTER/roamdial", "B", 90, 1, 2]];
    const client = new ScoreClient(BASE, async () => new Response(JSON.stringify({ fields: ["name", "title", "score", "passed", "total"], servers: rows })));
    expect((await client.search("io.github.ddter/roamdial")).map((e) => e.name)).toEqual(["io.github.ddter/roamdial", "io.github.DDTER/roamdial"]);
    expect((await client.search("io.github.DDTER/roamdial")).map((e) => e.name)).toEqual(["io.github.DDTER/roamdial", "io.github.ddter/roamdial"]);
  });

  it("compares servers and keeps unknown ones as rows", async () => {
    const { call } = await connect();
    const r = await call("compare_servers", { names: ["ai.condux/mcp", "io.github.x/none"] });
    expect(r.structuredContent.servers[0]).toMatchObject({ score: 100, tier: "platinum" });
    expect(r.structuredContent.servers[1].error).toBe("not found");
  });
});

describe("speed and caching", () => {
  it("fetches each URL once per TTL, and shares one request between concurrent calls", async () => {
    const { call, calls } = await connect();
    await Promise.all([1, 2, 3].map(() => call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server" })));
    await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server" });
    expect(calls.filter((u) => u.endsWith("github-mcp-server.json"))).toHaveLength(1);
    expect(calls.filter((u) => u.includes("/card/"))).toHaveLength(1);
  });

  it("retries after a failed request instead of caching the failure", async () => {
    const { call } = await connect({ fail: 1 });
    expect((await call("search_servers", { query: "mcp" })).isError).toBe(true);
    expect((await call("search_servers", { query: "mcp" })).structuredContent.results.length).toBe(2);
  });
});

describe("names and text", () => {
  it("keeps slashes, encodes the rest, and refuses paths that could leave /api/", () => {
    expect(namePath("com.example/a b")).toBe("com.example/a%20b");
    expect(namePath("io.github.a/b/c")).toBe("io.github.a/b/c");
    for (const bad of ["a/../../x", "a/./b", "a//b", "noslash", "/a"]) expect(() => namePath(bad)).toThrow();
  });

  it("reads plain and bilingual evidence", () => {
    expect(text({ en: "E", zh: "中" }, "zh")).toBe("中");
    expect(text({ en: "E" }, "zh")).toBe("E");
    expect(text(null, "en")).toBe("");
  });

  it("summary always carries the disclaimer", () => {
    const c = new ScoreClient(BASE, async () => new Response(""));
    expect(summary(c, { name: "a/b", score: 50, passed: 1, total: 2 }, "en")).toContain("not a security audit");
  });
});

describe("process", () => {
  it("keeps stdout clean and warns on stderr about the old wallet key", () => {
    if (!existsSync(new URL("../dist/index.js", import.meta.url))) return;
    const r = spawnSync(process.execPath, [new URL("../dist/index.js", import.meta.url).pathname], { input: "", env: { ...process.env, SYNTHFIDE_PRIVATE_KEY: "0xabc" }, timeout: 10_000 });
    expect(r.stdout.toString()).toBe("");
    expect(r.stderr.toString()).toContain("SYNTHFIDE_PRIVATE_KEY is no longer used");
    expect(r.stderr.toString()).not.toContain("0xabc");
  });

  it("ships no wallet or chain code", () => {
    const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
    expect(Object.keys(pkg.dependencies).sort()).toEqual(["@modelcontextprotocol/sdk", "zod"]);
    const server = JSON.parse(readFileSync(new URL("../server.json", import.meta.url), "utf8"));
    expect(server.packages[0].environmentVariables).toBeUndefined();
    expect(server.version).toBe(pkg.version);
  });
});

describe("fixes from the GPT-6.3 review", () => {
  it("refuses a report that names another server", async () => {
    const { call } = await connect({ wrongName: true });
    const r = await call("get_mcp_transparency_score", { server: "ai.condux/mcp" });
    expect(r.isError).toBe(true);
    expect(textOf(r)).toContain("names another server");
  });

  it("only downloads cards from the score site, and passes the real image type", async () => {
    const { client } = await connect({ cardType: "image/png" });
    await expect(client.card("https://evil.example/x.jpg")).rejects.toThrow("another site");
    expect((await client.card("https://synthfide.com/mcp/card/a/b.png?v=1")).type).toBe("image/png");
  });

  it("accepts a card of exactly 2,000,000 bytes and refuses one byte more", async () => {
    expect((await (await connect({ cardBytes: 2_000_000 })).client.card("https://synthfide.com/mcp/card/a/b.jpg")).bytes.length).toBe(2_000_000);
    await expect((await connect({ cardBytes: 2_000_001 })).client.card("https://synthfide.com/mcp/card/a/b.jpg")).rejects.toThrow("too large");
  });

  it("passes a PNG card to the agent as image/png", async () => {
    const { call } = await connect({ cardType: "image/png" });
    const r = await call("get_mcp_transparency_score", { server: "ai.condux/mcp" });
    expect(r.content[0]).toMatchObject({ type: "image", mimeType: "image/png" });
  });

  it("refuses a non-image card response and still answers in text", async () => {
    const { call } = await connect({ cardType: "text/html" });
    const r = await call("get_mcp_transparency_score", { server: "ai.condux/mcp" });
    expect(r.content.every((x: any) => x.type === "text")).toBe(true);
  });

  it("does not request a missing exact name twice, even when the index still lists it", async () => {
    const calls: string[] = [];
    const client = new ScoreClient(BASE, async (u) => {
      calls.push(u);
      if (u.endsWith("/index.json")) return new Response(JSON.stringify({ fields: ["name", "title", "score", "passed", "total"], servers: [["io.github.ghost/gone", "Gone", 50, 1, 2]] }));
      return new Response("", { status: 404 });
    });
    const r = await client.resolve("io.github.ghost/gone");
    expect(r.report).toBeUndefined();
    expect(calls.filter((u) => u.endsWith("gone.json"))).toHaveLength(1);
  });

  it("says the index is unavailable instead of 'no such server' when index.json is missing", async () => {
    const { call } = await connect({ noIndex: true });
    const r = await call("search_servers", { query: "mcp" });
    expect(r.isError).toBe(true);
    expect(textOf(r)).toContain("index is not available");
  });

  it("rejects an empty or blank query instead of matching everything", async () => {
    const { call } = await connect();
    expect((await call("search_servers", { query: "   " })).isError).toBe(true);
  });

  it("never shows a single tip worth more than the points left (97 + tip of 5)", () => {
    const c = new ScoreClient(BASE, async () => new Response(""));
    const t = summary(c, { name: "a/b", score: 97, passed: 10, total: 11, tips: [{ gain: 5, en: "Add SECURITY.md", zh: "" }] }, "en");
    expect(t).toContain("3 points available: Add SECURITY.md (+3)");
  });

  it("keeps the cache bounded", async () => {
    const client = new ScoreClient(BASE, async (u) => new Response(JSON.stringify({ name: decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, "")), score: 1 })));
    for (let i = 0; i < 600; i++) await client.report(`io.github.x/n${i}`);
    expect((client as any).cache.size).toBeLessThanOrEqual(500);
  });
});

describe("data check script", () => {
  const run = (dir: string) => spawnSync(process.execPath, [new URL("../scripts/check-data.mjs", import.meta.url).pathname, dir], { encoding: "utf8", timeout: 20_000 });
  it("passes on the real-record fixtures", () => {
    const r = run(new URL("./fixtures", import.meta.url).pathname);
    expect(r.status).toBe(0);
    expect(r.stdout).toContain("server JSON checked: 5");
  });
  it("fails clearly when the index is missing", () => {
    const r = run(new URL("./fixtures/api", import.meta.url).pathname);
    expect(r.status).toBe(1);
    expect(r.stderr).toContain("I0 index.json is readable");
  });
});
