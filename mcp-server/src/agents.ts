// check_agent: reads the public agent profiles on synthfide.com/agents and turns them into one decision aid
// (no_known_issue, review, mismatch, unknown) with reasons. Pure facts in, no network calls to the agent itself.
// check_agent：读取 synthfide.com/agents 上的公开档案，给出四种结论之一和理由；不连接被查询的智能体。

import { unsafeReason } from "./reach.js";
import { createHash } from "node:crypto";

export type Status = "no_known_issue" | "review" | "mismatch" | "unknown";
export type Action = "connect" | "share_data" | "pay";
export interface AgentProfile {
  id: string;
  url: string;
  name?: string | null;
  provider?: string | null;
  checked_at?: string | null;
  page?: string;
  transparency?: { score: number | null; passed?: number; total?: number; checks?: { id: string; status: string }[] };
  identity?: {
    domain_claim?: string;
    card_signature?: string;
    claim_url?: string | null;
    citation?: string | null;
    website_statement?: { id: string; fingerprint: string };
  };
  acknowledged?: boolean;
  continuity?: {
    first_seen?: string | null;
    current_since?: string | null;
    changes_30d?: number;
    last_change?: Record<string, string>;
  };
  reliability?: { reachable?: boolean; availability_30d?: number | null };
  reputation?: { status?: string; verified_payments?: number | null };
  payees?: string[] | null;
  endpoints?: unknown;
  endpoints_hidden?: unknown;
  key?: string | null;
  url_hash?: string | null;
  usage_30d?: Record<string, unknown> | null; // shown beside the facts; never read by assess()
}
export interface CheckInput {
  action?: Action;
  expected_payee?: string;
  network?: string;
}
export const checkAction = (q: CheckInput): Action => q.action ?? (q.expected_payee || q.network ? "pay" : "connect");

const DAY = 86_400_000;
export const STALE_DAYS = 3,
  RECENT_DAYS = 30,
  NEW_DAYS = 14;
const WATCHED = ["payees", "signing_keys", "endpoints", "provider", "domain_claim", "name", "url", "reappeared"];

const HOST_RE =
  /^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const WELL_KNOWN = ["/.well-known/agent-card.json", "/.well-known/agent.json"];

/** posixpath.normpath for an absolute path. */
function normpath(p: string): string {
  const out: string[] = [];
  for (const s of p.split("/")) {
    if (!s || s === ".") continue;
    if (s === "..") out.pop();
    else out.push(s);
  }
  return "/" + out.join("/");
}

const UNRESERVED = /^[A-Za-z0-9\-._~]$/,
  LITERAL = /^[A-Za-z0-9\-._~/!$&'()*+,;=:@]$/;

/** One spelling per path, exactly as canon_path in agents/agent_card.py: %XX of an unreserved character is
 *  decoded, other %XX keep their encoding (upper-case hex), any other character is UTF-8 percent-encoded. */
export function canonPath(raw: string): string | null {
  let out = "";
  const cps = [...raw];
  for (let i = 0; i < cps.length; i++) {
    const c = cps[i];
    if (c === "%") {
      const h = (cps[i + 1] ?? "") + (cps[i + 2] ?? "");
      if (!/^[0-9a-fA-F]{2}$/.test(h)) return null;
      const ch = String.fromCharCode(parseInt(h, 16));
      out += UNRESERVED.test(ch) ? ch : "%" + h.toUpperCase();
      i += 2;
    } else if (LITERAL.test(c)) out += c;
    else {
      if (c.length === 1 && c.charCodeAt(0) >= 0xd800 && c.charCodeAt(0) <= 0xdfff) return null; // lone surrogate
      for (const b of new TextEncoder().encode(c)) out += "%" + b.toString(16).toUpperCase().padStart(2, "0");
    }
  }
  return out;
}

/** (host, canonical path) of a card URL, or null when it cannot name a profile. */
function cardPath(cardUrl: string): { host: string; raw: string } | null {
  if (
    typeof cardUrl !== "string" ||
    cardUrl.slice(0, 8).toLowerCase() !== "https://" ||
    /[\\\u0000-\u001f\u007f?#]/.test(cardUrl)
  )
    return null;
  const rest = cardUrl.slice(8),
    cut = rest.indexOf("/");
  const authority = cut < 0 ? rest : rest.slice(0, cut),
    path = cut < 0 ? "" : rest.slice(cut + 1);
  if (!/^[A-Za-z0-9.-]+(:[0-9]*)?$/.test(authority) || /%(2f|5c|2e)/i.test(path)) return null; // a plain host and an optional port, as agent_card.py AUTHORITY_RE
  let u: URL;
  try {
    u = new URL(cardUrl);
  } catch {
    return null;
  }
  if (u.username || u.password || u.port !== "") return null;
  const host = u.hostname.replace(/\.$/, "").toLowerCase();
  if (
    !HOST_RE.test(host) ||
    authority
      .toLowerCase()
      .replace(/:0*(443)?$/, "")
      .replace(/\.$/, "") !== host
  )
    return null; // the URL parser must read the host we see (":443" is the default port)
  const raw = canonPath(path || rest.endsWith("/") ? "/" + path : "");
  return raw === null ? null : { host, raw };
}

/** https://host + canonical path of a card URL (agents/reach.py canonical), or null. */
export function canonicalCard(cardUrl: string): string | null {
  const c = cardPath(cardUrl);
  return c ? `https://${c.host}${c.raw}` : null;
}

/** Profile id of the card at this URL: exactly the rule in agents/agent_card.py agent_id (shared cases in agents/tests/id_vectors.json). */
export function agentId(cardUrl: string, form?: "hidden" | "shown"): string | null {
  const c = cardPath(cardUrl);
  if (!c) return null;
  const { host, raw } = c;
  if (raw === "" || raw === "/" || WELL_KNOWN.includes(raw)) return host;
  // a card URL that may not be shown (reach.ts) gives an id without its path, judged in its one spelling; form picks
  // one of the two shapes whatever the rule says (agentIds)
  const hide = form ? form === "hidden" : unsafeReason("https://" + host + raw) === "unsafe";
  if (hide) return host + "/card~" + createHash("sha256").update(raw, "utf8").digest("hex").slice(0, 10);
  const path = normpath(raw);
  const stem = path
    .replace(/^\/+|\/+$/g, "")
    .replace(/(%[0-9A-F]{2})+/g, "-")
    .replace(/\.json$/, "");
  const parts = stem
    .replace(/[^A-Za-z0-9._/-]/gu, "-")
    .split("/")
    .filter(Boolean);
  if (parts.some((p) => p === "." || p === "..")) return null;
  const exact = parts.length > 0 && raw === "/" + parts.join("/") + ".json";
  if (!exact) {
    if (!parts.length) parts.push("card");
    parts[parts.length - 1] += "~" + createHash("sha256").update(raw, "utf8").digest("hex").slice(0, 10);
  }
  return [host, ...parts].join("/");
}

/** Every id this card can have had: today's, and both shapes. Before ids were judged in one spelling, the address
 *  as written decided the shape, so a confirmation may be recorded under either one. */
export function agentIds(cardUrl: string): string[] {
  return [
    ...new Set(
      [agentId(cardUrl), agentId(cardUrl, "hidden"), agentId(cardUrl, "shown")].filter((x): x is string => !!x),
    ),
  ];
}

/** True when a profile is about the card the user named: same host and canonical path, or, for a domain, a card at its site. */
export function sameCard(given: string, profileUrl: string): boolean {
  const s = given.trim(),
    url = /^[a-z][a-z0-9+.-]*:\/\//i.test(s) ? s : "https://" + s;
  const a = cardPath(url),
    b = cardPath(profileUrl);
  if (!a || !b || a.host !== b.host) return false;
  return a.raw === "" || a.raw === b.raw;
}

/** The one profile id to read for what the user gave: a bare domain means its site, anything else is the exact card. No fallback. */
export function lookupId(identifier: string): string | null {
  const s = identifier.trim();
  return agentId(/^[a-z][a-z0-9+.-]*:\/\//i.test(s) ? s : "https://" + s);
}

const CAIP2 = /^[-a-z0-9]{3,8}:[-_a-zA-Z0-9]{1,32}$/,
  ACCOUNT = /^[-.%a-zA-Z0-9]{1,128}$/,
  EVM = /^0x[0-9a-fA-F]{40}$/;

/** "network|address" as the site build writes it, or null for input that is not a CAIP-2 network and account address.
 *  Only eip155 addresses are lower-cased; the network is never changed. */
export function payeeKey(network: string, address: string): string | null {
  const n = network.trim(),
    a = address.trim();
  if (!CAIP2.test(n) || !ACCOUNT.test(a)) return null;
  if (n.startsWith("eip155:")) return EVM.test(a) ? `${n}|${a.toLowerCase()}` : null;
  return `${n}|${a}`;
}

/** Milliseconds for a YYYY-MM-DD date or an ISO time in UTC; NaN for anything else, including impossible dates such as 2026-02-30. */
const parse = (d: string | null | undefined) => {
  const m = typeof d === "string" ? /^(\d{4})-(\d{2})-(\d{2})(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?Z)?$/.exec(d) : null;
  if (!m) return NaN;
  const t = Date.parse(m[4] ? d! : d + "T00:00:00Z"),
    day = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  return day.getUTCFullYear() === +m[1] && day.getUTCMonth() === +m[2] - 1 && day.getUTCDate() === +m[3] ? t : NaN;
};
const daysSince = (d: string | null | undefined, now: number) => {
  const t = parse(d);
  return Number.isNaN(t) ? Infinity : (now - t) / DAY;
};

/** The decision rule, kept apart from I/O so every branch is tested. */
export function assess(p: AgentProfile | null, input: CheckInput, now = Date.now()) {
  const reasons: string[] = [],
    facts: string[] = [];
  if (!p) return { status: "unknown" as Status, reasons: ["NOT_FOUND"], facts };
  const action = checkAction(input);
  const pay = action === "pay" || !!input.expected_payee,
    strict = pay || action === "share_data";
  const age = daysSince(p.checked_at, now);
  const stale = !(age <= STALE_DAYS) || age < -1 / 24; // missing, unreadable, old, or more than an hour in the future
  if (stale) reasons.push("DATA_STALE");
  if (p.reliability?.reachable === false) reasons.push("CARD_UNREACHABLE");
  else if (p.reliability?.reachable !== true) reasons.push("REACHABILITY_UNKNOWN");
  const sig = p.identity?.card_signature;
  if (sig === "failed") reasons.push("SIGNATURE_NOT_VERIFIED");
  else if (sig === "unverifiable") reasons.push("SIGNATURE_UNVERIFIABLE");
  else if (sig === "verified") facts.push("SIGNATURE_VERIFIED");
  if (p.identity?.domain_claim === "verified") facts.push("DOMAIN_VERIFIED");
  else reasons.push("DOMAIN_NOT_VERIFIED");
  const checks = Object.fromEntries((p.transparency?.checks ?? []).map((c) => [c.id, c.status]));
  if (checks.schema === "fail") reasons.push("CARD_SCHEMA_INVALID");
  if (checks.https === "fail") reasons.push("NOT_ALL_HTTPS");
  if (checks.schema !== "fail" && checks.https !== "fail" && (checks.schema !== "pass" || checks.https !== "pass"))
    reasons.push("CHECKS_INCOMPLETE");
  if (p.identity?.citation === "mismatch") reasons.push("CITATION_MISMATCH");
  for (const k of WATCHED) {
    const d = p.continuity?.last_change?.[k];
    if (d && daysSince(d, now) <= RECENT_DAYS)
      reasons.push(k === "reappeared" ? "REAPPEARED_RECENTLY" : `${k.toUpperCase()}_CHANGED_RECENTLY`);
  }
  const since = p.continuity?.current_since ?? p.continuity?.first_seen;
  const sinceDays = daysSince(since, now);
  const fs = parse(p.continuity?.first_seen),
    cs = parse(since),
    ck = parse(p.checked_at);
  if (!Number.isFinite(sinceDays) || Number.isNaN(fs) || sinceDays < -1 || fs > cs || cs > ck + DAY)
    reasons.push("HISTORY_UNKNOWN");
  else if (sinceDays <= NEW_DAYS) reasons.push("NEWLY_SEEN");
  let mismatch = false;
  if (pay && !stale) {
    const known = p.payees;
    if (!input.expected_payee) reasons.push("PAYEE_NOT_GIVEN");
    else if (!input.network) reasons.push("PAYEE_NETWORK_NOT_GIVEN");
    else if (known == null) reasons.push("PAYEE_UNKNOWN");
    else if (!known.length) reasons.push("PAYEE_NOT_VERIFIED");
    else {
      const want = payeeKey(input.network, input.expected_payee);
      if (want && known.includes(want)) facts.push("PAYEE_MATCHES_DECLARATION");
      else {
        reasons.push("PAYEE_NOT_LISTED");
        mismatch = true;
      }
    }
    if (p.reputation?.verified_payments == null) facts.push("NO_TRANSACTION_EVIDENCE");
  }
  // For a plain connection, an unverified domain, a new agent and missing history are noted but do not stop it.
  const soft = new Set(
    strict ? [] : ["DOMAIN_NOT_VERIFIED", "NEWLY_SEEN", "HISTORY_UNKNOWN", "REACHABILITY_UNKNOWN", "CHECKS_INCOMPLETE"],
  );
  const status: Status = stale
    ? "unknown"
    : mismatch
      ? "mismatch"
      : reasons.some((r) => !soft.has(r))
        ? "review"
        : "no_known_issue";
  return { status, reasons, facts };
}

/** A name from a public card, safe for one line of text: no control or bidi characters, at most 80 characters. */
export function safeName(s: unknown): string {
  const t = String(s ?? "")
    .replace(/[\u0000-\u001f\u007f-\u009f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return [...t].length > 80 ? [...t].slice(0, 79).join("") + "…" : t;
}

export const REASON_TEXT: Record<string, [string, string]> = {
  NOT_FOUND: ["No public profile for this agent yet.", "这个智能体还没有公开档案。"],
  DATA_STALE: [
    `The profile has no check from the last ${STALE_DAYS} days.`,
    `档案在最近 ${STALE_DAYS} 天内没有检查记录。`,
  ],
  REACHABILITY_UNKNOWN: [
    "Whether its Agent Card was reachable at the last check is not recorded.",
    "档案中没有最近一次检查时卡片是否可访问的记录。",
  ],
  CARD_UNREACHABLE: [
    "Its Agent Card could not be reached at the last check.",
    "最近一次检查时无法访问它的 Agent Card。",
  ],
  SIGNATURE_NOT_VERIFIED: [
    "The card is signed, but the signature did not verify with a key from its own site.",
    "卡片带有签名，但未能用其自身站点的密钥验证通过。",
  ],
  SIGNATURE_UNVERIFIABLE: [
    "The card is signed, but its signing key could not be read from its own site.",
    "卡片带有签名，但未能从其自身站点读取签名密钥。",
  ],
  DOMAIN_NOT_VERIFIED: [
    "The card is not linked to its domain through the domain's synthfide.json.",
    "卡片没有通过域名的 synthfide.json 与域名关联。",
  ],
  CARD_SCHEMA_INVALID: ["The Agent Card does not follow the A2A format.", "Agent Card 不符合 A2A 格式。"],
  NOT_ALL_HTTPS: ["Not every service endpoint in the card uses https.", "卡片中的服务端点并非全部使用 https。"],
  NEWLY_SEEN: [
    `First seen, or back after removal, less than ${NEW_DAYS} days ago.`,
    `首次观察到或重新出现不到 ${NEW_DAYS} 天。`,
  ],
  HISTORY_UNKNOWN: ["No history has been recorded for this agent yet.", "这个智能体还没有历史记录。"],
  REAPPEARED_RECENTLY: [
    `The card came back after being removed, within the last ${RECENT_DAYS} days.`,
    `卡片在近 ${RECENT_DAYS} 天内撤下后又重新出现。`,
  ],
  PAYEE_NOT_GIVEN: ["No payee address was given, so it could not be compared.", "没有提供收款地址，无法比对。"],
  PAYEE_NETWORK_NOT_GIVEN: [
    "No network was given with the payee address (CAIP-2, e.g. eip155:8453), so it could not be compared.",
    "收款地址没有附带网络（CAIP-2，如 eip155:8453），无法比对。",
  ],
  PAYEE_UNKNOWN: [
    "The payout addresses declared by the agent's domain could not be read at the last check.",
    "最近一次检查时未能读取该智能体域名声明的收款地址。",
  ],
  PAYEE_NOT_VERIFIED: ["The agent's domain declares no payout address.", "这个智能体的域名没有声明收款地址。"],
  PAYEE_NOT_LISTED: [
    "The payee you were given is not among the payout addresses declared by this agent's domain.",
    "你收到的收款地址不在这个智能体域名声明的收款地址中。",
  ],
  PAYEES_CHANGED_RECENTLY: [
    `The payout addresses declared by its domain changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内域名声明的收款地址有变化。`,
  ],
  SIGNING_KEYS_CHANGED_RECENTLY: [
    `Its signing keys changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内签名密钥有变化。`,
  ],
  ENDPOINTS_CHANGED_RECENTLY: [
    `Its service endpoints changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内服务端点有变化。`,
  ],
  PROVIDER_CHANGED_RECENTLY: [
    `Its provider changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内提供方有变化。`,
  ],
  DOMAIN_CLAIM_CHANGED_RECENTLY: [
    `Its domain link changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内域名关联状态有变化。`,
  ],
  CHECKS_INCOMPLETE: [
    "The card format and https checks are not both complete.",
    "卡片格式和 https 两项检查尚未全部完成。",
  ],
  URL_CHANGED_RECENTLY: [
    `The address of its Agent Card changed in the last ${RECENT_DAYS} days.`,
    `近 ${RECENT_DAYS} 天内 Agent Card 的地址有变化。`,
  ],
  CITATION_MISMATCH: [
    "Its card links to a Synthfide profile that is not this card's.",
    "它的名片里链接的 Synthfide 档案不是这张名片的。",
  ],
  NAME_CHANGED_RECENTLY: [`Its name changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内名称有变化。`],
};
