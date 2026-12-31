// Instant claims: a maintainer proves control of a server listed in the official MCP Registry and the claim, and an
// Early Claim place when one is due, are recorded at once. D1 is the only place ledger and this module the only code
// that gives places; the daily scan re-checks claims and ends them through the internal entry (/claim/internal).
// 即时认领：维护者证明自己控制官方 MCP Registry 中的服务器，认领（以及应得的早期认领名额）当场记录。
// D1 是唯一的名额账本，本模块是唯一发放名额的代码；每日扫描通过内部入口复查和结束认领。
//
// Ways to prove control, all checked live:
//   github_login  the signed-in GitHub user is an admin of the repository listed in the Registry entry, or is the
//                 user named by an io.github.<user> namespace (the Registry checked that login when it was published)
//   file          .github/synthfide.json on the listed repository's default branch, or
//                 https://<namespace domain>/.well-known/synthfide.json, naming the server (as the daily scan reads it)
//   dns           a TXT record "synthfide=<name>" at _synthfide.<namespace domain>
//   gist          a gist by the io.github.<user> namespace's user holding a one-time challenge (gh gist create)
// Rules shared with mcp-score/claims.py: names_in(), the 500-place limit, one place per owner, repository and server.

import type { Facts } from "./data.js";

export const EARLY_LIMIT = 500;
export const COOLDOWN_S = 30; // one live check per server at a time
export const CHALLENGE_TTL_S = 3600;
export const STALE_H = 72; // a claim not re-verified for this long is not shown (claims.py STALE_HOURS)
export const REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers";
export type Method = "github_login" | "file" | "dns" | "gist";
export const METHODS: readonly Method[] = ["github_login", "file", "dns", "gist"];

export interface Stmt {
  bind(...v: unknown[]): Stmt;
  first<T = Record<string, unknown>>(): Promise<T | null>;
  run(): Promise<{ meta: { changes: number } }>;
  all<T = Record<string, unknown>>(): Promise<{ results: T[] }>;
}
export interface DB {
  prepare(sql: string): Stmt;
  batch(s: Stmt[]): Promise<unknown[]>;
}
export type Fetch = (url: string, init?: RequestInit) => Promise<Response>;
export interface Deps {
  db: DB;
  fetch: Fetch;
  secret: string; // HMAC key for challenges and login state
  eligible: (name: string) => Promise<boolean | null>; // in the launch snapshot? null: cannot tell now
  registrable: (host: string) => Promise<string | null>; // eTLD+1 by the Public Suffix List; null: list unavailable
  github?: { id: string; secret: string }; // the OAuth App: login, and authenticated reads of public data
  now?: () => number;
}
export type Note = { en: string; zh: string };
const N = (en: string, zh: string): Note => ({ en, zh });

// ------------------------------------------------------------------ rules shared with claims.py
/** Server names a claim document names: {"server": n} or {"servers": [...]}, or a list of those; no wildcards. */
export function namesIn(doc: unknown): Set<string> {
  const out = new Set<string>();
  for (const i of Array.isArray(doc) ? doc : [doc]) {
    if (!i || typeof i !== "object" || Array.isArray(i)) continue;
    const o = i as Record<string, unknown>;
    const v = o.server || o.servers; // as Python: an empty "server" falls through to "servers"
    for (const x of typeof v === "string" ? [v] : Array.isArray(v) ? v : [])
      if (typeof x === "string" && !x.includes("*")) out.add(x);
  }
  return out;
}
export const posInt = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v) && v > 0;
export const NAME = /^[A-Za-z0-9][A-Za-z0-9.-]{0,120}\/[A-Za-z0-9._-]{1,200}$/;

/** The namespace's domain for a domain namespace (com.example.api/x -> api.example.com); null for platform namespaces. */
export function namespaceDomain(name: string): string | null {
  const ns = name.split("/")[0].toLowerCase();
  if (ns.startsWith("io.github.") || ns.startsWith("io.gitlab.") || !ns.includes(".")) return null;
  const host = ns.split(".").reverse().join(".");
  return /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(host) ? host : null;
}
/** The user or organisation of an io.github.<x> namespace. */
export function githubNamespace(name: string): string | null {
  const ns = name.split("/")[0];
  return /^io\.github\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/i.test(ns) ? ns.slice("io.github.".length) : null;
}
export function parseGithub(url: unknown): { owner: string; repo: string } | null {
  if (typeof url !== "string") return null;
  const m = /^https?:\/\/(?:www\.)?github\.com\/([A-Za-z0-9-]{1,39})\/([A-Za-z0-9._-]{1,100}?)(?:\.git)?\/?$/i.exec(
    url.trim(),
  );
  return m && m[2] !== "." && m[2] !== ".." ? { owner: m[1], repo: m[2] } : null;
}

// ------------------------------------------------------------------ helpers
const enc = new TextEncoder();
const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");
// UTF-8 first: signed results carry Chinese notes, and btoa takes Latin-1 only
const b64u = (s: string) =>
  btoa(String.fromCharCode(...enc.encode(s)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
const unb64u = (s: string) =>
  new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));
async function hmac(secret: string, label: string, msg: string): Promise<string> {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
  ]);
  return hex(await crypto.subtle.sign("HMAC", k, enc.encode(label + "|" + msg)));
}
const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
class ReadError extends Error {}
/** A body that could not be read is a ReadError (the source did not answer); one that is not JSON is a SyntaxError. */
async function readJson(r: Response, max = 20_000): Promise<unknown> {
  let t: string;
  try {
    t = await r.text();
  } catch {
    throw new ReadError("read");
  }
  if (t.length > max) throw new SyntaxError("too large");
  return JSON.parse(t);
}

/** Signed, expiring, one-purpose token: <b64(json)>.<hmac>. */
export async function sign(secret: string, purpose: string, body: Record<string, unknown>): Promise<string> {
  const p = b64u(JSON.stringify(body));
  return `${p}.${(await hmac(secret, purpose, p)).slice(0, 32)}`;
}
export async function unsign(
  secret: string,
  purpose: string,
  tok: unknown,
  now: number,
): Promise<Record<string, unknown> | null> {
  if (typeof tok !== "string" || tok.length > 2000) return null;
  const [p, s] = tok.split(".");
  if (!p || !s || (await hmac(secret, purpose, p)).slice(0, 32) !== s) return null;
  try {
    const b = JSON.parse(unb64u(p));
    return b && typeof b === "object" && typeof b.exp === "number" && b.exp * 1000 > now ? b : null;
  } catch {
    return null;
  }
}

// ------------------------------------------------------------------ the Registry entry
export interface Entry {
  name: string;
  status: string;
  repo: { owner: string; repo: string } | null;
  domain: string | null;
  ghns: string | null;
}
/** The latest published version of exactly this name; null when the Registry has none, "unknown" when it cannot tell. */
async function latest(
  get: Fetch,
  name: string,
  init?: RequestInit,
): Promise<{ server: any; status: string } | null | "unknown"> {
  let r: Response;
  try {
    r = await get(`${REGISTRY}/${encodeURIComponent(name)}/versions/latest`, {
      ...init,
      headers: { accept: "application/json" },
    });
  } catch {
    return "unknown";
  }
  if (r.status === 404) return null;
  if (!r.ok) return "unknown";
  let b: any;
  try {
    b = await readJson(r, 400_000);
  } catch {
    return "unknown";
  }
  const s = b?.server;
  if (!s || s.name !== name) return "unknown";
  const st = b?._meta?.["io.modelcontextprotocol.registry/official"]?.status;
  return typeof st === "string" ? { server: s, status: st } : "unknown"; // a missing status is never read as active
}
export async function registryEntry(d: Deps, name: string): Promise<Entry | null | "unknown"> {
  const l = await latest(d.fetch, name);
  if (!l || l === "unknown") return l;
  const s = l.server;
  return {
    name,
    status: l.status,
    repo:
      s.repository?.source === "github" || /github\.com/i.test(String(s.repository?.url ?? ""))
        ? parseGithub(s.repository?.url)
        : null,
    domain: namespaceDomain(name),
    ghns: githubNamespace(name),
  };
}
/** Registry facts for a name the lookup files do not have yet, in the same shape as mcp-score/lookup.py facts(). */
export async function registryFacts(get: Fetch, name: string): Promise<Facts | undefined> {
  const l = await latest(get, name, { cache: "no-store", signal: AbortSignal.timeout(3_000) });
  if (!l || l === "unknown") return undefined;
  const s = l.server,
    line = (v: unknown, max: number) => (typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, max) : "");
  return {
    name,
    title: line(s.title, 200),
    score: null,
    scored: false,
    kind: s.packages?.length ? "package" : s.remotes?.length ? "remote" : "unknown",
    registry_status: l.status,
    stars: null,
    description: line(s.description, 160),
  };
}

// ------------------------------------------------------------------ GitHub reads
export async function gh(d: Deps, path: string, token?: string): Promise<{ status: number; body: any }> {
  const h: Record<string, string> = {
    accept: "application/vnd.github+json",
    "user-agent": "synthfide-claim",
    "x-github-api-version": "2022-11-28",
  };
  if (token) h.authorization = `Bearer ${token}`;
  else if (d.github) h.authorization = "Basic " + btoa(`${d.github.id}:${d.github.secret}`); // the app's own allowance for public data
  try {
    const r = await d.fetch(`https://api.github.com${path}`, { headers: h });
    let body: any = null;
    try {
      body = await readJson(r, 600_000);
    } catch {
      body = null;
    }
    return { status: r.status, body };
  } catch {
    return { status: 0, body: null };
  }
}
type RepoIds =
  | { repo_id: number; owner_id: number; owner: string; full_name: string; fork: boolean; admin?: boolean }
  | "missing"
  | "unknown";
async function repoIds(d: Deps, o: string, r: string, token?: string): Promise<RepoIds> {
  const x = await gh(d, `/repos/${encodeURIComponent(o)}/${encodeURIComponent(r)}`, token);
  if (x.status === 404) return "missing";
  if (x.status !== 200 || !x.body) return "unknown";
  const b = x.body;
  if (!posInt(b.id) || !posInt(b.owner?.id) || typeof b.fork !== "boolean" || b.private === true)
    return b.private === true ? "missing" : "unknown";
  return {
    repo_id: b.id,
    owner_id: b.owner.id,
    owner: b.owner.login,
    full_name: b.full_name,
    fork: b.fork,
    admin: b.permissions && typeof b.permissions.admin === "boolean" ? b.permissions.admin : undefined,
  };
}

// ------------------------------------------------------------------ identities
export interface Identity {
  kind: "github" | "domain";
  owner_key: string;
  repo_key: string;
  repo_id: number | null;
  owner_id: number | null;
  evidence: string;
  label: string;
}
type Check =
  { ok: true; id: Identity } | { ok: false; why: "missing" | "withdrawn" | "unknown" | "ineligible"; note: Note };
const fail = (why: "missing" | "withdrawn" | "unknown" | "ineligible", note: Note): Check => ({ ok: false, why, note });
// A server whose Registry entry lists a GitHub repository is claimed through that repository only, so one repository
// never holds two identities (and two places).
const LISTED = N(
  "This server's Registry entry lists a GitHub repository: claim it with GitHub sign-in or the claim file in that repository.",
  "这个服务器的 Registry 条目登记了 GitHub 仓库：请用 GitHub 登录或该仓库里的认领文件认领。",
);
const BUSY = N(
  "The check could not finish right now (the source did not answer). Nothing was changed; try again in a few minutes.",
  "暂时无法完成核验（来源没有响应）。没有做任何改动，请几分钟后再试。",
);

function githubIdentity(ids: Exclude<RepoIds, "missing" | "unknown">, evidence: string): Identity {
  return {
    kind: "github",
    owner_key: `github:${ids.owner_id}`,
    repo_key: `repo:${ids.repo_id}`,
    repo_id: ids.repo_id,
    owner_id: ids.owner_id,
    evidence,
    label: ids.owner,
  };
}

/** file: the listed repository's claim file (read through the API at the default branch, never a cache), else the
 * namespace domain's /.well-known/synthfide.json. */
export async function checkFile(d: Deps, e: Entry): Promise<Check> {
  if (e.repo) {
    const ids = await repoIds(d, e.repo.owner, e.repo.repo);
    if (ids === "unknown") return fail("unknown", BUSY);
    if (ids === "missing")
      return fail(
        "missing",
        N(
          "The repository listed in the Registry entry was not found or is private.",
          "Registry 条目登记的仓库不存在或不是公开的。",
        ),
      );
    if (ids.fork)
      return fail(
        "ineligible",
        N("The listed repository is a fork; forks cannot claim.", "登记的仓库是 fork，fork 不能认领。"),
      );
    const f = await gh(
      d,
      `/repos/${encodeURIComponent(e.repo.owner)}/${encodeURIComponent(e.repo.repo)}/contents/.github/synthfide.json`,
    );
    if (f.status === 404)
      return fail(
        "missing",
        N(
          `.github/synthfide.json was not found on the default branch of ${ids.full_name}.`,
          `在 ${ids.full_name} 的默认分支上没有找到 .github/synthfide.json。`,
        ),
      );
    else if (
      f.status !== 200 ||
      typeof f.body?.content !== "string" ||
      f.body.encoding !== "base64" ||
      (f.body.size ?? 0) > 20_000
    )
      return fail("unknown", BUSY);
    else {
      let doc: unknown;
      try {
        doc = JSON.parse(
          new TextDecoder().decode(Uint8Array.from(atob(f.body.content.replace(/\s+/g, "")), (c) => c.charCodeAt(0))),
        );
      } catch {
        return fail(
          "missing",
          N(".github/synthfide.json is not valid JSON.", ".github/synthfide.json 不是有效的 JSON。"),
        );
      }
      if (!namesIn(doc).has(e.name))
        return fail(
          "withdrawn",
          N(`.github/synthfide.json does not name ${e.name}.`, `.github/synthfide.json 里没有写 ${e.name}。`),
        );
      return {
        ok: true,
        id: githubIdentity(ids, `https://github.com/${ids.full_name}/blob/HEAD/.github/synthfide.json`),
      };
    }
  }
  if (!e.domain)
    return fail(
      "ineligible",
      N(
        "This server's Registry entry lists no GitHub repository and has no domain namespace, so a claim file has nowhere to go. Use GitHub sign-in.",
        "这个服务器的 Registry 条目没有登记 GitHub 仓库，也不是域名命名空间，认领文件无处可放。请用 GitHub 登录认领。",
      ),
    );
  const url = `https://${e.domain}/.well-known/synthfide.json`;
  let r: Response;
  try {
    r = await d.fetch(url, { redirect: "manual", headers: { accept: "application/json" } });
  } catch {
    return fail("unknown", BUSY);
  }
  if (r.status === 404 || r.status === 410) return fail("missing", N(`${url} was not found.`, `没有找到 ${url}。`));
  if (r.status !== 200)
    return fail(
      "unknown",
      N(
        `${url} answered ${r.status}; it must answer 200 with JSON, without a redirect.`,
        `${url} 返回 ${r.status}；需要直接返回 200 和 JSON，不能跳转。`,
      ),
    );
  let doc: unknown;
  try {
    doc = await readJson(r);
  } catch (x) {
    if (x instanceof ReadError) return fail("unknown", BUSY);
    return fail("missing", N(`${url} is not valid JSON (at most 20 KB).`, `${url} 不是有效的 JSON（最多 20 KB）。`));
  }
  if (!namesIn(doc).has(e.name))
    return fail("withdrawn", N(`${url} does not name ${e.name}.`, `${url} 里没有写 ${e.name}。`));
  return domainIdentity(d, e, url);
}

async function domainIdentity(d: Deps, e: Entry, evidence: string): Promise<Check> {
  const reg = await d.registrable(e.domain!);
  if (!reg) return fail("unknown", BUSY);
  return {
    ok: true,
    id: {
      kind: "domain",
      owner_key: `domain:${reg}`,
      repo_key: `domain:${reg}`,
      repo_id: null,
      owner_id: null,
      evidence,
      label: reg,
    },
  };
}

/** dns: TXT "synthfide=<name>" at _synthfide.<namespace domain>, read through DNS over HTTPS. */
export async function checkDns(d: Deps, e: Entry): Promise<Check> {
  if (!e.domain)
    return fail(
      "ineligible",
      N("DNS records work only for servers under a domain namespace.", "DNS 记录只适用于域名命名空间下的服务器。"),
    );
  if (e.repo) return fail("ineligible", LISTED);
  const q = `_synthfide.${e.domain}`;
  let b: any;
  try {
    const r = await d.fetch(`https://dns.google/resolve?name=${encodeURIComponent(q)}&type=TXT`, {
      headers: { accept: "application/dns-json" },
    });
    if (!r.ok) return fail("unknown", BUSY);
    b = await readJson(r, 100_000);
  } catch {
    return fail("unknown", BUSY);
  }
  if (b?.TC) return fail("unknown", BUSY);
  if (b?.Status === 3)
    return fail(
      "missing",
      N(
        `No DNS name ${q} yet. Add the TXT record, wait a minute, then check again.`,
        `还没有 ${q} 这条 DNS 记录。添加 TXT 记录后等一分钟再核验。`,
      ),
    );
  if (b?.Status !== 0) return fail("unknown", BUSY);
  const want = `synthfide=${e.name}`;
  const txt = (Array.isArray(b.Answer) ? b.Answer : [])
    .filter((a: any) => a?.type === 16 && String(a.name).toLowerCase().replace(/\.$/, "") === q)
    .map((a: any) =>
      String(a.data ?? "")
        .replace(/^"|"$/g, "")
        .replace(/"\s*"/g, ""),
    ); // one record split into strings
  if (!txt.includes(want))
    return fail("missing", N(`The TXT record at ${q} must be exactly: ${want}`, `${q} 的 TXT 记录必须正好是：${want}`));
  return domainIdentity(d, e, `dns:TXT ${q}`);
}

/** The one-time text an io.github.<user> namespace's user publishes in a gist. */
export async function gistChallenge(d: Deps, name: string): Promise<string> {
  const now = d.now?.() ?? Date.now();
  return `synthfide-claim ${name} ${await sign(d.secret, "gist", { n: name, exp: Math.floor(now / 1000) + CHALLENGE_TTL_S, r: crypto.randomUUID().slice(0, 8) })}`;
}
/** gist: a gist owned by the namespace's user that holds a valid challenge for this server. */
export async function checkGist(d: Deps, e: Entry, gistId: unknown): Promise<Check> {
  if (!e.ghns)
    return fail(
      "ineligible",
      N("Gist proof works for io.github.<user> namespaces.", "gist 方式只适用于 io.github.<用户> 命名空间。"),
    );
  if (
    typeof gistId !== "string" ||
    !/^(?:https:\/\/gist\.github\.com\/[A-Za-z0-9-]+\/)?([0-9a-f]{20,40})\/?$/i.test(gistId.trim())
  )
    return fail("missing", N("Give the gist's id or URL.", "请提供 gist 的 id 或网址。"));
  const id = /([0-9a-f]{20,40})\/?$/i.exec(gistId.trim())![1];
  const g = await gh(d, `/gists/${id}`);
  if (g.status === 404) return fail("missing", N("That gist was not found.", "没有找到这个 gist。"));
  if (g.status !== 200 || !g.body) return fail("unknown", BUSY);
  const owner = g.body.owner;
  if (!owner || String(owner.login).toLowerCase() !== e.ghns.toLowerCase() || !posInt(owner.id))
    return fail(
      "missing",
      N(`The gist must be created by the GitHub account ${e.ghns}.`, `gist 必须由 GitHub 账号 ${e.ghns} 创建。`),
    );
  // the gist's link becomes the claim's public proof: a secret gist would be published without its owner meaning to
  if (g.body.public !== true)
    return fail(
      "missing",
      N(
        "The gist must be public, because its link is published as the claim's proof. Create it with gh gist create --public.",
        "gist 必须是公开的，因为它的链接会作为认领证明公开。请用 gh gist create --public 创建。",
      ),
    );
  if (owner.type && owner.type !== "User")
    return fail(
      "ineligible",
      N("Organisation namespaces use GitHub sign-in or a claim file.", "组织命名空间请用 GitHub 登录或认领文件。"),
    );
  const now = d.now?.() ?? Date.now();
  let ok = false;
  for (const f of Object.values(g.body.files ?? {}) as any[]) {
    for (const line of String(f?.content ?? "").split(/\s*\n\s*/)) {
      const m = /^synthfide-claim (\S+) (\S+)$/.exec(line.trim());
      if (m && m[1] === e.name) {
        const b = await unsign(d.secret, "gist", m[2], now);
        if (b && b.n === e.name) ok = true;
      }
    }
  }
  if (!ok)
    return fail(
      "missing",
      N(
        "The gist holds no valid challenge for this server (challenges last one hour). Ask for a new one.",
        "gist 里没有这个服务器的有效挑战码（挑战码一小时内有效）。请重新获取。",
      ),
    );
  // the namespace's user: the place is theirs; a listed repository of the same owner is bound too
  const ev = `https://gist.github.com/${owner.login}/${id}`;
  if (!e.repo)
    return {
      ok: true,
      id: {
        kind: "github",
        owner_key: `github:${owner.id}`,
        repo_key: `server:${e.name}`,
        repo_id: null,
        owner_id: owner.id,
        evidence: ev,
        label: owner.login,
      },
    };
  const repo = await repoIds(d, e.repo.owner, e.repo.repo);
  if (repo === "unknown") return fail("unknown", BUSY);
  if (repo === "missing" || repo.fork || repo.owner_id !== owner.id) return fail("ineligible", LISTED);
  return { ok: true, id: githubIdentity(repo, ev) };
}

/** github_login: with the signed-in user's token. Admin of the listed repository, or the user of an io.github.<user> namespace. */
export async function checkLogin(d: Deps, e: Entry, token: string): Promise<Check> {
  const me = await gh(d, "/user", token);
  if (me.status !== 200 || !posInt(me.body?.id)) return fail("unknown", BUSY);
  if (e.repo) {
    const ids = await repoIds(d, e.repo.owner, e.repo.repo, token);
    if (ids === "unknown") return fail("unknown", BUSY);
    if (ids === "missing")
      return fail(
        "missing",
        N(
          "The repository listed in the Registry entry was not found or is private.",
          "Registry 条目登记的仓库不存在或不是公开的。",
        ),
      );
    if (ids.fork)
      return fail(
        "ineligible",
        N("The listed repository is a fork; forks cannot claim.", "登记的仓库是 fork，fork 不能认领。"),
      );
    if (ids.admin === true) return { ok: true, id: githubIdentity(ids, `https://github.com/${ids.full_name}`) };
    if (ids.admin === undefined)
      return fail(
        "unknown",
        N(
          `GitHub did not say whether ${me.body.login} administers ${ids.full_name} (an organisation may restrict this app). Use the claim file instead.`,
          `GitHub 没有返回 ${me.body.login} 是否是 ${ids.full_name} 的管理员（组织可能限制了这个应用）。请改用认领文件。`,
        ),
      );
    return fail(
      "missing",
      N(`${me.body.login} is not an admin of ${ids.full_name}.`, `${me.body.login} 不是 ${ids.full_name} 的管理员。`),
    );
  }
  if (e.ghns && String(me.body.login).toLowerCase() === e.ghns.toLowerCase() && (me.body.type ?? "User") === "User")
    return {
      ok: true,
      id: {
        kind: "github",
        owner_key: `github:${me.body.id}`,
        repo_key: `server:${e.name}`,
        repo_id: null,
        owner_id: me.body.id,
        evidence: `https://github.com/${me.body.login}`,
        label: me.body.login,
      },
    };
  return fail(
    "missing",
    N(
      `${me.body.login} is not the GitHub user of this namespace.`,
      `${me.body.login} 不是这个命名空间对应的 GitHub 用户。`,
    ),
  );
}

// ------------------------------------------------------------------ the ledger
export interface Result {
  name: string;
  claim_status: "verified" | "not_verified" | "busy" | "ineligible";
  method?: Method;
  note: Note;
  early_status?:
    "awarded" | "already" | "owner_has_place" | "repository_has_place" | "not_eligible" | "full" | "lost" | "unknown";
  early_no?: number | null;
  awarded_total: number;
  remaining: number;
  page: string;
}
export const page = (name: string) => `https://synthfide.com/mcp/s/${name}/`;

export async function counts(db: DB): Promise<{ awarded_total: number; remaining: number }> {
  const r = await db.prepare("SELECT count(*) AS n FROM places").bind().first<{ n: number }>();
  const n = Math.min(EARLY_LIMIT, Number(r?.n ?? 0));
  return { awarded_total: n, remaining: EARLY_LIMIT - n };
}

/** Takes the server's cooldown slot: true when this caller may check now. */
export async function takeSlot(db: DB, name: string, now: number): Promise<boolean> {
  const r = await db
    .prepare(
      "INSERT INTO claim_lock (name, until) VALUES (?1, ?2) ON CONFLICT(name) DO UPDATE SET until = excluded.until WHERE claim_lock.until <= ?3",
    )
    .bind(name, Math.floor(now / 1000) + COOLDOWN_S, Math.floor(now / 1000))
    .run();
  return r.meta.changes > 0;
}

/** Records a verified claim and gives a place when one is due, in one transaction. */
export async function settle(
  d: Deps,
  name: string,
  method: Method,
  id: Identity,
  source: string,
  eligible: boolean | null,
): Promise<Result> {
  const db = d.db,
    now = d.now?.() ?? Date.now(),
    at = iso(now);
  const had = await db.prepare("SELECT early_no FROM places WHERE name = ?1").bind(name).first<{ early_no: number }>();
  const stmts: Stmt[] = [];
  // The same identity takes the method it proved last; an active claim of another identity is never replaced (the
  // daily re-check ends it first, when that identity no longer holds).
  stmts.push(
    db
      .prepare(
        "INSERT INTO claims (name, method, kind, owner_key, repo_key, repo_id, owner_id, evidence, first_verified, last_verified, status, version) " +
          "VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?9, 'active', 1) ON CONFLICT(name) DO UPDATE SET " +
          "method = excluded.method, " +
          "kind = excluded.kind, owner_key = excluded.owner_key, repo_key = excluded.repo_key, repo_id = excluded.repo_id, owner_id = excluded.owner_id, " +
          "evidence = excluded.evidence, " +
          "first_verified = CASE WHEN claims.status = 'active' AND claims.owner_key = excluded.owner_key THEN claims.first_verified ELSE excluded.first_verified END, " +
          "last_verified = excluded.last_verified, status = 'active', ended_at = NULL, ended_why = NULL, missing = 0, first_missing = NULL, version = claims.version + 1 " +
          "WHERE claims.status <> 'active' OR (claims.owner_key = excluded.owner_key AND claims.repo_key = excluded.repo_key)",
      )
      .bind(name, method, id.kind, id.owner_key, id.repo_key, id.repo_id, id.owner_id, id.evidence, at),
  );
  if (eligible) {
    // the place: numbered in order, at most EARLY_LIMIT, one per server, owner and repository, never reopened
    stmts.push(
      db
        .prepare(
          "INSERT INTO places (early_no, name, owner_key, repo_key, awarded_at, method, label) " +
            "SELECT (SELECT count(*) + 1 FROM places), ?1, ?2, ?3, ?4, ?5, ?6 WHERE (SELECT count(*) FROM places) < ?7 " +
            "AND EXISTS (SELECT 1 FROM claims WHERE name = ?1 AND status = 'active' AND owner_key = ?2 AND repo_key = ?3) ON CONFLICT DO NOTHING",
        )
        .bind(name, id.owner_key, id.repo_key, at, method, id.label, EARLY_LIMIT),
    );
  }
  stmts.push(
    db
      .prepare(
        "INSERT INTO claim_events (name, at, source, method, result, detail) VALUES (?1, ?2, ?3, ?4, 'verified', ?5)",
      )
      .bind(name, at, source, method, `${id.owner_key} ${id.repo_key}`),
  );
  await db.batch(stmts);
  const c = await counts(db);
  const now_ = await db
    .prepare("SELECT 1 AS x FROM claims WHERE name = ?1 AND status = 'active' AND owner_key = ?2 AND repo_key = ?3")
    .bind(name, id.owner_key, id.repo_key)
    .first();
  if (!now_)
    return {
      name,
      claim_status: "not_verified",
      method,
      ...c,
      page: page(name),
      note: N("This server is already claimed by another owner.", "这个服务器已被另一位所有者认领。"),
    };
  const base = { name, claim_status: "verified" as const, method, ...c, page: page(name) };
  const mine = await db
    .prepare("SELECT early_no, owner_key, repo_key, lost_at FROM places WHERE name = ?1")
    .bind(name)
    .first<{ early_no: number; owner_key: string; repo_key: string; lost_at: string | null }>();
  if (mine && !mine.lost_at && mine.owner_key === id.owner_key && mine.repo_key === id.repo_key) {
    return {
      ...base,
      early_status: had ? "already" : "awarded",
      early_no: mine.early_no,
      note: N(
        `Claim verified. Early Claim place ${mine.early_no} of ${EARLY_LIMIT}.`,
        `认领已核验。早期认领第 ${mine.early_no} 号（共 ${EARLY_LIMIT} 个）。`,
      ),
    };
  }
  const verified = N("Claim verified. Your page shows it now.", "认领已核验，页面现在就会显示。");
  if (mine)
    return {
      ...base,
      early_status: "lost",
      early_no: null,
      note: N(
        verified.en + " This server's Early Claim place was lost earlier and places never reopen.",
        verified.zh + " 这个服务器的早期认领名额之前已失效，名额不会重新开放。",
      ),
    };
  if (eligible === null)
    return {
      ...base,
      early_status: "unknown",
      note: N(
        verified.en + " Early Claim eligibility could not be read right now; check again later for the place.",
        verified.zh + " 暂时无法确认早期认领资格，稍后再核验一次即可领取名额。",
      ),
    };
  if (!eligible)
    return {
      ...base,
      early_status: "not_eligible",
      note: N(
        verified.en + " Early Claim places are for servers listed in the Registry when Synthfide launched.",
        verified.zh + " 早期认领名额只面向 Synthfide 上线时已在 Registry 中的服务器。",
      ),
    };
  if (c.remaining <= 0)
    return {
      ...base,
      early_status: "full",
      note: N(verified.en + " All Early Claim places have been given.", verified.zh + " 早期认领名额已全部发完。"),
    };
  if (await db.prepare("SELECT 1 AS x FROM places WHERE owner_key = ?1").bind(id.owner_key).first())
    return {
      ...base,
      early_status: "owner_has_place",
      note: N(
        verified.en + " This owner already holds an Early Claim place (one per owner).",
        verified.zh + " 这个所有者已经有一个早期认领名额（每个所有者一个）。",
      ),
    };
  return {
    ...base,
    early_status: "repository_has_place",
    note: N(
      verified.en + " This repository already holds an Early Claim place (one per repository).",
      verified.zh + " 这个仓库已经有一个早期认领名额（每个仓库一个）。",
    ),
  };
}

// ------------------------------------------------------------------ entry points
export interface Plan {
  name: string;
  status: "ok" | "not_found" | "inactive" | "unknown";
  methods: Method[];
  recommended?: Method;
  claimed: boolean;
  early_no: number | null;
  awarded_total: number;
  remaining: number;
  page: string;
  steps: {
    method: Method;
    en: string;
    zh: string;
    file?: { path: string; content: string };
    dns?: { name: string; type: "TXT"; value: string };
    command?: string;
    login_url?: string;
    verify: Record<string, string>;
  }[];
}

/** What a maintainer or an agent can do to claim this server, ready to run. */
export async function start(d: Deps, name: string, origin: string): Promise<Plan> {
  const c = await counts(d.db);
  const cl = await d.db
    .prepare(
      "SELECT c.status, p.early_no, p.lost_at FROM claims c LEFT JOIN places p ON p.name = c.name WHERE c.name = ?1",
    )
    .bind(name)
    .first<{ status: string; early_no: number | null; lost_at: string | null }>();
  const base = {
    name,
    methods: [] as Method[],
    claimed: cl?.status === "active" && (await status(d.db, name)).claimed === true,
    early_no: cl && !cl.lost_at ? (cl.early_no ?? null) : null,
    ...c,
    page: page(name),
    steps: [] as Plan["steps"],
  };
  const e = await registryEntry(d, name);
  if (e === "unknown") return { ...base, status: "unknown" };
  if (!e) return { ...base, status: "not_found" };
  if (e.status !== "active") return { ...base, status: "inactive" };
  const steps: Plan["steps"] = [];
  const doc = JSON.stringify({ servers: [name] });
  const verify = (method: Method, extra: Record<string, string> = {}) => ({ method, name, ...extra });
  if (e.repo || e.ghns)
    steps.push({
      method: "github_login",
      en: "Sign in with GitHub as an admin of the listed repository (or as the namespace's user). Nothing is written to your account.",
      zh: "用登记仓库的管理员（或命名空间对应的用户）的 GitHub 账号登录。不会改动你账户里的任何东西。",
      login_url: `${origin}/claim/github/login?name=${encodeURIComponent(name)}`,
      verify: {},
    });
  if (e.repo)
    steps.push({
      method: "file",
      en: `Add .github/synthfide.json to the default branch of ${e.repo.owner}/${e.repo.repo} (keep any servers it already names), then verify.`,
      zh: `在 ${e.repo.owner}/${e.repo.repo} 的默认分支添加 .github/synthfide.json（文件里已有的服务器名要保留），然后核验。`,
      file: { path: ".github/synthfide.json", content: doc },
      command: `gh api -X PUT repos/${e.repo.owner}/${e.repo.repo}/contents/.github/synthfide.json -f message="Claim ${name} on Synthfide" -f content="$(printf '%s\\n' '${doc}' | base64 | tr -d '\\n')"`,
      verify: verify("file"),
    });
  if (e.ghns && (!e.repo || e.repo.owner.toLowerCase() === e.ghns.toLowerCase())) {
    const ch = await gistChallenge(d, name);
    steps.push({
      method: "gist",
      en: `Signed in to GitHub as ${e.ghns} (gh CLI)? Publish this one-time text as a public gist, then verify with its id. The gist's link is published as the claim's proof. Valid for one hour.`,
      zh: `本机 gh 已登录为 ${e.ghns}？把这段一次性文字发布为公开 gist，再用它的 id 核验。这个 gist 的链接会作为认领证明公开。一小时内有效。`,
      command: `printf '%s\\n' '${ch}' | gh gist create --public -f synthfide-claim.txt -`,
      verify: verify("gist", { gist: "<gist id or URL>" }),
    });
  }
  if (e.domain && !e.repo) {
    // a listed repository decides the identity: no domain proofs then
    steps.push({
      method: "dns",
      en: `Add a TXT record at _synthfide.${e.domain}, wait a minute, then verify.`,
      zh: `在 _synthfide.${e.domain} 添加一条 TXT 记录，等一分钟后核验。`,
      dns: { name: `_synthfide.${e.domain}`, type: "TXT", value: `synthfide=${name}` },
      verify: verify("dns"),
    });
    steps.push({
      method: "file",
      en: `Or serve https://${e.domain}/.well-known/synthfide.json (200, JSON, no redirect), then verify.`,
      zh: `或者让 https://${e.domain}/.well-known/synthfide.json 直接返回 200 和 JSON（不能跳转），然后核验。`,
      file: { path: `https://${e.domain}/.well-known/synthfide.json`, content: doc },
      verify: verify("file"),
    });
  }
  const methods = steps.map((s) => s.method);
  return { ...base, status: "ok", methods, recommended: methods[0], steps };
}

/** One live check and, when it passes, the claim and place. Callers rate-limit before calling. */
export async function verifyClaim(
  d: Deps,
  name: string,
  method: Method,
  source: string,
  extra: { gist?: unknown; token?: string } = {},
): Promise<Result> {
  const c = await counts(d.db),
    pg = page(name);
  const no = (claim_status: Result["claim_status"], note: Note): Result => ({
    name,
    claim_status,
    method,
    note,
    ...c,
    page: pg,
  });
  if (!NAME.test(name)) return no("not_verified", N("Not a Registry server name.", "不是有效的 Registry 服务器名。"));
  const now = d.now?.() ?? Date.now();
  if (!(await takeSlot(d.db, name, now)))
    return no(
      "busy",
      N(
        `This server was checked in the last ${COOLDOWN_S} seconds; try again shortly.`,
        `这个服务器在 ${COOLDOWN_S} 秒内刚核验过，请稍后再试。`,
      ),
    );
  const e = await registryEntry(d, name);
  if (e === "unknown") return no("busy", BUSY);
  if (!e)
    return no(
      "not_verified",
      N("This name is not in the official MCP Registry.", "官方 MCP Registry 里没有这个名字。"),
    );
  if (e.status !== "active")
    return no(
      "ineligible",
      N(
        `The Registry lists this server as ${e.status}; only active servers can be claimed.`,
        `Registry 中这个服务器的状态是 ${e.status}，只有 active 的服务器可以认领。`,
      ),
    );
  const check =
    method === "file"
      ? await checkFile(d, e)
      : method === "dns"
        ? await checkDns(d, e)
        : method === "gist"
          ? await checkGist(d, e, extra.gist)
          : extra.token
            ? await checkLogin(d, e, extra.token)
            : fail("missing", N("Sign in with GitHub first.", "请先用 GitHub 登录。"));
  if (!check.ok) {
    await d.db
      .prepare("INSERT INTO claim_events (name, at, source, method, result, detail) VALUES (?1, ?2, ?3, ?4, ?5, ?6)")
      .bind(name, iso(now), source, method, check.why, check.note.en.slice(0, 300))
      .run();
    return no(
      check.why === "unknown" ? "busy" : check.why === "ineligible" ? "ineligible" : "not_verified",
      check.note,
    );
  }
  const held = await d.db
    .prepare("SELECT owner_key, repo_key FROM claims WHERE name = ?1 AND status = 'active'")
    .bind(name)
    .first<{ owner_key: string; repo_key: string }>();
  if (held && (held.owner_key !== check.id.owner_key || held.repo_key !== check.id.repo_key))
    return no(
      "not_verified",
      N(
        "This server is already claimed by another owner. If it changed hands, the daily re-check ends that claim within a day; then claim it again.",
        "这个服务器已被另一位所有者认领。如果它已经换了主人，每日复查会在一天内结束原认领，之后再来认领即可。",
      ),
    );
  return settle(d, name, method, check.id, source, await d.eligible(name));
}

/** Live status for pages and tools. */
export async function status(db: DB, name: string): Promise<Record<string, unknown>> {
  const c = await counts(db);
  const r = await db
    .prepare(
      "SELECT c.status, c.method, c.evidence, c.first_verified, c.last_verified, p.early_no, p.lost_at FROM claims c LEFT JOIN places p ON p.name = c.name WHERE c.name = ?1",
    )
    .bind(name)
    .first<Record<string, any>>();
  const shown = r?.status === "active" && Date.now() - Date.parse(r.last_verified) <= STALE_H * 3600_000;
  return {
    name,
    claimed: shown,
    method: r?.method ?? null,
    evidence: shown ? r?.evidence : null,
    claimed_since: shown ? r?.first_verified : null,
    early_no: shown && !r!.lost_at ? (r!.early_no ?? null) : null,
    ...c,
    limit: EARLY_LIMIT,
    page: page(name),
  };
}

/** Ends one claim and loses its place in one transaction, only if the claim is still the version that was checked. */
export async function endClaim(d: Deps, name: string, why: string, version: number): Promise<boolean> {
  const at = iso(d.now?.() ?? Date.now()),
    w = why.slice(0, 60);
  const ended =
    "EXISTS (SELECT 1 FROM claims WHERE name = ?1 AND status = 'ended' AND version = ?3 + 1 AND ended_at = ?2)";
  await d.db.batch([
    d.db
      .prepare(
        "UPDATE claims SET status = 'ended', ended_at = ?2, ended_why = ?4, version = version + 1 WHERE name = ?1 AND status = 'active' AND version = ?3",
      )
      .bind(name, at, version, w),
    d.db
      .prepare(`UPDATE places SET lost_at = ?2 WHERE name = ?1 AND lost_at IS NULL AND ${ended}`)
      .bind(name, at, version),
    d.db
      .prepare(
        `INSERT INTO claim_events (name, at, source, method, result, detail) SELECT ?1, ?2, 'scan', NULL, 'ended', ?4 WHERE ${ended}`,
      )
      .bind(name, at, version, w),
  ]);
  return !!(await d.db
    .prepare("SELECT 1 AS x FROM claims WHERE name = ?1 AND status = 'ended' AND version = ?2 + 1")
    .bind(name, version)
    .first());
}

/** The daily re-check of one active claim, by the method it was made with. A withdrawn claim or another owner ends it
 * at once; a missing proof or Registry entry ends it after two misses at least 20 hours apart; an unreadable source
 * changes nothing. Every write is tied to the version read, so a claim verified meanwhile is never touched. */
export const LAPSE_MIN_H = 20;
export async function recheck(d: Deps, name: string): Promise<"ok" | "missing" | "ended" | "unknown" | "none"> {
  const c = await d.db
    .prepare(
      "SELECT method, owner_key, repo_key, owner_id, evidence, missing, first_missing, version FROM claims WHERE name = ?1 AND status = 'active'",
    )
    .bind(name)
    .first<{
      method: Method;
      owner_key: string;
      repo_key: string;
      owner_id: number | null;
      evidence: string;
      missing: number;
      first_missing: string | null;
      version: number;
    }>();
  if (!c) return "none";
  const t = d.now?.() ?? Date.now(),
    at = iso(t);
  const e = await registryEntry(d, name);
  if (e === "unknown") return "unknown";
  let r: { ok: true; id: Identity } | "gone" | "miss" | "unknown";
  if (!e || e.status !== "active") r = "miss";
  else if (c.method === "file" || c.method === "dns") {
    const k = c.method === "file" ? await checkFile(d, e) : await checkDns(d, e);
    r = k.ok
      ? { ok: true, id: { ...k.id, evidence: c.evidence } }
      : k.why === "unknown"
        ? "unknown"
        : k.why === "missing"
          ? "miss"
          : "gone";
  } else if (c.repo_key.startsWith("repo:")) {
    // signed in or gist as the listed repository's admin: still that repository and owner
    const ids = e.repo ? await repoIds(d, e.repo.owner, e.repo.repo) : "missing";
    r =
      ids === "unknown"
        ? "unknown"
        : ids === "missing"
          ? "miss"
          : ids.fork
            ? "gone"
            : { ok: true, id: githubIdentity(ids, c.evidence) };
  } else {
    // the namespace's own user, by id: a re-registered login is another user
    const u = e.ghns && !e.repo ? await gh(d, `/users/${encodeURIComponent(e.ghns)}`) : { status: 404, body: null };
    r =
      u.status === 404
        ? "miss"
        : u.status !== 200 || !posInt(u.body?.id)
          ? "unknown"
          : {
              ok: true,
              id: {
                kind: "github",
                owner_key: `github:${u.body.id}`,
                repo_key: `server:${name}`,
                repo_id: null,
                owner_id: u.body.id,
                evidence: c.evidence,
                label: String(u.body.login),
              },
            };
  }
  if (r === "unknown") return "unknown";
  if (typeof r === "object" && (r.id.owner_key !== c.owner_key || r.id.repo_key !== c.repo_key)) r = "gone"; // changed hands
  if (typeof r === "object") {
    // still holds: refresh, and give a place now if one is due and was not given yet
    await settle(d, name, c.method, r.id, "scan", await d.eligible(name));
    return "ok";
  }
  const first = c.first_missing ?? at;
  if (r === "gone" || (c.missing + 1 >= 2 && t - Date.parse(first) >= LAPSE_MIN_H * 3600_000))
    return (await endClaim(
      d,
      name,
      r === "gone" ? "withdrawn or changed hands" : !e || e.status !== "active" ? "registry" : "no longer verified",
      c.version,
    ))
      ? "ended"
      : "unknown";
  await d.db
    .prepare(
      "UPDATE claims SET missing = missing + 1, first_missing = ?2, version = version + 1 WHERE name = ?1 AND status = 'active' AND version = ?3",
    )
    .bind(name, first, c.version)
    .run();
  return "missing";
}
