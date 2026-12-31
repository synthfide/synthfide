import { z } from "zod";
import { FindBuildChanged, type ScoreClient } from "./data.js";
import { compareText, place } from "./find-index.js";
import { words } from "./lookup.js";
import { sampleTest, trialFor, type Trial } from "./trial.js";
import catalog from "./trial-catalog.generated.js";

export const findInput = z.strictObject({
  need: z
    .string()
    .min(1)
    .refine((s) => [...s].length <= 200, "Use up to 200 characters. / 请写 200 字以内。")
    .meta({
      maxLength: 200,
      description:
        "What you want to do. Synthfide does not save your request text. / 你想做什么。Synthfide 不保存需求文字。",
    }),
  connect: z
    .enum(["remote", "local", "any"])
    .default("any")
    .describe("Connect online or install locally. / 在线连接或本地安装。"),
  no_sign_in: z
    .boolean()
    .default(false)
    .describe("Only show lists or samples seen without signing in. / 只看免登录读到清单或通过练习的工具。"),
  read_only: z.boolean().default(false).describe("Only show features marked read-only. / 只看标为只读的功能。"),
  limit: z.int().min(1).max(3).default(3).describe("Total across both lists. / 两份清单合计上限。"),
  lang: z.enum(["en", "zh"]).default("en").describe("Answer language. / 回答语言。"),
});
export type FindInput = z.infer<typeof findInput>;
const token = z.string().regex(/^[a-z0-9]{2,}$/);
const manifest = z.object({
  build: z.string(),
  skip: z.array(token).min(1),
  zh: z.record(z.string().min(1), z.array(token).min(1)),
});
type Rules = z.infer<typeof manifest>;
const count = z.int().nonnegative();
const marks = z.strictObject({
  reads: count,
  writes: count,
  writes_not_delete: count,
  deletes: count,
  unmarked: count,
});
const operation = z.strictObject({
  name: z.string().regex(/^[A-Za-z0-9_.\-/]{1,128}$/),
  terms: z.array(token),
  marked: marks.keyof(),
});
const remote = z
  .strictObject({
    kind: z.literal("remote"),
    domain: z
      .string()
      .regex(/^[a-z0-9-]+(?:\.[a-z0-9-]+)+$/)
      .nullable(),
    declared_keys: z.boolean().nullable(),
    read_at: z.iso.datetime({ precision: 0 }).optional(),
    marks: marks.optional(),
    operations: z.array(operation).optional(),
    endpoint: z.string().url().optional(),
    trial: z.custom<Trial>().optional(),
  })
  .refine((w) => {
    if (!w.read_at) return !w.operations && !w.marks && !w.endpoint && w.trial === undefined;
    if (!w.operations || !w.marks || !!w.endpoint !== (w.trial !== undefined)) return false;
    const remaining = { ...w.marks };
    return w.operations.every((op) => --remaining[op.marked] >= 0);
  });
const local = z.strictObject({
  kind: z.literal("local"),
  package: z.strictObject({ type: z.string(), id: z.string(), version: z.string().nullable().optional() }),
});
const evidence = z.strictObject({
  terms: z.array(token),
  ways: z.array(z.discriminatedUnion("kind", [remote, local])).min(1),
  has_page: z.boolean(),
  score: z.number().min(0).max(100).nullable(),
  usage_30d: z.record(z.string(), z.unknown()).nullable(),
  unconfirmed: z.boolean(),
});
/** One server under one word, as written by find-index.js. */
type Row = [
  name: string,
  score: number | null,
  domain: string | null | (string | null)[],
  full: number | number[],
  bare: number | number[],
  hit: number | number[],
  own: number,
];
type Found = {
  name: string;
  score: number | null;
  domains: (string | null)[];
  full: number[];
  bare: number[];
  hit: number[];
  own: number;
};
const each = <T>(x: T | T[]) => (Array.isArray(x) ? x : [x]);
const MAX_TERMS = 24;
type Operation = z.infer<typeof operation>;
type Server = z.infer<typeof evidence>;
type Way = {
  kind: "remote" | "local";
  domain?: string | null;
  declared_keys?: boolean | null;
  package?: Record<string, unknown>;
  read_at?: string;
  marks?: Record<string, number>;
  operations?: Operation[];
  endpoint?: string;
  trial?: Trial;
};
type Candidate = {
  name: string;
  server: Server;
  way: Way;
  index: number;
  operation?: Operation;
  match_level: "A" | "B";
  evidence_level: "E3" | "E1" | "E0";
  sample: ReturnType<typeof sampleTest>;
  sign_in: string;
  unconfirmed: boolean;
};

const signInWords = new Set(["login", "logon", "signin", "sso", "auth", "authenticate", "authentication"]);
const signInStart = new Set(["log", "logging", "sign", "signing"]);
const signInEnd = new Set(["in", "on", "into"]);
for (const start of signInStart) {
  for (const end of signInEnd) signInWords.add(start + end);
}
const camel = /(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/;

function needTokens(text: string) {
  const tokens: { word: string; gap: string }[] = [];
  let end = 0;
  for (const match of text.matchAll(/[A-Za-z]+|[0-9]+/g)) {
    let gap = text.slice(end, match.index);
    const raw = match[0],
      lower = raw.toLowerCase();
    // Preserve whole sign-in words and separated components such as LoG-iN.
    const preserve = signInWords.has(lower) || signInStart.has(lower) || signInEnd.has(lower);
    const parts = preserve ? [raw] : raw.split(camel);
    for (const part of parts) {
      tokens.push({ word: part.toLowerCase(), gap });
      gap = "";
    }
    end = match.index + raw.length;
  }
  return tokens;
}

export function needWords(need: string, rules: Rules, ignoredSignInPhrases = new Set<string>()) {
  const tokens = needTokens(need),
    kept: string[] = [];
  for (let i = 0; i < tokens.length; i++) {
    const { word } = tokens[i],
      next = tokens[i + 1];
    if (signInStart.has(word) && next && signInEnd.has(next.word)) {
      ignoredSignInPhrases.add(word + (next.gap.includes("-") ? "-" : " ") + next.word);
      i++;
    } else if (signInWords.has(word)) {
      ignoredSignInPhrases.add(word);
    } else if (
      (word === "don" && next?.word === "t" && ["'", "’"].includes(next.gap)) ||
      (word === "read" && next?.word === "only" && /^[ _-]*$/.test(next.gap))
    ) {
      i++;
    } else {
      kept.push(word);
    }
  }
  const terms = new Set(words(kept.join(" ")).filter((w) => !rules.skip.includes(w)));
  for (const [phrase, tokens] of Object.entries(rules.zh)) {
    if (need.includes(phrase)) for (const token of tokens) terms.add(token);
  }
  return [...terms].sort();
}

function compare(a: Candidate, b: Candidate) {
  const level = compareText(a.match_level, b.match_level) || compareText(b.evidence_level, a.evidence_level);
  if (level) return level;
  if (a.evidence_level === "E3") {
    const x = a.sample!,
      y = b.sample!;
    const ratio = y.passed * x.counted - x.passed * y.counted || y.passed - x.passed;
    if (ratio) return ratio;
  }
  return (
    (b.server.score ?? -1) - (a.server.score ?? -1) ||
    compareText(a.name, b.name) ||
    a.index - b.index ||
    compareText(a.operation?.name ?? "", b.operation?.name ?? "")
  );
}

function domain(c?: Candidate) {
  return c?.way.kind === "remote" ? c.way.domain : null;
}

function chooseBackup(sorted: Candidate[]) {
  const [first, second] = sorted;
  const primary = domain(first);
  if (!primary || !domain(second)) return false;
  const i = sorted.findIndex(
    (c, i) =>
      i > 0 &&
      c.match_level === second.match_level &&
      c.evidence_level === second.evidence_level &&
      domain(c) &&
      domain(c) !== primary,
  );
  if (i > 1) sorted.splice(1, 0, ...sorted.splice(i, 1));
  return i > 0;
}

function describe(c: Candidate, client: ScoreClient, role: string, zh: boolean, different: boolean) {
  const { name, way, operation, server, sample, sign_in, match_level, evidence_level } = c;
  const t = (en: string, cn: string) => (zh ? cn : en);
  const unverified = [
    t("Cost", "费用"),
    t("Time needed", "耗时"),
    t("Where data goes", "数据去向"),
    t("Whether it can complete your task", "是否真能完成这个需求"),
  ];
  if (!operation) unverified.unshift(t("Self-description only, unverified", "只有自述，未验证"));
  if (match_level === "B" && operation)
    unverified.unshift(t("Only the server description matched.", "只有服务器介绍匹配。"));
  if (c.unconfirmed) unverified.push(t("Public sample results are unconfirmed.", "公开样例结果暂未确认"));
  if (sign_in === "listed_without_sign_in" || sign_in === "unknown")
    unverified.push(t("Whether you need to sign in to use it", "调用时是否要求登录"));
  const changes = operation && ["writes", "writes_not_delete", "deletes"].includes(operation.marked);
  const group = catalog[name as keyof typeof catalog];
  const tasks = group && group.endpoint === way.endpoint && group.tool === operation?.name ? group.tasks : null;
  const marks = way.marks;
  return {
    name,
    page: server.has_page ? client.page(name) : null,
    role,
    match_level,
    evidence_level,
    ...(different
      ? { backup_note: t("The connection address differs from the first choice.", "连接地址与首选不同") }
      : {}),
    server_text: {
      note: t("Server's own description", "服务器自述"),
      matched_operation: operation?.name ?? null,
      marked: operation?.marked ?? null,
    },
    way: { connect: way.kind, index: c.index, ...(way.package ? { package: way.package } : {}) },
    sign_in,
    marks: marks
      ? {
          note: t("Marked by the server", "服务器自述"),
          reads: marks.reads,
          writes: marks.writes + marks.writes_not_delete,
          deletes: marks.deletes,
          unmarked: marks.unmarked,
        }
      : null,
    evidence: {
      sample_test: sample,
      tool_list_read_at: way.read_at ?? null,
      transparency_score: server.score,
      transparency_note: t("Measures public information only.", "只衡量公开信息"),
      usage_30d: server.usage_30d,
      usage_note: t("These reports cover the server as a whole.", "整个服务器的回报，不针对这个功能"),
    },
    how_to_check: tasks
      ? {
          rule: t("The answer must include every listed phrase exactly.", "回答里要原样包含每一项指定文字。"),
          questions: tasks.map((q) => ({
            id: q.id,
            question: q[zh ? "zh" : "en"],
            input: q.input,
            contains_all: q.contains_all,
          })),
        }
      : null,
    unverified,
    ...(changes
      ? {
          retry_note: t(
            "This feature may change data. After a failure or timeout, check whether the last attempt took effect before deciding to retry.",
            "这个功能可能会改变数据。失败或超时后，先确认上一次有没有生效，再决定是否重试",
          ),
        }
      : {}),
  };
}

export async function findTool(client: ScoreClient, input: FindInput, now = new Date()) {
  try {
    return await lookupBuild(client, input, now);
  } catch (error) {
    if (!(error instanceof FindBuildChanged)) throw error;
    return lookupBuild(client, input, now);
  }
}

/** The kinds of ways (find-index.js) that meet the three requirements. */
function allowedKinds({ connect, no_sign_in, read_only }: Pick<FindInput, "connect" | "no_sign_in" | "read_only">) {
  let mask = 0;
  for (let k = 0; k < 8; k++)
    if ((connect === "any" || !!(k & 4) === (connect === "remote")) && (!no_sign_in || k & 2) && (!read_only || k & 1))
      mask |= 1 << k;
  return mask;
}

/** The few servers that can be in the answer: the best three, the first two address owners of each level for the backup
 * (the owner of the way that would be shown: the first one that meets the requirements),
 * and every server ranked by public exercises, whose place depends on the day. */
function shortlist(rows: Iterable<Found>, allowed: number) {
  const levels: { name: string; score: number | null; domain: string | null }[][] = [[], [], []],
    picked = new Set<string>();
  for (const r of rows) {
    if (!(r.own & 1)) continue;
    for (const [level, kinds] of [r.hit, r.full, r.bare].entries()) {
      const at = kinds.findIndex((k) => k & allowed);
      if (at < 0) continue;
      if (r.own & 2) picked.add(r.name);
      levels[level].push({ name: r.name, score: r.score, domain: r.domains[at] });
      break;
    }
  }
  let left = 3;
  for (const [level, list] of levels.entries()) {
    list.sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || compareText(a.name, b.name));
    for (const r of list.slice(0, left)) {
      picked.add(r.name);
      left--;
    }
    const owners = new Set<string>();
    for (const r of list) {
      if (!r.domain || owners.has(r.domain)) continue;
      owners.add(r.domain);
      picked.add(r.name);
      if (owners.size === 2) break;
    }
  }
  return [...picked];
}

async function lookupBuild(client: ScoreClient, input: FindInput, now: Date) {
  const zh = input.lang === "zh";
  const rules = manifest.parse(await client.findFile("rules"));
  const ignored = new Set<string>();
  const all = needWords(input.need, rules, ignored),
    terms = new Set(all.slice(0, MAX_TERMS)),
    ignored_words = all.slice(MAX_TERMS);
  const found = new Map<string, Found>();
  await Promise.all(
    [...terms].map(async (term) => {
      const file = await client.findFile("w" + place(term), rules.build),
        list: Row[] | 0 = Object.hasOwn(file, term) ? file[term] : [];
      if (list === 0) {
        ignored_words.push(term);
        terms.delete(term);
        return;
      }
      if (!Array.isArray(list)) throw new Error("Invalid find_tool list");
      for (const [name, score, domain, full, bare, hit, own] of list) {
        const r = found.get(name);
        if (r) {
          each(hit).forEach((k, i) => {
            r.hit[i] |= k;
          });
          r.own |= own;
        } else
          found.set(name, {
            name,
            score,
            domains: each(domain),
            full: each(full),
            bare: each(bare),
            hit: [...each(hit)],
            own,
          });
      }
    }),
  );
  ignored_words.sort();
  const matches = (tokens: string[]) => tokens.some((t) => terms.has(t));
  const best: Candidate[] = [];
  const servers = await Promise.all(
    shortlist(found.values(), allowedKinds(input)).map(
      async (name) => [name, evidence.parse((await client.findFile("s" + place(name), rules.build))[name])] as const,
    ),
  );
  for (const [name, server] of servers) {
    if (!matches(server.terms)) throw new Error("Inconsistent find_tool list");
    let winner: Candidate | undefined;
    for (const [index, item] of server.ways.entries()) {
      const way: Way = item;
      const remote = way.kind === "remote";
      const checked = trialFor(name, way.trial ?? null);
      if (checked === "unconfirmed") throw new Error("Invalid find_tool trial");
      const data = server.unconfirmed ? "unconfirmed" : checked;
      // trialFor validates the ledger and keeps its order without changing the check_mcp schema.
      const runIds =
        data && data !== "unconfirmed"
          ? way.trial?.last_7d.map((r) =>
              "run_id" in r && (typeof r.run_id === "string" || typeof r.run_id === "number") ? r.run_id : undefined,
            )
          : undefined;
      const listed = remote && way.read_at && way.declared_keys === false;
      const operations = remote && way.read_at && way.operations?.length ? way.operations : [undefined];
      for (const operation of operations) {
        const sample =
          operation && way.endpoint && data !== "unconfirmed"
            ? sampleTest(data, way.endpoint, operation.name, now, zh, runIds)
            : null;
        const sign_in =
          remote && way.declared_keys === true
            ? "declared_keys"
            : !listed
              ? "unknown"
              : sample?.passed
                ? "used_without_sign_in"
                : "listed_without_sign_in";
        const connect = input.connect !== "any" && way.kind !== input.connect;
        const login = input.no_sign_in && !["listed_without_sign_in", "used_without_sign_in"].includes(sign_in);
        const write = input.read_only && operation?.marked !== "reads";
        if (connect || login || write) continue;
        const candidate: Candidate = {
          name,
          server,
          way,
          index,
          operation,
          sample,
          sign_in,
          unconfirmed: data === "unconfirmed",
          match_level: operation && matches(operation.terms) ? "A" : "B",
          evidence_level: sample?.passed ? "E3" : operation ? "E1" : "E0",
        };
        if (!winner || compare(candidate, winner) < 0) winner = candidate;
      }
    }
    if (winner) best.push(winner);
  }
  best.sort(compare);
  const different = chooseBackup(best);
  const selected = best
    .slice(0, input.limit)
    .map((c, i) => describe(c, client, ["primary", "backup", "alternative"][i], zh, i === 1 && different));
  const excluded = { connect: 0, no_sign_in: 0, read_only: 0 };
  if (!best.length)
    for (const { own, full, bare } of found.values()) {
      if (!(own & 1)) continue;
      const any = { connect: "any", no_sign_in: false, read_only: false } as const,
        kinds = [...full, ...bare].reduce((a, b) => a | b, 0);
      for (const key of ["connect", "no_sign_in", "read_only"] as const)
        if (kinds & ~allowedKinds({ ...any, [key]: input[key] })) excluded[key]++;
    }
  const results = selected.filter((c) => c.evidence_level !== "E0");
  const unverified_candidates = selected.filter((c) => c.evidence_level === "E0");
  const status = !terms.size
    ? "need_information"
    : results.length
      ? "found"
      : selected.length
        ? "insufficient_evidence"
        : Object.values(excluded).some(Boolean)
          ? "constraint_conflict"
          : "no_match";
  const sentences = {
    need_information: [
      "Describe the task in a few words. Set connect, no_sign_in and read_only separately.",
      "请补充要做的事。连接方式、免登录和只读要求请分别用 connect、no_sign_in 和 read_only 填写。",
    ],
    found: [
      results.length === 1
        ? "Found one option with a listed feature."
        : `Found ${results.length} options with listed features.`,
      `找到 ${results.length} 个列出了具体功能的选项。`,
    ],
    no_match: ["No server description matched these words.", "没有服务器介绍匹配这些词。"],
    constraint_conflict: ["No related option met all your requirements.", "相关选项都未能满足全部条件。"],
    insufficient_evidence: ["Only server descriptions matched. These options are unverified.", "只有自述，未验证。"],
  };
  let conclusion = sentences[status][zh ? 1 : 0];
  if (ignored.size)
    conclusion += zh
      ? " 这些词被当作登录相关的说法，没有用来匹配；需要免登录请用 no_sign_in。如果你要找的是日志工具，请换个说法，例如 'read logs'。"
      : " These phrases were treated as sign-in terms and excluded from matching. Use no_sign_in to find tools that don't require signing in. For log tools, try rephrasing your request, for example 'read logs'.";
  return {
    status,
    conclusion,
    results,
    unverified_candidates,
    ignored_words,
    ignored_sign_in_phrases: [...ignored],
    ...(status === "constraint_conflict" ? { excluded } : {}),
  };
}
