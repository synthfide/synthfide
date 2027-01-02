// Product feedback: one store for every channel (MCP tool, website, plain HTTP), deduplicated per day, scrubbed of
// secrets and personal data, kept apart from scoring. Feedback never changes a score.
// 产品反馈：所有渠道共用一个存储，按天去重、去除密钥和个人信息，与评分完全隔离；反馈永远不会改变分数。
import { echoOf, parseTarget, trimWs } from "./lookup.js";
import { LABELS } from "./data.js";

export const KINDS = [
  "broken",
  "missing",
  "confusing",
  "idea",
  "helpful",
  "wrong_data",
  "add_request",
  "vote",
  "other",
] as const;
export const AGENT_KINDS = ["broken", "missing", "confusing", "idea", "helpful", "wrong_data", "other"] as const;
export const IMPACTS = ["blocked", "workaround", "friction"] as const;
export const VOTES = ["useful", "not_useful"] as const;
export const REASONS = [
  "inaccurate",
  "missing_info",
  "unclear",
  "decided",
  "saved_time",
  "found_risk",
  "other",
] as const;
export const INTENTS = ["discover", "verify", "compare", "audit", "monitor", "integrate", "other"] as const;
export const STATES = ["received", "rechecked", "unchanged", "now_listed", "fixed", "declined"] as const;
export type Kind = (typeof KINDS)[number];
export type State = (typeof STATES)[number];
export type Source = "agent" | "web" | "http";

export const MAX_MESSAGE = 2000;
export const KEEP_DAYS = 30; // a report, with its text, is deleted after 30 days; only counts are kept longer
export const FEEDBACK_URL = "https://mcp.synthfide.com/feedback";
export const STATUS_PAGE = "https://mcp.synthfide.com/feedback/status?ref=";

export interface Store {
  get(key: string): Promise<string | null>;
  put(key: string, value: string, opts?: { expirationTtl?: number }): Promise<void>;
}

export type Note = { en: string; zh: string };
export interface Report {
  ref: string;
  created: string;
  updated: string;
  day: string;
  source: Source;
  kind: Kind;
  count: number;
  message?: string;
  steps?: [number, string, number][];
  impact?: string;
  tool?: string;
  vote?: string;
  reason?: string;
  target?: string;
  server?: string;
  agent?: string;
  check?: string;
  check_status?: string;
  page?: string;
  lang: "en" | "zh";
  status: State;
  note?: Note;
}

export type Input = Partial<
  Record<
    | "message"
    | "steps"
    | "kind"
    | "impact"
    | "tool"
    | "vote"
    | "reason"
    | "target"
    | "server"
    | "check"
    | "check_status"
    | "page"
    | "lang"
    | "ref"
    | "agent",
    unknown
  >
>;

const PEM = /-----BEGIN [A-Z ]*PRIVATE KEY-----[^]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)/g;
const SECRET = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}/g,
  /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}/g,
  /\b(?:glpat|glptt|gldt)-[A-Za-z0-9_-]{20,}/g,
  /\b(?:npm|hf|dop_v1|shpat|shpss)_[A-Za-z0-9]{20,}/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}/g,
  /\bgithub_pat_[A-Za-z0-9_]{20,}/g,
  /\bxox[abprs]-[A-Za-z0-9-]{10,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}/g, // JWT
  /\b(?:0x)?[0-9a-fA-F]{64}\b/g, // raw private keys
  /\b[A-Za-z0-9+/_-]{40,}={0,2}/g, // any other long opaque string
];
const EMAIL = /[^\s@<>()[\]"'`,;:]+@[^\s@<>()[\]"'`,;:/]+\.[^\s@<>()[\]"'`,;:/.]{2,}/gu;
// international (+...) and mainland mobile numbers, also written in groups or with brackets
// also North American numbers without the country code and mainland landlines (010-12345678)
const PHONE =
  /(?<![\w.\/-])\+\d[\d ().-]{7,}\d(?!\w|\.\d)|(?<!\d)1[3-9](?:[ .-]?\d){9}(?!\d)|(?<![\w.-])[2-9]\d{2}[2-9]\d{6}(?![\w.-])|(?<![\w-])(?:\(\d{3}\)\s?|\d{3}[-.])\d{3}[-.]\d{4}(?![\w-])|(?<![\w-])0\d{2,3}-\d{7,8}(?![\w-])/g;
const FILLER = /^(?:n\/?a|none|null|nil|test(?:ing)?|asdf+|qwer(?:ty)?|xxx+|\.+|-+|ok|无|没有|测试)$/i;

// A line that looks like it carries a credential is removed whole, with any lines that continue it (indented, or
// inside a quote it opened). Rules that try to find where a secret ends inside a line always miss a form.
const KEYWORD = String.raw`(?:pass(?:word|phrase|wd)?|pwd|secrets?|(?:access|refresh|auth|api|id|session)?[_ -]?tokens?(?:[_ -]?id)?|(?:api|access|secret|signing|encryption)[_ -]?keys?|private[_ -]?keys?|client[_ -]?secret|auth(?:orization)?|credentials?|cookies?|session(?:[_ -]?id)?|mnemonic|seed[_ -]?phrase|otp|pin|passcode|x-[a-z-]*(?:key|token|auth))`;
const KEY_LINE = new RegExp(
  String.raw`(?:^|[^a-z0-9])${KEYWORD}["'”’」』\\\]\s]*(?:[:=：]|%3d)|--${KEYWORD}[\s=]`,
  "i",
);
// an auth scheme in any case, then a value that looks like a credential: a digit or symbol, a lower-case letter
// followed by a capital (as in base64), or 20 characters or more. "Basic search" and "token limits" stay.
const ci = (w: string) => [...w].map((c) => `[${c}${c.toUpperCase()}]`).join("");
const SCHEME_LINE = new RegExp(
  String.raw`\b(?:${["bearer", "basic", "digest", "token", "apikey"].map(ci).join("|")})\s+["']?(?=\S*(?:[0-9._~+/=!-]|[a-z][A-Z])|\S{20})\S{6,}`,
);
const OTHER_LINES = [
  /\b(?:bearer|digest|apikey)\s+\S{6,}/i,
  /\b[A-Z0-9_]*(?:PASSWORD|PASSWD|PWD|SECRET|TOKEN|KEY|CREDENTIALS?)[A-Z0-9_]*\s*=/, // environment variables
  /\b[a-z]+(?:[A-Z][a-z]*)*(?:Key|Secret|Token|Password|Passwd|Credentials?)(?:[A-Z][a-z]*)*["'\\\]\s]*[:=]/, // accessKeyId=, secretAccessKey:
  /(?:密码|口令|密钥|私钥|助记词|验证码|令牌|动态码)\s*(?:[:：=]|(?:是|为)\s*[\x21-\x7e]{4,})/, // 密码：…, 密码是 Demo123 (not 密码是错的)
  new RegExp(
    String.raw`\b(?:${["password", "passcode", "passphrase", "pin", "otp", "token", "api key", "secret"].map(ci).join("|")})\s+(?:${ci("is")}|${ci("was")}|=)\s+["']?(?=\S*(?:\d|[a-z][A-Z]|[^\w\s"'.,!?]))\S{4,}`,
  ), // "my password is Demo123", not "the token is missing"
  // "my password is sunshine", but not "my password was rejected"
  /\b(?:my|our)\s+(?:password|passcode|passphrase|pin)\s+(?:is|was)\s+(?!(?:not|never|no|rejected|refused|wrong|incorrect|invalid|correct|right|ok|fine|expired|reset|changed|lost|forgotten|missing|empty|blank|too|being|still|accepted|saved|stored|shown|visible|hidden|required|the|a|an|in|on|at|from|for|set|sent)\b)\S/i,
  /\b(?:mysql|mariadb|mongo\w*|psql|redis-cli)\b.*\s-(?:p\S|a\s+\S)/i, // mysql -pX, redis-cli -a X
  /(?:^|\s)(?:-u|--user)[\s=]*[^\s:]+:\S/, // curl -u user:pass
];
const decode1 = (line: string) =>
  line.replace(/%([0-9a-f]{2})/gi, (_, h: string) => String.fromCharCode(parseInt(h, 16)));
const decoded = (line: string) => decode1(decode1(line)); // also double-encoded text
const credentialLine = (line: string) =>
  [line, decoded(line)].some((l) => KEY_LINE.test(l) || SCHEME_LINE.test(l) || OTHER_LINES.some((re) => re.test(l)));
const REMOVED = "[removed: it looked like a credential]";

// quote that opens → the quote that closes it
const QUOTES: Record<string, string> = {
  '"': '"',
  "'": "'",
  "`": "`",
  "“": "”",
  "‘": "’",
  "「": "」",
  "『": "』",
  "«": "»",
};

/** Which closing quote is still awaited at the end of a line, reading it character by character from `open`: a backslash escapes
 * the next character, '' inside single quotes is a quote, an apostrophe between letters (it's) is not a quote, and one after a letter (users') never opens one. */
export function quoteAfter(line: string, open: string): string {
  const letter = (c: string | undefined) => !!c && /[\p{Script=Latin}]/u.test(c); // apostrophes are a Latin-script thing; 是'abc opens
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (c === "\\") {
      i++;
      continue;
    }
    if (c === "'" && letter(line[i - 1]) && (letter(line[i + 1]) || !open)) continue; // it's, users' (never opens)
    if (!open) {
      if (c in QUOTES) open = QUOTES[c];
      continue;
    }
    if (c !== open) continue;
    if (c === "'" && line[i + 1] === "'") {
      i++;
      continue;
    }
    open = "";
  }
  return open;
}

/** Removes from a line that looks like it carries a credential to the end of its paragraph (the next blank line),
 * then any indented lines and any quote still open. Erring on the side of removing more: a value can go on in many
 * ways (an empty first line, a trailing backslash, a quote of any kind), and a report rarely needs that paragraph. */
function dropCredentialLines(text: string): string {
  const out: string[] = [];
  let open = "",
    state: "keep" | "para" | "block" = "keep",
    empty = false;
  const track = (line: string) => {
    open = quoteAfter(decoded(line), open);
  };
  for (const line of text.split("\n")) {
    const blank = !line.trim();
    if (open) {
      track(line);
      continue;
    }
    if (state === "para") {
      if (!blank) {
        track(line);
        empty = false;
        continue;
      }
      if (empty) continue; // "password:" then a blank line: the value is next
      state = "block";
      out.push(line);
      continue;
    }
    if (state === "block" && (blank || /^\s+\S/u.test(line))) {
      track(line);
      continue;
    }
    state = "keep";
    if (line === REMOVED || !credentialLine(line)) {
      out.push(line);
      continue;
    }
    out.push(REMOVED);
    state = "para";
    open = "";
    track(line);
    empty = /(?:[:=：]|%3d)\s*$/i.test(decoded(line));
  }
  return out.join("\n");
}

/** Cut to n UTF-16 units without leaving half of a surrogate pair; lone surrogates become U+FFFD. */
export function fit(text: string, n = Infinity): string {
  return text
    .slice(0, n)
    .replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g, (c, i, all) =>
      i === all.length - 1 && /[\uD800-\uDBFF]/.test(c) ? "" : "\uFFFD",
    );
}

/** Text as it is kept: secrets, e-mail addresses, phone numbers, URL credentials and query strings removed. */
export function scrub(text: string): string {
  let s = fit(text)
    .normalize("NFC")
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, "");
  s = s.replace(PEM, REMOVED); // whole PEM blocks first
  s = dropCredentialLines(s);
  s = s.replace(/%40/gi, "@").replace(/%2e/gi, ".").replace(/%2b/gi, "+"); // encoded e-mail addresses, URL credentials, phones
  s = s.replace(/((?:\w+:)?\/\/)[^\s/]*@/g, "$1"); // URL credentials, also without a scheme
  s = s.replace(/(\S*?)[?#][^\s<>]*=[^\s<>]*/g, "$1").replace(/(\/[^\s?#"'<>]*)[?#][^\s"'<>]+/g, "$1"); // query strings and fragments
  for (const re of SECRET) s = s.replace(re, "[redacted]");
  s = s.replace(EMAIL, "[email]").replace(PHONE, "[number]");
  return trimWs(s.replace(/[ \t]+/g, " ").replace(/\n{3,}/g, "\n\n"));
}

const pick = <T extends readonly string[]>(list: T, v: unknown): T[number] | undefined =>
  typeof v === "string" && (list as readonly string[]).includes(v) ? (v as T[number]) : undefined;
const NAME = /^[A-Za-z0-9][A-Za-z0-9.-]{0,120}\/[A-Za-z0-9._-]{1,120}$/;

/** What a space may say was done (../rooms/page/recent.js). Nothing else is taken, so no other words come in. / 只收这些代号，别的字进不来。 */
export const STEP_CODES = [
  "board",
  "land",
  "helm",
  "turn",
  "water",
  "hit",
  "gather",
  "make",
  "put",
  "remove",
  "mend",
  "hurt",
  "down",
  "wake",
  "lost",
  "back",
] as const;
const MAX_STEPS = 60,
  MAX_SECONDS = 60,
  MAX_COUNT = 999;
export function readSteps(value: unknown): Report["steps"] {
  if (!Array.isArray(value) || !value.length || value.length > MAX_STEPS) return;
  const steps: NonNullable<Report["steps"]> = [];
  for (const row of value) {
    if (!Array.isArray(row) || row.length !== 3) return;
    const [seconds, code, count] = row;
    if (!Number.isInteger(seconds) || seconds < 0 || seconds > MAX_SECONDS) return;
    if (!pick(STEP_CODES, code)) return;
    if (!Number.isInteger(count) || count < 1 || count > MAX_COUNT) return;
    steps.push([seconds, code, count]);
  }
  return steps;
}

/** Validates and scrubs one submission. Returns the fields to keep, or an error message. */
export function clean(
  input: Input,
  source: Source,
):
  | { ok: true; fields: Omit<Report, "ref" | "created" | "updated" | "day" | "count" | "status"> }
  | { ok: false; error: string } {
  if (!input || typeof input !== "object") return { ok: false, error: "send a JSON object" };
  const lang = input.lang === "zh" ? "zh" : "en";
  const vote = pick(VOTES, input.vote),
    reason = pick(REASONS, input.reason);
  let kind = pick(KINDS, input.kind) ?? (vote ? "vote" : "other");
  if (source === "agent" && !pick(AGENT_KINDS, kind)) kind = "other";
  if (kind === "vote" && !vote) return { ok: false, error: "vote must be useful or not_useful" };
  const raw = typeof input.message === "string" ? input.message : "";
  if (raw.length > MAX_MESSAGE * 2)
    return { ok: false, error: `message is too long (at most ${MAX_MESSAGE} characters)` };
  const message = fit(scrub(raw), MAX_MESSAGE);
  const server = typeof input.server === "string" && NAME.test(input.server) ? input.server : undefined;
  // an A2A agent profile id: a host name, optionally with a path, as on synthfide.com/agents/a/<id>/
  const agent =
    typeof input.agent === "string" &&
    /^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?)+(?::\d{1,5})?(?:\/[A-Za-z0-9._~-]{1,100}){0,8}$/.test(
      input.agent,
    ) &&
    input.agent.length <= 300
      ? input.agent
      : undefined;
  const check = typeof input.check === "string" && Object.hasOwn(LABELS, input.check) ? input.check : undefined;
  const check_status =
    typeof input.check_status === "string" && /^(?:pass|miss|na|unknown|partial:\d{1,3})$/.test(input.check_status)
      ? input.check_status
      : undefined;
  let target: string | undefined;
  if (typeof input.target === "string" && trimWs(input.target).length >= 2) {
    const t = trimWs(input.target).slice(0, 4096);
    target = fit(scrub(echoOf(t, parseTarget(t))), 200) || undefined;
  }
  const tool = typeof input.tool === "string" && /^[a-z_]{2,40}$/.test(input.tool) ? input.tool : undefined;
  const impact = pick(IMPACTS, input.impact);
  let page: string | undefined;
  if (typeof input.page === "string") {
    try {
      const u = new URL(input.page);
      if (/(^|\.)synthfide\.com$/.test(u.hostname)) page = u.pathname.slice(0, 300);
    } catch {
      /* not kept */
    }
  }
  const meaningful = message.length >= 3 && !FILLER.test(message.replace(/[\s.!?。！？]+$/u, ""));
  if (kind === "add_request" && !target)
    return { ok: false, error: "target is required: the server's Registry name, package or URL" };
  if (kind === "wrong_data" && !server && !meaningful) return { ok: false, error: "say which server or what is wrong" };
  if (!meaningful && !vote && kind !== "add_request" && kind !== "wrong_data" && !(reason && (server || agent)))
    return { ok: false, error: "message is required: one sentence about the problem, idea or what helped" };
  const steps = source === "web" && readSteps(input.steps);
  const fields = {
    ...(steps ? { steps } : {}),
    source,
    kind,
    lang,
    ...(meaningful ? { message } : {}),
    ...(impact ? { impact } : {}),
    ...(tool ? { tool } : {}),
    ...(vote ? { vote } : {}),
    ...(reason ? { reason } : {}),
    ...(target ? { target } : {}),
    ...(server ? { server } : {}),
    ...(agent ? { agent } : {}),
    ...(check ? { check } : {}),
    ...(check_status ? { check_status } : {}),
    ...(page ? { page } : {}),
  } as const;
  return { ok: true, fields };
}

/** Same report from the same day: merged, so a repeated or shared report is counted, not stored twice. */
export async function digestKey(f: Record<string, unknown>): Promise<string> {
  const msg = typeof f.message === "string" ? f.message.toLowerCase().replace(/\s+/g, " ") : "";
  const basis = [f.kind, f.vote, f.reason, f.server, f.agent, f.check, f.target, f.tool, msg]
    .map((x) => x ?? "")
    .join("\u0001");
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(basis)));
  return Array.from(h.slice(0, 12), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function newRef(): string {
  const a = new Uint8Array(12);
  crypto.getRandomValues(a);
  return "fb_" + Array.from(a, (b) => "abcdefghjkmnpqrstuvwxyz23456789"[b % 31]).join("");
}
export const REF = /^fb_[a-z2-9]{12}$/;

/** The answer a reporter gets at once: what happens next, as it really happens. */
export function receipt(r: Report, merged: boolean): Note {
  const id = r.ref,
    link =
      r.source === "web"
        ? { en: "", zh: "" }
        : { en: ` Status: ${STATUS_PAGE}${id}`, zh: `处理状态：${STATUS_PAGE}${id}` };
  if (r.kind === "vote") return { en: "Recorded. Thank you.", zh: "已记录，谢谢。" };
  if (r.kind === "add_request")
    return {
      en: `Recorded (${id}). Synthfide covers every server in the official MCP Registry. Once this one appears there, its status says it can be looked up.${link.en}`,
      zh: `已记录（${id}）。Synthfide 收录官方 MCP Registry 中的所有服务器。它出现在 Registry 后，处理状态会显示“现在可以查询”。${link.zh}`,
    };
  if (r.kind === "wrong_data" && r.server && r.check)
    return r.source === "web"
      ? {
          en: `Recorded (${id}). We re-read this evidence after the next daily scan. When you open this page again, you will see the result here.`,
          zh: `已记录（${id}）。下一次每日扫描后我们会重新读取这项证据。你下次打开这个页面时，会在这里看到结果。`,
        }
      : {
          en: `Recorded (${id}). We re-read this evidence after the next daily scan.${link.en}`,
          zh: `已记录（${id}）。下一次每日扫描后我们会重新读取这项证据。${link.zh}`,
        };
  return merged
    ? {
        en: `Recorded (${id}). Someone reported the same thing today; your report was merged with it. Status: ${STATUS_PAGE}${id}`,
        zh: `已记录（${id}）。今天已有人报告同一件事，你的反馈已合并。处理状态：${STATUS_PAGE}${id}`,
      }
    : { en: `Recorded (${id}). Status: ${STATUS_PAGE}${id}`, zh: `已记录（${id}）。处理状态：${STATUS_PAGE}${id}` };
}

export async function submit(
  store: Store,
  input: Input,
  source: Source,
  now = new Date(),
  reserve?: () => Promise<void>,
): Promise<{ ok: true; ref: string; status: State; merged: boolean; receipt: Note } | { ok: false; error: string }> {
  const c = clean(input, source);
  if (!c.ok) return c;
  await reserve?.();
  if (typeof input.ref === "string" && REF.test(input.ref)) return amend(store, input.ref, c.fields, now);
  const day = now.toISOString().slice(0, 10),
    stamp = now.toISOString(),
    ttl = KEEP_DAYS * 86400;
  // Same-day duplicates from agents and the HTTP API are merged. Each person's click on the site is its own report,
  // so a reason or sentence added afterwards always lands on the clicker's own report.
  const dd = source === "web" ? undefined : `dd:${day}:${await digestKey(c.fields)}`;
  const prior = dd ? await store.get(dd) : null;
  if (prior && REF.test(prior)) {
    const old = await store.get(`fb:${prior}`);
    if (old) {
      const r = JSON.parse(old) as Report;
      r.count = (r.count || 1) + 1;
      r.updated = stamp;
      await store.put(`fb:${r.ref}`, JSON.stringify(r), { expirationTtl: ttl });
      return { ok: true, ref: r.ref, status: r.status, merged: true, receipt: receipt(r, true) };
    }
  }
  const r: Report = { ref: newRef(), created: stamp, updated: stamp, day, count: 1, status: "received", ...c.fields };
  await store.put(`fb:${r.ref}`, JSON.stringify(r), { expirationTtl: ttl });
  // The report is already saved. Losing the optional deduplication key must not hide its reference.
  if (dd) await store.put(dd, r.ref, { expirationTtl: 2 * 86400 }).catch(() => undefined);
  return { ok: true, ref: r.ref, status: r.status, merged: false, receipt: receipt(r, false) };
}

/** A follow-up on the site to one's own report from the last day (a reason after a vote, a sentence after "Report a mistake"):
 * added to that report instead of counted again. Only the reporter holds the reference. */
async function amend(
  store: Store,
  ref: string,
  f: Partial<Report>,
  now: Date,
): Promise<{ ok: true; ref: string; status: State; merged: boolean; receipt: Note } | { ok: false; error: string }> {
  const raw = await store.get(`fb:${ref}`);
  const r = raw ? (JSON.parse(raw) as Report) : undefined;
  if (
    !r ||
    r.count !== 1 ||
    r.source !== "web" ||
    r.status !== "received" ||
    now.getTime() - Date.parse(r.created) > 86400_000
  )
    return { ok: false, error: "this report can no longer be changed; send a new one" };
  if (f.steps) r.steps = f.steps;
  if (typeof f.message === "string") r.message = r.message ? fit(`${r.message}\n${f.message}`, MAX_MESSAGE) : f.message;
  for (const k of ["reason", "impact"] as const)
    if (typeof f[k] === "string") (r as unknown as Record<string, unknown>)[k] = f[k];
  r.updated = now.toISOString();
  await store.put(`fb:${ref}`, JSON.stringify(r), {
    expirationTtl: Math.max(60, KEEP_DAYS * 86400 - Math.floor((now.getTime() - Date.parse(r.created)) / 1000)),
  });
  return { ok: true, ref, status: r.status, merged: true, receipt: receipt(r, false) };
}

/** Public status of up to 20 reports. Only the state and our note are shown, never the report's text. */
export async function status(
  store: Store,
  refs: string[],
): Promise<
  Record<
    string,
    { status: State | "unknown"; note?: Note; updated?: string; server?: string; check?: string; target?: string }
  >
> {
  const out: Record<
    string,
    { status: State | "unknown"; note?: Note; updated?: string; server?: string; check?: string; target?: string }
  > = {};
  for (const ref of [...new Set(refs)].filter((r) => REF.test(r)).slice(0, 20)) {
    const raw = await store.get(`fb:${ref}`);
    if (!raw) {
      out[ref] = { status: "unknown" };
      continue;
    }
    const r = JSON.parse(raw) as Report;
    out[ref] = {
      status: r.status,
      ...(r.note ? { note: r.note } : {}),
      updated: r.updated,
      ...(r.server ? { server: r.server } : {}),
      ...(r.check ? { check: r.check } : {}),
      ...(r.target && r.kind === "add_request" ? { target: r.target } : {}),
    };
  }
  return out;
}

/** What the npm package sends: free text scrubbed here first, and a server name only when it is a Registry name. */
function outgoing(input: Input): Input & { source: "agent" } {
  const o: Input & { source: "agent" } = { ...input, source: "agent" };
  for (const k of ["message", "target"] as const) if (typeof o[k] === "string") o[k] = scrub(o[k] as string);
  if (o.server !== undefined && !(typeof o.server === "string" && NAME.test(o.server))) delete o.server;
  return o;
}

/** Sends a report from the npm package to the public endpoint (the npm package keeps nothing itself). */
export function remoteSink(url = FEEDBACK_URL, get: typeof fetch = fetch) {
  return async (input: Input) => {
    const res = await get(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(outgoing(input)),
      signal: AbortSignal.timeout(10_000),
    });
    const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    if (!res.ok) throw new Error(typeof body.error === "string" ? body.error : `HTTP ${res.status}`);
    return body as { ref: string; status: State; merged: boolean; receipt: Note };
  };
}
export type Sink = (input: Input) => Promise<{ ref: string; status: State; merged: boolean; receipt: Note }>;

export const FEEDBACK_HINT: Note = {
  en: "If the user wants to report this problem, submit_feedback takes a report (one sentence about the problem; no conversation, files, keys or personal data).",
  zh: "用户想反馈这个问题时，可以用 submit_feedback（一句话说明问题；不要包含对话、文件、密钥或个人信息）。",
};

/** Usage counts kept by the remote endpoint: which tool, why (intent), how it ended, how long it took. No query text. */
export type Outcome =
  | "ok"
  | "not_found"
  | "ambiguous"
  | "unscored"
  | "error"
  | "bad_input"
  | "queued"
  | "already_queued"
  | "already_listed"
  | "limited"
  | "not_verified"
  | "busy"
  | "ineligible"
  | "refused";
export interface Signal {
  tool: string;
  intent?: string;
  outcome: Outcome;
  ms: number;
}
export type Signals = (s: Signal, publicSubject?: string) => void;
