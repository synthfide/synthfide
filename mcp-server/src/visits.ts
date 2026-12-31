// Who is calling, in a few fixed words, and whether a network came back: the two facts the private usage page needs
// to tell real agents from crawlers and to count returning users. Nothing here keeps an address or any request text.
// 谁在调用（几个固定类别）以及一个网络是否回访：私有使用看板靠这两项区分真实智能体与爬虫、统计回访；不保存地址和请求内容。

/** Known AI clients, matched in the User-Agent or the MCP clientInfo name (lower case). First match wins. */
export const AGENTS: ReadonlyArray<readonly [string, RegExp]> = [
  ["claude", /claude|anthropic/],
  ["chatgpt", /chatgpt|openai/],
  ["codex", /codex/],
  ["cursor", /cursor/],
  ["copilot", /copilot|vscode|visual studio code/],
  ["windsurf", /windsurf|codeium/],
  ["cline", /\bcline\b|roo-?code|kilo-?code/],
  ["gemini", /gemini/],
  ["zed", /\bzed\b/],
  ["goose", /goose/],
  ["continue", /continue/],
  ["kiro", /kiro/],
  ["lmstudio", /lm ?studio/],
];
/** Crawlers, directory health checks and uptime monitors. */
const BOT =
  /bot\b|bot\/|crawler|spider|scrap|glama|smithery|pulsemcp|mcp\.so|inspector|uptime|monitor|health|preview|facebookexternalhit|slurp|headless/;
/** Plain HTTP libraries and command-line tools: an agent's fetch tool or someone's script. */
const SCRIPT =
  /^(curl|wget|python|aiohttp|httpx|node|undici|axios|got|go-http-client|java|okhttp|ruby|php|guzzle|deno|bun|reqwest|libwww|powershell)|python-requests|node-fetch/;

export const CLASSES = ["agent", "mcp", "script", "browser", "bot", "self", "other"] as const;
export type Kind = (typeof CLASSES)[number];
/** A client label: the class, and for a known AI client its name ("agent:claude"). */
export type Client = Kind | `agent:${string}`;

/** The label for one request. `mcp` says the request spoke MCP (/mcp); `info` is clientInfo.name from initialize. */
export function classify(ua: string | null, mcp: boolean, info?: string | null): Client {
  const u = (ua ?? "").toLowerCase().slice(0, 400),
    i = (info ?? "").toLowerCase().slice(0, 100);
  if (u.includes("synthfide") || i.startsWith("synthfide")) return "self"; // the project's own checks and tests
  if (BOT.test(u) || (i && BOT.test(i))) return "bot";
  for (const [name, re] of AGENTS) if (re.test(i) || re.test(u)) return `agent:${name}`;
  if (/^mozilla\//.test(u)) return "browser"; // a web page, also when it speaks MCP
  if (!u.trim() && !i.trim()) return "other"; // nothing to go by: cannot tell
  if (mcp) return "mcp"; // an MCP client that names no known product
  if (SCRIPT.test(u)) return "script";
  return "other";
}

/** Traffic that can come from someone using the service: everything but crawlers, the project itself and web pages. */
export const counted = (c: Client) => c !== "bot" && c !== "self" && c !== "browser";

/** clientInfo.name of an MCP initialize request (a single message or a batch), else null. */
export function clientInfoName(body: string): string | null {
  if (!body.includes("initialize")) return null;
  try {
    const m = JSON.parse(body) as unknown;
    for (const x of Array.isArray(m) ? m : [m]) {
      const o = x as { method?: unknown; params?: { clientInfo?: { name?: unknown } } };
      if (o && o.method === "initialize") {
        const n = o.params?.clientInfo?.name;
        return typeof n === "string" ? n.slice(0, 100) : "";
      }
    }
  } catch {
    /* not JSON: the SDK answers it */
  }
  return null;
}

/** A keyed hash of a network, so the same network can be recognised on another day without keeping the network.
 * 16 hex digits; the key never leaves the Worker. Different from the usage-report source hash (another prefix). */
let keyFor: { secret: string; key: Promise<CryptoKey> } | undefined; // imported once per isolate
export async function visitor(secret: string, net: string): Promise<string> {
  if (keyFor?.secret !== secret)
    keyFor = {
      secret,
      key: crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
        "sign",
      ]),
    };
  const k = await keyFor.key;
  const s = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode("visit|v1|" + net)));
  return [...s.slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** A session id that carries the client's kind ("sf1.<kind>"): a client sends it back with each later request, so
 * calls after initialize keep the kind named there. Nothing is stored; a made-up id can only pick a known kind. */
export const sessionToken = (client: Client) => `sf1.${client}`;
/** The client kind in a session id this endpoint gave out, or null. */
export function sessionClient(id: string | null): Client | null {
  const m = /^sf1\.([a-z]+(?::[a-z]+)?)$/.exec(id ?? "");
  if (!m) return null;
  const c = m[1] as Client;
  return (CLASSES as readonly string[]).includes(c) || AGENTS.some(([n]) => c === `agent:${n}`) ? c : null;
}
