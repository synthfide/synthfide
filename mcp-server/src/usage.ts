// Usage counts for the private usage page (stats.ts), kept in the endpoint's D1 database (schema.sql: usage,
// usage_nets, usage_days, usage_budget). Each answered call is written once, as one batch, under the database's own
// UTC day. A failed write is not counted, so tool use counts are lower bounds. Feedback counts are exact.
// - usage: calls per UTC day, kind of client (visits.ts), tool and outcome. No query text, name or address.
// - usage_nets: a keyed hash of each network that made a counted call that day, to count networks and returning ones.
//   The hourly run clears days older than 8 days; while older rows are still there, no new hash is written.
// - usage_days: a day's networks and how many of them came back in the 7 days after, worked out by the hourly run
//   before the day's hashes are cleared, and kept without any hash.
// - chan_nets: for each check (check_mcp, check_agent) by an AI app with a network, a keyed hash of the network per
//   UTC day and where its setup was copied from (via, m: "none" when the address named nothing). Cleared with
//   usage_nets. chan_weeks: a finished week's networks per channel and in all ('*'), kept by the hourly run before the
//   hashes are cleared and without any hash. Same rules as every other count here: a failed write is not counted.
// 私有使用看板的数据：每次调用写一次；写入失败就不计入，所以次数都是下限。网络哈希超过 8 天由每小时任务清理。
import type { DB } from "./claim.js";
import { counted, visitor, type Client } from "./visits.js";

export const KEEP_DAYS = 8; // network hashes older than this many days are cleared by the hourly run
// Rows the usage page may write in a UTC day: 40% of the free plan's 100,000 daily D1 row writes in all, so claims, usage
// reports and the clean-up always have room. The project's own checks, crawlers and web pages have a separate share:
// however many there are, they never use up the room for people's calls.
export const ROWS_MAX = 30_000,
  OTHER_ROWS_MAX = 10_000;
export const DAYS = 30; // days on the page
// "Found what they asked for": only the one-target lookups, whose outcome says whether the target was found
export const LOOKUPS = ["check_mcp", "http_check", "get_mcp_transparency_score"];
export const FOUND = ["ok", "unscored", "ambiguous"],
  FIND = [...FOUND, "not_found"];
// How agents pass Synthfide on: agent checks, cards submitted for a check, and notes given out for another agent
export const AGENT_CHECKS = ["check_agent", "http_agent"],
  SUBMITS = ["submit_agent", "http_submit"];
/** No longer offered: earlier calls keep their name in the records and never count toward a network's use. */
export const NUDGES = ["get_agent_nudge", "http_nudge"];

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
  } catch {
    return null;
  }
}

// Reserve the event, daily count, budget, temporary group, anonymous mark and indexes.
// A channel check also reserves the extra temporary membership index.
const COST = 9,
  CHAN_COST = 3;
const OTHER_COST = 6; // the event, daily count and budget only: this traffic has no group
const OTHER = "#other"; // ends the budget line of the separate share: "2026-12-22#other"
export const DENIED_MAX = 100;

export async function recordDenied(db: DB | undefined, tool: string, now = Date.now()): Promise<void> {
  if (!db) return;
  const base = Math.floor(now / 86400_000) * DENIED_MAX;
  try {
    // A single statement allocates a slot atomically, even under concurrent requests.
    await db
      .prepare(
        `INSERT INTO usage_denied(slot, ts, tool)
      SELECT next_slot, ?3, ?4 FROM (
        SELECT coalesce(max(slot) + 1, ?1) AS next_slot
        FROM usage_denied WHERE slot >= ?1 AND slot < ?2
      ) WHERE next_slot < ?2`,
      )
      .bind(base, base + DENIED_MAX, Math.floor(now / 1000), tool.slice(0, 40))
      .run();
  } catch {
    /* Refusal accounting must never affect the response. */
  }
}
export const MOST = COST + CHAN_COST; // a day with less room than this may have turned a call away
// Days whose room for people's calls is used up.
const FULL = "SELECT day FROM usage_budget WHERE day >= ?1 AND length(day) = 10 AND rows + ?2 > ?3";

/** Where a setup was copied from, and how: the fixed words of the address's via and m; any other value is "unknown". */
export const VIAS = ["direct", "badge", "share"] as const,
  WAYS = ["package", "prompt"] as const;
export type Channel = { via: string; m: string } | null;
export function channelOf(url: URL): Channel {
  const v = url.searchParams.get("via"),
    m = url.searchParams.get("m");
  if (v == null && m == null) return null;
  return {
    via: (VIAS as readonly string[]).includes(v ?? "") ? v! : "unknown",
    m: (WAYS as readonly string[]).includes(m ?? "") ? m! : "unknown",
  };
}
/** The checks a channel counts: the two a setup asks for, from an AI app. */
export const CHAN_TOOLS = ["check_mcp", "check_agent"];
/** The Monday that starts the UTC week of a day. */
export const weekOf = (day: string) => addDays(day, -((new Date(day + "T00:00:00Z").getUTCDay() + 6) % 7));

/** Records one answered call, in one batch. Never throws. Once the day's budget is used up nothing more is written
 * that day (the page says so); a network hash is not written while hashes older than KEEP_DAYS + 1 days remain. */
export async function record(
  db: DB | undefined,
  client: Client,
  tool: string,
  outcome: string,
  net: Net,
  now = Date.now(),
  chan: Channel = null,
  subject?: string,
): Promise<void> {
  if (!db) return;
  const day = utcDay(now),
    b = (...v: unknown[]) => [...v, ...Array(8 - v.length).fill(null), day]; // the day is taken at the write
  if (outcome === "limited") return recordDenied(db, tool, now);
  const ch =
    net && client.startsWith("agent:") && CHAN_TOOLS.includes(tool)
      ? chan
        ? {
            via: (VIAS as readonly string[]).includes(chan.via) ? chan.via : "unknown",
            m: (WAYS as readonly string[]).includes(chan.m) ? chan.m : "unknown",
          }
        : { via: "none", m: "none" }
      : null;
  const user = counted(client),
    cost = user ? COST + (ch ? CHAN_COST : 0) : OTHER_COST,
    max = user ? ROWS_MAX : OTHER_ROWS_MAX;
  const line = user ? "?9" : `?9 || '${OTHER}'`; // ?9: the day of the write
  const room = `coalesce((SELECT rows FROM usage_budget WHERE day = ${line}), 0) + ${cost} <= ${max}`;
  try {
    const s = [
      db
        .prepare(
          `INSERT INTO usage (day, client, tool, outcome, n) SELECT ?9, ?1, ?2, ?3, 1 WHERE ${room}
      ON CONFLICT(day, client, tool, outcome) DO UPDATE SET n = n + 1`,
        )
        .bind(...b(client, tool.slice(0, 40), outcome.slice(0, 40))),
    ];
    // The event and its daily count share the same budget check and transaction.
    const via = chan ? ((VIAS as readonly string[]).includes(chan.via) ? chan.via : "unknown") : null;
    const method = chan ? ((WAYS as readonly string[]).includes(chan.m) ? chan.m : "unknown") : null;
    const resolved =
      subject &&
      !["not_found", "ambiguous", "error", "bad_input"].includes(outcome) &&
      (LOOKUPS.includes(tool) || AGENT_CHECKS.includes(tool) || tool === "compare_servers")
        ? subject
        : null;
    s.push(
      db
        .prepare(
          `INSERT INTO usage_events (ts, client, tool, outcome, subject, via, m)
      SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7 WHERE ${room}`,
        )
        .bind(...b(Math.floor(now / 1000), client, tool.slice(0, 40), outcome.slice(0, 40), resolved, via, method)),
    );
    if (net && counted(client) && tool !== "mcp_initialize" && !NUDGES.includes(tool)) {
      // The batch is atomic. The event just inserted is the last row in this transaction.
      // Evaluate membership before inserting today's temporary group.
      // A group's first call today is the first return for its most recent earlier day.
      // Earlier days already received their return credit on that intervening day.
      // Two calls around midnight can be written in the other order. The late one then finds its group on a later day
      // and adds no group, so totals and the calls behind them always agree.
      const near = (sign: string) => Array.from({ length: 7 }, (_, i) => `date(?9, '${sign}${i + 1} days')`).join(", ");
      const previous = near("-"),
        late = `EXISTS (SELECT 1 FROM usage_nets WHERE day IN (${near("+")}) AND kid = ?1 AND hash = ?2)`;
      const cut = addDays(day, -KEEP_DAYS - 1);
      s.push(
        db
          .prepare(
            `INSERT INTO usage_marks(event, daily, back_day, weekly, channel)
        SELECT (SELECT max(rowid) FROM usage_events),
          fresh,
          CASE WHEN fresh THEN (
            SELECT last FROM (SELECT max(day) AS last FROM usage_nets WHERE day IN (${previous}) AND kid = ?1 AND hash = ?2)
            WHERE last NOT IN (SELECT day FROM usage_days) -- a day whose count is kept already gets no more
          ) END,
          CASE WHEN allowed AND NOT EXISTS (
            SELECT 1 FROM chan_nets WHERE kid = ?1 AND hash = ?2 AND day >= ?4 AND day < date(?4, '+7 days')
          ) THEN 1 ELSE 0 END,
          CASE WHEN allowed AND NOT EXISTS (
            SELECT 1 FROM chan_nets WHERE kid = ?1 AND hash = ?2 AND day >= ?4 AND day < date(?4, '+7 days')
              AND via = ?5 AND m = ?6
          ) THEN 1 ELSE 0 END
        FROM (
          SELECT NOT EXISTS (
            SELECT 1 FROM usage_nets WHERE day = ?9 AND kid = ?1 AND hash = ?2
          ) AND NOT ${late} AS fresh,
          (?7 = 1 AND EXISTS (SELECT 1 FROM chan_start)
            AND NOT EXISTS (SELECT 1 FROM chan_nets WHERE day < ?3)) AS allowed
        )
        WHERE ${room} AND NOT EXISTS (SELECT 1 FROM usage_nets WHERE day < ?3)`,
          )
          .bind(...b(net.kid, net.hash, cut, weekOf(day), ch?.via ?? null, ch?.m ?? null, ch ? 1 : 0)),
      );
      s.push(
        db
          .prepare(
            `INSERT OR IGNORE INTO usage_nets (day, kid, hash) SELECT ?9, ?1, ?2 WHERE ${room}
        AND NOT ${late} AND NOT EXISTS (SELECT 1 FROM usage_nets WHERE day < ?3)`,
          )
          .bind(...b(net.kid, net.hash, addDays(day, -KEEP_DAYS - 1))),
      );
    }
    if (ch && net) {
      // like usage_nets: no new hash while any is older than KEEP_DAYS + 1 days; such a day is noted, so its week shows it
      const old =
          "(EXISTS (SELECT 1 FROM usage_nets WHERE day < ?5) OR EXISTS (SELECT 1 FROM chan_nets WHERE day < ?5))",
        cut = addDays(day, -KEEP_DAYS - 1);
      // and nothing before the hourly run has started counting (chan_start), so the page's start date is exact
      s.push(
        db
          .prepare(
            `INSERT OR IGNORE INTO chan_nets (day, via, m, kid, hash) SELECT ?9, ?1, ?2, ?3, ?4 WHERE ${room} AND NOT ${old}
        AND EXISTS (SELECT 1 FROM chan_start)`,
          )
          .bind(...b(ch.via, ch.m, net.kid, net.hash, cut)),
      );
      // within the day's budget too (a full day is marked as such anyway)
      s.push(
        db
          .prepare(
            `INSERT OR IGNORE INTO chan_paused (day) SELECT ?9 WHERE ${room} AND ${old} AND EXISTS (SELECT 1 FROM chan_start)`,
          )
          .bind(...b(null, null, null, null, cut)),
      );
    }
    s.push(
      db
        .prepare(
          `INSERT INTO usage_budget (day, rows) VALUES (${line}, ${cost})
      ON CONFLICT(day) DO UPDATE SET rows = rows + ${cost} WHERE rows + ${cost} <= ${max}`,
        )
        .bind(...b()),
    );
    await db.batch(s);
  } catch {
    /* not counted */
  }
}

/** The hourly run, one batch: first keeps each day's network count and returns (days whose 7 days after have ended),
 * then clears hashes older than KEEP_DAYS days. It writes outside the page's budget, so the clean-up is never held up
 * by it. A day counts its returns only with the same key (kid), so a new key never reads as fewer returns. */
// the 7 days after d, each one looked up by the table's key (day, kid, hash), never as a range
export const NEXT7 = [1, 2, 3, 4, 5, 6, 7].map((i) => `date(d.day, '+${i} days')`).join(", ");
export const ROLLUP = `INSERT OR IGNORE INTO usage_days (day, networks, back, at)
      SELECT d.day, count(*), sum(EXISTS (SELECT 1 FROM usage_nets l WHERE l.day IN (${NEXT7}) AND l.kid = d.kid AND l.hash = d.hash)), ?2
      FROM usage_nets d WHERE d.day <= ?1 AND d.day NOT IN (SELECT day FROM usage_days) GROUP BY d.day`;
/** A finished week's networks (?1: its Monday, ?2: the next Monday), per channel and in all, each network once. Kept
 * once as a whole: nothing is added to a week already kept. Only weeks that began after counting started (chan_start),
 * so a week before it is never shown as zero. */
const KEEP =
  "NOT EXISTS (SELECT 1 FROM chan_weeks WHERE week = ?1) AND EXISTS (SELECT 1 FROM chan_start WHERE day < ?1)";
export const CHAN_ROLLUP = `INSERT INTO chan_weeks (week, via, m, networks)
      SELECT ?1, via, m, count(DISTINCT kid || ' ' || hash) FROM chan_nets WHERE day >= ?1 AND day < ?2 AND ${KEEP} GROUP BY via, m
      UNION ALL SELECT ?1, '*', '*', (SELECT count(DISTINCT kid || ' ' || hash) FROM chan_nets WHERE day >= ?1 AND day < ?2) WHERE ${KEEP}`;
export const CHAN_DAYS = "SELECT DISTINCT day FROM chan_nets WHERE day < ?1";
export const EVENT_PRUNE = "DELETE FROM usage_events WHERE ts < ?1";
export const eventCutoff = (now: number) => Math.floor(now / 1000) - DAYS * 86400;
export const feedbackCutoff = (now: number) => new Date(now - DAYS * 86400_000).toISOString();

export const downloadUrl = (today: string) =>
  `https://api.npmjs.org/downloads/range/${addDays(today, -7)}:${addDays(today, -1)}/synthfide-mcp`;

export async function downloadDays(
  today: string,
  get: (url: string) => Promise<unknown> = fetchJson,
): Promise<{ day: string; downloads: number }[]> {
  const data = (await get(downloadUrl(today))) as { downloads?: unknown };
  if (!Array.isArray(data?.downloads) || data.downloads.length !== 7) throw new Error("Incomplete download history");
  const days = new Map<string, number>();
  for (const item of data.downloads) {
    if (
      !item ||
      typeof item.day !== "string" ||
      !Number.isSafeInteger(item.downloads) ||
      item.downloads < 0 ||
      days.has(item.day)
    )
      throw new Error("Invalid download history");
    days.set(item.day, item.downloads);
  }
  return Array.from({ length: 7 }, (_, i) => {
    const day = addDays(today, i - 7),
      downloads = days.get(day);
    if (downloads === undefined) throw new Error("Missing download day");
    return { day, downloads };
  });
}

export async function rollup(db: DB, now = Date.now()): Promise<void> {
  // Event retention is independent of the network and channel summaries.
  let pruneFailed = false;
  try {
    await db.prepare(EVENT_PRUNE).bind(eventCutoff(now)).run();
  } catch {
    pruneFailed = true;
  }
  try {
    await db.prepare("DELETE FROM usage_denied WHERE ts < ?1").bind(eventCutoff(now)).run();
  } catch {
    pruneFailed = true;
  }
  const today = utcDay(now),
    week = addDays(weekOf(today), -7),
    cut = addDays(today, -KEEP_DAYS);
  // Every finished week that still has records (more than one after days without a run), and last week while all its days
  // would still be there. In the same batch as the clean-up, so a week's hashes never go before its count is kept.
  const left = (await db.prepare(CHAN_DAYS).bind(weekOf(today)).all<{ day: string }>()).results;
  const weeks = new Set([...left.map((r) => weekOf(r.day)), ...(week >= cut ? [week] : [])]);
  const chan = [...weeks].sort().map((w) => db.prepare(CHAN_ROLLUP).bind(w, addDays(w, 7)));
  await db.batch([
    db.prepare("INSERT OR IGNORE INTO chan_start (k, day) VALUES (1, ?1)").bind(today), // the first run: counting starts
    db.prepare(ROLLUP).bind(addDays(today, -8), new Date(now).toISOString()),
    ...chan,
    db.prepare("DELETE FROM usage_nets WHERE day < ?1").bind(cut),
    db.prepare("DELETE FROM chan_nets WHERE day < ?1").bind(cut),
    db.prepare("DELETE FROM chan_paused WHERE day < ?1").bind(addDays(today, -7 * WEEKS - 7)),
  ]);
  if (pruneFailed) throw new Error("usage event cleanup failed");
}

export type Row = {
  day: string;
  missing?: boolean;
  uses?: number;
  by_kind?: Record<string, number>;
  by_tool?: Record<string, number>;
  agents?: Record<string, number>;
  connects?: number;
  connect_agents?: Record<string, number>;
  found?: number;
  looked?: number;
  web_looked?: number;
  web_missed?: number;
  agent_checks?: number;
  submits?: number;
  networks?: number;
  returning?: number;
  full?: boolean;
  reports?: number;
};
/** Each part is read on its own and left out when it cannot be read: usage (the counts), nets (networks per day),
 * reports, claims... stale_hashes: the oldest day whose hashes should have been cleared by now. */
export type Board = {
  today: string;
  days: Row[];
  usage?: boolean;
  nets?: boolean;
  first?: string | null;
  stale_hashes?: string;
  reports?: boolean;
  claimed?: number;
  early_held?: number;
  npm_week?: number;
  github_stars?: number;
  acknowledged?: number;
};

const add = (o: Record<string, number>, k: string, n: number) => {
  o[k] = (o[k] ?? 0) + n;
};
async function tryAll<T>(read: () => Promise<T>): Promise<T | undefined> {
  try {
    return await read();
  } catch {
    return undefined;
  }
}

export type RecentReport = {
  created: string;
  subject: string;
  outcome: string | null;
  stage: string | null;
  problem: string | null;
  decision: string | null;
  instead_of: string | null;
  used_with: string | null;
  /** 1 when the report counts toward the outside-feedback goals (a known app on a known network), else 0. */
  external: number;
};

/** The owner's page and the read-only token's JSON. Kept out of Board and its shared cache. */
export async function recentReports(db: DB | undefined, now = Date.now()): Promise<RecentReport[] | undefined> {
  if (!db) return;
  return tryAll(async () => {
    const start = new Date(now - DAYS * 86400_000).toISOString();
    const { results } = await db
      .prepare(
        `
      SELECT created, subject, outcome, stage, problem, decision, instead_of, used_with, experience_source IS NOT NULL AS external
      FROM outcomes WHERE created BETWEEN ?1 AND ?2
      UNION ALL
      SELECT created, subject, NULL, NULL, NULL, decision, instead_of, NULL, experience_source IS NOT NULL
      FROM decisions WHERE created BETWEEN ?1 AND ?2
      ORDER BY created DESC LIMIT 50`,
      )
      .bind(start, new Date(now).toISOString())
      .all<RecentReport>();
    return results;
  });
}

type Counts = { day: string; client: string; tool: string; outcome: string; n: number };

export const TARGETS = { sources: 10, reports: 30, reproduced: 3 };
type Totals = { sources: number; reports: number; with_experience: number; reproduced: number };
export type Experience = Totals & { reached: boolean };

export type Decisions = {
  installed: number;
  abandoned: number;
  switched: number;
  checking: number;
  sources: number;
  abandoned_or_switched: number;
};

/** A network can report several choices. Count it once per choice and once in each side of the share. */
export async function decisions(
  db: DB | undefined,
  today: string,
  from = addDays(today, -DAYS),
  outcomeMax = Number.MAX_SAFE_INTEGER,
  decisionMax = Number.MAX_SAFE_INTEGER,
): Promise<Decisions | undefined> {
  if (!db) return;
  const totals = await tryAll(() =>
    db
      .prepare(
        `WITH choices AS (
      SELECT experience_source, decision FROM outcomes WHERE created >= ?1 AND created < ?2 AND decision IS NOT NULL AND rowid <= ?3
      UNION ALL
      SELECT experience_source, decision FROM decisions WHERE created >= ?1 AND created < ?2 AND rowid <= ?4
    ), networks AS (
      SELECT experience_source, max(decision = 'installed') AS installed, max(decision = 'abandoned') AS abandoned,
        max(decision = 'switched') AS switched, max(decision = 'checking') AS checking
      FROM choices WHERE experience_source IS NOT NULL GROUP BY experience_source
    )
    SELECT count(*) AS sources, count(*) FILTER (WHERE abandoned OR switched) AS abandoned_or_switched,
      count(*) FILTER (WHERE installed) AS installed, count(*) FILTER (WHERE abandoned) AS abandoned,
      count(*) FILTER (WHERE switched) AS switched, count(*) FILTER (WHERE checking) AS checking
    FROM networks`,
      )
      .bind(from, today, outcomeMax, decisionMax)
      .first<Decisions>(),
  );
  return totals ?? undefined;
}

/** Only the signed-in owner requests these totals. Count each successful direction once, across finished UTC days. */
export async function experience(
  db: DB | undefined,
  today: string,
  from = addDays(today, -DAYS),
  outcomeMax = Number.MAX_SAFE_INTEGER,
): Promise<Experience | undefined> {
  if (!db) return;
  const totals = await tryAll(() =>
    db
      .prepare(
        `WITH eligible AS (
      SELECT experience_source, subject, outcome, instead_of, used_with FROM outcomes
      WHERE created >= ?1 AND created < ?2 AND experience_source IS NOT NULL AND rowid <= ?3
    )
    SELECT count(DISTINCT experience_source) AS sources, count(*) AS reports,
      count(coalesce(instead_of, used_with)) AS with_experience,
      (SELECT count(*) FROM (
        SELECT instead_of, subject FROM eligible WHERE outcome = 'worked' AND instead_of IS NOT NULL
        GROUP BY instead_of, subject HAVING count(DISTINCT experience_source) >= 2
      )) AS reproduced
    FROM eligible`,
      )
      .bind(from, today, outcomeMax)
      .first<Totals>(),
  );
  if (totals)
    return {
      ...totals,
      reached:
        totals.sources >= TARGETS.sources &&
        totals.reports >= TARGETS.reports &&
        totals.reproduced >= TARGETS.reproduced,
    };
}

/** The page's data: the last DAYS finished days (yesterday first) and totals from other places. */
export async function board(
  db: DB | undefined,
  now = Date.now(),
  get: (u: string) => Promise<unknown> = fetchJson,
): Promise<Board> {
  const today = utcDay(now),
    start = addDays(today, -DAYS);
  const days: Row[] = [];
  for (let i = 1; i <= DAYS; i++) days.push({ day: addDays(today, -i), missing: true });
  const at = new Map(days.map((r) => [r.day, r]));
  const out: Board = { today, days, usage: false, nets: false };
  if (db) {
    const q = <T>(sql: string, ...v: unknown[]) =>
      tryAll(() =>
        db
          .prepare(sql)
          .bind(...v)
          .all<T>(),
      ).then((r) => r?.results);
    const [counts, first, live, kept, old, full, reps, a, b] = await Promise.all([
      q<Counts>("SELECT day, client, tool, outcome, n FROM usage WHERE day >= ?1 AND day < ?2", start, today),
      q<{ d: string | null }>("SELECT min(day) AS d FROM usage"),
      q<{ day: string; n: number }>(
        "SELECT day, count(*) AS n FROM usage_nets WHERE day >= ?1 AND day < ?2 GROUP BY day",
        start,
        today,
      ),
      q<{ day: string; networks: number; back: number }>(
        "SELECT day, networks, back FROM usage_days WHERE day >= ?1",
        start,
      ),
      q<{ d: string | null }>("SELECT min(day) AS d FROM usage_nets"),
      q<{ day: string }>(FULL, start, MOST, ROWS_MAX), // no room for one more call
      q<{ d: string; n: number }>(
        "SELECT substr(created, 1, 10) AS d, count(*) AS n FROM outcomes WHERE created >= ?1 AND created < ?2 GROUP BY d",
        feedbackCutoff(now),
        today,
      ),
      q<N>("SELECT count(*) AS n FROM claims WHERE status = 'active'"),
      q<N>("SELECT count(*) AS n FROM places WHERE lost_at IS NULL"),
    ]);
    if (counts && first) {
      out.usage = true;
      out.first = first[0]?.d ?? null;
      for (const r of days)
        if (out.first && r.day >= out.first)
          Object.assign(r, {
            missing: false,
            uses: 0,
            by_kind: {},
            agents: {},
            connects: 0,
            connect_agents: {},
            found: 0,
            looked: 0,
            web_looked: 0,
            web_missed: 0,
            agent_checks: 0,
            submits: 0,
          });
      for (const c of counts) {
        const r = at.get(c.day);
        if (!r || r.missing) continue;
        const user = counted(c.client as Client),
          agent = c.client.startsWith("agent:") ? c.client.slice(6) : null;
        if (c.tool === "mcp_initialize") {
          if (user) {
            r.connects! += c.n;
            if (agent) add(r.connect_agents!, agent, c.n);
          }
          continue;
        }
        add(r.by_kind!, kindOf(c.client), c.n);
        // Lookups people send from the site's search box. The pages also call other addresses by themselves, so only this one counts.
        if (c.client === "browser" && c.tool === "http_check" && FIND.includes(c.outcome)) {
          r.web_looked! += c.n;
          if (c.outcome === "not_found") r.web_missed! += c.n;
        }
        if (!user) continue;
        r.uses! += c.n;
        add((r.by_tool ??= Object.create(null)), c.tool, c.n);
        if (agent) add(r.agents!, agent, c.n);
        if (AGENT_CHECKS.includes(c.tool)) r.agent_checks! += c.n;
        if (SUBMITS.includes(c.tool) && c.outcome === "queued") r.submits! += c.n; // new in the queue; repeats are not counted

        if (LOOKUPS.includes(c.tool) && FIND.includes(c.outcome)) {
          r.looked! += c.n;
          if (FOUND.includes(c.outcome)) r.found! += c.n;
        }
      }
    }
    if (live && kept) {
      out.nets = true;
      for (const x of live) {
        const r = at.get(x.day);
        if (r) r.networks = x.n;
      }
      for (const x of kept) {
        const r = at.get(x.day);
        if (r) Object.assign(r, { networks: x.networks, returning: x.back });
      }
    }
    // the hourly run clears at :07; an hour later anything older than KEEP_DAYS days is late
    const d = old?.[0]?.d,
      late =
        now - Date.parse(today + "T00:00:00Z") >= 3600_000
          ? addDays(today, -KEEP_DAYS)
          : addDays(today, -KEEP_DAYS - 1);
    if (d && d < late) out.stale_hashes = d;
    for (const x of full ?? []) {
      const r = at.get(x.day);
      if (r) r.full = true;
    }
    if (reps) {
      out.reports = true;
      for (const x of reps) {
        const r = at.get(x.d);
        if (r) r.reports = x.n;
      }
    }
    if (a?.[0]) out.claimed = a[0].n;
    if (b?.[0]) out.early_held = b[0].n;
  }
  const [npm, gh, ack] = await Promise.all([
    tryAll(() => downloadDays(today, get)),
    tryAll(() => get("https://api.github.com/repos/synthfide/synthfide")),
    tryAll(() => get("https://synthfide.com/agents/api/acknowledged.json")),
  ]);
  const ids = (ack as { ids?: unknown } | undefined)?.ids;
  if (Array.isArray(ids)) out.acknowledged = ids.length;
  const st = (gh as { stargazers_count?: unknown } | undefined)?.stargazers_count;
  if (npm) out.npm_week = npm.reduce((sum, r) => sum + r.downloads, 0);
  if (typeof st === "number") out.github_stars = st;
  return out;
}

/** AI-app networks that checked, by week (Monday, UTC) and channel: the finished weeks kept by the hourly run and the
 * current week so far. rows is null for a finished week that was not kept; full: a day of the week reached its record
 * limit. Channel counts are lower bounds. */
export const WEEKS = 6;
export type ChanRow = { via: string; m: string; networks: number };
export type Week = { week: string; live: boolean; full: boolean; paused: boolean; rows: ChanRow[] | null };
export type Channels = { weeks: Week[]; since: string | null; stale?: string };
export async function channels(db: DB | undefined, today: string): Promise<Channels | undefined> {
  if (!db) return;
  const now = weekOf(today),
    from = addDays(now, -7 * (WEEKS - 1));
  const q = <T>(sql: string, ...v: unknown[]) =>
    tryAll(() =>
      db
        .prepare(sql)
        .bind(...v)
        .all<T>(),
    ).then((r) => r?.results);
  const [done, live, full, old, paused, start] = await Promise.all([
    q<ChanRow & { week: string }>("SELECT week, via, m, networks FROM chan_weeks WHERE week >= ?1", from),
    q<ChanRow>(
      `SELECT via, m, count(DISTINCT kid || ' ' || hash) AS networks FROM chan_nets WHERE day >= ?1 GROUP BY via, m
      UNION ALL SELECT '*', '*', count(DISTINCT kid || ' ' || hash) FROM chan_nets WHERE day >= ?1`,
      now,
    ),
    q<{ day: string }>(FULL, from, MOST, ROWS_MAX),
    q<{ d: string | null }>(
      "SELECT min(day) AS d FROM (SELECT day FROM chan_nets WHERE day < ?1 UNION ALL SELECT day FROM usage_nets WHERE day < ?1)",
      addDays(today, -KEEP_DAYS - 1),
    ),
    q<{ day: string }>("SELECT day FROM chan_paused WHERE day >= ?1", from),
    q<{ day: string }>("SELECT day FROM chan_start"),
  ]);
  if (!done || !live || !full || !old || !paused || !start) return; // never a page that looks fine with a part missing
  const since = start[0]?.day ?? null;
  const weeks: Week[] = [];
  for (let k = 0; k < WEEKS; k++) {
    const w = addDays(now, -7 * k),
      next = addDays(w, 7),
      kept = done.filter((r) => r.week === w);
    const rows = k === 0 ? (since ? live : null) : kept.some((r) => r.via === "*") ? kept : null;
    weeks.push({
      week: w,
      live: k === 0,
      full: full.some((x) => x.day >= w && x.day < next),
      paused: paused.some((x) => x.day >= w && x.day < next),
      rows: rows && rows.map((r) => ({ via: r.via, m: r.m, networks: Number(r.networks) })),
    });
  }
  return { weeks, since, ...(old[0]?.d ? { stale: old[0].d } : {}) };
}

export async function fetchJson(u: string): Promise<unknown> {
  const r = await fetch(u, {
    headers: { "user-agent": "synthfide-usage-page", accept: "application/json" },
    signal: AbortSignal.timeout(3000),
  });
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
