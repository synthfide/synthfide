import { agentResult, findAgent, type AgentReader, type AgentQuery, type Found } from "./agentcheck.js";
import { assess, canonicalCard, checkAction, type AgentProfile } from "./agents.js";
import type { Lang } from "./data.js";
import { validFields } from "./query-fields.js";
import { association, did, verifies } from "./identity.js";
import { recent, type CardTarget, type Records } from "./records.js";

export interface IdentityQuery extends AgentQuery {
  website?: string;
  confirmation?: "failed" | "key_only";
  offset?: number;
  statement_offset?: number;
}
export const notice = {
  en: "These are statements signed by both sides. Synthfide has not verified that the work took place. Different numbers may belong to one person. Past results do not guarantee the next one. Unchanged public content cannot tell us if a website changed hands.",
  zh: "这些是双方签名的声明，Synthfide 没有核实合作真实发生。不同编号可能属于同一个人。历史不保证下一次。公开内容完全相同时，仅凭这些内容无法识别网站是否换了主人。",
};
export { decide, conclusion, type Evidence } from "./cooperation-decision.js";
import { conclusion } from "./cooperation-decision.js";

export function link(p: AgentProfile | null, id: string, records: Records | null) {
  const site = records?.site,
    d = p?.identity?.website_statement,
    period = records?.periods[0];
  const row = records?.identity;
  if (
    !site ||
    !row ||
    row.stopped_at ||
    !d ||
    !p ||
    site.card !== p.url ||
    p.identity?.domain_claim !== "verified" ||
    p.reliability?.reachable !== true ||
    d.id !== id ||
    site.declared !== id ||
    site.fingerprint !== d.fingerprint ||
    !period ||
    period.ended_at ||
    period.signing !== row.signing ||
    period.card !== p.url ||
    !recent(site.observed_at)
  )
    return false;
  const m = association.safeParse(period.statement.message);
  return (
    m.success &&
    m.data.id === id &&
    m.data.operation === "link" &&
    m.data.card === p.url &&
    m.data.observation === site.observation &&
    m.data.version === site.version &&
    verifies(row.signing, m.data, period.statement.signature)
  );
}

export async function identityCheck(
  reader: AgentReader,
  q: IdentityQuery,
  lang: Lang,
  load: (id: string, offset: number, statementOffset: number, card: CardTarget) => Promise<Records>,
  known?: AgentProfile,
) {
  if (!validFields({ ...q, lang })) throw Error();
  const zh = lang === "zh",
    id = did.parse(q.agent);
  let unavailable = false;
  const profile =
    known ??
    (q.website
      ? ((
          await findAgent(reader, q.website).catch(() => {
            unavailable = true;
            return null;
          })
        )?.p ?? null)
      : null);
  const card =
    profile?.url ?? (q.website ? canonicalCard(/^https:/i.test(q.website) ? q.website : "https://" + q.website) : null);
  const target = !profile && card && /^https:\/\/[^/]+$/.test(card) ? { domain: card } : card;
  const records = await load(id, q.offset ?? 0, q.statement_offset ?? 0, target).catch(() => null);
  const row = records?.identity;
  const base = assess(profile, q),
    declaration = profile?.identity?.website_statement;
  const numbers = new Set([declaration?.id, records?.site?.declared].filter(Boolean));
  const disagree = records?.site_conflict || numbers.size > 1;
  const otherNumber = disagree || (numbers.size === 1 && !numbers.has(id));
  const conflict = profile?.identity?.citation === "mismatch" || otherNumber;
  const linked = !conflict && link(profile, id, records) && !base.reasons.includes("DATA_STALE");
  const action = checkAction(q);
  const payeeMissing = action === "pay" && !(linked && base.facts.includes("PAYEE_MATCHES_DECLARATION"));
  const evidence = { base: base.status, linked, conflict, stopped: !!row?.stopped_at, payeeMissing };
  const codes = [...(q.website ? base.reasons : ["NO_WEBSITE"])];
  if (!records || unavailable) codes.push("UNAVAILABLE");
  else if (!row) codes.push("NO_IDENTITY");
  if (evidence.stopped) codes.push("STOPPED");
  if (otherNumber) codes.push(disagree ? "NUMBER_DISAGREEMENT" : "OTHER_NUMBER");
  if (conflict) codes.push("CONFLICT");
  else if (q.website && !linked) codes.push("UNLINKED");
  if (payeeMissing) codes.push("PAYEE_UNCONFIRMED");
  return {
    ...conclusion(evidence, q.confirmation, codes, lang),
    action,
    looked_up: id,
    evidence,
    observed_claim:
      !conflict &&
      records?.site?.declared === id &&
      records.site.card === profile?.url &&
      declaration?.id === id &&
      recent(records.site.observed_at) &&
      records.site.fingerprint === declaration.fingerprint,
    association: otherNumber ? "other_number" : linked ? "verified" : declaration ? "website_only" : "none",
    profile: linked ? (profile?.page ?? null) : null,
    records,
    disclaimer: notice[lang],
    ...(!records || records.total
      ? {}
      : { empty: zh ? "暂无可核实的合作记录" : "No verifiable cooperation records yet." }),
  };
}

export type Lookup = (
  query: IdentityQuery,
  lang: Lang,
  known?: AgentProfile,
) => Promise<Awaited<ReturnType<typeof identityCheck>>>;
// Keep the normal website result. Never attach records from a one-sided or stale statement.
export async function websiteResult(found: Found, q: IdentityQuery, lang: Lang, disclaimer: string, lookup: Lookup) {
  const number = found.p?.identity?.website_statement?.id;
  if (!number) return null;
  const { website_statement, ...identity } = found.p!.identity!;
  const ordinary = agentResult({ ...found, p: { ...found.p!, identity } }, q, lang, disclaimer).data;
  const noContacts = { reach: null, connect_prompt: null, connect_prompt_both: null };
  if (!did.safeParse(number).success)
    return {
      ...ordinary,
      ...noContacts,
      association: "website_only",
      ...conclusion(
        {
          base: ordinary.status,
          linked: false,
          conflict: true,
          stopped: false,
          payeeMissing: ordinary.action === "pay",
        },
        q.confirmation,
        ["INVALID_WEBSITE_NUMBER", "CONFLICT"],
        lang,
      ),
    };
  const check = await lookup({ ...q, agent: number, website: found.p!.url }, lang, found.p!);
  const { status, reasons, explanation, next, evidence } = check;
  if (
    !evidence.linked ||
    check.records?.site?.card !== found.p!.url ||
    check.records.site.fingerprint !== website_statement?.fingerprint
  )
    return {
      ...ordinary,
      ...(status === "mismatch" ? noContacts : {}),
      status,
      reasons,
      explanation,
      next,
      association: check.association,
    };
  return { ...ordinary, ...check, ...(status === "mismatch" ? noContacts : {}), looked_up: ordinary.looked_up, number };
}

export const remoteLookup: Lookup = async (q, lang) => {
  if (!validFields({ ...q, lang })) throw Error();
  const r = await fetch("https://mcp.synthfide.com/agent", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ ...q, agent: did.parse(q.agent), lang }),
    redirect: "error",
    cache: "no-store",
    credentials: "omit",
  });
  if (!r.ok) throw Error();
  return (await r.json()) as Awaited<ReturnType<Lookup>>;
};
