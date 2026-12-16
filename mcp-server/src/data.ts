// Reads the public MCP Transparency Score data (static JSON on synthfide.com). Every URL is fetched
// at most once per TTL, and concurrent calls for the same URL share one request.
// 读取 synthfide.com 上公开的透明度分静态数据；同一地址在有效期内只请求一次，并发请求合并。

export const DEFAULT_BASE = "https://synthfide.com/mcp";
export const LABELS: Record<string, [string, string]> = {
  namespace: ["Publisher namespace verified by the MCP Registry", "发布命名空间已通过 MCP Registry 验证"],
  source_link: ["Source or homepage link listed", "列出了源码或主页链接"],
  ownership: ["Source ownership cross-checked", "源码归属已交叉核对"],
  docs: ["Usage documentation found", "有使用文档"],
  license: ["License declared", "声明了许可证"],
  versions: ["Version history published", "公开了版本记录"],
  security: ["Security reporting channel", "有安全问题报告渠道"],
  distribution: ["Package found, or HTTPS endpoint declared", "找到了已发布的包，或声明了 HTTPS 端点"],
  version_match: ["Declared package version is published", "声明的包版本已发布"],
  setup: ["Install or connection steps documented", "写明了安装或连接步骤"],
  active: ["Listed as active, not archived", "处于活跃状态，未归档"],
  recent: ["Recent maintenance evidence", "近期有维护记录"],
};

export type Lang = "en" | "zh";
export interface Tip { id?: string; gain: number; en: string; zh: string }
export interface Report {
  name: string; title?: string; score: number | null; tier?: string | null; passed?: number; total?: number; pending?: number;
  coverage?: number; percentile?: number | null; weekly_change?: number | null; status?: Record<string, string>;
  evidence?: Record<string, unknown>; tips?: Tip[]; card?: { en: string; zh: string }; claim?: boolean; early_claim?: boolean;
  checked_at?: string; rules?: string;
}
export interface Entry { name: string; title: string; score: number | null; passed: number; total: number }
type Fetch = (url: string, init?: RequestInit) => Promise<Response>;

export class NotFound extends Error {}
export const MAX_CARD = 2_000_000;

/** Registry names are "namespace/name[/more]"; empty, "." and ".." segments are rejected so a name can never leave /api/. */
export function namePath(name: string): string {
  const parts = name.trim().split("/");
  if (parts.length < 2 || parts.some((p) => !p || p === "." || p === "..")) throw new NotFound(name);
  return parts.map(encodeURIComponent).join("/");
}

export function text(v: unknown, lang: Lang): string {
  if (v == null) return "";
  if (typeof v === "string") return v;
  if (typeof v === "object" && ("en" in v || "zh" in v)) { const o = v as { en?: string; zh?: string }; return (lang === "zh" ? o.zh ?? o.en : o.en ?? o.zh) ?? ""; }
  return JSON.stringify(v);
}

export class ScoreClient {
  readonly base: string;
  private cache = new Map<string, { at: number; p: Promise<unknown> }>();
  private hay?: { src: unknown; rows: [Entry, string][]; byName: Map<string, Entry[]> };

  constructor(base: string = DEFAULT_BASE, private readonly fetchFn: Fetch = (u, i) => fetch(u, i), private readonly ttlMs = 10 * 60_000) {
    this.base = base.replace(/\/+$/, "");
  }

  page(name: string) { return `${this.base}/s/${namePath(name)}/`; }
  badge(name: string) { return `[![Synthfide MCP Transparency Score](${this.base}/badge/${namePath(name)}.svg)](${this.page(name)})`; }

  private get<T>(url: string, as: "json" | "bytes" = "json"): Promise<T> {
    const now = Date.now(), hit = this.cache.get(url);
    if (hit && now - hit.at < this.ttlMs) return hit.p as Promise<T>;
    if (this.cache.size >= 500) for (const [k, v] of this.cache) if (now - v.at >= this.ttlMs || this.cache.size >= 500) this.cache.delete(k); else break;
    const p = (async () => {
      const r = await this.fetchFn(url, { headers: { accept: as === "json" ? "application/json" : "image/*" }, signal: AbortSignal.timeout(15_000) });
      if (r.status === 404) throw new NotFound(url);
      if (!r.ok) throw new Error(`HTTP ${r.status} from ${url}`);
      if (as === "json") return r.json();
      const type = r.headers.get("content-type") ?? "";
      if (!/^image\/(jpeg|png|webp)$/.test(type.split(";")[0])) throw new Error(`not an image: ${type}`);
      if (Number(r.headers.get("content-length") ?? 0) > MAX_CARD) throw new Error("card too large");
      const chunks: Uint8Array[] = []; let size = 0;
      for await (const chunk of r.body as unknown as AsyncIterable<Uint8Array>) { size += chunk.length; if (size > MAX_CARD) throw new Error("card too large"); chunks.push(chunk); }
      return { type: type.split(";")[0], bytes: Buffer.concat(chunks) };
    })();
    this.cache.set(url, { at: now, p });
    p.catch(() => this.cache.delete(url)); // failures are retried on the next call
    return p as Promise<T>;
  }

  /** A server's report. The JSON must be about the server that was asked for. */
  async report(name: string): Promise<Report> {
    const r = await this.get<Report>(`${this.base}/api/${namePath(name)}.json`);
    if (!r || typeof r !== "object" || r.name !== name.trim()) throw new Error(`score data for ${name} names another server`);
    return r;
  }

  /** A score card image, only from the same site as the score data. */
  card(url: string): Promise<{ type: string; bytes: Buffer }> {
    if (new URL(url).origin !== new URL(this.base).origin) return Promise.reject(new Error("card from another site"));
    return this.get(url, "bytes");
  }

  /** Rows sorted once per index download: by score (unscored last), then name. */
  async index(): Promise<{ rows: [Entry, string][]; byName: Map<string, Entry[]> }> {
    const raw = await this.get<{ fields?: string[]; servers?: unknown[][] } | Entry[]>(`${this.base}/api/index.json`).catch((e) => {
      throw e instanceof NotFound ? new Error("the score index is not available") : e; // a missing index is not a missing server
    });
    if (this.hay?.src === raw) return this.hay;
    const f = Array.isArray(raw) ? null : raw.fields ?? ["name", "title", "score", "passed", "total"];
    const list: Entry[] = Array.isArray(raw) ? raw : (raw.servers ?? []).map((row) => Object.fromEntries(f!.map((k, i) => [k, row[i]])) as unknown as Entry);
    list.sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    this.hay = { src: raw, rows: list.map((e) => [e, `${e.name} ${e.title ?? ""}`.toLowerCase()]), byName: list.reduce((m, e) => m.set(e.name.toLowerCase(), [...(m.get(e.name.toLowerCase()) ?? []), e]), new Map<string, Entry[]>()) };
    return this.hay;
  }

  /** Every word must appear in the name or title. Exact name first (names can differ only by letter case: the exact spelling wins), then by score (unscored last), then by name. */
  async search(query: string, limit = 10): Promise<Entry[]> {
    const q = query.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean), n = Math.max(1, Math.min(limit, 50));
    const { rows, byName } = await this.index(), same = byName.get(q), exact = same?.find((e) => e.name === query.trim()) ?? same?.[0], out: Entry[] = exact ? [exact] : [];
    for (const [e, h] of rows) { if (out.length >= n) break; if (e !== exact && words.every((w) => h.includes(w))) out.push(e); }
    return out;
  }

  /** An exact Registry name, or a search that matches exactly one server. */
  async resolve(q: string): Promise<{ report?: Report; matches: string[] }> {
    let tried = "";
    try { if (q.includes("/")) { tried = q.trim(); return { report: await this.report(q), matches: [] }; } } catch (e) { if (!(e instanceof NotFound)) throw e; }
    const hits = (await this.search(q, 10)).filter((h) => h.name !== tried);
    if (hits.length === 1) return { report: await this.report(hits[0].name), matches: [] };
    return { matches: hits.map((h) => h.name) };
  }
}
