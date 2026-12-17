// check_agent: reads the public agent profiles on synthfide.com/agents and turns them into one decision aid
// (no_known_issue, review, mismatch, unknown) with reasons. Pure facts in, no network calls to the agent itself.
// check_agent：读取 synthfide.com/agents 上的公开档案，给出四种结论之一和理由；不连接被查询的智能体。

export type Status = "no_known_issue" | "review" | "mismatch" | "unknown";
export type Action = "connect" | "share_data" | "pay";
export interface AgentProfile {
  id: string; url: string; name?: string; provider?: string | null; checked_at?: string; page?: string;
  transparency?: { score: number | null; passed?: number; total?: number };
  identity?: { domain_claim?: string; card_signature?: string; claim_url?: string | null };
  continuity?: { first_seen?: string | null; changes_30d?: number; last_change?: Record<string, string> };
  reliability?: { reachable?: boolean; availability_30d?: number | null };
  reputation?: { status?: string; verified_payments?: number | null };
  payees?: string[];
}
export interface CheckInput { action?: Action; expected_payee?: string; network?: string }

const DAY = 86_400_000;
export const STALE_DAYS = 3, RECENT_DAYS = 30, NEW_DAYS = 14;
const WATCHED = ["payees", "signing_keys", "endpoints", "provider", "domain_claim", "name"];

/** Candidate profile ids for a card URL, site URL, domain or profile id, most specific first. */
export function agentIds(identifier: string): string[] {
  let s = identifier.trim();
  if (!/^https?:\/\//i.test(s)) s = "https://" + s.replace(/^\/+/, "");
  let u: URL;
  try { u = new URL(s); } catch { return []; }
  if (u.protocol !== "https:" || !u.hostname.includes(".")) return [];
  const host = u.hostname.toLowerCase().replace(/\.$/, "") + (u.port && u.port !== "443" ? `:${u.port}` : "");
  let path = u.pathname; // the URL parser has already resolved ./.. like the site build does
  try { path = decodeURIComponent(path); } catch { /* keep it encoded */ }
  const ids: string[] = [];
  if (path !== "/" && path !== "/.well-known/agent-card.json" && path !== "/.well-known/agent.json") {
    const parts = path.replace(/\.json$/, "").replace(/[^A-Za-z0-9._~/-]/g, "-").split("/").filter((p) => p && p !== "." && p !== "..");
    if (parts.length) ids.push([host, ...parts].join("/"));
  }
  ids.push(host);
  return [...new Set(ids)];
}

/** "network|address", EVM addresses lower-cased: the same key the site build writes. */
export function payeeKey(network: string | undefined, address: string): string {
  const a = address.trim();
  return `${(network ?? "").trim().toLowerCase()}|${/^0x[0-9a-fA-F]{40}$/.test(a) ? a.toLowerCase() : a}`;
}

const daysSince = (d: string | null | undefined, now: number) => (d ? (now - Date.parse(d.length === 10 ? d + "T00:00:00Z" : d)) / DAY : Infinity);

/** The decision rule, kept apart from I/O so every branch is tested. */
export function assess(p: AgentProfile | null, input: CheckInput, now = Date.now()) {
  const reasons: string[] = [], facts: string[] = [];
  if (!p) return { status: "unknown" as Status, reasons: ["NOT_FOUND"], facts };
  const age = daysSince(p.checked_at, now);
  if (!(age <= STALE_DAYS)) reasons.push("DATA_STALE");
  if (p.reliability?.reachable === false) reasons.push("CARD_UNREACHABLE");
  const sig = p.identity?.card_signature;
  if (sig === "failed") reasons.push("SIGNATURE_NOT_VERIFIED");
  if (sig === "verified") facts.push("SIGNATURE_VERIFIED");
  if (p.identity?.domain_claim === "verified") facts.push("DOMAIN_VERIFIED"); else reasons.push("DOMAIN_NOT_VERIFIED");
  for (const k of WATCHED) {
    const d = p.continuity?.last_change?.[k];
    if (d && daysSince(d, now) <= RECENT_DAYS) reasons.push(`${k.toUpperCase()}_CHANGED_RECENTLY`);
  }
  if (daysSince(p.continuity?.first_seen, now) <= NEW_DAYS) reasons.push("NEWLY_SEEN");
  const pay = input.action === "pay" || !!input.expected_payee;
  let mismatch = false;
  if (pay) {
    const known = p.payees ?? [];
    if (!input.expected_payee) reasons.push("PAYEE_NOT_GIVEN");
    else if (!known.length) reasons.push("PAYEE_NOT_VERIFIED");
    else {
      const want = payeeKey(input.network, input.expected_payee);
      const hit = known.includes(want) || (!input.network && known.some((k) => k.split("|")[1] === want.split("|")[1]));
      if (hit) facts.push("PAYEE_MATCHES_VERIFIED"); else { reasons.push("PAYEE_NOT_LISTED"); mismatch = true; }
    }
    if (p.reputation?.verified_payments == null) facts.push("NO_TRANSACTION_EVIDENCE");
  }
  // Only facts that matter for this action raise a review: an unverified domain alone does not stop a plain connection.
  const soft = new Set(pay ? [] : ["DOMAIN_NOT_VERIFIED", "NEWLY_SEEN"]);
  const status: Status = mismatch ? "mismatch"
    : reasons.includes("DATA_STALE") ? "unknown"
    : reasons.some((r) => !soft.has(r)) ? "review" : "no_known_issue";
  return { status, reasons, facts };
}

export const REASON_TEXT: Record<string, [string, string]> = {
  NOT_FOUND: ["No public profile for this agent yet.", "这个智能体还没有公开档案。"],
  DATA_STALE: [`The profile is more than ${STALE_DAYS} days old.`, `档案已超过 ${STALE_DAYS} 天未更新。`],
  CARD_UNREACHABLE: ["Its Agent Card could not be reached at the last check.", "上次检查时无法访问它的 Agent Card。"],
  SIGNATURE_NOT_VERIFIED: ["The card is signed, but the signature did not verify with a key from its own site.", "卡片带有签名，但未能用其自身站点的密钥验证通过。"],
  DOMAIN_NOT_VERIFIED: ["The card is not listed in its site's synthfide.json, so domain control is not verified.", "卡片没有列入站点的 synthfide.json，域名控制权未核实。"],
  NEWLY_SEEN: [`First seen less than ${NEW_DAYS} days ago.`, `首次观察到不到 ${NEW_DAYS} 天。`],
  PAYEE_NOT_GIVEN: ["No payee address was given, so it could not be compared.", "没有提供收款地址，无法比对。"],
  PAYEE_NOT_VERIFIED: ["The agent has no payout address verified through its domain.", "这个智能体没有通过域名核实的收款地址。"],
  PAYEE_NOT_LISTED: ["The payee you were given is not among the payout addresses verified for this agent's domain.", "你收到的收款地址不在这个智能体域名下核实过的收款地址中。"],
  PAYEES_CHANGED_RECENTLY: [`Its verified payout addresses changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内已核实的收款地址有变化。`],
  SIGNING_KEYS_CHANGED_RECENTLY: [`Its signing keys changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内签名密钥有变化。`],
  ENDPOINTS_CHANGED_RECENTLY: [`Its service endpoints changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内服务端点有变化。`],
  PROVIDER_CHANGED_RECENTLY: [`Its provider changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内提供方有变化。`],
  DOMAIN_CLAIM_CHANGED_RECENTLY: [`Its domain verification changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内域名验证状态有变化。`],
  NAME_CHANGED_RECENTLY: [`Its name changed in the last ${RECENT_DAYS} days.`, `近 ${RECENT_DAYS} 天内名称有变化。`],
};
