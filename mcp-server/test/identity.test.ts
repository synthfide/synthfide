import { generateKeyPairSync, sign, type KeyObject } from "node:crypto";
import { Worker } from "node:worker_threads";
import { spawnSync } from "node:child_process";
import { built } from "../scripts/build-path.mjs";
import { fileURLToPath } from "node:url";
import { writeFileSync, readFileSync } from "node:fs";
import { testDir } from "./temp.js";
import { join } from "node:path";
import { it, expect, vi } from "vitest";
import { sqlite } from "./sqlite.js";
import {
  activeLink,
  expireSites,
  siteLifetime,
  records,
  statement,
  recordReceipt,
  observeSite,
  type CardTarget,
} from "../src/records.js";
import { cardHash, keyId, payload, receiptHash, resultOf, type Message, type Receipt } from "../src/identity.js";
import { lookupView } from "../src/owner-view.js";
import { disable, draft, local, revise } from "../src/local.js";
import { issue } from "../src/outcome.js";
import { confirm, question, respond } from "../src/session.js";
import { conclusion, decide, identityCheck, remoteLookup, websiteResult } from "../src/identitycheck.js";
import { handle, _signals } from "../src/worker.js";
import type { AgentProfile } from "../src/agents.js";

type Store = ReturnType<typeof sqlite>;
const pair = () => {
  const { privateKey: key, publicKey } = generateKeyPairSync("ed25519");
  return { key, id: keyId(publicKey.export({ format: "der", type: "spki" }).subarray(-32)) };
};
const sig = (key: KeyObject, m: Message) => sign(null, payload(m), key).toString("base64url");
const today = new Date("2026-12-20T12:00:00Z");
const ago = (days: number) => new Date(+today - days * 86400000);
const reader = (p: AgentProfile | null = null) => ({ agent: async () => p, agentKey: async () => null });
async function create(db: Store, at = today) {
  const a = pair(),
    backup = pair();
  const message: Message = { protocol: 1, kind: "publish", id: a.id, stopKey: backup.id, public: true };
  const publication = { message, signature: sig(a.key, message), stopSignature: sig(backup.key, message) };
  expect(await statement(db, publication, at)).toBe(true);
  return { ...a, backup, publication };
}
type Agent = ReturnType<typeof pair>;
const work = (a: Agent, b: Agent, scope = "public") =>
  draft(a.id, b.id, "software", "delivered", "accepted", scope, "2026-01-01");
function both(a: Agent, b: Agent, message = work(a, b)) {
  return { message, providerSignature: sig(a.key, message), clientSignature: sig(b.key, message) };
}
const read = (db: Store, id: string) => records(db, id, 0, +today);
const lookup = (db: Store, id: string) => identityCheck(reader(), { agent: id }, "zh", (n) => read(db, n));

const loadCards = (db: Store) => (id: string, off: number, hist: number, target: CardTarget) =>
  records(db, id, off, Date.now(), hist, target);
const rootCard = "https://example.com/",
  otherCard = rootCard + ".well-known/agent.json";
const declaration = (id: string) => ({ id, fingerprint: "a".repeat(64) });
const profileAt = (url: string, id: string): AgentProfile => ({
  id: "example.com",
  url,
  checked_at: new Date().toISOString(),
  identity: { domain_claim: "verified", website_statement: declaration(id) },
  reliability: { reachable: true },
});

it("keeps an explicit root, a known profile and an unresolved domain separate", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    load = loadCards(db);
  try {
    const observe = (card: string, id: string | null, ms: number) =>
      observeSite(db, { card, at: new Date(Date.now() - 10000 + ms).toISOString(), claim: id && declaration(id) });
    await observe(rootCard, b.id, 0);
    await observe(otherCard, a.id, 1000);
    const site = (await load(a.id, 0, 0, otherCard)).site!;
    const message: Message = {
      kind: "website",
      operation: "link",
      protocol: 1,
      id: a.id,
      card: otherCard,
      observation: site.observation,
      version: 1,
      effective: new Date().toISOString(),
    };
    expect(await statement(db, { message, signature: sig(a.key, message) })).toBe(true);
    const check = (website: string, profile: AgentProfile | null = null, agent = a.id) =>
      identityCheck(reader(profile), { agent, website }, "en", load);
    for (const website of [rootCard, "example.com"]) {
      const result = await check(website, profileAt(rootCard, a.id));
      expect(result).toMatchObject({
        status: "mismatch",
        observed_claim: false,
        records: { site: { card: rootCard, declared: b.id }, periods: [] },
      });
    }
    expect(await check(rootCard, profileAt(otherCard, a.id))).toMatchObject({
      status: "mismatch",
      records: { site: { card: rootCard, declared: b.id }, periods: [] },
    });
    for (const agent of [a.id, b.id]) {
      expect(await check("example.com", null, agent)).toMatchObject({
        status: "mismatch",
        evidence: { linked: false },
        records: { site_conflict: true, site: null, periods: [] },
        reasons: expect.arrayContaining(["NUMBER_DISAGREEMENT"]),
      });
    }
    await observe(rootCard, b.id, 2000);
    expect(await check("example.com")).toMatchObject({ status: "mismatch", records: { site_conflict: true } });
    for (const website of [otherCard, "example.com"]) {
      expect(await check(website, profileAt(otherCard, a.id))).toMatchObject({
        association: "verified",
        records: {
          site: { card: otherCard, observation: site.observation },
          periods: [{ card: otherCard, ended_at: null }],
        },
      });
    }
    await observe(rootCard, null, 3000);
    expect(await check("example.com")).toMatchObject({
      evidence: { linked: false, conflict: false },
      records: { site: { card: otherCard, observation: site.observation }, periods: [{ card: otherCard }] },
    });
    await observe(rootCard, a.id, 4000);
    expect(await check("example.com")).toMatchObject({ records: { site: { card: rootCard }, periods: [] } });
  } finally {
    db.raw.close();
  }
});

it.each(["en", "zh"] as const)("explains both directions of a number conflict in %s", async (lang) => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db);
  try {
    await observeSite(db, { card: rootCard, at: new Date().toISOString(), claim: declaration(b.id) });
    for (const agent of [a.id, b.id]) {
      const data = await identityCheck(
        reader(profileAt(rootCard, a.id)),
        { agent, website: rootCard },
        lang,
        loadCards(db),
      );
      expect(data.status).toBe("mismatch");
      expect(data.reasons).not.toContain("OTHER_NUMBER");
      expect(data.explanation).toContain(
        lang === "zh"
          ? "网站记录中的编号不同。请停下来，向主人核对。"
          : "The website records show different numbers. Stop and check with the owner.",
      );
      expect(data.explanation.join(" ")).not.toMatch(/lists a different number|网站声明的是另一个编号|与填写的不同/);
    }
    const single = await identityCheck(reader(), { agent: a.id, website: rootCard }, lang, loadCards(db));
    expect(single.explanation).toContain(
      lang === "zh"
        ? "网站记录中的编号与填写的不同。请停下来，向主人核对。"
        : "The website record shows a different number. Stop and check with the owner.",
    );
    const pay = await identityCheck(reader(), { agent: a.id, network: "eip155:1" }, lang, loadCards(db));
    expect(pay).toMatchObject({ action: "pay", evidence: { payeeMissing: true } });
  } finally {
    db.raw.close();
  }
});

it.each(["zh", "en"] as const)("identifies the conflicting detail only when known in %s", async (lang) => {
  const db = sqlite(),
    a = await create(db),
    zh = lang === "zh";
  try {
    const p = profileAt(rootCard, a.id);
    p.identity!.citation = "mismatch";
    const result = await identityCheck(reader(p), { agent: a.id, website: rootCard }, lang, loadCards(db));
    const generic = zh ? "有些信息对不上。" : "Some details do not agree.";
    expect(result.explanation).toContain(
      zh
        ? "名片链接指向了另一份档案。请停下来，向主人核对链接。"
        : "The card links to a different profile. Stop and check the link with the owner.",
    );
    expect(result.explanation).not.toContain(generic);
    const invalid = await websiteResult(
      { id: p.id, p: profileAt(rootCard, "invalid"), gone: false },
      { agent: rootCard },
      lang,
      "",
      async () => {
        throw Error();
      },
    );
    expect(invalid?.explanation).toContain(
      zh
        ? "无法识别网站上的编号。请停下来，向主人核对编号。"
        : "We could not read the number on the website. Stop and check it with the owner.",
    );
    expect(invalid?.explanation).not.toContain(generic);
    expect(conclusion(result.evidence, undefined, ["CONFLICT"], lang).explanation).toContain(generic);
  } finally {
    db.raw.close();
  }
});

it.each([
  ["delivered", "accepted", "accepted"],
  ["delivered", "rejected", "rejected"],
  ["delivered", "pending", "pending"],
  ["not_delivered", "accepted", "disagree"],
  ["not_delivered", "rejected", "not_delivered"],
  ["not_delivered", "pending", "not_delivered"],
])("maps %s + %s to %s", (delivery, acceptance, result) => {
  expect(resultOf({ delivery, acceptance } as Receipt)).toBe(result);
});

it("requires one complete public receipt, two distinct roles and signatures for its exact purpose", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    e = both(a, b),
    m = e.message;
  const proof = question(a.id, "a.example", "connect");
  for (const bad of [
    { ...e, clientSignature: undefined },
    { ...e, providerSignature: undefined },
    { ...e, clientSignature: both(a, b).clientSignature },
    { ...e, providerSignature: sig(a.key, proof) },
    { ...e, message: { ...m, acceptance: "pending" } },
    { ...e, message: { ...m, date: "2026-02-28" } },
    { ...e, message: { ...m, work: "writing" } },
    { ...e, message: { ...m, version: 2, previous: "0".repeat(64) } },
    both(a, a, { ...m, client: a.id }),
    both(a, b, work(a, b, "private")),
    both(a, b, { ...m, clientAgrees: false }),
    both(a, b, { ...m, providerAgrees: false }),
    both(a, b, { ...m, date: "2026-12-21" }),
    both(a, b, { ...m, date: "2026-02-31" }),
    { ...e, message: { ...m, amount: 5 } },
    { ...e, chat: "no" },
    { ...e, message: { ...m, protocol: 2 } },
  ])
    expect(await recordReceipt(db, bad, today)).toBeNull();
  expect((await read(db, a.id)).total).toBe(0);
  expect(await recordReceipt(db, e, today)).toBeTruthy();
  expect(await recordReceipt(db, e, today)).toBeNull();
});

it("rejects rollback, skips, wrong predecessor, and concurrent forks, preserving first collection", async () => {
  const db = sqlite(),
    a = await create(db, ago(150)),
    b = await create(db, ago(150)),
    first = both(a, b);
  await recordReceipt(db, first, ago(100));
  const second = revise(first, "delivered", "rejected");
  expect(second.previous).toBe(receiptHash(first.message));
  for (const bad of [
    { ...second, previous: "0".repeat(64) },
    { ...second, version: 3 },
  ])
    expect(await recordReceipt(db, both(a, b, bad), today)).toBeNull();
  const writes = await Promise.all(
    [second, { ...second, acceptance: "pending" as const }].map((m) => recordReceipt(db, both(a, b, m), today)),
  );
  expect(writes.filter(Boolean)).toHaveLength(1);
  expect(await recordReceipt(db, first, today)).toBeNull();
  const facts = await read(db, a.id);
  expect(facts).toMatchObject({ total: 1, partners: 1, recent_90d: 0, results: { accepted: 0 } });
  expect(facts.receipts.map((e) => e.message.version)).toEqual([2, 1]);
  expect(facts.receipts[0]).toMatchObject({ first_at: ago(100).toISOString(), recorded_at: today.toISOString() });
});

it("forbids replacing either or both participants or swapping roles even with correct new signatures", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    c = await create(db),
    d = await create(db);
  const first = both(a, b);
  await recordReceipt(db, first, today);
  const all = () => Promise.all([a, b, c, d].map((x) => read(db, x.id))),
    before = await all();
  for (const [p, q] of [
    [a, c],
    [d, b],
    [c, d],
    [b, a],
  ]) {
    const m = { ...revise(first, "delivered", "pending"), provider: p.id, client: q.id };
    expect(await recordReceipt(db, both(p, q, m), today)).toBeNull();
    expect(await all()).toEqual(before);
  }
});

it("a signing key cannot change stop authority, rotate alone, reactivate or sign after stop", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    next = pair();
  const old = both(a, b);
  await recordReceipt(db, old, today);
  const rotate = (current: Agent, replacement: Agent) => {
    const message: Message = { kind: "rotate", protocol: 1, id: a.id, oldKey: current.id, newKey: replacement.id };
    return {
      message,
      signature: sig(current.key, message),
      newSignature: sig(replacement.key, message),
      stopSignature: sig(a.backup.key, message),
    };
  };
  const r = rotate(a, next),
    stop: Message = { kind: "stop", protocol: 1, id: a.id };
  for (const bad of [
    { ...r, stopSignature: sig(a.key, r.message) },
    { ...r, stopSignature: undefined },
    { ...r, newSignature: undefined },
    { ...r, signature: undefined },
    { ...r, message: { ...r.message, stopKey: next.id } },
    rotate(a, a.backup),
    rotate(a, b),
    { message: stop, stopSignature: sig(a.key, stop) },
  ])
    expect(await statement(db, bad)).toBe(false);
  expect(await statement(db, r)).toBe(true);
  expect(await statement(db, rotate(next, a))).toBe(false);
  const updated = revise(old, "delivered", "rejected");
  expect(await recordReceipt(db, both(a, b, updated), today)).toBeNull();
  expect(await recordReceipt(db, both(next, b, updated), today)).toBeTruthy();
  expect(await statement(db, { message: stop, stopSignature: sig(a.backup.key, stop) })).toBe(true);
  for (const bad of [
    rotate(next, pair()),
    a.publication,
    { message: { ...stop, kind: "enable" }, signature: sig(next.key, stop) },
  ])
    expect(await statement(db, bad)).toBe(false);
  const facts = await read(db, a.id);
  expect(await recordReceipt(db, both(next, b, work(a, b)), today)).toBeNull();
  expect(await recordReceipt(db, both(b, next, work(b, a)), today)).toBeNull();
  expect(facts.identity?.recovery).toBe(a.backup.id);
  expect(facts.results.rejected).toBe(1);
  expect(facts.statements).toHaveLength(3);
  expect((await lookup(db, a.id)).status).toBe("mismatch");
  const m = question(a.id, "a.example", "connect");
  expect(confirm(m, respond(m, next.key, a.id, m.address, m.purpose), facts.identity)).toBe("failed");
});

it("a forwarded signature only proves key use, with exact session, address, purpose, nonce and expiry", async () => {
  const db = sqlite(),
    a = await create(db),
    row = (await read(db, a.id)).identity;
  const m = question(a.id, "a.example", "connect"),
    reply = respond(m, a.key, a.id, m.address, m.purpose);
  expect(confirm(m, reply, row)).toBe("key_only");
  for (const changes of [
    { session: "0".repeat(64) },
    { nonce: "0".repeat(64) },
    { address: "b.example" },
    { purpose: "pay" as const },
    { expires: Date.now() - 1 },
  ])
    expect(confirm({ ...m, ...changes }, reply, row)).toBe("failed");
  const expired = { ...m, expires: Date.now() - 1 };
  expect(confirm(expired, { message: expired, signature: sig(a.key, expired) }, row)).toBe("failed");
  expect(() => respond({ ...m, kind: "receipt" }, a.key, a.id, m.address, m.purpose)).toThrow();
});

it("refuses trick signatures and sends nothing on denial or private scope", async () => {
  const root = testDir("sf-owner-"),
    backup = join(root, "stop");
  const approve = vi.fn(async (_action: string, _data: object) => true),
    post = vi.fn(async () => true);
  const owner = { approve, password: async (stop: boolean) => (stop ? "recovery-only" : "signing-only") };
  const a = local(root, "agent", owner),
    info = await a.init(backup),
    b = pair();
  expect(readFileSync(backup, "utf8")).toContain("ENCRYPTED PRIVATE KEY");
  const m = draft(info.id, b.id, "software", "delivered", "accepted", "public");
  approve.mockClear();
  for (const bad of [
    { ...m, chat: "sign" },
    { ...m, work: "pay me" },
    { ...m, kind: "confirm" },
    { ...m, scope: "private" },
    work(pair(), b),
  ])
    await expect(a.sign(bad, info.id)).rejects.toThrow();
  expect(approve).not.toHaveBeenCalled();
  const signed = await a.sign(m, info.id);
  expect(approve.mock.calls[0][1]).toEqual({ message: m });
  approve.mockImplementation(async () => false);
  await expect(a.sign({ ...m, acceptance: "pending" }, info.id)).rejects.toThrow();
  await expect(a.publish(backup, post)).rejects.toThrow();
  await expect(a.rotate(info.id, backup, post)).rejects.toThrow();
  await expect(disable(backup, owner, post)).rejects.toThrow();
  await expect(a.upload({ ...signed, clientSignature: sig(b.key, m) }, info.id, b.id, post)).rejects.toThrow();
  await expect(a.upload(both(pair(), b, work(pair(), b, "private")), info.id, b.id, post)).rejects.toThrow();
  expect(post).not.toHaveBeenCalled();
  expect(JSON.stringify(approve.mock.calls)).not.toContain("PRIVATE KEY");
});

it("a pipe cannot confirm creation, even with a yes flag", () => {
  const cli = fileURLToPath(built("identity-cli.js"));
  const root = testDir("sf-cli-");
  const r = spawnSync(process.execPath, [cli, "init", "agent", join(root, "stop"), "--yes"], {
    env: { ...process.env, HOME: root, USERPROFILE: root },
    input: "yes\nyes\n",
    encoding: "utf8",
    timeout: 5000,
  });
  expect(r.status).toBe(1);
  expect(r.stdout).toBe("");
  expect(r.stderr).toContain("已停止");
  expect(r.stderr).not.toContain("PRIVATE KEY");
  expect(() => readFileSync(join(root, "stop"))).toThrow();
});

it("two unpublished agents can keep a signed receipt entirely local", async () => {
  const root = testDir("sf-private-");
  const owner = {
    approve: async () => true,
    password: async (stop: boolean) => (stop ? "recovery-only" : "signing-only"),
  };
  const a = local(root, "provider", owner),
    b = local(root, "client", owner);
  const provider = await a.init(join(root, "first.stop")),
    client = await b.init(join(root, "second.stop"));
  const m = draft(provider.id, client.id, "translation", "delivered", "pending", "private");
  const signed = await b.sign(await a.sign(m, a.current()), b.current());
  const send = vi.fn();
  await expect(a.upload(signed, a.current(), b.current(), send)).rejects.toThrow();
  expect(send).not.toHaveBeenCalled();
  expect(JSON.stringify(signed)).not.toContain("PRIVATE KEY");
  expect(await recordReceipt(sqlite(), signed)).toBeNull();
});

it("100 identities, concentrated then spread, aged and circular, never buy permission", async () => {
  const db = sqlite(),
    agents = [];
  for (let i = 0; i < 100; i++) agents.push(await create(db, ago(i < 51 ? 180 : 20)));
  const [a, ...others] = agents;
  for (const b of others) expect(await recordReceipt(db, both(a, b), ago(12))).toBeTruthy();
  const report = () => lookup(db, a.id);
  expect(await report()).toMatchObject({
    status: "review",
    records: {
      total: 99,
      partners: 99,
      exclusive_partners: 99,
      under_30d_share: 49 / 99,
      largest_share: 1 / 99,
      most_in_one_week: 99,
      recent_90d: 99,
      results: { accepted: 99 },
    },
  });
  for (let i = 0; i < 100; i++) {
    const b = agents[i],
      c = agents[(i + 1) % 100];
    expect(await recordReceipt(db, both(b, c), ago(i % 19))).toBeTruthy();
  }
  const answer = await report();
  expect(answer).toMatchObject({
    status: "review",
    records: { total: 101, partners: 99, exclusive_partners: 0, largest_share: 2 / 101 },
  });
  expect(answer.records?.receipts).toHaveLength(20);
  expect((await records(db, a.id, 100, +today)).receipts).toHaveLength(1);
  // Keys and signatures are random letters and can spell "rank" by chance, so only the other text is read.
  const words = JSON.stringify(answer)
    .replace(/did:key:z\w+/g, "")
    .replace(/"[\w-]{86}"/g, '""');
  expect(words).not.toMatch(/z6Mk/);
  expect(words).not.toMatch(/score|rank|independent customers/i);
  expect((await lookup(db, agents[1].id)).status).toBe("review");
  // A second pattern spreads the same pool across disjoint pairs in separate weeks.
  for (let i = 2; i < 50; i += 2) {
    const p = agents[i],
      q = agents[i + 1];
    expect(await recordReceipt(db, both(p, q), ago(30 + i))).toBeTruthy();
    expect((await lookup(db, p.id)).status).toBe("review");
  }
});

it("a copied page or claim alone gives no link, and changing actions rechecks the payee", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db);
  const card = "https://agent.example.com/.well-known/agent-card.json";
  const s = { id: a.id, fingerprint: "a".repeat(64) };
  const load = (id: string, off: number, hist: number, url: CardTarget) => records(db, id, off, Date.now(), hist, url);
  const at = (n: number) => new Date(Date.now() - 30000 + n * 1000).toISOString();
  const observe = (claim: unknown, n: number) => observeSite(db, { card, at: at(n), claim });
  await observe(s, 0);
  const signLink = async (operation: "link" | "unlink") => {
    const site = (await load(a.id, 0, 0, card)).site!;
    const message: Message = {
      protocol: 1,
      kind: "website",
      operation,
      id: a.id,
      card,
      version: site.version + 1,
      observation: site.observation,
      effective: new Date().toISOString(),
    };
    return { message, signature: sig(a.key, message) };
  };
  const p: AgentProfile = {
    id: "agent.example.com",
    url: card,
    checked_at: new Date().toISOString(),
    page: "https://synthfide.com/agents/a/agent.example.com/",
    identity: { domain_claim: "verified", website_statement: s },
    reliability: { reachable: true },
    continuity: { first_seen: "2020-01-01" },
    transparency: {
      score: 90,
      checks: [
        { id: "schema", status: "pass" },
        { id: "https", status: "pass" },
      ],
    },
    payees: [],
  };
  const check = (agent = a.id, action: "connect" | "pay" | "share_data" = "connect", profile = p) =>
    identityCheck(reader(profile), { agent, website: profile.url, action }, "en", load);
  expect((await check()).association).toBe("website_only");
  const old = await signLink("link");
  expect(await statement(db, { ...old, signature: "a".repeat(86) })).toBe(false);
  expect(await statement(db, old)).toBe(true);
  expect((await check(b.id)).status).toBe("mismatch");
  expect((await check(a.id, "connect", { ...p, url: card.replace("agent.", "copy.") })).profile).toBeNull();
  expect((await check(a.id, "connect", { ...p, identity: { domain_claim: "verified" } })).profile).toBeNull();
  const answer = await check();
  expect(answer.status).toBe("review");
  expect(answer.profile).toBe(p.page);
  expect(decide(answer.evidence, "failed")).toBe("mismatch");
  expect(decide(answer.evidence, "key_only")).toBe("review");
  expect(decide(answer.evidence, "confirmed")).toBe("no_known_issue");
  expect(decide((await check(a.id, "pay")).evidence, "confirmed")).toBe("review");
  expect((await check(a.id, "share_data")).action).toBe("share_data");
  expect(decide((await lookup(db, a.id)).evidence, "confirmed")).toBe("review");
  const oneSided = {
    ...p,
    identity: { domain_claim: "verified", website_statement: { ...s, fingerprint: "b".repeat(64) } },
  };
  const website = (profile: AgentProfile) =>
    websiteResult({ id: profile.id, p: profile, gone: false }, { agent: profile.url }, "en", "", (query, lang) =>
      identityCheck(reader(profile), query, lang, load),
    );
  expect(await website(oneSided)).not.toHaveProperty("records");
  expect(await website(p)).toMatchObject({ number: a.id, status: "review", records: { total: 0 } });
  const stale = { ...p, checked_at: "2000-01-01T00:00:00Z" };
  expect(await website(stale)).not.toHaveProperty("records");
  expect(await statement(db, await signLink("unlink"))).toBe(true);
  expect(await statement(db, old)).toBe(false);
  expect(await website(p)).not.toHaveProperty("records");
  const second = await signLink("link");
  expect(await statement(db, second)).toBe(true);
  await observe({ ...s, fingerprint: "b".repeat(64) }, 1);
  expect(await website(p)).not.toHaveProperty("records");
  await observe(s, 2);
  expect(await statement(db, second)).toBe(false);
  expect(await website(p)).not.toHaveProperty("records");
  const closed = (await check()).records!.periods;
  expect(closed).toHaveLength(2);
  expect(closed.every((r) => r.ended_at && r.started_at)).toBe(true);
  expect(await statement(db, await signLink("link"))).toBe(true);
  await observe({ id: b.id, fingerprint: "b".repeat(64) }, 3);
  expect(await check()).toMatchObject({
    status: "mismatch",
    association: "other_number",
    observed_claim: false,
    profile: null,
  });
  expect((await check()).explanation.join(" ")).toContain("different number");
  const missing = await identityCheck(reader(), { agent: a.id, website: "agent.example.com" }, "zh", load);
  expect(missing.status).toBe("mismatch");
  expect(missing.explanation.join("")).toContain("网站记录中的编号与填写的不同");
  expect(await website(p)).toMatchObject({ status: "mismatch", association: "other_number", reach: null });
  expect(await website(p)).not.toHaveProperty("records");
  expect((await check(b.id)).status).toBe("mismatch");
  await observe(s, 4);
  expect(await website(p)).not.toHaveProperty("records");
  await observe(null, 5);
  await observe(s, 6);
  expect(await website(p)).not.toHaveProperty("records");
});

it("a public receipt gives no anonymous consent and a separately consented report stores no join fields", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    e = both(a, b);
  await recordReceipt(db, e, today);
  const keys = { current: "k".repeat(40), source: "s".repeat(40) };
  const env = {
    OUTCOMES: db,
    OUTCOME_SECRET: keys.current,
    OUTCOME_SOURCE_SECRET: keys.source,
    OUTCOME_LIMITER: { limit: async () => ({ success: true }) },
  };
  await expect(issue(keys, "agent:" + a.id)).rejects.toThrow();
  const ticket = await issue(keys, "agent:example.com", Date.now() - 60_000);
  const post = (agreed: boolean) =>
    handle(
      new Request("https://w.example/outcome?via=direct&m=prompt", {
        method: "POST",
        body: JSON.stringify({
          ticket,
          public: true,
          identity: a.id,
          receipt: e,
          campaign: "link-id",
          share: "share-id",
          user_agreed: agreed,
          outcome: "worked",
        }),
      }),
      env,
    );
  expect((await post(false)).status).toBe(400);
  expect((await post(true)).status).toBe(201);
  const reports = db.raw.prepare("SELECT * FROM outcomes").all();
  expect(reports).toHaveLength(1);
  const saved = JSON.stringify(reports);
  for (const secret of [a.id, b.id, e.message.cooperation, "link-id", "share-id", "prompt", "direct"])
    expect(saved).not.toContain(secret);
});

it("rejects a receipt if a key is disabled between verification and the write", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db);
  const prepare = db.prepare;
  db.prepare = (sql) => {
    if (sql.startsWith("INSERT INTO sf_receipts"))
      db.raw.prepare("UPDATE sf_identities SET stopped_at=? WHERE id=?").run(today.toISOString(), b.id);
    return prepare(sql);
  };
  expect(await recordReceipt(db, both(a, b), today)).toBeNull();
  expect((await read(db, a.id)).total).toBe(0);
});

it("HTTP, npm and remote MCP agree, without sending or logging a caller or issuing a report ticket", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    caller = pair();
  await recordReceipt(db, both(a, b), today);
  const env = {
    OUTCOMES: db,
    OUTCOME_SECRET: "k".repeat(40),
    OUTCOME_SOURCE_SECRET: "s".repeat(40),
    OUTCOME_LIMITER: { limit: async () => ({ success: true }) },
  };
  const waitUntil = vi.fn(),
    ctx = { waitUntil },
    log = vi.spyOn(console, "log"),
    err = vi.spyOn(console, "error");
  const q = { agent: a.id, action: "pay" as const, lang: "zh" as const };
  const signals = JSON.stringify(_signals()),
    changes = db.raw.prepare("select total_changes() n").get();
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => handle(new Request(url, init), env, ctx));
  vi.stubGlobal("fetch", fetcher);
  try {
    await expect(remoteLookup({ ...q, caller: caller.id } as any, "zh")).rejects.toThrow();
    const http = await remoteLookup(q, "zh");
    expect(fetcher.mock.calls[0][0]).toBe("https://mcp.synthfide.com/agent");
    expect(fetcher.mock.calls[0][1]?.method).toBe("POST");
    const rpc = await handle(
      new Request("https://w.example/mcp", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          accept: "application/json, text/event-stream",
          "user-agent": "Codex " + caller.id,
        },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 1,
          method: "tools/call",
          params: { name: "check_agent", arguments: q },
        }),
      }),
      env,
      ctx,
    );
    const data = ((await rpc.json()) as any).result.structuredContent;
    expect(data).toEqual(http);
    expect(data.records.total).toBe(1);
    expect(data.report).toBeUndefined();
    expect(waitUntil).not.toHaveBeenCalled();
    expect(JSON.stringify(_signals())).toBe(signals);
    expect(db.raw.prepare("select total_changes() n").get()).toEqual(changes);
    expect(JSON.stringify([fetcher.mock.calls, log.mock.calls, err.mock.calls, data])).not.toContain(caller.id);
    expect((await fetcher("https://w.example/agent?agent=" + a.id + "&confirmation=confirmed")).status).toBe(400);
    expect(
      (
        await fetcher("https://w.example/outcome", {
          method: "POST",
          body: JSON.stringify({ public: true, identity: caller.id }),
        })
      ).status,
    ).toBe(400);
  } finally {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  }
});

it("only the live stop credential can replace itself; older powers never return", async () => {
  const db = sqlite(),
    a = await create(db),
    next = pair();
  const replace = (old: Agent, key: Agent) => {
    const message: Message = { kind: "replace_stop", protocol: 1, id: a.id, oldStop: old.id, newStop: key.id };
    return { message, stopSignature: sig(old.key, message), replacementSignature: sig(key.key, message) };
  };
  const r = replace(a.backup, next);
  expect(await statement(db, { ...r, stopSignature: sig(a.key, r.message) })).toBe(false);
  expect(await statement(db, replace(a.backup, a))).toBe(false);
  expect(await statement(db, r)).toBe(true);
  expect(await statement(db, r)).toBe(false);
  expect(await statement(db, replace(next, a.backup))).toBe(false);
  const message: Message = { protocol: 1, kind: "stop", id: a.id };
  expect(await statement(db, { message, stopSignature: sig(a.backup.key, message) })).toBe(false);
  expect(await statement(db, { message, stopSignature: sig(next.key, message) })).toBe(true);
  expect(await statement(db, replace(next, pair()))).toBe(false);
  expect((await read(db, a.id)).statements.map((r) => r.message.kind)).toEqual(["stop", "replace_stop", "publish"]);
});

it("pages statements in one batch with independent current authority", async () => {
  const db = sqlite(),
    a = await create(db);
  let old = a.backup;
  for (let i = 0; i < 21; i++) {
    const next = pair(),
      message: Message = { kind: "replace_stop", protocol: 1, id: a.id, oldStop: old.id, newStop: next.id };
    expect(
      await statement(db, {
        message,
        stopSignature: sig(old.key, message),
        replacementSignature: sig(next.key, message),
      }),
    ).toBe(true);
    old = next;
  }
  const before = db.calls,
    page = await read(db, a.id);
  expect(db.calls - before).toBe(1);
  expect(page.statements).toHaveLength(20);
  const last = await records(db, a.id, 0, +today, page.next_statement_offset!);
  expect(last.statements).toHaveLength(2);
  expect(last.identity?.recovery).toBe(old.id);
  expect(last.revision).toEqual(page.revision);
});

it("refuses a false first signature before approval, and recovers both key changes after a lost reply", async () => {
  const root = testDir("sf-lost-"),
    db = sqlite();
  try {
    const owner = {
      approve: vi.fn(async () => true),
      password: async (recovery: boolean) => (recovery ? "recovery-only" : "signing-only"),
    };
    const a = local(root, "agent", owner),
      backup = join(root, "stop"),
      second = join(root, "new");
    const { id } = await a.init(backup),
      b = pair();
    const post = async (_: string, value: object) => {
      expect(await statement(db, value)).toBe(true);
    };
    await a.publish(backup, post);
    const m = draft(id, b.id, "software", "delivered", "accepted", "private");
    owner.approve.mockClear();
    await expect(a.sign({ message: m, clientSignature: sig(pair().key, m) }, id)).rejects.toThrow();
    expect(owner.approve).not.toHaveBeenCalled();
    const lost = async (path: string, value: object) => {
      await post(path, value);
      throw Error("lost");
    };
    await expect(a.rotate(id, backup, lost)).rejects.toThrow("lost");
    expect(() => a.current()).toThrow();
    await expect(a.sign(m, id)).rejects.toThrow();
    const row = (await read(db, id)).identity!;
    await a.sync(row.signing, row.recovery);
    expect(a.current()).toBe(row.signing);
    owner.approve.mockClear();
    await expect(a.sign(m, a.current())).rejects.toThrow("私密收据");
    expect(owner.approve).not.toHaveBeenCalled();
    const client = local(root, "other", owner);
    const other = await client.init(join(root, "client.stop"));
    const reversed = draft(other.id, id, "software", "delivered", "accepted", "private");
    const partial = await client.sign(reversed, other.id);
    await expect(a.sign(partial, a.current())).rejects.toThrow("私密收据");
    await expect(client.sign(reversed, other.id, row.signing)).rejects.toThrow("私密收据");
    await expect(a.replaceStop(backup, second, lost)).rejects.toThrow("lost");
    const next = (await read(db, id)).identity!;
    await a.sync(next.signing, next.recovery);
    expect(a.info().stopKey).not.toBe(row.recovery);
    await disable(second, owner, post);
    expect((await read(db, id)).identity?.stopped_at).toBeTruthy();
  } finally {
    db.raw.close();
  }
});

it("rejects secrets in allowed fields before local, HTTP and hosted tool lookups", async () => {
  const id = pair().id,
    db = sqlite();
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  try {
    for (const fields of [
      { website: "https://a.com/?x=1" },
      { website: "https://name:pw@a.com" },
      { website: "https://127.0.0.1" },
      { website: "https://example.com/access-token/EXAMPLE" },
      { website: "https://example.com/reset-password/EXAMPLE" },
      { website: "https://example.com/api" },
      { website: "example.com/sse" },
      { website: "example.com/mcp?utm_source=public" },
      { website: "https://a.example/Team/Agent.json" },
      { website: "https://example.com/agent.json/" },
      { website: "example.com/arbitrary/abc.json" },
      { expected_payee: "a".repeat(32) },
      { expected_payee: "z".repeat(44) },
      { network: "solana:" + "a".repeat(32), expected_payee: "a".repeat(32) },
      { website: "a.com/%64id%3Akey" },
      { website: id },
      { network: id },
      { expected_payee: id },
      { expected_payee: "abc?login" },
      { expected_payee: "0xab" },
      { network: "eip155:bad" },
      { network: "did:foo" },
      { confirmation: "confirmed" },
      { action: id },
      { network: "solana:" + "a".repeat(32), expected_payee: "0x" + "1".repeat(40) },
    ]) {
      const q = { agent: id, action: "pay", ...fields };
      await expect(remoteLookup(q as any, "zh")).rejects.toThrow();
      const http = await handle(new Request("https://w.example/agent", { method: "POST", body: JSON.stringify(q) }), {
        OUTCOMES: db,
      });
      expect(http.status).toBe(400);
      const rpc = await handle(
        new Request("https://w.example/mcp", {
          method: "POST",
          headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
          body: JSON.stringify({
            jsonrpc: "2.0",
            id: 1,
            method: "tools/call",
            params: { name: "check_agent", arguments: q },
          }),
        }),
        { OUTCOMES: db },
      );
      const out = (await rpc.json()) as any;
      expect(out.error || out.result.isError).toBeTruthy();
    }
    expect(fetcher).not.toHaveBeenCalled();
    expect(db.calls).toBe(0);
  } finally {
    vi.unstubAllGlobals();
    db.raw.close();
  }
});

it("matches server reasons for CLI verify in Chinese, even on a bad reply", async () => {
  const db = sqlite(),
    a = await create(db),
    m = question(a.id, "a.example.com", "pay");
  const root = testDir("sf-verify-");
  const input = join(root, "question"),
    output = join(root, "answer");
  writeFileSync(input, JSON.stringify(m));
  const base = await identityCheck(reader(), { agent: a.id, action: "pay" }, "zh", (n) => read(db, n));
  const mock = "globalThis.fetch=async()=>Response.json(" + JSON.stringify(base) + ")";
  for (const confirmation of ["failed", "key_only"] as const) {
    writeFileSync(
      output,
      JSON.stringify(confirmation === "failed" ? {} : respond(m, a.key, a.id, m.address, m.purpose)),
    );
    const expected = await identityCheck(reader(), { agent: a.id, action: "pay", confirmation }, "zh", (n) =>
      read(db, n),
    );
    const r = spawnSync(
      process.execPath,
      [
        "--import",
        "data:text/javascript," + encodeURIComponent(mock),
        fileURLToPath(built("identity-cli.js")),
        "verify",
        input,
        output,
        "--lang",
        "zh",
        "--json",
      ],
      { encoding: "utf8" },
    );
    expect(JSON.parse(r.stdout)).toMatchObject({
      reasons: expected.reasons,
      status: expected.status,
      next: expected.next,
      explanation: expected.explanation,
    });
  }
});

it("serializes receipt forks, signing changes and stops on independent SQLite connections", async () => {
  const root = testDir("sf-race-"),
    file = join(root, "data.db"),
    db = sqlite(file);
  db.raw.exec("PRAGMA journal_mode=WAL");
  const module = built("records.js").href;
  async function race(inputs: object[]) {
    const barrier = new SharedArrayBuffer(4);
    const workers = inputs.map(
      (input) =>
        new Worker(
          `
      const {workerData:d,parentPort}=require("node:worker_threads");
      const {DatabaseSync}=require("node:sqlite");
      const raw=new DatabaseSync(d.file);
      raw.exec("PRAGMA busy_timeout=5000");
      const gate=new Int32Array(d.barrier);
      const db={prepare(sql){return {bind(...args){return {
        first:async()=>raw.prepare(sql).get(...args),
        run:async()=>{
          if(Atomics.add(gate,0,1)===0) Atomics.wait(gate,0,1,5000); else Atomics.notify(gate,0);
          return {meta:raw.prepare(sql).run(...args)};
        }
      }}}}};
      import(d.module).then(async m=>{
        const write=d.input.message.kind==="receipt"?m.recordReceipt:m.statement;
        const result=await write(db,d.input);
        raw.close();
        parentPort.postMessage(!!result);
      });
    `,
          { eval: true, workerData: { module, file, barrier, input } },
        ),
    );
    const results = await Promise.all(
      workers.map((w) => new Promise<boolean>((resolve, reject) => w.once("message", resolve).once("error", reject))),
    );
    expect(new Int32Array(barrier)[0]).toBe(2);
    return results;
  }
  try {
    const a = await create(db),
      b = await create(db),
      first = both(a, b);
    await recordReceipt(db, first);
    const forks = ["accepted", "rejected"].map((x) => both(a, b, revise(first, "delivered", x)));
    expect((await race(forks)).filter(Boolean)).toHaveLength(1);
    function rotate(old: Agent, next: Agent) {
      const message: Message = { kind: "rotate", protocol: 1, id: a.id, oldKey: old.id, newKey: next.id };
      return {
        message,
        signature: sig(old.key, message),
        newSignature: sig(next.key, message),
        stopSignature: sig(a.backup.key, message),
      };
    }
    const key = pair(),
      late = both(a, b);
    const [changed, saved] = await race([rotate(a, key), late]);
    expect(changed).toBe(true);
    expect((await read(db, a.id)).total).toBe(saved ? 2 : 1);
    expect(await recordReceipt(db, both(a, b))).toBeNull();
    const message: Message = { kind: "stop", protocol: 1, id: a.id };
    const [disabled] = await race([{ message, stopSignature: sig(a.backup.key, message) }, rotate(key, pair())]);
    expect(disabled).toBe(true);
    expect((await read(db, a.id)).identity?.stopped_at).toBeTruthy();
  } finally {
    db.raw.close();
  }
});

it("a terminal driver with a wrong password cannot publish, sign, upload, rotate or stop", () => {
  const r = spawnSync(process.execPath, [fileURLToPath(new URL("./terminal-driver.mjs", import.meta.url))], {
    encoding: "utf8",
    timeout: 20000,
  });
  expect(r.stderr).toBe("");
  expect(r.status).toBe(0);
  expect(r.stdout).toContain("denied 6");
});

it("POST, malformed bodies and database errors leave the number out of logs and usage", async () => {
  const db = sqlite(),
    a = await create(db),
    ip = "192.0.2.123";
  const log = vi.spyOn(console, "error").mockImplementation(() => {}),
    ctx = { waitUntil: vi.fn() };
  const baseline = JSON.stringify(_signals());
  const query = (body: string) =>
    handle(
      new Request("https://w.example/agent", { method: "POST", body, headers: { "cf-connecting-ip": ip } }),
      { OUTCOMES: db },
      ctx,
    );
  try {
    expect(
      (await handle(new Request("https://w.example/agent?agent=" + encodeURIComponent(a.id)), { OUTCOMES: db })).status,
    ).toBe(400);
    expect((await query('{"agent":"' + a.id + '","agent":"' + a.id + '"}')).status).toBe(400);
    expect((await query('{"agent":"' + a.id)).status).toBe(400);
    const q = JSON.stringify({ agent: a.id, confirmation: "failed", lang: "zh" });
    const r = await query(q);
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(await r.json()).toMatchObject({ status: "mismatch", next: "信息对不上，先停下来。" });
    expect(JSON.stringify(_signals())).toBe(baseline);
    const response = await handle(
      new Request("https://w.example/agent", { method: "POST", body: q, headers: { "cf-connecting-ip": ip } }),
      { OUTCOMES: db, BURST_LIMITER: { limit: async () => ({ success: false }) } },
      ctx,
    );
    expect(response.status).toBe(429);
    expect(await response.text()).not.toContain(a.id);
    expect(JSON.stringify(_signals())).not.toMatch(new RegExp(ip + "|" + a.id));
    const limited = JSON.stringify(_signals());
    db.batch = async () => {
      throw Error(ip + " " + a.id);
    };
    const failed = await query(JSON.stringify({ agent: a.id }));
    const result = await failed.json();
    expect(result).toMatchObject({ status: "unknown", records: null });
    expect(JSON.stringify(result)).not.toContain(ip);
    expect(log.mock.calls).toHaveLength(0);
    expect(ctx.waitUntil).not.toHaveBeenCalled();
    expect(JSON.stringify(_signals())).toBe(limited);
  } finally {
    log.mockRestore();
    db.raw.close();
  }
});

it("asks for a retry in both languages when a website write is refused", async () => {
  const db = sqlite(),
    a = await create(db),
    at = new Date().toISOString();
  try {
    await observeSite(db, { card: rootCard, at, claim: declaration(a.id) });
    const site = (await loadCards(db)(a.id, 0, 0, rootCard)).site!;
    const message: Message = {
      kind: "website",
      operation: "link",
      protocol: 1,
      id: a.id,
      card: rootCard,
      observation: site.observation,
      version: 1,
      effective: at,
    };
    const post = () =>
      handle(
        new Request("https://test.example/identity", {
          method: "POST",
          body: JSON.stringify({ message, signature: sig(a.key, message) }),
        }),
        { OUTCOMES: db },
      );
    db.raw.exec("CREATE TRIGGER refuse BEFORE INSERT ON sf_links BEGIN SELECT RAISE(ABORT,'internal'); END");
    const refused = await post();
    expect(refused.status).toBe(503);
    expect(await refused.json()).toEqual({ error: "Try again in a minute. / 请一分钟后重试。" });
    db.raw.exec("DROP TRIGGER refuse");
    expect((await post()).status).toBe(201);
    expect(await activeLink(db, { id: a.id, hash: cardHash(rootCard) })).toEqual({
      link: { observation: site.observation, version: 1 },
    });
  } finally {
    db.raw.close();
  }
});

function usesLinkIndex(detail: string) {
  const words = detail.toLowerCase().split(/\W+/);
  return ["search", "sf_active_link_hash", "id", "card_hash"].every((word) => words.includes(word));
}

it("recognizes indexed searches across plan formats and rejects scans and unrelated indexes", () => {
  expect(
    usesLinkIndex("SEARCH TABLE sf_links AS l USING COVERING INDEX sf_active_link_hash (card_hash=? AND id=?)"),
  ).toBe(true);
  expect(usesLinkIndex("SCAN l USING INDEX sf_active_link_hash")).toBe(false);
  expect(usesLinkIndex("SEARCH l USING INDEX sf_active_link_hash (id=?)")).toBe(false);
  expect(usesLinkIndex("SEARCH l USING INDEX sf_link_owner (id=?)")).toBe(false);
});

it("looks up the last of 20,001 links and a missing address in one indexed query each", async () => {
  const db = sqlite(),
    { id } = pair(),
    at = new Date().toISOString();
  try {
    const site = db.raw.prepare("INSERT INTO sf_sites(card,declared,observed_at,observation) VALUES(?,?,?,?)");
    const link = db.raw.prepare(
      "INSERT INTO sf_links(card,version,id,signing,started_at,statement,card_hash) VALUES(?,1,?,?,?,'{}',?)",
    );
    const address = (i: number) => "https://example.com/" + String(i).padStart(5, "0");
    db.raw.exec("BEGIN");
    for (let i = 0; i <= 20000; i++) {
      const card = address(i);
      site.run(card, id, at, String(i).padStart(64, "0"));
      link.run(card, id, id, at, cardHash(card));
    }
    db.raw.exec("COMMIT");
    const prepare = vi.spyOn(db, "prepare");
    for (const i of [20000, 20001]) {
      const hash = cardHash(address(i)),
        before = db.calls;
      const res = await handle(
        new Request("https://test.example/identity/links", {
          method: "POST",
          body: JSON.stringify({ id, hash }),
        }),
        { OUTCOMES: db },
      );
      expect(res.status).toBe(200);
      expect(await res.json()).toEqual({
        link: i === 20000 ? { observation: String(i).padStart(64, "0"), version: 1 } : null,
      });
      expect(db.calls - before).toBe(1);
      const sql = prepare.mock.lastCall![0];
      const plan = db.raw.prepare("EXPLAIN QUERY PLAN " + sql).all(id, hash, at);
      expect(plan.some((r) => usesLinkIndex(String(r.detail)))).toBe(true);
    }
  } finally {
    db.raw.close();
  }
});

it("uses the original address from the upgrade and checks the current owner, version and end date", async () => {
  const db = sqlite(),
    { id } = pair(),
    card = "https://example.com/Team/Agent.json/",
    at = new Date().toISOString();
  const hash = "8e47db29a9d4fbb1d2024f61a707c571b960ef494cffbd61c80f63d47b0edbf9";
  try {
    const observation = "f".repeat(64);
    db.raw
      .prepare("INSERT INTO sf_sites(card,declared,observed_at,observation) VALUES(?,?,?,?)")
      .run(card, id, at, observation);
    db.raw
      .prepare("INSERT INTO sf_links(card,version,id,signing,started_at,statement,card_hash) VALUES(?,1,?,?,?,'{}',?)")
      .run(card, id, id, at, hash);
    const find = (address = card) => activeLink(db, { id, hash: cardHash(address) });
    expect(await find()).toEqual({ link: { observation, version: 1 } });
    expect(await find(card.toLowerCase())).toEqual({ link: null });
    expect(await find(card.slice(0, -1))).toEqual({ link: null });
    db.raw.prepare("UPDATE sf_sites SET declared=?").run(pair().id);
    expect(await find()).toEqual({ link: null });
    db.raw.prepare("UPDATE sf_sites SET declared=?,version=2").run(id);
    expect(await find()).toEqual({ link: null });
    db.raw.exec("UPDATE sf_sites SET version=1");
    db.raw.prepare("UPDATE sf_links SET ended_at=?").run(at);
    expect(await find()).toEqual({ link: null });
  } finally {
    db.raw.close();
  }
});

it("gives older clients bilingual update instructions without reading any links", async () => {
  const db = sqlite(),
    { id } = pair();
  try {
    for (const offset of [0, 20]) {
      const res = await handle(
        new Request("https://test.example/identity/links", {
          method: "POST",
          body: JSON.stringify({ id, offset }),
        }),
        { OUTCOMES: db },
      );
      expect(res.status).toBe(400);
      expect(await res.json()).toEqual({
        error: expect.stringMatching(/Update synthfide-mcp.*original address.*请更新 synthfide-mcp.*完整网址/),
      });
    }
    expect(db.calls).toBe(0);
  } finally {
    db.raw.close();
  }
});

it.each(["https://a.example/Team/Agent.json", "https://example.com/agent.json/"])(
  "refreshes and ends an existing public link without using its old address as a lookup: %s",
  async (card) => {
    const db = sqlite(),
      root = testDir("sf-unlink-");
    const owner = {
      approve: async () => true,
      password: async (stop: boolean) => (stop ? "separate stop password" : "test signing password"),
    };
    const me = local(root, "me", owner),
      stop = join(root, "stop");
    const post = (path: string, body: object) =>
      handle(new Request("https://test.example" + path, { method: "POST", body: JSON.stringify(body) }), {
        OUTCOMES: db,
      });
    try {
      const { id } = await me.init(stop);
      await me.publish(stop, async (path, body) => {
        expect((await post(path, body)).ok).toBe(true);
      });
      const claim = declaration(id),
        observation = "b".repeat(64),
        at = new Date(Date.now() - 10000).toISOString();
      const scan = () => observeSite(db, { card, at: new Date().toISOString(), claim });
      expect(await scan()).toBe(false);
      expect((await post("/agent", { agent: id, website: card })).status).toBe(400);
      expect((await post("/agent", { agent: card })).status).toBe(400);
      expect((await post("/identity/links", { id, offset: 0, card })).status).toBe(400);
      function seed(address: string) {
        db.raw.prepare("INSERT INTO sf_sites VALUES(?,?,?,?,?,0)").run(address, id, claim.fingerprint, at, observation);
        db.raw
          .prepare("INSERT INTO sf_links(card,version,id,signing,started_at,statement,card_hash) VALUES(?,1,?,?,?,?,?)")
          .run(address, id, id, at, "{}", cardHash(address));
      }
      for (let i = 0; i < 20; i++) seed("https://0.example/" + i);
      seed(card);
      expect(await scan()).toBe(true);
      const site = (await loadCards(db)(id, 0, 0, card)).site!;
      expect(site.observed_at > at).toBe(true);
      expect(site.observation).toBe(observation);
      const request = { id, hash: cardHash(card) };
      const reply = await post("/identity/links", request);
      expect(reply.headers.get("cache-control")).toBe("no-store");
      const match = await reply.json();
      expect(match).toEqual({ link: { observation, version: 1 } });
      for (const body of [
        { id },
        { id, offset: 0 },
        { id, hash: "a" },
        { ...request, card },
        { ...request, offset: 0 },
      ])
        expect((await post("/identity/links", body)).status).toBe(400);
      for (const body of [
        { ...request, id: pair().id },
        { id, hash: cardHash(card + "x") },
      ])
        expect(await (await post("/identity/links", body)).json()).toEqual({ link: null });
      const mock = `
      const request=${JSON.stringify(request)};
      globalThis.fetch=async(url,init)=>{
        const q=JSON.parse(init.body);
        if(url.endsWith("/identity"))return Response.json(q);
        if(init.body.includes("https:"))throw Error();
        if(url.endsWith("/agent") && !q.website)return Response.json({records:{identity:{id:q.agent,signing:q.agent}}});
        if(url.endsWith("/identity/links") && q.id===request.id && Object.keys(q).length===2)
          return Response.json(q.hash===request.hash ? ${JSON.stringify(match)} : {link:null});
        throw Error();
      };
      for(const stream of [process.stdin,process.stderr])Object.defineProperty(stream,"isTTY",{value:true});
      process.stdin.setRawMode=()=>{};
      const print=process.stderr.write.bind(process.stderr);
      process.stderr.write=t=>{
        if(/^(Continue|Signing password)/.test(t))
          setImmediate(()=>process.stdin.emit("data",Buffer.from((t.startsWith("Continue")?"y":"test signing password")+"\\r")));
        return print(t);
      };`;
      const run = (url: string, op: string) =>
        spawnSync(
          process.execPath,
          [
            "--import",
            "data:text/javascript," + encodeURIComponent(mock),
            fileURLToPath(built("identity-cli.js")),
            "--home",
            root,
            "--json",
            "website",
            "me",
            url,
            op,
          ],
          { encoding: "utf8", timeout: 5000 },
        );
      for (const [address, op] of [
        [card, "link"],
        [card.replace("Team", "team").replace(/\/$/, ""), "unlink"],
        ["https://example.com/invite/private", "unlink"],
      ]) {
        const denied = run(address, op);
        expect(denied.status).toBe(1);
        expect(denied.stderr).not.toContain("Signing password");
      }
      const output = run(card, "unlink");
      expect(output.status, output.stderr).toBe(0);
      const envelope = JSON.parse(output.stdout);
      expect(envelope.message).toMatchObject({ id, operation: "unlink", card, version: 2, observation });
      const other = await create(db),
        wrong = { ...envelope.message, id: other.id };
      expect(await statement(db, { message: wrong, signature: sig(other.key, wrong) })).toBe(false);
      expect((await post("/identity", envelope)).status).toBe(201);
      expect((await post("/identity", envelope)).status).toBe(409);
      expect((await loadCards(db)(id, 0, 0, card)).periods[0]).toMatchObject({
        ended_at: expect.any(String),
        ending: envelope,
      });
      expect(await scan()).toBe(false);
      expect(await (await post("/identity/links", request)).json()).toEqual({ link: null });
      await expect(me.website(card, id, observation, 3, "link", async () => {})).rejects.toThrow();
    } finally {
      db.raw.close();
    }
  },
);

it("only the authenticated scan can record website observations", async () => {
  const db = sqlite(),
    a = await create(db);
  const card = "https://agent.example.com/.well-known/agent-card.json",
    key = "example-internal-key";
  const send = (authorized: boolean) =>
    handle(
      new Request("https://w.example/agents/internal", {
        method: "POST",
        headers: { authorization: "Bearer " + (authorized ? key : "wrong") },
        body: JSON.stringify({
          action: "observe",
          card,
          at: new Date().toISOString(),
          claim: { id: a.id, fingerprint: "f".repeat(64) },
        }),
      }),
      { OUTCOMES: db, CLAIM_INTERNAL_KEY: key },
    );
  expect((await send(false)).status).toBe(404);
  expect((await records(db, a.id, 0, Date.now(), 0, card)).site).toBeNull();
  expect(await (await send(true)).json()).toEqual({ recorded: true });
  const snapshot = await records(db, a.id, 0, Date.now(), 0, card);
  expect(snapshot.site?.declared).toBe(a.id);
  expect(snapshot.periods).toHaveLength(0);
  db.raw.close();
});

it.each([false, true])(
  "ends links after an observation gap, even with identical content (daily scan %s)",
  async (sweep) => {
    const db = sqlite(),
      a = await create(db);
    const card = "https://agent.example.com/.well-known/agent-card.json",
      claim = { id: a.id, fingerprint: "a".repeat(64) };
    const now = Date.now(),
      first = now - 2 * siteLifetime - 1;
    const observe = (at: number) => observeSite(db, { card, at: new Date(at).toISOString(), claim });
    const load = (t: number) => records(db, a.id, 0, t, 0, card);
    const signLink = async (at: number) => {
      const site = (await load(at)).site!;
      const message: Message = {
        protocol: 1,
        kind: "website",
        operation: "link",
        id: a.id,
        card,
        version: site.version + 1,
        observation: site.observation,
        effective: new Date(at).toISOString(),
      };
      return { message, signature: sig(a.key, message) };
    };
    await observe(first);
    const old = await signLink(first);
    expect(await statement(db, old, new Date(first))).toBe(true);
    await observe(first + siteLifetime);
    expect((await load(now - 1)).site!.observation).toBe(old.message.observation);
    expect((await load(now - 1)).periods[0].ended_at).toBeNull();
    expect((await load(now)).periods[0].ended_at).toBeTruthy();
    const request = { id: a.id, hash: cardHash(card) };
    expect(await activeLink(db, request, now - 1)).toEqual({
      link: { observation: old.message.observation, version: 1 },
    });
    expect(await activeLink(db, request, now)).toEqual({ link: null });
    expect(db.raw.prepare("SELECT ended_at FROM sf_links").get()!.ended_at).toBeNull();
    const response = await handle(
      new Request("https://test.example/identity/links", {
        method: "POST",
        body: JSON.stringify(request),
      }),
      { OUTCOMES: db },
    );
    expect(await response.json()).toEqual({ link: null });
    if (sweep) {
      await expireSites(db, now);
      expect(db.raw.prepare("SELECT ended_at FROM sf_links").get()!.ended_at).toBe(new Date(now - 1).toISOString());
    }
    await observe(now);
    const current = await load(now);
    expect(current.site!.observation).not.toBe(old.message.observation);
    expect(current.periods[0].ended_at).toBe(new Date(now - 1).toISOString());
    const fresh = await signLink(now);
    const replay = { ...fresh.message, observation: old.message.observation };
    expect(await statement(db, { message: replay, signature: sig(a.key, replay) })).toBe(false);
    expect(await statement(db, fresh)).toBe(true);
    expect((await load(now)).periods[0].ended_at).toBeNull();
    db.raw.close();
  },
);

it("unrelated changes leave pages stable and the website history signals older links", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db),
    c = await create(db);
  const original = await read(db, a.id);
  await create(db);
  await recordReceipt(db, both(b, c), today);
  expect((await read(db, a.id)).revision).toEqual(original.revision);
  await recordReceipt(db, both(a, b), today);
  expect((await read(db, a.id)).revision).not.toEqual(original.revision);
  const d = await create(db);
  await recordReceipt(db, both(a, d), today);
  expect((await read(db, a.id)).exclusive_partners).toBe(1);
  await recordReceipt(db, both(d, b), today);
  expect((await read(db, a.id)).exclusive_partners).toBe(0);
  const card = "https://example.com/agent.json";
  for (let i = 1; i <= 21; i++)
    db.raw
      .prepare(
        "INSERT INTO sf_links(card,version,id,signing,started_at,ended_at,statement,card_hash) VALUES(?,?,?,?,?,?,?,?)",
      )
      .run(card, i, a.id, a.id, "a", "b", "{}", cardHash(card));
  const r = await records(db, a.id, 0, +today, 0, card);
  expect(r.older_periods).toBe(true);
  expect(r.periods).toHaveLength(20);
  expect(r.periods[0].version).toBe(21);
  db.raw.close();
});

it.each([{ network: "eip155:1" }, { expected_payee: "0x" + "a".repeat(40) }])(
  "preserves implicit payment checks on both pages with %o",
  async (payment) => {
    const db = sqlite(),
      a = await create(db);
    try {
      const q = { agent: a.id, website: rootCard, ...payment };
      const result = await identityCheck(reader(profileAt(rootCard, a.id)), q, "en", loadCards(db));
      expect(result.action).toBe("pay");
      expect(result.reasons).toContain("network" in payment ? "PAYEE_NOT_GIVEN" : "PAYEE_NETWORK_NOT_GIVEN");
      result.records!.next_offset = 20;
      result.records!.next_statement_offset = 20;
      const commands = lookupView(result, false, q)
        .split("\n")
        .filter((line) => line.startsWith("synthfide-identity "));
      expect(commands).toHaveLength(2);
      for (const command of commands) {
        expect(command).toContain("check " + a.id + " pay --lang en --website " + rootCard);
        expect(command).toContain(
          "network" in payment ? "--network " + payment.network : "--payee " + payment.expected_payee,
        );
      }
      expect(lookupView({ ...result, action: "connect" }, false, q)).not.toContain("synthfide-identity check");
    } finally {
      db.raw.close();
    }
  },
);

it.each(["zh", "en"] as const)("prints runnable independent next pages for the original check in %s", async (lang) => {
  const db = sqlite(),
    a = await create(db),
    payee = "0x" + "a".repeat(40);
  try {
    const base = await lookup(db, a.id);
    const mock = `globalThis.fetch=async(url,init)=>{
      const q=JSON.parse(init.body), result=${JSON.stringify(base)};
      result.action=q.action;
      result.records.next_offset=q.offset===20?40:null;
      result.records.next_statement_offset=q.statement_offset===40?60:null;
      return Response.json(result);
    }`;
    const run = (...args: string[]) =>
      spawnSync(
        process.execPath,
        [
          "--import",
          "data:text/javascript," + encodeURIComponent(mock),
          fileURLToPath(built("identity-cli.js")),
          ...args,
        ],
        { encoding: "utf8" },
      );
    const args = [
      "check",
      a.id,
      "pay",
      "--lang",
      lang,
      "--website",
      otherCard,
      "--payee",
      payee,
      "--network",
      "eip155:1",
      "--confirmation",
      "failed",
    ];
    const result = run(...args, "--offset", "20", "--statement-offset", "40");
    expect(result.status).toBe(1);
    expect(result.stdout).toContain(lang === "zh" ? "还有收据" : "More receipts");
    expect(result.stdout).toContain(lang === "zh" ? "还有编号变更" : "More number changes");
    const commands = result.stdout.split(/\r?\n/).filter((x) => x.startsWith("synthfide-identity "));
    expect(commands).toEqual(
      ["40 --statement-offset 40", "20 --statement-offset 60"].map(
        (s) => "synthfide-identity " + args.join(" ") + " --offset " + s,
      ),
    );
    for (const cmd of commands) {
      const next = run(...cmd.split(" ").slice(1));
      expect(next.status).toBe(1);
      expect(next.stdout.match(/synthfide-identity check/g)).toHaveLength(1);
      expect(next.stdout).toContain("--offset 40 --statement-offset 60");
    }
    const last = run(...args, "--offset", "40", "--statement-offset", "60");
    expect(last.stdout).not.toContain("synthfide-identity");
    expect(last.stdout).toContain(lang === "zh" ? "本次确认失败" : "Confirmation failed");
  } finally {
    db.raw.close();
  }
});

it("keeps a reported failure through valid forwarded signatures, damaged files and fresh results", async () => {
  const db = sqlite(),
    a = await create(db),
    m = question(a.id, "a.example.com", "connect");
  const root = testDir("sf-failed-");
  try {
    const input = join(root, "question"),
      output = join(root, "answer");
    writeFileSync(input, JSON.stringify(m));
    const base = await identityCheck(reader(), { agent: a.id, action: "connect" }, "zh", (n) => read(db, n));
    const mock = "globalThis.fetch=async()=>Response.json(" + JSON.stringify(base) + ")";
    const call = (...args: string[]) =>
      spawnSync(
        process.execPath,
        [
          "--import",
          "data:text/javascript," + encodeURIComponent(mock),
          fileURLToPath(built("identity-cli.js")),
          "--lang",
          "zh",
          ...args,
        ],
        { encoding: "utf8" },
      );
    for (const good of [true, false]) {
      writeFileSync(output, good ? JSON.stringify(respond(m, a.key, a.id, m.address, m.purpose)) : "{");
      const r = call("verify", input, output, "--json", ...(good ? ["--confirmation", "failed"] : []));
      expect(r.status).toBe(1);
      expect(JSON.parse(r.stdout)).toMatchObject({
        status: "mismatch",
        proof: "failed",
        reasons: expect.arrayContaining(["FAILED"]),
      });
    }
    expect(conclusion(base.evidence, "confirmed", ["FAILED", "UNAVAILABLE"], "zh").status).toBe("mismatch");
    const failedWithoutRecords = spawnSync(
      process.execPath,
      [
        "--import",
        "data:text/javascript,globalThis.fetch%3Dasync()%3D%3E%7Bthrow%20Error()%7D",
        fileURLToPath(built("identity-cli.js")),
        "--lang",
        "zh",
        "--json",
        "check",
        a.id,
        "connect",
        "--confirmation",
        "failed",
      ],
      { encoding: "utf8" },
    );
    expect(JSON.parse(failedWithoutRecords.stdout)).toMatchObject({ status: "mismatch", reasons: ["FAILED"] });
    const readable = call("check", a.id, "connect");
    expect(readable.stdout).toContain("对方编号");
    expect(readable.stdout).not.toMatch(/evidence|signing|protocol|reasons/);
  } finally {
    db.raw.close();
  }
});

it.each(["/agent", "/mcp"])("keeps conflicting website records separate through %s", async (path) => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db);
  const host = "cards-" + path.slice(1) + ".example.com",
    root = "https://" + host + "/";
  const current = { ...profileAt(root, a.id), id: host };
  const unresolved = "unresolved-" + host;
  vi.stubGlobal("fetch", async (url: string) =>
    new URL(url).pathname.endsWith("/" + host + ".json") ? Response.json(current) : new Response(null, { status: 404 }),
  );
  try {
    for (const domain of [host, unresolved]) {
      const origin = "https://" + domain + "/";
      expect(
        await observeSite(db, {
          card: origin,
          at: new Date(Date.now() - 5000).toISOString(),
          claim: declaration(b.id),
        }),
      ).toBe(true);
      expect(
        await observeSite(db, {
          card: origin + ".well-known/agent.json",
          at: new Date().toISOString(),
          claim: declaration(a.id),
        }),
      ).toBe(true);
    }
    db.raw.exec("PRAGMA query_only=ON");
    for (const website of [root, host, unresolved])
      for (const agent of [a.id, b.id]) {
        const q = { agent, website, lang: "en" };
        const body =
          path === "/agent"
            ? q
            : { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "check_agent", arguments: q } };
        const reply = await handle(
          new Request("https://w.example" + path, {
            method: "POST",
            body: JSON.stringify(body),
            headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
          }),
          { OUTCOMES: db },
        );
        const data = (await reply.json()) as any;
        const result = path === "/agent" ? data : data.result.structuredContent;
        expect(result).toMatchObject({
          status: "mismatch",
          observed_claim: false,
          profile: null,
          records: {
            site: website === unresolved ? null : { card: root, declared: b.id },
            site_conflict: website === unresolved,
            periods: [],
          },
        });
        expect(result.explanation).toContain(
          "The website records show different numbers. Stop and check with the owner.",
        );
        expect(result.reasons).not.toContain("UNAVAILABLE");
      }
  } finally {
    vi.unstubAllGlobals();
    db.raw.close();
  }
});

it("reads the current declaration and history with database writes disabled across HTTP and MCP", async () => {
  const db = sqlite(),
    a = await create(db),
    b = await create(db);
  const card = "https://example.com/.well-known/agent-card.json";
  const env = { OUTCOMES: db };
  const ctx = { waitUntil: vi.fn() };
  const signals = JSON.stringify(_signals());
  try {
    await observeSite(db, { card, at: new Date().toISOString(), claim: { id: b.id, fingerprint: "b".repeat(64) } });
    db.raw.exec("PRAGMA query_only=ON");
    expect(() => db.raw.exec("UPDATE sf_sites SET version=version+1")).toThrow();
    const r = await records(db, a.id, 0, Date.now(), 0, { domain: "https://example.com" });
    expect(r.site?.declared).toBe(b.id);
    expect((await records(db, a.id, 0, Date.now(), 0, "https://example.com/")).site).toBeNull();
    for (const path of ["/agent", "/mcp"]) {
      const q = { agent: a.id, lang: "zh", confirmation: "failed" };
      const body =
        path === "/agent"
          ? q
          : { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "check_agent", arguments: q } };
      const response = await handle(
        new Request("https://w.example" + path, {
          method: "POST",
          body: JSON.stringify(body),
          headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
        }),
        env,
        ctx,
      );
      const data = (await response.json()) as any;
      expect(path === "/agent" ? data : data.result.structuredContent).toMatchObject({
        status: "mismatch",
        records: { identity: { id: a.id }, statements: [{ message: { kind: "publish" } }] },
      });
    }
    expect(ctx.waitUntil).not.toHaveBeenCalled();
    expect(JSON.stringify(_signals())).toBe(signals);
  } finally {
    db.raw.close();
  }
});
