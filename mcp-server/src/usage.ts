// Real-use counts for the private usage page (stats.ts), kept in the endpoint's D1 database (schema.sql: usage,
// usage_nets, usage_gaps, usage_days). Each call is written once, right after it is answered, as one atomic batch:
// nothing is held in memory between requests and nothing is merged or written again later.
// - usage: calls per UTC day, kind of client (visits.ts), tool and outcome. No query text, name or address.
// - usage_nets: a keyed hash of each network that made a counted call that day, to count networks and returning ones.
//   Deleted by the hourly run once a day is 8 days old, so no hash is kept 9 days.
// - usage_gaps: counted calls whose network could not be hashed that day (the day's network count is then incomplete).
// - usage_days: networks and returning networks of a finished day, worked out once by the hourly run, never rewritten.
// 私有使用看板的数据：每次调用在回答后立即作为一个原子批次写入 D1，内存里不留任何东西；网络哈希满 8 天即由每小时任务删除。
import type { DB, Stmt } from "./claim.js";
import { counted, visitor, type Client } from "./visits.js";

export const RETURN_DAYS = 7;    // a network "came back" when it also made a counted call in the 7 days before
export const KEEP_DAYS = 8;      // network hashes of a day are deleted at the first hourly run once the day is 8 days old
export const ROWS_MAX = 40_000;  // rows the usage page may write in a UTC day, clean-up included: 40% of the free plan's
                                 // 100,000 daily D1 row writes, so claims and usage reports always have room
export const COST_MAX = 12;      // the most rows one call is charged (a day is "full" once less than this is left)
export const DAYS = 30;          // days on the page
export const FIND = ["ok", "unscored", "ambiguous", "not_found"]; // outcomes of a lookup that ran

export const utcDay = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
export const addDays = (day: string, n: number) => utcDay(Date.parse(day + "T00:00:00Z") + n * 86400_000);
const kindOf = (c: string) => c.split(":", 1)[0];
type N = { n: number };

// Counted calls (real use, not a bare connection) whose write failed, by the day they belong to, noted with the next
// write that goes through. Counts only: no network is kept. An isolate that is shut down first loses these counts.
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

/** Records one answered call under the day it arrived, in one atomic batch with its network. Never throws.
 * Every write is guarded by the day's row budget (usage_budget, by the day the write happens, shared by all
 * isolates): over it nothing is written, and the day shows as full. A counted call whose write fails is noted as
 * lost with the next write that goes through; its day and the 7 after it are then marked incomplete. */
export async function record(db: DB | undefined, day: string, client: Client, tool: string, outcome: string, net: Net, now = Date.now()): Promise<void> {
  if (!db) return;
  const today = utcDay(now), use = counted(client) && tool !== "mcp_initialize";
  const noted = lost; lost = {};
  const days = Object.keys(noted);
  const cost = 3 + (use && net ? 3 : 0) + days.length * 3;
  const room = "coalesce((SELECT rows FROM usage_budget WHERE day = ?9), 0) + ?10 <= ?11";
  const g = (st: Stmt, ...v: unknown[]) => st.bind(...v, ...Array(8 - v.length).fill(null), today, cost, ROWS_MAX);
  // incomplete: a day, and the days after it that counted it as one of their 7 days before
  const partial = (d: string) => g(db.prepare("UPDATE usage_days SET partial = 1 WHERE day >= ?1 AND day <= ?2 AND partial = 0 AND " + room), d, addDays(d, RETURN_DAYS));
  const s: Stmt[] = [g(db.prepare(`INSERT INTO usage (day, client, tool, outcome, n) SELECT ?1, ?2, ?3, ?4, 1 WHERE ${room}
    ON CONFLICT(day, client, tool, outcome) DO UPDATE SET n = n + 1`), day, client, tool.slice(0, 40), outcome.slice(0, 40))];
  if (use && net === "gap") {
    s.push(g(db.prepare(`INSERT INTO usage_gaps (day, nets) SELECT ?1, 1 WHERE ${room} ON CONFLICT(day) DO UPDATE SET nets = nets + 1`), day), partial(day));
  } else if (use && net && net !== "gap") {
    // a hash is never written for a day already cleaned up; a new network for a day already worked out marks it incomplete
    const fresh = "?1 >= ?4 AND ?1 >= coalesce((SELECT v FROM usage_meta WHERE k = 'purged_before'), '')";
    s.push(g(db.prepare(`UPDATE usage_days SET partial = 1 WHERE day >= ?1 AND day <= ?5 AND partial = 0 AND ${fresh} AND ${room}
      AND NOT EXISTS (SELECT 1 FROM usage_nets WHERE day = ?1 AND kid = ?2 AND hash = ?3)`), day, net.kid, net.hash, addDays(today, 1 - KEEP_DAYS), addDays(day, RETURN_DAYS)),
      g(db.prepare(`INSERT OR IGNORE INTO usage_nets (day, kid, hash) SELECT ?1, ?2, ?3 WHERE ${fresh} AND ${room}`), day, net.kid, net.hash, addDays(today, 1 - KEEP_DAYS)));
  }
  for (const d of days) { // noted even over the budget: a few rows, and the only trace of what was lost
    s.push(db.prepare("INSERT INTO usage_gaps (day, lost) VALUES (?1, ?2) ON CONFLICT(day) DO UPDATE SET lost = lost + ?2").bind(d, noted[d]),
      db.prepare("UPDATE usage_days SET partial = 1 WHERE day >= ?1 AND day <= ?2 AND partial = 0").bind(d, addDays(d, RETURN_DAYS)));
  }
  s.push(g(db.prepare(`INSERT INTO usage_budget (day, rows) SELECT ?9, ?10 WHERE ?10 <= ?11 ON CONFLICT(day) DO UPDATE SET rows = rows + ?10 WHERE rows + ?10 <= ?11`)));
  try { await db.batch(s); } catch {
    for (const d of days) lost[d] = (lost[d] ?? 0) + noted[d];
    if (use) lost[day] = (lost[day] ?? 0) + 1;
  }
}
export const _reset = () => { lost = {}; }; // for tests
export const _lost = () => lost;

/** The hourly run: works out each finished day of the last week that has no result yet, then deletes old hashes
 * (always, also when working out a day fails), charging the rows it deletes to the day's budget. */
export async function rollup(db: DB, now = Date.now()): Promise<void> {
  const today = utcDay(now), cut = addDays(today, 1 - KEEP_DAYS);
  try { await settle(db, today, new Date(now).toISOString()); } finally { await purge(db, today, cut); }
}
export async function purge(db: DB, today: string, cut: string): Promise<void> {
  await db.batch([
    db.prepare("INSERT INTO usage_budget (day, rows) VALUES (?1, (SELECT count(*) * 2 FROM usage_nets WHERE day < ?2)) ON CONFLICT(day) DO UPDATE SET rows = rows + excluded.rows").bind(today, cut),
    db.prepare("DELETE FROM usage_nets WHERE day < ?1").bind(cut),
    db.prepare("INSERT INTO usage_meta (k, v) VALUES ('purged_before', ?1) ON CONFLICT(k) DO UPDATE SET v = max(v, excluded.v)").bind(cut)]);
}
async function settle(db: DB, today: string, at: string): Promise<void> {
  const done = new Set((await db.prepare("SELECT day FROM usage_days WHERE day >= ?1").bind(addDays(today, -RETURN_DAYS)).all<{ day: string }>()).results.map((r) => r.day));
  for (let i = RETURN_DAYS; i >= 1; i--) {
    const day = addDays(today, -i);
    if (done.has(day)) continue;
    // One statement, so every number comes from the same state of the database. The day's own state decides whether
    // its network count is known; its 7 days before decide whether the count of returning networks is complete.
    await db.prepare(`INSERT OR IGNORE INTO usage_days (day, networks, back, partial, at)
      SELECT ?1, CASE WHEN n = 0 AND (g1 > 0 OR l1 > 0 OR c1 > 0) THEN NULL ELSE n END,
        CASE WHEN n = 0 AND (g1 > 0 OR l1 > 0 OR c1 > 0) THEN NULL ELSE b END,
        CASE WHEN ?2 < f OR (p IS NOT NULL AND ?2 < p) OR g > 0 OR l > 0 OR c > 0 OR k > 1 THEN 1 ELSE 0 END, ?3
      FROM (SELECT
        (SELECT count(*) FROM usage_nets WHERE day = ?1) AS n,
        (SELECT count(*) FROM (SELECT kid, hash FROM usage_nets WHERE day = ?1 INTERSECT SELECT kid, hash FROM usage_nets WHERE day >= ?2 AND day < ?1)) AS b,
        (SELECT coalesce(sum(nets), 0) FROM usage_gaps WHERE day = ?1) AS g1,
        (SELECT coalesce(sum(lost), 0) FROM usage_gaps WHERE day = ?1) AS l1,
        (SELECT count(*) FROM usage_budget WHERE day = ?1 AND rows > ?4) AS c1,
        (SELECT coalesce(sum(nets), 0) FROM usage_gaps WHERE day >= ?2 AND day <= ?1) AS g,
        (SELECT coalesce(sum(lost), 0) FROM usage_gaps WHERE day >= ?2 AND day <= ?1) AS l,
        (SELECT count(*) FROM usage_budget WHERE day >= ?2 AND day <= ?1 AND rows > ?4) AS c,
        (SELECT count(DISTINCT kid) FROM usage_nets WHERE day >= ?2 AND day <= ?1) AS k,
        (SELECT min(d) FROM (SELECT min(day) AS d FROM usage UNION ALL SELECT min(day) FROM usage_gaps)) AS f,
        (SELECT v FROM usage_meta WHERE k = 'purged_before') AS p)
      WHERE f IS NOT NULL AND ?1 >= f`).bind(day, addDays(day, -RETURN_DAYS), at, ROWS_MAX - COST_MAX).run();
  }
}

export type Row = { day: string; missing?: boolean; uses?: number; by_kind?: Record<string, number>; agents?: Record<string, number>; connects?: number;
  connect_agents?: Record<string, number>; found?: number; looked?: number; networks?: number | null; returning?: number | null; partial?: boolean;
  full?: boolean; reports?: number };
/** usage: false when the counts could not be read; first: the first day with counts; stale_hashes: the oldest day
 * whose network hashes should have been deleted by now but are still there. */
export type Board = { today: string; days: Row[]; usage?: boolean; first?: string | null; stale_hashes?: string; reports?: boolean;
  claimed?: number; early_held?: number; npm_week?: number; github_stars?: number };

const add = (o: Record<string, number>, k: string, n: number) => { o[k] = (o[k] ?? 0) + n; };
async function tryAll<T>(p: Promise<T>): Promise<T | undefined> { try { return await p; } catch { return undefined; } }
type Counts = { day: string; client: string; tool: string; outcome: string; n: number };
type Rolled = { day: string; networks: number | null; back: number | null; partial: number };

/** The page's data: the last DAYS finished days (yesterday first) and totals from other places, each left out when it
 * cannot be read. Counts and worked-out days are read together, in one transaction, so they always agree. */
export async function board(db: DB | undefined, now = Date.now(), get: (u: string) => Promise<unknown> = fetchJson): Promise<Board> {
  const today = utcDay(now), start = addDays(today, -DAYS);
  const days: Row[] = [];
  for (let i = 1; i <= DAYS; i++) days.push({ day: addDays(today, -i), missing: true });
  const at = new Map(days.map((r) => [r.day, r]));
  const out: Board = { today, days, usage: false };
  if (db) {
    const read = await tryAll(db.batch([
      db.prepare("SELECT min(d) AS d FROM (SELECT min(day) AS d FROM usage UNION ALL SELECT min(day) FROM usage_gaps)").bind(),
      db.prepare("SELECT day, client, tool, outcome, n FROM usage WHERE day >= ?1 AND day < ?2").bind(start, today),
      db.prepare("SELECT day, networks, back, partial FROM usage_days WHERE day >= ?1").bind(start),
      db.prepare("SELECT day FROM usage_budget WHERE day >= ?1 AND rows > ?2").bind(start, ROWS_MAX - COST_MAX),
      db.prepare("SELECT min(day) AS d FROM usage_nets").bind(),
    ]) as Promise<{ results?: unknown[] }[]>);
    const res = (i: number) => (read?.[i]?.results ?? []) as never[];
    if (read && read.length === 5) {
      const first = (res(0)[0] as { d: string | null } | undefined)?.d ?? null;
      out.usage = true; out.first = first;
      for (const r of days) if (first && r.day >= first) Object.assign(r, { missing: false, uses: 0, by_kind: {}, agents: {}, connects: 0, connect_agents: {}, found: 0, looked: 0 });
      for (const c of res(1) as Counts[]) {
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
      for (const d of res(2) as Rolled[]) { const r = at.get(d.day); if (r) Object.assign(r, { networks: d.networks, returning: d.back, partial: !!d.partial }); }
      for (const d of res(3) as { day: string }[]) { const r = at.get(d.day); if (r) r.full = true; }
      // the hourly run deletes a day's hashes at :07 once the day is 8 days old; an hour later anything older is late
      const old = (res(4)[0] as { d: string | null } | undefined)?.d;
      const late = now - Date.parse(today + "T00:00:00Z") >= 3600_000 ? addDays(today, 1 - KEEP_DAYS) : addDays(today, -KEEP_DAYS);
      if (old && old < late) out.stale_hashes = old;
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
