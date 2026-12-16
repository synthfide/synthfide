import { describe, expect, it } from "vitest";
import { loadConfig, redact } from "../src/config.js";
import { parseAmount, toJobRef } from "../src/tools.js";

const KEY = "0x" + "ab".repeat(32);

describe("config", () => {
  it("defaults to the public Base Sepolia RPC and read-only", () => {
    const c = loadConfig({});
    expect(c.rpcUrl).toBe("https://sepolia.base.org");
    expect(c.privateKey).toBeUndefined();
    expect(c.maxAmount).toBe(1000_000000n);
  });
  it("still accepts the old AGENT_TRUST_* names", () => {
    const c = loadConfig({ AGENT_TRUST_PRIVATE_KEY: KEY, AGENT_TRUST_MAX_AMOUNT: "5" });
    expect(c.privateKey).toBe(KEY);
    expect(c.maxAmount).toBe(5_000000n);
    expect(loadConfig({ AGENT_TRUST_MAX_AMOUNT: "5", SYNTHFIDE_MAX_AMOUNT: "7" }).maxAmount).toBe(7_000000n);
  });
  it("accepts a key with or without 0x", () => {
    expect(loadConfig({ SYNTHFIDE_PRIVATE_KEY: KEY.slice(2) }).privateKey).toBe(KEY);
  });
  it("rejects a malformed key without echoing it", () => {
    const bad = "0xdeadbeefsecret";
    let msg = "";
    try { loadConfig({ SYNTHFIDE_PRIVATE_KEY: bad }); } catch (e) { msg = (e as Error).message; }
    expect(msg).toMatch(/not a 32-byte hex/);
    expect(msg).not.toContain("deadbeef");
  });
  it("rejects non-http RPC urls and bad caps", () => {
    expect(() => loadConfig({ SYNTHFIDE_RPC_URL: "file:///x" })).toThrow();
    expect(() => loadConfig({ SYNTHFIDE_MAX_AMOUNT: "-5" })).toThrow();
    expect(loadConfig({ SYNTHFIDE_MAX_AMOUNT: "2.5" }).maxAmount).toBe(2_500000n);
  });
  it("reads deployment overrides and a referral key, rejects bad ones without echoing", () => {
    const c = loadConfig({ SYNTHFIDE_REGISTRY: "0x" + "12".repeat(20), SYNTHFIDE_FROM_BLOCK: "7", SYNTHFIDE_REFERRAL_KEY: KEY });
    expect(c.deployment.registry).toBe("0x" + "12".repeat(20));
    expect(c.deployment.fromBlock).toBe(7n);
    expect(c.referralKey).toBe(KEY);
    expect(() => loadConfig({ SYNTHFIDE_REGISTRY: "nope" })).toThrow();
    let msg = "";
    try { loadConfig({ SYNTHFIDE_REFERRAL_KEY: "0xsecretvalue" }); } catch (e) { msg = (e as Error).message; }
    expect(msg).toMatch(/SYNTHFIDE_REFERRAL_KEY/);
    expect(msg).not.toContain("secretvalue");
  });
  it("redacts every key in any case and with or without 0x", () => {
    const s = `err ${KEY} and ${KEY.slice(2).toUpperCase()} end`;
    const out = redact(s + " " + "0x" + "cd".repeat(32), KEY as `0x${string}`, ("0x" + "cd".repeat(32)) as `0x${string}`);
    expect(out).not.toMatch(/cdcd/i);
    expect(out).not.toMatch(/abab/i);
    expect(out).toContain("[REDACTED]");
  });
});

describe("helpers", () => {
  it("parses tUSDC amounts to 6 decimals", () => {
    expect(parseAmount("1")).toBe(1_000000n);
    expect(parseAmount("12.5")).toBe(12_500000n);
    expect(parseAmount("0.000001")).toBe(1n);
    expect(parseAmount("1.5", 18)).toBe(1_500000000000000000n);
    expect(() => parseAmount("0.0000001")).toThrow();
  });
  it("hashes job refs, passes bytes32 through, zero for empty", () => {
    const h = "0x" + "11".repeat(32);
    expect(toJobRef(h)).toBe(h);
    expect(toJobRef("order-42")).toMatch(/^0x[0-9a-f]{64}$/);
    expect(toJobRef(undefined)).toBe("0x" + "00".repeat(32));
  });
});

describe("ranking", () => {
  it("smooths small samples toward 3 stars", async () => {
    const { rankScore } = await import("../src/tools.js");
    expect(rankScore(0n, 0n)).toBe(3);
    // 一笔 1 美元的 5 星排不过 1000 美元的 4.5 星
    expect(rankScore(5n * 1_000000n, 1_000000n)).toBeLessThan(rankScore(4_500n * 1_000000n, 1000_000000n));
  });
});

describe("referral bill", () => {
  it("free period, 1% rate, monthly cap", async () => {
    const { monthlyBill } = await import("../src/tools.js");
    const f = { referralFeeBps: 100, newClientDays: 30, monthlyCapUsd: 99_000000n, freeUntil: 1_800_000_000n };
    const jan = 1_798_761_600n; // 2027-01-01, still free
    const jun = 1_811_808_000n; // 2027-06-01
    const rows = monthlyBill(
      [{ paidAt: jan, usdValue: 500_000000n }, { paidAt: jun, usdValue: 200_000000n }, { paidAt: jun + 86400n, usdValue: 300_000000n }],
      f,
    );
    expect(rows.map((r) => [r.month, r.fee, r.capped])).toEqual([["2027-01", 0n, false], ["2027-06", 5_000000n, false]]);
    expect(rows[0].freeVolume).toBe(500_000000n);
    const big = monthlyBill([{ paidAt: jun, usdValue: 20_000_000000n }], f);
    expect(big[0].fee).toBe(99_000000n);
    expect(big[0].capped).toBe(true);
    expect(monthlyBill([{ paidAt: jun, usdValue: 1n }], f, "2027-05")).toEqual([]);
  });
});

describe("data URIs", () => {
  it("decodes base64 JSON, plain text, and ignores https links", async () => {
    const { decodeDataUri } = await import("../src/tools.js");
    const b64 = "data:application/json;base64," + Buffer.from('{"name":"x"}').toString("base64");
    expect(decodeDataUri(b64)).toEqual({ name: "x" });
    expect(decodeDataUri("data:text/plain,not%20delivered")).toBe("not delivered");
    expect(decodeDataUri("https://example.org/a.json")).toBeNull();
  });
});
