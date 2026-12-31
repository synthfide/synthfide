import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { ScoreClient } from "../src/data.js";
import { findInput, findTool, needWords } from "../src/find-tool.js";
import { buildIndex, place } from "../src/find-index.js";
import { createServer } from "../src/server.js";
import { findResult, SERVER_INSTRUCTIONS } from "../src/tools.js";
import { handle } from "../src/worker.js";
import catalog from "../src/trial-catalog.generated.js";

const rules = JSON.parse(readFileSync(new URL("../../mcp-score/find_tool.json", import.meta.url), "utf8"));
const now = new Date("2026-12-21T01:00:00Z");
const [ms, cf, sv] = Object.keys(catalog) as (keyof typeof catalog)[];
const local = { kind: "local", package: { type: "npm", id: "pkg" } };
const op = (name = "read_page", marked = "reads", terms = ["page"]) => ({ name, terms, marked });
const remote = (domain: string | null = "example.com", operations = [op()]) => ({
  kind: "remote",
  domain,
  declared_keys: false,
  read_at: "2026-12-20T10:00:00Z",
  operations,
  marks: Object.fromEntries(
    ["reads", "writes", "writes_not_delete", "deletes", "unmarked"].map((k) => [
      k,
      operations.filter((op) => op.marked === k).length,
    ]),
  ),
});
const server = (ways: object[] = [remote()], score: number | null = 50, terms = ["page"]) => ({
  terms,
  score,
  ways,
  has_page: true,
  unconfirmed: false,
  usage_30d: null,
});
type Rows = Record<string, ReturnType<typeof server> | object>;

function fixture(rows: Rows) {
  const build = createHash("sha256").update(JSON.stringify(rows)).digest("hex");
  const files: Record<string, any> = Object.fromEntries(buildIndex(rules, rows, build));
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const file = url.split("/need/")[1]?.split(".")[0];
    if (!file) throw Error("Unexpected request");
    return Response.json(files[file] ?? {});
  });
  return { files, fetch, client: new ScoreClient(undefined, fetch) };
}

const query = (rows: Rows, fields = {}) =>
  findTool(fixture(rows).client, findInput.parse({ need: "page", ...fields }), now);
const names = async (rows: Rows) => (await query(rows)).results.map((r) => r.name);
const run = (key: keyof typeof catalog, statuses: (string | null)[], date = "2026-12-21") => {
  const group = catalog[key],
    at = date + "T00:00:00Z";
  const results = group.tasks.flatMap(({ id }, i) => {
    const status = statuses[i] ?? null;
    if (status === "missing") return [];
    const result = { id, at, status, reason: { en: "Test", zh: "测试" } };
    if (status === "connection_failed")
      return [{ ...result, attempted: false, stopped_at: "connect", completed_at: at }];
    return [
      status === null
        ? { ...result, attempted: false, stopped_at: "read_only" }
        : { ...result, attempted: true, completed_at: at, ms: 1 },
    ];
  });
  return { ...group, date, listed: true, connected: true, list_at: at, list_ms: 1, results };
};
function exercised(key: keyof typeof catalog, statuses: (string | null)[], older: ReturnType<typeof run>[] = []) {
  const latest = run(key, statuses);
  return {
    ...remote("same.com", [op(latest.tool)]),
    endpoint: latest.endpoint,
    trial: { latest, last_7d: [latest, ...older] },
  };
}

describe("find_tool", () => {
  it("documents the exact find_tool input", () => {
    expect(Object.keys(findInput.shape)).toEqual(["need", "connect", "no_sign_in", "read_only", "limit", "lang"]);
    expect(findInput.safeParse({ need: "page", intent: "discover" }).success).toBe(false);
    for (const [lang, paths] of [
      ["en", ["../README.md", "../../README.md"]],
      ["zh", ["../README.zh-CN.md", "../../README.zh.md"]],
    ] as const) {
      for (const text of [
        SERVER_INSTRUCTIONS,
        ...paths.map((p) => readFileSync(new URL(p, import.meta.url), "utf8")),
      ]) {
        expect(text.replaceAll("`", "")).toContain(
          lang === "en" ? "find_tool does not accept intent" : "find_tool 不接受 intent",
        );
        expect(text).not.toMatch(/Every (lookup )?tool (also )?takes an optional|每个查询工具还接受/);
      }
    }
  });

  it("uses shared English phrase vectors", async () => {
    const vectors = JSON.parse(readFileSync(new URL("./fixtures/find_terms.json", import.meta.url), "utf8"));
    for (const [need, expected, phrases] of vectors) {
      expect(needWords(need, rules), need).toEqual(expected);
      expect((await query({ "a/a": server() }, { need })).ignored_sign_in_phrases, need).toEqual(phrases);
    }
  });

  it("explains ignored phrases in the requested language without enabling the filter", async () => {
    const rows = { "a/a": server([{ ...remote(), declared_keys: true }]) };
    for (const lang of ["zh", "en"]) {
      const answer = await query(rows, { need: "page LOG IN", lang });
      expect(answer.status).toBe("found");
      expect(answer.conclusion).toContain(lang === "zh" ? "没有用来匹配" : "excluded from matching");
      expect(answer.conclusion).toContain("no_sign_in");
      expect(answer.conclusion).toContain("read logs");
      expect((await query({}, { need: "read logs", lang })).conclusion).not.toContain("no_sign_in");
    }
  });

  it("reads three small files once and keeps them for the next question", async () => {
    const { client, fetch } = fixture({
      "a/a": server([remote(null, [op("read_page", "reads", ["article", "page"])])]),
    });
    const input = findInput.parse({ need: "page" });
    expect((await findTool(client, input)).results[0].server_text.matched_operation).toBe("read_page");
    await findTool(client, input);
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("reads again once when a new build replaced the files, and refuses lasting damage", async () => {
    const { files, client, fetch } = fixture({ "a/a": server() });
    const input = findInput.parse({ need: "page" }),
      key = "w" + place("page");
    expect((await findTool(client, input)).status).toBe("found");
    // The next build hides the public list. Another word brings a file of the new build beside the old rules.
    for (const k of Object.keys(files)) delete files[k];
    Object.assign(
      files,
      fixture({ "a/a": server([{ kind: "remote", domain: null, declared_keys: false }], 50, ["page", "article"]) })
        .files,
    );
    expect(await findTool(client, findInput.parse({ need: "article" }))).toMatchObject({
      status: "insufficient_evidence",
      results: [],
      unverified_candidates: [{ server_text: { matched_operation: null } }],
    });
    files[key] = { ...files[key], build: "0" };
    await expect(findTool(new ScoreClient(undefined, fetch), input)).rejects.toThrow();
    files[key] = {};
    await expect(findTool(new ScoreClient(undefined, fetch), input)).rejects.toThrow();
  });

  it("stays small: a question reads at most 24 words and a dozen servers, whatever the number of matches", async () => {
    const many = Array.from({ length: 30 }, (_, k) => "zz" + String.fromCharCode(97 + (k % 26), 97 + ((k * 7) % 26)));
    const { client, fetch } = fixture(
      Object.fromEntries(
        Array.from({ length: 1500 }, (_, i) => [
          "com.test/" + i,
          server([remote("d" + (i % 5) + ".com")], i % 100, many),
        ]),
      ),
    );
    expect((await findTool(client, findInput.parse({ need: many.join(" ") }))).status).toBe("found");
    expect(fetch.mock.calls.length).toBeLessThanOrEqual(1 + 24 + 12);
  });

  it("rejects malformed evidence before matching constraints", async () => {
    for (const patch of [
      { read_at: "bad" },
      { read_at: "2026-02-30T00:00:00Z" },
      { declared_keys: "false" },
      { operations: [op("read", "invalid")] },
      { marks: { ...remote().marks, reads: 0 } },
    ])
      await expect(query({ "a/a": server([{ ...remote(), ...patch }]) })).rejects.toThrow();
    const way = exercised(ms, ["passed"]);
    await expect(
      query({ [ms]: server([{ ...way, trial: { ...way.trial, last_7d: [{ status: "bad" }] } }]) }),
    ).rejects.toThrow();
  });

  it("enforces each hard condition independently", async () => {
    const hidden = { kind: "remote", domain: null, declared_keys: false };
    const unknown = { ...remote(), declared_keys: null };
    expect((await query({ "a/a": server([unknown]) })).results[0].sign_in).toBe("unknown");
    for (const way of [unknown, local, hidden, { ...remote(), declared_keys: true }])
      expect(await query({ "a/a": server([way]) }, { no_sign_in: true })).toMatchObject({
        status: "constraint_conflict",
        results: [],
        unverified_candidates: [],
        excluded: { connect: 0, no_sign_in: 1, read_only: 0 },
      });
    for (const way of [local, hidden, remote(null, []), remote(null, [op("page", "unmarked")])])
      expect(await query({ "a/a": server([way]) }, { read_only: true })).toMatchObject({
        status: "constraint_conflict",
        results: [],
        unverified_candidates: [],
        excluded: { connect: 0, no_sign_in: 0, read_only: 1 },
      });
  });

  it("validates Unicode length, choices and the combined limit", async () => {
    expect(findInput.parse({ need: "😀".repeat(200) })).toMatchObject({ connect: "any", limit: 3, lang: "en" });
    for (const bad of [
      { need: "" },
      { need: "字".repeat(201) },
      { limit: 0 },
      { limit: 4 },
      { limit: 1.5 },
      { connect: "web" },
      { lang: "fr" },
      { read_only: 1 },
      { no_sign_in: "false" },
    ]) {
      expect(findInput.safeParse({ need: "page", ...bad }).success).toBe(false);
    }
    const rows = { "a/a": server(), "b/b": server([local]), "c/c": server([local]), "d/d": server([local]) };
    for (const limit of [1, 2, 3]) {
      const r = await query(rows, { limit });
      expect(r.results).toHaveLength(1);
      expect(r.unverified_candidates).toHaveLength(limit - 1);
    }
  });

  it("translates the task and leaves constraints to fields", async () => {
    expect(needWords("读取网页正文，不要登录", rules)).toEqual(
      expect.arrayContaining(["read", "page", "web", "html", "fetch", "get"]),
    );
    expect(needWords("只读 不要 登录 免登录 remote local no_sign_in read_only", rules)).toEqual([]);
    expect((await query({}, { need: "只读" })).conclusion).toContain("no_sign_in");
    expect((await query({}, { need: "weather" })).status).toBe("no_match");
    expect((await query({ "x/y": server([local]) }, { need: "读取网页正文，不要登录" })).status).toBe(
      "insufficient_evidence",
    );
  });

  it("ignores oversized postings only and never uses an early cutoff", async () => {
    const many = Array.from({ length: 2001 }, (_, i) => "com.test/" + String(i).padStart(4, "0"));
    const rows = Object.fromEntries(
      many.slice(0, 2000).map((n, i) => [n, server(i === 1999 ? [remote()] : [local], 50, ["page", "docs"])]),
    );
    const more = { ...rows, [many[2000]]: server([local], 50, ["docs"]) };
    const answer = await query(more, { need: "docs page", limit: 1, read_only: true });
    expect(answer.ignored_words).toEqual(["docs"]);
    expect(answer.results[0].name).toBe(many[1999]);
    expect((await query(more, { need: "docs" })).status).toBe("need_information");
  });

  it.each(["local", "remote"] as const)("filters by connect=%s alone", async (connect) => {
    const rows = { "a/a": server([local]), "b/b": server([remote()]) };
    const answer = await query(rows, { connect });
    expect([...answer.results, ...answer.unverified_candidates].map((r) => r.way.connect)).toEqual([connect]);

    const opposite = connect === "local" ? remote() : local;
    expect(await query({ "a/a": server([opposite]) }, { connect })).toMatchObject({
      status: "constraint_conflict",
      results: [],
      unverified_candidates: [],
      excluded: { connect: 1, no_sign_in: 0, read_only: 0 },
    });
  });

  it("keeps local and hidden lists in B/E0 and rejects unknown hard conditions", async () => {
    const rows = { "a/a": server([local]), "b/b": server([{ kind: "remote", domain: null, declared_keys: false }]) };
    const answer = await query(rows, { lang: "zh" });
    expect(answer.results).toEqual([]);
    expect(answer.status).toBe("insufficient_evidence");
    for (const r of answer.unverified_candidates) {
      expect(r).toMatchObject({
        match_level: "B",
        evidence_level: "E0",
        sign_in: "unknown",
        server_text: { matched_operation: null },
      });
      expect(r.unverified).toContain("只有自述，未验证");
    }
    expect(await query(rows, { connect: "local", read_only: true, no_sign_in: true })).toMatchObject({
      status: "constraint_conflict",
      excluded: { connect: 1, no_sign_in: 2, read_only: 2 },
    });
  });

  it("does not combine login and read-only evidence across ways", async () => {
    const rows = {
      "a/a": server([{ ...remote(), declared_keys: true }, remote(null, [op("write", "writes")]), local]),
    };
    expect((await query(rows)).results[0].sign_in).toBe("declared_keys");
    expect((await query(rows, { no_sign_in: true })).results[0].sign_in).toBe("listed_without_sign_in");
    expect((await query(rows, { no_sign_in: true, read_only: true })).status).toBe("constraint_conflict");
  });

  it("does not transfer samples to another address or feature", async () => {
    const way = exercised(ms, ["passed", "passed"]);
    const other = { ...way, endpoint: "https://other.example.com" };
    const r = await query({ [ms]: server([other, { ...way, operations: [op("other")] }]) });
    expect(r.results[0]).toMatchObject({ evidence_level: "E1", evidence: { sample_test: null }, how_to_check: null });
    const mixed = { ...way, ...remote("same.com", [op("other"), op(way.trial.latest.tool, "writes")]) };
    expect((await query({ [ms]: server([mixed]) }, { read_only: true })).results[0].evidence_level).toBe("E1");
  });

  it("requires a server text hit and puts A before B even for a passing B", async () => {
    const way = exercised(ms, ["passed", "passed"]);
    way.operations[0].terms = ["other"];
    const rows = {
      [ms]: server([way], 100),
      "a/a": server([remote()], null),
      "b/b": server([remote()], 99, ["unrelated"]),
    };
    expect(await names(rows)).toEqual(["a/a", ms]);
  });

  it("counts 1/2, 1/1, missing and uncalled separately and orders E3 by ratio then passes", async () => {
    const rows = {
      [ms]: server([exercised(ms, ["passed", "wrong_answer"])], 99),
      [cf]: server([exercised(cf, [null, "passed"])], 95),
      [sv]: server([exercised(sv, ["passed", "passed"])], 1),
    };
    const answer = await query(rows, { no_sign_in: true });
    expect(answer.results.map((r) => r.name)).toEqual([sv, cf, ms]);
    expect(answer.results[1].evidence.sample_test).toMatchObject({ passed: 1, counted: 1, not_called: 1, missing: 0 });
    expect(answer.results[2].evidence.sample_test).toMatchObject({ passed: 1, counted: 2 });
    expect(answer.results[0]).toMatchObject({ sign_in: "used_without_sign_in", evidence_level: "E3" });
    expect(answer.results[0].how_to_check?.rule).toContain("exactly");
  });

  it("uses seven UTC dates, deduplicates and keeps E3 when the latest first question is missing", async () => {
    const old = run(ms, ["passed", "use_failed"], "2026-12-15");
    const way = exercised(
      ms,
      ["missing", "connection_failed"],
      [old, old, run(ms, ["passed", "passed"], "2026-12-14"), run(ms, ["passed", "passed"], "2026-12-22")],
    );
    const r = (await query({ [ms]: server([way]) }, { lang: "zh" })).results[0];
    expect(r.evidence_level).toBe("E3");
    expect(r.evidence.sample_test).toMatchObject({
      passed: 1,
      counted: 3,
      missing: 1,
      latest: { status: "missing", task_id: "learn-build", note: "最近一次未得到结果" },
      window: { start: "2026-12-15", end: "2026-12-21" },
    });
    way.trial.last_7d = [];
    expect((await query({ [ms]: server([way]) })).results[0].evidence.sample_test).toBeNull();
  });

  it("counts distinct run numbers on one date, with one entry per task and run", async () => {
    const first = { ...run(ms, ["passed", "passed"]), run_id: 42 };
    const last = { ...run(ms, ["wrong_answer", "passed"]), run_id: 43, list_at: "2026-12-21T00:10:00Z" };
    for (const row of last.results) Object.assign(row, { at: last.list_at, completed_at: last.list_at });
    const way = exercised(ms, []);
    way.trial = { latest: last, last_7d: [first, last, first] };
    const { results } = await query({ [ms]: server([way]) });
    expect(results[0].evidence.sample_test).toMatchObject({
      passed: 3,
      counted: 4,
      latest: { status: "wrong_answer" },
    });
  });

  it("keeps unconfirmed reports out of E3 on every way", async () => {
    const way = exercised(ms, ["passed", "passed"]);
    const rows = { [ms]: { ...server([way, remote()]), unconfirmed: true } };
    const r = (await query(rows, { lang: "zh" })).results[0];
    expect(r.evidence_level).toBe("E1");
    expect(r.unverified).toContain("公开样例结果暂未确认");
  });

  it("breaks ties by score, name, original way and operation, independent of usage and input order", async () => {
    const way = remote(null, [op("z"), op("B"), op("a")]);
    const rows = {
      "c/c": server([remote()], null),
      "b/b": { ...server([remote()], 0), usage_30d: { worked: 999 } },
      "a/a": server([way, remote(null, [op("A")])], 0),
    };
    const answer = await query(rows);
    expect(answer.results.map((r) => r.name)).toEqual(["a/a", "b/b", "c/c"]);
    expect(answer.results[0]).toMatchObject({ way: { index: 0 }, server_text: { matched_operation: "B" } });
    way.operations.reverse();
    expect(await query(rows)).toEqual(answer);
    expect(answer.results[1].evidence.usage_30d).toEqual({ worked: 999 });
  });

  it("promotes a backup on a different registrable domain under a wildcard suffix", async () => {
    const domains: string[][] = JSON.parse(
      readFileSync(new URL("./fixtures/find_domains.json", import.meta.url), "utf8"),
    );
    const rows = Object.fromEntries(
      domains.map(([host, domain], i) => [host + "/tool", server([remote(domain)], 50 - i)]),
    );
    expect(await names(rows)).toEqual(["api.one.tenant.ck/tool", "api.two.tenant.ck/tool", "docs.one.tenant.ck/tool"]);
  });

  it("chooses a different domain before limiting, only within the original second tier", async () => {
    const rows = { "a/a": server(), "b/b": server(), "c/c": server(), "d/d": server([remote("else.com")]) };
    expect(await names(rows)).toEqual(["a/a", "d/d", "b/b"]);
    expect((await query(rows, { limit: 2, lang: "zh" })).results[1].backup_note).toBe("连接地址与首选不同");
    expect(await names({ ...rows, "b/b": server([remote(null)]) })).toEqual(["a/a", "b/b", "c/c"]);
    expect(await names({ ...rows, "a/a": server([remote(null)]) })).toEqual(["a/a", "b/b", "c/c"]);
    expect(await names({ ...rows, "d/d": server([remote("else.com", [op("other", "reads", [])])]) })).toEqual([
      "a/a",
      "b/b",
      "c/c",
    ]);
    const e3 = {
      [ms]: server([exercised(ms, ["passed", null])]),
      [cf]: server([exercised(cf, ["passed", null])]),
      "x/x": server(),
    };
    expect(await names(e3)).toEqual([cf, ms, "x/x"]);
  });

  it("finds a backup whose fitting connection is not the first one listed", async () => {
    const same = () => server([remote("x.example")]),
      rows: Rows = {
        "a/a": { ...same(), score: 100 },
        "b/b": { ...same(), score: 99 },
        "c/c": { ...same(), score: 98 },
        "d/d": server([remote("x.example", [op("save", "writes")]), remote("y.example")], 97),
        "e/e": server([local, remote("x.example")], 96),
        "f/f": server([local, remote("z.example")], 95),
      };
    const names = async (fields: object) => (await query(rows, fields)).results.map((r) => r.name);
    expect(await names({ read_only: true })).toEqual(["a/a", "d/d", "b/b"]);
    delete rows["d/d"];
    expect(await names({ read_only: true })).toEqual(["a/a", "f/f", "b/b"]);
  });

  it.each(["writes", "writes_not_delete", "deletes"])(
    "warns on %s without echoing the name in the conclusion",
    async (marked) => {
      const rows = { "a/a": server([remote(null, [op("private_label", marked)])]) };
      for (const lang of ["en", "zh"]) {
        const answer = await query(rows, { lang });
        expect(answer.conclusion).not.toContain("private_label");
        expect(answer.results[0].retry_note).toContain(lang === "zh" ? "再决定是否重试" : "before deciding to retry");
      }
    },
  );
});

describe("three entry points", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });
  const url = "https://mcp.synthfide.com";
  const post = (path: string, body: unknown) =>
    new Request(url + path, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
      body: typeof body === "string" ? body : JSON.stringify(body),
    });

  it("shares results, keeps tickets server-wide and keeps request text out of storage and subrequests", async () => {
    const secret = "privatephrase362";
    const { client, fetch } = fixture({ "com.example/a": server(), "com.example/b": server([local]) });
    vi.stubGlobal("fetch", fetch);
    const log = vi.spyOn(console, "error");
    const store = vi.fn();
    const env = {
      OUTCOME_SECRET: "x".repeat(32),
      OUTCOME_SOURCE_SECRET: "y".repeat(32),
      OUTCOMES: { prepare: store } as any,
      FEEDBACK: { put: store } as any,
    };
    const fields = { need: "读取网页正文 " + secret, lang: "zh" };
    const a = new Client({ name: "find-test", version: "1" });
    const [left, right] = InMemoryTransport.createLinkedPair();
    await Promise.all([createServer(client).connect(left), a.connect(right)]);
    const params = { name: "find_tool", arguments: fields };
    const localAnswer = (await a.callTool(params)).structuredContent as any;
    await a.close();
    expect(localAnswer.results[0].report).toBeUndefined();
    expect(localAnswer.results[0].report_note).toBe("本次结果不能回报");
    const http = await handle(post("/find", fields), env);
    expect(http.headers.get("cache-control")).toContain("no-store");
    const remote = await handle(post("/mcp", { jsonrpc: "2.0", id: 1, method: "tools/call", params }), env);
    const normalize = (r: any) =>
      JSON.parse(JSON.stringify(r, (k, v) => (["report", "report_note"].includes(k) ? undefined : v)));
    for (const answer of [await http.json(), (await remote.json()).result.structuredContent]) {
      expect(normalize(answer)).toEqual(normalize(localAnswer));
      for (const item of [...answer.results, ...answer.unverified_candidates]) {
        const ticket = JSON.parse(Buffer.from(item.report.ticket.split(".")[2], "base64url").toString());
        expect(ticket.s).toBe("server:" + item.name);
        expect(JSON.stringify(ticket)).not.toContain(secret);
      }
    }
    expect(
      await findResult(client, findInput.parse(fields), async () => {
        throw Error();
      }),
    ).toEqual(localAnswer);
    expect(JSON.stringify(localAnswer)).not.toContain(secret);
    expect(JSON.stringify(fetch.mock.calls)).not.toContain(secret);
    expect(JSON.stringify(log.mock.calls)).not.toContain(secret);
    expect(store).not.toHaveBeenCalled();
    for (const [path] of fetch.mock.calls) expect(path).toMatch(/\/data\/need\/(rules|[ws]\d+)\.json$/);
  });

  it("documents POST and only accepts a bounded body, with no caching or echo on errors", async () => {
    const api = await (await handle(new Request(url + "/openapi.json"))).json();
    const spec = api.paths["/find"].post.requestBody.content["application/json"].schema;
    expect(spec.required).toEqual(["need"]);
    expect(spec.properties.need.maxLength).toBe(200);
    expect(spec.properties.limit.maximum).toBe(3);
    const secret = "secret346";
    for (const request of [
      post("/find", secret),
      post("/find", { need: secret, limit: 4 }),
      post("/find", { need: secret.repeat(2000) }),
      post("/find?need=" + secret, {}),
      post("/find", '{"need":"secret346","need":"page"}'),
      new Request(url + "/find?need=" + secret),
    ]) {
      const response = await handle(request);
      expect(response.status).toBe(request.method === "GET" ? 405 : 400);
      expect(response.headers.get("cache-control")).toContain("no-store");
      expect(await response.text()).not.toContain(secret);
    }
    const limited = await handle(post("/find", { need: secret }), {
      LIMITER: { limit: async () => ({ success: false }) },
    });
    expect(limited.status).toBe(429);
    expect(limited.headers.get("cache-control")).toContain("no-store");
  });

  it("returns 503 for a missing word shard or invalid list timestamp", async () => {
    const word = "w" + place("page");
    for (const broken of ["word", "date"]) {
      vi.resetModules();
      const worker = await import("../src/worker.js");
      const { files, fetch } = fixture({
        "a/a": server([{ ...remote(), read_at: broken === "date" ? "bad" : remote().read_at }]),
      });
      if (broken === "word") files[word] = {};
      vi.stubGlobal("fetch", fetch);
      const response = await worker.handle(post("/find", { need: "page", no_sign_in: true }));
      expect(response.status).toBe(503);
      expect(response.headers.get("cache-control")).toContain("no-store");
    }
  });

  it("keeps read failures private and separate from an empty match", async () => {
    vi.resetModules();
    const worker = await import("../src/worker.js");
    const log = vi.spyOn(console, "error");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw Error("privatephrase362");
      }),
    );
    const response = await worker.handle(post("/find", { need: "privatephrase362" }));
    expect(response.status).toBe(503);
    expect(response.headers.get("cache-control")).toContain("no-store");
    expect(await response.text()).not.toContain("privatephrase362");
    expect(JSON.stringify(log.mock.calls)).not.toContain("privatephrase362");
  });
});
