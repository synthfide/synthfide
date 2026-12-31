// Instant claims: live checks, the one place ledger (D1, here SQLite in memory with the same schema) and the
// GitHub sign-in. Each test pins a rule; the failure cases come from the design reviews.
// 即时认领：实时核验、唯一名额账本（D1，此处用同一份 schema 的内存 SQLite）和 GitHub 登录。
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { describe, expect, it } from "vitest";
import {
  checkDns,
  checkFile,
  checkGist,
  checkLogin,
  EARLY_LIMIT,
  endClaim,
  gistChallenge,
  namesIn,
  namespaceDomain,
  githubNamespace,
  parseGithub,
  recheck,
  settle,
  start,
  status,
  takeSlot,
  verifyClaim,
  type DB,
  type Deps,
  type Entry,
  type Identity,
  type Stmt,
} from "../src/claim.js";
import { claimRoutes, registrableWith } from "../src/claimhttp.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
function db(): DB & { raw: DatabaseSync } {
  const raw = new DatabaseSync(":memory:");
  raw.exec(SCHEMA);
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => { changes: number } } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T>() => (raw.prepare(sql).get(...(args as any[])) as T) ?? null,
    all: async <T>() => ({ results: raw.prepare(sql).all(...(args as any[])) as T[] }),
    run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...(args as any[])).changes) } }),
    exec: () => ({ changes: Number(raw.prepare(sql).run(...(args as any[])).changes) }),
  });
  return {
    raw,
    prepare: (sql) => stmt(sql),
    batch: async (s: Stmt[]) => {
      raw.exec("BEGIN");
      try {
        const out = s.map((x) => (x as any).exec());
        raw.exec("COMMIT");
        return out;
      } catch (e) {
        raw.exec("ROLLBACK");
        throw e;
      }
    },
  };
}

type Route = (url: string, init?: RequestInit) => Response | undefined;
function deps(over: Partial<Deps> & { routes?: Route[] } = {}): Deps & { db: ReturnType<typeof db> } {
  const routes = over.routes ?? [];
  return {
    db: (over.db as any) ?? db(),
    secret: "s".repeat(32),
    now: over.now,
    fetch: async (url: string, init?: RequestInit) => {
      for (const r of routes) {
        const x = r(url, init);
        if (x) return x;
      }
      return new Response("", { status: 404 });
    },
    eligible: over.eligible ?? (async () => true),
    registrable: over.registrable ?? (async (h) => h.split(".").slice(-2).join(".")),
    github: over.github,
  } as any;
}
const J = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { "content-type": "application/json" } });
const reg =
  (name: string, repo?: string, st = "active"): Route =>
  (u) =>
    u.startsWith("https://registry.modelcontextprotocol.io/v0.1/servers/" + encodeURIComponent(name) + "/")
      ? J({
          server: { name, ...(repo ? { repository: { url: repo, source: "github" } } : {}) },
          _meta: { "io.modelcontextprotocol.registry/official": { status: st } },
        })
      : undefined;
const repoApi =
  (full: string, id: number, ownerId: number, extra: Record<string, unknown> = {}): Route =>
  (u) =>
    u === `https://api.github.com/repos/${full}`
      ? J({
          id,
          full_name: full,
          fork: false,
          private: false,
          owner: { id: ownerId, login: full.split("/")[0] },
          ...extra,
        })
      : undefined;
const file =
  (full: string, doc: unknown): Route =>
  (u) =>
    u === `https://api.github.com/repos/${full}/contents/.github/synthfide.json`
      ? J({ encoding: "base64", size: 40, content: btoa(JSON.stringify(doc)) })
      : undefined;
const gh = (id: number, owner: number, repo = `r${id}`): Identity => ({
  kind: "github",
  owner_key: `github:${owner}`,
  repo_key: `repo:${id}`,
  repo_id: id,
  owner_id: owner,
  evidence: "e",
  label: "o",
});
const entry = (name: string, repo?: string): Entry => ({
  name,
  status: "active",
  repo: parseGithub(repo),
  domain: namespaceDomain(name),
  ghns: githubNamespace(name),
});

describe("rules shared with claims.py", () => {
  it("reads claim documents as names_in() does", () => {
    expect([...namesIn({ server: "a/b" })]).toEqual(["a/b"]);
    expect([...namesIn({ servers: ["a/b", "c/*", 3] })]).toEqual(["a/b"]);
    expect([...namesIn([{ server: "a/b" }, { servers: ["c/d"] }])].sort()).toEqual(["a/b", "c/d"]);
    expect([...namesIn({ server: "", servers: ["a/b"] })]).toEqual(["a/b"]); // Python's `or`
    expect(namesIn("a/b").size).toBe(0);
  });
  it("finds the namespace domain only for real domain namespaces", () => {
    expect(namespaceDomain("com.example.api/x")).toBe("api.example.com");
    expect(namespaceDomain("io.github.alice/x")).toBeNull();
    expect(namespaceDomain("io.gitlab.alice/x")).toBeNull();
    expect(githubNamespace("io.github.alice/x")).toBe("alice");
  });
  it("uses the Public Suffix List with private rules, wildcards and exceptions", () => {
    const p = {
      rules: new Set(["com", "uk", "co.uk", "vercel.app", "jp"]),
      wild: new Set(["kawasaki.jp"]),
      exc: new Set(["city.kawasaki.jp"]),
    };
    expect(registrableWith(p, "api.example.co.uk")).toBe("example.co.uk");
    expect(registrableWith(p, "foo.vercel.app")).toBe("foo.vercel.app");
    expect(registrableWith(p, "a.b.kawasaki.jp")).toBe("a.b.kawasaki.jp");
    expect(registrableWith(p, "www.city.kawasaki.jp")).toBe("city.kawasaki.jp");
  });
});

describe("the place ledger", () => {
  it("gives numbered places once per server, owner and repository", async () => {
    const d = deps();
    expect(await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true)).toMatchObject({
      early_status: "awarded",
      early_no: 1,
      awarded_total: 1,
    });
    expect(await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true)).toMatchObject({
      early_status: "already",
      early_no: 1,
      awarded_total: 1,
    });
    expect((await settle(d, "io.github.a/y", "file", gh(2, 10), "web", true)).early_status).toBe("owner_has_place");
    expect((await settle(d, "io.github.b/z", "file", gh(1, 20), "web", true)).early_status).toBe(
      "repository_has_place",
    );
    expect((await settle(d, "io.github.c/z", "file", gh(3, 30), "web", false)).early_status).toBe("not_eligible");
    expect(await settle(d, "io.github.d/z", "file", gh(4, 40), "web", true)).toMatchObject({
      early_no: 2,
      awarded_total: 2,
    });
  });
  it("never gives more than the limit, even to many claims at once", async () => {
    const d = deps();
    for (let i = 1; i < EARLY_LIMIT; i++)
      d.db.raw
        .prepare("INSERT INTO places VALUES (?1, ?2, ?3, ?4, 'x', 'file', 'l', NULL)")
        .run(i, `n/${i}`, `github:${i}`, `repo:${i}`);
    const rs = await Promise.all(
      Array.from({ length: 50 }, (_, k) =>
        settle(d, `io.github.q${k}/x`, "file", gh(10_000 + k, 10_000 + k), "web", true),
      ),
    );
    expect(rs.filter((r) => r.early_status === "awarded").map((r) => r.early_no)).toEqual([500]);
    expect(rs.filter((r) => r.early_status === "full")).toHaveLength(49);
    expect((d.db.raw.prepare("SELECT count(*) AS n FROM places").get() as any).n).toBe(500);
  });
  it("a claim that ends loses its place for good, and the count never goes down", async () => {
    const d = deps();
    await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true);
    expect(await endClaim(d, "io.github.a/x", "file removed", 1)).toBe(true);
    const again = await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true);
    expect(again).toMatchObject({
      claim_status: "verified",
      early_status: "lost",
      awarded_total: 1,
      remaining: EARLY_LIMIT - 1,
    });
  });
  it("a check of an older version never ends a claim verified meanwhile", async () => {
    const d = deps();
    await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true);
    await settle(d, "io.github.a/x", "github_login", gh(1, 10), "web", true); // version 2 now
    expect(await endClaim(d, "io.github.a/x", "file removed", 1)).toBe(false);
    expect(await status(d.db, "io.github.a/x")).toMatchObject({ claimed: true, early_no: 1, method: "github_login" }); // the last proof is kept
  });
  it("an active claim is never taken over by another identity", async () => {
    const d = deps();
    await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true);
    expect(await settle(d, "io.github.a/x", "file", gh(2, 20), "web", true)).toMatchObject({
      claim_status: "not_verified",
    });
    expect(await status(d.db, "io.github.a/x")).toMatchObject({ claimed: true, early_no: 1 });
    expect(
      (d.db.raw.prepare("SELECT lost_at FROM places WHERE name = 'io.github.a/x'").get() as any).lost_at,
    ).toBeNull();
  });
  it("signed results carry Chinese text (UTF-8)", async () => {
    const { sign, unsign } = await import("../src/claim.js");
    const t = await sign("k".repeat(32), "result", { note: "认领成功，早期认领第 1 号。", exp: 4e9 });
    expect((await unsign("k".repeat(32), "result", t, Date.now()))?.note).toBe("认领成功，早期认领第 1 号。");
  });
  it("one live check per server at a time", async () => {
    const d = deps(),
      t = Date.parse("2026-12-18T00:00:00Z");
    expect(await takeSlot(d.db, "a/b", t)).toBe(true);
    expect(await takeSlot(d.db, "a/b", t + 5_000)).toBe(false);
    expect(await takeSlot(d.db, "a/b", t + 31_000)).toBe(true);
  });
});

describe("live checks", () => {
  const R = "https://github.com/alice/tool";
  it("file: reads the claim file through the API and binds the repository's ids", async () => {
    const d = deps({
      routes: [repoApi("alice/tool", 7, 70), file("alice/tool", { servers: ["io.github.alice/tool"] })],
    });
    const c = await checkFile(d, entry("io.github.alice/tool", R));
    expect(c).toMatchObject({ ok: true, id: { owner_key: "github:70", repo_key: "repo:7", repo_id: 7, owner_id: 70 } });
  });
  it("file: says exactly what is missing", async () => {
    expect(
      await checkFile(deps({ routes: [repoApi("alice/tool", 7, 70)] }), entry("io.github.alice/tool", R)),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(
      await checkFile(
        deps({ routes: [repoApi("alice/tool", 7, 70), file("alice/tool", { server: "other/x" })] }),
        entry("io.github.alice/tool", R),
      ),
    ).toMatchObject({ ok: false, why: "withdrawn" });
    expect(
      await checkFile(
        deps({ routes: [repoApi("alice/tool", 7, 70, { fork: true })] }),
        entry("io.github.alice/tool", R),
      ),
    ).toMatchObject({ ok: false, why: "ineligible" });
    expect(
      await checkFile(
        deps({ routes: [(u) => (u.includes("api.github.com") ? J({ message: "rate limit" }, 403) : undefined)] }),
        entry("io.github.alice/tool", R),
      ),
    ).toMatchObject({ ok: false, why: "unknown" });
  });
  it("file: a domain namespace without a repository reads /.well-known, without following redirects", async () => {
    const ok = deps({
      routes: [
        (u, i) =>
          u === "https://api.example.com/.well-known/synthfide.json" && (i as any)?.redirect === "manual"
            ? J({ server: "com.example.api/x" })
            : undefined,
      ],
    });
    expect(await checkFile(ok, entry("com.example.api/x"))).toMatchObject({
      ok: true,
      id: { kind: "domain", owner_key: "domain:example.com" },
    });
    const moved = deps({
      routes: [
        (u) =>
          u.includes("/.well-known/")
            ? new Response("", { status: 301, headers: { location: "https://evil.example/" } })
            : undefined,
      ],
    });
    expect(await checkFile(moved, entry("com.example.api/x"))).toMatchObject({ ok: false, why: "unknown" });
  });
  it("dns: exact TXT value, split strings joined; NXDOMAIN is missing, a failure is unknown", async () => {
    const ans = (Status: number, Answer: unknown[] = []) =>
      deps({
        routes: [
          (u) =>
            u.startsWith("https://dns.google/resolve?name=_synthfide.example.com") ? J({ Status, Answer }) : undefined,
        ],
      });
    const e = entry("com.example/x");
    expect(
      await checkDns(ans(0, [{ name: "_synthfide.example.com.", type: 16, data: '"synthfide=com." "example/x"' }]), e),
    ).toMatchObject({ ok: true });
    expect(
      await checkDns(ans(0, [{ name: "_synthfide.example.com.", type: 16, data: "synthfide=com.example/xy" }]), e),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(
      await checkDns(ans(0, [{ name: "_synthfide.other.com.", type: 16, data: "synthfide=com.example/x" }]), e),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(await checkDns(ans(3), e)).toMatchObject({ ok: false, why: "missing" });
    expect(await checkDns(ans(2), e)).toMatchObject({ ok: false, why: "unknown" });
    expect(await checkDns(ans(0), entry("io.github.alice/x"))).toMatchObject({ ok: false, why: "ineligible" });
  });
  it("gist: only the namespace's user, only a fresh challenge for this server", async () => {
    const t0 = Date.parse("2026-12-18T00:00:00Z");
    const d0 = deps({ now: () => t0 });
    const ch = await gistChallenge(d0, "io.github.alice/x");
    const gist =
      (login: string, content: string, type = "User", pub: unknown = true): Route =>
      (u) =>
        u === "https://api.github.com/gists/0123456789abcdef0123"
          ? J({
              owner: { login, id: 70, type },
              ...(pub === "absent" ? {} : { public: pub }),
              files: { "a.txt": { content } },
            })
          : undefined;
    const e = entry("io.github.alice/x");
    expect(
      await checkGist(deps({ now: () => t0 + 60_000, routes: [gist("alice", ch + "\n")] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: true, id: { owner_key: "github:70", repo_key: "server:io.github.alice/x" } });
    expect(
      await checkGist(deps({ now: () => t0 + 60_000, routes: [gist("mallory", ch)] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: false, why: "missing" });
    // its link is published as the proof: a secret gist, or one whose visibility GitHub did not say, is refused
    expect(
      await checkGist(
        deps({ now: () => t0 + 60_000, routes: [gist("alice", ch, "User", false)] }),
        e,
        "0123456789abcdef0123",
      ),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(
      await checkGist(
        deps({ now: () => t0 + 60_000, routes: [gist("alice", ch, "User", "absent")] }),
        e,
        "0123456789abcdef0123",
      ),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(
      await checkGist(deps({ now: () => t0 + 2 * 3600_000, routes: [gist("alice", ch)] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: false, why: "missing" }); // expired
    const other = await gistChallenge(d0, "io.github.alice/y");
    expect(
      await checkGist(deps({ now: () => t0, routes: [gist("alice", other)] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(
      await checkGist(
        deps({ now: () => t0, routes: [gist("alice", ch)] }),
        e,
        "https://evil.example/0123456789abcdef0123",
      ),
    ).toMatchObject({ ok: false, why: "missing" });
  });
  it("GitHub sign-in: admin of the listed repository; unknown admin field is never read as yes", async () => {
    const me =
      (login: string, id: number): Route =>
      (u) =>
        u === "https://api.github.com/user" ? J({ login, id, type: "User" }) : undefined;
    const e = entry("io.github.alice/tool", R);
    expect(
      await checkLogin(
        deps({ routes: [me("bob", 5), repoApi("alice/tool", 7, 70, { permissions: { admin: true } })] }),
        e,
        "t",
      ),
    ).toMatchObject({ ok: true, id: { owner_key: "github:70", repo_key: "repo:7" } });
    expect(
      await checkLogin(
        deps({ routes: [me("bob", 5), repoApi("alice/tool", 7, 70, { permissions: { admin: false, push: true } })] }),
        e,
        "t",
      ),
    ).toMatchObject({ ok: false, why: "missing" });
    expect(await checkLogin(deps({ routes: [me("bob", 5), repoApi("alice/tool", 7, 70)] }), e, "t")).toMatchObject({
      ok: false,
      why: "unknown",
    });
    // a namespace user without a listed repository
    expect(await checkLogin(deps({ routes: [me("Alice", 70)] }), entry("io.github.alice/solo"), "t")).toMatchObject({
      ok: true,
      id: { owner_key: "github:70" },
    });
    expect(await checkLogin(deps({ routes: [me("mallory", 9)] }), entry("io.github.alice/solo"), "t")).toMatchObject({
      ok: false,
    });
  });
});

describe("verify end to end", () => {
  it("checks the Registry live: unknown names, inactive servers and a missing status are refused", async () => {
    expect((await verifyClaim(deps(), "io.github.a/none", "file", "web")).claim_status).toBe("not_verified");
    expect(
      (
        await verifyClaim(
          deps({ routes: [reg("io.github.a/x", undefined, "deprecated")] }),
          "io.github.a/x",
          "file",
          "web",
        )
      ).claim_status,
    ).toBe("ineligible");
    const noStatus: Route = (u) =>
      u.includes("registry.modelcontextprotocol.io") ? J({ server: { name: "io.github.a/x" }, _meta: {} }) : undefined;
    expect((await verifyClaim(deps({ routes: [noStatus] }), "io.github.a/x", "file", "web")).claim_status).toBe("busy");
  });
  it("a claim file gives the claim and the first place in one call", async () => {
    const d = deps({
      routes: [
        reg("io.github.alice/tool", "https://github.com/alice/tool"),
        repoApi("alice/tool", 7, 70),
        file("alice/tool", { servers: ["io.github.alice/tool"] }),
      ],
    });
    const r = await verifyClaim(d, "io.github.alice/tool", "file", "mcp");
    expect(r).toMatchObject({
      claim_status: "verified",
      early_status: "awarded",
      early_no: 1,
      remaining: EARLY_LIMIT - 1,
    });
    expect(r.note.zh).toContain("第 1 号");
    expect(await status(d.db, "io.github.alice/tool")).toMatchObject({ claimed: true, early_no: 1, method: "file" });
  });
  it("start lists ready-to-run steps, best first", async () => {
    const p = await start(
      deps({ routes: [reg("io.github.alice/tool", "https://github.com/alice/tool")] }),
      "io.github.alice/tool",
      "https://mcp.example",
    );
    expect(p.methods).toEqual(["github_login", "file", "gist"]);
    expect(p.steps[1].file).toEqual({
      path: ".github/synthfide.json",
      content: '{"servers":["io.github.alice/tool"]}',
    });
    expect(p.steps[2].command).toContain("gh gist create --public");
    const q = await start(deps({ routes: [reg("com.example/x")] }), "com.example/x", "https://mcp.example");
    expect(q.methods).toEqual(["dns", "file"]);
    expect(q.steps[0].dns).toEqual({ name: "_synthfide.example.com", type: "TXT", value: "synthfide=com.example/x" });
  });
});

describe("daily re-check", () => {
  const R = "https://github.com/alice/tool",
    N0 = "io.github.alice/tool";
  const claimFile = async (d: ReturnType<typeof deps>) => verifyClaim(d, N0, "file", "web");
  it("keeps a claim whose file is still there and ends it after two misses 20 hours apart, with its place", async () => {
    let t = Date.parse("2026-12-18T00:00:00Z"),
      withFile = true;
    const base = deps({
      now: () => t,
      routes: [
        reg(N0, R),
        repoApi("alice/tool", 7, 70),
        (u) => (withFile ? file("alice/tool", { servers: [N0] })(u) : undefined),
      ],
    });
    expect((await claimFile(base)).early_no).toBe(1);
    t += 3600_000;
    expect(await recheck(base, N0)).toBe("ok");
    withFile = false;
    t += 3600_000;
    expect(await recheck(base, N0)).toBe("missing");
    t += 3600_000;
    expect(await recheck(base, N0)).toBe("missing"); // too soon: still shown
    t += 20 * 3600_000;
    expect(await recheck(base, N0)).toBe("ended");
    expect(await status(base.db, N0)).toMatchObject({ claimed: false, early_no: null, awarded_total: 1 });
  });
  it("one miss followed by a hit starts over", async () => {
    let t = Date.parse("2026-12-18T00:00:00Z"),
      withFile = true;
    const d = deps({
      now: () => t,
      routes: [
        reg(N0, R),
        repoApi("alice/tool", 7, 70),
        (u) => (withFile ? file("alice/tool", { servers: [N0] })(u) : undefined),
      ],
    });
    await claimFile(d);
    withFile = false;
    expect(await recheck(d, N0)).toBe("missing");
    withFile = true;
    t += 30 * 3600_000;
    expect(await recheck(d, N0)).toBe("ok");
    withFile = false;
    t += 3600_000;
    expect(await recheck(d, N0)).toBe("missing");
  });
  it("an unreadable source changes nothing", async () => {
    let up = true;
    const t = Date.now(); // status() compares with the real clock
    const d = deps({
      now: () => t,
      routes: [
        (u) => (up ? undefined : u.includes("api.github.com") ? J({}, 502) : undefined),
        reg(N0, R),
        repoApi("alice/tool", 7, 70),
        file("alice/tool", { servers: [N0] }),
      ],
    });
    await claimFile(d);
    up = false;
    for (let i = 0; i < 3; i++) expect(await recheck(d, N0)).toBe("unknown");
    expect(await status(d.db, N0)).toMatchObject({ claimed: true });
  });
  it("a sign-in claim ends when the repository changes hands", async () => {
    let t = Date.parse("2026-12-18T00:00:00Z"),
      owner = 70;
    const d = deps({ now: () => t, routes: [reg(N0, R), (u) => repoApi("alice/tool", 7, owner)(u)] });
    await settle(d, N0, "github_login", gh(7, 70), "web", true);
    expect(await recheck(d, N0)).toBe("ok");
    owner = 99;
    expect(await recheck(d, N0)).toBe("ended"); // changed hands: at once
  });
  it("a namespace-user claim follows the user id, and a Registry removal ends any claim", async () => {
    let t = Date.parse("2026-12-18T00:00:00Z"),
      uid = 70,
      gone = false;
    const N1 = "io.github.alice/solo";
    const d = deps({
      now: () => t,
      routes: [
        (u) => (gone ? undefined : reg(N1)(u)),
        (u) => (u === "https://api.github.com/users/alice" ? J({ id: uid, login: "alice" }) : undefined),
      ],
    });
    await settle(d, N1, "gist", { ...gh(1, 70), repo_key: `server:${N1}`, repo_id: null }, "web", true);
    expect(await recheck(d, N1)).toBe("ok");
    gone = true;
    expect(await recheck(d, N1)).toBe("missing");
    t += 21 * 3600_000;
    expect(await recheck(d, N1)).toBe("ended");
  });
});

describe("one repository, one identity", () => {
  const R = "https://github.com/acme/tool";
  it("a server whose entry lists a repository cannot be claimed by DNS or its domain's file", async () => {
    const e = entry("com.acme/tool", R);
    expect(await checkDns(deps(), e)).toMatchObject({ ok: false, why: "ineligible" });
    const d = deps({
      routes: [
        repoApi("acme/tool", 7, 70),
        (u) => (u.includes("/.well-known/") ? J({ servers: ["com.acme/tool"] }) : undefined),
      ],
    });
    expect(await checkFile(d, e)).toMatchObject({ ok: false, why: "missing" }); // the repository's file only
    const p = await start(deps({ routes: [reg("com.acme/tool", R)] }), "com.acme/tool", "https://mcp.example");
    expect(p.methods).toEqual(["github_login", "file"]);
  });
  it("a gist binds the listed repository, refuses another owner's, and waits when GitHub does not answer", async () => {
    const t0 = Date.parse("2026-12-18T00:00:00Z"),
      e = entry("io.github.alice/x", "https://github.com/alice/x");
    const ch = (await gistChallenge(deps({ now: () => t0 }), e.name)).split(" ")[2];
    const gist: Route = (u) =>
      u.startsWith("https://api.github.com/gists/")
        ? J({
            owner: { login: "alice", id: 70, type: "User" },
            public: true,
            files: { f: { content: `synthfide-claim ${e.name} ${ch}` } },
          })
        : undefined;
    expect(
      await checkGist(deps({ now: () => t0, routes: [gist, repoApi("alice/x", 7, 70)] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: true, id: { repo_key: "repo:7", owner_key: "github:70" } });
    expect(
      await checkGist(deps({ now: () => t0, routes: [gist, repoApi("alice/x", 7, 99)] }), e, "0123456789abcdef0123"),
    ).toMatchObject({ ok: false, why: "ineligible" });
    expect(
      await checkGist(
        deps({ now: () => t0, routes: [gist, (u) => (u.includes("/repos/") ? J({}, 502) : undefined)] }),
        e,
        "0123456789abcdef0123",
      ),
    ).toMatchObject({ ok: false, why: "unknown" });
  });
  it("a withdrawn claim file ends the claim at once; a body cut off in transit changes nothing", async () => {
    let doc: unknown = { servers: ["io.github.alice/tool"] };
    const d = deps({
      routes: [
        reg("io.github.alice/tool", "https://github.com/alice/tool"),
        repoApi("alice/tool", 7, 70),
        (u) => file("alice/tool", doc)(u),
      ],
    });
    await verifyClaim(d, "io.github.alice/tool", "file", "web");
    doc = { servers: ["io.github.alice/other"] };
    expect(await recheck(d, "io.github.alice/tool")).toBe("ended");
    const cut = new Response(
      new ReadableStream({
        start(c) {
          c.error(new Error("reset"));
        },
      }),
      { status: 200 },
    );
    const w = deps({ routes: [(u) => (u.endsWith("/.well-known/synthfide.json") ? cut : undefined)] });
    expect(await checkFile(w, entry("com.example/x"))).toMatchObject({ ok: false, why: "unknown" });
  });
});

describe("HTTP", () => {
  const env = (d: ReturnType<typeof db>) => ({
    CLAIMS: d,
    CLAIM_SECRET: "s".repeat(32),
    CLAIM_INTERNAL_KEY: "k".repeat(40),
    GITHUB_CLIENT_ID: "cid",
    GITHUB_CLIENT_SECRET: "cs",
  });
  const call = (e: any, url: string, init?: RequestInit) => {
    const u = new URL(url);
    return claimRoutes(new Request(url, init), e, u.pathname, u, () => undefined);
  };
  it("GitHub sign-in: PKCE, no scope, state bound to this browser and used once", async () => {
    const d = db(),
      e = env(d);
    const r = (await call(e, "https://mcp.example/claim/github/login?name=io.github.alice/tool"))!;
    expect(r.status).toBe(302);
    const loc = new URL(r.headers.get("location")!);
    expect(loc.origin + loc.pathname).toBe("https://github.com/login/oauth/authorize");
    expect(loc.searchParams.get("code_challenge_method")).toBe("S256");
    expect(loc.searchParams.get("scope")).toBe("");
    expect(loc.searchParams.get("redirect_uri")).toBe("https://mcp.example/claim/github/callback");
    const cookie = r.headers.get("set-cookie")!;
    expect(cookie).toMatch(/HttpOnly; Secure; SameSite=Lax/);
    const state = loc.searchParams.get("state")!;
    // another browser (no cookie): refused before any token is asked for
    const other = (await call(
      e,
      `https://mcp.example/claim/github/callback?code=c&state=${encodeURIComponent(state)}`,
    ))!;
    expect(other.status).toBe(303);
    const res = new URL(other.headers.get("location")!);
    expect(res.origin + res.pathname).toBe("https://synthfide.com/mcp/s/io.github.alice/tool/"); // never an address from the request
    const shown = await (await call(
      e,
      `https://mcp.example/claim/result?r=${encodeURIComponent(res.searchParams.get("claim")!)}`,
    ))!.json();
    expect(shown.s).toBe("expired");
  });
  it("the internal entry needs the derived key", async () => {
    const d = db(),
      e = env(d);
    expect(
      (await call(e, "https://mcp.example/claim/internal", { method: "POST", body: '{"action":"export"}' }))!.status,
    ).toBe(404);
    const ok = (await call(e, "https://mcp.example/claim/internal", {
      method: "POST",
      headers: { authorization: "Bearer " + "k".repeat(40) },
      body: '{"action":"export"}',
    }))!;
    expect(await ok.json()).toEqual({ claims: [], places: [] });
  });
  it("verify refuses GitHub sign-in and unknown methods; /early answers the live count", async () => {
    const d = db(),
      e = env(d);
    expect(
      (await call(e, "https://mcp.example/claim/verify", {
        method: "POST",
        body: JSON.stringify({ name: "io.github.a/x", method: "github_login" }),
      }))!.status,
    ).toBe(400);
    expect(await (await call(e, "https://mcp.example/early"))!.json()).toMatchObject({
      limit: 500,
      awarded_total: 0,
      remaining: 500,
    });
  });
  it("/early lists the places shown now, in order: not a lost place, not another owner's claim", async () => {
    const d = db(),
      e = env(d),
      dd = deps({ db: d as any });
    await settle(dd, "io.github.a/x", "file", gh(1, 10), "web", true);
    await settle(dd, "io.github.b/y", "file", gh(2, 20), "web", true);
    await settle(dd, "io.github.c/z", "file", gh(3, 30), "web", true);
    d.raw.prepare("UPDATE places SET lost_at = '2026-12-18T00:00:00Z' WHERE name = 'io.github.b/y'").run();
    const r = await (await call(e, "https://mcp.example/early"))!.json();
    expect(r).toMatchObject({ awarded_total: 3, remaining: 497 });
    expect(r.servers.map((x: any) => [x.no, x.name])).toEqual([
      [1, "io.github.a/x"],
      [3, "io.github.c/z"],
    ]);
  });
  it("status: a server whose place was lost is not invited with the places left", async () => {
    const d = deps();
    await settle(d, "io.github.a/x", "file", gh(1, 10), "web", true);
    d.db.raw.prepare("UPDATE places SET lost_at = '2026-12-18T00:00:00Z' WHERE name = 'io.github.a/x'").run();
    const e = env(d.db);
    expect(await (await call(e, "https://mcp.example/claim/status?name=io.github.a/x"))!.json()).toMatchObject({
      early_no: null,
      early_eligible: false,
    });
  });
});
