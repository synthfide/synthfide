// Public data shares a TTL cache.
import { echoOf, parseTarget, shard, trimWs, words } from "./lookup.js";

import type { AgentProfile } from "./agents.js";
import type { Trial } from "./trial.js";

export class FindBuildChanged extends Error {}

export const DEFAULT_BASE = "https://synthfide.com/mcp";
/** The remote endpoint's lookup files (static assets of mcp.synthfide.com). */
export const DEFAULT_LOOKUP = "https://mcp.synthfide.com/data";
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
export interface Tip {
  id?: string;
  gain: number;
  en: string;
  zh: string;
}
export interface Report {
  name: string;
  title?: string;
  score: number | null;
  tier?: string | null;
  passed?: number;
  total?: number;
  pending?: number;
  coverage?: number;
  percentile?: number | null;
  weekly_change?: number | null;
  status?: Record<string, string>;
  evidence?: Record<string, unknown>;
  tips?: Tip[];
  card?: { en: string; zh: string };
  claim?: boolean;
  early_claim?: boolean;
  early_no?: number | null;
  summary?: { en: string; zh: string };
  checked_at?: string | null;
  rules?: string;
  /** Usage reports of the last 30 days, once enough independent networks have reported (mcp-score/outcomes.py); null until then. */
  usage_30d?: Record<string, unknown> | null;
  trial?: Trial;
  trial_status?: "unconfirmed";
  /** For each way to install: keys the Registry entry says you must provide, the OSV record count for the exact version
   * and npm install-script declarations (mcp-score/before_install.py), and for a remote address the tools it lists with
   * the server's own marks and the last change between two reads (mcp-score/tool_list.py) and how often its daily checks were answered
   * (mcp-score/uptime.py). Never part of the score. */
  before_install?: Record<string, unknown>[];
  changes?: {
    date: string;
    field: string;
    from: string | string[] | boolean | null;
    to: string | string[] | boolean | null;
    via?: string;
    server_text?: { tool: string; flagged?: { name: string; kinds: ("path" | "url" | "command" | "code")[] }[] };
  }[];
  /** Only while score is null: the checks still to complete, and why the score is not published yet. */
  pending_checks?: string[];
  pending_note?: { en: string; zh: string } | null;
}
export interface Entry {
  name: string;
  title: string;
  score: number | null;
  passed: number;
  total: number;
}
type Fetch = (url: string, init?: RequestInit) => Promise<Response>;

export class NotFound extends Error {}
export const MAX_WORDS = 8;
/** A reverse-DNS namespace and one name: com.example/tool, io.github.someone/tool. */
const FULL_NAME = /^(?=.{3,200}$)(?:[A-Za-z0-9-]+\.)+[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/;

/** Basic Registry facts for any server, scored or not (from api/find/). */
export interface Facts {
  name: string;
  title: string;
  score: number | null;
  scored: boolean;
  kind: string;
  registry_status: string;
  stars: number | null;
  description: string;
}
export type Status = "scored" | "insufficient_evidence" | "unscored" | "ambiguous" | "not_found";
export interface Check {
  status: Status;
  query: string;
  matched_by?: string;
  facts?: Facts;
  report?: Report;
  candidates: Facts[];
  shared_total?: number;
  partial?: boolean;
  limited?: boolean;
  tooLong?: boolean;
  npmAlias?: boolean;
  targetLimit?: number;
}
// every key is prefixed ("npm:", "w:" + letters and digits), so no key can name an object property; values are still checked to be arrays

type Shard = {
  k: Record<string, (string | number)[]>;
  s: Record<string, [string, number | null, boolean, string, string, number | null, string]>;
};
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
  if (typeof v === "object" && ("en" in v || "zh" in v)) {
    const o = v as { en?: string; zh?: string };
    return (lang === "zh" ? (o.zh ?? o.en) : (o.en ?? o.zh)) ?? "";
  }
  return JSON.stringify(v);
}

export const MAX_HELD = 20_000_000; // card bytes kept in memory at most

type Hay = { rows: [Entry, string][]; byName: Map<string, Entry[]> };
type Slot = { at: number; p: Promise<unknown>; size: number; done: boolean };
const FIELDS = ["name", "title", "score", "passed", "total"];

/** Turns either index format into sorted rows; anything else is an error, never an empty index. */
export function parseIndex(raw: unknown): Hay {
  const bad = () => new Error("the score index is malformed");
  let list: Entry[];
  if (Array.isArray(raw)) list = raw as Entry[];
  else if (raw && typeof raw === "object" && Array.isArray((raw as { servers?: unknown }).servers)) {
    const { fields = FIELDS, servers } = raw as { fields?: string[]; servers: unknown[][] };
    if (!Array.isArray(fields) || !fields.includes("name")) throw bad();
    const std = FIELDS.every((k, i) => fields[i] === k); // later columns (registry) are not needed here
    list = servers.map((row) => {
      if (!Array.isArray(row)) throw bad();
      if (std) {
        const [name, title, score, passed, total] = row as [string, string, number | null, number, number];
        return { name, title, score, passed, total };
      }
      const e: Record<string, unknown> = {};
      fields.forEach((k, i) => {
        e[k] = row[i];
      });
      return e as unknown as Entry;
    });
  } else throw bad();
  for (const e of list) if (!e || typeof e.name !== "string") throw bad();
  list = [...list].sort(
    (a, b) => (b.score ?? -1) - (a.score ?? -1) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0),
  );
  const byName = new Map<string, Entry[]>();
  for (const e of list) {
    const k = e.name.toLowerCase(),
      v = byName.get(k);
    if (v) v.push(e);
    else byName.set(k, [e]);
  }
  return { rows: list.map((e) => [e, `${e.name} ${e.title ?? ""}`.toLowerCase()]), byName };
}

export class ScoreClient {
  readonly base: string;
  private cache = new Map<string, Slot>();
  private held = 0;
  private idx?: { at: number; p: Promise<Hay> };

  /** Where the lookup files (find/, words/) are: served by the remote endpoint, not by the score site. */
  readonly lookupBase: string;

  constructor(
    base: string = DEFAULT_BASE,
    private readonly fetchFn: Fetch = (u, i) => fetch(u, i),
    private readonly ttlMs = 10 * 60_000,
    lookupBase?: string,
    /** Asks the official Registry about one full name the lookup files do not have yet (remote endpoint only): null when
     * it gave no such server, undefined when it was not asked. */
    private readonly newlyListed?: (name: string) => Promise<Facts | null | undefined>,
  ) {
    this.base = base.replace(/\/+$/, "");
    this.lookupBase = (lookupBase || DEFAULT_LOOKUP || `${this.base}/api`).replace(/\/+$/, "");
  }

  page(name: string) {
    return `${this.base}/s/${namePath(name)}/`;
  }

  /** A card URL is used (downloaded, linked or returned) only if it is on the same site as the score data. */
  cardUrl(url: unknown): string | undefined {
    try {
      return typeof url === "string" && new URL(url).origin === new URL(this.base).origin ? url : undefined;
    } catch {
      return undefined;
    }
  }

  private async load(url: string, as: "json" | "bytes"): Promise<unknown> {
    // Cards never follow redirects, so the same-site rule holds for every hop.
    const r = await this.fetchFn(url, {
      headers: { accept: as === "json" ? "application/json" : "image/*" },
      redirect: as === "bytes" ? "error" : "follow",
      signal: AbortSignal.timeout(15_000),
    });
    if (r.status === 404) throw new NotFound(url);
    if (!r.ok) throw new Error(`HTTP ${r.status} from ${url}`);
    if (as === "json") return r.json();
    const type = (r.headers.get("content-type") ?? "").split(";")[0];
    if (!/^image\/(jpeg|png|webp)$/.test(type)) throw new Error(`not an image: ${type}`);
    if (Number(r.headers.get("content-length") ?? 0) > MAX_CARD) throw new Error("card too large");
    const chunks: Uint8Array[] = [];
    let size = 0;
    for await (const chunk of r.body as unknown as AsyncIterable<Uint8Array>) {
      size += chunk.length;
      if (size > MAX_CARD) throw new Error("card too large");
      chunks.push(chunk);
    }
    return { type, bytes: Buffer.concat(chunks) };
  }

  private drop(url: string, slot: Slot) {
    if (this.cache.get(url) === slot) {
      this.cache.delete(url);
      this.held -= slot.size;
    }
  }

  /** Least recently used entries go first; requests still running are never evicted, so concurrent calls always share one. */
  private trim() {
    for (const [k, v] of this.cache) {
      if (this.cache.size <= 500 && this.held <= MAX_HELD) break;
      if (v.done) this.drop(k, v);
    }
  }

  /** `check` runs inside the cached promise: data that fails it is never cached. */
  private get<T>(url: string, as: "json" | "bytes", check: (v: any) => T = (v) => v): Promise<T> {
    const hit = this.cache.get(url);
    if (hit && Date.now() - hit.at < this.ttlMs) {
      this.cache.delete(url);
      this.cache.set(url, hit);
      return hit.p as Promise<T>;
    }
    if (hit) this.drop(url, hit);
    const slot: Slot = { at: Date.now(), p: undefined as unknown as Promise<unknown>, size: 0, done: false };
    slot.p = this.load(url, as).then(check);
    this.cache.set(url, slot);
    slot.p.then(
      (v) => {
        slot.done = true;
        if (as === "bytes" && this.cache.get(url) === slot) {
          slot.size = (v as { bytes: Buffer }).bytes.length;
          this.held += slot.size;
        }
        this.trim();
      },
      () => this.drop(url, slot),
    ); // failures are retried on the next call; an old failure never removes a newer entry
    this.trim();
    return slot.p as Promise<T>;
  }

  /** Agent profiles live next to the MCP data: https://synthfide.com/agents/api/<id>.json */
  get agentsBase() {
    return new URL(this.base).origin + "/agents";
  }

  /** The profile for exactly this id, or null when there is none. The URL must stay under /agents/api/ and the profile must name this id. */
  async agent(id: string): Promise<AgentProfile | null> {
    const api = `${this.agentsBase}/api/`;
    const url = new URL(`${api}${id.split("/").map(encodeURIComponent).join("/")}.json`);
    if (url.origin !== new URL(api).origin || !url.pathname.startsWith(new URL(api).pathname) || url.search || url.hash)
      throw new Error("invalid agent id");
    try {
      return await this.get(url.href, "json", (r) => {
        if (!r || typeof r !== "object" || r.id !== id) throw new Error(`agent data for ${id} names another agent`);
        return r as AgentProfile;
      });
    } catch (e) {
      if (e instanceof NotFound) return null;
      throw e;
    }
  }

  /** The profile id a lookup code (16 hex digits) stands for, or null when no profile carries it. */
  async agentKey(code: string): Promise<string | null> {
    if (!/^[0-9a-f]{16}$/.test(code)) return null;
    try {
      return await this.get(`${this.agentsBase}/api/k/${code}.json`, "json", (r) => {
        if (!r || typeof r !== "object" || typeof r.id !== "string") throw new Error("lookup code data unreadable");
        return r.id as string;
      });
    } catch (e) {
      if (e instanceof NotFound) return null;
      throw e;
    }
  }

  /** A server's report. The JSON must be about the server that was asked for. */
  report(name: string): Promise<Report> {
    const want = name.trim();
    return this.get(`${this.base}/api/${namePath(name)}.json`, "json", (r) => {
      if (!r || typeof r !== "object" || r.name !== want)
        throw new Error(`score data for ${want} names another server`);
      return r as Report;
    });
  }

  /** A score card image, only from the same site as the score data. */
  card(url: string): Promise<{ type: string; bytes: Buffer }> {
    if (!this.cardUrl(url)) return Promise.reject(new Error("card from another site"));
    return this.get(url, "bytes");
  }

  /** The index is held apart from the per-URL cache, so card and report traffic never pushes it out before its TTL. */
  index(): Promise<Hay> {
    if (this.idx && Date.now() - this.idx.at < this.ttlMs) return this.idx.p;
    const slot = {
      at: Date.now(),
      p: this.load(`${this.base}/api/index.json`, "json").then(parseIndex, (e) => {
        throw e instanceof NotFound ? new Error("the score index is not available") : e; // a missing index is not a missing server
      }),
    };
    this.idx = slot;
    slot.p.catch(() => {
      if (this.idx === slot) this.idx = undefined;
    });
    return slot.p;
  }

  /** Every word must appear in the name or title. Exact name first (names can differ only by letter case: the exact spelling wins), then by score (unscored last), then by name. */
  async search(query: string, limit = 10): Promise<Entry[]> {
    const q = query.trim().toLowerCase(),
      words = q.split(/\s+/).filter(Boolean),
      n = Math.max(1, Math.min(limit, 50));
    const { rows, byName } = await this.index(),
      same = byName.get(q),
      exact = same?.find((e) => e.name === query.trim()) ?? same?.[0],
      out: Entry[] = exact ? [exact] : [];
    for (const [e, h] of rows) {
      if (out.length >= n) break;
      if (e !== exact && words.every((w) => h.includes(w))) out.push(e);
    }
    return out;
  }

  /** A full Registry name returns that server or nothing (never another server). A search word returns the one server it matches, or the candidates. */
  async resolve(q: string): Promise<{ report?: Report; matches: string[] }> {
    if (q.includes("/")) {
      try {
        return { report: await this.report(q), matches: [] };
      } catch (e) {
        if (!(e instanceof NotFound)) throw e;
      }
      return { matches: (await this.search(q, 10)).map((h) => h.name).filter((n) => n !== q.trim()) };
    }
    const hits = await this.search(q, 10);
    if (hits.length === 1) return { report: await this.report(hits[0].name), matches: [] };
    return { matches: hits.map((h) => h.name) };
  }

  /** One small file for find_tool (find-index.js). Files of another build than the rules are read again once. */
  async findFile(file: string, build?: string): Promise<any> {
    const url = `${this.lookupBase}/need/${file}.json`;
    const data = await this.get(url, "json", (v) => {
      if (
        !v ||
        typeof v.build !== "string" ||
        (file !== "rules" && (!v.rows || typeof v.rows !== "object" || Array.isArray(v.rows)))
      )
        throw new Error("Invalid find_tool file");
      return v;
    });
    if (build && data.build !== build) {
      for (const [u, slot] of this.cache) if (u.startsWith(`${this.lookupBase}/need/`)) this.drop(u, slot);
      throw new FindBuildChanged();
    }
    return build ? data.rows : data;
  }

  /** One lookup shard; every shard exists once the lookup files are published, so a 404 means "not published yet". */
  private shard(dir: "find" | "words", key: string): Promise<any> {
    return this.get(`${this.lookupBase}/${dir}/${shard(key)}.json`, "json", (v) => {
      if (!v || typeof v !== "object" || (dir === "find" && (typeof v.k !== "object" || typeof v.s !== "object")))
        throw new Error("the lookup data is malformed");
      return v;
    });
  }

  /** Registry facts for one name: the exact spelling, or the only server whose name differs just by letter case. */
  async facts(name: string): Promise<Facts | undefined> {
    const key = "name:" + name.toLowerCase(),
      sh: Shard = await this.shard("find", key);
    const hit = sh.k[key],
      names = (Array.isArray(hit) ? hit : []).filter((n): n is string => typeof n === "string");
    const real = names.find((n) => n === name) ?? (names.length === 1 ? names[0] : undefined);
    const f = real ? sh.s[real] : undefined;
    if (!real || !Array.isArray(f)) return undefined;
    return {
      name: real,
      title: f[0],
      score: f[1],
      scored: f[2],
      kind: f[3],
      registry_status: f[4],
      stars: f[5],
      description: f[6],
    };
  }

  /** Words search over names, titles and descriptions: servers that match more words, and match them in the name or
   * publisher rather than the description, come first; ties keep the published order (repository stars, then scored). */
  async searchWords(
    query: string,
    limit = 10,
  ): Promise<{ name: string; title: string; score: number | null; matched: number; words: number }[]> {
    const ws = [...new Set(words(query))].slice(0, MAX_WORDS);
    if (!ws.length) return [];
    const acc = new Map<string, { w: number; rank: number; score: number | null; title: string; matched: number }>();
    const lists = await Promise.all(
      ws.map(async (w) => {
        const v = (await this.shard("words", "w:" + w))[w];
        return (Array.isArray(v) ? v : []) as [string, number, number | null, string?][];
      }),
    );
    for (const list of lists)
      list.forEach(([n, w, score, title], i) => {
        const a = acc.get(n);
        if (a) {
          a.w += w;
          a.rank += i;
          a.matched++;
        } else acc.set(n, { w, rank: i, score, title: title ?? "", matched: 1 });
      });
    for (const [, a] of acc) a.rank += 300 * (lists.length - a.matched); // a list a server is missing from counts as its end
    return [...acc]
      .sort((x, y) => y[1].matched - x[1].matched || y[1].w - x[1].w || x[1].rank - y[1].rank || (x[0] < y[0] ? -1 : 1))
      .slice(0, Math.max(1, Math.min(limit, 50)))
      .map(([name, a]) => ({ name, title: a.title, score: a.score, matched: a.matched, words: ws.length }));
  }

  /** Finds the one server an agent means from anything it has, and says how sure the match is. Never gives one server's
   * score for another: a name that differs only by case, a shared host or two ecosystems naming different servers are ambiguous. */
  async check(query: string): Promise<Check> {
    const raw = trimWs(query),
      t = parseTarget(raw),
      q = echoOf(raw, t),
      { groups, how, host } = t;
    if (t.targetLimit) return { status: "ambiguous", query: q, candidates: [], targetLimit: t.targetLimit };
    if (t.npmAlias) return { status: "not_found", query: q, candidates: [], npmAlias: true };
    // The lookup files are rebuilt a few times a day. A server registered since then is asked for by its full name, before
    // anything looser is tried: a name that differs only by case, a host or an image may belong to another server.
    const key = "name:" + raw.toLowerCase();
    if (this.newlyListed && how[key] && FULL_NAME.test(raw)) {
      const hit = ((await this.shard("find", key)) as Shard).k[key],
        known = (Array.isArray(hit) ? hit : []).filter((n): n is string => typeof n === "string");
      if (!known.includes(raw)) {
        const facts = await this.newlyListed(raw).catch(() => null); // the Registry not answering leaves the usual answer
        if (facts) return { status: "unscored", query: q, matched_by: "Registry name", facts, candidates: [] };
        if (facts === undefined && known.length) {
          // it may be a new server of its own: the user confirms the other spelling
          const candidates = (await Promise.all(known.slice(0, 5).map((n) => this.facts(n)))).filter(
            (f): f is Facts => !!f,
          );
          return {
            status: "ambiguous",
            query: q,
            matched_by: "Registry name",
            candidates,
            shared_total: known.length,
            partial: true,
          };
        }
      }
    }
    for (const g of groups) {
      const found = new Map<string, string>();
      let total = 0,
        cut = false;
      // Keep one match group across batches, even if an earlier batch already found a package.
      const batchSize = 5;
      for (let start = 0; start < g.length; start += batchSize) {
        const keys = g.slice(start, start + batchSize);
        const shards: Shard[] = await Promise.all(keys.map((k) => this.shard("find", k)));
        for (const [i, k] of keys.entries()) {
          const hit = shards[i].k[k];
          if (!Array.isArray(hit) || !hit.length) continue;
          let names = hit.filter((n): n is string => typeof n === "string");
          if (k.startsWith("name:") && names.includes(raw)) names = [raw]; // exact spelling wins over a case-only twin
          const n = typeof hit[hit.length - 1] === "number" ? (hit[hit.length - 1] as number) : names.length;
          if (n > names.length) cut = true;
          total += n;
          for (const x of names) if (!found.has(x)) found.set(x, how[k]);
        }
      }
      if (!found.size) continue;
      const names = [...found.keys()],
        by = [...new Set(found.values())].join(", ");
      const hostOnly = g.every((k) => host.has(k));
      if (names.length === 1 && !cut && !hostOnly) {
        const facts = await this.facts(names[0]);
        if (facts) return this.withReport({ status: "unscored", query: q, matched_by: by, facts, candidates: [] });
      }
      const candidates = (await Promise.all(names.slice(0, 5).map((n) => this.facts(n)))).filter(
        (f): f is Facts => !!f,
      );
      return {
        status: "ambiguous",
        query: q,
        matched_by: by,
        candidates,
        shared_total: cut ? total : names.length,
        partial: hostOnly,
      };
    }
    // suggestions must match every word; a query with more words than a search reads gets none rather than a guess
    if (new Set(words(raw)).size > MAX_WORDS) return { status: "not_found", query: q, candidates: [], tooLong: true };
    const found = (await this.searchWords(raw, 5)).filter((h) => h.matched === h.words);
    const candidates = (await Promise.all(found.map((h) => this.facts(h.name)))).filter((f): f is Facts => !!f);
    return {
      status: candidates.length ? "ambiguous" : "not_found",
      query: q,
      matched_by: candidates.length ? "search" : undefined,
      candidates,
      partial: candidates.length > 0,
    };
  }

  private async withReport(c: Check): Promise<Check> {
    if (!c.facts?.scored) return c;
    try {
      c.report = await this.report(c.facts.name);
    } catch (e) {
      // listed as scored but its data is missing: the data is out of step, which is not the same as "not scored"
      throw e instanceof NotFound
        ? new Error("the score data for this server is being updated; try again in a few minutes")
        : e;
    }
    c.status = c.report.score == null ? "insufficient_evidence" : "scored";
    return c;
  }
}
