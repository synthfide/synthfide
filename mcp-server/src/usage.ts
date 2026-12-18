// Real-use counts for the private usage page (stats.ts), kept in the endpoint's D1 database (schema.sql: usage,
// usage_nets, usage_gaps, usage_days). Each call is written once, right after it is answered, as one atomic batch:
// nothing is held in memory between requests and nothing is merged or written again later.
// - usage: calls per UTC day, kind of client (visits.ts), tool and outcome. No query text, name or address.
// - usage_nets: a keyed hash of each network that made a counted call that day, to count networks and returning ones.
//   Deleted by the hourly run once a day is 8 days old, so no hash is kept 9 days.
// - usage_gaps: counted calls whose network could not be hashed that day (the day's network count is then incomplete).
// - usage_days: networks and returning networks of a finished day, worked out once by the hourly run, never rewritten.
// 私有使用看板的数据：每次调用在回答后立即作为一个原子批次写入 D1，内存里不留任何东西；网络哈希满 8 天即由每小时任务删除。
import type { DB } from "./claim.js";
import { counted, visitor, type Client } from "./visits.js";

export const RETURN_DAYS = 7;   // a network "came back" when it also made a counted call in the 7 days before
export const KEEP_DAYS = 8;     // network hashes of a day are deleted at the first hourly run once the day is 8 days old
export const DAY_MAX = 15_000;  // calls written in a UTC day, all isolates together (checked every CHECK_EVERY writes)
export const CHECK_EVERY = 500; // so the usage page uses at most about half of the free plan's 100,000 daily D1 row writes
export const DAYS = 30;         // days on the page
export const FIND = ["ok", "unscored", "ambiguous", "not_found"]; // outcomes of a lookup that ran

export const utcDay = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
const addDays = (day: string, n: number) => utcDay(Date.parse(day + "T00:00:00Z") + n * 86400_000);
const kindOf = (c: string) => c.split(":", 1)[0];
type N = { n: number };

// Per isolate: this UTC day's writes (the budget day only moves forward), and calls whose write failed, by the day
// they belong to, noted with the next write that goes through (counts only: no network is kept).
let budget = { day: "", n: 0, full: false };
let lost: Record<string, number> = {};
const minKey = 32;
let kidOf: { secret: string; kid: string } | undefined;

/** The network part of a counted call: its hash and the key id it was made with, or a gap when it cannot be made. */
export type Net = { kid: string; hash: string } | "gap" | null;
export async function netOf(secret: string | undefined, net: string, client: Client): Promise<Net> {
  if (!counted(client)) return null;
  if (!secret || secret.length < minKey || net === "unknown") return "gap";
  try {
    if (kidOf?.secret !== secret) kidOf = { secret, kid: (await visitor(secret, "kid|v1")).slice(0, 8) }; // the key's id, once per key
    return { kid: kidOf.kid, hash: await visitor(secret, net) };
  } catch { return "gap"; }
}

/** Whether today's budget has room: every CHECK_EVERY writes the day's total is read back, so all isolates together
 * stop near DAY_MAX. Never throws. */
async function room(db: DB): Promise<boolean> {
  const today = utcDay();
  if (today > budget.day) budget = { day: today, n: 0, full: false };
  if (budget.full) return false;
  if (budget.n++ % CHECK_EVERY === 0) {
    try {
      const t = await db.prepare("SELECT coalesce(sum(n), 0) AS n FROM usage WHERE day = ?1").bind(today).first<N>();
      if ((t?.n ?? 0) >= DAY_MAX) budget.full = true;
    } catch { /* the write below fails too, and is noted as lost */ }
  }
  return !budget.full;
}

/** Records one answered call under the day it arrived, in one atomic batch with its network. Never throws. A call
 * whose write fails is noted as lost with the next write that goes through, and its day is then marked incomplete. */
export async function record(db: DB | undefined, day: string, client: Client, tool: string, outcome: string, net: Net): Promise<void> {
  if (!db || !(await room(db))) return;
  const s = [db.prepare("INSERT INTO usage (day, client, tool, outcome, n) VALUES (?1, ?2, ?3, ?4, 1) ON CONFLICT(day, client, tool, outcome) DO UPDATE SET n = n + 1")
    .bind(day, client, tool.slice(0, 40), outcome.slice(0, 40))];
  const partial = (d: string) => db.prepare("UPDATE usage_days SET partial = 1 WHERE day = ?1 AND partial = 0").bind(d);
  if (tool !== "mcp_initialize" && net === "gap") { // a connection alone never counts a network, nor a missing one
    s.push(db.prepare("INSERT INTO usage_gaps (day, nets) VALUES (?1, 1) ON CONFLICT(day) DO UPDATE SET nets = nets + 1").bind(day), partial(day));
  } else if (tool !== "mcp_initialize" && net && net !== "gap") {
    // a network that arrives after its day was worked out marks the day incomplete (its numbers stay as they were)
    s.push(db.prepare("UPDATE usage_days SET partial = 1 WHERE day = ?1 AND partial = 0 AND NOT EXISTS (SELECT 1 FROM usage_nets WHERE day = ?1 AND kid = ?2 AND hash = ?3)").bind(day, net.kid, net.hash),
      db.prepare("INSERT OR IGNORE INTO usage_nets (day, kid, hash) VALUES (?1, ?2, ?3)").bind(day, net.kid, net.hash));
  }
  const noted = lost;
  for (const [d, n] of Object.entries(noted)) {
    s.push(db.prepare("INSERT INTO usage_gaps (day, lost) VALUES (?1, ?2) ON CONFLICT(day) DO UPDATE SET lost = lost + ?2").bind(d, n), partial(d));
  }
  lost = {};
  try { await db.batch(s); } catch {
    for (const [d, n] of Object.entries(noted)) lost[d] = (lost[d] ?? 0) + n;
    lost[day] = (lost[day] ?? 0) + 1;
  }
}
export const _reset = () => { budget = { day: "", n: 0, full: false }; lost = {}; }; // for tests
export const _lost = () => lost;

/** The hourly run: works out each finished day of the last week that has no result yet, then deletes old hashes. */
export async function rollup(db: DB, now = Date.now()): Promise<void> {
  const today = utcDay(now), cut = addDays(today, -KEEP_DAYS + 1);
  try { await settle(db, today, new Date(now).toISOString()); } finally { // old hashes go even when working out a day fails
    await db.batch([db.prepare("DELETE FROM usage_nets WHERE day < ?1").bind(cut),
      db.prepare("INSERT INTO usage_meta (k, v) VALUES ('purged_before', ?1) ON CONFLICT(k) DO UPDATE SET v = max(v, excluded.v)").bind(cut)]);
  }
}
async function settle(db: DB, today: string, at: string): Promise<void> {
  const done = new Set((await db.prepare("SELECT day FROM usage_days WHERE day >= ?1").bind(addDays(today, -RETURN_DAYS)).all<{ day: string }>()).results.map((r) => r.day));
  for (let i = RETURN_DAYS; i >= 1; i--) {
    const day = addDays(today, -i);
    if (done.has(day)) continue;
    // one statement, so every number comes from the same state of the database. Incomplete when the 7 days before
    // were not all recorded and still kept, a network could not be hashed or a write was lost, or the key changed.
    await db.prepare(`INSERT OR IGNORE INTO usage_days (day, networks, back, partial, at)
      SELECT ?1, CASE WHEN n = 0 AND g > 0 THEN NULL ELSE n END, CASE WHEN n = 0 AND g > 0 THEN NULL ELSE b END,
        CASE WHEN ?2 < f OR (p IS NOT NULL AND ?2 < p) OR g > 0 OR l > 0 OR k > 1 THEN 1 ELSE 0 END, ?3
      FROM (SELECT
        (SELECT count(*) FROM usage_nets WHERE day = ?1) AS n,
        (SELECT count(*) FROM (SELECT kid, hash FROM usage_nets WHERE day = ?1 INTERSECT SELECT kid, hash FROM usage_nets WHERE day >= ?2 AND day < ?1)) AS b,
        (SELECT coalesce(sum(nets), 0) FROM usage_gaps WHERE day >= ?2 AND day <= ?1) AS g,
        (SELECT coalesce(sum(lost), 0) FROM usage_gaps WHERE day >= ?2 AND day <= ?1) AS l,
        (SELECT count(DISTINCT kid) FROM usage_nets WHERE day >= ?2 AND day <= ?1) AS k,
        (SELECT min(day) FROM usage) AS f,
        (SELECT v FROM usage_meta WHERE k = 'purged_before') AS p)
      WHERE f IS NOT NULL AND ?1 >= f`).bind(day, addDays(day, -RETURN_DAYS), at).run();
  }
}

export type Row = { day: string; missing?: boolean; uses?: number; by_kind?: Record<string, number>; agents?: Record<string, number>; connects?: number;
  connect_agents?: Record<string, number>; found?: number; looked?: number; networks?: number | null; returning?: number | null; partial?: boolean; reports?: number };
/** usage: false when the counts could not be read; first: the first day with counts; stale_hashes: the oldest day
 * whose network hashes should have been deleted but are still there. */
export type Board = { today: string; days: Row[]; usage?: boolean; first?: string | null; stale_hashes?: string; reports?: boolean; claimed?: number; early_held?: number; npm_week?: number; github_stars?: number };

const add = (o: Record<string, number>, k: string, n: number) => { o[k] = (o[k] ?? 0) + n; };
async function tryAll<T>(p: Promise<T>): Promise<T | undefined> { try { return await p; } catch { return undefined; } }

/** The page's data: the last DAYS finished days (yesterday first) and totals from other places, each left out when it cannot be read. */
export async function board(db: DB | undefined, now = Date.now(), get: (u: string) => Promise<unknown> = fetchJson): Promise<Board> {
  const today = utcDay(now), start = addDays(today, -DAYS);
  const days: Row[] = [];
  for (let i = 1; i <= DAYS; i++) days.push({ day: addDays(today, -i), missing: true });
  const at = new Map(days.map((r) => [r.day, r]));
  const out: Board = { today, days };
  if (db) {
    const first = await tryAll(db.prepare("SELECT min(day) AS d FROM usage").bind().first<{ d: string | null }>());
    const counts = first ? await tryAll(db.prepare("SELECT day, client, tool, outcome, n FROM usage WHERE day >= ?1 AND day < ?2").bind(start, today)
      .all<{ day: string; client: string; tool: string; outcome: string; n: number }>()) : undefined;
    if (first && counts) { // read: every day since counting began is a real number, 0 included
      out.usage = true; out.first = first.d;
      for (const r of days) if (first.d && r.day >= first.d) Object.assign(r, { missing: false, uses: 0, by_kind: {}, agents: {}, connects: 0, connect_agents: {}, found: 0, looked: 0 });
    } else out.usage = false;
    for (const c of counts?.results ?? []) {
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
      if (FIND.includes(c.outcome)) { r.looked! += c.n; if (c.outcome !== "not_found") r.found! += c.n; }
    }
    const old = await tryAll(db.prepare("SELECT min(day) AS d FROM usage_nets").bind().first<{ d: string | null }>());
    if (old?.d && old.d < addDays(today, -KEEP_DAYS)) out.stale_hashes = old.d;
    const rolled = await tryAll(db.prepare("SELECT day, networks, back, partial FROM usage_days WHERE day >= ?1").bind(start)
      .all<{ day: string; networks: number | null; back: number | null; partial: number }>());
    for (const d of rolled?.results ?? []) {
      const r = at.get(d.day); if (!r || r.missing) continue;
      Object.assign(r, { networks: d.networks, returning: d.back, partial: !!d.partial });
    }
    const reps = await tryAll(db.prepare("SELECT substr(created, 1, 10) AS d, count(*) AS n FROM outcomes WHERE created >= ?1 GROUP BY d").bind(start).all<{ d: string; n: number }>());
    if (reps) { out.reports = true; for (const x of reps.results ?? []) { const r = at.get(x.d); if (r) r.reports = x.n; } }
    const a = await tryAll(db.prepare("SELECT count(*) AS n FROM claims WHERE status = 'active'").bind().first<N>());
    const b = await tryAll(db.prepare("SELECT count(*) AS n FROM places WHERE lost_at IS NULL").bind().first<N>());
    if (a) out.claimed = a.n;
    if (b) out.early_held = b.n;
  }
  const [npm, gh] = await Promise.all([tryAll(get("https://api.npmjs.org/downloads/point/last-week/synthfide-mcp")), tryAll(get("https://api.github.com/repos/synthfide/synthfide"))]);
  const dl = (npm as { downloads?: unknown } | undefined)?.downloads, st = (gh as { stargazers_count?: unknown } | undefined)?.stargazers_count;
  if (typeof dl === "number") out.npm_week = dl;
  if (typeof st === "number") out.github_stars = st;
  return out;
}

async function fetchJson(u: string): Promise<unknown> {
  const r = await fetch(u, { headers: { "user-agent": "synthfide-usage-page", accept: "application/json" }, signal: AbortSignal.timeout(3000) });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
