import { z } from "zod";
import type { ScoreClient } from "./data.js";
import { shard, words } from "./lookup.js";
import { sampleTest, trialFor, type Trial } from "./trial.js";
import catalog from "./trial-catalog.generated.js";

export const findInput = z.strictObject({
  need: z.string().min(1).refine(s => [...s].length <= 200, "Use up to 200 characters. / 请写 200 字以内。")
    .meta({ maxLength: 200, description: "What you want to do. Synthfide does not save your request text. / 你想做什么。Synthfide 不保存需求文字。" }),
  connect: z.enum(["remote", "local", "any"]).default("any").describe("Connect online or install locally. / 在线连接或本地安装。"),
  no_sign_in: z.boolean().default(false).describe("Only show lists or samples seen without signing in. / 只看免登录读到清单或通过练习的工具。"),
  read_only: z.boolean().default(false).describe("Only show features marked read-only. / 只看标为只读的功能。"),
  limit: z.int().min(1).max(3).default(3).describe("Total across both lists. / 两份清单合计上限。"),
  lang: z.enum(["en", "zh"]).default("en"),
});
export type FindInput = z.infer<typeof findInput>;
type Rules = { max_servers_per_word: number; word_shards: number; server_shards: number; skip: string[]; zh: Record<string, string[]> };
type Operation = { name: string; terms: string[]; marked: "reads" | "writes" | "writes_not_delete" | "deletes" | "unmarked" };
type Way = { kind: "remote" | "local"; domain?: string | null; declared_keys?: boolean; package?: Record<string, unknown>;
  read_at?: string; marks?: Record<string, number>; operations?: Operation[]; endpoint?: string; trial?: Trial };
type Server = { terms: string[]; ways: Way[]; has_page: boolean; score: number | null; usage_30d: Record<string, unknown> | null; unconfirmed: boolean };
type Candidate = { name: string; server: Server; way: Way; index: number; operation?: Operation; match_level: "A" | "B";
  evidence_level: "E3" | "E1" | "E0"; sample: ReturnType<typeof sampleTest>; sign_in: string; unconfirmed: boolean };

export function needWords(need: string, rules: Rules) {
  const plain = need.replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/\bread[ _-]+only\b/gi, " ");
  const terms = new Set(words(plain).filter(w => !rules.skip.includes(w)));
  for (const [phrase, tokens] of Object.entries(rules.zh)) {
    if (need.includes(phrase)) for (const token of tokens) terms.add(token);
  }
  return [...terms].sort();
}

async function files<T>(client: ScoreClient, kind: "word" | "server", keys: Set<string>, count: number) {
  const groups = new Map<number, string[]>();
  for (const key of keys) {
    const index = parseInt(shard(key), 16) % count;
    if (!groups.has(index)) groups.set(index, []);
    groups.get(index)!.push(key);
  }
  const result = new Map<string, T>();
  await Promise.all([...groups].map(async ([index, names]) => {
    const rows = await client.findFile<Record<string, T>>(`${kind}-${index}`);
    for (const name of names) if (Object.hasOwn(rows, name)) result.set(name, rows[name]);
  }));
  return result;
}

function compareText(a: string, b: string) {
  // Compare Unicode code points, including characters outside the BMP.
  let i = 0;
  while (i < a.length && i < b.length) {
    const x = a.codePointAt(i)!, y = b.codePointAt(i)!;
    if (x !== y) return x - y;
    i += x > 0xffff ? 2 : 1;
  }
  return a.length - b.length;
}

function compare(a: Candidate, b: Candidate) {
  const level = compareText(a.match_level, b.match_level) || compareText(b.evidence_level, a.evidence_level);
  if (level) return level;
  if (a.evidence_level === "E3") {
    const x = a.sample!, y = b.sample!;
    const ratio = y.passed * x.counted - x.passed * y.counted || y.passed - x.passed;
    if (ratio) return ratio;
  }
  return (b.server.score ?? -1) - (a.server.score ?? -1) || compareText(a.name, b.name) ||
    a.index - b.index || compareText(a.operation?.name ?? "", b.operation?.name ?? "");
}

function domain(c?: Candidate) {
  return c?.way.kind === "remote" ? c.way.domain : null;
}

function chooseBackup(sorted: Candidate[]) {
  const [first, second] = sorted;
  const primary = domain(first);
  if (!primary || !domain(second)) return false;
  const i = sorted.findIndex((c, i) => i > 0 && c.match_level === second.match_level &&
    c.evidence_level === second.evidence_level && domain(c) && domain(c) !== primary);
  if (i > 1) sorted.splice(1, 0, ...sorted.splice(i, 1));
  return i > 0;
}

function describe(c: Candidate, client: ScoreClient, role: string, zh: boolean, different: boolean) {
  const { name, way, operation, server, sample, sign_in, match_level, evidence_level } = c;
  const t = (en: string, cn: string) => zh ? cn : en;
  const unverified = [t("Cost", "费用"), t("Time needed", "耗时"), t("Where data goes", "数据去向"),
    t("Whether it can complete your task", "是否真能完成这个需求")];
  if (!operation) unverified.unshift(t("Self-description only, unverified", "只有自述，未验证"));
  if (match_level === "B" && operation) unverified.unshift(t("Only the server description matched.", "只有服务器介绍匹配。"));
  if (c.unconfirmed) unverified.push(t("Public sample results are unconfirmed.", "公开样例结果暂未确认"));
  if (sign_in === "listed_without_sign_in" || sign_in === "unknown")
    unverified.push(t("Whether you need to sign in to use it", "调用时是否要求登录"));
  const changes = operation && ["writes", "writes_not_delete", "deletes"].includes(operation.marked);
  const group = catalog[name as keyof typeof catalog];
  const tasks = group && group.endpoint === way.endpoint && group.tool === operation?.name ? group.tasks : null;
  const marks = way.marks;
  return {
    name, page: server.has_page ? client.page(name) : null, role, match_level, evidence_level,
    ...(different ? { backup_note: t("The connection address differs from the first choice.", "连接地址与首选不同") } : {}),
    server_text: { note: t("Server's own description", "服务器自述"), matched_operation: operation?.name ?? null,
      marked: operation?.marked ?? null },
    way: { connect: way.kind, index: c.index, ...(way.package ? { package: way.package } : {}) }, sign_in,
    marks: marks ? { note: t("Marked by the server", "服务器自述"), reads: marks.reads,
      writes: marks.writes + marks.writes_not_delete, deletes: marks.deletes, unmarked: marks.unmarked } : null,
    evidence: {
      sample_test: sample, tool_list_read_at: way.read_at ?? null,
      transparency_score: server.score, transparency_note: t("Measures public information only.", "只衡量公开信息"),
      usage_30d: server.usage_30d, usage_note: t("These reports cover the server as a whole.", "整个服务器的回报，不针对这个功能"),
    },
    how_to_check: tasks ? { rule: t("The answer must include every listed phrase exactly.", "回答里要原样包含每一项指定文字。"),
      questions: tasks.map(q => ({ id: q.id, question: q[zh ? "zh" : "en"], input: q.input, contains_all: q.contains_all })) } : null,
    unverified,
    ...(changes ? { retry_note: t("This feature may change data. After a failure or timeout, check whether the last attempt took effect before deciding to retry.",
      "这个功能可能会改变数据。失败或超时后，先确认上一次有没有生效，再决定是否重试") } : {}),
  };
}

export async function findTool(client: ScoreClient, input: FindInput, now = new Date()) {
  const zh = input.lang === "zh";
  const rules = await client.findFile<Rules>("rules");
  const terms = new Set(needWords(input.need, rules)), ignored_words: string[] = [];
  const lists = await files<string[]>(client, "word", terms, rules.word_shards);
  const names = new Set<string>();
  for (const term of terms) {
    const list = lists.get(term) ?? [];
    if (list.length > rules.max_servers_per_word) { ignored_words.push(term); terms.delete(term); }
    else for (const name of list) names.add(name);
  }
  const matches = (tokens: string[]) => tokens.some(t => terms.has(t));
  const servers = await files<Server>(client, "server", names, rules.server_shards);
  const excluded = { connect: 0, no_sign_in: 0, read_only: 0 };
  const best: Candidate[] = [];
  for (const name of names) {
    const server = servers.get(name);
    if (!server) throw new Error("Incomplete find_tool data");
    if (!matches(server.terms)) continue;
    let winner: Candidate | undefined;
    for (const [index, way] of server.ways.entries()) {
      const remote = way.kind === "remote";
      const data = trialFor(name, way.trial ?? null, server.unconfirmed ? "unconfirmed" : undefined);
      // trialFor validates the ledger and keeps its order without changing the check_mcp schema.
      const runIds = data && data !== "unconfirmed" ? way.trial?.last_7d.map(r =>
        "run_id" in r && (typeof r.run_id === "string" || typeof r.run_id === "number") ? r.run_id : undefined) : undefined;
      const listed = remote && way.read_at && way.declared_keys === false;
      const operations = remote && way.read_at && way.operations?.length ? way.operations : [undefined];
      for (const operation of operations) {
        const sample = operation && way.endpoint && data !== "unconfirmed" ? sampleTest(data, way.endpoint, operation.name, now, zh, runIds) : null;
        const sign_in = remote && way.declared_keys ? "declared_keys" : !listed ? "unknown" :
          sample?.passed ? "used_without_sign_in" : "listed_without_sign_in";
        const connect = input.connect !== "any" && way.kind !== input.connect;
        const login = input.no_sign_in && !["listed_without_sign_in", "used_without_sign_in"].includes(sign_in);
        const write = input.read_only && operation?.marked !== "reads";
        if (connect) excluded.connect++;
        if (login) excluded.no_sign_in++;
        if (write) excluded.read_only++;
        if (connect || login || write) continue;
        const candidate: Candidate = { name, server, way, index, operation, sample, sign_in, unconfirmed: data === "unconfirmed",
          match_level: operation && matches(operation.terms) ? "A" : "B",
          evidence_level: sample?.passed ? "E3" : operation ? "E1" : "E0" };
        if (!winner || compare(candidate, winner) < 0) winner = candidate;
      }
    }
    if (winner) best.push(winner);
  }
  best.sort(compare);
  const different = chooseBackup(best);
  const selected = best.slice(0, input.limit).map((c, i) => describe(c, client, ["primary", "backup", "alternative"][i], zh, i === 1 && different));
  const results = selected.filter(c => c.evidence_level !== "E0");
  const unverified_candidates = selected.filter(c => c.evidence_level === "E0");
  const status = !terms.size ? "need_information" : results.length ? "found" : selected.length ? "insufficient_evidence" :
    Object.values(excluded).some(Boolean) ? "constraint_conflict" : "no_match";
  const sentences = {
    need_information: ["Describe the task in a few words. Set connect, no_sign_in and read_only separately.", "请补充要做的事。连接方式、免登录和只读要求请分别用 connect、no_sign_in 和 read_only 填写。"],
    found: [results.length === 1 ? "Found one option with a listed feature." : `Found ${results.length} options with listed features.`, `找到 ${results.length} 个列出了具体功能的选项。`],
    no_match: ["No server description matched these words.", "没有服务器介绍匹配这些词。"],
    constraint_conflict: ["No related option met all your requirements.", "相关选项都未能满足全部条件。"],
    insufficient_evidence: ["Only server descriptions matched. These options are unverified.", "只有自述，未验证。"],
  };
  return { status, conclusion: sentences[status][zh ? 1 : 0], results, unverified_candidates, ignored_words,
    ...(status === "constraint_conflict" ? { excluded } : {}) };
}
