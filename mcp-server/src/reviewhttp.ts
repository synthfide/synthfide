// HTTP side of reviews (review.ts): the review card on synthfide.com. Reading is open to anyone; writing needs the
// session cookie set by the GitHub sign-in and a request from synthfide.com itself.
// 评价的 HTTP 入口：任何人可读；写入需要 GitHub 登录设置的会话 cookie，且请求必须来自 synthfide.com。
import { clearLogin, deps as claimDeps, githubLogin, onSignIn, rand, type ClaimEnv } from "./claimhttp.js";
import type { DB, Deps } from "./claim.js";
import {
  account,
  COOKIE,
  isSubject,
  list,
  mine,
  NOTES,
  openSession,
  ORIGINS,
  own,
  pageOf,
  relabel,
  sessionCookie,
  setHidden,
  SID,
  sign,
  write,
} from "./review.js";

type Limiter = { limit: (o: { key: string }) => Promise<{ success: boolean }> };
export type ReviewEnv = ClaimEnv & { REVIEWS?: DB; REVIEW_LIMITER?: Limiter; REVIEWS_PAUSED?: string };

/** Credentialed answers name the page's origin (never "*") and only for synthfide.com. */
function headers(req: Request): Record<string, string> {
  const o = req.headers.get("origin") ?? "";
  return {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    vary: "origin",
    ...(ORIGINS.includes(o)
      ? {
          "access-control-allow-origin": o,
          "access-control-allow-credentials": "true",
          "access-control-allow-headers": "content-type",
          "access-control-allow-methods": "GET, POST, OPTIONS",
        }
      : {}),
  };
}
const out = (req: Request, data: unknown, status = 200, extra: Record<string, string> = {}) =>
  new Response(JSON.stringify(data), { status, headers: { ...headers(req), ...extra } });
const open = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "access-control-allow-origin": "*",
    },
  });
/** Back to the server's page (an address of ours, never one from the request) with a result code; the sid names this
 * tab's session cookie and is no credential by itself. */
const back = (subject: string, code: string, nonce: string | null, sid?: string, session?: string) => {
  const q = new URLSearchParams({ review: code, ...(sid ? { rs: sid } : {}) });
  const h = new Headers({
    location: `${pageOf(subject)}?${q}#reviews`,
    "cache-control": "no-store",
    "referrer-policy": "no-referrer",
  });
  if (nonce) h.append("set-cookie", clearLogin(nonce));
  if (sid && session) h.append("set-cookie", sessionCookie(sid, session));
  return new Response(null, { status: 303, headers: h });
};

// The OAuth callback lives in claimhttp.ts (one registered callback address); a review sign-in ends here. A maintainer
// gets a session too: they can see and delete their own review, only posting is refused.
onSignIn("review", async (d: Deps, st, nonce, token, fail, env) => {
  const reviewsDb = (env as ReviewEnv).REVIEWS;
  const subject = isSubject(st.s) ? st.s : "",
    sid = typeof st.i === "string" && SID.test(st.i) ? st.i : "";
  if (!subject || !sid) return back(subject, "expired", nonce);
  if (!token) return back(subject, fail === "cancelled" || fail === "busy" ? fail : "expired", nonce);
  const s = await account(d, subject, sid, token).catch(() => null);
  if (!s) return back(subject, "busy", nonce);
  if (reviewsDb) await relabel(reviewsDb, s.u, s.l).catch(() => undefined); // identity is the id; the name shown follows renames
  return back(subject, "signed", nonce, sid, await sign(d.secret, "review-session", s));
});

export async function reviewRoutes(req: Request, env: ReviewEnv, path: string, url: URL): Promise<Response | null> {
  if (path !== "/reviews" && path !== "/review" && !path.startsWith("/review/")) return null;
  if (req.method === "OPTIONS")
    return new Response(null, {
      status: 204,
      headers:
        path === "/reviews"
          ? { "access-control-allow-origin": "*", "access-control-allow-methods": "GET, OPTIONS" }
          : headers(req),
    });
  const d = claimDeps(env),
    paused = env.REVIEWS_PAUSED === "1"; // the off switch (worker/REVIEWS.md): every review address answers 503
  const subject = url.searchParams.get("subject") ?? "";
  const rdb = env.REVIEWS; // reviews' own database (worker/reviews.sql); sign-in uses the claim database
  if (path === "/review/internal") return internal(env, rdb, req);
  if (path === "/reviews") {
    if (!isSubject(subject)) return open({ error: "subject must be server:<Registry name>" }, 400);
    if (!rdb || paused) return open({ error: "reviews are not available right now", note: NOTES.busy }, 503);
    return open({ subject, ...(await list(rdb, subject)) });
  }
  if (path === "/review/login") {
    if (!isSubject(subject) || !subject.startsWith("server:"))
      return open({ error: "subject must be server:<Registry name>" }, 400);
    if (!d?.github || !rdb) return back(subject, "unavailable", null);
    return githubLogin(d, url.origin, { p: "review", s: subject, i: rand(18) });
  }
  if (!d || !rdb || paused) return out(req, { error: "busy", note: NOTES.busy }, 503);
  if (path === "/review/me") {
    const s = await openSession(d.secret, req, url.searchParams.get("rs"));
    if (!isSubject(subject)) return out(req, { error: "subject must be server:<Registry name>" }, 400);
    if (!s || s.s !== subject) return out(req, { signed_in: false });
    const young = Date.now() / 1000 - s.a < 30 * 86400;
    return out(req, {
      signed_in: true,
      login: s.l,
      gh_id: s.u,
      can_post: s.m === 0 && !young,
      why:
        s.m === 1 ? NOTES.maintainer : s.m === 2 ? NOTES.unsure : s.m === 3 ? NOTES.repo : young ? NOTES.young : null,
      review: own(await mine(rdb, subject, s.u)),
    });
  }
  if (req.method !== "POST") return out(req, { error: "send POST with a JSON body" }, 405);
  if (!ORIGINS.includes(req.headers.get("origin") ?? ""))
    return out(req, { error: "reviews are posted from the server's page on synthfide.com" }, 403);
  let b: any;
  try {
    const t = await req.text();
    if (t.length > 4000) throw 0;
    b = JSON.parse(t);
  } catch {
    return out(req, { error: "send a JSON object" }, 400);
  }
  if (path === "/review/signout") {
    const sid = typeof b?.rs === "string" && SID.test(b.rs) ? b.rs : null;
    return out(
      req,
      { signed_in: false },
      200,
      sid ? { "set-cookie": `${COOKIE}_${sid}=; Path=/review; Max-Age=0; HttpOnly; Secure; SameSite=Lax` } : {},
    );
  }
  if (path !== "/review") return out(req, { error: "not found" }, 404);
  // approximate (Cloudflare counts per location); the strict limits are the daily counts in D1. A limiter fault refuses.
  const ok = env.REVIEW_LIMITER
    ? await env.REVIEW_LIMITER.limit({ key: req.headers.get("cf-connecting-ip") ?? "unknown" }).then(
        (r) => r.success,
        () => null,
      )
    : null;
  if (ok === null) return out(req, { error: "busy", note: NOTES.busy }, 503);
  if (!ok) return out(req, { error: "many", note: NOTES.many }, 429);
  const s = await openSession(d.secret, req, b?.rs);
  if (!s || b.subject !== s.s) return out(req, { error: "signin", note: NOTES.signin }, 401); // a session is for one server
  const r = await write(rdb, s, b).catch(() => null);
  if (!r) return out(req, { error: "busy", note: NOTES.busy }, 503);
  if (!r.ok)
    return out(
      req,
      { error: r.code, note: r.note, ...(r.review !== undefined ? { review: own(r.review) } : {}) },
      r.status,
    );
  return out(req, { saved: true, changed: r.changed, review: own(r.review) }, 200);
}

/** Hide and show: authorised by the same derived key as the claim scan (/claim/internal), compared in constant time. */
async function internal(env: ReviewEnv, db: DB | undefined, req: Request): Promise<Response> {
  const key = env.CLAIM_INTERNAL_KEY,
    got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  if (!key || got.length !== key.length || req.method !== "POST" || !db) return open({ error: "not found" }, 404);
  let diff = 0;
  for (let i = 0; i < key.length; i++) diff |= key.charCodeAt(i) ^ got.charCodeAt(i);
  if (diff) return open({ error: "not found" }, 404);
  let b: any;
  try {
    b = JSON.parse(await req.text());
  } catch {
    return open({ error: "body must be JSON" }, 400);
  }
  if (b?.action === "hide" || b?.action === "show") {
    if (!isSubject(b.subject) || !Number.isInteger(b.gh_id)) return open({ error: "subject, gh_id" }, 400);
    return open({ changed: await setHidden(db, b.subject, b.gh_id, b.action === "hide") });
  }
  return open({ error: "action must be hide or show" }, 400);
}
