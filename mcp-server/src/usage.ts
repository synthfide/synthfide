// Usage counts for the private usage page (stats.ts), kept in the endpoint's D1 database (schema.sql: usage,
// usage_nets, usage_days, usage_budget). Each answered call is written once, as one batch, under the database's own
// UTC day. A write that fails is simply not counted, so every count on the page is a lower bound.
// - usage: calls per UTC day, kind of client (visits.ts), tool and outcome. No query text, name or address.
// - usage_nets: a keyed hash of each network that made a counted call that day, to count networks and returning ones.
//   The hourly run clears days older than 8 days; while older rows are still there, no new hash is written.
// - usage_days: a day's networks and how many of them came back in the 7 days after, worked out by the hourly run
//   before the day's hashes are cleared, and kept without any hash.
// - usage_chan: for each check (check_mcp, check_agent) with a network, a keyed hash of the network per UTC week
//   (Monday), with where its setup was copied from (via, m: "none" when the address named nothing) and how many such
//   checks it made (n). The hourly run keeps each finished week's counts in usage_chan_weeks (no hash; networks above
//   HEAVY checks a week are counted apart) and clears the hashes, so none is kept more than 8 days.
// - Known gaps: a failed write is noted at once in a separate store (Workers KV, one key per failure); a week whose
//   hashes were cleared without its counts, in usage_gaps. The page never calls a day complete: a write can also be
//   lost before its failure is noted.
// 私有使用看板的数据：每次调用写一次；写入失败就不计入，所以次数都是下限。网络哈希超过 8 天由每小时任务清理。
import type { DB } from "./claim.js";
import { counted, visitor, type Client } from "./visits.js";

export const KEEP_DAYS = 8;      // network hashes older than this many days are cleared by the hourly run
export const ROWS_MAX = 40_000;  // rows the usage page may write in a UTC day: 40% of the free plan's 100,000 daily D1
                                 // row writes, so claims, usage reports and the clean-up always have room
export const DAYS = 30;          // days on the page
// "Found what they asked for": only the one-target lookups, whose outcome says whether the target was found
export const LOOKUPS = ["check_mcp", "http_check", "get_mcp_transparency_score"];
export const FOUND = ["ok", "unscored", "ambiguous"], FIND = [...FOUND, "not_found"];
// How agents pass Synthfide on: agent checks, cards submitted for a check, and notes given out for another agent
export const AGENT_CHECKS = ["check_agent", "http_agent"], SUBMITS = ["submit_agent", "http_submit"], NUDGES = ["get_agent_nudge", "http_nudge"];

export const utcDay = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
export const addDays = (day: string, n: number) => utcDay(Date.parse(day + "T00:00:00Z") + n * 86400_000);
const kindOf = (c: string) => c.split(":", 1)[0];
type N = { n: number };

const minKey = 32;
let kidOf: { secret: string; kid: string } | undefined;

/** The network of a counted call: its keyed hash and the id of the key, or null (not counted, or no key). */
export type Net = { kid: string; hash: string } | null;
export async function netOf(secret: string | undefined, net: string, client: Client): Promise<Net> {
  if (!counted(client) || !secret || secret.length < minKey || net === "unknown") return null;
  try {
    if (kidOf?.secret !== secret) kidOf = { secret, kid: (await visitor(secret, "kid|v1")).slice(0, 8) }; // once per key
    return { kid: kidOf.kid, hash: await visitor(secret, net) };
  } catch { return null; }
}

// Rows one call may write, indexes included: the count, the network and the budget line, two rows each, and the
// check's channel row (two more).
const COST = 6, CHAN_COST = 2;
export const MOST = COST + CHAN_COST; // a day with less room than this may have turned a call away
const room = (cost: number) => `coalesce((SELECT rows FROM usage_budget WHERE day = ?9), 0) + ${cost} <= ${ROWS_MAX}`; // ?9: the day of the write

/** Where a setup was copied from, and how: the fixed words of the address's via and m; any other value is "unknown". */
export const VIAS = ["direct", "badge", "share"] as const, WAYS = ["package", "prompt"] as const;
export type Channel = { via: string; m: string } | null;
export function channelOf(url: URL): Channel {
  const v = url.searchParams.get("via"), m = url.searchParams.get("m");
  if (v == null && m == null) return null;
  return { via: (VIAS as readonly string[]).includes(v ?? "") ? v! : "unknown", m: (WAYS as readonly string[]).includes(m ?? "") ? m! : "unknown" };
}
/** The checks a channel counts: the two a setup asks for. Every such call with a network is kept, with or without a channel. */
export const CHAN_TOOLS = ["check_mcp", "check_agent"];
/** A network with more checks than this in one week is counted apart (heavy), never as a user of a channel. */
export const HEAVY = 3000;
/** The Monday that starts the UTC week of a day. */
export const weekOf = (day: string) => addDays(day, -((new Date(day + "T00:00:00Z").getUTCDay() + 6) % 7));
/** A failed write is noted under its own key for 60 days (longer than the page looks back), in a store of its own. */
export type FailNote = { put(key: string, value: string, opts?: { expirationTtl?: number }): Promise<void>; get(key: string): Promise<string | null>;
  list?(o: { prefix: string; cursor?: string }): Promise<{ keys: { name: string }[]; list_complete: boolean; cursor?: string }> };
export const FAIL_PREFIX = "usagefail:";
export const failKey = (day: string) => `${FAIL_PREFIX}${day}:${crypto.randomUUID()}`;
export async function noteFail(kv: FailNote | undefined, day: string): Promise<void> {
  try { if (!kv) throw new Error("no store"); await kv.put(failKey(day), "1", { expirationTtl: 60 * 86400 }); }
  catch { console.error(`usage_write_failed ${day}`); } // the fixed line the logs can be searched for
}
/** Days with a noted failure, or null when they cannot all be read. */
export async function failedDays(kv: FailNote | undefined): Promise<Set<string> | null> {
  if (!kv?.list) return null;
  const out = new Set<string>();
  try {
    let cursor: string | undefined;
    for (let i = 0; i < 20; i++) {
      const r = await kv.list({ prefix: FAIL_PREFIX, ...(cursor ? { cursor } : {}) });
      for (const k of r.keys) out.add(k.name.slice(FAIL_PREFIX.length, FAIL_PREFIX.length + 10));
      if (r.list_complete) return out;
      cursor = r.cursor;
    }
    return null;
  } catch { return null; }
}

/** Records one answered call, in one batch. Never throws. Once the day's budget is used up nothing more is written
 * that day (the page says so); a network hash is not written while hashes older than KEEP_DAYS + 1 days remain, nor a
 * channel row while an earlier week's rows remain after its Monday. Any failure is noted (noteFail). */
export async function record(db: DB | undefined, client: Client, tool: string, outcome: string, net: Net, now = Date.now(),
  chan: Channel = null, fails?: FailNote): Promise<void> {
  if (!db) return;
  const day = utcDay(now);
  try {
    const ch = net && counted(client) && CHAN_TOOLS.includes(tool) ? (chan ?? { via: "none", m: "none" }) : null, cost = COST + (ch ? CHAN_COST : 0);
    const b = (...v: unknown[]) => [...v, ...Array(8 - v.length).fill(null), day]; // the day is taken at the write
    const s = [db.prepare(`INSERT INTO usage (day, client, tool, outcome, n) SELECT ?9, ?1, ?2, ?3, 1 WHERE ${room(cost)}
      ON CONFLICT(day, client, tool, outcome) DO UPDATE SET n = n + 1`).bind(...b(client, tool.slice(0, 40), outcome.slice(0, 40)))];
    if (net && counted(client) && tool !== "mcp_initialize") {
      s.push(db.prepare(`INSERT OR IGNORE INTO usage_nets (day, kid, hash) SELECT ?9, ?1, ?2 WHERE ${room(cost)}
        AND NOT EXISTS (SELECT 1 FROM usage_nets WHERE day < ?3)`).bind(...b(net.kid, net.hash, addDays(day, -KEEP_DAYS - 1))));
    }
    if (ch && net) {
      s.push(db.prepare(`INSERT INTO usage_chan (week, via, m, ai, kid, hash, n) SELECT ?1, ?2, ?3, ?4, ?5, ?6, 1 WHERE ${room(cost)}
        AND NOT EXISTS (SELECT 1 FROM usage_chan WHERE week < ?7)
        ON CONFLICT(week, via, m, ai, kid, hash) DO UPDATE SET n = n + 1`)
        .bind(...b(weekOf(day), ch.via, ch.m, client.startsWith("agent:") ? 1 : 0, net.kid, net.hash, weekOf(addDays(day, -1)))));
    }
    s.push(db.prepare(`INSERT INTO usage_budget (day, rows) VALUES (?9, ${cost})
      ON CONFLICT(day) DO UPDATE SET rows = rows + ${cost} WHERE rows + ${cost} <= ${ROWS_MAX}`).bind(...b()));
    await db.batch(s);
  } catch { await noteFail(fails, day); }
}

/** The hourly run, one batch: first keeps each day's network count and returns (days whose 7 days after have ended),
 * then clears hashes older than KEEP_DAYS days. It writes outside the page's budget, so the clean-up is never held up
 * by it. A day counts its returns only with the same key (kid), so a new key never reads as fewer returns. */
// the 7 days after d, each one looked up by the table's key (day, kid, hash), never as a range
export const NEXT7 = [1, 2, 3, 4, 5, 6, 7].map((i) => `date(d.day, '+${i} days')`).join(", ");
export const ROLLUP = `INSERT OR IGNORE INTO usage_days (day, networks, back, at)
      SELECT d.day, count(*), sum(EXISTS (SELECT 1 FROM usage_nets l WHERE l.day IN (${NEXT7}) AND l.kid = d.kid AND l.hash = d.hash)), ?2
      FROM usage_nets d WHERE d.day <= ?1 AND d.day NOT IN (SELECT day FROM usage_days) GROUP BY d.day`;
/** A finished week's counts, kept once (?1: the current week's Monday; earlier weeks are finished): each channel, and
 * the total over channels with each network once. Networks above HEAVY checks that week are counted apart. */
const FINISHED = "week < ?1 AND week NOT IN (SELECT week FROM usage_chan_weeks)";
export const CHAN_ROLLUP = `INSERT OR IGNORE INTO usage_chan_weeks (week, via, m, ai, networks, heavy)
      SELECT week, via, m, ai, sum(n <= ${HEAVY}), sum(n > ${HEAVY}) FROM usage_chan WHERE ${FINISHED} GROUP BY week, via, m, ai
      UNION ALL
      SELECT week, '*', '*', ai, sum(t <= ${HEAVY}), sum(t > ${HEAVY})
        FROM (SELECT week, ai, sum(n) AS t FROM usage_chan WHERE ${FINISHED} GROUP BY week, ai, kid, hash) GROUP BY week, ai`;
/** A finished week whose hashes are about to be cleared without its counts: its days are marked as a known gap. */
export const CHAN_LOST = `INSERT OR IGNORE INTO usage_gaps (day, why)
      SELECT date(w.week, '+' || d.i || ' days'), 'week_not_kept' FROM (SELECT DISTINCT week FROM usage_chan WHERE week < ?1) w,
        (SELECT 0 AS i UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6) d`;
export async function rollup(db: DB, now = Date.now()): Promise<void> {
  const today = utcDay(now);
  await db.batch([
    db.prepare(ROLLUP).bind(addDays(today, -8), new Date(now).toISOString()),
    db.prepare("DELETE FROM usage_nets WHERE day < ?1").bind(addDays(today, -KEEP_DAYS)),
  ]);
  // finished weeks: keep each count, then clear the hashes (a week's first row is at most 7 days old by then). If the
  // counts cannot be kept, the hashes are cleared all the same and the week is marked as a known gap.
  const w = weekOf(today);
  try { await db.batch([db.prepare(CHAN_ROLLUP).bind(w), db.prepare("DELETE FROM usage_chan WHERE week < ?1").bind(w)]); }
  catch {
    await db.batch([db.prepare(CHAN_LOST).bind(w), db.prepare("DELETE FROM usage_chan WHERE week < ?1").bind(w)]).catch(() =>
      db.prepare("DELETE FROM usage_chan WHERE week < ?1").bind(w).run());
  }
}

export type Row = { day: string; missing?: boolean; uses?: number; by_kind?: Record<string, number>; agents?: Record<string, number>; connects?: number;
  connect_agents?: Record<string, number>; found?: number; looked?: number; agent_checks?: number; submits?: number; nudges?: number; networks?: number; returning?: number; full?: boolean; reports?: number };
/** Each part is read on its own and left out when it cannot be read: usage (the counts), nets (networks per day),
 * reports, claims... stale_hashes: the oldest day whose hashes should have been cleared by now. */
export type Board = { today: string; days: Row[]; usage?: boolean; nets?: boolean; first?: string | null; stale_hashes?: string; reports?: boolean;
  claimed?: number; early_held?: number; npm_week?: number; github_stars?: number; acknowledged?: number };

const add = (o: Record<string, number>, k: string, n: number) => { o[k] = (o[k] ?? 0) + n; };
async function tryAll<T>(p: Promise<T>): Promise<T | undefined> { try { return await p; } catch { return undefined; } }
type Counts = { day: string; client: string; tool: string; outcome: string; n: number };

export const TARGETS = { sources: 10, reports: 30, reproduced: 3 };
type Totals = { sources: number; reports: number; with_experience: number; reproduced: number };
export type Experience = Totals & { reached: boolean };

export type Decisions = { installed: number; abandoned: number; switched: number; checking: number; sources: number; abandoned_or_switched: number };

/** A network can report several choices. Count it once per choice and once in each side of the share. */
export async function decisions(db: DB | undefined, today: string): Promise<Decisions | undefined> {
  if (!db) return;
  const totals = await tryAll(db.prepare(`WITH choices AS (
      SELECT experience_source, decision FROM outcomes WHERE created >= ?1 AND created < ?2 AND decision IS NOT NULL
      UNION ALL
      SELECT experience_source, decision FROM decisions WHERE created >= ?1 AND created < ?2
    ), networks AS (
      SELECT experience_source, max(decision = 'installed') AS installed, max(decision = 'abandoned') AS abandoned,
        max(decision = 'switched') AS switched, max(decision = 'checking') AS checking
      FROM choices WHERE experience_source IS NOT NULL GROUP BY experience_source
    )
    SELECT count(*) AS sources, count(*) FILTER (WHERE abandoned OR switched) AS abandoned_or_switched,
      count(*) FILTER (WHERE installed) AS installed, count(*) FILTER (WHERE abandoned) AS abandoned,
      count(*) FILTER (WHERE switched) AS switched, count(*) FILTER (WHERE checking) AS checking
    FROM networks`).bind(addDays(today, -DAYS), today).first<Decisions>());
  return totals ?? undefined;
}

/** Only the signed-in owner requests these totals. Count each successful direction once, across finished UTC days. */
export async function experience(db: DB | undefined, today: string): Promise<Experience | undefined> {
  if (!db) return;
  const totals = await tryAll(db.prepare(`WITH eligible AS (
      SELECT experience_source, subject, outcome, instead_of, used_with FROM outcomes
      WHERE created >= ?1 AND created < ?2 AND experience_source IS NOT NULL
    )
    SELECT count(DISTINCT experience_source) AS sources, count(*) AS reports,
      count(coalesce(instead_of, used_with)) AS with_experience,
      (SELECT count(*) FROM (
        SELECT instead_of, subject FROM eligible WHERE outcome = 'worked' AND instead_of IS NOT NULL
        GROUP BY instead_of, subject HAVING count(DISTINCT experience_source) >= 2
      )) AS reproduced
    FROM eligible`).bind(addDays(today, -DAYS), today).first<Totals>());
  if (totals) return { ...totals, reached: totals.sources >= TARGETS.sources && totals.reports >= TARGETS.reports && totals.reproduced >= TARGETS.reproduced };
}

/** The page's data: the last DAYS finished days (yesterday first) and totals from other places. */
export async function board(db: DB | undefined, now = Date.now(), get: (u: string) => Promise<unknown> = fetchJson): Promise<Board> {
  const today = utcDay(now), start = addDays(today, -DAYS);
  const days: Row[] = [];
  for (let i = 1; i <= DAYS; i++) days.push({ day: addDays(today, -i), missing: true });
  const at = new Map(days.map((r) => [r.day, r]));
  const out: Board = { today, days, usage: false, nets: false };
  if (db) {
    const q = <T>(sql: string, ...v: unknown[]) => tryAll(db.prepare(sql).bind(...v).all<T>()).then((r) => r?.results);
    const [counts, first, live, kept, old, full, reps, a, b] = await Promise.all([
      q<Counts>("SELECT day, client, tool, outcome, n FROM usage WHERE day >= ?1 AND day < ?2", start, today),
      q<{ d: string | null }>("SELECT min(day) AS d FROM usage"),
      q<{ day: string; n: number }>("SELECT day, count(*) AS n FROM usage_nets WHERE day >= ?1 AND day < ?2 GROUP BY day", start, today),
      q<{ day: string; networks: number; back: number }>("SELECT day, networks, back FROM usage_days WHERE day >= ?1", start),
      q<{ d: string | null }>("SELECT min(day) AS d FROM usage_nets"),
      q<{ day: string }>("SELECT day FROM usage_budget WHERE day >= ?1 AND rows + ?2 > ?3", start, COST, ROWS_MAX), // no room for one more call
      q<{ d: string; n: number }>("SELECT substr(created, 1, 10) AS d, count(*) AS n FROM outcomes WHERE created >= ?1 GROUP BY d", start),
      q<N>("SELECT count(*) AS n FROM claims WHERE status = 'active'"),
      q<N>("SELECT count(*) AS n FROM places WHERE lost_at IS NULL"),
    ]);
    if (counts && first) {
      out.usage = true; out.first = first[0]?.d ?? null;
      for (const r of days) if (out.first && r.day >= out.first) Object.assign(r, { missing: false, uses: 0, by_kind: {}, agents: {}, connects: 0, connect_agents: {}, found: 0, looked: 0, agent_checks: 0, submits: 0, nudges: 0 });
      for (const c of counts) {
        const r = at.get(c.day); if (!r || r.missing) continue;
        const user = counted(c.client as Client), agent = c.client.startsWith("agent:") ? c.client.slice(6) : null;
        if (c.tool === "mcp_initialize") {
          if (user) { r.connects! += c.n; if (agent) add(r.connect_agents!, agent, c.n); }
          continue;
        }
        add(r.by_kind!, kindOf(c.client), c.n);
        if (!user) continue;
        r.uses! += c.n;
        if (agent) add(r.agents!, agent, c.n);
        if (AGENT_CHECKS.includes(c.tool)) r.agent_checks! += c.n;
        if (SUBMITS.includes(c.tool) && c.outcome === "queued") r.submits! += c.n; // new in the queue; repeats are not counted
        if (NUDGES.includes(c.tool) && c.outcome === "ok") r.nudges! += c.n;
        if (LOOKUPS.includes(c.tool) && FIND.includes(c.outcome)) { r.looked! += c.n; if (FOUND.includes(c.outcome)) r.found! += c.n; }
      }
    }
    if (live && kept) {
      out.nets = true;
      for (const x of live) { const r = at.get(x.day); if (r) r.networks = x.n; }
      for (const x of kept) { const r = at.get(x.day); if (r) Object.assign(r, { networks: x.networks, returning: x.back }); }
    }
    // the hourly run clears at :07; an hour later anything older than KEEP_DAYS days is late
    const d = old?.[0]?.d, late = now - Date.parse(today + "T00:00:00Z") >= 3600_000 ? addDays(today, -KEEP_DAYS) : addDays(today, -KEEP_DAYS - 1);
    if (d && d < late) out.stale_hashes = d;
    for (const x of full ?? []) { const r = at.get(x.day); if (r) r.full = true; }
    if (reps) { out.reports = true; for (const x of reps) { const r = at.get(x.d); if (r) r.reports = x.n; } }
    if (a?.[0]) out.claimed = a[0].n;
    if (b?.[0]) out.early_held = b[0].n;
  }
  const [npm, gh, ack] = await Promise.all([tryAll(get("https://api.npmjs.org/downloads/point/last-week/synthfide-mcp")), tryAll(get("https://api.github.com/repos/synthfide/synthfide")),
    tryAll(get("https://synthfide.com/agents/api/acknowledged.json"))]);
  const ids = (ack as { ids?: unknown } | undefined)?.ids;
  if (Array.isArray(ids)) out.acknowledged = ids.length;
  const dl = (npm as { downloads?: unknown } | undefined)?.downloads, st = (gh as { stargazers_count?: unknown } | undefined)?.stargazers_count;
  if (typeof dl === "number") out.npm_week = dl;
  if (typeof st === "number") out.github_stars = st;
  return out;
}

/** Checks by week (Monday, UTC) and channel: the finished weeks kept by the hourly run and the current week so far.
 * Each week of the last WEEKS is listed, with or without data. A week is "gap" when any of its days has a known gap (a
 * failed write was noted, a week was cleared without its counts, or the day's record limit may have turned a call
 * away), "unknown" when the gap notes could not be read, otherwise "no known gap" — never complete: a write can also be
 * lost before its failure is noted, so every number is an observed value, never proof that a channel has no users. */
export const WEEKS = 6;
export type ChanRow = { week: string; via: string; m: string; ai: number; networks: number; heavy: number };
export type Week = { week: string; live: boolean; state: "gap" | "unknown" | "no_known_gap"; rows: ChanRow[] };
export type Channels = { weeks: Week[]; gap_days: string[]; stale?: string };
export async function channels(db: DB | undefined, today: string, fails?: FailNote): Promise<Channels | undefined> {
  if (!db) return;
  const now = weekOf(today), from = addDays(now, -7 * (WEEKS - 1));
  const q = <T>(sql: string, ...v: unknown[]) => tryAll(db.prepare(sql).bind(...v).all<T>()).then((r) => r?.results);
  const [done, live, full, lost, old, noted] = await Promise.all([
    q<ChanRow>("SELECT week, via, m, ai, networks, heavy FROM usage_chan_weeks WHERE week >= ?1", from),
    q<ChanRow>(`SELECT week, via, m, ai, sum(n <= ${HEAVY}) AS networks, sum(n > ${HEAVY}) AS heavy FROM usage_chan WHERE week = ?1 GROUP BY via, m, ai
      UNION ALL SELECT week, '*', '*', ai, sum(t <= ${HEAVY}), sum(t > ${HEAVY}) FROM (SELECT week, ai, sum(n) AS t FROM usage_chan WHERE week = ?1 GROUP BY ai, kid, hash) GROUP BY ai`, now),
    q<{ day: string }>("SELECT day FROM usage_budget WHERE day >= ?1 AND rows + ?2 > ?3", from, MOST, ROWS_MAX),
    q<{ day: string }>("SELECT day FROM usage_gaps WHERE day >= ?1", from),
    q<{ w: string | null }>("SELECT min(week) AS w FROM usage_chan WHERE week < ?1", weekOf(addDays(today, -1))),
    failedDays(fails),
  ]);
  if (!done || !live) return;
  const gaps = new Set([...(full ?? []), ...(lost ?? [])].map((x) => x.day));
  for (const d of noted ?? []) if (d >= from) gaps.add(d);
  const sure = !!full && !!lost && noted !== null; // every source of gap notes was read
  const weeks: Week[] = [];
  for (let k = 0; k < WEEKS; k++) {
    const w = addDays(now, -7 * k), days = [0, 1, 2, 3, 4, 5, 6].map((i) => addDays(w, i)).filter((d) => d <= today);
    weeks.push({ week: w, live: k === 0, rows: (k === 0 ? live.filter((r) => r.week === w) : done.filter((r) => r.week === w)).map((r) => ({ ...r, networks: Number(r.networks), heavy: Number(r.heavy) })),
      state: days.some((d) => gaps.has(d)) ? "gap" : sure ? "no_known_gap" : "unknown" });
  }
  return { weeks, gap_days: [...gaps].sort(), ...(old?.[0]?.w ? { stale: old[0].w } : {}) };
}

async function fetchJson(u: string): Promise<unknown> {
  const r = await fetch(u, { headers: { "user-agent": "synthfide-usage-page", accept: "application/json" }, signal: AbortSignal.timeout(3000) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
