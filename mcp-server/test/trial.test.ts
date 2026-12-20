import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createServer } from "node:http";
import { once } from "node:events";
import { expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { z } from "zod";
import { handle } from "../src/worker.js";
import { trial, trialFor, trialLine } from "../src/trial.js";
import { built } from "../scripts/build-path.mjs";

const origin = "https://mcp.synthfide.com";
const read = (p: string) => JSON.parse(readFileSync(new URL("../../" + p, import.meta.url), "utf8"));
const groups = read("mcp-score/trials/tasks.json");
const targets = Object.keys(groups);
const today = new Date().toISOString().slice(0, 10);
const ids = (rows: {id: string}[]) => rows.map(row => row.id);
const reason = { en: "The tool was not marked read-only.", zh: "工具没有标明只读。" };

function sample(target: string, date = today) {
  const group = groups[target];
  const at = date + "T00:00:00Z";
  const day = { ...group, date, listed: true, connected: true, list_at: at, list_ms: 12,
    results: ids(group.tasks).map(id => ({ id, at, attempted: false, stopped_at: "read_only", status: null, reason })) };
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
    expect.soft(tools.tools.find(t => t.name === "check_mcp")?.outputSchema?.properties, target + " check_mcp").toHaveProperty("trial");
    const result = await client.callTool({ name: "check_mcp", arguments: { target } });
    expect(result.isError).toBeFalsy();
    expect(result.structuredContent?.name).toBe(target);
    const note = result.structuredContent?.trial_note;
    expect.soft(note, target + " trial_note").toBeTypeOf("string");
    if (typeof note === "string") expect(result.content).toContainEqual(expect.objectContaining({
      type: "text", text: expect.stringContaining(note),
    }));
    return result.structuredContent!;
  } finally { await client.close(); }
}

const server = z.object({
  $schema: z.literal("https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json"),
  name: z.literal("io.github.synthfide/synthfide-mcp"), version: z.string().min(1),
  description: z.string().regex(/[a-z].*[\u4e00-\u9fff]/i),
  remotes: z.array(z.object({ type: z.literal("streamable-http"), url: z.literal(origin + "/mcp") })).min(1),
});

async function check(target: string, request: typeof fetch, localBase?: string) {
  const get = async (url: string) => {
    const r = await request(url);
    expect(r.status, url).toBe(200);
    return r.json();
  };
  const path = ".well-known/ai-catalog.json";
  const cat = await get(origin + "/" + path);
  expect(cat).toEqual({ specVersion: "1.0", entries: [{
    identifier: "urn:air:synthfide.com:mcp:synthfide-mcp", type: "application/mcp-server-card+json", url: origin + "/mcp/server-card",
  }] });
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
  const expected = localBase ? sample(target) : (await get("https://synthfide.com/mcp/api/" + target + ".json")).trial;
  const worker = await call(new StreamableHTTPClientTransport(new URL(mcp.remotes[0].url), { fetch: request }), target);
  const local = await call(new StdioClientTransport({ command: process.execPath, args: [fileURLToPath(built("index.js")), "--read-only"],
    env: localBase ? { SYNTHFIDE_API_BASE: localBase, SYNTHFIDE_LOOKUP_BASE: localBase } : {} }), target);
  for (const [source, data] of Object.entries({ site: expected, "/check": web.trial, remote: worker.trial, local: local.trial })) {
    expect.soft(data, target + " " + source + " · Not verified / 未验证").toBeTruthy();
    if (data) validate(target, data);
  }
  for (const answer of [web, worker, local]) {
    expect.soft(answer.trial).toEqual(expected);
    expect.soft(answer.trial_note).toEqual(web.trial_note);
    expect(answer.usage_30d).toEqual(web.usage_30d);
    expect(answer.score).toEqual(web.score);
    if (localBase) expect(answer.trial_note).toContain("No tool call. Stopped while checking whether the tool only reads data.");
  }
}

it("compares stdio, Streamable HTTP and OpenAPI for all fixed servers", async () => {
  const shard = {
    k: Object.fromEntries(targets.map(t => ["name:" + t, [t]])),
    s: Object.fromEntries(targets.map(t => [t, [t, 80, true, "remote", "active", null, "Docs"]])),
  };
  const site = createServer((req, res) => {
    const name = targets.find(t => req.url === "/api/" + t + ".json");
    const report = name && { name, score: 80, trial: sample(name), usage_30d: null };
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify(req.url?.includes("/find/") ? shard : report));
  });
  site.listen(0, "127.0.0.1");
  await once(site, "listening");
  try {
    const base = "http://127.0.0.1:" + (site.address() as {port: number}).port;
    const env = { SYNTHFIDE_API_BASE: base, ASSETS: { fetch: async () => Response.json(shard) } };
    for (const target of targets) await check(target, (input, init) => handle(new Request(input, init), env), base);
  } finally { site.close(); }
});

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
  expect(trialLine(null, true)).toContain("未验证");
  expect(trialLine(null, false)).toContain("Not verified");
  Object.assign(data.latest.results[0], { attempted: true, completed_at: data.latest.results[0].at,
    stopped_at: "tools/call", ms: 15, status: "use_failed",
    reason: { en: "The server returned HTTP 503.", zh: "服务器返回 HTTP 503。" } });
  for (const zh of [true, false]) expect(trialLine(trial.parse(data), zh)).toContain("HTTP 503");
});

it.each(targets)("keeps every fixed question in order for partial snapshots of %s", target => {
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
    expect(value?.latest.results).toHaveLength(1);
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

it("requires timestamps for the stages reached before a send failure", () => {
  const target = targets[0];
  const data = sample(target);
  const day = data.latest;
  const at = day.list_at;
  Object.assign(day, { connected: false, listed: null, list_ms: null, list_at: null });
  for (const row of day.results) Object.assign(row, { stopped_at: "initialize", status: "connection_failed" });
  expect(trialFor(target, data)).not.toBeNull();
  for (const row of day.results) row.stopped_at = "tools/list";
  expect(trialFor(target, data)).toBeNull();
  day.list_at = at;
  expect(trialFor(target, data)).not.toBeNull();
  Object.assign(day, { connected: true, listed: true, list_ms: 12 });
  for (const row of day.results) row.stopped_at = "connect";
  expect(trialFor(target, data)).toBeNull();
  day.results[0].completed_at = at;
  expect(trialFor(target, data)).not.toBeNull();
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
  data.latest.results[0] = { ...row, attempted: true, status: "use_failed", stopped_at: "tools/call",
    at: "2026-12-19T23:59:59Z" };
  expect(trial.safeParse(data).success).toBe(false);
  Object.assign(data.latest.results[0], { completed_at: "2026-12-20T00:00:03Z" });
  expect(trial.safeParse(data).success).toBe(false);
  Object.assign(data.latest.results[0], { completed_at: "2026-12-19T23:59:59Z" });
  expect(trialLine(trial.parse(data), false)).toContain("98765 ms");
});

it("rejects unexpected destinations, questions and duplicate evidence", () => {
  expect(trialFor(targets[1], sample(targets[0]))).toBeNull();
  for (const change of [
    (day: any) => { day.endpoint = "https://example.org/"; },
    (day: any) => { day.tool = "another_tool"; },
    (day: any) => { day.tasks[0].input.url = "https://example.org/"; },
    (day: any) => { day.tasks[0].contains_all = ["unrelated"]; },
    (day: any) => { day.tasks.push(day.tasks[0]); },
    (day: any) => { day.results[0].id = "unknown"; },
    (day: any) => { day.results.push(day.results[0]); },
  ]) {
    const data = structuredClone(sample(targets[0]));
    change(data.latest);
    expect(trial.safeParse(data).success).toBe(false);
  }
});

it.runIf(process.env.SYNTHFIDE_LIVE === "1").each(targets)("published lookups agree for %s", target => check(target, fetch), 90000);
