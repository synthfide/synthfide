// check_agent: every decision branch, id mapping and the same-id guard. Profiles have the shape agents/agent_build.py writes.
import { describe, expect, it } from "vitest";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../src/server.js";
import { ScoreClient } from "../src/data.js";
import { agentIds, assess, payeeKey, REASON_TEXT, type AgentProfile } from "../src/agents.js";

const NOW = Date.parse("2026-12-17T12:00:00Z");
const PAYEE = "0xAbCdEf0000000000000000000000000000000001";
const base = (): AgentProfile => ({
  id: "agent.example.com", url: "https://agent.example.com/.well-known/agent-card.json", name: "Example Agent",
  checked_at: "2026-12-17T03:00:00Z", page: "https://synthfide.com/agents/a/agent.example.com/",
  identity: { domain_claim: "verified", card_signature: "verified" },
  continuity: { first_seen: "2026-09-01", changes_30d: 0, last_change: {} },
  reliability: { reachable: true }, reputation: { verified_payments: null },
  payees: [payeeKey("eip155:8453", PAYEE)],
});

describe("agent ids", () => {
  it("maps card URLs, site URLs and domains to profile ids", () => {
    expect(agentIds("https://Agent.Example.com/.well-known/agent-card.json")).toEqual(["agent.example.com"]);
    expect(agentIds("agent.example.com")).toEqual(["agent.example.com"]);
    expect(agentIds("https://x.com/agents/a b/card.json")).toEqual(["x.com/agents/a-b/card", "x.com"]);
    expect(agentIds("https://x.com/agents/../a%20b/card.json")).toEqual(["x.com/a-b/card", "x.com"]); // same id as agents/agent_card.py
    expect(agentIds("https://x.com:8443/c.json")).toEqual(["x.com:8443/c", "x.com:8443"]);
    expect(agentIds("http://x.com")).toEqual([]);
    expect(agentIds("localhost")).toEqual([]);
    expect(agentIds("https://x.com/../../etc/passwd")).toEqual(["x.com/etc/passwd", "x.com"]);
    expect(agentIds("https://x.com/%2e%2e/%2e%2e/a")).toEqual(["x.com/a", "x.com"]); // encoded dots never leave /agents/api/
  });
});

describe("decision rule", () => {
  it("clean profile, connect: no known issue", () => {
    expect(assess(base(), { action: "connect" }, NOW)).toMatchObject({ status: "no_known_issue", reasons: [] });
  });
  it("missing profile: unknown", () => {
    expect(assess(null, {}, NOW)).toEqual({ status: "unknown", reasons: ["NOT_FOUND"], facts: [] });
  });
  it("old data is unknown, never no_known_issue", () => {
    expect(assess({ ...base(), checked_at: "2026-12-10T00:00:00Z" }, {}, NOW).status).toBe("unknown");
    expect(assess({ ...base(), checked_at: undefined }, {}, NOW).status).toBe("unknown");
  });
  it("payee on the verified list matches, in any letter case, with or without a network", () => {
    expect(assess(base(), { action: "pay", expected_payee: PAYEE.toLowerCase(), network: "EIP155:8453" }, NOW)).toMatchObject({ status: "no_known_issue" });
    expect(assess(base(), { action: "pay", expected_payee: PAYEE }, NOW).facts).toContain("PAYEE_MATCHES_VERIFIED");
  });
  it("a payee not on the verified list is a mismatch, even when everything else is fine", () => {
    const r = assess(base(), { action: "pay", expected_payee: "0x0000000000000000000000000000000000000002", network: "eip155:8453" }, NOW);
    expect(r).toMatchObject({ status: "mismatch", reasons: ["PAYEE_NOT_LISTED"] });
    expect(assess(base(), { action: "pay", expected_payee: PAYEE, network: "eip155:1" }, NOW).status).toBe("mismatch"); // right address, other network
  });
  it("mismatch wins over stale data", () => {
    expect(assess({ ...base(), checked_at: "2026-01-01" }, { expected_payee: "0x0000000000000000000000000000000000000002" }, NOW).status).toBe("mismatch");
  });
  it("paying without a verified payee, or without giving one, needs review", () => {
    expect(assess({ ...base(), payees: [] }, { action: "pay", expected_payee: PAYEE }, NOW).reasons).toContain("PAYEE_NOT_VERIFIED");
    expect(assess(base(), { action: "pay" }, NOW)).toMatchObject({ status: "review", reasons: ["PAYEE_NOT_GIVEN"] });
  });
  it("recent payee, key or endpoint changes need review; older ones do not", () => {
    for (const k of ["payees", "signing_keys", "endpoints", "provider"]) {
      const r = assess({ ...base(), continuity: { first_seen: "2026-01-01", last_change: { [k]: "2026-12-10" } } }, {}, NOW);
      expect(r.status).toBe("review");
      expect(r.reasons).toContain(`${k.toUpperCase()}_CHANGED_RECENTLY`);
    }
    expect(assess({ ...base(), continuity: { first_seen: "2026-01-01", last_change: { payees: "2026-10-01" } } }, {}, NOW).status).toBe("no_known_issue");
  });
  it("unreachable card or failed signature need review", () => {
    expect(assess({ ...base(), reliability: { reachable: false } }, {}, NOW).reasons).toEqual(["CARD_UNREACHABLE"]);
    expect(assess({ ...base(), identity: { domain_claim: "verified", card_signature: "failed" } }, {}, NOW).status).toBe("review");
  });
  it("an unverified domain or a new agent is noted for connect, and needs review before paying", () => {
    const p = { ...base(), identity: { domain_claim: "unverified", card_signature: "unsigned" }, continuity: { first_seen: "2026-12-15" } };
    const c = assess(p, { action: "connect" }, NOW);
    expect(c.status).toBe("no_known_issue");
    expect(c.reasons).toEqual(["DOMAIN_NOT_VERIFIED", "NEWLY_SEEN"]);
    expect(assess(p, { action: "pay", expected_payee: PAYEE }, NOW).status).toBe("review");
  });
  it("every reason has an English and a Chinese explanation", () => {
    const all = new Set<string>();
    const ps: AgentProfile[] = [{ ...base(), checked_at: "2020-01-01", reliability: { reachable: false }, identity: { domain_claim: "x", card_signature: "failed" }, payees: [],
      continuity: { first_seen: "2026-12-16", last_change: Object.fromEntries(["payees", "signing_keys", "endpoints", "provider", "domain_claim", "name"].map((k) => [k, "2026-12-16"])) } }];
    for (const p of [...ps, null]) for (const i of [{ action: "pay" as const }, { action: "pay" as const, expected_payee: PAYEE }, { expected_payee: "0x0000000000000000000000000000000000000002" }])
      assess(p, i, NOW).reasons.forEach((r) => all.add(r));
    for (const r of all) expect(REASON_TEXT[r]?.every((s) => s.length > 10), r).toBe(true);
  });
});

describe("check_agent tool", () => {
  async function connect(profiles: Record<string, unknown>) {
    const calls: string[] = [];
    const f = async (url: string) => {
      calls.push(url);
      const p = new URL(url).pathname;
      const m = p.match(/^\/agents\/api\/(.+)\.json$/);
      const body = m ? profiles[decodeURIComponent(m[1])] : undefined;
      return body ? new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } }) : new Response("", { status: 404 });
    };
    const server = createServer(new ScoreClient("https://synthfide.com/mcp", f));
    const [a, b] = InMemoryTransport.createLinkedPair();
    const c = new Client({ name: "t", version: "0" });
    await Promise.all([server.connect(a), c.connect(b)]);
    return { call: (args: Record<string, unknown>) => c.callTool({ name: "check_agent", arguments: args }) as Promise<any>, calls };
  }

  it("falls back from the card path to the host profile and reads only synthfide.com", async () => {
    const fresh = { ...base(), checked_at: new Date().toISOString(), continuity: { first_seen: "2026-01-01" } };
    const { call, calls } = await connect({ "agent.example.com": fresh });
    const r = await call({ agent: "https://agent.example.com/a2a/card.json", action: "pay", expected_payee: PAYEE, network: "eip155:8453", lang: "zh" });
    expect(r.structuredContent.status).toBe("no_known_issue");
    expect(r.structuredContent.agent.verified_payees).toEqual(fresh.payees);
    expect(calls.every((u) => u.startsWith("https://synthfide.com/agents/api/"))).toBe(true);
    expect(r.content[0].text).toContain("只包含可公开核验的事实");
  });

  it("a profile that names another agent is never used", async () => {
    const { call } = await connect({ "agent.example.com": { ...base(), id: "evil.example.com" } });
    const r = await call({ agent: "agent.example.com" });
    expect(r.isError).toBe(true);
  });

  it("unknown agent: status unknown with the verify link", async () => {
    const { call } = await connect({});
    const r = await call({ agent: "nobody.example.org" });
    expect(r.structuredContent).toMatchObject({ status: "unknown", reasons: ["NOT_FOUND"], agent: null });
    expect(r.content[0].text).toContain("/agents/verify/");
  });

  it("rejects non-https identifiers", async () => {
    const { call } = await connect({});
    expect((await call({ agent: "http://x.com" })).isError).toBe(true);
  });
});
