// Reviews by people: one per GitHub account and subject, versioned writes, daily limits, maintainers, the event log
// that survives a D1 restore, and the HTTP side (sessions per sign-in, synthfide.com only). Each case pins a rule.
// 人的评价：一账号一主体一条、版本写入、每日额度、维护者、D1 恢复后的事件重放，以及 HTTP 入口。
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { describe, expect, it } from "vitest";
import type { DB, Stmt } from "../src/claim.js";
import {
  ACCOUNT_DAY,
  cleanText,
  list,
  maintains,
  mine,
  purge,
  relabel,
  setHidden,
  SITE_DAY,
  TEXT_MAX,
  write,
  type Session,
} from "../src/review.js";
import { reviewRoutes } from "../src/reviewhttp.js";
import { claimRoutes } from "../src/claimhttp.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
const REVIEWS = readFileSync(new URL("../worker/reviews.sql", import.meta.url), "utf8");
function db(): DB & { raw: DatabaseSync } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  raw.exec(REVIEWS); // in tests one database plays both; deployed, reviews have their own
  const stmt = (sql: string, args: unknown[] = []): Stmt => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T>() => (raw.prepare(sql).get(...(args as any[])) as T) ?? null,
    all: async <T>() => ({ results: raw.prepare(sql).all(...(args as any[])) as T[] }),
    run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...(args as any[])).changes) } }),
  });
  return { raw, prepare: (sql) => stmt(sql), batch: async () => [] };
}
const S = "server:io.github.alice/tool";
const OLD = Date.parse("2020-01-01T00:00:00Z") / 1000;
const ses = (u = 7, over: Partial<Session> = {}): Session => ({
  u,
  l: "user" + u,
  s: S,
  m: 0,
  a: OLD,
  i: "x".repeat(20),
  exp: 9e9,
  ...over,
});
const T0 = Date.parse("2026-12-18T10:00:00Z");

describe("text", () => {
  it("keeps plain words, drops controls and format characters, refuses links and long text", () => {
    expect(cleanText("  works  great\u202e\u0007 with Node.js and v1.2 ")).toEqual({
      ok: true,
      text: "works great with Node.js and v1.2",
    });
    expect(cleanText("")).toEqual({ ok: true, text: null });
    expect(cleanText(null)).toEqual({ ok: true, text: null });
    for (const bad of [
      "see https://x.y",
      "go to www.example",
      "buy at cheap-stuff.com now",
      "ｅｘａｍｐｌｅ．ｃｏｍ",
      "hxxp://a",
      "1.2.3.4 is up",
      "try evil.io",
    ]) {
      expect(cleanText(bad).ok, bad).toBe(false);
    }
    expect(cleanText("a".repeat(TEXT_MAX)).ok).toBe(true);
    expect(cleanText("好".repeat(TEXT_MAX + 1)).ok).toBe(false);
  });
});

describe("writes", () => {
  it("one review per account and subject; edits need the version seen; nothing written when nothing changed", async () => {
    const d = db();
    const a = await write(d, ses(), { rating: "good", text: "fine", version: 0, rid: "r1r1r1r1" }, T0);
    expect(a).toMatchObject({ ok: true, changed: true, review: { version: 1, rating: "good", rid: "r1r1r1r1" } });
    expect(await write(d, ses(), { rating: "low", version: 0 }, T0)).toMatchObject({
      ok: false,
      status: 409,
      code: "conflict",
    }); // a second create
    expect(await write(d, ses(), { rating: "low", version: 1 }, T0)).toMatchObject({
      ok: true,
      review: { version: 2, rating: "low", text: null },
    });
    const same = await write(d, ses(), { rating: "low", text: "  ", version: 2 }, T0);
    expect(same).toMatchObject({ ok: true, changed: false });
    expect((d.raw.prepare("SELECT n FROM review_budget WHERE key = 'gh:7'").get() as any).n).toBe(2); // the no-op was not counted
    expect((d.raw.prepare("SELECT count(*) AS n FROM reviews").get() as any).n).toBe(1);
  });
  it("a late edit from another tab never brings back a deleted review", async () => {
    const d = db();
    await write(d, ses(), { rating: "good", version: 0 }, T0);
    expect(await write(d, ses(), { delete: true, version: 1 }, T0)).toMatchObject({
      ok: true,
      review: { deleted: 1, login: "", rating: null, text: null, version: 2 },
    }); // no username kept
    expect(await write(d, ses(), { rating: "good", text: "late", version: 1 }, T0)).toMatchObject({
      ok: false,
      status: 409,
    });
    expect(await write(d, ses(), { rating: "good", version: 0 }, T0)).toMatchObject({ ok: false, status: 409 }); // the deleted row keeps its version
    expect((await list(d, S)).total).toBe(0);
    expect(await write(d, ses(), { rating: "ok", version: 2 }, T0)).toMatchObject({
      ok: true,
      review: { deleted: 0, version: 3 },
    }); // posted again on purpose
  });
  it("maintainers can delete their old review but not post; young accounts and unchecked sessions cannot post", async () => {
    const d = db();
    await write(d, ses(), { rating: "good", version: 0 }, T0);
    expect(await write(d, ses(7, { m: 1 }), { rating: "low", version: 1 }, T0)).toMatchObject({
      ok: false,
      status: 403,
      code: "maintainer",
    });
    expect(await write(d, ses(7, { m: 1 }), { delete: true, version: 1 }, T0)).toMatchObject({ ok: true });
    expect(await write(d, ses(8, { a: T0 / 1000 - 86400 }), { rating: "good", version: 0 }, T0)).toMatchObject({
      ok: false,
      code: "young",
    });
    expect(await write(d, ses(9, { m: 2 }), { rating: "good", version: 0 }, T0)).toMatchObject({
      ok: false,
      status: 503,
      code: "unsure",
    });
    expect(await write(d, ses(10), { rating: "great", version: 0 }, T0)).toMatchObject({ ok: false, code: "rating" });
    expect(await write(d, ses(10), { rating: "good", text: "see example.com", version: 0 }, T0)).toMatchObject({
      ok: false,
      code: "link",
    });
  });
  it("daily limits: per account and for the whole site, edits included; deletes never held back", async () => {
    const d = db();
    let v = 0;
    for (let i = 0; i < ACCOUNT_DAY; i++)
      v = ((await write(d, ses(), { rating: i % 2 ? "good" : "low", version: v }, T0)) as any).review.version;
    expect(await write(d, ses(), { rating: "ok", version: v }, T0)).toMatchObject({
      ok: false,
      status: 429,
      code: "limit",
    });
    expect(await write(d, ses(), { delete: true, version: v }, T0)).toMatchObject({ ok: true });
    expect(await write(d, ses(), { rating: "ok", version: v + 1 }, T0 + 86400_000)).toMatchObject({ ok: true }); // a new day
    d.raw.prepare("INSERT INTO review_budget (day, key, n) VALUES ('2026-12-20', 'site', ?1)").run(SITE_DAY);
    expect(await write(d, ses(11), { rating: "ok", version: 0 }, T0 + 2 * 86400_000)).toMatchObject({
      ok: false,
      code: "full",
    });
  });
  it("a hidden review stays hidden through a delete and a new post; the list shows neither hidden nor deleted", async () => {
    const d = db();
    await write(d, ses(), { rating: "low", text: "rude words", version: 0 }, T0);
    await write(d, ses(8), { rating: "good", version: 0 }, T0 + 1000);
    expect(await setHidden(d, S, 7, true)).toBe(true);
    await write(d, ses(), { delete: true, version: 1 }, T0);
    const again = await write(d, ses(), { rating: "low", text: "rude again", version: 2 }, T0);
    expect(again).toMatchObject({ ok: true, review: { hidden: 1 } });
    const l = await list(d, S);
    expect(l).toMatchObject({ total: 1, counts: { good: 1, ok: 0, low: 0 } });
    expect(l.items.map((x) => x.gh_id)).toEqual([8]);
    expect(Object.keys(l.items[0]).sort()).toEqual(["gh_id", "login", "rating", "text", "updated"]); // nothing else is public
  });
  it("renames follow the account id", async () => {
    const d = db();
    await write(d, ses(), { rating: "good", version: 0 }, T0);
    await relabel(d, 7, "newname");
    expect((await list(d, S)).items[0].login).toBe("newname");
  });
});

describe("keeping and restoring", () => {
  it("purge: deleted rows after 30 days (hidden ones after 180); shown reviews never", async () => {
    const d = db();
    await write(d, ses(1), { rating: "good", version: 0 }, T0);
    await write(d, ses(2), { rating: "good", version: 0 }, T0);
    await write(d, ses(2), { delete: true, version: 1 }, T0);
    await write(d, ses(3), { rating: "good", version: 0 }, T0);
    await setHidden(d, S, 3, true);
    await write(d, ses(3), { delete: true, version: 1 }, T0);
    expect(await purge(d, T0 + 29 * 86400_000)).toBe(0);
    expect(await purge(d, T0 + 31 * 86400_000)).toBe(1);
    expect(await purge(d, T0 + 181 * 86400_000)).toBe(1);
    expect(await mine(d, S, 1)).not.toBeNull();
  });

  it("purge: a day's post counts, which name the account, go at the first run of the next UTC day", async () => {
    const d = db();
    await write(d, ses(7), { rating: "good", version: 0 }, T0);
    const n = () => (d.raw.prepare("SELECT COUNT(*) AS n FROM review_budget").get() as any).n;
    expect(n()).toBeGreaterThan(0);
    await purge(d, T0);
    expect(n()).toBeGreaterThan(0); // today's limit still needs them
    const today = new Date(T0).toISOString().slice(0, 10),
      next = Date.parse(today + "T00:00:00Z") + 86400_000;
    await purge(d, next - 1); // the same UTC day, its last millisecond
    expect(n()).toBeGreaterThan(0);
    await purge(d, next); // the first run of the next UTC day
    expect(n()).toBe(0);
  });
});

describe("maintainers", () => {
  const route = (m: Record<string, [number, unknown]>) => async (u: string) => {
    const k = Object.keys(m).find((p) => u.includes(p));
    return k ? new Response(JSON.stringify(m[k][1]), { status: m[k][0] }) : new Response("", { status: 404 });
  };
  const reg = {
    server: { name: "com.acme/srv", repository: { url: "https://github.com/acme/srv", source: "github" } },
    _meta: { "io.modelcontextprotocol.registry/official": { status: "active" } },
  };
  const dep = (m: Record<string, [number, unknown]>) =>
    ({
      db: db(),
      fetch: route(m),
      secret: "s".repeat(32),
      eligible: async () => true,
      registrable: async () => null,
    }) as any;
  it("an organisation's member who can push is a maintainer; GitHub errors are unknown, never a pass", async () => {
    expect(
      await maintains(
        dep({ "registry.": [200, reg], "/repos/acme/srv": [200, { permissions: { push: true } }] }),
        "server:com.acme/srv",
        5,
        "bob",
        "t",
      ),
    ).toBe("yes");
    expect(
      await maintains(
        dep({ "registry.": [200, reg], "/repos/acme/srv": [200, { permissions: { push: false, admin: false } }] }),
        "server:com.acme/srv",
        5,
        "bob",
        "t",
      ),
    ).toBe("no");
    expect(
      await maintains(
        dep({ "registry.": [200, reg], "/repos/acme/srv": [403, {}] }),
        "server:com.acme/srv",
        5,
        "bob",
        "t",
      ),
    ).toBe("unknown");
    expect(await maintains(dep({ "registry.": [500, {}] }), "server:com.acme/srv", 5, "bob", "t")).toBe("unknown");
    expect(await maintains(dep({ "registry.": [200, reg] }), "server:com.acme/srv", 5, "acme", "t")).toBe("yes"); // the repository's owner
    expect(await maintains(dep({}), "server:io.github.bob/x", 5, "Bob", "t")).toBe("yes"); // the namespace's user
    expect(
      await maintains(
        dep({ "registry.": [200, reg], "/repos/acme/srv": [404, {}] }),
        "server:com.acme/srv",
        5,
        "bob",
        "t",
      ),
    ).toBe("repo"); // a 404 says nothing about who maintains it
  });
  it("a listed repository GitHub answers 404 for: nobody can post, everyone can still delete their own", async () => {
    const d = db();
    await write(d, ses(), { rating: "good", version: 0 }, T0);
    expect(await write(d, ses(7, { m: 3 }), { rating: "low", version: 1 }, T0)).toMatchObject({
      ok: false,
      code: "repo",
    });
    expect(await write(d, ses(7, { m: 3 }), { delete: true, version: 1 }, T0)).toMatchObject({ ok: true });
  });
});

describe("HTTP", () => {
  const SITE = { origin: "https://synthfide.com" };
  const env = (d = db(), over: Record<string, unknown> = {}) =>
    ({
      CLAIMS: d,
      REVIEWS: d,
      CLAIM_SECRET: "s".repeat(32),
      CLAIM_INTERNAL_KEY: "k".repeat(40),
      GITHUB_CLIENT_ID: "cid",
      GITHUB_CLIENT_SECRET: "cs",
      REVIEW_LIMITER: { limit: async () => ({ success: true }) },
      ...over,
    }) as any;
  const call = (e: any, url: string, init?: RequestInit) => {
    const u = new URL(url);
    return reviewRoutes(new Request(url, init), e, u.pathname, u);
  };
  const cookie = (res: Response) => res.headers.getSetCookie?.() ?? [res.headers.get("set-cookie") ?? ""];

  it("sign-in: the state carries the subject and this tab's session id; nothing that can write is in an address", async () => {
    const e = env();
    const r = (await call(e, `https://mcp.example/review/login?subject=${encodeURIComponent(S)}`))!;
    expect(r.status).toBe(302);
    const loc = new URL(r.headers.get("location")!);
    expect(loc.searchParams.get("redirect_uri")).toBe("https://mcp.example/claim/github/callback");
    expect(loc.searchParams.get("scope")).toBe("");
    expect(cookie(r).join()).toMatch(/^sf_login_[A-Za-z0-9_-]+=.*Path=\/claim\/github.*HttpOnly; Secure; SameSite=Lax/);
  });
  it("the whole sign-in: GitHub's answer becomes an HttpOnly cookie for this tab; the token is given back", async () => {
    const d = db(),
      revoked: string[] = [];
    const gh = async (u: string, init?: RequestInit) => {
      if (u.startsWith("https://github.com/login/oauth/access_token"))
        return new Response(JSON.stringify({ access_token: "tok" }));
      if (u === "https://api.github.com/user")
        return new Response(JSON.stringify({ id: 77, login: "carol", created_at: "2019-01-01T00:00:00Z" }));
      if (u.includes("/applications/cid/token")) {
        revoked.push(String(init?.body));
        return new Response(null, { status: 204 });
      }
      if (u.includes("registry.modelcontextprotocol.io"))
        return new Response(
          JSON.stringify({
            server: { name: "io.github.alice/tool" },
            _meta: { "io.modelcontextprotocol.registry/official": { status: "active" } },
          }),
        );
      return new Response("", { status: 404 });
    };
    const real = globalThis.fetch;
    globalThis.fetch = gh as any;
    try {
      const e = env(d),
        start = (await call(e, `https://mcp.example/review/login?subject=${encodeURIComponent(S)}`))!;
      const st = new URL(start.headers.get("location")!).searchParams.get("state")!,
        login = cookie(start)[0].split(";")[0];
      const waits: Promise<unknown>[] = [];
      const cb = await claimRoutes(
        new Request(`https://mcp.example/claim/github/callback?code=c&state=${encodeURIComponent(st)}`, {
          headers: { cookie: login },
        }),
        e,
        "/claim/github/callback",
        new URL(`https://mcp.example/claim/github/callback?code=c&state=${encodeURIComponent(st)}`),
        (p) => waits.push(p),
      );
      await Promise.all(waits);
      expect(cb!.status).toBe(303);
      const back = new URL(cb!.headers.get("location")!);
      expect(back.origin + back.pathname).toBe("https://synthfide.com/mcp/s/io.github.alice/tool/");
      expect(back.searchParams.get("review")).toBe("signed");
      const sid = back.searchParams.get("rs")!;
      const set = cookie(cb!);
      const sess = set.find((c) => c.startsWith(`sf_rv_${sid}=`))!;
      expect(sess).toMatch(/Path=\/review; Max-Age=1800; HttpOnly; Secure; SameSite=Lax/);
      expect(set.some((c) => c.startsWith(login.split("=")[0] + "=;"))).toBe(true); // only this sign-in's cookie is cleared
      expect(back.toString()).not.toContain(sess.split(";")[0].split("=")[1]);
      expect(revoked).toEqual([JSON.stringify({ access_token: "tok" })]);
      // the session works only with its own id and only from synthfide.com
      const c = { cookie: sess.split(";")[0] };
      const me = await (await call(e, `https://mcp.example/review/me?subject=${encodeURIComponent(S)}&rs=${sid}`, {
        headers: { ...c, ...SITE },
      }))!.json();
      expect(me).toMatchObject({ signed_in: true, login: "carol", can_post: true });
      expect(
        await (await call(e, `https://mcp.example/review/me?subject=${encodeURIComponent(S)}&rs=${"z".repeat(24)}`, {
          headers: c,
        }))!.json(),
      ).toEqual({ signed_in: false });
      const post = (h: Record<string, string>, b: unknown) =>
        call(e, "https://mcp.example/review", { method: "POST", headers: h, body: JSON.stringify(b) });
      expect(
        (await post({ ...c, origin: "https://evil.example" }, { subject: S, rs: sid, rating: "good", version: 0 }))!
          .status,
      ).toBe(403);
      const ok = (await post({ ...c, ...SITE }, { subject: S, rs: sid, rating: "good", version: 0, rid: "abcdefgh" }))!;
      expect(ok.status).toBe(200);
      expect(ok.headers.get("access-control-allow-origin")).toBe("https://synthfide.com");
      expect(ok.headers.get("access-control-allow-credentials")).toBe("true");
      expect(await ok.json()).toMatchObject({ saved: true, review: { shown: true, rid: "abcdefgh", version: 1 } });
      expect(
        (await post({ ...c, ...SITE }, { subject: "server:io.github.other/x", rs: sid, rating: "good", version: 0 }))!
          .status,
      ).toBe(401); // one server per session
      const del = await (await post(
        { ...c, ...SITE },
        { subject: S, rs: sid, delete: true, version: 1, rid: "ijklmnop" },
      ))!.json();
      expect(del).toMatchObject({ saved: true, review: { deleted: true, rid: "ijklmnop" } });
    } finally {
      globalThis.fetch = real;
    }
  });
  it("anyone can read the list; paused reviews answer 503 everywhere", async () => {
    const d = db();
    await write(d, ses(), { rating: "good", version: 0 }, T0);
    const pub = (await call(env(d), `https://mcp.example/reviews?subject=${encodeURIComponent(S)}`))!;
    expect(pub.headers.get("access-control-allow-origin")).toBe("*");
    expect(await pub.json()).toMatchObject({ total: 1 });
    const p = env(d, { REVIEWS_PAUSED: "1" });
    expect((await call(p, `https://mcp.example/reviews?subject=${encodeURIComponent(S)}`))!.status).toBe(503);
    expect(
      (await call(p, `https://mcp.example/review/me?subject=${encodeURIComponent(S)}&rs=${"y".repeat(20)}`))!.status,
    ).toBe(503);
    // turned off with no reviews database bound at all: every review address answers 503, nothing else is needed
    const none = env(d, { REVIEWS: undefined, REVIEWS_PAUSED: "1" });
    for (const u of [
      `/reviews?subject=${encodeURIComponent(S)}`,
      `/review/me?subject=${encodeURIComponent(S)}&rs=${"y".repeat(20)}`,
    ])
      expect((await call(none, "https://mcp.example" + u))!.status).toBe(503);
    expect(
      (await call(none, "https://mcp.example/review", { method: "POST", headers: SITE, body: "{}" }))!.status,
    ).toBe(503);
    expect(
      new URL(
        (await call(none, `https://mcp.example/review/login?subject=${encodeURIComponent(S)}`))!.headers.get(
          "location",
        )!,
      ).searchParams.get("review"),
    ).toBe("unavailable");
  });
  it("a sign-in whose state cannot be read gets a fixed page in both languages, never JSON or an address from the request", async () => {
    const e = env();
    const r = (await claimRoutes(
      new Request("https://mcp.example/claim/github/callback?code=c&state=junk"),
      e,
      "/claim/github/callback",
      new URL("https://mcp.example/claim/github/callback?code=c&state=junk"),
      () => undefined,
    ))!;
    expect(r.headers.get("content-type")).toMatch(/text\/html/);
    const html = await r.text();
    expect(html).toContain("This sign-in link has expired");
    expect(html).toContain("这个登录链接已过期");
  });
  it("internal: hide needs the derived key", async () => {
    const d = db();
    await write(d, ses(), { rating: "low", version: 0 }, T0);
    const e = env(d),
      auth = { authorization: "Bearer " + "k".repeat(40) };
    expect(
      (await call(e, "https://mcp.example/review/internal", {
        method: "POST",
        body: JSON.stringify({ action: "hide", subject: S, gh_id: 7 }),
      }))!.status,
    ).toBe(404);
    expect(
      await (await call(e, "https://mcp.example/review/internal", {
        method: "POST",
        headers: auth,
        body: JSON.stringify({ action: "hide", subject: S, gh_id: 7 }),
      }))!.json(),
    ).toEqual({ changed: true });
    expect(await mine(d, S, 7)).toMatchObject({ hidden: 1 });
  });
});

describe("own database", () => {
  it("reviews live only in reviews.sql, so restoring the claims and usage database never touches them", () => {
    expect(SCHEMA).not.toMatch(/CREATE TABLE IF NOT EXISTS review/);
    for (const t of ["reviews", "review_budget"]) expect(REVIEWS).toContain(`CREATE TABLE IF NOT EXISTS ${t} `);
    const wf = readFileSync(new URL("../../.github/workflows/mcp-worker.yml", import.meta.url), "utf8");
    expect(wf).toContain('binding = "REVIEWS"');
    expect(wf).toContain("reviews-db-id"); // deploys across a lost database: reviews-deploy.test.ts
    expect(wf).toContain("synthfide-reviews");
  });
});

describe("never part of the score", () => {
  it("nothing that scores or answers check_mcp reads reviews", () => {
    for (const f of [
      "../src/tools.ts",
      "../src/data.ts",
      "../src/lookup.ts",
      "../../mcp-score/score.py",
      "../../mcp-score/scan.py",
    ]) {
      const src = readFileSync(new URL(f, import.meta.url), "utf8");
      expect(src, f).not.toMatch(/review\.js|reviewhttp|\breviews\b|review_budget/);
    }
  });
});
