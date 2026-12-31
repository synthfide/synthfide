// Shared selection for the owner's HTML and the read-only JSON endpoint.
// Cursors contain only ordering keys, aggregate figures and a fixed query window.
// Authentication remains in stats.ts and is checked on every request.
import { sign, unsign, type DB } from "./claim.js";
import { AGENTS, CLASSES } from "./visits.js";
import {
  addDays,
  AGENT_CHECKS,
  CHAN_TOOLS,
  channels,
  decisions,
  downloadDays,
  downloadUrl,
  eventCutoff,
  experience,
  feedbackCutoff,
  fetchJson,
  FIND,
  FOUND,
  LOOKUPS,
  SUBMITS,
  utcDay,
  VIAS,
  WAYS,
  weekOf,
  WEEKS,
} from "./usage.js";

export const TOOL_NAMES: Record<string, [string, string]> = {
  check_mcp: ["Check a server", "查询服务器"],
  http_check: ["Check a server through a web request", "通过网页查询服务器"],
  get_mcp_transparency_score: ["Read a score card", "查看评分卡"],
  find_tool: ["Find a tool for a task", "按需求找工具"],
  search_servers: ["Search for servers", "搜索服务器"],
  http_search: ["Search through a web request", "通过网页搜索服务器"],
  compare_servers: ["Compare servers", "比较服务器"],
  check_agent: ["Check an AI assistant", "查询智能体"],
  http_agent: ["Check an AI assistant through a web request", "通过网页查询智能体"],
  submit_agent: ["Submit an AI profile", "提交智能体资料"],
  http_submit: ["Submit a profile through a web request", "通过网页提交智能体资料"],
  get_agent_nudge: ["Collect a note", "领取转交说明"],
  http_nudge: ["Collect a note through a web request", "通过网页领取转交说明"],
  check_delegation_statement: ["Check whom an assistant represents", "核对智能体代表谁"],
  http_delegation: ["Check representation through a web request", "通过网页核对代表关系"],
  report_outcome: ["Report a result or decision", "回报结果或决定"],
  http_outcome: ["Report through a web request", "通过网页回报结果或决定"],
  submit_feedback: ["Send product feedback", "发送产品反馈"],
  http_feedback: ["Send feedback through a web request", "通过网页发送产品反馈"],
  claim_server: ["Claim a server", "认领服务器"],
  http_claim_start: ["Start a server claim", "开始认领服务器"],
  http_claim_verify: ["Verify a server claim", "核验服务器认领"],
  my_number: ["Open or find a public number", "开通或找回公开编号"],
  sign_receipt: ["Sign a receipt", "签收据"],
  confirm_number: ["Confirm who is talking", "确认对方是谁"],
  find_friend: ["Find a friend's agent", "查朋友的智能体"],
  friend_messages: ["Read friends' messages", "看朋友发来的话"],
  tell_friend: ["Pass words to a friend", "给朋友传话"],
  mcp_initialize: ["Start a connection", "建立连接"],
  mcp_request: ["Connect to the service", "连接服务"],
};

const CALLS = [
  "uses",
  "all",
  "connects",
  "looked",
  "found",
  "web_looked",
  "web_missed",
  "agent_checks",
  "submits",
  "kind",
  "groups",
  "returns",
  "channel",
  "trend",
  "limited",
];
const FEEDBACK = [
  "reports",
  "recent",
  "eligible",
  "with_experience",
  "reproduced",
  "decisions",
  "abandoned_or_switched",
  "installed",
  "abandoned",
  "switched",
  "checking",
];
const OTHER = ["claimed", "early_held", "acknowledged", "downloads", "github_stars"];
const OUTCOMES = [
  "ok",
  "not_found",
  "ambiguous",
  "unscored",
  "error",
  "bad_input",
  "queued",
  "already_queued",
  "already_listed",
  "not_verified",
  "busy",
  "ineligible",
  "refused",
];

export type Detail = Record<string, string | number | null>;
type Figures = Record<string, number | null>;

export type RecordPage = {
  metric: string;
  kind: "calls" | "feedback" | "profiles" | "published";
  page: number;
  limit: number;
  more: boolean;
  records: Detail[];
  next_cursor?: string;
  from?: string;
  until?: string;
  history?: string;
  note?: string;
  figures?: Figures;
  url?: string;
  unavailable?: boolean;
};

type Key = {
  value: string | number;
  part: number;
  seq: number;
};

type Cursor = {
  at: number;
  page: number;
  high: number[];
  after?: Key;
  figures?: Figures;
  exp: number;
};

type InternalRow = Detail & {
  _key: string | number;
  _part: number;
  _seq: number;
};

type Query = {
  metric: string;
  limit: number;
  day: string | null;
  week: string | null;
  via: string | null;
  m: string | null;
  kind: string | null;
  client: string | null;
  tool: string | null;
  outcome: string | null;
  zh: boolean;
  cursor: Cursor;
  now: number;
};

const validDay = (s: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(s) &&
  Number.isFinite(Date.parse(s + "T00:00:00Z")) &&
  utcDay(Date.parse(s + "T00:00:00Z")) === s;

const midnight = (s: string) => Date.parse(s + "T00:00:00Z") / 1000;
const iso = (s: number) => new Date(s * 1000).toISOString().replace(".000Z", "Z");
const CURSOR_SECONDS = 24 * 3600;

// Direct library callers without a configured secret can continue in this isolate.
// The deployed worker supplies its shared signing secret.
let localSecret: string | undefined;

function parse(p: URLSearchParams, cursor: Cursor, now: number): Query | null {
  const today = utcDay(cursor.at);
  const metric = p.get("metric") ?? "uses";
  if (![...CALLS, ...FEEDBACK, ...OTHER].includes(metric)) return null;
  const rawLimit = p.get("limit") ?? "100";
  if (!/^[1-9]\d{0,2}$/.test(rawLimit)) return null;
  const limit = Number(rawLimit);
  if (limit > 200 || !["en", "zh"].includes(p.get("lang") ?? "zh")) return null;

  const allowed = new Set(["metric", "limit", "lang", "cursor"]);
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
    if (!allowed.has(k) || p.getAll(k).length !== 1) return null;
  }

  const day = p.get("day"),
    week = p.get("week");
  if (day !== null && (!validDay(day) || day > today || day < addDays(today, -366))) return null;
  if (["groups", "returns"].includes(metric) && !day) return null;
  if (
    channel &&
    (!week ||
      !validDay(week) ||
      weekOf(week) !== week ||
      week > weekOf(today) ||
      week < addDays(weekOf(today), -7 * (WEEKS - 1)))
  )
    return null;

  const via = p.get("via"),
    m = p.get("m");
  if ((via === null) !== (m === null)) return null;
  if (via !== null && ![...VIAS, "none", "unknown"].includes(via)) return null;
  if (m !== null && ![...WAYS, "none", "unknown"].includes(m)) return null;
  if ((via === "none") !== (m === "none")) return null;

  const kind = p.get("kind"),
    client = p.get("client");
  if (metric === "kind" && (!kind || !(CLASSES as readonly string[]).includes(kind))) return null;
  if (
    client !== null &&
    !(CLASSES as readonly string[]).includes(client) &&
    !AGENTS.some(([name]) => client === `agent:${name}`)
  )
    return null;
  const tool = p.get("tool"),
    outcome = p.get("outcome");
  if (tool !== null && !Object.hasOwn(TOOL_NAMES, tool)) return null;
  if (outcome !== null && !OUTCOMES.includes(outcome)) return null;
  return {
    metric,
    limit,
    day,
    week,
    via,
    m,
    kind,
    client,
    tool,
    outcome,
    zh: p.get("lang") !== "en",
    cursor,
    now,
  };
}

function base(q: Query, kind: RecordPage["kind"]): RecordPage {
  return {
    metric: q.metric,
    kind,
    page: q.cursor.page,
    limit: q.limit,
    more: false,
    records: [],
  };
}

type Table = "usage_events" | "usage_denied" | "outcomes" | "decisions" | "claims" | "places";

async function highWater(db: DB, q: Query, tables: Table[]) {
  if (q.cursor.high.length) return;
  const sql = tables.map((table, i) => `coalesce((SELECT max(rowid) FROM ${table}), 0) AS h${i}`).join(", ");
  const row = await db.prepare(`SELECT ${sql}`).bind().first<Record<string, number>>();
  if (!row) throw new Error("Could not read record boundary");
  q.cursor.high = tables.map((_, i) => row[`h${i}`]);
}

function finish(result: RecordPage, q: Query, rows: InternalRow[]): RecordPage {
  result.more = rows.length > q.limit;
  const page = rows.slice(0, q.limit);
  if (result.more) {
    const last = page[page.length - 1];
    q.cursor.after = { value: last._key, part: last._part, seq: last._seq };
  }
  result.records = page.map(({ _key, _part, _seq, ...record }) => record);
  return result;
}

type Stream = {
  table: Table;
  index: string;
  time: "ts" | "created" | "first_verified";
  fields: string;
  filters: string[];
  values: unknown[];
  lower: string | number;
  upper: string | number;
  part: number;
  high: number;
};

// Seek separately within the boundary timestamp and before it. This lets SQLite
// use both the timestamp and the implicit rowid in the index, including large ties.
async function stream(db: DB, q: Query, s: Stream): Promise<InternalRow[]> {
  const after = q.cursor.after;
  const time = `t.${s.time}`;
  const head = `SELECT ${s.fields}, ${time} AS _key, ${s.part} AS _part, t.rowid AS _seq
    FROM ${s.table} AS t INDEXED BY ${s.index} WHERE `;
  const common = s.filters.length ? ` AND ${s.filters.join(" AND ")}` : "";
  const read = async (range: string, args: unknown[], max: number, limit: number) => {
    const { results } = await db
      .prepare(head + range + " AND t.rowid <= ?" + common + ` ORDER BY ${time} DESC, t.rowid DESC LIMIT ?`)
      .bind(...args, max, ...s.values, limit)
      .all<InternalRow>();
    return results;
  };
  const size = q.limit + 1;
  if (!after) {
    return read(`${time} >= ? AND ${time} < ?`, [s.lower, s.upper], s.high, size);
  }
  if (after.value < s.lower) return [];
  const rows: InternalRow[] = [];
  if (s.part <= after.part && after.value < s.upper) {
    const max = s.part === after.part ? Math.min(s.high, after.seq - 1) : s.high;
    if (max > 0) rows.push(...(await read(`${time} = ?`, [after.value], max, size)));
  }
  if (rows.length < size && after.value > s.lower) {
    const upper = after.value < s.upper ? after.value : s.upper;
    rows.push(...(await read(`${time} >= ? AND ${time} < ?`, [s.lower, upper], s.high, size - rows.length)));
  }
  return rows;
}

async function calls(db: DB, q: Query): Promise<RecordPage> {
  const { metric, zh, cursor } = q;
  const today = utcDay(cursor.at);
  let start = q.day ?? addDays(today, -7);
  let end = q.day ? addDays(q.day, 1) : today;
  if (q.week) {
    start = metric === "trend" ? addDays(q.week, -7) : q.week;
    end = addDays(q.week, 7);
  }
  if (metric === "returns") {
    start = addDays(q.day!, 1);
    end = addDays(q.day!, 8);
  }
  const cut = eventCutoff(q.now);
  const from = Math.max(midnight(start), cut);
  const until = Math.min(midnight(end), Math.floor(cursor.at / 1000) + 1);
  const result = base(q, "calls");
  result.from = iso(Math.min(from, until));
  result.until = iso(until);
  const grouped = ["groups", "returns", "channel", "trend"].includes(metric);
  const notices: string[] = [];
  if (metric !== "limited") {
    const marker = await db.prepare("SELECT ts FROM usage_event_start WHERE k = 1").bind().first<{ ts: number }>();
    if (marker && midnight(start) < marker.ts) {
      notices.push(
        zh
          ? `按次记录从 ${iso(marker.ts)} 开始。这一天之前只存了合计数，开始当天可能只有部分明细。`
          : `Individual records started at ${iso(marker.ts)}. Earlier days have totals only. The first day may have partial records.`,
      );
    }
  }
  if (grouped) {
    const marker = await db.prepare("SELECT ts FROM usage_mark_start WHERE k = 1").bind().first<{ ts: number }>();
    if (marker && midnight(start) < marker.ts) {
      notices.push(
        zh
          ? `从 ${iso(marker.ts)} 开始记录哪些调用计入组数。更早的明细可能不完整。`
          : `Records showing which calls counted began at ${iso(marker.ts)}. Earlier details may be incomplete.`,
      );
    }
  }
  if (midnight(start) < cut) {
    notices.push(
      zh
        ? `调用明细保留 30 天。${iso(cut)} 之前的明细已超出保留期，合计数仍可查看。`
        : `Call records are kept for 30 days. Records before ${iso(cut)} are outside that period. Totals remain available.`,
    );
  }
  if (notices.length) result.history = notices.join(" ");
  if (from >= until) return result;

  if (metric === "limited") {
    await highWater(db, q, ["usage_denied"]);
    result.note = zh
      ? "这里只列出因请求过多而被拒绝的记录，每天最多记录 100 次，不计入使用次数、组数或回访。"
      : "These requests were refused because too many arrived at once. Up to 100 are recorded per day. They do not count as use, groups or returns.";
    return finish(
      result,
      q,
      await stream(db, q, {
        table: "usage_denied",
        index: "usage_denied_time",
        time: "ts",
        fields: "t.ts, t.tool, 'limited' AS outcome, NULL AS client, NULL AS subject, NULL AS via, NULL AS m",
        filters: [],
        values: [],
        lower: from,
        upper: until,
        part: 0,
        high: cursor.high[0],
      }),
    );
  }

  await highWater(db, q, ["usage_events"]);
  const filters: string[] = [];
  const values: unknown[] = [];
  const eq = (column: string, value: string) => {
    filters.push(`t.${column} = ?`);
    values.push(value);
  };
  const oneOf = (column: string, list: readonly string[]) => {
    filters.push(`t.${column} IN (${list.map(() => "?").join(",")})`);
    values.push(...list);
  };

  const web = metric === "web_looked" || metric === "web_missed";
  if (web) {
    // the same calls as the board's website figures
    eq("client", "browser");
    eq("tool", "http_check");
    oneOf("outcome", metric === "web_missed" ? ["not_found"] : FIND);
  } else if (metric !== "all" && metric !== "kind") {
    filters.push("t.client NOT IN ('bot','self','browser')");
  }
  if (metric === "connects") eq("tool", "mcp_initialize");
  else if (metric !== "all") filters.push("t.tool <> 'mcp_initialize'");

  if (q.client) eq("client", q.client);
  if (q.tool) eq("tool", q.tool);
  if (q.outcome) eq("outcome", q.outcome);
  if (q.kind === "agent") filters.push("(t.client = 'agent' OR t.client LIKE 'agent:%')");
  else if (q.kind) eq("client", q.kind);

  if (metric === "looked" || metric === "found") {
    oneOf("tool", LOOKUPS);
    oneOf("outcome", metric === "found" ? FOUND : FIND);
    result.note = zh
      ? "查到结果的比例按有明确结果的查询计算。找到记录、尚未评分和找到多个候选都算查到。"
      : "Matches, unscored records and multiple candidates count as found.";
  }
  if (metric === "agent_checks") oneOf("tool", AGENT_CHECKS);
  if (metric === "submits") {
    oneOf("tool", SUBMITS);
    eq("outcome", "queued");
  }
  if (metric === "groups" || metric === "returns") {
    if (cursor.page === 1) {
      const kept = await db
        .prepare("SELECT networks, back FROM usage_days WHERE day = ?")
        .bind(q.day)
        .first<{ networks: number; back: number }>();
      const live = kept
        ? null
        : await db.prepare("SELECT count(*) AS n FROM usage_nets WHERE day = ?").bind(q.day).first<{ n: number }>();
      cursor.figures = { groups: kept?.networks ?? live?.n ?? null, returned: kept?.back ?? null };
    }
    result.figures = cursor.figures;
    if (metric === "groups") {
      filters.push("EXISTS (SELECT 1 FROM usage_marks a WHERE a.event = t.rowid AND a.daily = 1)");
      result.note = zh
        ? "每组只列出当天第一次计入的调用。"
        : "Each group appears once, with its first counted call that day.";
    } else {
      result.note = zh
        ? `只列出 ${q.day} 使用过、随后七天内又来使用的组。每组只列出第一次回来的调用。`
        : `Only groups that used the service on ${q.day} and returned within seven days appear here. Each appears once, with its first return.`;
      if (!cursor.figures?.returned) return result;
      filters.push("EXISTS (SELECT 1 FROM usage_marks a WHERE a.event = t.rowid AND a.back_day = ?)");
      values.push(q.day);
    }
  }
  if (q.week) {
    filters.push("t.client LIKE 'agent:%'");
    oneOf("tool", CHAN_TOOLS);
    if (q.via === "none") filters.push("t.via IS NULL AND t.m IS NULL");
    else if (q.via && q.m) {
      eq("via", q.via);
      eq("m", q.m);
    }
    const flag = q.via ? "channel" : "weekly";
    filters.push(`EXISTS (SELECT 1 FROM usage_marks a WHERE a.event = t.rowid AND a.${flag} = 1)`);
    if (cursor.page === 1) {
      const c = await channels(db, today);
      const count = (week: string) => {
        const rows = c?.weeks.find((w) => w.week === week)?.rows;
        if (!rows) return null;
        return rows.find((r) => r.via === (q.via ?? "*") && r.m === (q.m ?? "*"))?.networks ?? 0;
      };
      cursor.figures = { groups: count(q.week) };
      if (metric === "trend") cursor.figures.previous = count(addDays(q.week, -7));
    }
    result.figures = cursor.figures;
    result.note = zh
      ? "每组每周只列出一次。选择渠道时，只列出该组在这个渠道第一次计入的查询。"
      : "Each group appears once per week. When a source is selected, its first counted check for each group is shown.";
    if (metric === "channel" && cursor.figures?.groups == null) return result;
    if (metric === "trend") {
      if (cursor.figures?.groups == null) {
        filters.push("t.ts < ?");
        values.push(midnight(q.week));
      }
      if (cursor.figures?.previous == null) {
        filters.push("t.ts >= ?");
        values.push(midnight(q.week));
      }
    }
  }

  return finish(
    result,
    q,
    await stream(db, q, {
      table: "usage_events",
      index: "usage_events_time",
      time: "ts",
      fields: "t.ts, t.client, t.tool, t.outcome, t.subject, t.via, t.m",
      filters,
      values,
      lower: from,
      upper: until,
      part: 0,
      high: cursor.high[0],
    }),
  );
}

const OUTCOME_FIELDS = `t.created, t.subject, t.outcome, t.stage, t.problem,
  t.decision, t.instead_of, t.used_with, t.experience_source IS NOT NULL AS external`;
const DECISION_FIELDS = `t.created, t.subject, NULL AS outcome, NULL AS stage,
  NULL AS problem, t.decision, t.instead_of, NULL AS used_with,
  t.experience_source IS NOT NULL AS external`;

async function feedback(db: DB, q: Query): Promise<RecordPage> {
  const { metric, cursor, zh } = q;
  const today = utcDay(cursor.at),
    recent = metric === "recent";
  const requested = recent
    ? feedbackCutoff(cursor.at)
    : (q.day ?? addDays(today, metric === "reports" ? -7 : -30)) + "T00:00:00.000Z";
  const cutoff = feedbackCutoff(q.now);
  const from = requested > cutoff ? requested : cutoff;
  const until = recent ? new Date(cursor.at + 1).toISOString() : (q.day ? addDays(q.day, 1) : today) + "T00:00:00.000Z";
  const result = base(q, "feedback");
  result.from = from < until ? from : until;
  result.until = until;
  if (requested < cutoff) {
    result.history = zh
      ? "反馈明细只保留最近 30 天，已经到期的记录不会显示。"
      : "Feedback details are available for 30 days. Expired records are not shown.";
  }
  if (from >= until) return result;

  const choices = ["decisions", "abandoned_or_switched", "installed", "abandoned", "switched", "checking"].includes(
    metric,
  );
  const eligible = ["eligible", "with_experience", "reproduced"].includes(metric);
  const both = recent || choices;
  await highWater(db, q, both ? ["outcomes", "decisions"] : ["outcomes"]);

  const filters: string[] = [],
    values: unknown[] = [];
  if (eligible || choices) filters.push("t.experience_source IS NOT NULL");
  if (choices) filters.push("t.decision IS NOT NULL");
  if (metric === "abandoned_or_switched") {
    filters.push("t.decision IN ('abandoned','switched')");
  } else if (choices && metric !== "decisions") {
    filters.push("t.decision = ?");
    values.push(metric);
  }
  if (metric === "with_experience") {
    filters.push("(t.instead_of IS NOT NULL OR t.used_with IS NOT NULL)");
  }
  if (metric === "reproduced") {
    // Probe the indexed replacement pair for a different eligible source.
    // No full-window GROUP BY is repeated as the reader advances.
    const other = (op: "<" | ">") => `EXISTS (
      SELECT 1 FROM outcomes AS x INDEXED BY outcomes_replacements
      WHERE x.outcome = 'worked' AND x.instead_of IS NOT NULL
        AND x.experience_source IS NOT NULL
        AND x.instead_of = t.instead_of AND x.subject = t.subject
        AND x.experience_source ${op} t.experience_source
        AND x.created >= ? AND x.created < ? AND x.rowid <= ?
    )`;
    filters.push("t.outcome = 'worked'", "t.instead_of IS NOT NULL", `(${other("<")} OR ${other(">")})`);
    values.push(from, until, cursor.high[0], from, until, cursor.high[0]);
  }

  const streams = [
    stream(db, q, {
      table: "outcomes",
      index: "outcomes_created",
      time: "created",
      fields: OUTCOME_FIELDS,
      filters,
      values,
      lower: from,
      upper: until,
      part: 0,
      high: cursor.high[0],
    }),
  ];
  if (both)
    streams.push(
      stream(db, q, {
        table: "decisions",
        index: "decisions_created",
        time: "created",
        fields: DECISION_FIELDS,
        filters,
        values,
        lower: from,
        upper: until,
        part: 1,
        high: cursor.high[1],
      }),
    );
  const rows = (await Promise.all(streams))
    .flat()
    .sort((a, b) => (a._key === b._key ? b._part - a._part || b._seq - a._seq : a._key > b._key ? -1 : 1));

  if (choices) {
    if (cursor.page === 1) {
      const totals = await decisions(db, today, from, cursor.high[0], cursor.high[1]);
      if (totals) cursor.figures = { ...totals };
    }
    result.note = zh
      ? "这里展示每份决定。同一组多次做出相同决定，在对应组数中只算一次。"
      : "Each decision is shown. Repeated choices from one group count once in the group total.";
  } else if (eligible) {
    if (cursor.page === 1) {
      const totals = await experience(db, today, from, cursor.high[0]);
      if (totals) {
        cursor.figures = {
          sources: totals.sources,
          reports: totals.reports,
          with_experience: totals.with_experience,
          reproduced: totals.reproduced,
        };
      }
    }
    result.note = zh
      ? "这里只列出符合统计条件的反馈。替换方案由至少两组使用者报告成功后算一条。"
      : "Only eligible reports are shown. A replacement counts once when at least two groups report success.";
  } else {
    result.note = zh
      ? "反馈份数只计算写了使用结果的回报。最近收到的反馈也包含单独提交的决定。"
      : "Feedback totals count usage results. Recent reports also include decisions sent without a usage result.";
  }
  result.figures = cursor.figures;
  return finish(result, q, rows);
}

const ACK_URL = "https://synthfide.com/agents/api/acknowledged.json";
const STARS_URL = "https://api.github.com/repos/synthfide/synthfide/stargazers";

async function profiles(db: DB, q: Query): Promise<RecordPage> {
  const result = base(q, "profiles");
  if (q.metric === "claimed") {
    await highWater(db, q, ["claims"]);
    return finish(
      result,
      q,
      await stream(db, q, {
        table: "claims",
        index: "claims_verified",
        time: "first_verified",
        fields: "t.name AS subject, t.first_verified AS created",
        filters: ["t.status = 'active'"],
        values: [],
        lower: "",
        upper: new Date(q.cursor.at + 1000).toISOString().replace(/\.\d{3}Z$/, "Z"),
        part: 0,
        high: q.cursor.high[0],
      }),
    );
  }
  await highWater(db, q, ["places"]);
  const after = q.cursor.after?.seq ?? 0;
  const { results } = await db
    .prepare(
      `SELECT name AS subject, awarded_at AS created,
      early_no, early_no AS _key, 0 AS _part, early_no AS _seq
    FROM places WHERE lost_at IS NULL AND early_no > ? AND early_no <= ?
    ORDER BY early_no LIMIT ?`,
    )
    .bind(after, q.cursor.high[0], q.limit + 1)
    .all<InternalRow>();
  return finish(result, q, results);
}

// The list as the first page of a reading found it, in order. Later pages use it again instead of reading and sorting it anew.
let ackList: { at: number; ids: string[] } | undefined;
async function acknowledgedIds(at: number, first: boolean): Promise<string[]> {
  // Any list read since will do: ids are only ever added, and a page starts after the last id shown.
  if (!first && ackList && ackList.at >= at) return ackList.ids;
  const data = (await fetchJson(ACK_URL)) as { ids?: unknown };
  if (!Array.isArray(data?.ids) || data.ids.some((id) => typeof id !== "string"))
    throw new Error("Invalid public list");
  if (ackList && ackList.at > at) return ackList.ids; // read meanwhile for someone else
  ackList = { at, ids: [...new Set(data.ids as string[])].sort() };
  return ackList.ids;
}
/** The place of the first value after this one in a sorted list. */
function after(list: string[], value: string) {
  let lo = 0,
    hi = list.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (list[mid] > value) hi = mid;
    else lo = mid + 1;
  }
  return lo;
}

async function publicRecords(q: Query, githubToken?: string): Promise<RecordPage> {
  const { metric, cursor, zh } = q;
  const result = base(q, metric === "acknowledged" ? "profiles" : "published");
  const today = utcDay(cursor.at);
  try {
    if (metric === "acknowledged") {
      result.url = ACK_URL;
      const ids = await acknowledgedIds(cursor.at, cursor.page === 1);
      const from = cursor.after ? after(ids, String(cursor.after.value)) : 0;
      const rows = ids
        .slice(from, from + q.limit + 1)
        .map((subject) => ({ subject, _key: subject, _part: 0, _seq: 0 }));
      return finish(result, q, rows);
    }
    if (metric === "downloads") {
      result.url = downloadUrl(today);
      const days = await downloadDays(today);
      const after = cursor.after?.value;
      result.figures = { downloads: days.reduce((n, x) => n + x.downloads, 0) };
      result.note = zh
        ? "平台按天公布下载次数，同一个人重复下载也会计入。"
        : "The package service publishes daily download counts. Repeat downloads also count.";
      const rows = days
        .filter((r) => after === undefined || r.day > String(after))
        .map((r) => ({ ...r, _key: r.day, _part: 0, _seq: 0 }));
      return finish(result, q, rows);
    }

    // GitHub supplies its own pagination. Never return the account object or its identifiers.
    const size = Math.min(q.limit, 100);
    const page = cursor.after?.seq ?? 1;
    const url = `${STARS_URL}?per_page=${size}&page=${page}`;
    result.url = url;
    const headers: Record<string, string> = {
      accept: "application/vnd.github.star+json",
      "user-agent": "synthfide-usage-page",
    };
    if (githubToken) headers.authorization = `Bearer ${githubToken}`;
    const response = await fetch(url, {
      headers,
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) throw new Error("Star history unavailable");
    const data = await response.json();
    if (!Array.isArray(data) || data.length > size) throw new Error("Invalid star history");
    result.limit = size;
    result.records = data.map((item) => {
      if (
        !item ||
        typeof item.starred_at !== "string" ||
        !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(item.starred_at) ||
        !Number.isFinite(Date.parse(item.starred_at))
      )
        throw new Error("Invalid star time");
      return { starred_at: item.starred_at };
    });
    result.more = /rel="next"/.test(response.headers.get("link") ?? "");
    if (result.more) cursor.after = { value: page + 1, part: 0, seq: page + 1 };
    result.note = zh
      ? "每条记录显示一次收藏的时间。名单由平台实时提供，取消收藏后记录可能消失。"
      : "Each entry shows when the project was starred. The list is live, so removed stars can disappear.";
    return result;
  } catch {
    result.records = [];
    result.more = false;
    result.unavailable = true;
    result.note = zh
      ? "暂时无法读取平台明细，请稍后再试。这里没有把读取失败当作零条记录。"
      : "The published records are temporarily unavailable. Please try again later. This does not mean the count is zero.";
    return result;
  }
}

export async function readRecords(
  db: DB,
  params: URLSearchParams,
  now = Date.now(),
  secret?: string,
  githubToken?: string,
): Promise<RecordPage | null> {
  const key = secret || (localSecret ??= crypto.randomUUID());
  const normalized = new URLSearchParams(params);
  normalized.delete("cursor");
  normalized.sort();
  const purpose = `usage-records-v1|${normalized.toString()}`;
  const token = params.get("cursor");
  let cursor: Cursor;
  if (token !== null) {
    if (!/^[A-Za-z0-9_-]+\.[a-f0-9]{32}$/.test(token)) return null;
    const decoded = await unsign(key, purpose, token, now);
    if (!decoded) return null;
    cursor = decoded as unknown as Cursor;
    if (
      !Number.isSafeInteger(cursor.at) ||
      cursor.at > now ||
      !Number.isSafeInteger(cursor.page) ||
      cursor.page < 2 ||
      !cursor.after ||
      !Array.isArray(cursor.high)
    )
      return null;
  } else {
    cursor = {
      at: now,
      page: 1,
      high: [],
      exp: Math.floor(now / 1000) + CURSOR_SECONDS,
    };
  }
  const q = parse(params, cursor, now);
  if (!q) return null;
  let result: RecordPage;
  if (CALLS.includes(q.metric)) result = await calls(db, q);
  else if (FEEDBACK.includes(q.metric)) result = await feedback(db, q);
  else if (q.metric === "claimed" || q.metric === "early_held") result = await profiles(db, q);
  else result = await publicRecords(q, githubToken);

  if (result.more && cursor.after) {
    result.next_cursor = await sign(key, purpose, { ...cursor, page: cursor.page + 1 });
  }
  return result;
}
