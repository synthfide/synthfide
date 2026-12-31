import { randomBytes } from "node:crypto";
import { z } from "zod";
import type { DB } from "./claim.js";
import {
  authorizedReceipt,
  canLink,
  cardHash,
  did,
  receiptHash,
  resultOf,
  signedReceipt,
  signedStatement,
  storedCard,
  verifies,
} from "./identity.js";

type Identity = { id: string; signing: string; recovery: string; first_at: string; stopped_at: string | null };
export const identity = (db: DB, id: string) =>
  db.prepare("SELECT id,signing,recovery,first_at,stopped_at FROM sf_identities WHERE id=?").bind(id).first<Identity>();

// A previously used signing key cannot be reactivated. Retired stop keys stay reserved too.
const unused = (arg: string) => `NOT EXISTS (SELECT 1 FROM sf_statements WHERE signing=${arg})
  AND NOT EXISTS (SELECT 1 FROM sf_statements WHERE json_extract(statement,'$.message.stopKey')=${arg}
    OR json_extract(statement,'$.message.newStop')=${arg})`;
export const siteLifetime = 3 * 86_400_000;
/** A real time that is not too old and, a few minutes for clocks aside, not in the future. / 时间有效、不太旧，也不在将来。 */
/** The moment a date or time names, NaN when it names none (30 February does not become 2 March). */
export function moment(at: unknown): number {
  const m =
    typeof at === "string"
      ? /^(\d{4}|\+\d{6})-(\d\d)-(\d\d)(?:T\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d))?$/i.exec(at)
      : null;
  return m && +m[3] >= 1 && +m[3] <= new Date(Date.UTC(+m[1], +m[2], 0)).getUTCDate() ? Date.parse(m[0]) : NaN;
}
export const recent = (at: unknown, life = siteLifetime, now = Date.now()) => {
  const t = moment(at);
  return t >= now - life && t <= now + 5 * 60_000;
};
const cutoff = (now: number) => new Date(now - siteLifetime).toISOString();

function expiredLinks(db: DB, now: number, card?: string) {
  return db
    .prepare(
      `UPDATE sf_links SET ended_at=max(started_at,
    (SELECT strftime('%Y-%m-%dT%H:%M:%fZ',observed_at,'+3 days') FROM sf_sites WHERE card=sf_links.card))
    WHERE ended_at IS NULL AND card IN
      (SELECT card FROM sf_sites WHERE observed_at<? ${card ? "AND card=?" : ""})`,
    )
    .bind(cutoff(now), ...(card ? [card] : []));
}

// Run during the authenticated daily scan, including days without a successful card read.
export async function expireSites(db: DB, now = Date.now()) {
  await expiredLinks(db, now).run();
}

// Called only by the authenticated site scan. Lookups never write observations.
const scan = z.strictObject({
  card: storedCard,
  at: z.iso.datetime(),
  claim: z
    .strictObject({
      id: z.string().regex(/^did:key:z6Mk[1-9A-HJ-NP-Za-km-z]{44}$/),
      fingerprint: z.string().regex(/^[0-9a-f]{64}$/),
    })
    .nullable(),
});
export async function observeSite(db: DB, input: unknown) {
  const parsed = scan.safeParse(input);
  if (!parsed.success) return false;
  const { card, at, claim } = parsed.data;
  const stamp = new Date(at).toISOString();
  if (Date.parse(stamp) > Date.now() + 60000) return false;
  const observation = db
    .prepare(
      `INSERT INTO sf_sites(card,declared,fingerprint,observed_at,observation)
    SELECT ?1,?2,?3,?4,?5 WHERE (?2 IS NOT NULL OR EXISTS(SELECT 1 FROM sf_sites WHERE card=?1))
      AND (?7 OR EXISTS(SELECT 1 FROM sf_links WHERE card=?1 AND ended_at IS NULL))
    ON CONFLICT(card) DO UPDATE SET declared=excluded.declared, fingerprint=excluded.fingerprint,
      observed_at=excluded.observed_at, observation=CASE
        WHEN declared IS excluded.declared AND fingerprint IS excluded.fingerprint AND observed_at>=?6 THEN observation ELSE excluded.observation END
    WHERE excluded.observed_at > observed_at`,
    )
    .bind(
      card,
      claim?.id ?? null,
      claim?.fingerprint ?? null,
      stamp,
      randomBytes(32).toString("hex"),
      cutoff(Date.parse(stamp)),
      Number(canLink(card)),
    );
  const [, result] = await db.batch([expiredLinks(db, Date.parse(stamp), card), observation]);
  return !!(result as { meta: { changes: number } }).meta.changes;
}

export async function statement(db: DB, body: unknown, now = new Date()) {
  const parsed = signedStatement.safeParse(body);
  if (!parsed.success) return false;
  const e = parsed.data,
    m = e.message,
    at = now.toISOString(),
    raw = JSON.stringify(e);
  if (m.kind === "publish" && "signature" in e && "stopSignature" in e) {
    if (!verifies(m.id, m, e.signature) || !verifies(m.stopKey, m, e.stopSignature)) return false;
    return !!(
      await db
        .prepare(
          `INSERT INTO sf_identities(id,signing,recovery,first_at,changed_at,statement)
      SELECT ?1,?1,?2,?3,?3,?4 WHERE ${unused("?1")} AND ${unused("?2")}`,
        )
        .bind(m.id, m.stopKey, at, raw)
        .run()
    ).meta.changes;
  }
  const row = await identity(db, m.id);
  if (!row || row.stopped_at) return false;
  if (m.kind === "website" && "signature" in e) {
    const when = Date.parse(m.effective);
    if (when > +now || when < +now - 600_000 || !verifies(row.signing, m, e.signature)) return false;
    const live = `SELECT 1 FROM sf_sites s JOIN sf_identities i ON i.id=?1
      WHERE s.card=?2 AND s.observation=?3 AND s.version+1=?4 AND s.declared=i.id
      AND i.signing=?5 AND i.stopped_at IS NULL`;
    const sql =
      m.operation === "link"
        ? `INSERT INTO sf_links(id,card,version,signing,started_at,statement,card_hash)
        SELECT ?1,?2,?4,?5,?6,?7,?9 WHERE EXISTS(${live} AND s.observed_at>=?8)
        AND NOT EXISTS(SELECT 1 FROM sf_links WHERE card=?2 AND ended_at IS NULL)`
        : `UPDATE sf_links SET ended_at=?6,ending=?7 WHERE card=?2 AND id=?1 AND ended_at IS NULL AND EXISTS(${live})`;
    return !!(
      await db
        .prepare(sql)
        .bind(
          m.id,
          m.card,
          m.observation,
          m.version,
          row.signing,
          at,
          raw,
          ...(m.operation === "link" ? [cutoff(+now), cardHash(m.card)] : []),
        )
        .run()
    ).meta.changes;
  }
  if (!("stopSignature" in e) || !verifies(row.recovery, m, e.stopSignature)) return false;
  if (m.kind === "replace_stop" && "replacementSignature" in e) {
    if (row.recovery !== m.oldStop || !verifies(m.newStop, m, e.replacementSignature)) return false;
    return !!(
      await db
        .prepare(
          `UPDATE sf_identities SET recovery=?1,changed_at=?2,statement=?3
      WHERE id=?4 AND recovery=?5 AND stopped_at IS NULL AND ${unused("?1")}`,
        )
        .bind(m.newStop, at, raw, m.id, m.oldStop)
        .run()
    ).meta.changes;
  }
  if (m.kind === "stop") {
    return !!(
      await db
        .prepare(
          `UPDATE sf_identities SET stopped_at=?1,changed_at=?1,statement=?2
      WHERE id=?3 AND recovery=?4 AND stopped_at IS NULL`,
        )
        .bind(at, raw, m.id, row.recovery)
        .run()
    ).meta.changes;
  }
  if (
    m.kind !== "rotate" ||
    !("newSignature" in e) ||
    row.signing !== m.oldKey ||
    !verifies(m.oldKey, m, e.signature) ||
    !verifies(m.newKey, m, e.newSignature)
  )
    return false;
  return !!(
    await db
      .prepare(
        `UPDATE sf_identities SET signing=?1,changed_at=?2,statement=?3
    WHERE id=?4 AND signing=?5 AND recovery=?6 AND stopped_at IS NULL AND ${unused("?1")}`,
      )
      .bind(m.newKey, at, raw, m.id, m.oldKey, row.recovery)
      .run()
  ).meta.changes;
}

export async function uploadReceipt(db: DB, body: unknown, now = new Date()) {
  const parsed = authorizedReceipt.safeParse(body);
  if (!parsed.success) return null;
  const { authorization, ...receipt } = parsed.data;
  const { message: m, signature } = authorization;
  if (
    m.receipt !== receiptHash(receipt.message) ||
    m.expires <= +now ||
    m.expires > +now + 600000 ||
    ![receipt.message.client, receipt.message.provider].includes(m.id)
  )
    return null;
  const row = await identity(db, m.id);
  if (!row || row.stopped_at || !verifies(row.signing, m, signature)) return null;
  return recordReceipt(db, receipt, now);
}

export async function recordReceipt(db: DB, body: unknown, now = new Date()) {
  const parsed = signedReceipt.safeParse(body);
  if (!parsed.success) return null;
  const e = parsed.data,
    m = e.message,
    at = now.toISOString();
  if (m.scope !== "public" || m.date > at.slice(0, 10)) return null;
  const [p, c] = await Promise.all([identity(db, m.provider), identity(db, m.client)]);
  if (
    !p ||
    !c ||
    p.stopped_at ||
    c.stopped_at ||
    !verifies(p.signing, m, e.providerSignature) ||
    !verifies(c.signing, m, e.clientSignature)
  )
    return null;
  const hash = receiptHash(m);
  // Recheck both live keys, the exact predecessor, roles and vacancy under one SQLite write lock.
  const r = await db
    .prepare(
      `INSERT INTO sf_receipts
    (cooperation, version, hash, provider, client, provider_key, client_key, result, first_at, recorded_at, envelope)
    SELECT ?1,?2,?3,p.id,c.id,p.signing,c.signing,?8,coalesce(prev.first_at,?9),?9,?10
    FROM sf_identities p JOIN sf_identities c ON c.id=?5
    LEFT JOIN sf_receipts prev ON prev.cooperation=?1 AND prev.version=?2-1
    WHERE p.id=?4 AND p.signing=?6 AND c.signing=?7 AND p.stopped_at IS NULL AND c.stopped_at IS NULL
      AND (?2=1 OR (prev.hash=?11 AND prev.provider=p.id AND prev.client=c.id))
      AND NOT EXISTS (SELECT 1 FROM sf_receipts WHERE cooperation=?1 AND version>=?2)`,
    )
    .bind(
      m.cooperation,
      m.version,
      hash,
      m.provider,
      m.client,
      p.signing,
      c.signing,
      resultOf(m),
      at,
      JSON.stringify(e),
      m.previous,
    )
    .run();
  return r.meta.changes ? { hash, recorded_at: at } : null;
}

const subjects = `(provider=?1 OR client=?1)`;
const current = `${subjects} AND NOT EXISTS (SELECT 1 FROM sf_receipts newer
  WHERE newer.cooperation=r.cooperation AND newer.version>r.version)`;
const DAY = 86_400_000;
const PAGE = 20;
const linkRequest = z.strictObject({ id: did, hash: z.string().regex(/^[0-9a-f]{64}$/) });
export const legacyLinkRequest = z.strictObject({ id: did, offset: z.int().nonnegative() });
// Keep older paths out of requests. Return only the two fields needed to sign an unlink.
export async function activeLink(db: DB, input: unknown, now = Date.now()) {
  const parsed = linkRequest.safeParse(input);
  if (!parsed.success) return null;
  const { id, hash } = parsed.data;
  const link = await db
    .prepare(
      `SELECT s.observation,s.version FROM sf_links l
    JOIN sf_sites s ON s.card=l.card AND s.declared=l.id AND s.version=l.version
    WHERE l.id=? AND l.card_hash=? AND l.ended_at IS NULL AND s.observed_at>=? LIMIT 1`,
    )
    .bind(id, hash, cutoff(now))
    .first<{ observation: string; version: number }>();
  return { link };
}
type Summary = {
  total: number;
  partners: number;
  largest: number;
  young: number;
  exclusive: number;
  recent: number;
  same_week: number;
  accepted: number;
  rejected: number;
  pending: number;
  disagree: number;
  not_delivered: number;
};
type Stored = {
  envelope: string;
  hash: string;
  first_at: string;
  recorded_at: string;
  provider_key: string;
  client_key: string;
  result: string;
};

export type CardTarget = string | { domain: string } | null;
export async function records(
  db: DB,
  id: string,
  offset = 0,
  now = Date.now(),
  statementOffset = 0,
  target: CardTarget = null,
) {
  // Role membership cannot change, so even an older row proves a partner worked with someone else.
  const summary = db
    .prepare(
      `WITH latest AS (
    SELECT result,first_at,CASE WHEN provider=?1 THEN client ELSE provider END partner FROM sf_receipts r WHERE ${current}
  ), peers AS (SELECT partner,count(*) n FROM latest GROUP BY partner),
  weeks AS (SELECT date(first_at,'-6 days','weekday 1') monday,count(*) n FROM latest WHERE first_at>=?2 GROUP BY monday)
  SELECT count(*) total, (SELECT count(*) FROM peers) partners, (SELECT coalesce(max(n),0) FROM peers) largest,
    (SELECT count(*) FROM peers JOIN sf_identities ON id=partner WHERE first_at>?3) young,
    (SELECT count(*) FROM peers WHERE NOT EXISTS
      (SELECT 1 FROM sf_receipts WHERE (provider=partner AND client<>?1) OR (client=partner AND provider<>?1))) exclusive,
    (SELECT coalesce(sum(n),0) FROM weeks) recent, (SELECT coalesce(max(n),0) FROM weeks) same_week,
    count(*) FILTER(WHERE result='accepted') accepted, count(*) FILTER(WHERE result='rejected') rejected,
    count(*) FILTER(WHERE result='pending') pending, count(*) FILTER(WHERE result='disagree') disagree,
    count(*) FILTER(WHERE result='not_delivered') not_delivered FROM latest`,
    )
    .bind(id, new Date(now - 90 * DAY).toISOString(), new Date(now - 30 * DAY).toISOString());
  const detail = db
    .prepare(
      `SELECT envelope,hash,first_at,recorded_at,provider_key,client_key,result
    FROM sf_receipts WHERE ${subjects} ORDER BY first_at DESC,cooperation,version DESC LIMIT ?2 OFFSET ?3`,
    )
    .bind(id, PAGE + 1, offset);
  const history = db
    .prepare("SELECT recorded_at,statement FROM sf_statements WHERE id=? ORDER BY n DESC LIMIT ? OFFSET ?")
    .bind(id, PAGE + 1, statementOffset);
  const state = db.prepare("SELECT id,signing,recovery,first_at,stopped_at FROM sf_identities WHERE id=?").bind(id);
  const stamp = db
    .prepare(
      `SELECT (SELECT max(n) FROM sf_statements WHERE id=?1) AS identity_revision,
    (SELECT max(rowid) FROM sf_receipts WHERE ${subjects}) AS receipt_revision`,
    )
    .bind(id);
  // Only these four addresses share the domain's profile id.
  const cards =
    target === null || typeof target === "string"
      ? [target]
      : [
          target.domain,
          target.domain + "/",
          target.domain + "/.well-known/agent-card.json",
          target.domain + "/.well-known/agent.json",
        ];
  const candidates = `FROM sf_sites WHERE card IN (${cards.map(() => "?").join(",")})
    ORDER BY declared IS NOT NULL DESC, observed_at DESC, card`;
  const site = db
    .prepare(`SELECT card,observation,version,declared,fingerprint,observed_at ${candidates}`)
    .bind(...cards);
  const selected = cards.length === 1 ? "?" : `(SELECT card ${candidates} LIMIT 1)`;
  const links = db
    .prepare(
      `SELECT card,version,signing,started_at,ended_at,statement,ending FROM sf_links
    WHERE id=? AND card=${selected} ORDER BY version DESC LIMIT ?`,
    )
    .bind(id, ...cards, PAGE + 1);
  const before = db
    .prepare(
      `SELECT (SELECT count(*) FROM sf_earlier WHERE id=?1) stopped,
    count(*) FILTER(WHERE result='rejected') rejected, count(*) FILTER(WHERE result='not_delivered') not_delivered, count(*) FILTER(WHERE result='disagree') disagree
    FROM sf_receipts r WHERE (provider IN (SELECT earlier FROM sf_earlier WHERE id=?1) OR client IN (SELECT earlier FROM sf_earlier WHERE id=?1))
      AND NOT EXISTS (SELECT 1 FROM sf_receipts newer WHERE newer.cooperation=r.cooperation AND newer.version>r.version)`,
    )
    .bind(id);
  type Rows<T> = { results: T[] };
  const [stats, page, statements, ident, revision, sites, periods, past] = (await db.batch([
    summary,
    detail,
    history,
    state,
    stamp,
    site,
    links,
    before,
  ])) as [
    Rows<Summary>,
    Rows<Stored>,
    Rows<{ recorded_at: string; statement: string }>,
    Rows<Identity>,
    Rows<object>,
    Rows<{
      card: string;
      observation: string;
      version: number;
      declared: string | null;
      fingerprint: string | null;
      observed_at: string;
    }>,
    Rows<{
      card: string;
      version: number;
      signing: string;
      started_at: string;
      ended_at: string | null;
      statement: string;
      ending: string | null;
    }>,
    Rows<{ stopped: number; rejected: number; not_delivered: number; disagree: number }>,
  ];
  const { total, partners, largest, young, exclusive, recent, same_week, ...results } = stats.results[0];
  const site_conflict = new Set(sites.results.map((s) => s.declared).filter(Boolean)).size > 1;
  const observed = site_conflict ? null : (sites.results[0] ?? null);
  const matching = site_conflict ? [] : periods.results;
  return {
    identity: (ident.results[0] as Identity | undefined) ?? null,
    revision: revision.results[0],
    site: observed,
    site_conflict,
    older_periods: matching.length > PAGE,
    periods: matching.slice(0, PAGE).map((r) => ({
      ...r,
      ended_at:
        r.ended_at ??
        (observed && observed.observed_at < cutoff(now)
          ? new Date(Math.max(Date.parse(r.started_at), Date.parse(observed.observed_at) + siteLifetime)).toISOString()
          : null),
      statement: JSON.parse(r.statement),
      ending: r.ending && JSON.parse(r.ending),
    })),
    next_statement_offset: statements.results.length > PAGE ? statementOffset + PAGE : null,
    total,
    partners,
    results,
    largest_share: total ? largest / total : null,
    under_30d_share: partners ? young / partners : null,
    exclusive_partners: exclusive,
    recent_90d: recent,
    most_in_one_week: same_week,
    // Totals only: which earlier numbers they were stays private.
    ...(past.results[0].stopped ? { earlier_numbers: past.results[0] } : {}),
    statements: statements.results
      .slice(0, PAGE)
      .map(({ recorded_at, statement }) => ({ recorded_at, ...JSON.parse(statement) })),
    receipts: page.results.slice(0, PAGE).map(({ envelope, ...info }) => ({ ...info, ...JSON.parse(envelope) })),
    next_offset: page.results.length > PAGE ? offset + PAGE : null,
  };
}
export const historyRequest = z.strictObject({ id: did });
/** The public history of a number in short: totals, and the latest jobs as they stand now. */
export async function history(db: DB, id: string) {
  const { identity: known, total, partners, results, receipts, next_offset } = await records(db, id),
    seen = new Set<string>();
  return {
    known: !!known,
    total,
    partners,
    results,
    more: next_offset !== null,
    jobs: receipts
      .filter((r) => !seen.has(r.message.cooperation) && seen.add(r.message.cooperation))
      .map((r) => ({
        date: r.message.date,
        work: r.message.work,
        result: r.result,
        partner: r.message.provider === id ? r.message.client : r.message.provider,
      })),
  };
}
export type Records = Awaited<ReturnType<typeof records>>;
