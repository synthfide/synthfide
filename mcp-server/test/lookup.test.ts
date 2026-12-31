// check_mcp and the lookup files: the same rules as mcp-score/lookup.py (shared vectors), and the answers an agent gets.
// check_mcp 与查找文件：与 lookup.py 共用测试向量；以及智能体实际拿到的回答。
import { readFileSync, existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { ScoreClient } from "../src/data.js";
import { norm, parseTarget, redact, shard, words, type Kind } from "../src/lookup.js";

const FIX = new URL("./fixtures/", import.meta.url);
const V = JSON.parse(readFileSync(new URL("lookup_vectors.json", FIX), "utf8"));
const SMALL = JSON.parse(readFileSync(new URL("lookup_small.json", FIX), "utf8"));

type Options = { noLookup?: boolean; report?: Record<string, unknown> };
function fetcher(opts: Options = {}) {
  const calls: string[] = [];
  const f = async (url: string) => {
    calls.push(url);
    const p = new URL(url).pathname.replace(/^\/mcp\//, "");
    const m = /^\/?(?:api|data)\/(find|words)\/([0-9a-f]{3})\.json$/.exec(p); // the score site in tests, or the remote endpoint (DEFAULT_LOOKUP)
    if (m) {
      if (opts.noLookup) return new Response("", { status: 404 });
      return Response.json(SMALL[m[1]][m[2]] ?? (m[1] === "find" ? { k: {}, s: {} } : {}));
    }
    const file = new URL(decodeURIComponent(p), FIX);
    if (opts.report && p === "api/io.github.github/github-mcp-server.json") {
      return Response.json({ ...JSON.parse(readFileSync(file, "utf8")), ...opts.report });
    }
    return existsSync(file)
      ? new Response(readFileSync(file, "utf8"), { headers: { "content-type": "application/json" } })
      : new Response("", { status: 404 });
  };
  return { f, calls };
}

async function connect(opts?: Options) {
  const { f, calls } = fetcher(opts);
  const server = createServer(new ScoreClient("https://synthfide.com/mcp", f));
  const [a, b] = InMemoryTransport.createLinkedPair();
  const c = new Client({ name: "t", version: "0" });
  await Promise.all([server.connect(a), c.connect(b)]);
  const call = (name: string, args: Record<string, unknown>) => c.callTool({ name, arguments: args }) as Promise<any>;
  return { c, call, calls };
}

describe("same rules as lookup.py", () => {
  it("normalises every identifier kind the same way", () => {
    for (const [k, raw, want] of V.norm) expect(norm(k as Kind, raw), `${k} ${raw}`).toBe(want ?? undefined);
  });
  it("puts every key in the same shard", () => {
    for (const [k, want] of V.shard) expect(shard(k)).toBe(want);
  });
  it("splits words the same way", () => {
    for (const [t, want] of V.words) expect(words(t)).toEqual(want);
  });
});

describe("reading what an agent has", () => {
  const all = (s: string) => parseTarget(s).groups.flat();
  const first = (s: string) => all(s)[0];
  it.each([
    ["io.github.github/github-mcp-server", "name:io.github.github/github-mcp-server"],
    ["npx -y @alice/pg@latest", "npm:@alice/pg"],
    ["npx @modelcontextprotocol/server-filesystem /tmp", "npm:@modelcontextprotocol/server-filesystem"],
    ["uvx mcp-server-fetch", "pypi:mcp-server-fetch"],
    ["pipx run Bob_Old==1.0", "pypi:bob-old"],
    [
      "docker run -i --rm -e GITHUB_PERSONAL_ACCESS_TOKEN ghcr.io/github/github-mcp-server",
      "oci:ghcr.io/github/github-mcp-server",
    ],
    ["https://github.com/github/github-mcp-server", "gh:github/github-mcp-server"],
    ["github/github-mcp-server", "name:github/github-mcp-server"],
    ["https://mcp.notion.com/mcp", "url:mcp.notion.com/mcp"],
    ["`@alice/pg`", "name:@alice/pg"],
  ])("%s", (input, key) => expect(first(input)).toBe(key));
  it("tries owner/repo as a GitHub repository after the Registry name", () =>
    expect(all("github/github-mcp-server")).toContain("gh:github/github-mcp-server"));
  it("never reads a Registry name as a GitHub repository", () =>
    expect(all("io.github.alice/pg")).not.toContain("gh:io.github.alice/pg"));
  it.each([
    // option values are never the package or image
    ["docker run -v dir/file:/x org/real cat dir/file", "oci:org/real"],
    ["docker run -e TOKEN=secret --name x org/real", "oci:org/real"],
    ["uvx --python 3.12 real-pkg", "pypi:real-pkg"],
    ["uvx --from git-pkg git-cmd", "pypi:git-pkg"],
    ["npx --package @a/b@1 run-b", "npm:@a/b"],
    [
      'npx "--package=@modelcontextprotocol/server-brave-search" -- mcp-server-brave-search',
      "npm:@modelcontextprotocol/server-brave-search",
    ],
    ["npx @modelcontextprotocol/_server-brave-search", "npm:@modelcontextprotocol/_server-brave-search"],
    ["npx --package='@org/_tool@latest'", "npm:@org/_tool"],
    ['docker run "--rm" --user 1000:1000 org/img', "oci:org/img"],
    ['podman run "--rm" -u name:group org/img', "oci:org/img"],
    ["podman run -e 'LANG' '--user=name:group' 'org/img'", "oci:org/img"],
    ["npm exec -- @a/b", "npm:@a/b"],
    ["pipx run --spec real-pkg cmd", "pypi:real-pkg"],
  ])("%s", (input, key) => expect(all(input)).toEqual([key]));
  it("reads a look-alike GitHub host as a plain URL, never as the GitHub repository", () => {
    expect(all("https://evilgithub.com/github/github-mcp-server")).not.toContain("gh:github/github-mcp-server");
  });
  it("puts npm, PyPI and image of a bare word in one group, so two ecosystems naming different servers are ambiguous", () => {
    expect(parseTarget("fetch").groups[0]).toEqual(["npm:fetch", "pypi:fetch", "oci:fetch"]);
  });
  it("hides secrets in the echoed query", () => {
    const r = redact(
      "docker run -e GITHUB_TOKEN=ghp_abc --env=OTHER=oth_1 --api-key sk-1 https://u:p@x.com/mcp?key=k org/img",
    );
    for (const secret of ["ghp_abc", "oth_1", "sk-1", "u:p@", "key=k"]) expect(r).not.toContain(secret);
    expect(r).toContain("org/img");
  });

  it("redacts keys with underscores, and never swaps the host for one after an @ in the query", () => {
    const cases: [string, string][] = [
      ["npx example --api_key TEST_ONLY", "npx example --api_key …"],
      ["npx example --access_token=TEST_ONLY", "npx example --access_token=…"],
      ["https://one.example?email=test@two.example", "https://one.example"],
      ["https://user:pw@mcp.example.com/sse?key=abc", "https://mcp.example.com/sse"],
      ["npx -y @playwright/mcp@latest", "npx -y @playwright/mcp@latest"],
      ["npx token-tool", "npx token-tool"],
      ["Basic Memory", "Basic Memory"],
    ];
    for (const [i, o] of cases) expect(redact(i), i).toBe(o);
  });
});

describe("install targets", () => {
  it.each([
    "-g",
    "--global",
    "-D",
    "--save-dev",
    "--dev",
    "-S",
    "--save",
    "-E",
    "--save-exact",
    "--exact",
    "--workspaces",
  ])("npm treats %s as a flag without a value", (flag) => {
    for (const args of [flag + " @alice/pg", "@alice/pg " + flag]) {
      const target = parseTarget("npm install " + args);
      expect(target.groups).toEqual([["npm:@alice/pg"]]);
      expect(target.host.size).toBe(0);
    }
  });

  it.each([
    ["npm i -w fetch @alice/pg", ["npm:@alice/pg"]],
    ["npm install @alice/pg --workspace fetch", ["npm:@alice/pg"]],
    ["pnpm add --workspace fetch @alice/pg", ["npm:fetch", "npm:@alice/pg"]],
    ["pnpm add --filter fetch @alice/pg", ["npm:@alice/pg"]],
    ["yarn add -w fetch @alice/pg", ["npm:fetch", "npm:@alice/pg"]],
    ["yarn add --cwd fetch @alice/pg", ["npm:@alice/pg"]],
    ["pip install --target fetch bob-old --user", ["pypi:bob-old"]],
  ])("%s separates option values from packages", (command, keys) => {
    expect(parseTarget(command).groups).toEqual([keys]);
  });

  it.each([
    ["--loglevel", "warn"],
    ["--registry", "https://registry.npmjs.org"],
    ["--prefix", "fetch"],
    ["--tag", "next"],
    ["--cache", "cache"],
    ["--userconfig", ".npmrc"],
    ["--omit", "dev"],
    ["--include", "optional"],
    ["--workspace", "fetch"],
    ["-w", "fetch"],
    ["--install-strategy", "nested"],
    ["--save-prefix", "~"],
    ["--location", "project"],
    ["--before", "2025-01-01"],
    ["--fetch-retries", "2"],
    ["--cpu", "x64"],
    ["--allow-scripts", "fetch"],
    ["--min-release-age", "2"],
    ["--globalconfig", ".npmrc"],
    ["-C", "fetch"],
  ])("excludes %s and its value from the eight package limit", (option, value) => {
    const packages = "fetch a b c d e f @alice/pg";
    const expected = parseTarget("npm install " + packages).groups;
    for (const sep of [" ", "="]) {
      const command = "npm install " + packages + " " + option + sep + value;
      expect(parseTarget(command).groups).toEqual(expected);
      expect(parseTarget(command + " extra").targetLimit).toBe(8);
    }
  });

  it("reads all batches with at most five concurrent lookups", async () => {
    const { f } = fetcher();
    let active = 0,
      peak = 0;
    const client = new ScoreClient("https://synthfide.com/mcp", async (url) => {
      peak = Math.max(peak, ++active);
      try {
        return await f(url);
      } finally {
        active--;
      }
    });
    const result = await client.check("npm install fetch a b c d e f @alice/pg");
    expect(result.status).toBe("ambiguous");
    expect(result.candidates.map((c) => c.name)).toEqual(["io.github.npmside/fetch", "io.github.alice/pg"]);
    expect(peak).toBeLessThanOrEqual(5);
  });
});

describe("check_mcp", () => {
  it("keeps parameter evidence in the result and uses fixed words and the relevant date in the verdict", async () => {
    const changes = [
      { date: "2026-12-12", field: "tools", from: false, to: true },
      { date: "2026-12-08", field: "owner", from: "a", to: "b" },
      {
        date: "2026-12-10",
        field: "parameters",
        via: "https://example.com/mcp",
        from: [],
        to: ["payload"],
        server_text: { tool: "write_one", flagged: [{ name: "payload", kinds: ["command", "code"] }] },
      },
    ];
    const { call } = await connect({ report: { changes } });
    for (const [lang, notice, detail] of [
      ["zh", "最近有变化，建议重新确认", "新增参数可能接收命令或代码"],
      ["en", "Recent changes detected", "New parameters may accept commands or code"],
    ]) {
      const r = await call("check_mcp", { target: "io.github.github/github-mcp-server", lang });
      const out = r.structuredContent;
      expect(out.changes).toEqual(changes);
      expect(out.verdict_level).toBe("look");
      expect(out.verdict).toContain(notice);
      expect(out.verdict).toContain("2026-12-10");
      expect(out.summary.startsWith(out.verdict)).toBe(true);
      expect(r.content[0].text).toContain(detail);
      expect(r.content[0].text).not.toMatch(/write_one|payload|2026-12-12/);
    }
  });

  it("returns the dated list and one localized line without putting server text into the summary", async () => {
    const changes = [
      {
        date: "2026-12-09",
        field: "readOnlyHint",
        from: true,
        to: false,
        server_text: { tool: "write_one" },
        via: "https://example.com/mcp",
      },
      { date: "2026-12-08", field: "npm", from: ["old"], to: ["new"] },
      { date: "2026-12-07", field: "owner", from: null, to: "example" },
    ];
    const { call } = await connect({ report: { changes } });
    for (const [lang, line] of [
      ["en", "3 changes in the last 30 days involving read-only flags, npm package names, repository owner."],
      ["zh", "最近 30 天有 3 项变化，涉及只读标记、npm 包名、仓库所有者。"],
    ]) {
      const r = await call("check_mcp", { target: "io.github.github/github-mcp-server", lang });
      expect(r.structuredContent.changes).toEqual(changes);
      expect(r.structuredContent.summary.split("\n")).toEqual([expect.stringContaining("95/100"), line]);
      expect(r.content[0].text.split("\n")).toContain(line);
      expect(r.content[0].text).not.toContain("write_one");
    }
  });

  it.each([
    ["pypi", "PyPI package names", "PyPI 包名"],
    ["oci", "container image names", "镜像名"],
    ["package", "other packages", "其他安装包"],
    ["registry", "package sources", "安装包来源"],
    ["parameters", "tool parameters", "工具参数"],
    ["remotes", "remote addresses", "远程地址"],
    ["transport", "connection methods", "连接方式"],
    ["namespace", "Registry publisher", "Registry 发布方"],
    ["repository", "repository address", "仓库地址"],
    ["tools", "listed tools", "工具清单"],
    ["destructiveHint", "delete or overwrite flags", "删除或覆盖标记"],
  ])("names the changed field %s in both languages", async (field, en, zh) => {
    const { call } = await connect({ report: { changes: [{ field, date: "2026-12-09", from: "one", to: "two" }] } });
    const target = "io.github.github/github-mcp-server";
    expect((await call("check_mcp", { target })).structuredContent.summary).toContain(
      "1 change in the last 30 days involving " + en,
    );
    expect((await call("check_mcp", { target, lang: "zh" })).structuredContent.summary).toContain(
      "最近 30 天有 1 项变化，涉及" + zh,
    );
  });

  it("returns changes even before the first evidence scan has a timestamp", async () => {
    const changes = [{ field: "npm", date: "2026-12-09", from: ["alpha"], to: ["beta"] }];
    const { call } = await connect({ report: { score: null, tier: null, checked_at: null, changes } });
    const r = await call("check_mcp", { target: "io.github.github/github-mcp-server" });
    expect(r.structuredContent).toMatchObject({ status: "insufficient_evidence", changes });
    expect(r.structuredContent).not.toHaveProperty("checked_at");
  });

  it("omits the notice on empty and older reports", async () => {
    for (const changes of [undefined, []]) {
      const { call } = await connect({ report: { changes } });
      const r = await call("check_mcp", { target: "io.github.github/github-mcp-server" });
      expect(r.structuredContent).not.toHaveProperty("changes");
      expect(r.content[0].text).not.toContain("in the last 30 days");
    }
  });

  it("is listed, read-only, with an output schema", async () => {
    const { c } = await connect();
    const t = (await c.listTools()).tools.find((x) => x.name === "check_mcp")!;
    expect(t.annotations?.readOnlyHint).toBe(true);
    expect(t.outputSchema).toBeTruthy();
  });

  it("finds a scored server from its GitHub URL and its container command", async () => {
    const { call } = await connect();
    for (const target of [
      "https://github.com/github/github-mcp-server",
      "docker run -i --rm ghcr.io/github/github-mcp-server:2.3.0",
    ]) {
      const r = await call("check_mcp", { target });
      expect(r.structuredContent).toMatchObject({
        status: "scored",
        name: "io.github.github/github-mcp-server",
        score: 95,
      });
      expect(r.structuredContent.summary).toMatch(/95\/100/);
    }
  });

  it("answers 'not scored yet' for a Registry server without a score, never 'not found'", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "npx -y @alice/pg" });
    expect(r.isError).toBeFalsy();
    expect(r.structuredContent).toMatchObject({
      status: "unscored",
      name: "io.github.alice/pg",
      score: null,
      matched_by: "npm package",
    });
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
    expect((await call("check_mcp", { target: "io.github.github/github-mcp-server" })).structuredContent).toMatchObject(
      { status: "scored", score: 95 },
    );
    expect((await call("check_mcp", { target: "io.github.nobody/nothing" })).structuredContent.status).toBe(
      "not_found",
    );
  });

  it("stays short: the text answer is under 900 characters", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "io.github.github/github-mcp-server", lang: "zh" });
    expect(r.content[0].text.length).toBeLessThan(900);
    expect(r.content[0].text).toMatch(/不是安全审计/);
  });
});

describe("regressions", () => {
  it("a look-alike GitHub host never gets the official repository's score", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "https://evilgithub.com/github/github-mcp-server" });
    expect(r.structuredContent.score).toBeNull();
    expect(r.structuredContent.name).toBeUndefined();
  });
  it("another path on a known host is only a candidate to confirm, not that server's score", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "https://mcp.notion.com/other" });
    expect(r.structuredContent).toMatchObject({ status: "ambiguous", score: null });
    expect(r.structuredContent.candidates.map((x: any) => x.name)).toEqual(["com.notion/mcp"]);
    expect(r.structuredContent.summary).toMatch(/No exact match/);
    expect((await call("check_mcp", { target: "https://mcp.notion.com:8443/mcp" })).structuredContent.status).toBe(
      "ambiguous",
    );
  });
  it("names that differ only by letter case: the exact spelling, otherwise ask", async () => {
    const { call } = await connect();
    expect((await call("check_mcp", { target: "com.demo/foo" })).structuredContent).toMatchObject({
      status: "unscored",
      name: "com.demo/foo",
    });
    expect((await call("check_mcp", { target: "com.demo/Foo" })).structuredContent).toMatchObject({
      status: "unscored",
      name: "com.demo/Foo",
    });
    expect((await call("check_mcp", { target: "com.demo/FOO" })).structuredContent.status).toBe("ambiguous");
  });
  it("a bare word that is an npm package of one server and a PyPI package of another is ambiguous", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "fetch" });
    expect(r.structuredContent.status).toBe("ambiguous");
    expect(r.structuredContent.candidates.map((x: any) => x.name).sort()).toEqual([
      "io.github.npmside/fetch",
      "io.github.pyside/fetch",
    ]);
    expect((await call("check_mcp", { target: "uvx fetch" })).structuredContent.name).toBe("io.github.pyside/fetch");
  });
  it("never echoes secrets from a pasted command", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", {
      target: "docker run -e GITHUB_PERSONAL_ACCESS_TOKEN=ghp_secret ghcr.io/github/github-mcp-server",
    });
    expect(r.structuredContent.status).toBe("scored");
    expect(JSON.stringify(r)).not.toContain("ghp_secret");
  });
  it("a server listed as scored whose data is missing is an error to retry, not 'not scored'", async () => {
    const { f } = fetcher();
    const sh = shard("name:io.github.alice/pg");
    const g = async (u: string) =>
      u.endsWith(`/find/${sh}.json`)
        ? Response.json({
            ...SMALL.find[sh],
            s: { ...SMALL.find[sh].s, "io.github.alice/pg": ["", 80, true, "package", "active", null, ""] },
          })
        : f(u);
    const server = createServer(new ScoreClient("https://synthfide.com/mcp", g));
    const [a, b] = InMemoryTransport.createLinkedPair();
    const c = new Client({ name: "t", version: "0" });
    await Promise.all([server.connect(a), c.connect(b)]);
    const r: any = await c.callTool({ name: "check_mcp", arguments: { target: "io.github.alice/pg" } });
    expect(r.isError).toBe(true);
    expect(r.content[0].text).toMatch(/being updated/);
  });
  it("words that are names of object properties are just words", async () => {
    const { call } = await connect();
    for (const q of ["constructor", "__proto__ toString"])
      expect((await call("search_servers", { query: q })).isError).toBeFalsy();
    expect((await call("check_mcp", { target: "constructor" })).structuredContent.status).toBe("not_found");
  });
  it("facts() of a name that only differs by case from two servers is unknown, never one of them", async () => {
    const { f } = fetcher();
    const c = new ScoreClient("https://synthfide.com/mcp", f);
    expect(await c.facts("com.demo/FOO")).toBeUndefined();
    expect((await c.facts("com.demo/foo"))?.name).toBe("com.demo/foo");
  });
  it("does not suggest servers that match only some of the words", async () => {
    const { call } = await connect();
    expect((await call("check_mcp", { target: "postgres nothingmatcheshere" })).structuredContent.status).toBe(
      "not_found",
    );
    expect((await call("check_mcp", { target: "postgres query" })).structuredContent.candidates[0].name).toBe(
      "io.github.alice/pg",
    );
  });
  it("second review: env values are hidden even when doubled or quoted, and quoted values never become the image", async () => {
    expect(redact("docker run -e TOKEN==abc org/img")).toBe("docker run -e TOKEN=… org/img");
    expect(redact('docker run -e TOKEN="a b" org/img')).toBe("docker run -e TOKEN=… org/img");
    expect(redact("X='q r' npx pkg")).toBe("X=… npx pkg");
    expect(redact("pipx run Bob_Old==1.0")).toContain("Bob_Old==1.0");
    expect(parseTarget('docker run -e TOKEN="a b" ghcr.io/github/github-mcp-server').groups).toEqual([
      ["oci:ghcr.io/github/github-mcp-server"],
    ]);
  });
  it("second review: a word that matches nothing means no suggestions, also past the words a search reads", async () => {
    const { call } = await connect();
    expect((await call("check_mcp", { target: "postgres query tools zzzunknown" })).structuredContent.status).toBe(
      "not_found",
    );
    const eight = "alpha beta gamma delta epsilon zeta theta kappa";
    expect((await call("check_mcp", { target: eight })).structuredContent.candidates[0].name).toBe(
      "io.github.many/words",
    );
    expect((await call("check_mcp", { target: eight + " zzzunknown" })).structuredContent.status).toBe("not_found"); // the 9th word is past what a search reads
  });
  it("second review: search results carry titles without one request per result", async () => {
    const { f, calls } = fetcher();
    const server = createServer(new ScoreClient("https://synthfide.com/mcp", f));
    const [a, b] = InMemoryTransport.createLinkedPair();
    const c = new Client({ name: "t", version: "0" });
    await Promise.all([server.connect(a), c.connect(b)]);
    const r: any = await c.callTool({ name: "search_servers", arguments: { query: "postgres" } });
    expect(r.structuredContent.results[0]).toMatchObject({ name: "io.github.alice/pg", title: "Postgres tools" });
    expect(calls.filter((u) => u.includes("/find/"))).toHaveLength(0);
  });
  it("candidates say whether each is scored, short of evidence or not scored yet", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "https://server.host.com" });
    for (const x of r.structuredContent.candidates)
      expect(["scored", "insufficient_evidence", "unscored"]).toContain(x.status);
  });
});

describe("fixes from the third review", () => {
  it("quoted NAME=value is hidden whole, with or without -e", () => {
    for (const cmd of [
      'docker run -e "TOKEN=abc def" org/img',
      'docker run --env="TOKEN=abc def" org/img',
      "docker run --env='TOKEN=abc def' org/img",
      '"API_TOKEN=abc def" npx pkg',
    ])
      expect(redact(cmd)).not.toMatch(/abc|def/);
  });
  it("a value-taking docker option never makes its value the image", () => {
    expect(parseTarget("docker run --health-cmd healthcheck org/real")).toMatchObject({ groups: [["oci:org/real"]] });
    expect(parseTarget("docker run --health-cmd healthcheck org/real").host.has("oci:org/real")).toBe(true); // an option outside the short list: only a candidate
  });
  it("a query is trimmed exactly as lookup.py trims, so no other key can match", async () => {
    const { call } = await connect();
    expect((await call("check_mcp", { target: "  npx -y @alice/pg \n" })).structuredContent.name).toBe(
      "io.github.alice/pg",
    );
    expect((await call("check_mcp", { target: "@alice/pg\u00a0" })).structuredContent.name).toBeUndefined();
  });
  it("after an unknown option, what follows is only a candidate", () => {
    const t = parseTarget("npx --some-new-flag value @scope/pkg");
    expect(t.groups).toEqual([["npm:value"]]);
    expect(t.host.has("npm:value")).toBe(true);
  });
});

describe("fixes from the fourth review", () => {
  it("a URL with ./ or ../ segments is never read as a repository or remote", () => {
    for (const u of [
      "https://github.com/github/github-mcp-server/../../alice/pg",
      "https://github.com/a/b/%2e%2e/c",
      "https://x.com/./mcp",
    ]) {
      expect(norm("gh", u)).toBeUndefined();
      expect(norm("url", u)).toBeUndefined();
    }
    expect(norm("gh", "https://github.com/a/b/tree/main/x..y")).toBe("gh:a/b");
  });
  it("an npm alias asks for a package name or public link without searching", async () => {
    const { call, calls } = await connect();
    for (const [lang, message] of [
      ["en", "Paste just the package name or a public link."],
      ["zh", "请只粘贴包名或公开链接。"],
    ]) {
      for (const target of ["npx fetch@npm:@alice/pg", "demo.tgz@npm:@org/fetch.tgz", "npm install hello@npm:demo"]) {
        const result = (await call("check_mcp", { target, lang })).structuredContent;
        expect(result).toMatchObject({
          status: "not_found",
          verdict_level: "none",
          verdict: message,
          summary: message,
        });
        expect(result.name).toBeUndefined();
        expect(result.candidates).toBeUndefined();
      }
    }
    expect(calls).toEqual([]);
  });
  it.each(V.norm.filter(([kind, raw]: string[]) => kind === "npm" && /@npm:/i.test(raw)))(
    "%s alias has no lookup keys: %s",
    (_, raw, key) => {
      expect(key).toBeNull();
      expect(norm("npm", raw)).toBeUndefined();
      for (const prefix of ["npx ", "npx --package=", "npm install ", ""]) {
        expect(parseTarget(prefix + raw).groups, prefix + raw).toEqual([]);
      }
    },
  );
  it("-eNAME=value is hidden", () => {
    expect(redact("docker run -eDB_PASS=abc org/img")).not.toContain("abc");
  });
});

describe("fixes from the fifth review", () => {
  it("docker.io/<host>/... is a Docker Hub image, not the image on that host", () => {
    expect(norm("oci", "docker.io/ghcr.io/github/github-mcp-server")).toBe(
      "oci:docker.io/ghcr.io/github/github-mcp-server",
    );
    expect(parseTarget("docker run docker.io/ghcr.io/github/github-mcp-server").groups).toEqual([
      ["oci:docker.io/ghcr.io/github/github-mcp-server"],
    ]);
    expect(norm("oci", "docker.io/library/node:20")).toBe("oci:node");
    expect(norm("oci", "docker.io/mcp/fetch")).toBe("oci:mcp/fetch");
  });
  it("without the lookup files, the answer does not claim a Registry status it never read", async () => {
    const { call } = await connect({ noLookup: true });
    const r = (await call("check_mcp", { target: "io.github.github/github-mcp-server" })).structuredContent;
    expect(r.registry_status ?? "").toBe("");
  });
  it("a github.com URL with a port is not read as a GitHub repository", () => {
    expect(norm("gh", "https://github.com:8443/github/github-mcp-server")).toBeUndefined();
  });
  it('-e"NAME=value with spaces" is hidden', () => {
    expect(redact('docker run -e"TOKEN=abc def" org/img')).not.toMatch(/abc|def/);
  });
});

describe("fixes from the sixth review", () => {
  it("a backslash-escaped space keeps a value in one word, hidden whole, and makes the command only a candidate", () => {
    expect(redact("docker run -e TOKEN=a\\ secret org/real")).not.toContain("secret");
    const t = parseTarget("docker run -e TOKEN=a\\ ghcr.io/github/github-mcp-server org/real");
    expect(t.groups).toEqual([["oci:org/real"]]);
    expect(t.host.has("oci:org/real")).toBe(true);
  });
  it("a package from another registry or index is only a candidate", () => {
    for (const cmd of [
      "npx --registry=https://alt.test fetch",
      "npx --registry https://alt.test fetch",
      "uvx --index-url https://alt.test/simple fetch",
      "uvx --default-index https://alt.test fetch",
      "pipx run --index-url https://alt.test fetch",
    ]) {
      const t = parseTarget(cmd);
      expect(t.groups.flat().length).toBe(1);
      expect(t.host.has(t.groups[0][0])).toBe(true);
    }
    expect(parseTarget("npx -y fetch").host.size).toBe(0);
  });
  it("without the lookup files, no match is not reported as absent from the Registry", async () => {
    const { call } = await connect({ noLookup: true });
    const r = (await call("check_mcp", { target: "io.github.nobody/nothing" })).structuredContent;
    expect(r.status).toBe("not_found");
    expect(r.summary).toContain("unknown");
  });
});

describe("fixes from the seventh review", () => {
  it("a no-break space is part of a word, as in a shell, and makes the command only a candidate", () => {
    const cmd = "docker run -e TOKEN=a\u00a0ghcr.io/github/github-mcp-server org/real";
    const t = parseTarget(cmd);
    expect(t.groups).toEqual([["oci:org/real"]]);
    expect(t.host.has("oci:org/real")).toBe(true);
    expect(redact(cmd)).not.toContain("ghcr.io");
  });
  it("--registry after the package still makes it only a candidate", () => {
    for (const cmd of [
      "npm exec fetch --registry=https://alt.test",
      "npx fetch --registry https://alt.test",
      "uvx fetch --index-url https://alt.test",
    ]) {
      const t = parseTarget(cmd);
      expect(t.host.has(t.groups[0][0])).toBe(true);
    }
  });
  it("answers never echo a pasted command, only what was read from it", async () => {
    const { call } = await connect();
    const r = (await call("check_mcp", { target: "docker run -e TOKEN=sekrit --rm org/nothing-here" }))
      .structuredContent;
    expect(r.query).toBe("org/nothing-here");
    expect(JSON.stringify(r)).not.toContain("sekrit");
  });
  it("a query of more than 8 words says it was not searched, rather than that nothing exists", async () => {
    const { call } = await connect();
    const r = (await call("check_mcp", { target: "alpha beta gamma delta epsilon zeta theta kappa many" }))
      .structuredContent;
    expect(r.status).toBe("not_found");
    expect(r.summary).toContain("not searched");
  });
});

describe("fixes from the eighth review", () => {
  it("a tarball, git or path spec is not a registry package, and its secrets are never echoed", async () => {
    expect(norm("npm", "https://alt.test/x.tgz?token=sekrit")).toBeUndefined();
    expect(norm("npm", "git+https://github.com/a/b")).toBeUndefined();
    const { call } = await connect();
    const r = (await call("check_mcp", { target: "npx https://alt.test/x.tgz?token=sekrit" })).structuredContent;
    expect(JSON.stringify(r)).not.toContain("sekrit");
  });
  it("a carriage return or any control character makes a command only a candidate", () => {
    const t = parseTarget("docker run -e TOKEN=a\rghcr.io/github/github-mcp-server org/real");
    expect(t.groups.flat().every((k) => t.host.has(k))).toBe(true);
    expect(t.groups.flat()).not.toContain("oci:ghcr.io/github/github-mcp-server");
  });
  it("a PyPI requirement that installs from a URL is not the PyPI package", () => {
    expect(norm("pypi", "fetch @ https://alt.test/fetch-1.tar.gz")).toBeUndefined();
    expect(parseTarget("uvx --from 'fetch @ https://alt.test/fetch-1.tar.gz' fetch").groups).toEqual([]);
    expect(norm("pypi", "fetch[cli]>=1")).toBe("pypi:fetch");
  });
  it("without the lookup files, a command never gets a score directly", async () => {
    const { call } = await connect({ noLookup: true });
    for (const target of [
      "npm exec io.github.github/github-mcp-server --registry=https://alt.test",
      "docker run io.github.github/github-mcp-server",
    ]) {
      const r = (await call("check_mcp", { target })).structuredContent;
      expect(r.status).not.toBe("scored");
      expect(r.score ?? null).toBeNull();
    }
    expect((await call("check_mcp", { target: "io.github.github/github-mcp-server" })).structuredContent.status).toBe(
      "scored",
    ); // a bare name still gets its score
  });
});

describe("fixes from the ninth review: only a plain command is read exactly", () => {
  const exact = (cmd: string) => {
    const t = parseTarget(cmd);
    return t.groups.flat().filter((k) => !t.host.has(k));
  };
  it("shell syntax makes the whole command only a candidate, and nothing from it is echoed", async () => {
    const cmd = "docker run -e TOKEN=$(echo sekrit ) org/real";
    expect(exact(cmd)).toEqual([]);
    const { call } = await connect();
    expect(JSON.stringify((await call("check_mcp", { target: cmd })).structuredContent)).not.toContain("sekrit");
  });
  it("an option after the package name makes it a candidate (npm reads it)", () => {
    expect(exact("npm exec fetch --package=other")).toEqual([]);
    expect(exact("npx -y fetch -- --package=other")).toEqual(["npm:fetch"]); // after -- it belongs to the tool
    expect(exact("npx -y @modelcontextprotocol/server-filesystem /tmp")).toEqual([
      "npm:@modelcontextprotocol/server-filesystem",
    ]);
  });
  it("local archives cannot identify a public npm package", () => {
    for (const file of ["fetch.tgz", "fetch-1.0.0.tar.gz", "fetch.TAR", "fetch@local.tgz"]) {
      for (const command of ["npx -y ", "npm exec ", "npm install -g "])
        expect(exact(command + file), command + file).toEqual([]);
      expect(parseTarget("npx --package=" + file + " app").groups).toEqual([]);
    }
  });
  it("a version that is a URL or git spec is not the registry package", () => {
    expect(norm("npm", "fetch@https://alt.test/x.tgz")).toBeUndefined();
    expect(norm("npm", "fetch@^1.2.3")).toBe("npm:fetch");
  });
  it("arguments of a command that matched nothing are never echoed", async () => {
    const { call } = await connect();
    const r = (await call("check_mcp", { target: 'npx https://alt.test/x.tgz -H "Authorization: Bearer sekrit"' }))
      .structuredContent;
    expect(JSON.stringify(r)).not.toContain("sekrit");
  });
  it("accepts long remote URLs", async () => {
    const { call } = await connect();
    const r = await call("check_mcp", { target: "https://example.com/" + "a".repeat(1500) });
    expect(r.isError).toBeFalsy();
  });
});

describe("fixes from the tenth review: only listed options are read for sure", () => {
  const exact = (cmd: string) => {
    const t = parseTarget(cmd);
    return t.groups.flat().filter((k) => !t.host.has(k));
  };
  it("brackets (globs) make a command only a candidate", () => {
    expect(exact("docker run --name app[12] ghcr.io/github/github-mcp-server")).toEqual([]);
  });
  it("an npm option abbreviation (--reg) makes it a candidate", () => {
    expect(exact("npm exec --reg=https://alt.test fetch")).toEqual([]);
    expect(exact("npx -y fetch")).toEqual(["npm:fetch"]);
    expect(exact("docker run -i --rm -e TOKEN=x ghcr.io/github/github-mcp-server")).toEqual([
      "oci:ghcr.io/github/github-mcp-server",
    ]);
  });
  it("an unlisted option counts even when the package is named with --package or --from", () => {
    expect(exact("npx --package=fetch --reg=https://alt.test fetch")).toEqual([]);
    expect(exact("uvx --from fetch --index-url https://alt.test fetch")).toEqual([]);
  });
  it("two packages in one command make it a candidate (which one runs is not known)", () => {
    expect(exact("npx --package=chrome-devtools-mcp --package=@playwright/mcp -- chrome-devtools-mcp")).toEqual([]);
    expect(exact("npx -p a -p b b")).toEqual([]);
    expect(exact("npx -p a --package b b")).toEqual([]);
    expect(exact("npx --package=@playwright/mcp -- mcp")).toEqual([]); // the package is named but the program that runs is not known
  });
  it("arguments after a launcher are never echoed, even plain words", async () => {
    const { call } = await connect();
    const r = (await call("check_mcp", { target: "npx missing sekrit" })).structuredContent;
    expect(JSON.stringify(r)).not.toContain("sekrit");
  });
  it("accepts remote URLs up to 4096 characters", async () => {
    const { call } = await connect();
    expect((await call("check_mcp", { target: "https://example.com/" + "a".repeat(3970) })).isError).toBeFalsy();
  });
});

describe("fixes from the twelfth and thirteenth reviews: which program runs must be known", () => {
  const exact = (cmd: string) => {
    const t = parseTarget(cmd);
    return t.groups.flat().filter((k) => !t.host.has(k));
  };
  it("several commands on separate lines are only candidates", () => {
    expect(exact("npx -- @playwright/mcp --help\nnpx -y chrome-devtools-mcp")).toEqual([]);
    expect(exact("npx -y @playwright/mcp")).toEqual(["npm:@playwright/mcp"]);
  });
  it("--package, --from or --spec names a package but not the program that runs: only a candidate", () => {
    expect(exact("npx -y --package=@playwright/mcp -- docker run -i --rm ghcr.io/github/github-mcp-server")).toEqual(
      [],
    );
    expect(exact("npx -y --package=@playwright/mcp -- mcp run server.py")).toEqual([]);
    expect(exact("npx -p fetch fetch")).toEqual([]);
    expect(exact("uvx --from mcp-server-fetch mcp-server-fetch")).toEqual([]);
    expect(exact("pipx run --spec mcp-server-fetch mcp-server-fetch")).toEqual([]);
    const t = parseTarget("npx -y --package=@playwright/mcp -- mcp run server.py");
    expect(t.groups.flat()).toContain("npm:@playwright/mcp"); // still offered as a candidate
  });
  it("the plain forms are still read exactly", () => {
    expect(exact("uvx mcp-server-fetch")).toEqual(["pypi:mcp-server-fetch"]);
    expect(exact("pipx run mcp-server-fetch")).toEqual(["pypi:mcp-server-fetch"]);
    expect(exact("docker run -i --rm -e A=1 -e B=2 ghcr.io/github/github-mcp-server")).toEqual([
      "oci:ghcr.io/github/github-mcp-server",
    ]);
  });
});

describe("search_servers", () => {
  it("matches descriptions and puts the publisher's own server first", async () => {
    const { call } = await connect();
    expect((await call("search_servers", { query: "postgres database" })).structuredContent.results[0].name).toBe(
      "io.github.alice/pg",
    );
    expect((await call("search_servers", { query: "github" })).structuredContent.results[0].name).toBe(
      "io.github.github/github-mcp-server",
    );
  });
});
