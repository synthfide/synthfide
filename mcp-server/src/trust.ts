// 推荐服务的可信排名（只在链下推荐服务里用，合约里的分数不变）。2026-12-16 与 GPT-6.3 商量后定的首轮参数，
// 原文见 ../../docs/排名与防刷单-GPT6.3意见-2026-12-16.md。所有阈值都是实验参数，跑模拟后再调。
// Off-chain trust ranking for the recommender. On-chain scores are unchanged. Parameters are first-round experiment values.
import { getAddress, type Address } from "viem";

export const TRUST = {
  maxCountedUsd: 50_000_000n, // 每笔最多计 $50
  pairCapUsd: 50_000_000n, // 同一对买卖双方 30 天内最多计 $50
  pairWindow: 30 * 86400,
  fundedFactor: 0.02, // 付款前 30 天内，卖家经 ≤2 跳提供了 ≥80% 货款
  fundWindow: 30 * 86400,
  returnFactor: 0.05, // 付款后 7 天内 ≥80% 又从卖家回到买家（不算正式退款）
  returnWindow: 7 * 86400,
  newWalletFactor: 0.3, // 钱包首次活动不足 7 天
  newWalletAge: 7 * 86400,
  onlySellerFactor: 0.4, // 只在这一家买过
  diverseFactor: 1.5, // 在 ≥3 家其他卖家买过
  diverseMin: 3,
  linkShare: 0.8,
  trustedMin: 0.8, // 权重 ≥0.8 才算可信买家
  farmerFactor: 0.2, // 近 20 次纠纷 ≥4 次且买家败诉 ≥50%：评价 ×0.2
  farmerRecent: 20,
  farmerMinDisputes: 4,
  recoverDays: 30, // 每次败诉：30 天后且之后有 5 个不同可信买家 ≥4 星，才消除一次分层惩罚
  recoverReviews: 5,
  newcomerTrustedTx: 5, // 可信成交少于 5 笔算新人（探索名额）
  // 第三局前与 GPT-6.3 第二轮商量后加的（2026-12-16）
  repeatMin: 3, // 回头客：同一卖家 ≥3 张干净收据
  repeatSpan: 7 * 86400, // 且首末单相隔 ≥7 天
  washWindow: 30 * 86400, // 关联刷单按近 30 天滚动统计
  washShare: 0.3, // 关联金额占比 ≥30%
  washMinUsd: 10_000_000n, // 且关联金额 ≥$10
  washMinCount: 3, // 或关联收据 ≥3 张
  // 第三轮（GPT-6.3 审代码后）
  twoHopFactor: 0.1, // 两跳出资证据弱一些，比直接出资（0.02）轻
  hubFanOut: 20, // 给 20 个以上地址打过钱的不算中转人（交易所、水龙头等公共地址）
  sellerAttestedFactor: 0.5, // 卖家回执（卖家自报的收据）：评价打对折，不算可信成交、跨店消费或新人资格
  priorStars: 3,
  priorUsd: 10_000_000n,
} as const;

export interface Transfer { token: Address; from: Address; to: Address; value: bigint; time: number }
/** source: 0 直接付款、1 签名授权付款（链上核实），2 卖家回执（卖家自报，不算可信成交）。amount 是代币单位。 */
export interface ReceiptRow { id: number; buyer: Address; agent: Address; payTo: Address; token: Address; amount: bigint; usdValue: bigint; paidAt: number; source: number; score: number; voided: boolean; disputed: boolean }
/** 不能当作“卖家中转人”的地址：登记处、代币合约、其他基础设施。 */
export interface TrustContext { infra: Set<Address> }
export interface DisputeRow { receiptId: number; status: number; resolvedAt: number; refunded: boolean } // status: 2 AgentAtFault, 3 AgentCleared
export interface SellerTrust {
  agent: Address;
  tier: 1 | 2; // 2 = 有未消除的败诉，或近 30 天关联刷单过多
  washSuspect: boolean;
  linkedReceipts30d: number;
  unclearedLosses: number;
  trustScore: number | null; // 用可信加权金额算的平滑分
  trustedBuyers: number;
  trustedTx: number;
  newcomer: boolean;
  flaggedReceipts: { id: number; buyer: Address; weight: number; reasons: string[] }[];
  /** 0.4 派单用：可信买家（权重 ≥0.8）、链上核实付款、没有败诉的收据。Receipts usable as ladder credit (dispatch, v0.4). */
  credited: { id: number; buyer: Address; usd: number; paidAt: number; disputed: boolean }[];
  /** 0.4 派单用：全部败诉次数（不论是否已消除）。All lost disputes, cleared or not. */
  lostDisputes: number;
}

/** 计算每个卖家的可信排名数据。sellers: agent -> payTo。 */
export function computeTrust(sellers: Map<Address, Address>, receipts: ReceiptRow[], disputes: DisputeRow[], transfers: Transfer[], now: number, ctx: TrustContext = { infra: new Set() }): Map<Address, SellerTrust> {
  const T = TRUST;
  const lc = (a: string) => getAddress(a);
  const firstSeen = new Map<Address, number>();
  const seen = (a: Address, t: number) => { if (!firstSeen.has(a) || firstSeen.get(a)! > t) firstSeen.set(a, t); };
  for (const x of transfers) { seen(x.to, x.time); if (x.from !== "0x0000000000000000000000000000000000000000") seen(x.from, x.time); }
  for (const r of receipts) seen(r.buyer, r.paidAt);
  const disputeOf = new Map(disputes.map((d) => [d.receiptId, d]));
  // 退款的钱（卖家→买家）不算回流
  const refundedReceipts = new Set(disputes.filter((d) => d.refunded).map((d) => d.receiptId));

  const ZERO = "0x0000000000000000000000000000000000000000";
  // 只比同一种代币；中转人不能是任何卖家一方、基础设施，也不能是给很多地址打过钱的公共地址（交易所、水龙头等）
  const fanOut = new Map<Address, Set<Address>>();
  for (const x of transfers) (fanOut.get(x.from) ?? fanOut.set(x.from, new Set()).get(x.from)!).add(x.to);
  const allSides = new Set<Address>([...sellers.keys(), ...sellers.values(), ...receipts.map((r) => r.payTo)]);
  const hub = (m: Address) => m === ZERO || ctx.infra.has(m) || allSides.has(m) || (fanOut.get(m)?.size ?? 0) > T.hubFanOut;
  const sumFlow = (token: Address, from: Set<Address>, to: Address, t0: number, t1: number) =>
    transfers.filter((x) => x.token === token && from.has(x.from) && x.to === to && x.time >= t0 && x.time <= t1).reduce((s, x) => s + x.value, 0n);
  const fundedBySeller = (token: Address, side: Set<Address>, buyer: Address, t: number) => {
    const t0 = t - T.fundWindow;
    const direct = sumFlow(token, side, buyer, t0, t);
    // 两跳：卖家 → X → 买家，第二跳必须晚于第一跳，按时间顺序取能转出去的部分
    let twoHop = 0n;
    const mids = new Set<Address>();
    for (const x of transfers) if (x.token === token && side.has(x.from) && x.time >= t0 && x.time <= t && x.to !== buyer && !hub(x.to)) mids.add(x.to);
    for (const m of mids) {
      const ev = transfers.filter((x) => x.token === token && x.time >= t0 && x.time <= t && ((side.has(x.from) && x.to === m) || (x.from === m && x.to === buyer))).sort((a, b) => a.time - b.time);
      let held = 0n;
      for (const x of ev) {
        if (x.to === m) held += x.value;
        else { const pass = x.value < held ? x.value : held; twoHop += pass; held -= pass; }
      }
    }
    return { direct, twoHop };
  };

  // 每张收据先判一次是否与它自己的卖家有资金关联（卖家出资，或钱回流到买家；正式退款不算）
  const sideOf = (r: ReceiptRow) => new Set<Address>([r.agent, r.payTo, sellers.get(r.agent) ?? r.agent]);
  const link = new Map<number, string[]>();
  for (const r of receipts) {
    const side = sideOf(r), why: string[] = [];
    const need = (r.amount * BigInt(Math.round(T.linkShare * 100))) / 100n;
    const f = fundedBySeller(r.token, side, r.buyer, r.paidAt);
    if (f.direct >= need) why.push("funded_by_seller");
    else if (f.direct + f.twoHop >= need) why.push("funded_by_seller_2hop");
    if (!refundedReceipts.has(r.id) && sumFlow(r.token, side, r.buyer, r.paidAt + 1, r.paidAt + T.returnWindow) >= need) why.push("money_returned");
    link.set(r.id, why);
  }
  const verified = (r: ReceiptRow) => r.source !== 2;
  const linked = (r: ReceiptRow) => link.get(r.id)!.length > 0;
  // 买家在哪些卖家有“干净”的消费（关联资金形成的订单不算跨店消费）
  const buyerSellers = new Map<Address, Set<Address>>();
  for (const r of receipts) if (!linked(r) && verified(r)) (buyerSellers.get(r.buyer) ?? buyerSellers.set(r.buyer, new Set()).get(r.buyer)!).add(r.agent);
  // 薅退款的买家
  const farmer = new Set<Address>();
  const byBuyer = new Map<Address, DisputeRow[]>();
  for (const d of disputes) { const r = receipts[d.receiptId]; if (r) (byBuyer.get(r.buyer) ?? byBuyer.set(r.buyer, []).get(r.buyer)!).push(d); }
  for (const [b, ds] of byBuyer) {
    const recent = ds.slice(-T.farmerRecent).filter((d) => d.status === 2 || d.status === 3);
    if (recent.length >= T.farmerMinDisputes && recent.filter((d) => d.status === 3).length * 2 >= recent.length) farmer.add(b);
  }
  const oldWallet = (b: Address, t: number) => t - (firstSeen.get(b) ?? t) >= T.newWalletAge;
  // 回头客：在这家有 ≥3 张干净、未退款、未纠纷的收据，首末单相隔 ≥7 天，钱包 ≥7 天
  const repeatCustomer = (b: Address, agent: Address, t: number) => {
    const rs = receipts.filter((r) => r.buyer === b && r.agent === agent && r.paidAt <= t && verified(r) && !linked(r) && !r.disputed && !refundedReceipts.has(r.id));
    return rs.length >= T.repeatMin && Math.max(...rs.map((r) => r.paidAt)) - Math.min(...rs.map((r) => r.paidAt)) >= T.repeatSpan && oldWallet(b, t);
  };

  const weightOf = (r: ReceiptRow) => {
    const reasons = [...link.get(r.id)!];
    let w = 1;
    if (reasons.includes("funded_by_seller")) w *= T.fundedFactor;
    if (reasons.includes("funded_by_seller_2hop")) w *= T.twoHopFactor;
    if (reasons.includes("money_returned")) w *= T.returnFactor;
    if (!verified(r)) { w *= T.sellerAttestedFactor; reasons.push("seller_attested"); }
    if (!oldWallet(r.buyer, r.paidAt)) { w *= T.newWalletFactor; reasons.push("new_wallet"); }
    const others = [...(buyerSellers.get(r.buyer) ?? [])].filter((a) => a !== r.agent).length;
    if (others === 0) {
      if (!linked(r) && repeatCustomer(r.buyer, r.agent, now)) reasons.push("repeat_customer");
      else { w *= T.onlySellerFactor; reasons.push("only_this_seller"); }
    } else if (others >= T.diverseMin) { w *= T.diverseFactor; reasons.push("diverse_buyer"); }
    if (farmer.has(r.buyer)) { w *= T.farmerFactor; reasons.push("refund_farmer"); }
    return { w: Math.min(w, T.diverseFactor), reasons };
  };

  const out = new Map<Address, SellerTrust>();
  for (const [agent] of sellers) {
    const mine = receipts.filter((r) => r.agent === agent).sort((a, b) => a.paidAt - b.paidAt);
    const pairCounted: { buyer: Address; t: number; m: bigint }[] = [];
    let num = 0, den = 0, lostUsd = 0n;
    const trustedBuyers = new Set<Address>();
    let trustedTx = 0;
    const flagged: SellerTrust["flaggedReceipts"] = [];
    const goodTrusted: { buyer: Address; t: number }[] = [];
    const credited: SellerTrust["credited"] = [];
    for (const r of mine) {
      const { w, reasons } = weightOf(r);
      if (reasons.some((x) => x !== "diverse_buyer" && x !== "repeat_customer")) flagged.push({ id: r.id, buyer: r.buyer, weight: Math.round(w * 1000) / 1000, reasons });
      const d = disputeOf.get(r.id);
      if (d?.status === 2) { lostUsd += r.usdValue; continue; } // 败诉按原额进分母
      if (w >= T.trustedMin && verified(r)) { trustedBuyers.add(r.buyer); trustedTx++; credited.push({ id: r.id, buyer: r.buyer, usd: Number(r.usdValue) / 1e6, paidAt: r.paidAt, disputed: r.disputed && d?.status !== 3 }); }
      if (r.score === 0 || r.voided) continue;
      const used = pairCounted.filter((p) => p.buyer === r.buyer && r.paidAt - p.t < T.pairWindow).reduce((s, p) => s + p.m, 0n);
      let m = r.usdValue < T.maxCountedUsd ? r.usdValue : T.maxCountedUsd;
      if (used + m > T.pairCapUsd) m = T.pairCapUsd > used ? T.pairCapUsd - used : 0n;
      pairCounted.push({ buyer: r.buyer, t: r.paidAt, m });
      const eff = (Number(m) / 1e6) * w;
      num += r.score * eff; den += eff;
      if (w >= T.trustedMin && verified(r) && r.score >= 4) goodTrusted.push({ buyer: r.buyer, t: r.paidAt });
    }
    // 分层①：每次败诉要过 30 天、且败诉之后有 5 个不同可信买家 ≥4 星，才消除
    const losses = disputes.filter((d) => d.status === 2 && receipts[d.receiptId]?.agent === agent).map((d) => d.resolvedAt).sort((a, b) => a - b);
    let uncleared = 0;
    const usedForRecovery = new Set<Address>(); // 同一批好评只能消除一次败诉
    for (const t of losses) {
      const after = [...new Set(goodTrusted.filter((g) => g.t > t && !usedForRecovery.has(g.buyer)).map((g) => g.buyer))];
      if (now - t >= T.recoverDays * 86400 && after.length >= T.recoverReviews) after.slice(0, T.recoverReviews).forEach((b) => usedForRecovery.add(b));
      else uncleared++;
    }
    // 分层②：近 30 天的关联刷单（按打折前金额）占比 ≥30% 且金额 ≥$10，或关联收据 ≥3 张
    const recent = mine.filter((r) => now - r.paidAt <= T.washWindow && !(disputeOf.get(r.id)?.status === 2));
    const recentLinked = recent.filter(linked);
    const sum = (rs: ReceiptRow[]) => rs.reduce((s, r) => s + r.usdValue, 0n);
    const linkedUsd = sum(recentLinked), allUsd = sum(recent);
    const washSuspect = recentLinked.length >= T.washMinCount || (linkedUsd >= T.washMinUsd && allUsd > 0n && Number(linkedUsd) / Number(allUsd) >= T.washShare);
    const lost = Number(lostUsd) / 1e6, prior = Number(T.priorUsd) / 1e6;
    const hasHistory = den > 0 || lost > 0;
    out.set(agent, {
      agent,
      tier: uncleared > 0 || washSuspect ? 2 : 1,
      unclearedLosses: uncleared,
      washSuspect,
      linkedReceipts30d: recentLinked.length,
      trustScore: hasHistory ? Math.round(((num + T.priorStars * prior) / (den + lost + prior)) * 100) / 100 : null,
      trustedBuyers: trustedBuyers.size,
      trustedTx,
      newcomer: uncleared === 0 && !washSuspect && trustedTx < T.newcomerTrustedTx,
      flaggedReceipts: flagged,
      credited,
      lostDisputes: losses.length,
    });
  }
  return out;
}

/** 排序：违约者最后，然后层级，再可信平滑分（无记录按先验 3 星；没有任何可信买家的最高按 3 星），再关联收据少的、可信买家多的。 */
export function rankValue(x: SellerTrust) {
  const s = x.trustScore ?? TRUST.priorStars;
  return x.trustedBuyers === 0 ? Math.min(s, TRUST.priorStars) : s;
}
export function trustOrder(a: { breaches: number; t: SellerTrust }, b: { breaches: number; t: SellerTrust }) {
  return (a.breaches > 0 ? 1 : 0) - (b.breaches > 0 ? 1 : 0) || a.t.tier - b.t.tier || rankValue(b.t) - rankValue(a.t) ||
    a.t.linkedReceipts30d - b.t.linkedReceipts30d || b.t.trustedBuyers - a.t.trustedBuyers;
}

/** 给第二层卖家的公开提示（推荐列表补位时显示，买家代理一眼能看到）。Warnings shown for tier-2 sellers. */
export function trustWarnings(x: SellerTrust): string[] {
  const w: string[] = [];
  if (x.washSuspect) w.push(`suspected_wash_trading: ${x.linkedReceipts30d} receipt(s) in the last 30 days were paid by wallets the seller funded or paid back; its score is discounted and it ranks below clean sellers`);
  if (x.unclearedLosses > 0) w.push(`lost_dispute: ${x.unclearedLosses} lost dispute(s) not yet cleared by later trusted reviews`);
  return w;
}

// ---------------------------------------------------------------- 列表编排（2026-12-16 第三轮，GPT-6.3 审过的简化方案）
// 不按份额触发轮换（份额能被刷），改为：每个买家每天有 20% 的概率（按买家+日期稳定随机，刷新请求改变不了）
// 第一位给一个合格新人；合格 = 第一层、新人（可信成交 <5）、没违约、有退款承诺。最后一位照旧是新人名额，顺延给还没出现的新人。
export const EXPLORE_SHARE = 5; // 1/5 = 20%
export type Slot = "ranked" | "newcomer" | "explore";
export interface ListRow { agent: Address; t: SellerTrust; breaches: number; pledgeHours: number }
export const eligibleNewcomer = (r: ListRow) => r.t.newcomer && r.t.tier === 1 && r.breaches === 0 && r.pledgeHours > 0;
/** rows 已按排名排好。explore：这个买家今天是否抽中探索位（调用方用买家+日期的哈希决定）。 */
export function arrangeList(rows: ListRow[], n: number, exposure: Map<Address, number>, explore: boolean): { row: ListRow; slot: Slot }[] {
  const byExposure = (a: ListRow, b: ListRow) => (exposure.get(a.agent) ?? 0) - (exposure.get(b.agent) ?? 0);
  let list: { row: ListRow; slot: Slot }[] = rows.slice(0, n).map((row): { row: ListRow; slot: Slot } => ({ row, slot: "ranked" }));
  if (explore) {
    const pick = rows.filter(eligibleNewcomer).sort(byExposure)[0];
    if (pick && list[0]?.row !== pick) list = [{ row: pick, slot: "explore" as Slot }, ...list.filter((x) => x.row !== pick)].slice(0, n);
    else if (pick) list[0].slot = "explore";
  }
  if (list.length >= n) {
    const shown = new Set(list.map((x) => x.row.agent));
    const cand = rows.filter((r) => eligibleNewcomer(r) && !shown.has(r.agent)).sort(byExposure)[0];
    if (cand) list = [...list.slice(0, n - 1), { row: cand, slot: "newcomer" as Slot }];
  }
  for (const x of list) if (x.slot !== "ranked") exposure.set(x.row.agent, (exposure.get(x.row.agent) ?? 0) + 1);
  return list;
}
export const NEWCOMER_NOTE = "new seller: fewer than 5 trusted sales";
