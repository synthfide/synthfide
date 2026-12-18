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
export const WRITE_MAX = 20_000; // usage writes one isolate makes in a UTC day (the free plan's daily D1 writes stay safe)
export const DAYS = 30;          // days on the page
export const FIND = ["ok", "unscored", "ambiguous", "not_found"]; // outcomes of a lookup that ran

export const utcDay = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
const addDays = (day: string, n: number) => utcDay(Date.parse(day + "T00:00:00Z") + n * 86400_000);
const kindOf = (c: string) => c.split(":", 1)[0];

let writes = { day: "", n: 0 };
const minKey = 32;

/** The network part of a counted call: its hash and the key id it was made with, or a gap when it cannot be made. */
export type Net = { kid: string; hash: string } | "gap" | null;
export async function netOf(secret: string | undefined, net: string, client: Client): Promise<Net> {
  if (!counted(client)) return null;
  if (!secret || secret.length < minKey || net === "unknown") return "gap";
  try {
    const [kid, hash] = await Promise.all([visitor(secret, "kid|v1"), visitor(secret, net)]);
    return { kid: kid.slice(0, 8), hash };
  } catch { return "gap"; }
}

/** Records one answered call under the day it arrived. Never throws; a write that fails is left out. */
export async function record(db: DB | undefined, day: string, client: Client, tool: string, outcome: string, net: Net): Promise<void> {
  if (!db) return;
  if (writes.day !== day) writes = { day, n: 0 };
  if (writes.n >= WRITE_MAX) return;
  writes.n++;
  const s = [db.prepare("INSERT INTO usage (day, client, tool, outcome, n) VALUES (?1, ?2, ?3, ?4, 1) ON CONFLICT(day, client, tool, outcome) DO UPDATE SET n = n + 1")
    .bind(day, client, tool.slice(0, 40), outcome.slice(0, 40))];
  if (net === "gap") s.push(db.prepare("INSERT INTO usage_gaps (day, nets) VALUES (?1, 1) ON CONFLICT(day) DO UPDATE SET nets = nets + 1").bind(day));
  else if (net && tool !== "mcp_initialize") s.push(db.prepare("INSERT OR IGNORE INTO usage_nets (day, kid, hash) VALUES (?1, ?2, ?3)").bind(day, net.kid, net.hash));
  try { await db.batch(s); } catch { /* left out */ }
}
export const _resetWrites = () => { writes = { day: "", n: 0 }; }; // for tests

type N = { n: number };
/** The hourly run: works out each finished day of the last week that has no result yet, then deletes old hashes. */
export async function rollup(db: DB, now = Date.now()): Promise<void> {
  const today = utcDay(now);
  try { await settle(db, today, new Date(now).toISOString()); } finally { // old hashes go even when working out a day fails
    await db.prepare("DELETE FROM usage_nets WHERE day < ?1").bind(addDays(today, -KEEP_DAYS + 1)).run();
  }
}
async function settle(db: DB, today: string, at: string): Promise<void> {
  const first = (await db.prepare("SELECT min(day) AS d FROM usage").bind().first<{ d: string | null }>())?.d;
  for (let i = RETURN_DAYS; i >= 1; i--) {
    const day = addDays(today, -i), from = addDays(day, -RETURN_DAYS);
    if (!first || day < first) continue;
    const done = await db.prepare("SELECT 1 AS n FROM usage_days WHERE day = ?1").bind(day).first<N>();
    if (done) continue;
    const nets = await db.prepare("SELECT count(*) AS n FROM usage_nets WHERE day = ?1").bind(day).first<N>();
    const back = await db.prepare("SELECT count(*) AS n FROM usage_nets t WHERE t.day = ?1 AND EXISTS (SELECT 1 FROM usage_nets p WHERE p.kid = t.kid AND p.hash = t.hash AND p.day >= ?2 AND p.day < ?1)").bind(day, from).first<N>();
    const gaps = await db.prepare("SELECT count(*) AS n FROM usage_gaps WHERE day >= ?1 AND day <= ?2 AND nets > 0").bind(from, day).first<N>();
    const kids = await db.prepare("SELECT count(DISTINCT kid) AS n FROM usage_nets WHERE day >= ?1 AND day <= ?2").bind(from, day).first<N>();
    // incomplete when the 7 days before were not all recorded and still kept, a network could not be hashed, or the key changed
    const partial = from < first || from < addDays(today, -KEEP_DAYS) || (gaps?.n ?? 0) > 0 || (kids?.n ?? 0) > 1 ? 1 : 0;
    await db.prepare("INSERT OR IGNORE INTO usage_days (day, networks, back, partial, at) VALUES (?1, ?2, ?3, ?4, ?5)")
      .bind(day, nets?.n ?? 0, back?.n ?? 0, partial, at).run();
  }
}

export type Row = { day: string; missing?: boolean; uses?: number; by_kind?: Record<string, number>; agents?: Record<string, number>; connects?: number;
  connect_agents?: Record<string, number>; found?: number; looked?: number; networks?: number | null; returning?: number | null; partial?: boolean; reports?: number };
export type Board = { today: string; days: Row[]; reports?: boolean; claimed?: number; early_held?: number; npm_week?: number; github_stars?: number };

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
    const counts = await tryAll(db.prepare("SELECT day, client, tool, outcome, n FROM usage WHERE day >= ?1 AND day < ?2").bind(start, today)
      .all<{ day: string; client: string; tool: string; outcome: string; n: number }>());
    for (const c of counts?.results ?? []) {
      const r = at.get(c.day); if (!r) continue;
      if (r.missing) Object.assign(r, { missing: false, uses: 0, by_kind: {}, agents: {}, connects: 0, connect_agents: {}, found: 0, looked: 0 });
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
    const rolled = await tryAll(db.prepare("SELECT day, networks, back, partial FROM usage_days WHERE day >= ?1").bind(start)
      .all<{ day: string; networks: number; back: number; partial: number }>());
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
