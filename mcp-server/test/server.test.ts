import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { nameToPath, ScoreClient } from "../src/data.js";

const BASE = "https://example.test/mcp";
const report = {
  name: "io.github.acme/weather", title: "Weather", kind: "package", version: "1.2.0", score: 85, coverage: 1, passed: 10, total: 12,
  status: { namespace: "pass", security: "miss", recent: "partial:7" },
  evidence: { namespace: "io.github.acme", ownership: { en: "repo owner matches", zh: "仓库归属一致" } },
  tips: [{ id: "security", gain: 5, en: "Add SECURITY.md", zh: "添加 SECURITY.md" }],
  claim: false, checked_at: "2026-12-16T00:00:00Z", rules: "1.0",
};
const files: Record<string, unknown> = {
  [`${BASE}/api/index.json`]: { fields: ["name", "title", "score", "passed", "total"], servers: [["io.github.acme/weather", "Weather", 85, 10, 12], ["io.github.b/weather-pro", "Weather Pro", null, 4, 12], ["io.github.c/db", "DB", 90, 11, 12]] },
  [`${BASE}/api/io.github.acme/weather.json`]: report,
};
const fakeFetch = async (url: string) => {
  calls.push(url);
  const body = files[url];
  return { ok: !!body, status: body ? 200 : 404, json: async () => body };
};
let calls: string[] = [];

async function connect() {
  calls = [];
  const server = createServer(new ScoreClient(BASE, fakeFetch));
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: "t", version: "0" });
  await Promise.all([server.connect(a), client.connect(b)]);
  return client;
}
const json = (r: any) => JSON.parse(r.content[0].text);

describe("synthfide-mcp 0.5", () => {
  it("lists exactly the five read-only tools", async () => {
    const c = await connect();
    const { tools } = await c.listTools();
    expect(tools.map((t) => t.name).sort()).toEqual(["compare_servers", "get_improvement_checklist", "get_mcp_transparency_score", "get_transparency_score", "search_servers"]);
    for (const t of tools) expect(t.annotations?.readOnlyHint).toBe(true);
  });

  it("searches the index and sorts by score", async () => {
    const c = await connect();
    const r = json(await c.callTool({ name: "search_servers", arguments: { query: "weather" } }));
    expect(r.results.map((x: any) => x.name)).toEqual(["io.github.acme/weather", "io.github.b/weather-pro"]);
    expect(r.results[0].page).toBe(`${BASE}/s/io.github.acme/weather/`);
  });

  it("returns a report with labels, bilingual evidence and disclaimer", async () => {
    const c = await connect();
    const r = json(await c.callTool({ name: "get_transparency_score", arguments: { name: "io.github.acme/weather", lang: "zh" } }));
    expect(r.score).toBe(85);
    expect(r.checks.find((k: any) => k.id === "security").check).toBe("有安全问题报告渠道");
    expect(r.disclaimer).toMatch(/not a security audit/);
    expect(calls).toContain(`${BASE}/api/io.github.acme/weather.json`);
  });

  it("reports unknown servers as a clear error", async () => {
    const c = await connect();
    const r: any = await c.callTool({ name: "get_transparency_score", arguments: { name: "io.github.x/nope" } });
    expect(r.isError).toBe(true);
    expect(r.content[0].text).toMatch(/search_servers/);
  });

  it("compares servers and keeps missing ones as rows", async () => {
    const c = await connect();
    const r = json(await c.callTool({ name: "compare_servers", arguments: { names: ["io.github.acme/weather", "io.github.x/nope"] } }));
    expect(r.servers[0].score).toBe(85);
    expect(r.servers[1].error).toBeTruthy();
  });

  it("gives the improvement checklist and badge markdown", async () => {
    const c = await connect();
    const r = json(await c.callTool({ name: "get_improvement_checklist", arguments: { name: "io.github.acme/weather" } }));
    expect(r.todo[0]).toMatchObject({ id: "security", gain: 5 });
    expect(r.badge_markdown).toBe(`[![Synthfide MCP Transparency Score](${BASE}/badge/io.github.acme/weather.svg)](${BASE}/s/io.github.acme/weather/)`);
  });

  it("encodes name segments but keeps slashes", () => {
    expect(nameToPath("com.example/a b")).toBe("com.example/a%20b");
  });
});
