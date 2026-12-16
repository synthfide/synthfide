import { describe, expect, it } from "vitest";
import { keccak256, stringToHex, type Address, type Hex } from "viem";
import { DISPATCH, drawSeed, drawSeller, ladderOf, paymentTerms, qualityLowerBound, uniform, type Candidate } from "../src/dispatch.js";

const A = (n: number) => `0x${n.toString(16).padStart(40, "0")}` as Address;
const DAY = 86400, W = DAY; // 纠纷期 1 天
const NOW = 100 * DAY;
let rid = 0;
const rc = (buyer: number, usd: number, ageDays = 5, disputed = false) => ({ id: rid++, buyer: A(buyer), usd, paidAt: NOW - ageDays * DAY, disputed });

describe("ladderOf", () => {
  it("starts at level0 with $5 suggested and no prepay", () => {
    expect(ladderOf({ credited: [] }, NOW, W)).toMatchObject({ stage: "level0", progress: 0, suggestedMaxUsd: 5, basis: "receipt_derived" });
  });
  it("needs distinct buyers per step and never reuses a buyer across steps", () => {
    // 同一买家两单只算一步
    expect(ladderOf({ credited: [rc(1, 5), rc(1, 5)] }, NOW, W)).toMatchObject({ stage: "level0", progress: 1 });
    // 两个买家 $5 → level1；同两个买家再买 $10 不算
    expect(ladderOf({ credited: [rc(1, 5), rc(2, 5), rc(1, 10), rc(2, 10)] }, NOW, W)).toMatchObject({ stage: "level1", progress: 2, suggestedMaxUsd: 10 });
    expect(ladderOf({ credited: [rc(1, 5), rc(2, 5), rc(3, 10), rc(4, 10)] }, NOW, W)).toMatchObject({ stage: "level2", progress: 4, suggestedMaxUsd: 20 });
  });
  it("ignores receipts inside the dispute window or under dispute", () => {
    expect(ladderOf({ credited: [rc(1, 5, 0.5), rc(2, 5, 5, true)] }, NOW, W).progress).toBe(0);
  });
  it("graduates provisionally, then needs 3 more distinct new buyers at $20 to be established", () => {
    const base = [rc(1, 5), rc(2, 5), rc(3, 10), rc(4, 10), rc(5, 20)];
    expect(ladderOf({ credited: base }, NOW, W)).toMatchObject({ stage: "provisional" });
    // 同一买家两单、或用过的买家都不算
    expect(ladderOf({ credited: [...base, rc(6, 20), rc(6, 20), rc(1, 20)] }, NOW, W)).toMatchObject({ stage: "provisional", progress: 6 });
    const est = [...base, rc(6, 20), rc(7, 20), rc(8, 20)];
    expect(ladderOf({ credited: est }, NOW, W)).toMatchObject({ stage: "established", establishedOrders: 0 });
    expect(ladderOf({ credited: [...est, rc(1, 20), rc(9, 20)] }, NOW, W)).toMatchObject({ establishedOrders: 2, matured: 10 });
  });
  it("a big first order still only counts one step", () => {
    expect(ladderOf({ credited: [rc(1, 50)] }, NOW, W)).toMatchObject({ stage: "level0", progress: 1 });
  });
});

describe("quality and randomness", () => {
  it("Wilson lower bound grows with evidence and drops with losses", () => {
    expect(qualityLowerBound(0, 0)).toBe(0);
    expect(qualityLowerBound(5, 0)).toBeLessThan(qualityLowerBound(50, 0));
    expect(qualityLowerBound(20, 2)).toBeLessThan(qualityLowerBound(20, 0));
  });
  it("seed is deterministic, order-independent in the candidate list, and changes with the order id", () => {
    const b = keccak256(stringToHex("beacon")), j1 = keccak256(stringToHex("o1")), j2 = keccak256(stringToHex("o2"));
    const base = { beacon: b, buyer: A(9), buyerNonce: 3, filter: "", block: 100n };
    const s1 = drawSeed({ ...base, candidates: [A(1), A(2)] }), s2 = drawSeed({ ...base, candidates: [A(2), A(1)] });
    expect(s1).toEqual(s2);
    expect(drawSeed({ ...base, buyerNonce: 4, candidates: [A(1), A(2)] }).seed).not.toBe(s1.seed);
    expect(drawSeed({ ...base, beacon: j2, candidates: [A(1), A(2)] }).seed).not.toBe(s1.seed);
    void j1;
    const u = uniform(s1.seed, 0);
    expect(u).toBeGreaterThanOrEqual(0); expect(u).toBeLessThan(1);
  });
});

const L = (stage: "level0" | "level1" | "level2" | "provisional" | "established", progress = 0) =>
  ({ stage, progress, suggestedMaxUsd: stage === "level0" ? 5 : stage === "level1" ? 10 : 20, establishedOrders: 0, matured: progress, basis: "receipt_derived" as const });
const C = (n: number, stage: Parameters<typeof L>[0], progress = 0, quality = 0.8, operator = n): Candidate => ({ agent: A(n), operator: A(operator), ladder: L(stage, progress), quality, receipts: progress });
const seeds = (k: number) => Array.from({ length: k }, (_, i) => keccak256(stringToHex(`seed${i}`)) as Hex);

describe("drawSeller", () => {
  const pool = [C(1, "established", 8, 0.9), C(2, "established", 8, 0.6), C(3, "provisional", 6), C(4, "level0"), C(5, "level1", 2), C(6, "level2", 4)];
  const run = (o: Partial<Parameters<typeof drawSeller>[1]>, cands = pool, k = 4000) => {
    const out = new Map<string, number>(), slots = new Map<string, number>();
    for (const seed of seeds(k)) {
      const d = drawSeller(cands, { mode: "safe", discoveryPercent: 20, allowPayAfter: false, discoveryEligible: true, seed, ...o });
      const key = d ? d.pick.agent : "none";
      out.set(key, (out.get(key) ?? 0) + 1);
      if (d) slots.set(d.slot, (slots.get(d.slot) ?? 0) + 1);
    }
    return { out, slots, k };
  };
  it("safe mode never sends orders to newcomers or provisional sellers", () => {
    const { out } = run({});
    expect([...out.keys()].sort()).toEqual([A(1), A(2)].sort());
    expect(out.get(A(1))!).toBeGreaterThan(out.get(A(2))!); // 质量高的多拿
  });
  it("allowPayAfter adds provisional sellers", () => {
    expect(run({ allowPayAfter: true }).out.get(A(3))).toBeGreaterThan(0);
  });
  it("discovery sends about discoveryPercent to newcomers, capped at 30%", () => {
    const r = run({ mode: "discovery", discoveryPercent: 20 });
    const nc = [A(4), A(5), A(6)].reduce((s, a) => s + (r.out.get(a) ?? 0), 0) / r.k;
    expect(nc).toBeGreaterThan(0.16); expect(nc).toBeLessThan(0.24);
    const capped = run({ mode: "discovery", discoveryPercent: 90 });
    const nc2 = [A(4), A(5), A(6)].reduce((s, a) => s + (capped.out.get(a) ?? 0), 0) / capped.k;
    expect(nc2).toBeLessThan(DISPATCH.maxDiscoveryPercent / 100 + 0.03);
  });
  it("first orders are off by default (fake newcomers never deliver)", () => {
    const r = run({ mode: "discovery", discoveryPercent: 30 });
    expect(r.out.get(A(4)) ?? 0).toBe(0);
    expect(r.out.get(A(6))).toBeGreaterThan(0);
  });
  it("discovery climb goes to the most progressed newcomer; first orders (opt-in) are drawn uniformly", () => {
    const r = run({ mode: "discovery", discoveryPercent: 30, allowFirstOrder: true });
    expect(r.out.get(A(6))).toBeGreaterThan(0); // level2, progress 4
    expect(r.out.get(A(5)) ?? 0).toBe(0); // 升级单只给进度最多的
    expect(r.out.get(A(4))).toBeGreaterThan(0); // 首单
  });
  it("buyers without a trusted purchase get no discovery orders", () => {
    const r = run({ mode: "discovery", discoveryPercent: 30, discoveryEligible: false });
    expect([...r.out.keys()].sort()).toEqual([A(1), A(2)].sort());
  });
  it("one operator gets one newcomer slot", () => {
    const sybils = [C(1, "established"), ...Array.from({ length: 20 }, (_, i) => C(100 + i, "level0", 0, 0, 999)), C(50, "level0")];
    const r = run({ mode: "discovery", discoveryPercent: 30, allowFirstOrder: true }, sybils);
    const sy = Array.from({ length: 20 }, (_, i) => r.out.get(A(100 + i)) ?? 0).reduce((s, x) => s + x, 0);
    const honest = r.out.get(A(50)) ?? 0;
    expect(sy / (sy + honest)).toBeGreaterThan(0.4); expect(sy / (sy + honest)).toBeLessThan(0.6);
  });
  it("returns null when nothing fits", () => {
    expect(drawSeller([C(4, "level0")], { mode: "safe", discoveryPercent: 20, allowPayAfter: false, discoveryEligible: true, seed: seeds(1)[0] })).toBeNull();
  });
});

describe("paymentTerms", () => {
  it("newcomers and provisional sellers are pay-after-delivery; established may be prepaid up to the cap", () => {
    expect(paymentTerms(L("level1"))).toMatchObject({ terms: "pay_after_delivery", maxUsd: 10 });
    expect(paymentTerms(L("provisional"))).toMatchObject({ terms: "pay_after_delivery", maxUsd: 20 });
    expect(paymentTerms(L("established"))).toMatchObject({ terms: "prepay", prepaidLimit: null });
  });
});
