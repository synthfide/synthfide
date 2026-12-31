// Contact addresses: which may be shown (the same rule as agents/reach.py, shared cases in
// agents/tests/reach_vectors.json), and what the live check returns as "how to reach it".
// 联系地址：哪些可以展示（与 agents/reach.py 同一规则），以及实时查询返回的"怎么联系它"。

const LONG_RUN = /[A-Za-z0-9]{16,}/,
  MIXED_RUN = /[A-Za-z0-9]{12,}/g;
const WORDS = new Set([
  "token",
  "tokens",
  "secret",
  "secrets",
  "key",
  "keys",
  "apikey",
  "sig",
  "signature",
  "auth",
  "jwt",
  "hook",
  "hooks",
  "webhook",
  "webhooks",
  "password",
  "passwd",
  "credential",
  "credentials",
]);
const SECRET_HOSTS: [RegExp, RegExp][] = [
  [/^hooks\.slack\.com$/, /^\//],
  [/(^|\.)webhook\.office\.com$/, /^\//],
  [/^(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)$/, /^\/api\/(v\d+\/)?webhooks\//i],
  [/^hooks\.zapier\.com$/, /^\//],
];
const HOST_RE =
  /^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
export const MAX_URL = 512;

/** Lower-case ASCII host without one trailing dot, or null (IP addresses and non-ASCII hosts are refused). */
function cleanHost(h: string): string | null {
  let x = h.trim().toLowerCase();
  if (x.endsWith(".")) x = x.slice(0, -1);
  return HOST_RE.test(x) ? x : null;
}

/** A path segment that names a secret: one of WORDS between any non-letters or digits, or ";" or "=" in it. */
const secretWords = (seg: string) =>
  seg.includes(";") ||
  seg.includes("=") ||
  asciiLower(seg)
    .split(/[^a-z0-9]/)
    .some((w) => WORDS.has(w));
const mixed = (s: string) => /\d/.test(s) && /[A-Za-z]/.test(s);

const asciiLower = (s: string) => s.replace(/[A-Z]/g, (c) => c.toLowerCase());

/** null when the address may be shown, else "unsafe" (could carry a secret) or "invalid" (not a usable address).
 *  Anything that could carry a secret is looked for first, so an address that is also unusable is still hidden. */
export function unsafeReason(url: unknown): "unsafe" | "invalid" | null {
  if (typeof url !== "string" || !url || asciiLower(url.slice(0, 8)) !== "https://") return "invalid";
  if (Array.from(url).length > MAX_URL || url.includes("?") || url.includes("#")) return "unsafe";
  const rest = url.slice(8),
    cut = rest.indexOf("/");
  const netloc = cut < 0 ? rest : rest.slice(0, cut),
    path = cut < 0 ? "" : rest.slice(cut);
  if (netloc.includes("@") || path.includes("%")) return "unsafe";
  for (const seg of path.split("/")) {
    if (!seg) continue;
    if (Array.from(seg).length > 24 || LONG_RUN.test(seg) || secretWords(seg)) return "unsafe";
    for (const r of seg.match(MIXED_RUN) ?? []) if (mixed(r)) return "unsafe";
  }
  let bare = asciiLower(netloc.split(":")[0]);
  if (bare.endsWith(".")) bare = bare.slice(0, -1);
  for (const [h, p] of SECRET_HOSTS) if (h.test(bare) && p.test(path || "/")) return "unsafe";
  if (/[^\u0021-\u007e]|\\/.test(url)) return "invalid";
  const m = /^([^:]*)(?::(\d*))?$/.exec(netloc);
  if (!m || (m[2] !== undefined && m[2] !== "" && Number(m[2]) !== 443) || !cleanHost(m[1])) return "invalid";
  return null;
}

export interface ReachItem {
  url: string;
  host: string;
  same_site: boolean;
  protocol: string;
  protocol_version: string | null;
  tenant: string | null;
}
export interface Reach {
  items: ReachItem[];
  hidden: { private: number; unusable: number };
  card_readable: boolean;
  stale: boolean;
}
const PROTOCOLS = new Set(["JSONRPC", "HTTP+JSON", "GRPC"]),
  TENANT = /^[A-Za-z0-9._-]{1,64}$/,
  VERSION = /^\d+(\.\d+){0,2}$/;

/** The items a profile carries, checked again (a profile file is data, not trusted code), at most 10. */
export function itemsOf(raw: unknown): ReachItem[] {
  if (!Array.isArray(raw)) return [];
  const out: ReachItem[] = [];
  for (const e of raw) {
    if (!e || typeof e !== "object") continue;
    const r = e as Record<string, unknown>;
    if (unsafeReason(r.url) !== null || typeof r.protocol !== "string" || !PROTOCOLS.has(r.protocol)) continue;
    if (r.tenant != null && !(typeof r.tenant === "string" && TENANT.test(r.tenant))) continue;
    const url = r.url as string,
      host = cleanHost(url.slice(8).split("/")[0].replace(/:443$/, "")) ?? "";
    out.push({
      url,
      host,
      same_site: r.same_site === true,
      protocol: r.protocol,
      protocol_version:
        typeof r.protocol_version === "string" && VERSION.test(r.protocol_version) ? r.protocol_version : null,
      tenant: (r.tenant as string | null) ?? null,
    });
    if (out.length >= 10) break;
  }
  return out;
}

const count = (v: unknown) => (typeof v === "number" && Number.isInteger(v) && v >= 0 && v < 1000 ? v : 0);

/** What the live check returns. No addresses when the data is old, the card was not read at the last check,
 *  or the status is mismatch. */
export function reachOf(
  p: { endpoints?: unknown; endpoints_hidden?: unknown; reliability?: { reachable?: boolean } } | null,
  status: string,
  stale: boolean,
): Reach | null {
  if (!p) return null;
  const hidden = (p.endpoints_hidden && typeof p.endpoints_hidden === "object" ? p.endpoints_hidden : {}) as Record<
    string,
    unknown
  >;
  const readable = p.reliability?.reachable === true;
  const usable = !stale && readable && status !== "mismatch";
  return {
    items: usable ? itemsOf(p.endpoints) : [],
    hidden: { private: count(hidden.private), unusable: count(hidden.unusable) },
    card_readable: readable,
    stale,
  };
}

export const CODE_RE = /^synthfide:([0-9a-f]{16})$/i;

/** The note a person copies to their own agent: only the lookup code and Synthfide's own addresses, nothing from the card. */
export function connectPrompt(code: string): { en: string; zh: string } | null {
  if (!/^[0-9a-f]{16}$/.test(code)) return null;
  const http = `https://mcp.synthfide.com/agent?agent=synthfide:${code}&action=connect`;
  return {
    en: `Before contacting this agent, look it up on Synthfide: call check_agent (MCP server https://mcp.synthfide.com/mcp) with agent "synthfide:${code}", or open ${http}. Use only returned addresses. Ask me if unconfirmed. Stop on a mismatch or disabled number. Check again with action share_data or pay before sharing or paying. Only pay a verified address.`,
    zh: `联系这个智能体之前，先在 Synthfide 上查一下：调用 check_agent（MCP 服务器 https://mcp.synthfide.com/mcp），agent 填 "synthfide:${code}"；或打开 ${http}。只用查询返回的地址，无法确认先问我。信息对不上或编号停用就停下。改为发资料或付款时用 action 填 share_data 或 pay 重新查，只向核实过的地址付款。`,
  };
}
