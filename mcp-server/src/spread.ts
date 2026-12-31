// Adding agents to the check queue, with nothing kept that is not needed:
// - submit: a card address anyone can put in the check queue (submit_agent, POST /agents/submit).
import { agentId, agentIds, canonicalCard, type AgentProfile } from "./agents.js";
import { unsafeReason } from "./reach.js";
import type { DB } from "./claim.js";
import type { Lang } from "./data.js";

const enc = new TextEncoder();
const keys = new Map<string, Promise<CryptoKey>>();
/** A keyed hash of a value under one purpose; the secret never leaves the Worker. */
export async function keyed(secret: string, purpose: string, value: string): Promise<string> {
  let k = keys.get(secret);
  if (!k) {
    k = crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    keys.set(secret, k);
  }
  const s = new Uint8Array(await crypto.subtle.sign("HMAC", await k, enc.encode(`${purpose}|v1|${value}`)));
  return [...s].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const day = (t: number) => new Date(t).toISOString().slice(0, 10);
const WELL_KNOWN = ["/.well-known/agent-card.json", "/.well-known/agent.json"];

// ------------------------------------------------------------------ submit
export const NET_PER_DAY = 20,
  SITE_PER_DAY = 20,
  KEEP_SUBMISSIONS_DAYS = 30,
  QUEUE_PER_DAY = 2000;
export interface SubmitDeps {
  db: DB;
  secret: string;
  registrable(host: string): Promise<string | null>;
  profile(id: string): Promise<AgentProfile | null>;
}
type Msg = { en: string; zh: string };
export type SubmitResult =
  | { status: "queued" | "already_queued" | "already_listed"; agent_id: string; message: Msg; profile?: string }
  | { error: "not_a_card" | "taken" | "too_many" | "unavailable"; message: Msg };

const M = {
  not_a_card: {
    en: "Give the https address of the agent's card: its /.well-known/agent-card.json, or another address ending in .json, with no query.",
    zh: "请给出智能体名片的 https 地址：它的 /.well-known/agent-card.json，或其他以 .json 结尾、不带查询参数的地址。",
  },
  taken: {
    en: "This website already has another card in the check. Its profile stays as it is.",
    zh: "这个网站已经有另一张名片在检查中，原档案不受影响。",
  },
  too_many: {
    en: "Too many new addresses today from your network or for this website. Try again tomorrow.",
    zh: "今天来自你所在网络或这个网站的新地址太多了，请明天再试。",
  },
  unavailable: { en: "Submitting is not available right now. Try again later.", zh: "暂时无法提交，请稍后再试。" },
  queued: {
    en: "Added to the check queue. Once it is checked, its address is checked publicly and may get a public profile.",
    zh: "已加入检查队列。检查时会公开检查这个地址，并可能生成公开档案。",
  },
  already_queued: { en: "Already in the check queue.", zh: "已经在检查队列里了。" },
  already_listed: { en: "It already has a public profile.", zh: "它已经有公开档案了。" },
};

/** The canonical address when it looks like an agent card we may fetch: https, port 443, a public host name, no
 *  user, query or fragment, a well-known card path or a path ending in .json, and an address that may be shown. */
export function cardAddress(url: string): string | null {
  const c = canonicalCard(url);
  if (!c || unsafeReason(url) !== null || unsafeReason(c) !== null) return null;
  const rest = c.slice(8),
    p = rest.includes("/") ? rest.slice(rest.indexOf("/")) : "";
  return WELL_KNOWN.includes(p) || /\.json$/i.test(p) ? c : null;
}

export async function submitAgent(d: SubmitDeps, url: string, net: string, now = Date.now()): Promise<SubmitResult> {
  const c = cardAddress(url.trim());
  const id = c ? agentId(c) : null;
  if (!c || !id) return { error: "not_a_card", message: M.not_a_card };
  try {
    const p = await d.profile(id);
    if (p) {
      const same = canonicalCard(p.url) === c || (typeof p.url_hash === "string" && p.url_hash === (await sha256(c)));
      return same
        ? { status: "already_listed", agent_id: id, message: M.already_listed, profile: p.page }
        : { error: "taken", message: M.taken };
    }
    const q = await d.db
      .prepare("SELECT url, status FROM agent_queue WHERE id = ?1")
      .bind(id)
      .all<{ url: string; status: string }>();
    if (q.results.some((r) => r.url !== c && r.status !== "failed")) return { error: "taken", message: M.taken };
    const today = day(now),
      nh = await keyed(d.secret, "submit", net);
    const mine = q.results.find((r) => r.url === c);
    if (mine && mine.status !== "failed") {
      // known: one more network that asked for it, counted once a day
      await d.db
        .prepare("INSERT OR IGNORE INTO agent_submissions (url, net, day) VALUES (?1, ?2, ?3)")
        .bind(c, nh, today)
        .run();
      return { status: "already_queued", agent_id: id, message: M.already_queued };
    }
    const host = c.slice(8).split("/")[0];
    const site = await d.registrable(host);
    if (!site) return { error: "unavailable", message: M.unavailable }; // without the site, its daily limit cannot be kept
    const at = new Date(now).toISOString().slice(0, 19) + "Z";
    // One statement decides and writes, so two requests at once can never both pass a limit or share an id: the id is
    // free (or held only by addresses that failed), and the site and the network are under today's limits. A failed
    // address may be queued again.
    const got = (await d.db.batch([
      d.db
        .prepare(
          `INSERT INTO agent_queue (url, id, site, first_at, status) SELECT ?1, ?2, ?3, ?4, 'queued'
        WHERE NOT EXISTS (SELECT 1 FROM agent_queue WHERE id = ?2 AND url <> ?1 AND status <> 'failed')
        AND (SELECT COUNT(*) FROM agent_queue WHERE site = ?3 AND substr(first_at, 1, 10) = ?5) < ${SITE_PER_DAY}
        AND (SELECT COUNT(*) FROM agent_submissions WHERE net = ?6 AND day = ?5 AND first = 1) < ${NET_PER_DAY}
        ON CONFLICT(url) DO UPDATE SET status = 'queued', site = excluded.site, first_at = excluded.first_at, tries = 0, next_at = NULL WHERE agent_queue.status = 'failed'`,
        )
        .bind(c, id, site, at, today, nh),
      // changes(): rows the statement above wrote, so only the request that queued the address counts it as its own
      d.db
        .prepare(
          `INSERT INTO agent_submissions (url, net, day, first) SELECT ?1, ?2, ?3, 1 WHERE changes() > 0
        ON CONFLICT(url, net, day) DO UPDATE SET first = 1`,
        )
        .bind(c, nh, today),
    ])) as { meta?: { changes?: number }; changes?: number }[];
    if (!((got[0]?.meta?.changes ?? got[0]?.changes ?? 0) > 0)) {
      const held = await d.db
        .prepare("SELECT 1 AS x FROM agent_queue WHERE id = ?1 AND url <> ?2 AND status <> 'failed'")
        .bind(id, c)
        .first();
      return held ? { error: "taken", message: M.taken } : { error: "too_many", message: M.too_many };
    }
    return { status: "queued", agent_id: id, message: M.queued };
  } catch {
    return { error: "unavailable", message: M.unavailable };
  }
}

async function sha256(s: string): Promise<string> {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)))]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

/** The queue for the daily scan: addresses still to check, most networks first, at most QUEUE_PER_DAY. */
export const RETRIES = 3;
export async function queueToScan(db: DB, now = Date.now()): Promise<string[]> {
  const r = await db
    .prepare(
      `SELECT q.url AS url FROM agent_queue q LEFT JOIN agent_submissions s ON s.url = q.url
    WHERE q.status = 'queued' AND (q.next_at IS NULL OR q.next_at <= ?2) GROUP BY q.url
    ORDER BY COUNT(DISTINCT s.net) DESC, q.first_at, q.url LIMIT ?1`,
    )
    .bind(QUEUE_PER_DAY, new Date(now).toISOString())
    .all<{ url: string }>();
  return r.results.map((x) => x.url);
}
/** What the scan found: "done" (a card was read) or "failed" (not a card) leave the queue; "retry" (a card read before
 *  that could not be read now) is read again after 1, 2 then 4 days; one more retry after those fails. A requeued
 *  address starts again. */
export async function queueDone(db: DB, results: { url: string; status: string }[], now = Date.now()): Promise<number> {
  const ok = results
    .filter((r) => typeof r?.url === "string" && ["done", "failed", "retry"].includes(r.status))
    .slice(0, QUEUE_PER_DAY);
  if (!ok.length) return 0;
  const at = (days: number) => new Date(now + days * 86_400_000).toISOString();
  await db.batch(
    ok.map((r) =>
      r.status === "retry"
        ? db
            .prepare(
              `UPDATE agent_queue SET tries = tries + 1, status = CASE WHEN tries + 1 > ${RETRIES} THEN 'failed' ELSE 'queued' END,
        next_at = CASE tries WHEN 0 THEN ?2 WHEN 1 THEN ?3 ELSE ?4 END WHERE url = ?1 AND status = 'queued'`,
            )
            .bind(r.url, at(1), at(2), at(4))
        : db.prepare("UPDATE agent_queue SET status = ?2 WHERE url = ?1 AND status = 'queued'").bind(r.url, r.status),
    ),
  );
  return ok.length;
}
/** Hourly: network hashes of submissions are kept 30 days. */
export async function purgeSubmissions(db: DB, now = Date.now()): Promise<void> {
  // a row of day D goes at the first hourly run of D + 29 (UTC), so none is kept 30 days
  await db
    .prepare("DELETE FROM agent_submissions WHERE day <= ?1")
    .bind(day(now - (KEEP_SUBMISSIONS_DAYS - 1) * 86_400_000))
    .run();
}

// ------------------------------------------------------------------ notes that are no longer given out
/** Notes for another agent are no longer offered. What earlier claims left (a keyed hash and times) goes 180 days after the latest claim. */
export const KEEP_NOTES_S = 15_552_000;
export async function purgeNudges(db: DB, nowS: number): Promise<void> {
  await db.prepare("DELETE FROM nudges WHERE ?1 - last_claimed_at >= ?2").bind(nowS, KEEP_NOTES_S).run();
}
/** What POST /agent/nudge answers, so that synthfide-mcp 0.8.0 and earlier say plainly that there is no note. */
export const NO_NOTE = {
  for_the_other_agent: null,
  forward_rules: "",
  reason: "not_needed",
  privacy: "",
  message: "Notes for other agents are no longer offered. / 不再提供转交给其他智能体的说明。",
};
