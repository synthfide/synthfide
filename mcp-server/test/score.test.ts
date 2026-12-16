// 透明度分卡片工具：用假的 fetch，不联网。Score card tool with a fake fetch, offline.
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { describe, expect, it } from "vitest";
import { registerScoreTool, SCORE_SITE } from "../src/score.js";

const R = {
  name: "io.github.you/tool", title: "Tool", score: 88, passed: 9, total: 11, pending: 0,
  tips: [{ gain: 7, en: "Publish a release", zh: "发布一个版本" }, { gain: 5, en: "Add SECURITY.md", zh: "添加 SECURITY.md" }],
  card: { en: `${SCORE_SITE}/mcp/card/io.github.you/tool.jpg?v=1`, zh: `${SCORE_SITE}/mcp/card/io.github.you/tool.zh.jpg?v=1` },
};
const JPEG = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3]);

function fakeFetch(opts: { cardOk?: boolean } = {}) {
  return (async (url: string) => {
    const u = String(url);
    if (u === `${SCORE_SITE}/mcp/api/io.github.you/tool.json`) return new Response(JSON.stringify(R), { headers: { "content-type": "application/json" } });
    if (u.endsWith("/mcp/api/index.json")) return new Response(JSON.stringify({ servers: [["io.github.you/tool", "Tool", 88], ["io.github.a/x", "Other", 50], ["io.github.b/x", "Other two", 60]] }));
    if (u.startsWith(`${SCORE_SITE}/mcp/card/`)) return opts.cardOk === false ? new Response("", { status: 404 }) : new Response(JPEG, { headers: { "content-type": "image/jpeg" } });
    return new Response("", { status: 404 });
  }) as unknown as typeof fetch;
}

async function call(args: Record<string, unknown>, f = fakeFetch()) {
  const server = new McpServer({ name: "t", version: "0" }, { capabilities: { tools: {} } });
  registerScoreTool(server, f);
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: "c", version: "0" });
  await Promise.all([server.connect(a), client.connect(b)]);
  const res = (await client.callTool({ name: "get_mcp_transparency_score", arguments: args })) as any;
  await client.close();
  return res;
}

describe("get_mcp_transparency_score", () => {
  it("returns the card image first, then the summary", async () => {
    const r = await call({ server: "io.github.you/tool" });
    expect(r.content[0].type).toBe("image");
    expect(r.content[0].mimeType).toBe("image/jpeg");
    expect(Buffer.from(r.content[0].data, "base64")).toEqual(JPEG);
    expect(r.content[1].text).toMatch(/88\/100/);
    expect(r.content[1].text).toMatch(/12 points available/);
    expect(r.content[1].text).not.toMatch(/!\[/);
  });

  it("speaks Chinese and picks the Chinese card", async () => {
    const r = await call({ server: "io.github.you/tool", lang: "zh" });
    expect(r.content[1].text).toMatch(/还有 12 分提升空间/);
  });

  it("falls back to a Markdown image when the card cannot be fetched", async () => {
    const r = await call({ server: "io.github.you/tool" }, fakeFetch({ cardOk: false }));
    expect(r.content).toHaveLength(1);
    expect(r.content[0].text).toMatch(/!\[Score card\]\(https:\/\/synthfide\.com\/mcp\/card\/io\.github\.you\/tool\.jpg/);
  });

  it("finds a server by a search word, or lists choices", async () => {
    expect((await call({ server: "tool" })).content[0].type).toBe("image");
    expect((await call({ server: "other" })).content[0].text).toMatch(/io\.github\.a\/x\nio\.github\.b\/x/);
    expect((await call({ server: "nothing-like-this" })).content[0].text).toMatch(/No server found/);
  });

  it("rejects path tricks", async () => {
    const r = await call({ server: "../../etc/passwd" });
    expect(r.content[0].text).toMatch(/No server found/);
  });
});
