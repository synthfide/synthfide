// HTTP side of instant claims (claim.ts): the claim box on synthfide.com, the claim_server tool and the daily scan.
// 即时认领的 HTTP 入口：网站上的认领框、claim_server 工具和每日扫描。
import {
  counts,
  EARLY_LIMIT,
  STALE_H,
  METHODS,
  recheck,
  NAME,
  page,
  sign,
  start,
  status,
  unsign,
  verifyClaim,
  type DB,
  type Deps,
  type Method,
  type Result,
} from "./claim.js";
import { shard } from "./lookup.js";

type Limiter = { limit: (o: { key: string }) => Promise<{ success: boolean }> };
export type ClaimEnv = {
  CLAIMS?: DB;
  OUTCOMES?: unknown;
  CLAIM_LIMITER?: Limiter;
  CLAIM_SECRET?: string;
  CLAIM_INTERNAL_KEY?: string;
  GITHUB_CLIENT_ID?: string;
  GITHUB_CLIENT_SECRET?: string;
  ASSETS?: { fetch: (req: Request) => Promise<Response> };
};
const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "content-type",
  "access-control-allow-methods": "GET, POST, OPTIONS",
};
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...CORS },
  });
const UNAVAILABLE = { error: "claims are not available right now; try again later", zh: "认领暂时不可用，请稍后再试" };

// ------------------------------------------------------------------ static data deployed with the Worker
async function asset(env: ClaimEnv, path: string): Promise<Response | null> {
  if (!env.ASSETS) return null;
  try {
    const r = await env.ASSETS.fetch(new Request("https://assets.local/data/" + path));
    return r.ok ? r : null;
  } catch {
    return null;
  }
}
/** In the launch snapshot? (data/early/<shard>.json: the eligible names of that shard). null: the list is unavailable. */
export async function eligible(env: ClaimEnv, name: string): Promise<boolean | null> {
  const r = await asset(env, `early/${shard(name)}.json`);
  if (!r) return null;
  try {
    const a = await r.json();
    return Array.isArray(a) ? a.includes(name) : null;
  } catch {
    return null;
  }
}
let psl: { rules: Set<string>; wild: Set<string>; exc: Set<string> } | null = null;
/** Registrable domain by the Public Suffix List (ICANN and PRIVATE sections), as claims.registrable(). */
export async function registrable(env: ClaimEnv, host: string): Promise<string | null> {
  if (!psl) {
    const r = await asset(env, "psl.json");
    if (!r) return null;
    try {
      const b = (await r.json()) as { rules: string[]; wild: string[]; exc: string[] };
      psl = { rules: new Set(b.rules), wild: new Set(b.wild), exc: new Set(b.exc) };
    } catch {
      return null;
    }
  }
  return registrableWith(psl, host);
}
/** Whether text of the form a.b.c/x can only be a Registry name (com.example/x), never a web address (app.example.dev/x):
 * its namespace starts with a public suffix and does not end in one. False when the list is unavailable. */
export async function onlyRegistryName(env: ClaimEnv, name: string): Promise<boolean> {
  const labels = name.split("/")[0].toLowerCase().split(".");
  await registrable(env, "example.com"); // loads the list
  const top = (l: string) => !!psl && (psl.rules.has(l) || psl.wild.has(l));
  return top(labels[0]) && !top(labels[labels.length - 1]);
}
export function registrableWith(p: { rules: Set<string>; wild: Set<string>; exc: Set<string> }, host: string): string {
  const labels = host
    .toLowerCase()
    .replace(/^\.+|\.+$/g, "")
    .split(".");
  let suffix = 1;
  for (let k = 0; k < labels.length; k++) {
    const cand = labels.slice(k).join(".");
    if (p.exc.has(cand)) {
      suffix = labels.length - k - 1;
      break;
    }
    if (p.rules.has(cand) || (k + 1 < labels.length && p.wild.has(labels.slice(k + 1).join(".")))) {
      suffix = labels.length - k;
      break;
    }
  }
  return labels.length > suffix ? labels.slice(-(suffix + 1)).join(".") : host;
}

export function deps(env: ClaimEnv): Deps | null {
  const db = env.CLAIMS ?? (env.OUTCOMES as DB | undefined); // the same D1 database as usage reports (schema.sql)
  if (!db || !env.CLAIM_SECRET) return null;
  return {
    db,
    fetch: (u, i) => fetch(u, i),
    secret: env.CLAIM_SECRET,
    eligible: (n) => eligible(env, n),
    registrable: (h) => registrable(env, h),
    github:
      env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET
        ? { id: env.GITHUB_CLIENT_ID, secret: env.GITHUB_CLIENT_SECRET }
        : undefined,
  };
}

async function limited(env: ClaimEnv, req: Request): Promise<boolean> {
  if (!env.CLAIM_LIMITER) return false;
  return !(await env.CLAIM_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then(
    (r) => r.success,
    () => true,
  ));
}

// ------------------------------------------------------------------ GitHub sign-in (OAuth App, no scope, PKCE, one-time state bound to the browser)
// Each sign-in has its own short-lived cookie, named by its nonce, so sign-ins in two tabs (a claim and a review, or two
// of either) never overwrite each other; the callback reads and clears only its own.
const LOGIN = "sf_login_";
const b64u = (b: Uint8Array) =>
  btoa(String.fromCharCode(...b))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
export const rand = (n = 32) => {
  const b = new Uint8Array(n);
  crypto.getRandomValues(b);
  return b64u(b);
};
export const cookieOf = (req: Request, name: string) =>
  (req.headers.get("cookie") ?? "")
    .split(/;\s*/)
    .map((c) => c.split("="))
    .find(([k]) => k === name)?.[1] ?? "";
export const clearLogin = (nonce: string) =>
  `${LOGIN}${nonce}=; Path=/claim/github; Max-Age=0; HttpOnly; Secure; SameSite=Lax`;
const back = (name: string, r: string, nonce?: string) =>
  new Response(null, {
    status: 303,
    headers: {
      location: `${page(name)}?claim=${encodeURIComponent(r)}#claim`,
      "cache-control": "no-store",
      ...(nonce ? { "set-cookie": clearLogin(nonce) } : {}),
      "referrer-policy": "no-referrer",
    },
  });

/** Starts a GitHub sign-in. `state` carries what the callback needs: {n: name} for a claim, {p: "review", s: subject, i: sid} for a review. */
export async function githubLogin(d: Deps, origin: string, state: Record<string, unknown>): Promise<Response> {
  const nonce = rand(18),
    verifier = rand(32);
  const challenge = b64u(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const st = await sign(d.secret, "login", { ...state, nonce, exp: now() + 600 });
  const q = new URLSearchParams({
    client_id: d.github!.id,
    redirect_uri: `${origin}/claim/github/callback`,
    state: st,
    code_challenge: challenge,
    code_challenge_method: "S256",
    allow_signup: "false",
    scope: "",
  });
  return new Response(null, {
    status: 302,
    headers: {
      location: `https://github.com/login/oauth/authorize?${q}`,
      "cache-control": "no-store",
      "set-cookie": `${LOGIN}${nonce}=${verifier}; Path=/claim/github; Max-Age=600; HttpOnly; Secure; SameSite=Lax`,
    },
  });
}

async function login(env: ClaimEnv, d: Deps, url: URL): Promise<Response> {
  const name = url.searchParams.get("name") ?? "";
  if (!NAME.test(name)) return json({ error: "name must be a Registry server name" }, 400);
  if (!d.github) return back(name, await sign(d.secret, "result", { n: name, s: "unavailable", exp: now() + 900 }));
  return githubLogin(d, url.origin, { n: name });
}
const now = () => Math.floor(Date.now() / 1000);

/** Gives the token back to GitHub: up to 3 tries of at most 5 seconds each, inside the 30 seconds a Worker keeps running
 * after its answer. Accepted only on 204 (or 404: GitHub no longer knows the token). Logged without the token. */
export async function revoke(d: Deps, token: string): Promise<boolean> {
  console.log("github token revoke: start");
  for (let i = 0; i < 3; i++) {
    const r = await d
      .fetch(`https://api.github.com/applications/${d.github!.id}/token`, {
        method: "DELETE",
        signal: AbortSignal.timeout(5_000),
        headers: {
          authorization: "Basic " + btoa(`${d.github!.id}:${d.github!.secret}`),
          accept: "application/vnd.github+json",
          "content-type": "application/json",
          "user-agent": "synthfide-claim",
        },
        body: JSON.stringify({ access_token: token }),
      })
      .then(
        (x) => x.status,
        () => 0,
      );
    if (r === 204 || r === 404) {
      console.log("github token revoke: done");
      return true;
    }
  }
  console.error("github token revoke: failed");
  return false;
}

/** A sign-in whose state cannot be read: a fixed page of ours, in both languages; nothing is exchanged and no session is set. */
const lost = () =>
  new Response(
    `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Synthfide</title>
<body style="font:16px/1.6 system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem"><p>This sign-in link has expired. Please go back to the server's page and try again.</p>
<p lang="zh-CN">这个登录链接已过期，请回到服务器页面再试一次。</p><p><a href="https://synthfide.com/mcp/">Synthfide ›</a></p></body></html>`,
    {
      status: 400,
      headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
        "referrer-policy": "no-referrer",
      },
    },
  );

/** The OAuth exchange, shared by claims and reviews: the state, this browser's cookie, the one-time nonce, then the token. */
type Exchange =
  | { st: Record<string, unknown>; nonce: string; token: string }
  | { st: Record<string, unknown>; nonce: string; fail: "expired" | "cancelled" | "busy" };
async function exchange(d: Deps, req: Request, url: URL): Promise<Exchange | null> {
  const st = await unsign(d.secret, "login", url.searchParams.get("state"), Date.now());
  if (!st || typeof st.nonce !== "string" || !/^[A-Za-z0-9_-]{8,64}$/.test(st.nonce)) return null;
  const nonce = st.nonce,
    verifier = cookieOf(req, LOGIN + nonce);
  if (!verifier) return { st, nonce, fail: "expired" }; // started in another browser, or replayed
  const used = await d.db
    .prepare("INSERT INTO claim_nonce (nonce, exp) VALUES (?1, ?2) ON CONFLICT(nonce) DO NOTHING")
    .bind(nonce, Number(st.exp))
    .run();
  if (!used.meta.changes) return { st, nonce, fail: "expired" };
  const code = url.searchParams.get("code");
  if (!code || !d.github) return { st, nonce, fail: "cancelled" };
  let token = "";
  try {
    const t = await d.fetch("https://github.com/login/oauth/access_token", {
      method: "POST",
      signal: AbortSignal.timeout(10_000),
      headers: { accept: "application/json", "content-type": "application/json", "user-agent": "synthfide-claim" },
      body: JSON.stringify({
        client_id: d.github.id,
        client_secret: d.github.secret,
        code,
        redirect_uri: `${url.origin}/claim/github/callback`,
        code_verifier: verifier,
      }),
    });
    const b = (await t.json()) as { access_token?: unknown };
    token = typeof b.access_token === "string" ? b.access_token : "";
  } catch {
    token = "";
  }
  return token ? { st, nonce, token } : { st, nonce, fail: "busy" };
}

/** A sign-in that is not a claim, once the exchange is done: each page registers its own (reviewhttp.ts: "review",
 * stats.ts: "stats"); token is null when the exchange failed. The token is given back after it, whatever happened. */
export type SignInDone = (
  d: Deps,
  st: Record<string, unknown>,
  nonce: string,
  token: string | null,
  fail: string | null,
  env: ClaimEnv,
) => Promise<Response>;
const signIns = new Map<string, SignInDone>();
export const onSignIn = (p: string, f: SignInDone) => {
  signIns.set(p, f);
};

async function callback(
  env: ClaimEnv,
  d: Deps,
  req: Request,
  url: URL,
  wait: (p: Promise<unknown>) => void,
): Promise<Response> {
  const x = await exchange(d, req, url);
  if (!x) return lost();
  if (x.st.p !== undefined) {
    const done = typeof x.st.p === "string" ? signIns.get(x.st.p) : undefined;
    if (!done) return lost();
    if ("fail" in x) return done(d, x.st, x.nonce, null, x.fail, env);
    try {
      return await done(d, x.st, x.nonce, x.token, null, env);
    } finally {
      wait(revoke(d, x.token));
    } // used once, given back, never stored
  }
  const name = typeof x.st.n === "string" && NAME.test(x.st.n) ? x.st.n : null;
  if (!name) return lost();
  const res = async (r: Partial<Result> & { s: string }) =>
    back(name, await sign(d.secret, "result", { n: name, exp: now() + 900, ...r }), x.nonce);
  if ("fail" in x) return res({ s: x.fail });
  let r: Result;
  try {
    r = await verifyClaim(d, name, "github_login", "web", { token: x.token });
  } finally {
    wait(revoke(d, x.token));
  } // the token is used once and given back, whatever happened: nothing is stored
  return res({ s: r.claim_status, early_status: r.early_status, early_no: r.early_no ?? null, note: r.note } as any);
}

// ------------------------------------------------------------------ the routes
export async function claimRoutes(
  req: Request,
  env: ClaimEnv,
  path: string,
  url: URL,
  wait: (p: Promise<unknown>) => void,
): Promise<Response | null> {
  if (path !== "/early" && !path.startsWith("/claim")) return null;
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  const d = deps(env);
  if (!d) return json(UNAVAILABLE, 503);
  if (path === "/early") {
    // the live count and list, for the Early Claim page (shown claims only: active and re-verified within STALE_H)
    const since = new Date(Date.now() - STALE_H * 3600_000).toISOString().replace(/\.\d{3}Z$/, "Z");
    const rows = await d.db
      .prepare(
        "SELECT p.early_no AS no, p.name, p.label AS owner FROM places p JOIN claims c ON c.name = p.name AND c.owner_key = p.owner_key " +
          "WHERE p.lost_at IS NULL AND c.status = 'active' AND c.last_verified >= ?1 ORDER BY p.early_no",
      )
      .bind(since)
      .all<{ no: number; name: string; owner: string }>();
    return json({
      limit: EARLY_LIMIT,
      ...(await counts(d.db)),
      servers: rows.results,
      page: "https://synthfide.com/mcp/early/",
    });
  }
  if (path === "/claim/status") {
    const name = url.searchParams.get("name") ?? "";
    if (!NAME.test(name)) return json({ error: "name must be a Registry server name" }, 400);
    // early_eligible lets the page invite a claim with the places left only where a place can still be won
    // a place once lost is gone for good (claim.ts), so such a server is not invited with the places left
    const lost = await d.db.prepare("SELECT 1 FROM places WHERE name = ?1 AND lost_at IS NOT NULL").bind(name).first();
    return json({
      ...(await status(d.db, name)),
      early_eligible: lost ? false : await eligible(env, name).catch(() => null),
    });
  }
  if (path === "/claim/result") {
    // the outcome of a GitHub sign-in, shown on the server's page (signed: never text from the address bar)
    const r = await unsign(d.secret, "result", url.searchParams.get("r"), Date.now());
    return r ? json(r) : json({ error: "expired" }, 404);
  }
  if (path === "/claim/start") {
    const name = url.searchParams.get("name") ?? "";
    if (!NAME.test(name)) return json({ error: "name must be a Registry server name" }, 400);
    if (await limited(env, req)) return json({ error: "too many requests; try again in a minute" }, 429);
    return json(await start(d, name, url.origin));
  }
  if (path === "/claim/verify") {
    if (req.method !== "POST")
      return json({ error: 'use POST with JSON {"name", "method": "file|dns|gist", "gist"}' }, 405);
    let b: any;
    try {
      b = JSON.parse((await req.text()).slice(0, 4000));
    } catch {
      return json({ error: "body must be JSON" }, 400);
    }
    const name = typeof b?.name === "string" ? b.name.trim() : "",
      method = b?.method as Method;
    if (!NAME.test(name)) return json({ error: "name must be a Registry server name" }, 400);
    if (!METHODS.includes(method) || method === "github_login")
      return json({ error: "method must be file, dns or gist (GitHub sign-in starts at /claim/github/login)" }, 400);
    if (await limited(env, req)) return json({ error: "too many requests; try again in a minute" }, 429);
    return json(await verifyClaim(d, name, method, b?.source === "mcp" ? "mcp" : "web", { gist: b?.gist }));
  }
  if (path === "/claim/github/login") return login(env, d, url);
  if (path === "/claim/github/callback") return callback(env, d, req, url, wait);
  if (path === "/claim/internal") return internal(env, d, req);
  return json({ error: "not found" }, 404);
}

/** The daily scan: export the ledger, verify claim files it found, end claims. Authorised by a key derived from the
 * deploy token (the same derivation in both workflows), compared in constant time. */
async function internal(env: ClaimEnv, d: Deps, req: Request): Promise<Response> {
  const key = env.CLAIM_INTERNAL_KEY,
    got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  if (!key || got.length !== key.length || req.method !== "POST") return json({ error: "not found" }, 404);
  let diff = 0;
  for (let i = 0; i < key.length; i++) diff |= key.charCodeAt(i) ^ got.charCodeAt(i);
  if (diff) return json({ error: "not found" }, 404);
  let b: any;
  try {
    b = JSON.parse(await req.text());
  } catch {
    return json({ error: "body must be JSON" }, 400);
  }
  if (b?.action === "export") {
    const claims = await d.db.prepare("SELECT * FROM claims").bind().all();
    const places = await d.db.prepare("SELECT * FROM places ORDER BY early_no").bind().all();
    return json({ claims: claims.results, places: places.results });
  }
  const name = typeof b?.name === "string" ? b.name : "";
  if (!NAME.test(name)) return json({ error: "name" }, 400);
  if (b.action === "verify") return json(await verifyClaim(d, name, "file", "scan"));
  if (b.action === "recheck") return json({ result: await recheck(d, name) });
  return json({ error: "action must be export, verify or recheck" }, 400);
}
