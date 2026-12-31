// The remote endpoint: MCP over Streamable HTTP and plain GET, answered by the same code as the npm package.
// 远程入口：Streamable HTTP 上的 MCP 和普通 GET，与 npm 包同一套代码。
import { readFileSync, existsSync } from "node:fs";
import { home, knownQueries, tick } from "../../tests/home-fixture.mjs";
import { beforeEach, describe, expect, it, vi } from "vitest";

const FIX = new URL("./fixtures/", import.meta.url);
const SMALL = JSON.parse(readFileSync(new URL("lookup_small.json", FIX), "utf8"));
const seen: unknown[] = [];
let noLookup = false; // as before the lookup files are published
vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
  seen.push((init as any)?.cf);
  const p = new URL(url).pathname.replace(/^\/(mcp\/)?/, "");
  const m = /^\/?(?:api|data)\/(find|words)\/([0-9a-f]{3})\.json$/.exec(p);
  if (m && noLookup) return new Response("", { status: 404 });
  if (m) return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
  const file = new URL(decodeURIComponent(p), FIX);
  return existsSync(file)
    ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } })
    : new Response("", { status: 404 });
});
const { handle } = await import("../src/worker.js");
const H = "https://w.example";
const rpc = (body: unknown) =>
  handle(
    new Request(`${H}/mcp`, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
      body: JSON.stringify(body),
    }),
  );

describe("remote MCP", () => {
  beforeEach(() => {
    seen.length = 0;
  });
  it("initializes without a session and lists the six tools", async () => {
    const init = await rpc({
      jsonrpc: "2.0",
      id: 1,
      method: "initialize",
      params: { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "t", version: "0" } },
    });
    expect(init.status).toBe(200);
    expect(init.headers.get("access-control-allow-origin")).toBe("*");
    expect((await init.json()).result.serverInfo.name).toBe("synthfide-mcp");
    const list = await (await rpc({ jsonrpc: "2.0", id: 2, method: "tools/list" })).json();
    expect(list.result.tools.map((t: any) => t.name).sort()).toEqual([
      "check_agent",
      "check_mcp",
      "compare_servers",
      "find_tool",
      "get_mcp_transparency_score",
      "search_servers",
    ]);
  });
  it("answers check_mcp in one stateless call, through the edge cache", async () => {
    const r = await (
      await rpc({
        jsonrpc: "2.0",
        id: 3,
        method: "tools/call",
        params: { name: "check_mcp", arguments: { target: "https://github.com/github/github-mcp-server" } },
      })
    ).json();
    expect(r.result.structuredContent).toMatchObject({ status: "scored", score: 95 });
    expect(seen).toContainEqual({ cacheTtl: 600, cacheEverything: true });
  });
});

describe("lookup files from the Worker's own static assets", () => {
  it("reads find/ and words/ through the ASSETS binding, never over the network", async () => {
    const asked: string[] = [];
    const ASSETS = {
      fetch: async (r: Request) => {
        asked.push(new URL(r.url).pathname);
        const m = /^\/data\/(find|words)\/([0-9a-f]{3})\.json$/.exec(new URL(r.url).pathname)!;
        return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
      },
    };
    vi.resetModules();
    const w = await import("../src/worker.js");
    const r = await (await w.handle(new Request(`${H}/check?target=uvx%20bob-old`), { ASSETS })).json();
    expect(r).toMatchObject({ status: "unscored", name: "io.github.bob/old" });
    expect(asked.every((p) => p.startsWith("/data/"))).toBe(true);
    expect(seen.filter((x) => x === undefined)).toHaveLength(0);
  });
});

describe("a server registered after the lookup files were built", () => {
  const name = "com.example.fresh/tool";
  async function open(registry: (url: string) => Response | Promise<Response>) {
    const asked: string[] = [];
    vi.resetModules();
    const w = await import("../src/worker.js");
    const before = globalThis.fetch;
    globalThis.fetch = (async (u: any, init: any) => {
      const url = String(u?.url ?? u);
      if (!url.startsWith("https://registry.modelcontextprotocol.io/")) return before(u, init);
      asked.push(url);
      return registry(url);
    }) as typeof fetch;
    const ASSETS = {
      fetch: async (r: Request) => {
        const p = new URL(r.url).pathname,
          m = /^\/data\/(find|words)\/([0-9a-f]{3})\.json$/.exec(p);
        if (m) return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
        return p.endsWith("/psl.json")
          ? Response.json({ rules: ["com", "net", "org", "app", "dev", "io"], wild: [], exc: [] })
          : new Response("", { status: 404 });
      },
    };
    const check = async (target: string) =>
      (
        await w.handle(new Request(`${H}/check`, { method: "POST", body: JSON.stringify({ target }) }), { ASSETS })
      ).json() as Promise<any>;
    return {
      asked,
      check,
      done: () => {
        globalThis.fetch = before;
      },
    };
  }
  const entry = (n: string, status = "active") =>
    Response.json({
      server: {
        name: n,
        title: "Fresh",
        description: " A  new\ntool ",
        remotes: [{ type: "streamable-http", url: "https://fresh.example.com/mcp" }],
      },
      _meta: { "io.modelcontextprotocol.registry/official": { status } },
    });

  it("is found at once by its full name, without a score", async () => {
    const t = await open(() => entry(name));
    try {
      expect(await t.check(name)).toMatchObject({
        status: "unscored",
        name,
        title: "Fresh",
        description: "A new tool",
        registry_status: "active",
        score: null,
        verdict_level: "wait",
      });
      expect(t.asked).toEqual([
        "https://registry.modelcontextprotocol.io/v0.1/servers/com.example.fresh%2Ftool/versions/latest",
      ]);
    } finally {
      t.done();
    }
  });
  it("says when the Registry has taken it off the list", async () => {
    const t = await open(() => entry(name, "deleted"));
    try {
      expect((await t.check(name)).verdict_level).toBe("stop");
    } finally {
      t.done();
    }
  });
  it.each([
    ["the Registry has none", () => new Response("", { status: 404 })],
    ["the Registry fails", () => new Response("", { status: 500 })],
    ["the Registry is unreachable", () => Promise.reject(new Error("down"))],
    ["the Registry names another server", () => entry("com.example.other/tool")],
    ["the answer has no status", () => Response.json({ server: { name } })],
  ])("keeps the usual answer when %s", async (_, reply) => {
    const t = await open(reply);
    try {
      expect((await t.check(name)).status).toBe("not_found");
      expect(t.asked).toHaveLength(1);
    } finally {
      t.done();
    }
  });
  it.each([
    "api.example.com/private",
    "app.example.com/private",
    "app.example.dev/private",
    "com.example.com/tool",
    "io.github.com/private",
    "https://fresh.example.com/x",
    "npx com.example.fresh/tool",
    "someone/project",
    "fresh tool",
    name + "/extra",
  ])("never sends %s to the Registry", async (target) => {
    const t = await open(() => entry(target));
    try {
      await t.check(target);
      expect(t.asked).toEqual([]);
    } finally {
      t.done();
    }
  });
  it("never gives a server whose name differs only by case in its place", async () => {
    const t = await open(() => entry("com.notion/MCP"));
    try {
      expect(await t.check("com.notion/MCP")).toMatchObject({
        status: "unscored",
        name: "com.notion/MCP",
        title: "Fresh",
      });
      expect(t.asked).toHaveLength(1);
    } finally {
      t.done();
    }
  });
  it("asks the user to confirm another spelling when the name could not be looked up", async () => {
    const twin = "com.example.com/Tool",
      key = "name:com.example.com/tool",
      { shard } = await import("../src/lookup.js");
    const shards = SMALL.find,
      at = shard(key),
      before = shards[at];
    shards[at] = {
      k: { ...before?.k, [key]: [twin] },
      s: { ...before?.s, [twin]: ["Other", 90, true, "remote", "active", null, ""] },
    };
    const t = await open(() => entry("com.example.com/tool"));
    try {
      const r = await t.check("com.example.com/tool");
      expect(r).toMatchObject({ status: "ambiguous", score: null, candidates: [{ name: twin }] });
      expect(t.asked).toEqual([]);
    } finally {
      t.done();
      shards[at] = before;
    }
  });
  it("finds a new server under a GitHub name", async () => {
    const t = await open(() => entry("io.github.someone/tool"));
    try {
      expect(await t.check("io.github.someone/tool")).toMatchObject({
        status: "unscored",
        name: "io.github.someone/tool",
      });
    } finally {
      t.done();
    }
  });
  it("does not ask for a server the files already have", async () => {
    const t = await open(() => entry(name));
    try {
      expect((await t.check("com.notion/mcp")).name).toBe("com.notion/mcp");
      expect(t.asked).toEqual([]);
    } finally {
      t.done();
    }
  });
});

describe("cold install lookups", () => {
  it.each([46, 9, 11])("asks for fewer packages before reading any data for %i targets", async (count) => {
    const target = "npm install fetch " + Array.from({ length: count - 1 }, (_, i) => "pkg" + i).join(" ");
    for (const lang of ["en", "zh"]) {
      vi.resetModules();
      const worker = await import("../src/worker.js");
      seen.length = 0;
      const response = await worker.handle(
        new Request(H + "/check", { method: "POST", body: JSON.stringify({ target, lang }) }),
      );
      expect(response.status).toBe(200);
      expect(seen).toHaveLength(0);
      const data = await response.json();
      expect(data).toMatchObject({ status: "ambiguous", verdict_level: "pick" });
      expect(data.verdict).toMatch(lang === "zh" ? /一次.*8 个包/ : /8 packages at a time/);
      expect(data.summary).toBe(data.verdict);
      const page = home({ check: data }, lang);
      await page.type(target, true);
      expect(page.hv.textContent).toBe(data.verdict);
    }
  });

  for (const lang of ["en", "zh"]) {
    for (const option of ["--loglevel warn", "--loglevel=warn"]) {
      it.each([8, 9])(`${lang} counts packages with ${option} for %i targets`, async (count) => {
        const target = "npm install " + option + " fetch a b c d e f @alice/pg" + (count === 9 ? " extra" : "");
        vi.resetModules();
        const worker = await import("../src/worker.js");
        seen.length = 0;
        let reply!: (data: unknown) => void;
        const check = new Promise((resolve) => {
          reply = resolve;
        });
        const page = home({ check }, lang);
        await page.type(target, true);
        expect(page.calls).toHaveLength(1);
        const [url, init] = page.calls[0];
        expect(JSON.parse(init.body)).toEqual({ target, lang, intent: "verify" });
        const response = await worker.handle(new Request(url, init));
        expect(response.status).toBe(200);
        const data = await response.json();
        expect(data.status).toBe("ambiguous");
        reply(data);
        await tick();
        if (count === 8) {
          expect(data.candidates?.map((c: { name: string }) => c.name)).toEqual([
            "io.github.npmside/fetch",
            "io.github.alice/pg",
          ]);
          for (const candidate of data.candidates) expect(page.hv.textContent).toContain(candidate.name);
          expect(seen.length).toBeGreaterThan(0);
          expect(seen.length).toBeLessThanOrEqual(worker.MAX_READS);
        } else {
          expect(page.hv.textContent).toBe(data.verdict);
          expect(seen).toHaveLength(0);
          expect(data.verdict).toMatch(lang === "zh" ? /一次.*8 个包/ : /8 packages at a time/);
        }
      });
    }
  }

  it("matches the first and eighth packages with room for candidate details", async () => {
    vi.resetModules();
    const worker = await import("../src/worker.js");
    seen.length = 0;
    const target = "npm install fetch a b c d e f @alice/pg";
    const response = await worker.handle(
      new Request(H + "/check", { method: "POST", body: JSON.stringify({ target }) }),
    );
    expect(response.status).toBe(200);
    const data = await response.json();
    expect(data.candidates.map((c: { name: string }) => c.name)).toEqual([
      "io.github.npmside/fetch",
      "io.github.alice/pg",
    ]);
    expect(seen.length).toBeGreaterThan(0);
    expect(seen.length).toBeLessThanOrEqual(worker.MAX_READS);
  });
});

describe("home form through POST /check", () => {
  const servers = Object.values(SMALL.find).flatMap((shard: any) =>
    Object.entries(shard.s).map(([name, facts]: [string, any]) => [name, facts[0]]),
  );
  const index = JSON.parse(readFileSync(new URL("api/index.json", FIX), "utf8"));
  it.each([...knownQueries, ["bob.old", "io.github.bob/old", "PyPI package"]])(
    "%s resolves to %s",
    async (target, name, matched_by) => {
      for (const lang of ["en", "zh"]) {
        let reply!: (data: unknown) => void;
        const check = new Promise((resolve) => {
          reply = resolve;
        });
        const page = home({ servers: target === "bob.old" ? index.servers : servers, check }, lang);
        await page.type(target, true);
        const posts = page.calls.filter(([url]: [string]) => url.endsWith("/check"));
        expect(posts).toHaveLength(1);
        const [url, init] = posts[0];
        expect(init.method).toBe("POST");
        expect(JSON.parse(init.body)).toEqual({ target, lang, intent: "verify" });
        const response = await handle(new Request(url, init));
        expect(response.status).toBe(200);
        const data = await response.json();
        expect(data).toMatchObject({
          status: matched_by === "GitHub repository" || matched_by === "container image" ? "scored" : "unscored",
          name,
          matched_by,
        });
        reply(data);
        await tick();
        expect(page.hv.textContent).toContain(name);
        if (target === "bob.old") {
          expect(data).toMatchObject({ registry_status: "deprecated", verdict_level: "stop" });
          expect(page.hv.textContent).toContain(lang === "en" ? "Better not to install" : "不建议装");
        }
      }
    },
  );
  it.each([
    [
      'npx @alice/pg --urls="https://example.org/mcp,https://example.org/abcd-efgh-ijkl-mnop-qrst"',
      ["io.github.alice/pg"],
    ],
    [
      'npx @alice/pg --urls="https://example.org/mcp,https://github.com/github/github-mcp-server#readme"',
      ["io.github.alice/pg"],
    ],
    [
      'npx @alice/pg --urls="[https://example.org/mcp,https://example.org/abcd-efgh-ijkl-mnop-qrst]"',
      ["io.github.alice/pg"],
    ],
    [
      'npx @alice/pg --urls="(https://example.org/mcp,https://github.com/github/github-mcp-server#readme)"',
      ["io.github.alice/pg"],
    ],
    ["pnpm add -w fetch @alice/pg", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["pnpm add fetch @alice/pg --workspace-root", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["npm install one two three four fetch five", ["io.github.npmside/fetch"]],
    ["npm install one two three four five fetch", ["io.github.npmside/fetch"]],
    ["npm install fetch one two three four @alice/pg", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["pip3 install one two three four five bob-old", ["io.github.bob/old"]],
  ])("%s keeps all matching packages as choices", async (target, names) => {
    for (const lang of ["en", "zh"]) {
      const page = home({}, lang);
      await page.type(target, true);
      expect(page.calls).toHaveLength(1);
      const [url, init] = page.calls[0];
      expect(init.method).toBe("POST");
      expect(JSON.parse(init.body)).toEqual({ target, lang, intent: "verify" });
      const data = await (await handle(new Request(url, init))).json();
      expect(data.status).toBe("ambiguous");
      expect(data.candidates.map((c: { name: string }) => c.name)).toEqual(names);
    }
  });
  it.each([
    ["npm install --dev fetch @alice/pg", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["npm install fetch @alice/pg --dev", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["npm install fetch @alice/pg", ["io.github.npmside/fetch", "io.github.alice/pg"]],
    ["pnpm add missing @alice/pg", ["io.github.alice/pg"]],
    ["pip install bob-old fetch", ["io.github.bob/old", "io.github.pyside/fetch"]],
    ["yarn global add fetch --unknown=demo", ["io.github.npmside/fetch"]],
    ["npm i --unknown value @alice/pg", ["io.github.alice/pg"]],
    ["pip3 install --index-url https://example.test bob-old", ["io.github.bob/old"]],
    ["pip install fetch --unknown value", ["io.github.pyside/fetch"]],
    ['pip install "fetch bob-old"', ["io.github.pyside/fetch"]],
    ["pip3 install --proxy fetch bob-old", ["io.github.bob/old"]],
    ["npm install --prefix fetch @alice/pg", ["io.github.alice/pg"]],
    ["npm i --unknown fetch", ["io.github.npmside/fetch"]],
    ["npm i -- fetch missing", ["io.github.npmside/fetch"]],
  ])("%s requires confirmation", async (target, names) => {
    const response = await handle(new Request(H + "/check", { method: "POST", body: JSON.stringify({ target }) }));
    const data = await response.json();
    expect(data.status).toBe("ambiguous");
    expect(data.name).toBeUndefined();
    expect(data.candidates.map((c: { name: string }) => c.name)).toEqual(names);
  });
});

describe("plain HTTP", () => {
  it("GET /check works with anything an agent has", async () => {
    const r = await handle(new Request(`${H}/check?target=${encodeURIComponent("npx -y @alice/pg")}`));
    expect(r.status).toBe(200);
    expect(await r.json()).toMatchObject({ status: "unscored", name: "io.github.alice/pg" });
  });
  it("POST /check takes the target in the body (a pasted command never sits in an address) and answers in the asked language", async () => {
    const post = (body: string) =>
      handle(new Request(`${H}/check`, { method: "POST", headers: { "content-type": "text/plain" }, body }));
    const r = await post(JSON.stringify({ target: "npx -y @alice/pg", lang: "zh", intent: "verify" }));
    expect(r.status).toBe(200);
    const d = await r.json();
    expect(d).toMatchObject({ status: "unscored", name: "io.github.alice/pg" });
    expect(d.verdict).toMatch(/[\u4e00-\u9fff]/);
    const k = await (await post(JSON.stringify({ target: "npx -y @alice/pg --token TEST_ONLY" }))).json();
    expect(k.candidates.map((c: { name: string }) => c.name)).toContain("io.github.alice/pg");
    expect(JSON.stringify(k)).not.toContain("TEST_ONLY"); // the answer never repeats what was pasted around the package
    for (const bad of ["not json", "[]", "null", JSON.stringify({ target: "x" })])
      expect((await post(bad)).status).toBe(400);
    expect((await handle(new Request(`${H}/search?q=x`, { method: "POST", body: "{}" }))).status).toBe(405);
  });
  it("keeps crawlers out of the GitHub claim flow", async () => {
    for (const method of ["GET", "HEAD"]) {
      const res = await handle(new Request(H + "/robots.txt", { method }));
      expect(res.status).toBe(200);
      expect(res.headers.get("content-type")).toContain("text/plain");
      expect(await res.text()).toBe(method === "GET" ? "User-agent: *\nDisallow: /claim/github/\nAllow: /\n" : "");
    }
  });
  it("an app that looks for the server's icon gets the site's", async () => {
    const icon = await handle(new Request(`${H}/favicon.ico`));
    expect([icon.status, icon.headers.get("location")]).toEqual([302, "https://synthfide.com/favicon.ico"]);
  });
  it("an agent finds the server with no setup: Server Card, AI Catalog and OpenAPI agree with server.json", async () => {
    const reg = JSON.parse(readFileSync(new URL("../server.json", import.meta.url), "utf8"));
    const card = await (await handle(new Request("https://mcp.synthfide.com/mcp/server-card"))).json();
    expect(card).toMatchObject({ name: reg.name, version: reg.version, websiteUrl: reg.websiteUrl });
    expect(card.description.startsWith(reg.description + " / ")).toBe(true); // the same sentence, then in Chinese
    expect(card.remotes).toEqual(reg.remotes);
    expect(reg.description.length).toBeLessThanOrEqual(100);
    const cat = await (await handle(new Request("https://mcp.synthfide.com/.well-known/ai-catalog.json"))).json();
    expect(cat.entries[0].url).toBe("https://mcp.synthfide.com/mcp/server-card");
    const site = JSON.parse(readFileSync(new URL("../../.well-known/ai-catalog.json", import.meta.url), "utf8"));
    expect(site).toEqual(cat); // the copy on synthfide.com points to the same card
    const api = await (await handle(new Request(`${H}/openapi.json`))).json();
    expect(api.servers[0].url).toBe(H);
    const path = api.paths["/agent"];
    const confirmation = path.get.parameters.find((item: { name: string }) => item.name === "confirmation");
    expect(confirmation.schema.enum).toEqual(["failed", "key_only"]);
    expect(path.post.requestBody.content["application/json"].schema.properties.confirmation.enum).toEqual(
      confirmation.schema.enum,
    );
    const src = readFileSync(new URL("../src/worker.ts", import.meta.url), "utf8");
    for (const [path, ops] of Object.entries(api.paths as Record<string, Record<string, unknown>>)) {
      expect(src).toContain(`"${path}"`); // every documented path is a route
      for (const m of Object.keys(ops)) expect(["get", "post"]).toContain(m);
    }
    for (const op of Object.values(api.paths as Record<string, Record<string, any>>).flatMap((o) => Object.values(o)))
      expect(op.summary).toMatch(/ \/ .*[\u4e00-\u9fff]/); // every summary in both languages
    const zh = await (await handle(new Request(`${H}/agent/nudge?lang=zh`, { method: "POST", body: "{}" }))).json();
    expect(zh.message ?? zh.error).toMatch(/[\u4e00-\u9fff]/);
    const about = await (await handle(new Request(`${H}/`))).json();
    expect(about.server_card).toBe(`${H}/mcp/server-card`);
  });
  it("adds no promotion to what a user sends on, and tells older clients plainly that notes are gone", async () => {
    const exact = await (
      await handle(new Request(`${H}/check?target=https://github.com/github/github-mcp-server`))
    ).json();
    expect(exact).not.toHaveProperty("for_the_server_owner");
    const agent = await (
      await handle(new Request(`${H}/agent?agent=https://nobody.example.com/a.json&action=connect`))
    ).json();
    for (const k of ["nudge_available", "nudge_how", "forward_rules"]) expect(agent).not.toHaveProperty(k);
    // synthfide-mcp 0.8.0 posts here and shows "No note to pass on this time."
    const old = await handle(
      new Request(`${H}/agent/nudge`, {
        method: "POST",
        body: JSON.stringify({ agent: "https://example.com/a.json", lang: "en" }),
      }),
    );
    expect(old.status).toBe(200);
    expect(await old.json()).toMatchObject({ for_the_other_agent: null, reason: "not_needed" });
  });
  it("GET /agent finds an agent by website or lookup code", async () => {
    vi.useFakeTimers({ now: Date.parse("2026-12-17T12:00:00Z"), toFake: ["Date"] });
    try {
      const a = await (await handle(new Request(`${H}/agent?agent=agent.example.com`))).json();
      expect(a.reach.items.map((x: any) => x.url)).toEqual(["https://agent.example.com/a2a"]);
      expect(a.agent.listed_by.map((x: any) => x.website)).toEqual(["example.com"]); // who sent it, an expired listing left out
      const b = await (
        await handle(new Request(`${H}/agent?agent=${encodeURIComponent(a.agent.lookup_code)}&lang=zh`))
      ).json();
      expect([b.agent.id, b.connect_prompt.includes(a.agent.lookup_code)]).toEqual(["agent.example.com", true]);
      expect((await (await handle(new Request(`${H}/agent?agent=nothing.example.org`))).json()).reasons).toEqual([
        "NOT_FOUND",
      ]);
      expect((await handle(new Request(`${H}/agent`))).status).toBe(400);
      expect((await handle(new Request(`${H}/agent?agent=a.com&action=steal`))).status).toBe(400);
    } finally {
      vi.useRealTimers();
    }
  });
  it("GET /search ranks by match, not by score", async () => {
    expect((await (await handle(new Request(`${H}/search?q=postgres%20database`))).json()).results[0].name).toBe(
      "io.github.alice/pg",
    );
  });
  it("answers bad input and unknown paths with JSON, never an HTML page", async () => {
    for (const [u, code] of [
      ["/check", 400],
      ["/search", 400],
      ["/nope", 404],
    ] as const) {
      const r = await handle(new Request(H + u));
      expect(r.status).toBe(code);
      expect(r.headers.get("content-type")).toMatch(/json/);
    }
    expect((await (await handle(new Request(`${H}/`))).json()).mcp).toBe(`${H}/mcp`);
  });
  it("refuses an oversized MCP request before parsing it", async () => {
    const r = await handle(
      new Request(`${H}/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: "x".repeat(70_000),
      }),
    );
    expect(r.status).toBe(413);
  });
  it("refuses a request that says it is oversized without reading it", async () => {
    const body = new ReadableStream({
      pull() {
        throw new Error("body was read");
      },
    });
    const r = await handle(
      new Request(`${H}/mcp`, {
        method: "POST",
        headers: { "content-type": "application/json", "content-length": "70000" },
        body,
        duplex: "half",
      } as any),
    );
    expect(r.status).toBe(413);
  });
  it("one call stays within the free plan's subrequest limit, and says so plainly when it would not", async () => {
    const rnd = () => Math.random().toString(36).slice(2, 8);
    const fuzzy = () => Array.from({ length: 8 }, rnd).join(".");
    const before = seen.length;
    const r = await rpc({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "compare_servers", arguments: { names: Array.from({ length: 5 }, fuzzy) } },
    });
    expect(seen.length - before).toBeLessThanOrEqual(45);
    expect(JSON.stringify(await r.json())).toContain("ask about fewer servers per call");
    const b2 = seen.length;
    const r2 = await handle(new Request(`${H}/check?target=${fuzzy()}`));
    expect(seen.length - b2).toBeLessThanOrEqual(45);
    expect(r2.status).toBe(200);
  });
  it("answers a POST with no body instead of waiting for one", async () => {
    const r = await Promise.race([
      handle(new Request(`${H}/mcp`, { method: "POST", headers: { "content-type": "application/json" } })),
      new Promise((_, no) => setTimeout(() => no(new Error("hung")), 2000)),
    ]);
    expect((r as Response).status).toBeGreaterThanOrEqual(400);
  });
  it("GET /search answers from the index until the lookup files are published", async () => {
    noLookup = true;
    try {
      const r = await handle(new Request(`${H}/search?q=condux`));
      expect(r.status).toBe(200);
      expect((await r.json()).results.length).toBeGreaterThan(0);
    } finally {
      noLookup = false;
    }
  });
  it("answers 429 past the per-client limit, and never blocks when the limiter fails", async () => {
    const no = { LIMITER: { limit: async () => ({ success: false }) } },
      broken = {
        LIMITER: {
          limit: async () => {
            throw new Error("x");
          },
        },
      };
    expect((await handle(new Request(`${H}/check?target=com.notion/mcp`), no)).status).toBe(429);
    expect((await handle(new Request(`${H}/health`), no)).status).toBe(200);
    expect((await handle(new Request(`${H}/check?target=com.notion/mcp`), broken)).status).toBe(200);
  });
  it("has a 10-second burst limit next to the per-minute one, says which answered, and logs limiter faults", async () => {
    const yes = { limit: async () => ({ success: true }) },
      no = { limit: async () => ({ success: false }) };
    const burst = await handle(new Request(`${H}/check?target=com.notion/mcp`), { BURST_LIMITER: no, LIMITER: yes });
    expect([burst.status, burst.headers.get("retry-after"), burst.headers.get("x-synthfide-limit")]).toEqual([
      429,
      "10",
      "burst",
    ]);
    const minute = await handle(new Request(`${H}/check?target=com.notion/mcp`), { BURST_LIMITER: yes, LIMITER: no });
    expect([minute.status, minute.headers.get("retry-after"), minute.headers.get("x-synthfide-limit")]).toEqual([
      429,
      "60",
      "minute",
    ]);
    const body = await minute.json();
    expect(body.retry_after_seconds).toBe(60);
    expect(body.bulk).toContain("https://synthfide.com/mcp/api/index.json");
    expect((await (await handle(new Request(`${H}/`))).json()).limits.when_limited).toMatch(/Retry-After/);
    expect((await handle(new Request(`${H}/health`), { BURST_LIMITER: no, LIMITER: no })).status).toBe(200);
    const err = console.error;
    const seen: unknown[] = [];
    console.error = (...a: unknown[]) => {
      seen.push(a[0]);
    };
    try {
      expect(
        (
          await handle(new Request(`${H}/check?target=com.notion/mcp`), {
            BURST_LIMITER: {
              limit: async () => {
                throw new Error("x");
              },
            },
          })
        ).status,
      ).toBe(200);
    } finally {
      console.error = err;
    }
    expect(seen).toContain("burst failed");
  });
  it("compare never echoes a secret from the input", async () => {
    const r = await rpc({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name: "compare_servers",
        arguments: {
          names: ["docker run -e TOKEN=sekrit1 nobody/none", "https://u:sekrit2@nowhere.example/x?key=sekrit3"],
        },
      },
    });
    expect(JSON.stringify(await r.json())).not.toMatch(/sekrit/);
  });
  it("is never stored by shared caches, since answers echo the query", async () => {
    expect((await handle(new Request(`${H}/check?target=com.notion/mcp`))).headers.get("cache-control")).toBe(
      "no-store",
    );
  });
});
