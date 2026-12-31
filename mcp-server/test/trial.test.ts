import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createServer } from "node:http";
import { once } from "node:events";
import { expect, it, vi } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { z } from "zod";
import type { Check, ScoreClient } from "../src/data.js";
import { checkResult, summary } from "../src/tools.js";
import { verdict } from "../src/verdict.js";
import { sampleTest, trial, trialFor, trialLine } from "../src/trial.js";
import { built } from "../scripts/build-path.mjs";

const origin = "https://mcp.synthfide.com";
const read = (p: string) => JSON.parse(readFileSync(new URL("../../" + p, import.meta.url), "utf8"));
const groups = read("mcp-score/trials/tasks.json");
const targets = Object.keys(groups);
const today = new Date().toISOString().slice(0, 10);
const ids = (rows: { id: string }[]) => rows.map((row) => row.id);
const reason = { en: "The tool was not marked read-only.", zh: "工具没有标明只读。" };
// Live checks say who they are, so the usage page never counts them as people's calls.
const live: typeof fetch = (url, init) => {
  const headers = new Headers(init?.headers);
  headers.set("user-agent", "synthfide-compat");
  return fetch(url, { ...init, headers });
};
const client = { page: () => "", cardUrl: () => "" } as unknown as ScoreClient;

function sample(target: string, date = today) {
  const group = groups[target];
  const at = date + "T00:00:00Z";
  const day = {
    ...group,
    date,
    listed: true,
    connected: true,
    list_at: at,
    list_ms: 12,
    results: ids(group.tasks).map((id) => ({
      id,
      at,
      attempted: false,
      stopped_at: "read_only",
      status: null,
      reason,
    })),
  };
  return { latest: day, last_7d: [day] };
}

function validate(target: string, data: unknown) {
  if (!data) throw new Error(target + " · Not verified / 未验证");
  const parsed = trial.unwrap().parse(data);
  const { latest } = parsed;
  const expected = ids(groups[target].tasks);
  expect(ids(latest.tasks), target).toEqual(expected);
  expect(ids(latest.results), target).toEqual(expected);
  const age = (Date.parse(today) - Date.parse(latest.date)) / 86400000;
  expect(age, target).toBeGreaterThanOrEqual(0);
  expect(age, target).toBeLessThanOrEqual(2);
  for (const row of latest.results) expect(row.at.slice(0, 10), target).toBe(latest.date);
}

async function call(transport: StdioClientTransport | StreamableHTTPClientTransport, target: string) {
  const client = new Client({ name: "synthfide-compat", version: "1.0" });
  try {
    await client.connect(transport);
    const tools = await client.listTools();
    expect
      .soft(tools.tools.find((t) => t.name === "check_mcp")?.outputSchema?.properties, target + " check_mcp")
      .toHaveProperty("trial");
    const result = await client.callTool({ name: "check_mcp", arguments: { target } });
    expect(result.isError).toBeFalsy();
    expect(result.structuredContent?.name).toBe(target);
    const note = result.structuredContent?.trial_note;
    expect.soft(note, target + " trial_note").toBeTypeOf("string");
    if (note === "") expect(result.content[0].text).not.toMatch(/public exercises ·|Not verified|\n\n/);
    else if (typeof note === "string")
      expect(result.content).toContainEqual(
        expect.objectContaining({
          type: "text",
          text: expect.stringContaining(note),
        }),
      );
    return result.structuredContent!;
  } finally {
    await client.close();
  }
}

const server = z.object({
  $schema: z.literal("https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json"),
  name: z.literal("io.github.synthfide/synthfide-mcp"),
  version: z.string().min(1),
  description: z.string().regex(/[a-z].*[\u4e00-\u9fff]/i),
  remotes: z.array(z.object({ type: z.literal("streamable-http"), url: z.literal(origin + "/mcp") })).min(1),
});

async function check(target: string, request: typeof fetch, localBase?: string, noRun = false) {
  const get = async (url: string) => {
    const r = await request(url);
    expect(r.status, url).toBe(200);
    return r.json();
  };
  const path = ".well-known/ai-catalog.json";
  const cat = await get(origin + "/" + path);
  expect(cat).toEqual({
    specVersion: "1.0",
    entries: [
      {
        identifier: "urn:air:synthfide.com:mcp:synthfide-mcp",
        type: "application/mcp-server-card+json",
        url: origin + "/mcp/server-card",
      },
    ],
  });
  expect(localBase ? read(path) : await get("https://synthfide.com/" + path)).toEqual(cat);
  const mcp = server.parse(await get(cat.entries[0].url));
  const api = await get(origin + "/openapi.json");
  expect(api.servers[0].url).toBe(origin);
  const op = api.paths["/check"].get;
  const param = op.parameters.find((p: any) => p.required && p.in === "query");
  expect(param.name).toBe("target");
  const schema = op.responses["200"].content["application/json"].schema?.properties?.trial;
  expect.soft(schema, target + " OpenAPI trial · Not verified / 未验证").toBeDefined();
  if (schema) expect.soft(schema).toEqual(z.toJSONSchema(trial));
  const url = new URL("/check", api.servers[0].url);
  url.searchParams.set(param.name, target);
  const web = await get(url.href);
  const expected = noRun
    ? null
    : localBase
      ? sample(target)
      : (await get("https://synthfide.com/mcp/api/" + target + ".json")).trial;
  const worker = await call(new StreamableHTTPClientTransport(new URL(mcp.remotes[0].url), { fetch: request }), target);
  const local = await call(
    new StdioClientTransport({
      command: process.execPath,
      args: [fileURLToPath(built("index.js")), "--read-only"],
      env: localBase ? { SYNTHFIDE_API_BASE: localBase, SYNTHFIDE_LOOKUP_BASE: localBase } : {},
    }),
    target,
  );
  if (noRun) {
    for (const answer of [web, worker, local]) {
      expect(answer.trial).toBeNull();
      expect(answer.trial_note).toBe(
        groups[target] ? "In the public exercise list; first results are not out yet" : "",
      );
      expect(answer.verdict_level).toBe("go");
      expect(answer.verdict).toContain("no public exercise results for actual tool calls yet");
      expect(answer.summary.startsWith(answer.verdict)).toBe(true);
    }
    return;
  }
  for (const [source, data] of Object.entries({
    site: expected,
    "/check": web.trial,
    remote: worker.trial,
    local: local.trial,
  })) {
    expect.soft(data, target + " " + source + " · Not verified / 未验证").toBeTruthy();
    if (data) validate(target, data);
  }
  for (const answer of [web, worker, local]) {
    expect.soft(answer.trial).toEqual(expected);
    expect.soft(answer.trial_note).toEqual(web.trial_note);
    expect(answer.usage_30d).toEqual(web.usage_30d);
    expect(answer.score).toEqual(web.score);
    if (localBase) {
      expect(answer.trial_note).toContain("No tool call. Stopped while checking whether the tool only reads data.");
      expect(answer.summary.split(".")[0]).toContain("question 1 had no tool call and question 2 had no tool call");
    }
  }
}

it.each([false, true])("compares stdio, Streamable HTTP and OpenAPI (no run: %s)", async (noRun) => {
  vi.resetModules();
  const { handle } = await import("../src/worker.js");
  const names = noRun ? [targets[0], "org.example/outside"] : targets;
  const shard = {
    k: Object.fromEntries(names.map((t) => ["name:" + t, [t]])),
    s: Object.fromEntries(names.map((t) => [t, [t, 100, true, "remote", "active", null, "Docs"]])),
  };
  const site = createServer((req, res) => {
    const name = names.find((t) => req.url === "/api/" + t + ".json");
    const report = name && {
      name,
      score: 100,
      tier: "gold",
      passed: 1,
      total: 1,
      status: { docs: "pass" },
      trial: noRun ? null : sample(name),
      usage_30d: null,
    };
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify(req.url?.includes("/find/") ? shard : report));
  });
  site.listen(0, "127.0.0.1");
  await once(site, "listening");
  try {
    const base = "http://127.0.0.1:" + (site.address() as { port: number }).port;
    const env = { SYNTHFIDE_API_BASE: base, ASSETS: { fetch: async () => Response.json(shard) } };
    for (const target of names)
      await check(target, (input, init) => handle(new Request(input, init), env), base, noRun);
  } finally {
    site.close();
  }
});

it.each(["en", "zh"])(
  "both MCP tools share one report and pick up new exercises after ten minutes (%s)",
  async (lang) => {
    vi.resetModules();
    const { handle } = await import("../src/worker.js");
    const name = "com.microsoft/microsoft-learn-mcp";
    const env = {
      ASSETS: {
        fetch: async () =>
          Response.json({
            k: { ["name:" + name]: [name] },
            s: { [name]: [name, 100, true, "remote", "active", null, "Docs"] },
          }),
      },
    };
    const callTool = async (tool: string) => {
      const args = tool === "check_mcp" ? { target: name, lang } : { server: name, lang };
      const response = await handle(
        new Request(origin + "/mcp", {
          method: "POST",
          headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
          body: JSON.stringify({
            jsonrpc: "2.0",
            id: 1,
            method: "tools/call",
            params: { name: tool, arguments: args },
          }),
        }),
        env,
      );
      return (await response.json()).result.structuredContent;
    };
    const report = { name, score: 100, tier: "gold", passed: 1, total: 1, status: { docs: "pass" } };
    const old = { checked_at: "2026-12-17T03:42:59Z", trial: null };
    const current = { checked_at: "2026-12-19T12:29:30Z", trial: sample(name, "2026-12-21") };
    vi.useFakeTimers({ toFake: ["Date"] });
    const site = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValue(new Error("Unexpected network request"))
      .mockResolvedValueOnce(Response.json({ ...report, checked_at: old.checked_at }))
      .mockResolvedValueOnce(Response.json({ ...report, ...current }));
    try {
      const start = Date.now();
      for (const [elapsed, expected] of [
        [0, old],
        [599999, old],
        [600000, current],
      ] as const) {
        vi.setSystemTime(start + elapsed);
        const check = await callTool("check_mcp");
        expect(check).toMatchObject({ name, ...expected });
        expect(await callTool("get_mcp_transparency_score")).toMatchObject({
          name,
          ...expected,
          trial_note: check.trial_note,
        });
        expect(site).toHaveBeenCalledTimes(expected === old ? 1 : 2);
      }
      for (const [url, init] of site.mock.calls) {
        expect(url).toBe("https://synthfide.com/mcp/api/" + name + ".json");
        expect(init).toMatchObject({ cf: { cacheTtl: 600, cacheEverything: true } });
      }
    } finally {
      site.mockRestore();
      vi.useRealTimers();
    }
  },
);

it("accepts two-day-old failures and rejects stale, future or mismatched results", () => {
  expect(targets).toHaveLength(3);
  const target = targets[0];
  const ago = (n: number) => new Date(Date.parse(today) - n * 86400000).toISOString().slice(0, 10);
  validate(target, sample(target, ago(2)));
  for (const days of [-1, 3]) expect(() => validate(target, sample(target, ago(days)))).toThrow();
  expect(() => validate(target, sample(targets[1]))).toThrow();
  const missing = sample(target);
  missing.latest.results.pop();
  expect(() => validate(target, missing)).toThrow();
});

it("explains skipped, failed and unknown exercises in both languages", () => {
  const data = sample(targets[0]);
  const value = trial.parse(data);
  expect(trialLine(value, true)).toContain("没有调用，停在核对只读标记。 " + reason.zh);
  expect(trialLine(value, true)).not.toMatch(/使用失败|毫秒/);
  expect(trialLine(value, false)).toContain(reason.en);
  for (const zh of [true, false]) {
    expect(trialLine(null, zh, "org.example/outside")).toBe("");
    expect(trialLine(null, zh, targets[0])).toBe(
      zh ? "在公开练习名单里，首次结果还没出来" : "In the public exercise list; first results are not out yet",
    );
  }
  Object.assign(data.latest.results[0], {
    attempted: true,
    completed_at: data.latest.results[0].at,
    stopped_at: "tools/call",
    ms: 15,
    status: "use_failed",
    reason: { en: "The server returned HTTP 503.", zh: "服务器返回 HTTP 503。" },
  });
  for (const zh of [true, false]) expect(trialLine(trial.parse(data), zh)).toContain("HTTP 503");
});

it("describes an unavailable list without marking recorded failures as missing", () => {
  const data = sample(targets[0]);
  Object.assign(data.latest, { listed: null, connected: false });
  for (const row of data.latest.results)
    Object.assign(row, {
      stopped_at: "tools/list",
      status: "connection_failed",
      reason: { en: "No complete reply arrived.", zh: "没有收到完整回复。" },
    });
  const value = trial.parse(data);
  for (const zh of [false, true]) {
    const line = trialLine(value, zh);
    expect(line).toContain(zh ? "没能确认工具是否在清单里" : "Could not confirm whether the tool is listed");
    expect(line).not.toMatch(/未验证|not verified/i);
    expect(line.split(zh ? "没有调用" : "No tool call")).toHaveLength(3);
  }
});

it.each(["en", "zh"] as const)("distinguishes a missing report or field from an explicit empty record (%s)", (lang) => {
  const name = targets[0],
    zh = lang === "zh";
  const facts = {
    name,
    scored: false,
    title: name,
    score: null,
    kind: "",
    stars: null,
    registry_status: "active",
    description: "",
  };
  const report = { name, score: 100, status: { docs: "pass" }, passed: 1, total: 1 };
  const missing: Check = { query: name, candidates: [], status: "unscored", facts };
  const scored: Check = { query: name, candidates: [], status: "scored", report };
  const note = zh ? "暂时无法确认公开练习结果" : "Public exercise results could not be confirmed right now";
  expect(trialFor(name, undefined)).toBe("unconfirmed");
  for (const check of [missing, scored]) {
    const result = checkResult(client, check, lang);
    expect(result.structuredContent.trial).toBeNull();
    expect(result.structuredContent.trial_note).toBe(note);
    expect(result.content[0].text).toContain(note);
    expect(result.content[0].text).not.toMatch(/首次结果|first results|实际调用还没有|no public exercise results/i);
    expect(verdict(check, lang).text).not.toMatch(/练习|exercise/i);
  }
  expect(summary(client, report, lang)).not.toMatch(/练习|exercise/i);
  const empty = checkResult(client, { ...scored, report: { ...report, trial: null } }, lang).structuredContent;
  expect(empty.trial_note).toContain(zh ? "首次结果还没出来" : "first results are not out yet");
  expect(empty.verdict).toContain(zh ? "实际调用还没有公开练习结果" : "no public exercise results");
  expect(trialLine(trialFor("org.example/outside", undefined), zh, "org.example/outside")).toBe("");
});

it.each(["en", "zh"] as const)("withholds invalid and other tools' results from high scores (%s)", (lang) => {
  const name = targets[0],
    zh = lang === "zh";
  const bad = sample(name);
  bad.latest.list_at = "invalid";
  for (const fields of [
    { trial: bad },
    { trial: sample(targets[1]) },
    { trial: null, trial_status: "unconfirmed" as const },
  ]) {
    const report = { name, score: 100, status: { docs: "pass" }, passed: 1, total: 1, ...fields };
    const check: Check = { query: name, candidates: [], status: "scored", report };
    const result = checkResult(client, check, lang);
    const out = result.structuredContent;
    expect(out.trial).toBeNull();
    expect(out.trial_note).toBe(
      zh ? "暂时无法确认公开练习结果" : "Public exercise results could not be confirmed right now",
    );
    expect(result.content[0].text).toContain(out.trial_note);
    expect(out.verdict_level).toBe("go");
    expect(out.verdict).toBe(zh ? "公开信息完整。" : "Its public information is complete.");
    expect(verdict(check, lang).text).toBe(out.verdict);
    for (const text of [out.summary, summary(client, report, lang)]) expect(text).not.toMatch(/练习|exercise/i);
    expect(JSON.stringify(out)).not.toMatch(/learn-build|cloudflare-r2|首次结果|first results/);
  }
});

it.each([89, 90, 95])("uses score %i for the opening clause even with a maintenance warning", (score) => {
  const name = targets[0],
    data = sample(name);
  data.latest.results.pop();
  const report = { name, score, status: { active: "miss" }, trial: trial.parse(data), passed: 1, total: 2 };
  for (const lang of ["en", "zh"] as const) {
    const out = checkResult(client, { query: name, candidates: [], status: "scored", report }, lang).structuredContent;
    expect(out.verdict_level).toBe("look");
    expect(out.score).toBe(score);
    expect(out.trial_note).toContain(lang === "zh" ? "learn-test 未验证" : "learn-test Not verified");
    for (const text of [out.verdict, out.summary, summary(client, report, lang)]) {
      const first = text.split(/。|\.(?=\s|$)/)[0];
      expect(first.includes(lang === "zh" ? "第 2 题未验证" : "question 2 was not verified")).toBe(score >= 90);
    }
  }
});

it.each(targets)("keeps every fixed question in order for partial snapshots of %s", (target) => {
  const data = sample(target);
  const [a, b] = ids(data.latest.tasks);
  data.latest.results.reverse();
  const ordered = trialLine(trial.parse(data), false);
  expect(ordered.indexOf(a)).toBeLessThan(ordered.indexOf(b));
  const noDefinition = structuredClone(data);
  noDefinition.latest.tasks.shift();
  const restored = trial.parse(noDefinition);
  expect(ids(restored!.latest.tasks)).toEqual([a, b]);
  expect(trialLine(restored, false)).toContain(a + " Not verified · " + b + " No tool call.");
  data.latest.results.pop();
  for (const tasks of [groups[target].tasks, groups[target].tasks.slice(1)]) {
    data.latest.tasks = tasks;
    const value = trialFor(target, data);
    expect(value).toMatchObject({ latest: { results: [expect.objectContaining({ id: b })] } });
    expect(trialLine(value, true)).toContain(a + " 未验证 · " + b + " 没有调用");
    expect(trialLine(value, false)).toContain(a + " Not verified · " + b + " No tool call.");
  }
  data.latest.tasks = [];
  data.latest.results = [];
  const empty = trial.parse(data);
  expect(trialLine(empty, false)).toContain(a + " Not verified · " + b + " Not verified");
  expect(trialLine(empty, true)).toContain(a + " 未验证 · " + b + " 未验证");
  expect(trialLine(empty, false)).not.toMatch(/ ms|No tool call/);
});

it("puts the latest outcomes in the opening sentence without changing the level", () => {
  const name = targets[0],
    data = sample(name);
  const row = data.latest.results[0];
  data.latest.results = [
    { id: row.id, at: row.at, attempted: true, completed_at: row.at, ms: 25, status: "passed", reason },
  ];
  const check: Check = {
    status: "scored",
    query: name,
    candidates: [],
    facts: {
      name,
      scored: true,
      title: name,
      score: 100,
      kind: "",
      stars: null,
      registry_status: "active",
      description: "",
    },
    report: { name, score: 100, status: { docs: "pass" }, trial: trial.parse(data) },
  };
  expect(verdict(check, "zh")).toEqual({
    level: "go",
    text: `公开信息完整，${today} 的公开练习中，第 1 题通过，第 2 题未验证。`,
  });
  expect(verdict(check, "en").text.split(".")[0]).toContain("question 1 passed and question 2 was not verified");
  for (const [status, zh, en] of [
    ["wrong_answer", "回答没包含全部指定原文", "did not include all the required phrases"],
    ["use_failed", "调用失败", "failed tool call"],
  ]) {
    data.latest.results[0].status = status;
    const changed = { ...check, report: { ...check.report!, trial: trial.parse(data) } };
    expect(verdict(changed, "zh").text.split("。")[0]).toContain(zh);
    expect(verdict(changed, "en").text.split(".")[0]).toContain(en);
    if (status === "wrong_answer") {
      expect(trialLine(changed.report.trial, true)).toContain(zh);
      expect(trialLine(changed.report.trial, false)).toContain(en);
    }
  }
});

it("names the answer in the high-score sentence when required phrases are missing", () => {
  const name = targets[0],
    data = sample(name);
  const row = data.latest.results[1];
  Object.assign(row, {
    attempted: true,
    completed_at: row.at,
    ms: 15,
    stopped_at: "answer",
    status: "wrong_answer",
    reason: { en: "The answer was missing a phrase.", zh: "回答缺少一段指定原文。" },
  });
  const report = { name, score: 90, passed: 9, total: 10, trial: trial.parse(data) };
  for (const lang of ["en", "zh"] as const) {
    const text =
      lang === "zh"
        ? "第 2 题回答没包含全部指定原文"
        : "the answer to question 2 did not include all the required phrases";
    const result = checkResult(
      client,
      { query: name, candidates: [], status: "scored", report },
      lang,
    ).structuredContent;
    for (const line of [result.verdict, result.summary, summary(client, report, lang)]) {
      expect(line.split(/。|\.(?=\s|$)/)[0]).toContain(text);
    }
  }
});

it.each([0, 1, 2])("checks the tool list even with %i question results", (count) => {
  const name = targets[0],
    data = sample(name);
  data.latest.results.length = count;
  for (const fields of [
    { connected: false, listed: true },
    { connected: false, listed: false },
    { list_at: null },
    { list_ms: null },
    { list_at: "2000-01-01T00:00:00Z" },
  ]) {
    const bad = { ...data.latest, ...fields };
    expect(trialFor(name, { ...data, latest: bad })).toBe("unconfirmed");
    expect(trialFor(name, { ...data, last_7d: [bad] })).toBe("unconfirmed");
  }
  expect(trialFor(name, data)).toHaveProperty("latest");
  if (count) {
    for (const listed of [false, null]) {
      expect(trialFor(name, { ...data, latest: { ...data.latest, listed } })).toBe("unconfirmed");
    }
  }
});

it("keeps missing questions when the list was unavailable, incomplete or empty", () => {
  const name = targets[0],
    data = sample(name);
  for (const fields of [
    { connected: false, listed: null, list_at: null, list_ms: null },
    { connected: false, listed: null, list_ms: null },
    { connected: false, listed: null },
    { listed: null },
    { listed: false, list_ms: 0 },
  ]) {
    const latest = { ...data.latest, ...fields, results: [] };
    const value = trialFor(name, { latest, last_7d: [] });
    expect(trialLine(value, true)).toContain("learn-build 未验证");
    expect(trialLine(value, false)).toContain("learn-build Not verified");
  }
});

it("keeps recorded stops on an empty or incomplete tool list", () => {
  const name = targets[0],
    data = sample(name);
  for (const row of data.latest.results)
    Object.assign(row, {
      stopped_at: "tools/list",
      reason: { en: "The tool was absent from the first page.", zh: "清单第一页没有列出这个工具。" },
    });
  for (const listed of [false, null]) {
    const latest = { ...data.latest, listed };
    const value = trialFor(name, { latest, last_7d: [] });
    expect(trialLine(value, true)).toContain("没有调用，停在读取工具清单。");
    expect(trialLine(value, false)).toContain("No tool call. Stopped while reading the tool list.");
  }
});

it("requires timestamps for the stages reached before a send failure", () => {
  const target = targets[0];
  const data = sample(target);
  const day = data.latest;
  const at = day.list_at;
  Object.assign(day, { connected: false, listed: null, list_ms: null, list_at: null });
  for (const row of day.results) Object.assign(row, { stopped_at: "initialize", status: "connection_failed" });
  expect(trialFor(target, data)).toHaveProperty("latest");
  for (const row of day.results) row.stopped_at = "tools/list";
  expect(trialFor(target, data)).toBe("unconfirmed");
  day.list_at = at;
  expect(trialFor(target, data)).toHaveProperty("latest");
  Object.assign(day, { connected: true, listed: true, list_ms: 12 });
  for (const row of day.results) row.stopped_at = "connect";
  expect(trialFor(target, data)).toBe("unconfirmed");
  day.results[0].completed_at = at;
  expect(trialFor(target, data)).toHaveProperty("latest");
});

it("requires evidence for call times and a completion on the same UTC day", () => {
  const data = sample(targets[0], "2026-12-19");
  const row = data.latest.results[0];
  Object.assign(row, { ms: 98765 });
  expect(trial.safeParse(data).success).toBe(false);
  for (const status of ["connection_failed", "use_failed", "passed", "wrong_answer"]) {
    data.latest.results[0] = { id: row.id, at: row.at, ms: 98765, status };
    expect(trial.safeParse(data).success).toBe(false);
  }
  data.latest.results[0] = {
    ...row,
    attempted: true,
    status: "use_failed",
    stopped_at: "tools/call",
    at: "2026-12-19T23:59:59Z",
  };
  expect(trial.safeParse(data).success).toBe(false);
  Object.assign(data.latest.results[0], { completed_at: "2026-12-20T00:00:03Z" });
  expect(trial.safeParse(data).success).toBe(false);
  Object.assign(data.latest.results[0], { completed_at: "2026-12-19T23:59:59Z" });
  expect(trialLine(trial.parse(data), false)).toContain("98765 ms");
});

it("rejects unexpected destinations, questions and duplicate evidence", () => {
  expect(trialFor(targets[1], sample(targets[0]))).toBe("unconfirmed");
  for (const change of [
    (day: any) => {
      day.endpoint = "https://example.org/";
    },
    (day: any) => {
      day.tool = "another_tool";
    },
    (day: any) => {
      day.tasks[0].input.url = "https://example.org/";
    },
    (day: any) => {
      day.tasks[0].contains_all = ["unrelated"];
    },
    (day: any) => {
      day.tasks.push(day.tasks[0]);
    },
    (day: any) => {
      day.results[0].id = "unknown";
    },
    (day: any) => {
      day.results.push(day.results[0]);
    },
  ]) {
    const data = structuredClone(sample(targets[0]));
    change(data.latest);
    expect(trial.safeParse(data).success).toBe(false);
  }
});

it.runIf(process.env.SYNTHFIDE_LIVE === "1").each(targets)(
  "published lookups agree for %s",
  (target) => check(target, live),
  90000,
);

it("refuses a run whose times or stops contradict each other, and leaves out what has not happened yet", () => {
  const target = targets[0],
    data = sample(target, "2026-12-19"),
    at = "2026-12-19T12:00:00Z";
  data.latest.list_at = at;
  const rows = data.latest.results as Record<string, unknown>[];
  rows.forEach((row, i) => {
    rows[i] = {
      id: row.id,
      reason,
      at: "2026-12-19T12:00:01Z",
      completed_at: "2026-12-19T12:00:02Z",
      attempted: true,
      ms: 5,
      status: "passed",
    };
  });
  data.last_7d = [data.latest];
  const good = trial.parse(data)!,
    latest = good.latest;
  const counted = (now: string) => sampleTest(good, latest.endpoint, latest.tool, new Date(now), false);
  expect(counted("2026-12-19T12:00:02Z")?.passed).toBe(rows.length);
  expect(counted("2026-12-19T12:00:01Z")).toBeNull();
  expect(counted("2026-12-19T08:00:00Z")).toBeNull();
  for (const wrong of [
    { completed_at: "2026-12-19T12:00:00Z" },
    { at: "2026-12-19T11:00:00Z" },
    { stopped_at: "connect" },
    { stopped_at: "answer" },
    { status: "wrong_answer", stopped_at: "tools/call" },
    { status: "use_failed", stopped_at: "answer" },
  ]) {
    const bad = structuredClone(data);
    Object.assign(bad.latest.results[0], wrong);
    expect(trial.safeParse(bad).success, JSON.stringify(wrong)).toBe(false);
  }
});
