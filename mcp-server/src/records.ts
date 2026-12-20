// Shared record selection for the owner's HTML and the read-only JSON endpoint.
// Authentication belongs to stats.ts. This module never receives credentials.
import type { DB } from "./claim.js";
import { AGENTS, CLASSES } from "./visits.js";
import {
  addDays, AGENT_CHECKS, CHAN_TOOLS, channels, DAYS, decisions, eventCutoff,
  experience, fetchJson, FIND, FOUND, LOOKUPS, NUDGES, SUBMITS, utcDay,
  VIAS, WAYS, weekOf, WEEKS,
} from "./usage.js";

export const TOOL_NAMES: Record<string, [string, string]> = {
  check_mcp: ["Check a server", "查询服务器"],
  http_check: ["Check a server through a web request", "通过网页接口查询服务器"],
  get_mcp_transparency_score: ["Read a score card", "查看评分卡"],
  search_servers: ["Search for servers", "搜索服务器"],
  http_search: ["Search through a web request", "通过网页接口搜索服务器"],
  compare_servers: ["Compare servers", "比较服务器"],
  check_agent: ["Check an AI assistant", "查询智能体"],
  http_agent: ["Check an AI assistant through a web request", "通过网页接口查询智能体"],
  submit_agent: ["Submit an AI profile", "提交智能体资料"],
  http_submit: ["Submit a profile through a web request", "通过网页接口提交智能体资料"],
  get_agent_nudge: ["Collect a note", "领取转交说明"],
  http_nudge: ["Collect a note through a web request", "通过网页接口领取转交说明"],
  check_delegation_statement: ["Check whom an assistant represents", "核对智能体代表谁"],
  http_delegation: ["Check representation through a web request", "通过网页接口核对代表关系"],
  report_outcome: ["Report a result or decision", "回报结果或决定"],
  http_outcome: ["Report through a web request", "通过网页接口回报结果或决定"],
  submit_feedback: ["Send product feedback", "发送产品反馈"],
  http_feedback: ["Send feedback through a web request", "通过网页接口发送产品反馈"],
  claim_server: ["Claim a server", "认领服务器"],
  mcp_initialize: ["Start a connection", "建立连接"],
};

const CALLS = [
  "uses", "all", "connects", "looked", "found", "agent_checks",
  "submits", "nudges", "kind", "groups", "returns", "channel", "trend",
];
const FEEDBACK = [
  "reports", "recent", "eligible", "with_experience", "reproduced",
  "decisions", "abandoned_or_switched", "installed", "abandoned", "switched", "checking",
];
const OTHER = ["claimed", "early_held", "acknowledged", "downloads", "github_stars"];
const OUTCOMES = [
  "ok", "not_found", "ambiguous", "unscored", "error", "bad_input",
  "queued", "already_queued", "already_listed",
];

export type Detail = Record<string, string | number | null>;
export type RecordPage = {
  metric: string;
  kind: "calls" | "feedback" | "profiles" | "published";
  page: number;
  limit: number;
  more: boolean;
  records: Detail[];
  from?: string;
  until?: string;
  history?: string;
  note?: string;
  figures?: Record<string, number | null>;
  url?: string;
};

const validDay = (s: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(s) &&
  Number.isFinite(Date.parse(s + "T00:00:00Z")) &&
  utcDay(Date.parse(s + "T00:00:00Z")) === s;

const midnight = (s: string) => Date.parse(s + "T00:00:00Z") / 1000;
const iso = (s: number) => new Date(s * 1000).toISOString().replace(".000Z", "Z");

function integer(s: string | null, fallback: number, max: number): number | null {
  if (s === null) return fallback;
  if (!/^[1-9]\d{0,5}$/.test(s)) return null;
  const n = Number(s);
  return n <= max ? n : null;
}

function parse(p: URLSearchParams, today: string) {
  const metric = p.get("metric") ?? "uses";
  if (![...CALLS, ...FEEDBACK, ...OTHER].includes(metric)) return;
  const page = integer(p.get("page"), 1, 200000);
  const limit = integer(p.get("limit"), 100, 200);
  if (!page || !limit || !["en", "zh"].includes(p.get("lang") ?? "zh")) return;

  const allowed = new Set(["metric", "page", "limit", "lang"]);
  const channel = metric === "channel" || metric === "trend";
  if (channel) {
    allowed.add("week");
    if (metric === "channel") {
      allowed.add("via");
      allowed.add("m");
    }
  } else if (CALLS.includes(metric) || metric === "reports") {
    allowed.add("day");
  }
  if (["uses", "all", "connects"].includes(metric)) allowed.add("client");
  if (["uses", "all"].includes(metric)) {
    allowed.add("tool");
    allowed.add("outcome");
  }
  if (metric === "kind") allowed.add("kind");
  for (const k of p.keys()) {
    if (!allowed.has(k) || p.getAll(k).length !== 1) return;
  }

  const day = p.get("day"), week = p.get("week");
  if (day !== null && (!validDay(day) || day > today || day < addDays(today, -366))) return;
  if (["groups", "returns"].includes(metric) && !day) return;
  if (channel && (!week || !validDay(week) || weekOf(week) !== week ||
      week > weekOf(today) || week < addDays(weekOf(today), -7 * (WEEKS - 1)))) return;

  const via = p.get("via"), m = p.get("m");
  if ((via === null) !== (m === null)) return;
  if (via !== null && ![...VIAS, "none", "unknown"].includes(via)) return;
  if (m !== null && ![...WAYS, "none", "unknown"].includes(m)) return;
  if ((via === "none") !== (m === "none")) return;

  const kind = p.get("kind"), client = p.get("client");
  if (metric === "kind" && (!kind || !(CLASSES as readonly string[]).includes(kind))) return;
  if (client !== null && !(CLASSES as readonly string[]).includes(client)
      && !AGENTS.some(([name]) => client === `agent:${name}`)) return;
  const tool = p.get("tool"), outcome = p.get("outcome");
  if (tool !== null && !Object.hasOwn(TOOL_NAMES, tool)) return;
  if (outcome !== null && !OUTCOMES.includes(outcome)) return;
  return { metric, page, limit, day, week, via, m, kind, client, tool, outcome };
}

type Query = NonNullable<ReturnType<typeof parse>>;

async function select(db: DB, sql: string, values: unknown[], q: Query) {
  const offset = (q.page - 1) * q.limit;
  const { results } = await db.prepare(sql + " LIMIT ? OFFSET ?")
    .bind(...values, q.limit + 1, offset).all<Detail>();
  return { records: results.slice(0, q.limit), more: results.length > q.limit };
}

const GROUP_NOTE = [
  "These are calls in the selected period. The dashboard counts each group once. A group can make several calls, and some calls have no group information. Individual calls cannot be linked to a person or a returning group.",
  "这里按次列出所选时段的调用。看板按组去重，一组可以调用多次，也有些调用没有分组信息。无法从单次调用识别个人或判断哪一组回来了。",
];

async function calls(db: DB, q: Query, now: number, zh: boolean): Promise<RecordPage> {
  const today = utcDay(now), i = zh ? 1 : 0;
  const { metric, page, limit } = q;
  let start = q.day ?? addDays(today, -7);
  let end = q.day ? addDays(q.day, 1) : today;
  if (q.week) {
    start = metric === "trend" ? addDays(q.week, -7) : q.week;
    end = addDays(q.week, 7);
  }
  if (metric === "returns") end = addDays(start, 8);

  const cut = eventCutoff(now);
  const from = Math.max(midnight(start), cut);
  const until = Math.min(midnight(end), Math.floor(now / 1000) + 1);
  const result: RecordPage = {
    metric, kind: "calls", page, limit, more: false, records: [],
    from: iso(midnight(start)), until: iso(Math.min(midnight(end), Math.floor(now / 1000) + 1)),
  };

  const marker = await db.prepare("SELECT ts FROM usage_event_start WHERE k = 1").bind().first<{ ts: number }>();
  const notices: string[] = [];
  if (marker && midnight(start) < marker.ts) {
    notices.push(zh
      ? `按次记录从 ${iso(marker.ts)} 开始。这一天之前只存了合计数，开始当天可能只有部分明细。`
      : `Individual records started at ${iso(marker.ts)}. Earlier days have totals only. The first day may have partial records.`);
  }
  if (midnight(start) < cut) {
    notices.push(zh
      ? `调用明细保留 30 天。${iso(cut)} 之前的明细已超出保留期，合计数仍可查看。`
      : `Call records are kept for 30 days. Records before ${iso(cut)} are outside that period. Totals remain available.`);
  }
  if (notices.length) result.history = notices.join(" ");

  const filters = ["ts >= ?", "ts < ?"];
  const values: unknown[] = [from, until];
  const eq = (column: string, value: string) => {
    filters.push(`${column} = ?`);
    values.push(value);
  };
  const oneOf = (column: string, list: readonly string[]) => {
    filters.push(`${column} IN (${list.map(() => "?").join(",")})`);
    values.push(...list);
  };

  if (metric !== "all" && metric !== "kind") {
    filters.push("client NOT IN ('bot','self','browser')");
  }
  if (metric === "connects") eq("tool", "mcp_initialize");
  else if (metric !== "all") filters.push("tool <> 'mcp_initialize'");

  if (q.client) eq("client", q.client);
  if (q.tool) eq("tool", q.tool);
  if (q.outcome) eq("outcome", q.outcome);
  if (q.kind === "agent") filters.push("(client = 'agent' OR client LIKE 'agent:%')");
  else if (q.kind) eq("client", q.kind);

  if (metric === "looked" || metric === "found") {
    oneOf("tool", LOOKUPS);
    oneOf("outcome", metric === "found" ? FOUND : FIND);
    result.note = zh
      ? "查到结果的比例按有明确结果的查询计算。找到记录、尚未评分和找到多个候选都算查到。"
      : "The share uses lookups with a known result. Matches, unscored records and multiple candidates count as found.";
  }
  if (metric === "agent_checks") oneOf("tool", AGENT_CHECKS);
  if (metric === "submits") {
    oneOf("tool", SUBMITS);
    eq("outcome", "queued");
  }
  if (metric === "nudges") {
    oneOf("tool", NUDGES);
    eq("outcome", "ok");
  }
  if (metric === "groups" || metric === "returns") {
    filters.push("tool NOT IN ('get_agent_nudge','http_nudge')");
    result.note = GROUP_NOTE[i];
    const kept = await db.prepare("SELECT networks, back FROM usage_days WHERE day = ?")
      .bind(start).first<{ networks: number; back: number }>();
    const live = kept ? null : await db.prepare("SELECT count(*) AS n FROM usage_nets WHERE day = ?")
      .bind(start).first<{ n: number }>();
    result.figures = { groups: kept?.networks ?? live?.n ?? null, returned: kept?.back ?? null };
  }
  if (q.week) {
    filters.push("client LIKE 'agent:%'");
    oneOf("tool", CHAN_TOOLS);
    if (q.via === "none") filters.push("via IS NULL AND m IS NULL");
    else if (q.via && q.m) {
      eq("via", q.via);
      eq("m", q.m);
    }
    const c = await channels(db, today);
    const count = (week: string) => {
      const rows = c?.weeks.find(w => w.week === week)?.rows;
      if (!rows) return null;
      return rows.find(r => r.via === (q.via ?? "*") && r.m === (q.m ?? "*"))?.networks ?? 0;
    };
    result.figures = { groups: count(q.week) };
    if (metric === "trend") result.figures.previous = count(addDays(q.week, -7));
    result.note = GROUP_NOTE[i] + (zh
      ? " 渠道明细包含符合应用和工具条件的查询。分组暂停或缺少分组信息时，查询仍可能出现在这里。"
      : " Channel details include matching app checks even when grouping was paused or unavailable.");
  }

  if (from >= until) return result;
  const selected = await select(db,
    `SELECT ts, client, tool, outcome, subject, via, m
     FROM usage_events WHERE ${filters.join(" AND ")} ORDER BY ts DESC, rowid DESC`,
    values, q);
  return { ...result, ...selected };
}

const REPORT_FIELDS = "created, subject, outcome, stage, problem, decision, instead_of, used_with";

async function feedback(db: DB, q: Query, now: number, zh: boolean): Promise<RecordPage> {
  const { metric, page, limit } = q, today = utcDay(now);
  const recent = metric === "recent";
  const from = recent ? new Date(now - DAYS * 86400_000).toISOString()
    : q.day ?? addDays(today, metric === "reports" ? -7 : -DAYS);
  const until = recent ? new Date(now).toISOString() : q.day ? addDays(q.day, 1) : today;
  const range = `created >= ? AND created ${recent ? "<=" : "<"} ?`;
  const args: unknown[] = [from, until];

  const choices = ["decisions", "abandoned_or_switched", "installed", "abandoned", "switched", "checking"].includes(metric);
  const eligible = ["eligible", "with_experience", "reproduced"].includes(metric);
  let where = range;
  if (eligible || choices) where += " AND experience_source IS NOT NULL";
  if (choices) where += " AND decision IS NOT NULL";
  if (metric === "with_experience") where += " AND (instead_of IS NOT NULL OR used_with IS NOT NULL)";
  if (metric === "reproduced") {
    where += ` AND outcome = 'worked' AND instead_of IS NOT NULL
      AND (instead_of, subject) IN (
        SELECT instead_of, subject FROM outcomes
        WHERE created >= ? AND created < ? AND experience_source IS NOT NULL
          AND outcome = 'worked' AND instead_of IS NOT NULL
        GROUP BY instead_of, subject HAVING count(DISTINCT experience_source) >= 2
      )`;
    args.push(from, until);
  }

  let sql = `SELECT ${REPORT_FIELDS}, experience_source IS NOT NULL AS external, 0 AS part, rowid AS seq FROM outcomes WHERE ${where}`;
  if (recent || choices) {
    sql += ` UNION ALL SELECT created, subject, NULL, NULL, NULL, decision, instead_of, NULL,
      experience_source IS NOT NULL, 1 AS part, rowid AS seq FROM decisions WHERE ${range}`;
    if (choices) sql += " AND experience_source IS NOT NULL AND decision IS NOT NULL";
    args.push(from, until);
  }
  let outer = `SELECT ${REPORT_FIELDS}, external FROM (${sql})`;
  if (metric === "abandoned_or_switched") {
    outer += " WHERE decision IN ('abandoned','switched')";
  } else if (choices && metric !== "decisions") {
    outer += " WHERE decision = ?";
    args.push(metric);
  }
  outer += " ORDER BY created DESC, part DESC, seq DESC";

  const result: RecordPage = {
    metric, kind: "feedback", from, until, page, limit,
    ...await select(db, outer, args, q),
  };
  if (choices) {
    const totals = await decisions(db, today);
    if (totals) result.figures = { ...totals };
    result.note = zh
      ? "这里展示每份决定。同一组多次做出相同决定，在看板对应的组数中只算一次。"
      : "Each reported decision is shown. Repeated choices from one group count once in that group's total.";
  } else if (eligible) {
    const totals = await experience(db, today);
    if (totals) {
      result.figures = {
        sources: totals.sources, reports: totals.reports,
        with_experience: totals.with_experience, reproduced: totals.reproduced,
      };
    }
    result.note = zh
      ? "这里只列出符合统计条件的反馈。替换方案由至少两组使用者报告成功后算一条。"
      : "Only eligible reports are listed. A replacement counts once when at least two groups report success.";
  } else {
    result.note = zh
      ? "反馈份数只计算写了使用结果的回报。最近收到的反馈也包含单独提交的决定。"
      : "Feedback totals count usage results. Recent reports also include decisions sent without a usage result.";
  }
  return result;
}

const PUBLIC_URLS: Record<string, string> = {
  acknowledged: "https://synthfide.com/agents/api/acknowledged.json",
  downloads: "https://api.npmjs.org/downloads/point/last-week/synthfide-mcp",
  github_stars: "https://api.github.com/repos/synthfide/synthfide",
};

async function other(db: DB, q: Query, zh: boolean): Promise<RecordPage> {
  const { metric, page, limit } = q;
  if (metric === "claimed" || metric === "early_held") {
    const sql = metric === "claimed"
      ? "SELECT name AS subject, first_verified AS created FROM claims WHERE status = 'active' ORDER BY first_verified DESC, name"
      : "SELECT name AS subject, awarded_at AS created, early_no FROM places WHERE lost_at IS NULL ORDER BY early_no";
    return { metric, kind: "profiles", page, limit, ...await select(db, sql, [], q) };
  }

  const url = PUBLIC_URLS[metric];
  const data = await fetchJson(url) as Record<string, unknown>;
  if (metric === "acknowledged") {
    if (!Array.isArray(data.ids) || data.ids.some(id => typeof id !== "string")) throw new Error("Invalid public list");
    const offset = (page - 1) * limit;
    return {
      metric, kind: "profiles", page, limit, url, more: data.ids.length > offset + limit,
      records: data.ids.slice(offset, offset + limit).map(subject => ({ subject })),
    };
  }
  const total = metric === "downloads" ? data.downloads : data.stargazers_count;
  if (typeof total !== "number" || !Number.isSafeInteger(total) || total < 0) throw new Error("Invalid public total");
  return {
    metric, kind: "published", url, page, limit, more: false,
    records: page === 1 ? [{ total }] : [],
    note: zh
      ? "这个数字来自平台公布的合计数。本站没有保存每次下载或收藏的记录。"
      : "This figure comes from the platform's published total. Synthfide keeps no individual download or star records.",
  };
}

export async function readRecords(db: DB, params: URLSearchParams, now = Date.now()): Promise<RecordPage | null> {
  const q = parse(params, utcDay(now));
  if (!q) return null;
  const zh = params.get("lang") !== "en";
  if (CALLS.includes(q.metric)) return calls(db, q, now, zh);
  if (FEEDBACK.includes(q.metric)) return feedback(db, q, now, zh);
  return other(db, q, zh);
}
