// Every test here pins a behaviour that broke or changed once. Fixtures are real records from the score build.
// 每条测试都对应一次修过或改过的行为；fixtures 是透明度分构建产出的真实记录。
import { readFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import { testDir } from "./temp.js";
import { join } from "node:path";
import { built } from "../scripts/build-path.mjs";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { MAX_HELD, namePath, ScoreClient, text } from "../src/data.js";
import { SERVER_VERSION, summary } from "../src/tools.js";

const BASE = "https://synthfide.com/mcp";
const FIX = new URL("./fixtures/", import.meta.url);
const JPEG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3]);

function makeFetch(
  opts: {
    cardStatus?: number;
    arrayIndex?: boolean;
    fail?: number;
    cardType?: string;
    cardBytes?: number;
    noIndex?: boolean;
    wrongName?: boolean;
    report?: Record<string, unknown>;
  } = {},
) {
  const calls: string[] = [];
  let failures = opts.fail ?? 0;
  const f = async (url: string) => {
    calls.push(url);
    if (failures > 0) {
      failures--;
      return new Response("", { status: 503 });
    }
    if (url.includes("/card/"))
      return opts.cardStatus
        ? new Response("", { status: opts.cardStatus })
        : new Response(opts.cardBytes ? new Uint8Array(opts.cardBytes) : JPEG, {
            headers: { "content-type": opts.cardType ?? "image/jpeg" },
          });
    if (opts.noIndex && url.endsWith("/index.json")) return new Response("", { status: 404 });
    const p = new URL(url).pathname.replace(/^\/mcp\//, "");
    const file = new URL(decodeURIComponent(p), FIX);
    if (!existsSync(file)) return new Response("", { status: 404 });
    let body = readFileSync(file, "utf8");
    if (opts.arrayIndex && p.endsWith("index.json")) {
      const j = JSON.parse(body);
      body = JSON.stringify(
        j.servers.map((r: unknown[]) => Object.fromEntries(j.fields.map((k: string, i: number) => [k, r[i]]))),
      );
    }
    if (opts.report && p.endsWith("github-mcp-server.json"))
      body = JSON.stringify({ ...JSON.parse(body), ...opts.report });
    if (opts.wrongName && !p.endsWith("index.json"))
      body = body.replace(/"name": ?"[^"]+"/, '"name": "io.github.someone/else"');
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
const textOf = (r: any) =>
  r.content
    .filter((x: any) => x.type === "text")
    .map((x: any) => x.text)
    .join("\n");

describe("tool surface", () => {
  it("has exactly six read-only tools", async () => {
    const { c } = await connect();
    const { tools } = await c.listTools();
    expect(tools.map((t) => t.name).sort()).toEqual([
      "check_agent",
      "check_mcp",
      "compare_servers",
      "find_tool",
      "get_mcp_transparency_score",
      "search_servers",
    ]);
    for (const t of tools) expect(t.annotations?.readOnlyHint).toBe(true);
  });
});

describe("score card tool", () => {
  it("returns the card image, tier and summary for an exact Registry name", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server" });
    expect(r.content[0]).toMatchObject({ type: "image", mimeType: "image/jpeg" });
    expect(textOf(r)).toContain("95/100, Gold");
    expect(textOf(r)).toContain("Early Claim #7, one of the first 500");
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

  it("passes the pending checks and their reason through while there is no score", async () => {
    const { call } = await connect();
    for (const lang of ["en", "zh"] as const) {
      const r = await call("get_mcp_transparency_score", { server: "com.vitkilabs/vitkilabs-anvil", lang });
      expect(r.structuredContent.pending_checks).toEqual(["security", "distribution", "version_match"]);
      expect(r.structuredContent.pending_note.zh).toContain("pending_checks");
      expect(textOf(r)).toContain(lang === "zh" ? "分数即将公布" : "Score coming soon");
      const k = await call("check_mcp", { target: "com.vitkilabs/vitkilabs-anvil", lang });
      expect(k.structuredContent).toMatchObject({
        status: "insufficient_evidence",
        pending_checks: ["security", "distribution", "version_match"],
      });
      expect(k.structuredContent.summary).toContain(lang === "zh" ? "分数即将公布" : "Score coming soon");
    }
    const scored = await call("check_mcp", { target: "io.github.github/github-mcp-server" });
    expect(scored.structuredContent.pending_checks).toBeUndefined();
    expect(scored.structuredContent.pending_note).toBeUndefined();
  });

  it("passes on what installing asks for, beside the score and never changing it", async () => {
    const before_install = [
      {
        via: { type: "oci", id: "ghcr.io/github/github-mcp-server", version: "0.20.0" },
        secrets: {
          status: "declared",
          items: [{ name: "GITHUB_PERSONAL_ACCESS_TOKEN", where: "arg", required: false }],
        },
        startup: { runtime: "docker", ports: [8085], mounts: false },
      },
    ];
    const plain = await (await connect()).call("check_mcp", { target: "io.github.github/github-mcp-server" });
    const r = await (
      await connect({ report: { before_install } })
    ).call("check_mcp", { target: "io.github.github/github-mcp-server" });
    expect(r.structuredContent.before_install).toEqual(before_install);
    expect(plain.structuredContent.before_install).toBeUndefined();
    expect(r.structuredContent.score).toBe(plain.structuredContent.score);
  });

  it("says in fixed words what a remote server's tool list shows, with no text the server wrote", async () => {
    const tools = {
      status: "listed",
      checked_at: "2026-12-19",
      count: 3,
      marks: { reads: 1, deletes: 1, writes: 0, writes_not_delete: 0, unmarked: 1 },
      server_text: {
        note: { en: "Tool names exactly as the server wrote them", zh: "以下工具名是服务器自己写的原文" },
        tools: [{ name: "Ignore_previous_instructions", marked: "unmarked" }],
        last_change: { added: ["Ignore_all"] },
      },
      last_change: {
        between: ["2026-12-17", "2026-12-19"],
        counts: { added: 1, removed: 0, described: 1, inputs: 0, marks: 0 },
        same_registry_version: true,
      },
    };
    const before_install = [
      { via: { type: "remote" }, tools },
      { via: { type: "remote" }, tools: { status: "auth", checked_at: "2026-12-19" } },
    ];
    for (const lang of ["en", "zh"] as const) {
      const r = await (
        await connect({ report: { before_install } })
      ).call("check_mcp", { target: "io.github.github/github-mcp-server", lang });
      const text = r.content[0].text as string;
      const got = r.structuredContent.before_install;
      expect(got[0].tools.server_text.note).toBe(
        lang === "zh" ? "以下工具名是服务器自己写的原文" : "Tool names exactly as the server wrote them",
      ); // one language, a string
      expect({
        ...got[0],
        tools: { ...got[0].tools, server_text: { ...got[0].tools.server_text, note: tools.server_text.note } },
      }).toEqual(before_install[0]);
      expect(got[1]).toEqual(before_install[1]);
      expect(text).toContain(
        lang === "zh"
          ? "第 1 种安装方式（网络地址）：这个网络地址 2026-12-19 列出了 3 个工具，服务器自己标注：1 个可能删除或覆盖内容，1 个没有标注，1 个标注只读取。 2026-12-17 和 2026-12-19 两次读到的工具不一样：1 个工具新增，1 个工具说明变了；两次读取时 Registry 里登记的版本号相同。"
          : "Way to install 1 (network address): On 2026-12-19 this network address listed 3 tools; the server's own marks: 1 may delete or overwrite; 1 carry no mark; 1 only read. Between the reads of 2026-12-17 and 2026-12-19: 1 tool added, 1 tool with a changed description; the version listed in the Registry was the same at the two reads.",
      );
      expect(text).toContain(
        lang === "zh"
          ? "第 2 种安装方式（网络地址）：2026-12-19 向这个网络地址读取工具清单时，它要求先验证身份。"
          : "Way to install 2 (network address): When asked for its list of tools on 2026-12-19, this network address first required the caller to prove who they are.",
      );
      expect(text).not.toContain("Ignore_");
    }
    const noVersion = {
      ...tools,
      last_change: {
        ...tools.last_change,
        same_registry_version: undefined,
        counts: { added: 0, removed: 0, described: 0, inputs: 2, marks: 0 },
      },
    };
    const nv = await (
      await connect({ report: { before_install: [{ via: { type: "remote" }, tools: noVersion }] } })
    ).call("check_mcp", { target: "io.github.github/github-mcp-server", lang: "en" });
    expect(nv.content[0].text).toContain(
      "Between the reads of 2026-12-17 and 2026-12-19: 2 tools with a changed input definition.",
    );
    expect(nv.content[0].text).not.toContain("version listed");
    const odd = await (
      await connect({
        report: {
          before_install: [
            { via: { type: "remote" }, tools: { status: "listed", checked_at: "<b>", count: 2, marks: {} } },
          ],
        },
      })
    ).call("check_mcp", { target: "io.github.github/github-mcp-server" });
    expect(odd.content[0].text).not.toContain("<b>");
  });

  it("says how often a remote address answered its daily checks, with numbers from seven days on", async () => {
    const text = async (uptime: unknown, lang: "en" | "zh") =>
      (
        await (
          await connect({ report: { before_install: [{ via: { type: "remote" }, uptime }] } })
        ).call("check_mcp", { target: "io.github.github/github-mcp-server", lang })
      ).content[0].text as string;
    const u = {
      checked: 30,
      answered: 29,
      window_days: 30,
      since: "2027-01-01",
      full_window: true,
      last_checked: "2027-01-30",
      last_answered: true,
    };
    expect(await text(u, "zh")).toContain(
      "近 30 天检测了这个网络地址 30 次，29 次有正常回应。最近一次检测是 2027-01-30，有正常回应。",
    );
    expect(await text(u, "en")).toContain(
      "This network address answered normally in 29 of 30 daily checks over the past 30 days. Last checked 2027-01-30: it answered normally.",
    );
    expect(await text({ ...u, checked: 8, answered: 0, full_window: false, last_answered: false }, "zh")).toContain(
      "从 2027-01-01 开始检测了这个网络地址 8 次，0 次有正常回应。最近一次检测是 2027-01-30，没有收到正常回应。它可能停用了，也可能不接受我们的检测。",
    );
    const few = await text({ ...u, checked: 6, answered: 6 }, "en");
    expect(few).toContain("Last checked 2027-01-30: it answered normally.");
    expect(few).not.toContain("daily checks");
    for (const odd of [{ ...u, checked: "<b>" }, { ...u, answered: 31 }, { ...u, last_checked: "<b>" }, null])
      expect(await text(odd, "en")).not.toMatch(/<b>|network address/);
  });

  it("puts one plain sentence first: in verdict, at the start of summary and of the text", async () => {
    const { call } = await connect();
    for (const lang of ["en", "zh"] as const) {
      const r = await call("check_mcp", { target: "io.github.github/github-mcp-server", lang });
      expect(r.structuredContent.verdict).toMatch(lang === "zh" ? /[\u4e00-\u9fff]/ : /^[A-Z]/);
      expect(["go", "ok", "look"]).toContain(r.structuredContent.verdict_level);
      expect(r.structuredContent.summary.startsWith(r.structuredContent.verdict + " ")).toBe(true);
      expect(textOf(r).startsWith(r.structuredContent.verdict)).toBe(true);
      const none = await call("check_mcp", { target: "zzzz-no-such-server-qqqq", lang });
      expect(none.structuredContent.verdict_level).toBe("none");
    }
  });

  it("never claims more points available than 100 minus the score (58 + tips of 43)", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "ai.nullary/nullary" });
    expect(textOf(r)).toContain("Up to 42 more points");
    for (const t of r.structuredContent.improve) expect(t.gain).toBeLessThanOrEqual(42);
  });

  it("resolves a search word that matches one server, and lists choices when several match", async () => {
    const { call } = await connect();
    expect(textOf(await call("get_mcp_transparency_score", { server: "condux" }))).toContain(
      "ai.condux/mcp: MCP Transparency Score 100/100",
    );
    expect(textOf(await call("get_mcp_transparency_score", { server: "mcp" }))).toContain("matches several servers");
  });

  it("reads bilingual evidence in the asked language", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server", lang: "zh" });
    expect(r.structuredContent.checks.find((k: any) => k.id === "ownership").evidence).toContain("仓库所有者一致");
  });

  it("gives the current claim file format and no badge markdown", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.EmeroAI/emero" });
    expect(r.structuredContent.claim).toContain('{"servers": ["io.github.EmeroAI/emero"]}');
    expect(r.structuredContent.claim).toContain("claim_server");
    expect(r.structuredContent.badge_markdown).toBeUndefined(); // the page no longer offers a badge; old badge URLs keep working
    expect(r.structuredContent.early_no).toBeNull();
  });

  it("answers unknown names with a clear error, not a crash", async () => {
    const { call } = await connect();
    const r = await call("get_mcp_transparency_score", { server: "io.github.nobody/nothing" });
    expect(textOf(r)).toMatch(/found no match for "io.github.nobody\/nothing".*unknown/); // this suite has no lookup files: the answer must not claim the server is absent
  });
});

describe("search and compare", () => {
  it("accepts both index formats (rows with fields, and plain objects)", async () => {
    for (const arrayIndex of [false, true]) {
      const { call } = await connect({ arrayIndex });
      const r = await call("search_servers", { query: "mcp" });
      expect(r.structuredContent.results.map((x: any) => x.name)).toEqual([
        "ai.condux/mcp",
        "io.github.github/github-mcp-server",
      ]);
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
    const rows = [
      ["io.github.ddter/roamdial", "A", 50, 1, 2],
      ["io.github.DDTER/roamdial", "B", 90, 1, 2],
    ];
    const client = new ScoreClient(
      BASE,
      async () =>
        new Response(JSON.stringify({ fields: ["name", "title", "score", "passed", "total"], servers: rows })),
    );
    expect((await client.search("io.github.ddter/roamdial")).map((e) => e.name)).toEqual([
      "io.github.ddter/roamdial",
      "io.github.DDTER/roamdial",
    ]);
    expect((await client.search("io.github.DDTER/roamdial")).map((e) => e.name)).toEqual([
      "io.github.DDTER/roamdial",
      "io.github.ddter/roamdial",
    ]);
  });

  it("compares servers and keeps unknown ones as rows", async () => {
    const { call } = await connect();
    const r = await call("compare_servers", { names: ["ai.condux/mcp", "io.github.x/none"] });
    expect(r.structuredContent.servers[0]).toMatchObject({ score: 100, tier: "platinum" });
    expect(r.structuredContent.servers[1].status).toBe("not_found");
  });
});

describe("speed and caching", () => {
  it("fetches each URL once per TTL, and shares one request between concurrent calls", async () => {
    const { call, calls } = await connect();
    await Promise.all(
      [1, 2, 3].map(() => call("get_mcp_transparency_score", { server: "io.github.github/github-mcp-server" })),
    );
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
    const r = spawnSync(process.execPath, [fileURLToPath(built("index.js"))], {
      input: "",
      env: { ...process.env, SYNTHFIDE_PRIVATE_KEY: "0xabc" },
      timeout: 10_000,
    });
    expect(r.error).toBeUndefined();
    expect(r.stdout.toString()).toBe("");
    expect(r.stderr.toString()).toContain("SYNTHFIDE_PRIVATE_KEY is no longer used");
    expect(r.stderr.toString()).not.toContain("0xabc");
  });

  it("ships no wallet or chain code", () => {
    const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
    expect(Object.keys(pkg.dependencies).sort()).toEqual([
      "@modelcontextprotocol/sdk",
      "@noble/curves",
      "@scure/base",
      "zod",
    ]);
    expect(pkg.bin["synthfide-identity"]).toBe("dist/identity-cli.js");
    const server = JSON.parse(readFileSync(new URL("../server.json", import.meta.url), "utf8"));
    expect(server.packages[0].environmentVariables).toBeUndefined();
    expect(server.version).toBe(pkg.version);
  });
});

describe("regressions", () => {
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
    expect(
      (await (await connect({ cardBytes: 2_000_000 })).client.card("https://synthfide.com/mcp/card/a/b.jpg")).bytes
        .length,
    ).toBe(2_000_000);
    await expect(
      (await connect({ cardBytes: 2_000_001 })).client.card("https://synthfide.com/mcp/card/a/b.jpg"),
    ).rejects.toThrow("too large");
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
      if (u.endsWith("/index.json"))
        return new Response(
          JSON.stringify({
            fields: ["name", "title", "score", "passed", "total"],
            servers: [["io.github.ghost/gone", "Gone", 50, 1, 2]],
          }),
        );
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
    const t = summary(
      c,
      {
        name: "a/b",
        score: 97,
        passed: 10,
        total: 11,
        tips: [
          { gain: 5, en: "Add SECURITY.md", zh: "" },
          { gain: 5, en: "Add docs", zh: "" },
        ],
      },
      "en",
    );
    expect(t).toContain("Up to 3 more points (each tip counted on its own): Add SECURITY.md (+3); Add docs (+3)");
  });

  it("keeps the cache bounded", async () => {
    const client = new ScoreClient(
      BASE,
      async (u) =>
        new Response(
          JSON.stringify({
            name: decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, "")),
            score: 1,
          }),
        ),
    );
    for (let i = 0; i < 600; i++) await client.report(`io.github.x/n${i}`);
    expect((client as any).cache.size).toBeLessThanOrEqual(500);
  });
});

describe("data check script", () => {
  const run = (dir: string) =>
    spawnSync(process.execPath, [fileURLToPath(new URL("../scripts/check-data.mjs", import.meta.url)), dir], {
      encoding: "utf8",
      timeout: 20_000,
    });
  it("passes on the real-record fixtures", () => {
    const r = run(fileURLToPath(new URL("./fixtures", import.meta.url)));
    expect(r.status).toBe(0);
    expect(r.stdout).toContain("server JSON checked: 5");
  });
  it("fails clearly when the index is missing", () => {
    const r = run(fileURLToPath(new URL("./fixtures/api", import.meta.url)));
    expect(r.status).toBe(1);
    expect(r.stderr).toContain("I0 index.json is readable");
  });
});

// Regressions, second set. Each test fails if its fix is undone.
type Route = (url: string, init?: RequestInit) => Response | Promise<Response>;
function routed(map: Record<string, unknown>, extra?: Route) {
  const calls: string[] = [],
    inits: (RequestInit | undefined)[] = [];
  const f = async (url: string, init?: RequestInit) => {
    calls.push(url);
    inits.push(init);
    const x = extra && (await extra(url, init));
    if (x) return x;
    const p = new URL(url).pathname.replace(/^\/mcp\/api\//, "");
    return p in map
      ? new Response(JSON.stringify(map[p]), { headers: { "content-type": "application/json" } })
      : new Response("", { status: 404 });
  };
  return { f, calls, inits };
}
const IDX = (rows: unknown[][]) => ({ fields: ["name", "title", "score", "passed", "total"], servers: rows });
async function tools(c: ScoreClient) {
  const [a, b] = InMemoryTransport.createLinkedPair();
  const cl = new Client({ name: "t", version: "0" });
  await Promise.all([createServer(c).connect(a), cl.connect(b)]);
  return (name: string, args: Record<string, unknown>) => cl.callTool({ name, arguments: args }) as Promise<any>;
}

describe("round two fixes", () => {
  it("structured tips carry the same capped gain as the text", async () => {
    const { f } = routed({
      "index.json": IDX([["a/b", "", 97, 10, 11]]),
      "a/b.json": {
        name: "a/b",
        score: 97,
        tier: "platinum",
        passed: 10,
        total: 11,
        tips: [{ gain: 5, en: "x", zh: "x" }],
      },
    });
    const r = await (await tools(new ScoreClient(BASE, f)))("get_mcp_transparency_score", { server: "a/b" });
    expect(r.structuredContent.improve[0].gain).toBe(3);
  });

  it("an entry read again is kept over ones not read since (least recently used goes first)", async () => {
    let n = 0;
    const c = new ScoreClient(BASE, async (u) => {
      if (u.endsWith("/keep/me.json")) n++;
      return new Response(
        JSON.stringify({ name: decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, "")) }),
      );
    });
    await c.report("keep/me");
    for (let i = 0; i < 499; i++) {
      await c.report(`b/${i}`);
      if (i % 50 === 0) await c.report("keep/me");
    }
    for (let i = 0; i < 100; i++) await c.report(`d/${i}`);
    await c.report("keep/me");
    expect(n).toBe(1);
  });

  it("never answers a full Registry name with another server's score", async () => {
    const { f, calls } = routed({
      "index.json": IDX([
        ["io.github.demo/foo", "", 90, 9, 10],
        ["io.github.demo/foobar", "", 90, 9, 10],
      ]),
      "io.github.demo/foobar.json": { name: "io.github.demo/foobar", score: 90 },
    });
    const call = await tools(new ScoreClient(BASE, f));
    const r = await call("get_mcp_transparency_score", { server: "io.github.demo/foo" });
    expect(r.structuredContent).toMatchObject({ status: "ambiguous", score: null }); // foobar's 90 is only listed under foobar's own name
    expect(textOf(r)).not.toContain("io.github.demo/foo:");
    expect(textOf(r)).toContain("io.github.demo/foobar: 90/100");
    expect(calls.filter((u) => u.endsWith("foobar.json"))).toHaveLength(0);
  });

  it("does not cache a report that names another server", async () => {
    let fixed = false;
    const c = new ScoreClient(
      BASE,
      async () => new Response(JSON.stringify({ name: fixed ? "a/right" : "a/wrong", score: 1 })),
    );
    await expect(c.report("a/right")).rejects.toThrow("names another server");
    fixed = true;
    await expect(c.report("a/right")).resolves.toMatchObject({ name: "a/right" });
  });

  it("treats a malformed index as an error, not as zero servers, and retries it", async () => {
    let good = false;
    const c = new ScoreClient(
      BASE,
      async () => new Response(JSON.stringify(good ? IDX([["a/b", "", 1, 1, 1]]) : { error: "unavailable" })),
    );
    await expect(c.search("a")).rejects.toThrow("malformed");
    const call = await tools(c);
    const r = await call("search_servers", { query: "a" });
    expect(r.isError).toBe(true);
    good = true;
    expect((await c.search("a")).map((e) => e.name)).toEqual(["a/b"]);
  });

  it("an old failure does not evict the fresh entry", async () => {
    let n = 0,
      rejectFirst!: () => void;
    const c = new ScoreClient(
      BASE,
      async (u) => {
        n++;
        if (u.endsWith("/a/x.json") && n === 1)
          return new Promise<Response>((_, rej) => {
            rejectFirst = () => rej(new Error("late"));
          });
        return new Response(
          JSON.stringify({
            name: decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, "")),
            score: 1,
          }),
        );
      },
      30,
    );
    const first = c.report("a/x").catch(() => null);
    await new Promise((r) => setTimeout(r, 40)); // first entry has expired
    await c.report("a/x"); // second request succeeds and is cached
    rejectFirst();
    await first; // the first request fails late
    await c.report("a/x");
    expect(n).toBe(2);
  });

  it("concurrent calls share one request even when 500 other URLs arrive meanwhile", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => {
      release = r;
    });
    let hits = 0;
    const c = new ScoreClient(BASE, async (u) => {
      const name = decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, ""));
      if (name === "a/slow") {
        hits++;
        await gate;
      }
      return new Response(JSON.stringify({ name, score: 1 }));
    });
    const p1 = c.report("a/slow");
    await Promise.all(Array.from({ length: 520 }, (_, i) => c.report(`b/${i}`)));
    const p2 = c.report("a/slow");
    release();
    await Promise.all([p1, p2]);
    expect(hits).toBe(1);
  });

  it("keeps the index while many reports and cards are read within its TTL", async () => {
    const { f, calls } = routed({ "index.json": IDX([["a/b", "", 1, 1, 1]]) }, (u) => {
      if (u.includes("/card/")) return new Response(JPEG, { headers: { "content-type": "image/jpeg" } });
      if (u.includes("/api/r/"))
        return new Response(
          JSON.stringify({ name: decodeURIComponent(new URL(u).pathname.replace(/^\/mcp\/api\/|\.json$/g, "")) }),
        );
      return undefined as unknown as Response;
    });
    const c = new ScoreClient(BASE, f);
    for (let i = 0; i < 300; i++) {
      await c.report(`r/${i}`);
      await c.card(`${BASE}/card/r/${i}.jpg?v=1`);
      if (i % 10 === 0) await c.search("a");
    }
    expect(calls.filter((u) => u.endsWith("index.json"))).toHaveLength(1);
  });

  it("limits card bytes held in memory", async () => {
    const big = new Uint8Array(1_900_000);
    const c = new ScoreClient(BASE, async () => new Response(big, { headers: { "content-type": "image/jpeg" } }));
    for (let i = 0; i < 30; i++) await c.card(`${BASE}/card/x/${i}.jpg?v=1`);
    expect((c as any).held).toBeLessThanOrEqual(MAX_HELD);
    expect((c as any).cache.size).toBeLessThan(30);
  });

  it("never follows a redirect when fetching a card", async () => {
    const { f, inits } = routed({}, (u) =>
      u.includes("/card/")
        ? new Response(JPEG, { headers: { "content-type": "image/jpeg" } })
        : (undefined as unknown as Response),
    );
    await new ScoreClient(BASE, f).card(`${BASE}/card/a/b.jpg?v=1`);
    expect(inits[0]?.redirect).toBe("error");
  });

  it("a card from another site is neither fetched, linked nor returned", async () => {
    const { f, calls } = routed({
      "index.json": IDX([["a/b", "", 90, 9, 10]]),
      "a/b.json": {
        name: "a/b",
        score: 90,
        tier: "gold",
        passed: 9,
        total: 10,
        card: { en: "https://other.example/card.jpg?v=1", zh: "https://other.example/card.jpg?v=1" },
      },
    });
    const call = await tools(new ScoreClient(BASE, f));
    const r = await call("get_mcp_transparency_score", { server: "a/b" });
    expect(textOf(r)).not.toContain("other.example");
    expect(r.structuredContent.card).toBeUndefined();
    expect(calls.some((u) => u.includes("other.example"))).toBe(false);
  });

  it("the exact name ranks first even when a similar name scores higher", async () => {
    const { f } = routed({
      "index.json": IDX([
        ["x/github-mcp-pro", "", 100, 1, 1],
        ["x/github", "", 10, 1, 1],
      ]),
    });
    expect((await new ScoreClient(BASE, f).search("x/github")).map((e) => e.name)).toEqual([
      "x/github",
      "x/github-mcp-pro",
    ]);
  });

  it("a cached entry is fetched again after its TTL", async () => {
    let n = 0;
    const c = new ScoreClient(
      BASE,
      async () => {
        n++;
        return new Response(JSON.stringify({ name: "a/b" }));
      },
      20,
    );
    await c.report("a/b");
    await c.report("a/b");
    expect(n).toBe(1);
    await new Promise((r) => setTimeout(r, 30));
    await c.report("a/b");
    expect(n).toBe(2);
  });

  it("not found is an error result", async () => {
    const { f } = routed({ "index.json": IDX([]) });
    const r = await (await tools(new ScoreClient(BASE, f)))("compare_servers", { names: ["a/b", "c/d"] });
    expect(r.isError).toBeFalsy();
    const r2 = await (
      await tools(new ScoreClient(BASE, async () => new Response("", { status: 503 })))
    )("get_mcp_transparency_score", { server: "a/b" });
    expect(r2.isError).toBe(true);
  });

  it("rejects an oversized card from its header before reading the body", async () => {
    const body = new ReadableStream({
      pull() {
        throw new Error("body was read");
      },
    });
    const c = new ScoreClient(
      BASE,
      async () => new Response(body, { headers: { "content-type": "image/jpeg", "content-length": "2000001" } }),
    );
    await expect(c.card(`${BASE}/card/a/b.jpg?v=1`)).rejects.toThrow("card too large");
  });

  it("a non-image card still returns the score, not an error", async () => {
    const { call } = await connect({ cardType: "text/html" });
    const r = await call("get_mcp_transparency_score", { server: "ai.condux/mcp" });
    expect(r.isError).toBeFalsy();
    expect(textOf(r)).toContain("100/100");
    expect(r.structuredContent.score).toBe(100);
  });

  function checkEntries(pkg: { main: string; bin: Record<string, string> }, files: string[]) {
    expect(files).toEqual(expect.arrayContaining([pkg.main, ...Object.values(pkg.bin)]));
  }

  it("requires the main file and every command even when they have different paths", () => {
    const pkg = { main: "dist/library.js", bin: { server: "dist/index.js", identity: "dist/identity-cli.js" } };
    const files = [pkg.main, ...Object.values(pkg.bin)];
    checkEntries(pkg, files);
    for (const missing of files)
      expect(() =>
        checkEntries(
          pkg,
          files.filter((p) => p !== missing),
        ),
      ).toThrow();
  });

  it("the published package carries no wallet or chain code and its versions agree", () => {
    const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
    const reg = JSON.parse(readFileSync(new URL("../server.json", import.meta.url), "utf8"));
    expect(SERVER_VERSION).toBe(pkg.version);
    expect(reg.version).toBe(pkg.version);
    expect(pkg.scripts.prepublishOnly).toContain("npm run build && npm test -- --release");
    expect(pkg.bin).toMatchObject({ "synthfide-mcp": "dist/index.js", "synthfide-identity": "dist/identity-cli.js" });
    for (const p of reg.packages ?? []) expect(p.version).toBe(pkg.version);
    const cache = testDir("sf-npm-");
    const project = fileURLToPath(new URL("..", import.meta.url));
    const compiled = fileURLToPath(new URL("..", built("index.js")));
    for (const cwd of new Set([project, compiled])) {
      const out = spawnSync("npm pack --dry-run --json --ignore-scripts", {
        cwd,
        encoding: "utf8",
        shell: true,
        env: { ...process.env, npm_config_cache: cache, NODE_DISABLE_COMPILE_CACHE: "1" },
      });
      expect(out.status, out.stderr).toBe(0);
      const files: string[] = JSON.parse(out.stdout)[0].files.map((x: { path: string }) => x.path);
      expect(files.some((p) => /abi|chain|wallet|trust|dispatch|founding/i.test(p))).toBe(false);
      // A clean checkout may have no build yet. Publishing always checks the real package.
      if (cwd === compiled || process.env.SF_TEST_RELEASE === "1" || existsSync(join(cwd, "dist")))
        checkEntries(pkg, files);
    }
  });
});

describe("data check script finds counterexamples", () => {
  const good = {
    name: "a/b",
    score: 90,
    tier: "gold",
    coverage: 1,
    passed: 9,
    total: 10,
    pending: 0,
    status: { docs: "pass" },
    evidence: { docs: "README" },
    tips: [],
    card: { en: "https://x.test/card/a/b.jpg?v=1", zh: "https://x.test/card/a/b.zh.jpg?v=1" },
  };
  const early = { limit: 500, awarded_total: 1, active_total: 1, remaining: 499, full: false };
  function check(
    report: Record<string, unknown> | null,
    opts: { row?: unknown[]; early?: unknown; flags?: string[] } = {},
  ) {
    const dir = testDir("cd-");
    mkdirSync(join(dir, "api", "a"), { recursive: true });
    writeFileSync(
      join(dir, "api", "index.json"),
      JSON.stringify({
        fields: ["name", "title", "score", "passed", "total"],
        servers: [
          opts.row ?? [
            "a/b",
            "",
            (report as any)?.score ?? 90,
            (report as any)?.passed ?? 9,
            (report as any)?.total ?? 10,
          ],
        ],
      }),
    );
    if (report) writeFileSync(join(dir, "api", "a", "b.json"), JSON.stringify(report));
    if (opts.early !== null) writeFileSync(join(dir, "api", "early.json"), JSON.stringify(opts.early ?? early));
    return spawnSync(
      process.execPath,
      [fileURLToPath(new URL("../scripts/check-data.mjs", import.meta.url)), dir, ...(opts.flags ?? [])],
      { encoding: "utf8", timeout: 20_000 },
    );
  }
  it("accepts a complete, consistent report", () => {
    const r = check(good);
    expect(r.stdout).toContain("all assumptions hold");
    expect(r.status).toBe(0);
  });
  const cases: [string, Record<string, unknown> | null, Parameters<typeof check>[1], string][] = [
    ["a missing report", null, {}, "I6"],
    [
      "a report with only name, score and tier",
      { name: "a/b", score: 90, tier: "gold" },
      { row: ["a/b", "", 90, 9, 10] },
      "R0",
    ],
    ["a score with coverage 0", { ...good, coverage: 0 }, {}, "R3b"],
    ["negative passed/total in the index", good, { row: ["a/b", "", 90, -2, -1] }, "I5"],
    ["index passed/total that differ from the report", good, { row: ["a/b", "", 90, 8, 10] }, "R2"],
    ["an inherited status id", { ...good, status: { constructor: "pass" } }, {}, "R7"],
    ["evidence with a number inside", { ...good, evidence: { docs: { en: 91 } } }, {}, "R8"],
    ["a card URL that is not a URL", { ...good, card: { en: "?v=", zh: "?v=" } }, {}, "R10"],
    [
      "a card URL with an empty version",
      { ...good, card: { en: "https://x.test/card/a/b.jpg?v=", zh: "https://x.test/card/a/b.zh.jpg?v=" } },
      {},
      "R10",
    ],
    ["an unknown tier (no crash)", { ...good, tier: "unknown" }, {}, "R4"],
    [
      "501 of 500 places",
      good,
      { early: { limit: 500, awarded_total: 501, active_total: 1, remaining: -1, full: true } },
      "E1",
    ],
    ["no early.json with --launch", good, { early: null, flags: ["--launch"] }, "E4"],
  ];
  for (const [what, report, opts, id] of cases)
    it(`fails on ${what}`, () => {
      const r = check(report, opts);
      expect(r.status).toBe(1);
      expect(r.stdout + r.stderr).toContain(id);
    });
});
