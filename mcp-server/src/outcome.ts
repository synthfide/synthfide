// Usage reports: after an agent uses an MCP server or another agent, it reports how it went with the ticket its check
// returned. Kept apart from the score: a report never changes a score, tier or check_agent status.
// 使用回报：智能体用完一个 MCP 服务器或智能体后，用查询时拿到的凭据回报结果。与评分完全隔离，永远不改变分数。
//
// What a ticket proves: Synthfide was asked about this subject, at least TICKET_WAIT seconds and at most TICKET_TTL
// before the report. It does not prove the subject was used (evidence level L1). One ticket counts once (ticket_id is
// unique in D1). Sources are networks (IPv4 /24, IPv6 /48), hashed per subject; raw addresses are never stored.

import type { ScoreClient } from "./data.js";
import { counted, type Client } from "./visits.js";

export const OUTCOMES = ["worked", "partly", "failed"] as const;
export const DECISIONS = ["installed", "abandoned", "switched", "checking"] as const;
/** Reports are sent only once the user has agreed: every place that mentions reporting says so. */
export const CONSENT: Note = {
  en: "Use only a valid ticket from this check. Never obtain a replacement or substitute another report. Report only if the user has agreed to send reports separately (the server or agent checked, the result, the stage and kind of problem from a fixed list, the decision, any servers named as replaced or used with it, the network provider's number and two identifiers made from part of the network address (one for the server or agent checked, one shared by all reports from that network, so a network counts once and its reports can be seen together); no text), and then send user_agreed: true. If you have not asked yet, ask once.",
  zh: "仅用本次查询的有效票据，没有票据不补领、不替代。只有用户另行同意回报（查的服务器或智能体、使用结果、从固定选项里选的出错环节和问题类型、决定、选填的被替代或一起使用的服务器、网络运营商编号，以及用网络地址的一部分生成的两个标识（一个只对应所查的服务器或智能体，一个由这个网络的所有回报共用，让一个网络只算一次，也能看出这些回报来自同一个网络）；不含文字）后才回报，并带上 user_agreed: true；还没问过就先问一次。",
};
export const DECISION_HINT =
  "Report only if the user has agreed separately and this check provided a valid ticket. Without one, skip reporting. Never request a replacement or substitute another report. With both, you can report your decision after checking, whether or not you install. / 只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。满足条件后，查完无论装不装，都可以回报你的决定。";
export const DECISION_FIELD =
  "Optional decision after the check. / 查后决定，选填。installed (installed or used / 已装或已用), abandoned (stopped / 放弃), switched (chose another / 换用别的), checking (still checking / 再查查).";
export const STAGES = ["install", "connect", "auth", "call", "result"] as const;
export const PROBLEMS = [
  "install_error",
  "auth_error",
  "timeout",
  "error_response",
  "wrong_result",
  "missing_feature",
  "unexpected_action",
  "unavailable",
  "other",
] as const;
// Use the JSON Schema keywords supported by both OpenAPI 3.1 and the MCP tool listing.
export const REPORT_RULES = {
  anyOf: [{ required: ["decision"] }, { required: ["outcome"] }],
  allOf: [
    { if: { required: ["used_with"] }, then: { required: ["outcome"] } },
    {
      if: { anyOf: [{ required: ["stage"] }, { required: ["problem"] }] },
      then: { required: ["outcome"], properties: { outcome: { enum: ["partly", "failed"] } } },
    },
  ],
};
export type Outcome = (typeof OUTCOMES)[number];
export const TICKET_TTL = 86_400,
  TICKET_WAIT = 30,
  DAILY_CAP = 15_000;
export const EVIDENCE = "L1"; // a lookup ticket; L2 (signed by a verified identity) and L3 (execution receipt) come later

const enc = new TextEncoder();
const b64u = (b: Uint8Array) =>
  btoa(String.fromCharCode(...b))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
const unb64u = (s: string): Uint8Array<ArrayBuffer> =>
  Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");

async function hmacKey(secret: string, label: string): Promise<CryptoKey> {
  const base = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
  ]);
  const derived = await crypto.subtle.sign("HMAC", base, enc.encode(label)); // one key per use: tickets and sources never share a key
  return crypto.subtle.importKey("raw", derived, { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]);
}
const kidOf = async (secret: string) =>
  hex(await crypto.subtle.digest("SHA-256", enc.encode("kid|" + secret))).slice(0, 8);

/** A subject is "server:<Registry name>" or "agent:<profile id>". */
export const SUBJECT =
  /^(?!.*\/\.\.?(?:\/|$))(?!.*\/\/)(?!.*\/$)(?:server:[A-Za-z0-9][A-Za-z0-9.-]{0,120}\/[A-Za-z0-9._\/-]{1,200}|agent:[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:\/[A-Za-z0-9._~-]+)*)$/; // agent ids as agents/site_check.py ID_RE

/** current/previous sign tickets and can rotate; source keys the 30-day network hash and stays put across ticket
 * rotations, so one network stays one source (rotating it starts new sources: do it only between windows). */
export interface Keys {
  current: string;
  previous?: string;
  source: string;
}

/** Signs a ticket for one subject. Stateless: nothing is stored until the ticket is used. */
export async function issue(keys: Keys, subject: string, now = Date.now()): Promise<string> {
  if (!SUBJECT.test(subject) || subject.length > 400) throw new Error("not a subject");
  const n = new Uint8Array(16);
  crypto.getRandomValues(n);
  const body = b64u(
    enc.encode(JSON.stringify({ s: subject, i: Math.floor(now), e: Math.floor(now) + TICKET_TTL * 1000, n: b64u(n) })),
  ); // milliseconds
  const head = `t1.${await kidOf(keys.current)}.${body}`;
  return `${head}.${b64u(new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(keys.current, "ticket"), enc.encode(head))))}`;
}

export type Ticket = { subject: string; id: string; issued: number };
/** The ticket's subject and id, or why it is not accepted. */
export async function verify(
  keys: Keys,
  ticket: unknown,
  now = Date.now(),
): Promise<{ ok: true; t: Ticket } | { ok: false; error: string }> {
  const bad = { ok: false as const, error: TICKET_ERROR };
  if (typeof ticket !== "string" || ticket.length > 1200) return bad;
  const p = ticket.split(".");
  if (
    p.length !== 4 ||
    p[0] !== "t1" ||
    !/^[0-9a-f]{8}$/.test(p[1]) ||
    !/^[A-Za-z0-9_-]+$/.test(p[2]) ||
    !/^[A-Za-z0-9_-]{43}$/.test(p[3])
  )
    return bad;
  let secret: string | undefined;
  for (const s of [keys.current, keys.previous]) if (s && (await kidOf(s)) === p[1]) secret = s;
  if (!secret) return bad;
  let sig: Uint8Array<ArrayBuffer>;
  try {
    sig = unb64u(p[3]);
  } catch {
    return bad;
  }
  if (!(await crypto.subtle.verify("HMAC", await hmacKey(secret, "ticket"), sig, enc.encode(p.slice(0, 3).join(".")))))
    return bad;
  let b: { s?: unknown; i?: unknown; e?: unknown; n?: unknown };
  try {
    b = JSON.parse(new TextDecoder().decode(unb64u(p[2])));
  } catch {
    return bad;
  }
  if (
    typeof b.s !== "string" ||
    !SUBJECT.test(b.s) ||
    !Number.isInteger(b.i) ||
    !Number.isInteger(b.e) ||
    typeof b.n !== "string" ||
    !/^[A-Za-z0-9_-]{22}$/.test(b.n)
  )
    return bad;
  const t = now;
  if (t < (b.i as number) + TICKET_WAIT * 1000)
    return {
      ok: false,
      error: `It is too early to report. Wait at least ${TICKET_WAIT} seconds after the check. / 请在查询满 ${TICKET_WAIT} 秒后回报。`,
    };
  if (t > (b.e as number))
    return {
      ok: false,
      error:
        "Ticket expired. Skip this report. Never request a replacement. / 票据已过期，本次不回报，不补领、不替代。",
    };
  return { ok: true, t: { subject: b.s, id: b.n, issued: b.i as number } };
}

/** The 8 hextets of an IPv6 address (also with an IPv4 tail), or null when it is not one. */
function hextets(ip: string): number[] | null {
  let s = ip.toLowerCase().replace(/%.*$/, ""); // zone id
  const v4 = /^(.*:)(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(s);
  if (v4) {
    const b = v4.slice(2).map(Number);
    if (b.some((x) => x > 255)) return null;
    s = `${v4[1]}${((b[0] << 8) | b[1]).toString(16)}:${((b[2] << 8) | b[3]).toString(16)}`;
  }
  const halves = s.split("::");
  if (halves.length > 2) return null;
  const part = (x: string) => (x ? x.split(":") : []);
  const h = part(halves[0]),
    t = halves.length === 2 ? part(halves[1]) : [];
  if ([...h, ...t].some((x) => !/^[0-9a-f]{1,4}$/.test(x))) return null;
  const fill = 8 - h.length - t.length;
  if (halves.length === 2 ? fill < 1 : fill !== 0) return null;
  return [...h, ...Array(halves.length === 2 ? fill : 0).fill("0"), ...t].map((x) => parseInt(x, 16));
}

/** The network a request came from: IPv4 /24 or IPv6 /48 (an IPv4-mapped address is IPv4). Never stored as is;
 * only its keyed hash is. Anything unreadable is "unknown", one network. */
export function network(ip: string | null | undefined): string {
  if (!ip) return "unknown";
  const v4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(ip.trim());
  if (v4) return v4.slice(1).every((x) => Number(x) <= 255) ? `${+v4[1]}.${+v4[2]}.${+v4[3]}.0/24` : "unknown";
  const h = hextets(ip.trim());
  if (!h) return "unknown";
  if (h.slice(0, 5).every((x) => x === 0) && h[5] === 0xffff) return `${h[6] >> 8}.${h[6] & 255}.${h[7] >> 8}.0/24`;
  return (
    h
      .slice(0, 3)
      .map((x) => x.toString(16))
      .join(":") + "::/48"
  );
}

/** One source per network and subject: a keyed hash (128 bits), so the same network is one source for this subject
 * only, and the hash says nothing about the address without the key. */
export async function sourceOf(keys: Keys, subject: string, net: string): Promise<string> {
  return hex(
    await crypto.subtle.sign("HMAC", await hmacKey(keys.source, "source"), enc.encode(`${subject}|${net}`)),
  ).slice(0, 32);
}

export interface Row {
  ticket_id: string;
  subject: string;
  source: string;
  asn: number | null;
  outcome: Outcome | null;
  decision: (typeof DECISIONS)[number] | null;
  stage: string | null;
  problem: string | null;
  evidence: string;
  created: string;
  experience_source: string | null;
  instead_of: string | null;
  used_with: string[] | null;
}
export interface OutcomeStore {
  add(row: Row, cap: number): Promise<"ok" | "used" | "full">;
}

/** The few D1 calls a report needs. */
export interface D1 {
  prepare(sql: string): {
    bind(...v: unknown[]): {
      first<T = Record<string, unknown>>(): Promise<T | null>;
      run(): Promise<{ meta: { changes: number } }>;
    };
  };
}
export function d1Store(db: D1): OutcomeStore {
  return {
    async add(row, cap) {
      // One statement: the row goes in only while the day is under its cap and the ticket is new. The day's count
      // is raised by a trigger on that insert alone (schema.sql), so a refused or replayed report writes nothing.
      const day = row.created.slice(0, 10);
      const r =
        row.outcome === null
          ? await db
              .prepare(
                `INSERT INTO decisions (ticket_id, subject, created, experience_source, decision, instead_of)
          SELECT ?1, ?2, ?3, ?4, ?5, ?6 WHERE coalesce((SELECT n FROM budget WHERE day = ?7), 0) < ?8
          AND NOT EXISTS (SELECT 1 FROM outcomes WHERE ticket_id = ?1) ON CONFLICT(ticket_id) DO NOTHING`,
              )
              .bind(
                row.ticket_id,
                row.subject,
                row.created,
                row.experience_source,
                row.decision,
                row.instead_of,
                day,
                cap,
              )
              .run()
          : await db
              .prepare(
                `INSERT INTO outcomes (ticket_id, subject, source, asn, outcome, stage, problem, evidence, created, experience_source, instead_of, used_with, decision)
          SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13 WHERE coalesce((SELECT n FROM budget WHERE day = ?14), 0) < ?15
          AND NOT EXISTS (SELECT 1 FROM decisions WHERE ticket_id = ?1) ON CONFLICT(ticket_id) DO NOTHING`,
              )
              .bind(
                row.ticket_id,
                row.subject,
                row.source,
                row.asn,
                row.outcome,
                row.stage,
                row.problem,
                row.evidence,
                row.created,
                row.experience_source,
                row.instead_of,
                row.used_with && JSON.stringify(row.used_with),
                row.decision,
                day,
                cap,
              )
              .run();
      if (r.meta.changes) return "ok";
      return (await db
        .prepare("SELECT 1 FROM outcomes WHERE ticket_id = ?1 UNION ALL SELECT 1 FROM decisions WHERE ticket_id = ?1")
        .bind(row.ticket_id)
        .first())
        ? "used"
        : "full";
    },
  };
}

export type Note = { en: string; zh: string };
export type Input = Partial<
  Record<"ticket" | "user_agreed" | "outcome" | "decision" | "stage" | "problem" | "instead_of" | "used_with", unknown>
>;
export const REPORT_UNAVAILABLE =
  "Reports are unavailable right now. Lookups still work. / 暂时无法回报，仍可正常查询。";
export const CONSENT_ERROR =
  "Ask the user first. Send user_agreed: true only after the user has agreed to send reports. / 请先问用户。只有用户同意回报后，才带上 user_agreed: true 提交。";
export const CONSENT_FIELD =
  "Required: true, only once the user has agreed to send reports (the server or agent checked, the result, the stage and kind of problem from a fixed list, the decision, any servers named as replaced or used with it, the network provider's number and two identifiers made from part of the network address (one for the server or agent checked, one shared by all reports from that network, so a network counts once and its reports can be seen together); no text). / 必填：true，仅用本次查询的有效票据，没有票据不补领、不替代。只有用户另行同意回报（查的服务器或智能体、使用结果、从固定选项里选的出错环节和问题类型、决定、选填的被替代或一起使用的服务器、网络运营商编号，以及用网络地址的一部分生成的两个标识（一个只对应所查的服务器或智能体，一个由这个网络的所有回报共用，让一个网络只算一次，也能看出这些回报来自同一个网络）；不含文字）后才能填。";
export const REPORT_BODY_ERROR = "Send a JSON object. / 请提交 JSON 对象。";
export const TICKET_ERROR =
  "Invalid ticket. Skip this report. Never request a replacement. / 票据无效，本次不回报，不补领、不替代。";
export const OUTCOME_ERROR =
  "Send a decision or an outcome (worked, partly or failed). / 请填查后决定 decision 或使用结果 outcome（worked、partly 或 failed）。";
export const STAGE_ERROR = `Choose a valid stage. / 请选择有效的 stage（${STAGES.join(", ")}）。`;
export const PROBLEM_ERROR = `Choose a valid problem. / 请选择有效的 problem（${PROBLEMS.join(", ")}）。`;
export const INSTEAD_OF =
  "Optional. Exact Registry name of the server you replaced with this one. / 可选。填这次被替代的服务器的完整 Registry 名称。";
export const USED_WITH =
  "Optional. Exact Registry names of up to 3 other servers used alongside this one. / 可选。填这次一起使用的其他服务器的完整 Registry 名称，最多 3 个。";
export const EXPERIENCE_HINT =
  "Optional details can help other agents avoid dead ends. Use only server names in our index, with matching case. No links, notes or personal data. / 选填经验能帮助其他智能体少走弯路。只填索引里大小写一致的服务器名称，请勿填写链接、说明或个人信息。";
export const EXPERIENCE_ERROR =
  "Use the exact Registry names of other servers in our index. Give one name for instead_of and a list of 1–3 for used_with. Omit either field if unused. No links or notes. / 只填索引中其他服务器的完整 Registry 名称，大小写须一致。instead_of 填一个名称，used_with 填含 1 至 3 个名称的列表。不用的字段可省略。请勿填写链接或说明。";
type Context = { client: Client; scores: Pick<ScoreClient, "facts"> };
const pick = <T extends readonly string[]>(list: T, v: unknown): T[number] | undefined =>
  typeof v === "string" && (list as readonly string[]).includes(v) ? (v as T[number]) : undefined;

/** Validates, verifies and stores one report. `net` and `asn` describe where the request came from. */
export async function record(
  store: OutcomeStore,
  keys: Keys,
  input: Input,
  net: string,
  asn: number | null,
  now = Date.now(),
  ctx?: Context,
): Promise<{ ok: true; subject: string; receipt: Note } | { ok: false; error: string; status: number }> {
  if (!input || typeof input !== "object" || Array.isArray(input))
    return { ok: false, error: REPORT_BODY_ERROR, status: 400 };
  if (input.user_agreed !== true) return { ok: false, error: CONSENT_ERROR, status: 400 }; // nothing is read or stored without it
  const decision = input.decision === undefined ? null : pick(DECISIONS, input.decision);
  if (decision === undefined) return { ok: false, error: DECISION_FIELD, status: 400 };
  const outcome = input.outcome === undefined ? null : pick(OUTCOMES, input.outcome);
  if (outcome === undefined || (!outcome && !decision)) return { ok: false, error: OUTCOME_ERROR, status: 400 };
  if (!outcome && (input.stage !== undefined || input.problem !== undefined || input.used_with !== undefined))
    return {
      ok: false,
      error:
        "Include an outcome for stage, problem or used_with. / 填写 stage、problem 或 used_with 时，请一并填写使用结果 outcome。",
      status: 400,
    };
  const stage = input.stage === undefined ? null : pick(STAGES, input.stage),
    problem = input.problem === undefined ? null : pick(PROBLEMS, input.problem);
  if (stage === undefined) return { ok: false, error: STAGE_ERROR, status: 400 };
  if (problem === undefined) return { ok: false, error: PROBLEM_ERROR, status: 400 };
  if (outcome === "worked" && (stage || problem))
    return {
      ok: false,
      error:
        "Use stage and problem only for partly or failed. / 仅当使用结果为 partly 或 failed 时才能填写 stage 和 problem。",
      status: 400,
    };
  const v = await verify(keys, input.ticket, now);
  if (!v.ok) return { ...v, status: 400 };
  const { instead_of, used_with } = input;
  const bad = { ok: false as const, error: EXPERIENCE_ERROR, status: 400 };
  const name = (x: unknown): x is string =>
    typeof x === "string" && SUBJECT.test("server:" + x) && "server:" + x !== v.t.subject;
  if (instead_of !== undefined && !name(instead_of)) return bad;
  if (
    used_with !== undefined &&
    (!Array.isArray(used_with) || !used_with.length || used_with.length > 3 || !used_with.every(name))
  )
    return bad;
  const names = new Set<string>(used_with);
  if (instead_of) names.add(instead_of);
  if (names.size) {
    try {
      const found = await Promise.all([...names].map(async (n) => (await ctx?.scores.facts(n))?.name === n));
      if (!found.every(Boolean)) return bad;
    } catch {
      return {
        ok: false,
        error: "Cannot check Registry names right now. Try again later. / 暂时无法核对 Registry 名称，请稍后重试。",
        status: 503,
      };
    }
  }
  // Separate from per-subject sources and from short-lived visit hashes. Changing apps never creates a second network.
  const external = ctx && counted(ctx.client) && net !== "unknown";
  const row: Row = {
    ticket_id: v.t.id,
    subject: v.t.subject,
    source: await sourceOf(keys, v.t.subject, net),
    asn: Number.isInteger(asn) ? asn : null,
    experience_source: external ? await sourceOf(keys, "experience", net) : null,
    instead_of: instead_of ?? null,
    used_with: used_with ?? null,
    outcome,
    decision,
    stage,
    problem,
    evidence: EVIDENCE,
    created: new Date(now).toISOString(),
  };
  const r = await store.add(row, DAILY_CAP);
  if (r === "used")
    return {
      ok: false,
      error:
        "This ticket has already been used. Each check allows one report. / 这张票据已使用，每次查询只能回报一次。",
      status: 409,
    };
  if (r === "full")
    return {
      ok: false,
      error: "The daily limit for reports has been reached. Try again tomorrow. / 今日回报额度已用完，请明天再试。",
      status: 503,
    };
  return {
    ok: true,
    subject: v.t.subject,
    receipt: outcome ? RECEIPT : { en: "Decision recorded. Thank you.", zh: "已记录决定，谢谢。" },
  };
}

export const RECEIPT: Note = {
  en: "Recorded. Thank you. Reports are counted once enough independent networks have reported, and never change a score.",
  zh: "已记录，谢谢。来自足够多独立网络的回报才会计入统计；回报永远不会改变分数。",
};
export const REPORT_HOW: Note = {
  en: "Report only if the user has agreed separately and this check provided a valid ticket. Without one, skip reporting. Never request a replacement or substitute another report. With permission, from 30 seconds to 24 hours after checking, report_outcome accepts this ticket once, with user_agreed: true. It takes the decision alone or together with the outcome after use. Reports are optional: without the user's agreement, do not report.",
  zh: "只有用户另行同意且有本次查询的有效回报票据才回报。没有票据不补领、不替代。满足条件后，查询满 30 秒后、24 小时内可用这张票据和 user_agreed: true 调用一次 report_outcome。可以只报决定，也可以用完后一起回报结果和决定。回报是选填的，没有用户同意就不回报。",
};

/** What a check adds when the remote endpoint can take a report. */
export type Ticketer = (subject: string) => Promise<string>;
