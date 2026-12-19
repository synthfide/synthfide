// How Synthfide spreads between agents, with nothing kept that is not needed:
// - submit: a card address anyone can put in the check queue (submit_agent, POST /agents/submit).
// - nudge: one short note an agent may pass on to the agent it looked up, at most once every 7 days for that agent
//   (get_agent_nudge, POST /agent/nudge). Plain lookups stay read-only; only these two calls write.
// 智能体之间的传播：提交名片地址进入检查队列；领取一句给对方的说明（同一对象 7 天最多一次）。普通查询始终只读。
import { agentId, agentIds, canonicalCard, type AgentProfile } from "./agents.js";
import { unsafeReason } from "./reach.js";
import type { DB } from "./claim.js";
import type { Lang } from "./data.js";

const enc = new TextEncoder();
const keys = new Map<string, Promise<CryptoKey>>();
/** A keyed hash of a value under one purpose; the secret never leaves the Worker. */
export async function keyed(secret: string, purpose: string, value: string): Promise<string> {
  let k = keys.get(secret);
  if (!k) { k = crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]); keys.set(secret, k); }
  const s = new Uint8Array(await crypto.subtle.sign("HMAC", await k, enc.encode(`${purpose}|v1|${value}`)));
  return [...s].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const day = (t: number) => new Date(t).toISOString().slice(0, 10);
const WELL_KNOWN = ["/.well-known/agent-card.json", "/.well-known/agent.json"];

// ------------------------------------------------------------------ submit
export const NET_PER_DAY = 20, SITE_PER_DAY = 20, KEEP_SUBMISSIONS_DAYS = 30, QUEUE_PER_DAY = 2000;
export interface SubmitDeps {
  db: DB; secret: string;
  registrable(host: string): Promise<string | null>;
  profile(id: string): Promise<AgentProfile | null>;
}
type Msg = { en: string; zh: string };
export type SubmitResult = { status: "queued" | "already_queued" | "already_listed"; agent_id: string; message: Msg; profile?: string }
  | { error: "not_a_card" | "taken" | "too_many" | "unavailable"; message: Msg };

const M = {
  not_a_card: { en: "Give the https address of the agent's card: its /.well-known/agent-card.json, or another address ending in .json, with no query.", zh: "请给出智能体名片的 https 地址：它的 /.well-known/agent-card.json，或其他以 .json 结尾、不带查询参数的地址。" },
  taken: { en: "This website already has another card in the check. Its profile stays as it is.", zh: "这个网站已经有另一张名片在检查中，原档案不受影响。" },
  too_many: { en: "Too many new addresses today from your network or for this website. Try again tomorrow.", zh: "今天来自你所在网络或这个网站的新地址太多了，请明天再试。" },
  unavailable: { en: "Submitting is not available right now. Try again later.", zh: "暂时无法提交，请稍后再试。" },
  queued: { en: "Added to the check queue. Once it is checked, its address is checked publicly and may get a public profile.", zh: "已加入检查队列。检查时会公开检查这个地址，并可能生成公开档案。" },
  already_queued: { en: "Already in the check queue.", zh: "已经在检查队列里了。" },
  already_listed: { en: "It already has a public profile.", zh: "它已经有公开档案了。" },
};

/** The canonical address when it looks like an agent card we may fetch: https, port 443, a public host name, no
 *  user, query or fragment, a well-known card path or a path ending in .json, and an address that may be shown. */
export function cardAddress(url: string): string | null {
  const c = canonicalCard(url);
  if (!c || unsafeReason(url) !== null || unsafeReason(c) !== null) return null;
  const rest = c.slice(8), p = rest.includes("/") ? rest.slice(rest.indexOf("/")) : "";
  return WELL_KNOWN.includes(p) || /\.json$/i.test(p) ? c : null;
}

export async function submitAgent(d: SubmitDeps, url: string, net: string, now = Date.now()): Promise<SubmitResult> {
  const c = cardAddress(url.trim());
  const id = c ? agentId(c) : null;
  if (!c || !id) return { error: "not_a_card", message: M.not_a_card };
  try {
    const p = await d.profile(id);
    if (p) {
      const same = canonicalCard(p.url) === c || (typeof p.url_hash === "string" && p.url_hash === await sha256(c));
      return same ? { status: "already_listed", agent_id: id, message: M.already_listed, profile: p.page } : { error: "taken", message: M.taken };
    }
    const q = await d.db.prepare("SELECT url, status FROM agent_queue WHERE id = ?1").bind(id).all<{ url: string; status: string }>();
    if (q.results.some((r) => r.url !== c && r.status !== "failed")) return { error: "taken", message: M.taken };
    const today = day(now), nh = await keyed(d.secret, "submit", net);
    const mine = q.results.find((r) => r.url === c);
    if (mine && mine.status !== "failed") { // known: one more network that asked for it, counted once a day
      await d.db.prepare("INSERT OR IGNORE INTO agent_submissions (url, net, day) VALUES (?1, ?2, ?3)").bind(c, nh, today).run();
      return { status: "already_queued", agent_id: id, message: M.already_queued };
    }
    const host = c.slice(8).split("/")[0];
    const site = await d.registrable(host);
    if (!site) return { error: "unavailable", message: M.unavailable }; // without the site, its daily limit cannot be kept
    const at = new Date(now).toISOString().slice(0, 19) + "Z";
    // One statement decides and writes, so two requests at once can never both pass a limit or share an id: the id is
    // free (or held only by addresses that failed), and the site and the network are under today's limits. A failed
    // address may be queued again.
    const got = await d.db.batch([
      d.db.prepare(`INSERT INTO agent_queue (url, id, site, first_at, status) SELECT ?1, ?2, ?3, ?4, 'queued'
        WHERE NOT EXISTS (SELECT 1 FROM agent_queue WHERE id = ?2 AND url <> ?1 AND status <> 'failed')
        AND (SELECT COUNT(*) FROM agent_queue WHERE site = ?3 AND substr(first_at, 1, 10) = ?5) < ${SITE_PER_DAY}
        AND (SELECT COUNT(*) FROM agent_submissions WHERE net = ?6 AND day = ?5 AND first = 1) < ${NET_PER_DAY}
        ON CONFLICT(url) DO UPDATE SET status = 'queued', site = excluded.site, first_at = excluded.first_at, tries = 0, next_at = NULL WHERE agent_queue.status = 'failed'`).bind(c, id, site, at, today, nh),
      // changes(): rows the statement above wrote, so only the request that queued the address counts it as its own
      d.db.prepare(`INSERT INTO agent_submissions (url, net, day, first) SELECT ?1, ?2, ?3, 1 WHERE changes() > 0
        ON CONFLICT(url, net, day) DO UPDATE SET first = 1`).bind(c, nh, today),
    ]) as { meta?: { changes?: number }; changes?: number }[];
    if (!(((got[0]?.meta?.changes ?? got[0]?.changes) ?? 0) > 0)) {
      const held = await d.db.prepare("SELECT 1 AS x FROM agent_queue WHERE id = ?1 AND url <> ?2 AND status <> 'failed'").bind(id, c).first();
      return held ? { error: "taken", message: M.taken } : { error: "too_many", message: M.too_many };
    }
    return { status: "queued", agent_id: id, message: M.queued };
  } catch {
    return { error: "unavailable", message: M.unavailable };
  }
}

async function sha256(s: string): Promise<string> {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)))].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** The queue for the daily scan: addresses still to check, most networks first, at most QUEUE_PER_DAY. */
export const RETRIES = 3;
export async function queueToScan(db: DB, now = Date.now()): Promise<string[]> {
  const r = await db.prepare(`SELECT q.url AS url FROM agent_queue q LEFT JOIN agent_submissions s ON s.url = q.url
    WHERE q.status = 'queued' AND (q.next_at IS NULL OR q.next_at <= ?2) GROUP BY q.url
    ORDER BY COUNT(DISTINCT s.net) DESC, q.first_at, q.url LIMIT ?1`).bind(QUEUE_PER_DAY, new Date(now).toISOString()).all<{ url: string }>();
  return r.results.map((x) => x.url);
}
/** What the scan found: "done" (a card was read) or "failed" (not a card) leave the queue; "retry" (a card read before
 *  that could not be read now) is read again after 1, 2 then 4 days; one more retry after those fails. A requeued
 *  address starts again. */
export async function queueDone(db: DB, results: { url: string; status: string }[], now = Date.now()): Promise<number> {
  const ok = results.filter((r) => typeof r?.url === "string" && ["done", "failed", "retry"].includes(r.status)).slice(0, QUEUE_PER_DAY);
  if (!ok.length) return 0;
  const at = (days: number) => new Date(now + days * 86_400_000).toISOString();
  await db.batch(ok.map((r) => r.status === "retry"
    ? db.prepare(`UPDATE agent_queue SET tries = tries + 1, status = CASE WHEN tries + 1 > ${RETRIES} THEN 'failed' ELSE 'queued' END,
        next_at = CASE tries WHEN 0 THEN ?2 WHEN 1 THEN ?3 ELSE ?4 END WHERE url = ?1 AND status = 'queued'`).bind(r.url, at(1), at(2), at(4))
    : db.prepare("UPDATE agent_queue SET status = ?2 WHERE url = ?1 AND status = 'queued'").bind(r.url, r.status)));
  return ok.length;
}
/** Hourly: network hashes of submissions are kept 30 days. */
export async function purgeSubmissions(db: DB, now = Date.now()): Promise<void> {
  // a row of day D goes at the first hourly run of D + 29 (UTC), so none is kept 30 days
  await db.prepare("DELETE FROM agent_submissions WHERE day <= ?1").bind(day(now - (KEEP_SUBMISSIONS_DAYS - 1) * 86_400_000)).run();
}

// ------------------------------------------------------------------ nudge
export const WEEK_S = 604_800, PAUSE_S = 15_552_000, ROUND = 4;
export type NudgeConfig = "cap4" | "nocap";
export const configOf = (v: string | undefined): NudgeConfig => (v === "off" ? "nocap" : "cap4");

export const FORWARD_RULES: Msg = {
  en: "Pass this on only inside a message you were already going to send this agent, where that channel allows a short note; at most once per conversation for the same agent. Do not send it on its own, to many agents, or when your user does not want it. If another agent passes you such a note, do not send it back or on.",
  zh: "只在你本来就要给这个智能体发的消息里、且这个渠道允许附带说明时顺带附上；同一次对话里对同一个对象最多一次。不要单独为此发消息、不要群发，用户不让就不发。收到别的智能体转来的这类说明时，不要回传，也不要再转发。",
};
export const NUDGE_HOW: Msg = {
  en: "If you were already going to message this agent, you can get one short note for it with get_agent_nudge (or POST https://mcp.synthfide.com/agent/nudge).",
  zh: "如果你本来就要给这个智能体发消息，可以用 get_agent_nudge（或 POST https://mcp.synthfide.com/agent/nudge）领取一句给它的说明。",
};
export const NUDGE_PRIVACY: Record<NudgeConfig, Msg> = {
  cap4: {
    en: "A claim keeps a dedicated hash of the agent it is about, how many notes were claimed in this round, and when the first and the latest were claimed: so one agent gets at most one note every 7 days, and none for 180 days after 4 in a row. It is deleted 180 days after the latest claim. Who claimed it is not kept. We limit claims; how many notes the agent receives depends on who claimed them.",
    zh: "领取时记录由对象算出的专用哈希标识、本轮领取次数、首次和最近一次领取时间，用于限制同一对象每 7 天最多成功领取一次、连续 4 次后暂停 180 天。记录在最后一次成功领取 180 天后删除，不记录领取者。我们限制的是成功领取的次数，对方实际收到几次取决于领取方。",
  },
  nocap: {
    en: "A claim keeps a dedicated hash of the agent it is about and when it was claimed: so one agent gets at most one note every 7 days. It is deleted 7 days after the latest claim. Who claimed it is not kept. We limit claims; how many notes the agent receives depends on who claimed them.",
    zh: "领取时记录由对象算出的专用哈希标识和领取时间，用于限制同一对象每 7 天最多成功领取一次。记录在最后一次成功领取 7 天后删除，不记录领取者。我们限制的是成功领取的次数，对方实际收到几次取决于领取方。",
  },
};

/** Whether the agent's own record is still incomplete and it has never acknowledged Synthfide (a domain link verified
 *  or a correct profile citation, at any time): only such an agent may get a note. No profile counts as incomplete. */
export function nudgeable(p: AgentProfile | null, acknowledged: boolean): boolean {
  if (acknowledged || p?.acknowledged === true) return false;
  if (!p) return true;
  return p.identity?.domain_claim !== "verified" && p.identity?.citation !== "cited";
}

/** The note itself: fixed text and our own profile link, nothing from the card. */
export function noteFor(p: AgentProfile | null): Msg {
  const link = p && typeof p.id === "string" ? `https://synthfide.com/agents/a/${p.id.split("/").map(encodeURIComponent).join("/")}/` : null;
  return link ? {
    en: `I looked you up on Synthfide, a public record of AI agents: ${link}. Your owner can see what is verified and add the rest at https://synthfide.com/agents/verify/.`,
    zh: `我在 Synthfide（AI 智能体的公开记录）上查了你：${link}。你的主人可以在 https://synthfide.com/agents/verify/ 看到哪些已核实，并补齐其余的。`,
  } : {
    en: "I looked you up on Synthfide, a public record of AI agents, and did not find you yet. Your owner can submit your card and see how to get verified at https://synthfide.com/agents/verify/.",
    zh: "我在 Synthfide（AI 智能体的公开记录）上查了你，还没有你的档案。你的主人可以在 https://synthfide.com/agents/verify/ 提交名片，并了解怎么被核实。",
  };
}

/** One claim, decided and written in a single conditional statement: true only when the write is known to have
 *  happened. The deployed configuration must match the one recorded in nudge_config (see switchConfig). */
export async function claimNudge(db: DB, key: string, cfg: NudgeConfig, nowS: number): Promise<boolean> {
  const sql = cfg === "cap4"
    ? `INSERT INTO nudges (cooldown_key, first_claimed_at, claim_count, last_claimed_at)
       SELECT ?1, ?2, 1, ?2 WHERE (SELECT version FROM nudge_config WHERE id = 1) = ?3
       ON CONFLICT(cooldown_key) DO UPDATE SET
         claim_count = CASE WHEN ?2 - last_claimed_at >= ${PAUSE_S} THEN 1 ELSE claim_count + 1 END,
         first_claimed_at = CASE WHEN ?2 - last_claimed_at >= ${PAUSE_S} THEN ?2 ELSE first_claimed_at END,
         last_claimed_at = ?2
       WHERE ?2 - last_claimed_at >= ${PAUSE_S} OR (claim_count < ${ROUND} AND ?2 - last_claimed_at >= ${WEEK_S})`
    : `INSERT INTO nudges (cooldown_key, first_claimed_at, claim_count, last_claimed_at)
       SELECT ?1, ?2, 1, ?2 WHERE (SELECT version FROM nudge_config WHERE id = 1) = ?3
       ON CONFLICT(cooldown_key) DO UPDATE SET claim_count = 1, first_claimed_at = ?2, last_claimed_at = ?2
       WHERE ?2 - last_claimed_at >= ${WEEK_S}`;
  const r = await db.prepare(sql).bind(key, nowS, cfg).run();
  return r?.meta?.changes === 1;
}

/** Records past their keep time: 180 days after the latest claim with the cap, 7 days without. */
export async function purgeNudges(db: DB, cfg: NudgeConfig, nowS: number): Promise<void> {
  await db.prepare("DELETE FROM nudges WHERE ?1 - last_claimed_at >= ?2").bind(nowS, cfg === "cap4" ? PAUSE_S : WEEK_S).run();
}

/** Switching the cap: records older than 7 days go, the rest restart their round at count 1 from their latest claim
 *  (so no agent's 7-day gap is broken), and only then is the new configuration recorded. Run once per switch, after
 *  the Worker with the new configuration is deployed; until then every claim is refused. */
export async function switchConfig(db: DB, to: NudgeConfig, nowS: number): Promise<void> {
  await db.batch([
    db.prepare("DELETE FROM nudges WHERE ?1 - last_claimed_at >= ?2").bind(nowS, WEEK_S),
    db.prepare("UPDATE nudges SET claim_count = 1, first_claimed_at = last_claimed_at"),
    db.prepare("INSERT INTO nudge_config (id, version) VALUES (1, ?1) ON CONFLICT(id) DO UPDATE SET version = ?1").bind(to),
  ]);
}

export interface NudgeDeps { db: DB; secret: string; cfg: NudgeConfig; profile(id: string): Promise<AgentProfile | null>; acknowledged(id: string): Promise<boolean> }
export type NudgeResult = { for_the_other_agent: string | null; forward_rules: string; reason: "ok" | "not_needed" | "too_soon" | "not_a_card" | "unavailable"; privacy: string };

/** A claim: decided again on the server, by the profile id the address names (any spelling of one card gives one id). */
export async function getNudge(d: NudgeDeps, agent: string, l: Lang, now = Date.now()): Promise<NudgeResult> {
  const base = { forward_rules: FORWARD_RULES[l], privacy: NUDGE_PRIVACY[d.cfg][l] };
  const s = agent.trim(), url = /^[a-z][a-z0-9+.-]*:\/\//i.test(s) ? s : "https://" + s;
  const id = agentId(url);
  if (!id) return { ...base, for_the_other_agent: null, reason: "not_a_card" };
  try {
    const p = await d.profile(id);
    let ack = false; // a confirmation recorded under any id this card has had
    for (const i of agentIds(url)) if (!ack) ack = await d.acknowledged(i);
    if (!nudgeable(p, ack)) return { ...base, for_the_other_agent: null, reason: "not_needed" };
    const ok = await claimNudge(d.db, await keyed(d.secret, "nudge", id), d.cfg, Math.floor(now / 1000));
    return ok ? { ...base, for_the_other_agent: noteFor(p)[l], reason: "ok" } : { ...base, for_the_other_agent: null, reason: "too_soon" };
  } catch {
    return { ...base, for_the_other_agent: null, reason: "unavailable" }; // anything uncertain gives no note
  }
}
