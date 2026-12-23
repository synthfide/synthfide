// Which contact addresses may be shown: the same answer as agents/reach.py on every shared case.
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { unsafeReason } from "../src/reach.js";

describe("contact addresses", () => {
  const vectors: [string, string | null][] = JSON.parse(readFileSync(new URL("../../agents/tests/reach_vectors.json", import.meta.url), "utf8"));
  it("matches the site build on every shared case", () => {
    expect(vectors.length).toBeGreaterThan(2000);
    for (const [url, want] of vectors) expect(unsafeReason(url), url).toBe(want);
  });
});

import { createHash } from "node:crypto";
import { canonicalCard, type AgentProfile } from "../src/agents.js";
import { agentResult, findAgent } from "../src/agentcheck.js";
import { connectPrompt, reachOf } from "../src/reach.js";

const sha = (s: string) => createHash("sha256").update(s, "utf8").digest("hex");

describe("canonical card address", () => {
  it("hashes like the site build", () => {
    const v: [string, string | null, string | null][] = JSON.parse(readFileSync(new URL("../../agents/tests/canon_vectors.json", import.meta.url), "utf8"));
    for (const [url, hash] of v) { const c = canonicalCard(url); expect(c ? sha(c) : null, url).toBe(hash); }
  });
});

const NOW = Date.parse("2026-12-17T12:00:00Z");
const CARD = "https://agent.example.com/.well-known/agent-card.json";
const H = sha(CARD), CODE = H.slice(0, 16);
const prof = (o: Partial<AgentProfile> = {}): AgentProfile => ({
  id: "agent.example.com", url: CARD, name: "Example", checked_at: "2026-12-17T03:00:00Z", page: "https://synthfide.com/agents/a/agent.example.com/",
  identity: { domain_claim: "verified", card_signature: "verified" }, continuity: { first_seen: "2026-09-01", changes_30d: 0, last_change: {} },
  reliability: { reachable: true }, reputation: { verified_payments: null },
  transparency: { score: 90, checks: [{ id: "schema", status: "pass" }, { id: "https", status: "pass" }] }, payees: [],
  endpoints: [{ url: "https://agent.example.com/a2a", host: "agent.example.com", same_site: true, protocol: "JSONRPC", protocol_version: "1.0", tenant: null }],
  endpoints_hidden: { private: 1, unusable: 0 }, key: CODE, url_hash: H, ...o,
});
const reader = (p: AgentProfile | null, keys: Record<string, string> = { [CODE]: "agent.example.com" }) =>
  ({ agent: async (id: string) => (p && p.id === id ? p : null), agentKey: async (k: string) => keys[k] ?? null });

describe("how to reach it", () => {
  it("returns the addresses and a note with only the lookup code and our addresses", async () => {
    const f = await findAgent(reader(prof()), "agent.example.com");
    const r = agentResult(f!, { agent: "agent.example.com" }, "en", "d", NOW);
    expect(r.data.status).toBe("review");
    expect(r.data.next).toContain("ask");
    expect(r.data.reach!.items.map((x) => x.url)).toEqual(["https://agent.example.com/a2a"]);
    expect(r.data.reach!.hidden).toEqual({ private: 1, unusable: 0 });
    expect(r.data.connect_prompt).toContain(`synthfide:${CODE}`);
    expect(r.data.connect_prompt).not.toContain("/a2a");
    expect(r.data.agent!.lookup_code).toBe(`synthfide:${CODE}`);
  });
  it("finds the profile by its lookup code", async () => {
    const f = await findAgent(reader(prof()), `synthfide:${CODE.toUpperCase()}`);
    expect(f!.p!.id).toBe("agent.example.com");
  });
  it("says the card is gone when the code no longer matches the card", async () => {
    const f = await findAgent(reader(prof({ url_hash: "0".repeat(64) })), `synthfide:${CODE}`);
    const r = agentResult(f!, { agent: "x" }, "zh", "d", NOW);
    expect([r.data.status, r.data.reasons, r.data.reach]).toEqual(["unknown", ["CARD_GONE"], null]);
  });
  it("an unknown code is not found", async () => {
    const f = await findAgent(reader(prof(), {}), "synthfide:0123456789abcdef");
    expect(agentResult(f!, { agent: "x" }, "en", "d", NOW).data.reasons).toEqual(["NOT_FOUND"]);
  });
  it("gives no addresses for old data, an unread card or a payee mismatch", () => {
    expect(reachOf(prof(), "unknown", true)!.items).toEqual([]);
    expect(reachOf(prof({ reliability: { reachable: false } }), "review", false)!.items).toEqual([]);
    expect(reachOf(prof(), "mismatch", false)!.items).toEqual([]);
    const stale = agentResult({ id: "agent.example.com", p: prof({ checked_at: "2026-12-01T00:00:00Z" }), gone: false }, { agent: "a" }, "en", "d", NOW);
    expect([stale.data.reach!.items.length, stale.data.connect_prompt]).toEqual([0, null]);
  });
  it("drops profile addresses that may not be shown, whatever the file says", () => {
    const r = reachOf(prof({ endpoints: [{ url: "https://hooks.slack.com/services/x", protocol: "JSONRPC" }, { url: "http://a.com/x", protocol: "JSONRPC" }] }), "no_known_issue", false);
    expect(r!.items).toEqual([]);
  });
  it("matches a card whose address is hidden by the hash of the address given", async () => {
    const raw = "https://agent.example.com/connect/SECRET123abcXYZ456/card.json";
    const p = prof({ id: "agent.example.com/card~x", url: "agent.example.com (address hidden 0123456789abcdef)", url_hash: sha(canonicalCard(raw)!), key: null });
    const c = { agent: async () => p, agentKey: async () => null };
    expect((await findAgent(c, raw))!.p).toBe(p);
    expect((await findAgent(c, "https://agent.example.com/connect/other/card.json"))!.p).toBeNull();
  });
  it("makes no note from anything but a lookup code", () => {
    expect(connectPrompt("not a code")).toBeNull();
  });
});

describe("who sent it", () => {
  it("drops expired listings before keeping at most 20", async () => {
    const { listedBy } = await import("../src/agentcheck.js");
    const old = Array.from({ length: 60 }, (_, i) => ({ website: `old${i}.example`, expires_at: "2020-01-01T00:00:00Z" }));
    expect(listedBy([...old, { website: "live.example", expires_at: "2099-01-01T00:00:00Z" }], Date.parse("2026-12-18T00:00:00Z"))!.map((x) => x.website)).toEqual(["live.example"]);
    expect(listedBy(null, 0)).toBeNull();
  });
});

describe("confirmations in the live check", () => {
  it("reads the running list through the reader's own method", async () => {
    const { findAgent } = await import("../src/agentcheck.js");
    class Reader { list = new Set<string>(); async agent() { return null; } async agentKey() { return null; }
      async agentAcknowledged(id: string) { return this.list.has(id); } }
    const r = new Reader();
    expect((await findAgent(r, "https://x.com/a.json"))!.acknowledged).toBe(false); // not "unknown"
    r.list.add("x.com/a");
    expect((await findAgent(r, "https://x.com/a.json"))!.acknowledged).toBe(true);
  });
});

describe("confirmations by lookup code", () => {
  it("uses every id of the card the code names; a card whose address is not shown gets no note", async () => {
    const { findAgent } = await import("../src/agentcheck.js");
    const code = "0123456789abcdef";
    const make = (url: string, list: string[]) => ({
      async agentKey() { return "x.com/A"; },
      async agent() { return { id: "x.com/A", url, url_hash: code + "0".repeat(48) } as any; },
      async agentAcknowledged(id: string) { return list.includes(id); },
    });
    expect((await findAgent(make("https://x.com/A.json", ["x.com/card~e9d773ff35"]), `synthfide:${code}`))!.acknowledged).toBe(true);
    expect((await findAgent(make("https://x.com/A.json", []), `synthfide:${code}`))!.acknowledged).toBe(false);
    expect((await findAgent(make("x.com (address hidden 0123456789abcdef)", []), `synthfide:${code}`))!.acknowledged).toBe(true);
  });
});

describe("evidence from a file is used only when its time and its key are whole", () => {
  it("takes no time from the future or of another kind, and no half key", async () => {
    const { listedBy } = await import("../src/agentcheck.js"), { recent } = await import("../src/records.js"), now = Date.parse("2026-12-23T00:00:00Z"), at = (ms: number) => new Date(now + ms).toISOString(), day = 86_400_000;
    expect([at(0), at(-2 * day), at(-4 * day), at(day), at(365 * day), "soon", 1, null].map(x => recent(x, 3 * day, now))).toEqual([true, true, false, false, false, false, false, false]);
    expect(listedBy([1, true, {}, "x", "2020-01-01T00:00:00Z"].map(expires_at => ({ website: "a.example", expires_at })), now)).toEqual([]);
    expect(listedBy([{ website: "a.example", expires_at: null }, { website: "b.example" }, ...["2027-02-30T00:00:00Z", "2027-02-29", "2027-13-01", "Jan 1 2028", "2028-01-01T00:00:00"].map(expires_at => ({ website: "c.example", expires_at })), { website: "d.example", expires_at: "2028-02-29" }], now)!.map(x => x.expires_at)).toEqual([null, "2028-02-29"]); // no such day, no zone, or no end named: not used
    for (const [url_hash, there] of [[H, true], [CODE, false], [CODE + "x".repeat(48), false], [H + "0", false]] as const) expect((await findAgent(reader(prof({ url_hash })), `synthfide:${CODE}`))?.gone).toBe(!there);
  });
});
