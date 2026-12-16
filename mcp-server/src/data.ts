// Client for the public MCP Transparency Score data at synthfide.com/mcp/api.
// 读取 synthfide.com/mcp/api 上公开的 MCP 透明度分数据。

export const DEFAULT_BASE = "https://synthfide.com/mcp";

export type Status = string; // pass | miss | na | unknown | partial:N
export type Bilingual = string | { en?: string; zh?: string };

export interface Tip { id: string; gain: number; en: string; zh: string }

export interface ServerReport {
  name: string;
  title?: string;
  description?: string;
  version?: string;
  kind?: string;
  score: number | null;
  coverage?: number;
  passed?: number;
  total?: number;
  status?: Record<string, Status>;
  evidence?: Record<string, Bilingual | unknown>;
  tips?: Tip[];
  claim?: boolean;
  checked_at?: string;
  rules?: string;
  tier?: string | null;
  percentile?: number | null;
  weekly_change?: number | null;
  card?: { en: string; zh: string };
}

export interface IndexEntry { name: string; title: string; score: number | null; passed: number; total: number }

export class NotFoundError extends Error {}

type FetchLike = (url: string, init?: { signal?: AbortSignal; headers?: Record<string, string> }) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>;

export function nameToPath(name: string): string {
  return name.split("/").map(encodeURIComponent).join("/");
}

export class ScoreClient {
  private index?: { at: number; data: IndexEntry[] };
  private reports = new Map<string, { at: number; data: ServerReport }>();

  constructor(
    readonly base: string = DEFAULT_BASE,
    private readonly fetchFn: FetchLike = globalThis.fetch as unknown as FetchLike,
    private readonly ttlMs = 10 * 60 * 1000,
  ) {
    this.base = base.replace(/\/+$/, "");
  }

  pageUrl(name: string): string { return `${this.base}/s/${nameToPath(name)}/`; }
  badgeUrl(name: string): string { return `${this.base}/badge/${nameToPath(name)}.svg`; }
  badgeMarkdown(name: string): string {
    return `[![Synthfide MCP Transparency Score](${this.badgeUrl(name)})](${this.pageUrl(name)})`;
  }

  private async getJson(url: string): Promise<unknown> {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 15_000);
    try {
      const r = await this.fetchFn(url, { signal: ctl.signal, headers: { accept: "application/json" } });
      if (r.status === 404) throw new NotFoundError(url);
      if (!r.ok) throw new Error(`HTTP ${r.status} from ${url}`);
      return await r.json();
    } finally {
      clearTimeout(t);
    }
  }

  async getIndex(): Promise<IndexEntry[]> {
    if (this.index && Date.now() - this.index.at < this.ttlMs) return this.index.data;
    const raw = (await this.getJson(`${this.base}/api/index.json`)) as { fields?: string[]; servers?: unknown[][] } | IndexEntry[];
    let data: IndexEntry[];
    if (Array.isArray(raw)) data = raw;
    else {
      const f = raw.fields ?? ["name", "title", "score", "passed", "total"];
      data = (raw.servers ?? []).map((row) => Object.fromEntries(f.map((k, i) => [k, row[i]])) as unknown as IndexEntry);
    }
    this.index = { at: Date.now(), data };
    return data;
  }

  async getReport(name: string): Promise<ServerReport> {
    const c = this.reports.get(name);
    if (c && Date.now() - c.at < this.ttlMs) return c.data;
    const data = (await this.getJson(`${this.base}/api/${nameToPath(name)}.json`)) as ServerReport;
    this.reports.set(name, { at: Date.now(), data });
    return data;
  }

  async search(query: string, limit = 10): Promise<IndexEntry[]> {
    const q = query.trim().toLowerCase();
    const words = q.split(/\s+/).filter(Boolean);
    const all = await this.getIndex();
    const hits = all.filter((e) => {
      const hay = `${e.name} ${e.title ?? ""}`.toLowerCase();
      return words.every((w) => hay.includes(w));
    });
    const exact = (e: IndexEntry) => (e.name.toLowerCase() === q ? 1 : 0);
    hits.sort((a, b) => exact(b) - exact(a) || (b.score ?? -1) - (a.score ?? -1) || a.name.localeCompare(b.name));
    return hits.slice(0, Math.max(1, Math.min(limit, 50)));
  }
}

export function text(v: unknown, lang: "en" | "zh"): string {
  if (v == null) return "";
  if (typeof v === "string") return v;
  if (typeof v === "object" && v !== null && ("en" in v || "zh" in v)) {
    const o = v as { en?: string; zh?: string };
    return (lang === "zh" ? o.zh ?? o.en : o.en ?? o.zh) ?? "";
  }
  return JSON.stringify(v);
}
