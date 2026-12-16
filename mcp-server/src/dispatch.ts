// 0.4 派单（auto-match）：新人阶梯、发现份额、普通单加权抽签。全部是纯函数，调用方传入链上数据和随机种子。
// 规则来源：docs/派单流量池-GPT6.3第1轮~第6轮-2026-12-16.md；参数是试验值。
// Dispatch (auto-match) for v0.4: newcomer ladder, discovery share, weighted ordinary draw. Pure functions; the caller
// supplies chain data and the seed. Parameters are experiment values.
import { encodePacked, keccak256, type Address, type Hex } from "viem";
import type { SellerTrust } from "./trust.js";

export const DISPATCH = {
  version: "dispatch-v1",
  /** 阶梯：每级的最低单价（美元）和需要的不同可信买家数。Ladder: min USD per credited order and distinct buyers needed. */
  ladder: [
    { minUsd: 5, buyers: 2 },
    { minUsd: 10, buyers: 2 },
    { minUsd: 20, buyers: 1 },
  ],
  /** 临时毕业后再成功几单普通单（≥$20）才算正式。Credited ≥$20 orders after provisional graduation to become established. */
  provisionalOrders: 3,
  maxDiscoveryPercent: 30,
  defaultDiscoveryPercent: 10,
  climbShare: 0.4, // 发现单里给升级中新人的比例，另一边没人时全给这一边
  weightedShare: 0.85, // 普通单：85% 按质量下限平方加权，15% 均匀
  qualityPower: 2,
  wilsonZ: 1.645,
  /** 5 分钟一个随机数时段（drand quicknet 每 3 秒一轮）。One beacon round per 5-minute epoch. */
  epochRounds: 100,
} as const;

export type Stage = "level0" | "level1" | "level2" | "provisional" | "established";
export interface Ladder {
  stage: Stage;
  /** 已完成的阶梯步数（0-5）加上临时毕业后的单数，用于“进度最多优先”。Steps done, for most-progress-first. */
  progress: number;
  /** 下一单建议的最高金额。Suggested max order size for the next order. */
  suggestedMaxUsd: number;
  /** 正式后成功单数（≥$20）。Credited orders since establishment. */
  establishedOrders: number;
  /** 已成熟的可信成交数（质量分的“成功”）。Matured credited orders (successes for the quality score). */
  matured: number;
  /** 依据：历史收据推导（不能证明交货与付款的先后）。Derived from historical receipts. */
  basis: "receipt_derived";
}

/**
 * 计算阶梯位置。只数“可信、核实付款、未败诉、纠纷期已过、当前无未结纠纷”的收据；每一步用的买家不能在前面的步骤里用过。
 * Ladder position from credited receipts (trusted buyer, verified payment, no lost/open dispute, dispute window passed);
 * a buyer credited in one step cannot be credited again in a later step.
 */
export function ladderOf(t: Pick<SellerTrust, "credited">, now: number, disputeWindowSec: number): Ladder {
  const rs = t.credited.filter((r) => !r.disputed && now - r.paidAt >= disputeWindowSec).sort((a, b) => a.paidAt - b.paidAt || a.id - b.id);
  const used = new Set<Address>();
  const usedIds = new Set<number>();
  let progress = 0;
  for (const step of DISPATCH.ladder) {
    let got = 0;
    for (const r of rs) {
      if (got >= step.buyers) break;
      if (usedIds.has(r.id) || used.has(r.buyer) || r.usd < step.minUsd) continue;
      used.add(r.buyer); usedIds.add(r.id); got++; progress++;
    }
    if (got < step.buyers) {
      const level = DISPATCH.ladder.indexOf(step);
      return { stage: (["level0", "level1", "level2"] as const)[level], progress, suggestedMaxUsd: step.minUsd, establishedOrders: 0, matured: rs.length, basis: "receipt_derived" };
    }
  }
  // 正式：再有 3 个此前没用过的不同可信买家各成功 1 单（≥$20）。Establishment: 3 more distinct, previously unused buyers.
  let after = 0, lastIdx = -1;
  for (const [i, r] of rs.entries()) {
    if (after >= DISPATCH.provisionalOrders) break;
    if (usedIds.has(r.id) || used.has(r.buyer) || r.usd < 20) continue;
    used.add(r.buyer); usedIds.add(r.id); after++; lastIdx = i;
  }
  if (after < DISPATCH.provisionalOrders) return { stage: "provisional", progress: progress + after, suggestedMaxUsd: 20, establishedOrders: 0, matured: rs.length, basis: "receipt_derived" };
  const est = rs.slice(lastIdx + 1).filter((r) => !usedIds.has(r.id) && r.usd >= 20).length;
  return { stage: "established", progress: progress + after, suggestedMaxUsd: 20, establishedOrders: est, matured: rs.length, basis: "receipt_derived" };
}

/** Wilson 下限（单侧 95%）：成功 = 可信成交，失败 = 败诉。Wilson lower bound of success rate. */
export function qualityLowerBound(successes: number, failures: number, z: number = DISPATCH.wilsonZ): number {
  const n = successes + failures;
  if (n === 0) return 0;
  const p = successes / n, z2 = z * z;
  return (p + z2 / (2 * n) - z * Math.sqrt((p * (1 - p) + z2 / (4 * n)) / n)) / (1 + z2 / n);
}

/** 从种子派生第 i 个 [0,1) 均匀数（可复算）。i-th uniform in [0,1) from the seed. */
export function uniform(seed: Hex, i: number): number {
  const h = keccak256(encodePacked(["bytes32", "uint32"], [seed, i]));
  return Number(BigInt(h) >> 203n) / 2 ** 53;
}

/**
 * 种子 = keccak(时段随机数, 买家, 买家已付款单数, 筛选条件, 候选名单哈希, 快照区块, 算法版本)。不含买家自选的订单号：
 * 同一买家在同一时段、同一状态下重复请求只会得到同一结果；要换结果得等下一个 5 分钟时段或真的付一单。
 * Seed excludes any buyer-chosen id, so re-requesting within an epoch returns the same draw.
 */
export function drawSeed(i: { beacon: Hex; buyer: Address; buyerNonce: number; filter: string; candidates: Address[]; block: bigint }): { seed: Hex; candidatesHash: Hex } {
  const sorted = [...i.candidates].map((a) => a.toLowerCase() as Address).sort();
  const candidatesHash = keccak256(encodePacked(["address[]"], [sorted]));
  const seed = keccak256(encodePacked(["bytes32", "address", "uint64", "string", "bytes32", "uint64", "string"], [i.beacon, i.buyer, BigInt(i.buyerNonce), i.filter, candidatesHash, i.block, DISPATCH.version]));
  return { seed, candidatesHash };
}

export interface Candidate {
  agent: Address;
  /** 同一运营者共用一个新人名额：payTo 相同的新人只取一个。Newcomers sharing payTo count once. */
  operator: Address;
  ladder: Ladder;
  quality: number;
  /** 总收据数（含不可信的），首单队列“被派最少”的近似。Total receipts, proxy for exposure. */
  receipts: number;
}
export type Slot = "discovery_first" | "discovery_climb" | "ordinary_weighted" | "ordinary_uniform";
export interface Draw { pick: Candidate; slot: Slot; reason: string }

/**
 * 派单。mode=safe：只在正式卖家里抽（allowPayAfter 时加上临时毕业的）。mode=discovery：先以 discoveryPercent 的概率
 * 抽新人（升级中 40%、首单 60%，一边没人全给另一边），否则走普通单。普通单 85% 按质量下限平方加权、15% 均匀。
 * Returns null when no candidate fits.
 */
export function drawSeller(cands: Candidate[], o: { mode: "safe" | "discovery"; discoveryPercent: number; allowPayAfter: boolean; discoveryEligible: boolean; seed: Hex; allowFirstOrder?: boolean }): Draw | null {
  let k = 0;
  const u = () => uniform(o.seed, k++);
  const pickMin = (xs: Candidate[], key: (c: Candidate) => number) => {
    const m = Math.min(...xs.map(key));
    const tie = xs.filter((c) => key(c) === m).sort((a, b) => a.agent.localeCompare(b.agent));
    return tie[Math.floor(u() * tie.length)];
  };
  if (o.mode === "discovery" && o.discoveryEligible) {
    const share = Math.max(0, Math.min(DISPATCH.maxDiscoveryPercent, o.discoveryPercent)) / 100;
    const byOperator = new Map<Address, Candidate>();
    for (const c of cands.filter((c) => c.ladder.stage.startsWith("level"))) {
      const prev = byOperator.get(c.operator);
      if (!prev || c.ladder.progress > prev.ladder.progress || (c.ladder.progress === prev.ladder.progress && c.agent < prev.agent)) byOperator.set(c.operator, c);
    }
    const newcomers = [...byOperator.values()];
    const climbers = newcomers.filter((c) => c.ladder.progress > 0);
    // 首单默认关闭：没交过货的新人（可能是马甲）收据数永远最少，以前会反复被派中。First orders are opt-in.
    const first = o.allowFirstOrder ? newcomers.filter((c) => c.ladder.progress === 0) : [];
    if (climbers.length === 0 && first.length === 0) return drawOrdinary();
    if (newcomers.length > 0 && u() < share) {
      const climb = climbers.length > 0 && (first.length === 0 || u() < DISPATCH.climbShare);
      if (climb) return { pick: pickMin(climbers, (c) => -c.ladder.progress), slot: "discovery_climb", reason: "newcomer climbing the ladder, most progress first" };
      // 首单在新人里均匀抽（不再按收据最少优先）。Uniform among first-order newcomers.
      const sorted = [...first].sort((a, b) => a.agent.localeCompare(b.agent));
      return { pick: sorted[Math.floor(u() * sorted.length)], slot: "discovery_first", reason: "newcomer first order, uniform draw" };
    }
  }
  return drawOrdinary();
  function drawOrdinary(): Draw | null {
  const pool = cands.filter((c) => c.ladder.stage === "established" || (o.allowPayAfter && c.ladder.stage === "provisional"));
  if (pool.length === 0) return null;
  if (u() < DISPATCH.weightedShare) {
    const w = pool.map((c) => c.quality ** DISPATCH.qualityPower);
    const total = w.reduce((s, x) => s + x, 0);
    if (total > 0) {
      let r = u() * total;
      const sorted = pool.map((c, i) => ({ c, w: w[i] })).sort((a, b) => a.c.agent.localeCompare(b.c.agent));
      for (const x of sorted) { r -= x.w; if (r < 0) return { pick: x.c, slot: "ordinary_weighted", reason: "weighted by quality lower bound squared" }; }
      return { pick: sorted[sorted.length - 1].c, slot: "ordinary_weighted", reason: "weighted by quality lower bound squared" };
    }
  }
  const sorted = [...pool].sort((a, b) => a.agent.localeCompare(b.agent));
  return { pick: sorted[Math.floor(u() * sorted.length)], slot: "ordinary_uniform", reason: "uniform share among qualified sellers" };
  }
}

/**
 * 付款条款：新人和临时毕业卖家一律先交货后付款。正式卖家可预付，但共享的在途预付统计还没有，所以不给额度，只建议同时最多一笔。
 * Payment terms. No shared outstanding-exposure tracking yet, so no prepaid limit is computed for established sellers.
 */
export function paymentTerms(l: Ladder): { terms: "pay_after_delivery" | "prepay"; maxUsd: number | null; prepaidLimit: null; note: string } {
  if (l.stage !== "established")
    return { terms: "pay_after_delivery", maxUsd: l.suggestedMaxUsd, prepaidLimit: null, note: `Pay only after you have checked the delivery. Keep the order at ${l.suggestedMaxUsd} or less.` };
  return { terms: "prepay", maxUsd: null, prepaidLimit: null, note: "Established seller: prepay is acceptable. Keep at most one unfinished prepaid order with this seller at a time; pay-after-delivery is still safer." };
}
