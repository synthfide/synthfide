// check_mcp and the lookup files: the same rules as mcp-score/lookup.py (shared vectors), and the answers an agent gets.
// check_mcp 与查找文件：与 lookup.py 共用测试向量；以及智能体实际拿到的回答。
import { readFileSync, existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { ScoreClient } from "../src/data.js";
import { norm, parseTarget, shard, words, type Kind } from "../src/lookup.js";

const FIX = new URL("./fixtures/", import.meta.url);
const V = JSON.parse(readFileSync(new URL("lookup_vectors.json", FIX), "utf8"));
const SMALL = JSON.parse(readFileSync(new URL("lookup_small.json", FIX), "utf8"));

function fetcher(opts: { noLookup?: boolean } = {}) {
  const calls: string[] = [];
  const f = async (url: string) => {
    calls.push(url);
    const p = new URL(url).pathname.replace(/^\/mcp\//, "");
    const m = /^api\/(find|words)\/([0-9a-f]{3})\.json$/.exec(p);
    if (m) {
      if (opts.noLookup) return new Response("", { status: 404 });
      return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
    }
    const file = new URL(decodeURIComponent(p), FIX);
    return existsSync(file) ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } }) : new Response("", { status: 404 });
  };
  return { f, calls };
}

async function connect(opts?: { noLookup?: boolean }) {
  const { f, calls } = fetcher(opts);
  const server = createServer(new ScoreClient("https://synthfide.com/mcp", f));
  const [a, b] = InMemoryTransport.createLinkedPair();
  const c = new Client({ name: "t", version: "0" });
  await Promise.all([server.connect(a), c.connect(b)]);
  const call = (name: string, args: Record<string, unknown>) => c.callTool({ name, arguments: args }) as Promise<any>;
  return { c, call, calls };
}

describe("same rules as lookup.py", () => {
  it("normalises every identifier kind the same way", () => { for (const [k, raw, want] of V.norm) expect(norm(k as Kind, raw), `${k} ${raw}`).toBe(want ?? undefined); });
  it("puts every key in the same shard", () => { for (const [k, want] of V.shard) expect(shard(k)).toBe(want); });
  it("splits words the same way", () => { for (const [t, want] of V.words) expect(words(t)).toEqual(want); });
});

describe("reading what an agent has", () => {
  const first = (s: string) => parseTarget(s).keys[0];
  it.each([
    ["io.github.github/github-mcp-server", "name:io.github.github/github-mcp-server"],
    ["npx -y @alice/pg@latest", "npm:@alice/pg"],
    ["npx @modelcontextprotocol/server-filesystem /tmp", "npm:@modelcontextprotocol/server-filesystem"],
    ["uvx mcp-server-fetch", "pypi:mcp-server-fetch"],
    ["pipx run Bob_Old==1.0", "pypi:bob-old"],
    ["docker run -i --rm -e GITHUB_PERSONAL_ACCESS_TOKEN ghcr.io/github/github-mcp-server", "oci:ghcr.io/github/github-mcp-server"],
    ["https://github.com/github/github-mcp-server", "gh:github/github-mcp-server"],
    ["github/github-mcp-server", "name:github/github-mcp-server"],
    ["https://mcp.notion.com/mcp", "url:mcp.notion.com/mcp"],
    ["`@alice/pg`", "name:@alice/pg"],
  ])("%s", (input, key) => expect(first(input)).toBe(key));
  it("tries owner/repo as a GitHub repository after the Registry name", () => expect(parseTarget("github/github-mcp-server").keys).toContain("gh:github/github-mcp-server"));
  it("never reads a Registry name as a GitHub repository", () => expect(parseTarget("io.github.alice/pg").keys).not.toContain("gh:io.github.alice/pg"));
});

describe("check_mcp", () => {
  it("is listed, read-only, with an output schema", async () => {
    const { c } = await connect();
    const t = (await c.listTools()).tools.find((x) => x.name === "check_mcp")!;
    expect(t.annotations?.readOnlyHint).toBe(true);
    expect(t.outputSchema).toBeTruthy();
  });

  it("finds a scored server from its GitHub URL and its container command", async () => {
    const { call } = await connect();
    for (const target of ["https://github.com/github/github-mcp-server", "docker run -i --rm ghcr.io/github/github-mcp-server:2.3.0"]) {
      const r = await call("check_mcp", { target });
      expect(r.structuredContent).toMatchObject({ status: "scored", name: "io.github.github/github-mcp-server", score: 95 });
      expect(r.structuredContent.summary).toMatch(/95\/100/);
    }
  });

  it("answers 'not scored yet' for a Registry server without a score, never 'not found'", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "npx -y @alice/pg" });
    expect(r.isError).toBeFalsy();
    expect(r.structuredContent).toMatchObject({ status: "unscored", name: "io.github.alice/pg", score: null, matched_by: "npm package" });
    expect(r.structuredContent.page).toBeUndefined(); // there is no page yet, so none is linked
  });

  it("says when the Registry marks a server deprecated", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "uvx bob-old" });
    expect(r.structuredContent.registry_status).toBe("deprecated");
    expect(r.structuredContent.summary).toMatch(/deprecated/);
  });

  it("lists candidates for a shared host and says how many there are", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "https://server.host.com" });
    expect(r.structuredContent.status).toBe("ambiguous");
    expect(r.structuredContent.candidates).toHaveLength(5);
    expect(r.structuredContent.summary).toMatch(/25/);
  });

  it("does not guess from unrelated words: not_found, not a list of strangers", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "totally-made-up-xyz" });
    expect(r.structuredContent.status).toBe("not_found");
    expect(r.structuredContent.candidates).toBeUndefined();
  });

  it("keeps working on exact names before the lookup files are published", async () => {
    const { call } = await connect({ noLookup: true });
    expect((await call("check_mcp", { target: "io.github.github/github-mcp-server" })).structuredContent).toMatchObject({ status: "scored", score: 95 });
    expect((await call("check_mcp", { target: "io.github.nobody/nothing" })).structuredContent.status).toBe("not_found");
  });

  it("stays short: the text answer is under 900 characters", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "io.github.github/github-mcp-server", lang: "zh" });
    expect(r.content[0].text.length).toBeLessThan(900);
    expect(r.content[0].text).toMatch(/不是安全审计/);
  });
});

describe("search_servers", () => {
  it("matches descriptions and puts the publisher's own server first", async () => {
    const { call } = await connect();
    expect((await call("search_servers", { query: "postgres database" })).structuredContent.results[0].name).toBe("io.github.alice/pg");
    expect((await call("search_servers", { query: "github" })).structuredContent.results[0].name).toBe("io.github.github/github-mcp-server");
  });
});
