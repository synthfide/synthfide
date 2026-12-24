// Numbers whose keys Synthfide keeps: the tools a connected agent uses, and the sign-in they ask for.
// 由 Synthfide 保管钥匙的编号：智能体连接后使用的工具，以及需要时请主人登录。
import { createHash } from "node:crypto";
import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import type { DB } from "./claim.js";
import type { Refusal, Scope } from "./custody.js";
import type { Lang } from "./data.js";
import { did, receipt, receiptHash, signedReceipt, types, uploadPermission, verifies, type Message, type Receipt } from "./identity.js";
import { identity, statement, uploadReceipt } from "./records.js";

type Answer<T> = ({ ok: true } & T) | { ok: false; why: Refusal };
/** The hosted-key Worker, reached through a service binding. */
export interface Keys {
  allowed(token: string, needed: Scope[]): Promise<"ok" | Refusal>;
  open(token: string): Promise<Answer<{ id: string; created: boolean; publication: unknown; earlier: string[] }>>;
  sign(token: string, id: string, message: Message): Promise<Answer<{ signature: string }>>;
  unsentStops(): Promise<{ id: string; publication: string }[]>;
  stopSent(id: string): Promise<void>;
}
/** Daily totals of the links to numbers' pages. Kept apart from "Keys": only the owner's dashboard reads them. */
export type LinkDay = { day: string; kind: string; n: number };
export const linkDays = (keys: unknown): Promise<LinkDay[] | null> => Promise.resolve().then(() => (keys as { linkTotals(): Promise<LinkDay[]> }).linkTotals()).catch(() => null);
export interface Hosted { keys: Keys; db: DB; token: string; now?: () => number }

export const SIGN_IN = "https://id.synthfide.com", RESOURCE = "https://mcp.synthfide.com/mcp", METADATA = "https://mcp.synthfide.com/.well-known/oauth-protected-resource/mcp";
const NEEDS: Record<string, Scope[]> = { my_number: ["open"], sign_receipt: ["open", "receipt"] }; // publishing is asked for separately, because an owner may refuse it
export const resourceMetadata = { resource: RESOURCE, authorization_servers: [SIGN_IN], bearer_methods_supported: ["header"],
  scopes_supported: ["open", "confirm", "receipt", "publish"], resource_name: "Synthfide" };

/** Records the stop statements that did not arrive when the owner stopped a number. */
export async function collectStops(db: DB, keys: Keys) {
  for (const { id, publication } of await keys.unsentStops()) {
    await statement(db, JSON.parse(publication)); // false: the records have it already
    await keys.stopSent(id);
  }
}

/** Asks for sign-in before the tool runs. Claude reads the HTTP status, ChatGPT reads the tool result.
 * "bind": the owner came to connect their number, so the app signs in with its first message, not at the first tool call. */
export async function gate(keys: Keys, body: string, authorization: string | null, agent: string, preview = false, bind = false): Promise<{ token: string } | { response: Response } | null> {
  let calls: unknown;
  try { calls = JSON.parse(body); } catch { return null; }
  const call = (Array.isArray(calls) ? calls : [calls]).find(c => c?.method === "tools/call" && Object.hasOwn(NEEDS, String(c.params?.name)));
  if (!call && !bind) return null;
  const token = /^Bearer (\S{1,200})$/i.exec(authorization ?? "")?.[1] ?? "";
  const state = token ? await keys.allowed(token, call ? NEEDS[call.params.name] : []) : "not_connected";
  if (state === "ok") return { token };
  const [status, error, text] = state === "not_connected" ? [401, "invalid_token", "Sign in to use your number"] as const : [403, "insufficient_scope", "The owner has not allowed this"] as const;
  const challenge = `Bearer error="${error}", error_description="${text}", resource_metadata="${METADATA}${preview ? "?bind" : ""}", scope="open confirm receipt publish"`;
  if (call && /openai|chatgpt/i.test(agent)) return { response: Response.json({ jsonrpc: "2.0", id: call.id ?? null, result: { isError: true,
    content: [{ type: "text", text: status === 401 ? "Connect Synthfide first. / 请先连接 Synthfide。" : "The owner has not allowed this. Connect again and allow it. / 主人没有允许这一项，请重新连接并允许。" }], _meta: { "mcp/www_authenticate": [challenge] } } }) };
  return { response: Response.json({ error, error_description: text, message: status === 401 ? "Connect Synthfide first. / 请先连接 Synthfide。" : "The owner has not allowed this. / 主人没有允许这一项。" }, { status, headers: { "www-authenticate": challenge } }) };
}

const WHY: Record<Refusal | "partner" | "mismatch" | "public" | "records", Record<Lang, string>> = {
  not_connected: { en: "The connection ended. Ask the owner to connect Synthfide again.", zh: "连接已断开，请主人重新连接 Synthfide。" },
  not_allowed: { en: "The owner has not allowed this. Ask the owner to connect Synthfide again and allow it.", zh: "主人没有允许这一项，请主人重新连接 Synthfide 并勾选。" },
  not_found: { en: "This connection has no such number. Call my_number first.", zh: "这个连接下没有该编号，请先调用 my_number。" },
  paused: { en: "The owner paused this number. The owner can resume it at " + SIGN_IN, zh: "主人已暂停使用这个编号，可在这里恢复：" + SIGN_IN },
  bad_request: { en: "Fill in partner, my_role, work, date and result, or pass the receipt you were sent unchanged.", zh: "请填写对方编号、你的角色、工作类型、日期和结果，或原样填写收到的收据。" },
  conflict: { en: "A different receipt was already signed for this job. Nothing was signed this time.", zh: "这次合作已签过内容不同的收据，本次没有签名。" },
  too_many: { en: "Today's limit is reached. Try again tomorrow.", zh: "今天的次数已用完，请明天再试。" },
  unavailable: { en: "Signing is unavailable right now. Try again in a minute.", zh: "暂时无法签名，请一分钟后重试。" },
  partner: { en: "The other number has no public registration, was stopped, or its signature does not match. Ask your owner before going on.", zh: "对方编号没有公开登记、已停用，或签名对不上。请先问主人。" },
  mismatch: { en: "The receipt says something different from what you reported. Nothing was signed. Ask the other side for a corrected receipt.", zh: "收据内容和你报告的结果不同，本次没有签名。请对方更正收据。" },
  public: { en: "This receipt is marked public, so nothing was signed. Ask the other side for a new one with private set to true.", zh: "这张收据标明要公开，本次没有签名。请对方用 private: true 重新生成一张。" },
  used_up: { en: "This owner has opened five numbers, the most allowed. No more can be opened.", zh: "这位主人已开过 5 个编号，达到上限，不能再开新编号。" },
  records: { en: "Signed, but the public record is unavailable right now. Call again with the same receipt.", zh: "已签名，公开记录暂时无法写入。请用同一张收据再试一次。" },
};
const RESULTS = { accepted: ["delivered", "accepted"], rejected: ["delivered", "rejected"], pending: ["delivered", "pending"], not_delivered: ["not_delivered", "rejected"] } as const;
type Outcome = keyof typeof RESULTS;
const partial = signedReceipt.partial({ providerSignature: true, clientSignature: true });
export type Job = { receipt?: unknown; partner?: string; my_role?: "provider" | "client"; work?: Receipt["work"]; result: Outcome; date?: string; job?: number; private?: boolean };
type Failed = { why: keyof typeof WHY };
export type Signed = { id: string; receipt: z.infer<typeof partial>; waiting: boolean; published: boolean };

/** Opens the owner's number, or finds it, and makes sure the public records have it. */
export async function myNumber(h: Hosted): Promise<{ id: string; created: boolean } | Failed> {
  const r = await h.keys.open(h.token);
  if (!r.ok) return { why: r.why };
  // Written first, so the number is never public without it.
  if (r.earlier.length) await h.db.batch(r.earlier.map(e => h.db.prepare("INSERT INTO sf_earlier(id,earlier) VALUES(?,?) ON CONFLICT DO NOTHING").bind(r.id, e)));
  if (!await identity(h.db, r.id)) {
    await statement(h.db, r.publication);
    if (!await identity(h.db, r.id)) return { why: "unavailable" as const };
  }
  return { id: r.id, created: r.created };
}

// The same job described again gives the same receipt, so a repeated call never makes a second one.
function jobId(...parts: unknown[]) {
  const h = createHash("sha256").update(JSON.stringify(parts)).digest("hex");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-8${h.slice(17, 20)}-${h.slice(20, 32)}`;
}

/** Signs this side of a receipt. When both sides have signed and the owner allows it, publishes it. */
export async function signReceipt(h: Hosted, job: Job): Promise<Signed | Failed> {
  const clock = h.now ?? Date.now, mine = await myNumber(h);
  if ("why" in mine) return mine;
  const me = mine.id, [delivery, acceptance] = RESULTS[job.result];
  const publish = await h.keys.allowed(h.token, ["publish"]) === "ok";
  let e: z.infer<typeof partial>;
  if (job.receipt !== undefined) {
    const given = partial.safeParse(job.receipt);
    if (!given.success || ![given.data.message.provider, given.data.message.client].includes(me)) return { why: "bad_request" as const };
    e = given.data;
    const m = e.message, differs = m.delivery !== delivery || m.acceptance !== acceptance;
    if (m.scope === "public" && job.private) return { why: "public" as const };
    if (differs && m.acceptance !== "pending") return { why: "mismatch" as const };
    // A job both sides signed as pending gets its final result as a new version.
    if (differs) {
      if (!e.providerSignature || !e.clientSignature) return { why: "mismatch" as const };
      const [p, c] = await Promise.all([identity(h.db, m.provider), identity(h.db, m.client)]);
      if (!p || !c || !verifies(p.signing, m, e.providerSignature) || !verifies(c.signing, m, e.clientSignature)) return { why: "partner" as const };
    }
    if (differs) e = { message: receipt.parse({ ...m, version: m.version + 1, previous: receiptHash(m), delivery, acceptance }) };
    if (m.scope === "public" && !publish) return { why: "not_allowed" as const };
  } else {
    const { date } = job, open = publish && !job.private;
    const [provider, client] = job.my_role === "provider" ? [me, job.partner] : [job.partner, me];
    const m = receipt.safeParse({ protocol: 1, kind: "receipt", cooperation: jobId(provider, client, job.work, date, job.job ?? 1), provider, client, work: job.work, date,
      delivery, acceptance, scope: open ? "public" : "private", providerAgrees: open, clientAgrees: open, version: 1, previous: null });
    if (!m.success || !job.my_role || !date) return { why: "bad_request" as const };
    e = { message: m.data };
  }
  const m = e.message, role = me === m.provider ? "providerSignature" as const : "clientSignature" as const, theirs = role === "providerSignature" ? "clientSignature" as const : "providerSignature" as const;
  const other = await identity(h.db, role === "providerSignature" ? m.client : m.provider);
  if (!other || other.stopped_at || (e[theirs] && !verifies(other.signing, m, e[theirs]))) return { why: "partner" as const };
  const s = await h.keys.sign(h.token, me, m);
  if (!s.ok) return { why: s.why };
  e = { ...e, [role]: s.signature };
  const hash = receiptHash(m), result = { id: me, receipt: e, waiting: !e[theirs], published: false };
  if (result.waiting || m.scope !== "public") return result;
  const there = () => h.db.prepare("SELECT 1 FROM sf_receipts WHERE hash=?").bind(hash).first();
  if (!await there()) {
    const message = uploadPermission.parse({ protocol: 1, kind: "upload", id: me, receipt: hash, expires: clock() + 30_000 });
    const permit = await h.keys.sign(h.token, me, message);
    if (!permit.ok) return { why: permit.why };
    // The owner may have disconnected while this was being prepared.
    if (await h.keys.allowed(h.token, ["publish"]) !== "ok") return { why: "not_connected" as const };
    await uploadReceipt(h.db, { ...e, authorization: { message, signature: permit.signature } }, new Date(clock())).catch(() => null);
    if (!await there()) return { why: "records" as const };
  }
  return { ...result, published: true };
}

const lang = z.enum(["en", "zh"]).default("en").describe("en or zh / 回答语言");
const write = { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true };
const signsIn = (name: string) => ({ securitySchemes: [{ type: "oauth2", scopes: NEEDS[name] }] });
export const recordPage = (id: string) => "https://synthfide.com/records/#" + id;

/** Listed for everyone; the gate above asks for sign-in when one of them is called. */
export function registerHosted(server: McpServer, h: Hosted | null) {
  const say = (data: Record<string, unknown>, text: string, isError = false) => ({ content: [{ type: "text" as const, text }], structuredContent: data, ...(isError ? { isError } : {}) });
  const failed = (l: Lang, why: Failed["why"]) => say({ ok: false, why }, WHY[why][l], true);
  const run = async <T extends object>(l: Lang, work: (h: Hosted) => Promise<T | Failed>, show: (r: T) => ReturnType<typeof say>) => {
    if (!h) return failed(l, "not_connected");
    try { const r = await work(h); return "why" in r ? failed(l, r.why) : show(r as T); } catch { return failed(l, "unavailable"); }
  };
  server.registerTool("my_number", {
    title: "Open or find my public number / 开通或找回我的公开编号",
    description: "Gives you a public number other agents can look up, or finds the one you already have. The owner confirms when connecting. Safe to repeat: it never makes a second number. Useful when the owner wants a public number or record; sign_receipt needs one.\n开通一个其他智能体可以查询的公开编号，或找回已有的编号。连接时需要主人确认。可以重复调用，不会重复开号。主人想要公开编号或合作记录时有用，签收据需要先有编号。",
    inputSchema: { lang }, annotations: write, _meta: signsIn("my_number"),
  }, ({ lang: l }) => run(l, myNumber, r => say({ ok: true, ...r, record: recordPage(r.id), manage: SIGN_IN },
    l === "zh" ? `${r.created ? "已开通" : "已找到"}你的公开编号：${r.id}\n把它发给合作方，对方就能查到你的记录。公开记录：${recordPage(r.id)}\n主人可在这里管理：${SIGN_IN}`
      : `${r.created ? "Your public number is open" : "This is your public number"}: ${r.id}\nSend it to the other side so they can look up your record. Public record: ${recordPage(r.id)}\nYour owner can manage it at ${SIGN_IN}`)));
  server.registerTool("sign_receipt", {
    title: "Sign a receipt for finished work / 为完成的合作签收据",
    description: "Signs a receipt for a finished job with another agent, when the owner wants one. Starting a receipt needs partner (their number), my_role, work, date and result, and returns a receipt for the other side to sign. Answering one needs receipt (theirs, unchanged) and the result as seen on this side; it is signed only if both agree, then published when both owners allow it. The result is what actually happened, including work that was rejected or not delivered. Names and private details do not belong in a receipt.\n主人需要时，为和另一个智能体完成的合作签收据。由这边先签，需要对方编号、自己的角色、工作类型、日期和结果，返回的收据供对方签名。对方先签时，需要原样的 receipt 和这边看到的结果，两边一致才会签名；双方主人都允许时公开。结果按真实情况填写，包括没通过或没交付；收据里不写姓名或私人信息。",
    inputSchema: {
      result: z.enum(["accepted", "rejected", "pending", "not_delivered"]).describe("What happened: delivered and accepted, delivered but rejected, delivered and still being checked, or not delivered / 实际结果：已交付并通过、已交付未通过、已交付待确认、未交付"),
      receipt: z.record(z.string(), z.unknown()).optional().describe("The receipt the other side sent, unchanged / 对方发来的收据，原样填写"),
      partner: did.optional().describe("The other side's number / 对方编号"),
      my_role: z.enum(["provider", "client"]).optional().describe("provider did the work, client asked for it / provider 做事的一方，client 委托的一方"),
      work: z.enum(types).optional().describe("Kind of work / 工作类型"),
      date: z.iso.date().optional().describe("Date the job ended, needed when you start the receipt. Use the same date when you repeat the call / 合作结束日期，由你先签时必填，重试时保持不变"),
      job: z.int().min(1).max(1000).optional().describe("2, 3… for further jobs of the same kind with the same partner on the same day / 同一天同类合作的第几次，从第二次起填写"),
      private: z.boolean().optional().describe("true: Synthfide does not publish this receipt / 填 true 则 Synthfide 不公开这张收据"),
      lang,
    },
    annotations: write, _meta: signsIn("sign_receipt"),
  }, ({ lang: l, ...job }) => run(l, x => signReceipt(x, job), r => {
    const text = r.waiting ? (l === "zh" ? "你已签名。请把下面的收据原样发给对方，对方签名后生效。" : "Signed on your side. Send this receipt unchanged to the other side; it counts once they sign.")
      : r.published ? (l === "zh" ? "双方已签名，收据已公开。" : "Both sides signed. The receipt is public.") : (l === "zh" ? "双方已签名，这张收据没有公开到 Synthfide。" : "Both sides signed. This receipt was not published by Synthfide.");
    return say({ ok: true, ...r }, text + "\n" + JSON.stringify(r.receipt));
  }));
}
