import { z } from "zod";
import catalog from "./trial-catalog.generated.js";

const task = z.object({
  id: z.string(), en: z.string(), zh: z.string(), input: z.record(z.string(), z.string()),
  contains_all: z.array(z.string()).min(1).describe("Every phrase must appear exactly in the answer. / 回答里要原样包含每一项。"),
});
const steps = {
  initialize: ["starting the connection", "建立连接"],
  "notifications/initialized": ["confirming the connection", "确认连接"],
  "tools/list": ["reading the tool list", "读取工具清单"],
  read_only: ["checking whether the tool only reads data", "核对只读标记"],
  retry_after: ["waiting to try again", "等待稍后重试"],
  connect: ["connecting to the tool", "连接工具"],
  previous_call: ["waiting for the previous call", "上一题调用"],
  "tools/call": ["calling the tool", "调用工具"],
  answer: ["checking the answer", "核对回答"],
};
const step = z.enum(Object.keys(steps) as (keyof typeof steps)[]);
const reason = z.object({ en: z.string().min(1), zh: z.string().min(1) });
const ms = z.int().nonnegative();
const timestamp = z.iso.datetime({ precision: 0 });
const base = z.object({ id: z.string(), at: timestamp, reason });
const result = z.union([
  base.extend({ attempted: z.literal(false), stopped_at: step, completed_at: timestamp.optional(),
    status: z.literal("connection_failed").nullable() }).strict(),
  base.extend({ attempted: z.literal(true), completed_at: timestamp, ms, stopped_at: step.optional(),
    status: z.enum(["use_failed", "wrong_answer", "passed"]) }).strict(),
]);
const groups = Object.entries(catalog).map(([name, group]) => ({ name, ...group }));
const fixedGroup = (r: {endpoint: string, tool: string}) =>
  groups.find(g => g.endpoint === r.endpoint && g.tool === r.tool);

function matchesTask(t: z.infer<typeof task>, fixed: z.infer<typeof task>) {
  return t.id === fixed.id && t.en === fixed.en && t.zh === fixed.zh &&
    Object.keys(t.input).length === Object.keys(fixed.input).length &&
    Object.entries(fixed.input).every(([k, v]) => t.input[k] === v) &&
    t.contains_all.length === fixed.contains_all.length && t.contains_all.every((s, i) => s === fixed.contains_all[i]);
}

const run = z.object({
  date: z.iso.date(), endpoint: z.string(), tool: z.string(), tasks: z.array(task).default([]),
  connected: z.boolean(), list_at: timestamp.nullable(), list_ms: ms.nullable(),
  listed: z.boolean().nullable(), results: z.array(result).default([]),
}).refine(r => {
  const fixed = fixedGroup(r);
  if (!fixed) return false;
  const sameDay = (at: string) => at.slice(0, 10) === r.date;
  const needsList = r.connected || r.listed !== null || r.list_ms !== null ||
    r.results.some(row => row.attempted || row.completed_at !== undefined ||
      (row.stopped_at !== "initialize" && row.stopped_at !== "notifications/initialized"));
  if (r.list_at ? !sameDay(r.list_at) : needsList) return false;
  const ids = new Set(r.tasks.map(t => t.id));
  return ids.size === r.tasks.length && r.tasks.every(t => fixed.tasks.some(f => matchesTask(t, f))) &&
    new Set(r.results.map(row => row.id)).size === r.results.length &&
    r.results.every((row, i) => {
      if (!fixed.tasks.some(t => t.id === row.id) || !sameDay(row.at)) return false;
      if (row.completed_at) return sameDay(row.completed_at);
      // Skipped questions can inherit the first failed connection without making another attempt.
      const stop = row.stopped_at;
      return stop !== "answer" && ((stop !== "connect" && stop !== "tools/call") || r.results[i - 1]?.stopped_at === stop);
    });
}).overwrite(r => {
  const fixed = fixedGroup(r);
  if (!fixed) return r;
  // Fill in the question text, but never attach an answer to an absent question.
  const results = fixed.tasks.flatMap(({ id }) =>
    r.tasks.some(t => t.id === id) ? r.results.filter(row => row.id === id) : []);
  return { ...r, tasks: structuredClone(fixed.tasks), results };
});
export const trial = z.object({ latest: run, last_7d: z.array(run).max(7) })
  .refine(({ latest, last_7d }) => last_7d.every(r => r.tool === latest.tool && r.endpoint === latest.endpoint))
  .nullable().describe(
  "Synthfide's public exercises, separate from scores and usage_30d. / Synthfide 的公开练习，与评分和使用者回报分开记录。");
export type Trial = z.infer<typeof trial>;

export function trialFor(name: string | undefined, data: unknown): Trial {
  const parsed = trial.safeParse(data).data;
  return parsed && fixedGroup(parsed.latest)?.name === name ? parsed : null;
}

export function trialLine(value: Trial, zh: boolean) {
  const title = zh ? "Synthfide 公开练习" : "Synthfide public exercises";
  const unknown = zh ? "未验证" : "Not verified";
  const fixed = value && fixedGroup(value.latest);
  if (!value || !fixed) return `${title} · ${unknown}`;
  const { date, tool, listed, results } = value.latest;
  const labels = zh ? { connection_failed: "连接失败", use_failed: "使用失败", wrong_answer: "答案不对", passed: "通过" }
    : { connection_failed: "Connection failed", use_failed: "Tool call failed", wrong_answer: "Wrong answer", passed: "Passed" };
  const listing = listed === null ? (zh ? "是否列出工具 · 未验证" : "Tool listing · Not verified")
    : listed ? (zh ? "已列出工具" : "Tool listed") : (zh ? "清单里没有这个工具" : "Tool absent from the list");
  return [title, date, tool, listing, ...fixed.tasks.map(({ id }) => {
    const r = results.find(row => row.id === id);
    if (!r) return `${id} ${unknown}`;
    const detail = r.reason[zh ? "zh" : "en"];
    const stop = r.stopped_at ? steps[r.stopped_at] : undefined;
    const where = stop ? (zh ? `停在${stop[1]}。` : `Stopped while ${stop[0]}.`) : "";
    if (!r.attempted) return `${id} ${zh ? "没有调用，" : "No tool call. "}${where} ${detail} · ${zh ? "回答未验证" : "Answer not verified"}`;
    return [`${id} ${labels[r.status]} (${r.ms} ${zh ? "毫秒" : "ms"})`, where, detail].filter(Boolean).join(" ");
  })].join(" · ");
}
