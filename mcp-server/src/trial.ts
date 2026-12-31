import { z } from "zod";
import catalog, { wording } from "./trial-catalog.generated.js";

const task = z.object({
  id: z.string(),
  en: z.string(),
  zh: z.string(),
  input: z.record(z.string(), z.string()),
  contains_all: z
    .array(z.string())
    .min(1)
    .describe("Every phrase must appear exactly in the answer. / 回答里要原样包含每一项。"),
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
  base
    .extend({
      attempted: z.literal(false),
      stopped_at: step,
      completed_at: timestamp.optional(),
      status: z.literal("connection_failed").nullable(),
    })
    .strict(),
  base
    .extend({
      attempted: z.literal(true),
      completed_at: timestamp,
      ms,
      stopped_at: step.optional(),
      status: z.enum(["use_failed", "wrong_answer", "passed"]),
    })
    .strict(),
]);
const groups = Object.entries(catalog).map(([name, group]) => ({ name, ...group }));
const inCatalog = (name?: string) => groups.some((g) => g.name === name);
const fixedGroup = (r: { endpoint: string; tool: string }) =>
  groups.find((g) => g.endpoint === r.endpoint && g.tool === r.tool);

function matchesTask(t: z.infer<typeof task>, fixed: z.infer<typeof task>) {
  return (
    t.id === fixed.id &&
    t.en === fixed.en &&
    t.zh === fixed.zh &&
    Object.keys(t.input).length === Object.keys(fixed.input).length &&
    Object.entries(fixed.input).every(([k, v]) => t.input[k] === v) &&
    t.contains_all.length === fixed.contains_all.length &&
    t.contains_all.every((s, i) => s === fixed.contains_all[i])
  );
}

const run = z
  .object({
    date: z.iso.date(),
    endpoint: z.string(),
    tool: z.string(),
    tasks: z.array(task).default([]),
    connected: z.boolean(),
    list_at: timestamp.nullable(),
    list_ms: ms.nullable(),
    listed: z.boolean().nullable(),
    results: z.array(result).default([]),
  })
  .refine((r) => {
    const fixed = fixedGroup(r);
    if (!fixed) return false;
    const sameDay = (at: string) => at.slice(0, 10) === r.date;
    if ((r.connected && r.list_ms === null) || (!r.connected && r.listed !== null)) return false;
    if (r.list_at ? !sameDay(r.list_at) : r.list_ms !== null) return false;
    const ids = new Set(r.tasks.map((t) => t.id));
    return (
      ids.size === r.tasks.length &&
      r.tasks.every((t) => fixed.tasks.some((f) => matchesTask(t, f))) &&
      new Set(r.results.map((row) => row.id)).size === r.results.length &&
      r.results.every((row, i) => {
        if (!fixed.tasks.some((t) => t.id === row.id) || !sameDay(row.at)) return false;
        const stop = row.stopped_at;
        // Nothing happens before what leads to it, and each outcome stops where that outcome is decided.
        if ((r.list_at && row.at < r.list_at) || (row.completed_at && row.completed_at < row.at)) return false;
        if (
          row.attempted &&
          stop !== undefined &&
          stop !== ({ passed: undefined, wrong_answer: "answer", use_failed: "tools/call" } as const)[row.status]
        )
          return false;
        const beforeList = stop === "initialize" || stop === "notifications/initialized";
        if (beforeList !== (r.list_at === null)) return false;
        if (beforeList || stop === "tools/list") return !row.attempted && row.completed_at === undefined;
        if (r.listed !== true) return false;
        if (row.completed_at) return sameDay(row.completed_at);
        // Skipped questions can inherit the first failed connection without making another attempt.
        return (
          stop !== "answer" && ((stop !== "connect" && stop !== "tools/call") || r.results[i - 1]?.stopped_at === stop)
        );
      })
    );
  })
  .overwrite((r) => {
    const fixed = fixedGroup(r);
    if (!fixed) return r;
    // Fill in the question text, but never attach an answer to an absent question.
    const results = fixed.tasks.flatMap(({ id }) =>
      r.tasks.some((t) => t.id === id) ? r.results.filter((row) => row.id === id) : [],
    );
    return { ...r, tasks: structuredClone(fixed.tasks), results };
  });
export const trial = z
  .object({ latest: run, last_7d: z.array(run).max(7) })
  .refine(({ latest, last_7d }) => last_7d.every((r) => r.tool === latest.tool && r.endpoint === latest.endpoint))
  .nullable()
  .describe(
    "Synthfide's public exercises, separate from scores and usage_30d. / Synthfide 的公开练习，与评分和使用者回报分开记录。",
  );
export type Trial = z.infer<typeof trial>;

type TrialState = Trial | "unconfirmed";

export function trialFor(name: string | undefined, data: unknown, status?: "unconfirmed"): TrialState {
  if (status === "unconfirmed") return status;
  if (data === undefined) return inCatalog(name) ? "unconfirmed" : null;
  if (data === null) return null;
  const parsed = trial.safeParse(data).data;
  return parsed && fixedGroup(parsed.latest)?.name === name ? parsed : "unconfirmed";
}

/** Whether everything in a run had happened by now. */
const over = (r: z.infer<typeof run>, now: Date) =>
  [r.list_at, ...r.results.flatMap((row) => [row.at, row.completed_at])].every(
    (at) => !at || Date.parse(at) <= now.getTime(),
  );

/** Daily records without an explicit run ID use their run time at this address and operation. */
export function sampleTest(
  data: Trial,
  endpoint: string,
  tool: string,
  now: Date,
  zh: boolean,
  runIds: (string | number | undefined)[] = [],
) {
  if (!data) return null;
  const end = now.toISOString().slice(0, 10);
  const start = new Date(now.getTime() - 6 * 86400000).toISOString().slice(0, 10);
  const seen = new Set<string>();
  let passed = 0,
    counted = 0,
    not_called = 0,
    missing = 0;
  let latest: { at: string; task_id: string; status: string | null; note?: string } | null = null;
  for (const [i, run] of data.last_7d.entries()) {
    if (run.endpoint !== endpoint || run.tool !== tool || run.date < start || run.date > end || !over(run, now))
      continue;
    const at = run.list_at ?? run.results.map((r) => r.at).sort()[0] ?? run.date;
    for (const { id } of run.tasks) {
      const key = JSON.stringify([runIds[i] ?? at, id]);
      if (seen.has(key)) continue;
      seen.add(key);
      const row = run.results.find((r) => r.id === id);
      const status = row ? row.status : "missing";
      if (status === "missing") missing++;
      else if (status === null) not_called++;
      else {
        counted++;
        if (status === "passed") passed++;
      }
      if (!latest || at > latest.at || (at === latest.at && id < latest.task_id)) {
        latest = {
          at,
          task_id: id,
          status,
          ...(status === "missing" ? { note: zh ? "最近一次未得到结果" : "No result on the latest run." } : {}),
        };
      }
    }
  }
  return seen.size ? { passed, counted, not_called, missing, latest, window: { start, end, timezone: "UTC" } } : null;
}

export function trialClause(value: TrialState, zh: boolean, score: number | null | undefined) {
  if (score == null || score < 90 || value === "unconfirmed") return "";
  if (!value) return (zh ? "，" : ", and ") + wording.noResults[zh ? 1 : 0];
  const { date, tasks, results } = value.latest;
  const answers = tasks.map(({ id }, i) => {
    const row = results.find((r) => r.id === id);
    const label = wording.outcomes[row ? (row.status ?? "skipped") : "missing"];
    if (zh) return `第 ${i + 1} 题${label[1]}`;
    const subject = row?.status === "wrong_answer" ? "the answer to question" : "question";
    return `${subject} ${i + 1} ${label[0]}`;
  });
  return zh
    ? `，${date} 的公开练习中，${answers.join("，")}`
    : `, and in the public exercises on ${date}, ${new Intl.ListFormat("en").format(answers)}`;
}

export function trialLine(value: TrialState, zh: boolean, name?: string) {
  if (value === "unconfirmed") return wording.unconfirmed[zh ? 1 : 0];
  if (!value) return inCatalog(name) ? wording.waiting[zh ? 1 : 0] : "";
  const title = zh ? "Synthfide 公开练习" : "Synthfide public exercises";
  const unknown = zh ? "未验证" : "Not verified";
  const { date, tool, listed, tasks, results } = value.latest;
  const labels = {
    use_failed: zh ? "使用失败" : "Tool call failed",
    passed: zh ? "通过" : "Passed",
    wrong_answer: wording.outcomes.wrong_answer[zh ? 1 : 0],
  };
  const listing =
    listed === null
      ? wording.listingUnknown[zh ? 1 : 0]
      : listed
        ? zh
          ? "已列出工具"
          : "Tool listed"
        : zh
          ? "清单里没有这个工具"
          : "Tool absent from the list";
  return [
    title,
    date,
    tool,
    listing,
    ...tasks.map(({ id }) => {
      const r = results.find((row) => row.id === id);
      if (!r) return `${id} ${unknown}`;
      const detail = r.reason[zh ? "zh" : "en"];
      const stop = r.stopped_at ? steps[r.stopped_at] : undefined;
      const where = stop ? (zh ? `停在${stop[1]}。` : `Stopped while ${stop[0]}.`) : "";
      if (!r.attempted) return `${id} ${zh ? "没有调用，" : "No tool call. "}${where} ${detail}`;
      return [`${id} ${labels[r.status]} (${r.ms} ${zh ? "毫秒" : "ms"})`, where, detail].filter(Boolean).join(" ");
    }),
  ].join(" · ");
}
