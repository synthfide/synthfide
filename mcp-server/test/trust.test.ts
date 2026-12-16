// 可信排名的纯函数测试：刷单降权、败诉分层与恢复、薅退款买家、同一对买卖双方封顶。
import { describe, expect, it } from "vitest";
import { getAddress, type Address } from "viem";
import { arrangeList, computeTrust, trustOrder, trustWarnings, type ListRow, type SellerTrust, type DisputeRow, type ReceiptRow, type Transfer } from "../src/trust.js";

const a = (n: number) => getAddress("0x" + n.toString(16).padStart(40, "0")) as Address;
const ZERO = a(0);
const DAY = 86400, $ = (x: number) => BigInt(x * 1e6);
const T0 = 100 * DAY;
const SELLER = a(1), HONEST = a(2), NEW = a(3);
const sellers = new Map([[SELLER, SELLER], [HONEST, HONEST], [NEW, NEW]]);
let rid = 0;
const rec = (buyer: Address, agent: Address, usd: number, t: number, score: number): ReceiptRow => ({ id: rid++, buyer, agent, payTo: agent, token: a(99), amount: $(usd), usdValue: $(usd), paidAt: t, source: 0, score, voided: false, disputed: false });
const mint = (to: Address, t: number): Transfer => ({ token: a(99), from: ZERO, to, value: $(1000), time: t });

describe("trust ranking", () => {
  it("discounts wash trades funded by the seller and keeps honest diverse buyers", () => {
    rid = 0;
    const socks = [a(10), a(11), a(12)], buyers = [a(20), a(21), a(22), a(23)];
    const transfers: Transfer[] = [mint(SELLER, 0), ...buyers.map((b) => mint(b, 0))];
    const receipts: ReceiptRow[] = [];
    for (const s of socks) { transfers.push({ token: a(99), from: SELLER, to: s, value: $(50), time: T0 - 100 }); receipts.push(rec(s, SELLER, 50, T0, 5)); }
    // 两跳：卖家 → 中间人 → 马甲
    transfers.push({ token: a(99), from: SELLER, to: a(30), value: $(50), time: T0 - 200 }, { token: a(99), from: a(30), to: a(13), value: $(50), time: T0 - 100 });
    receipts.push(rec(a(13), SELLER, 50, T0, 5));
    // 老实卖家：4 个老钱包买家，各自还买过别家
    for (const b of buyers) { receipts.push(rec(b, HONEST, 20, T0, 5)); receipts.push(rec(b, NEW, 10, T0, 4)); }
    const t = computeTrust(sellers, receipts, [], transfers, T0 + DAY);
    const s = t.get(SELLER)!, h = t.get(HONEST)!;
    expect(s.trustedBuyers).toBe(0);
    expect(s.flaggedReceipts.every((f) => f.reasons.some((x) => x.startsWith("funded_by_seller")))).toBe(true);
    expect(s.flaggedReceipts.filter((f) => f.reasons.includes("funded_by_seller_2hop"))).toHaveLength(1);
    expect(s.flaggedReceipts).toHaveLength(4);
    expect(h.trustedBuyers).toBe(4);
    expect(h.trustScore).toBeGreaterThan(4.5);
    expect(s.washSuspect).toBe(true); // 关联收据 4 张 → 进第二层，排在新人后面
    expect(s.tier).toBe(2);
    expect(s.newcomer).toBe(false);
    expect(t.get(NEW)!.tier).toBe(1);
    expect(trustWarnings(s)[0]).toMatch(/^suspected_wash_trading: 4 receipt/);
    expect(trustWarnings(t.get(NEW)!)).toEqual([]);
  });

  it("puts a seller with an uncleared lost dispute below a seller with no history, and lets it recover", () => {
    rid = 0;
    const buyers = Array.from({ length: 8 }, (_, i) => a(40 + i));
    const transfers = buyers.map((b) => mint(b, 0));
    const receipts: ReceiptRow[] = [];
    for (const b of buyers.slice(0, 3)) receipts.push(rec(b, SELLER, 20, T0, 5), rec(b, HONEST, 10, T0, 5));
    const lostId = rid; receipts.push(rec(buyers[3], SELLER, 20, T0, 0)); receipts.push(rec(buyers[3], HONEST, 10, T0, 5));
    const disputes: DisputeRow[] = [{ receiptId: lostId, status: 2, resolvedAt: T0 + DAY, refunded: true }];
    let t = computeTrust(sellers, receipts, disputes, transfers, T0 + 2 * DAY);
    expect(t.get(SELLER)!.tier).toBe(2);
    expect(trustOrder({ breaches: 0, t: t.get(NEW)! }, { breaches: 0, t: t.get(SELLER)! })).toBeLessThan(0);
    // 30 天后又有 5 个不同可信买家 ≥4 星 → 回到第一层
    for (const b of buyers.slice(3)) receipts.push(rec(b, NEW, 10, T0 + 2 * DAY, 5), rec(b, SELLER, 20, T0 + 3 * DAY, 5));
    t = computeTrust(sellers, receipts, disputes, transfers, T0 + 32 * DAY);
    expect(t.get(SELLER)!.tier).toBe(1);
    // 只过了 30 天但好评不够 5 个：仍在第二层
    t = computeTrust(sellers, receipts.slice(0, -1), disputes, transfers, T0 + 32 * DAY);
    expect(t.get(SELLER)!.tier).toBe(2);
  });

  it("discounts a refund farmer's reviews and caps a buyer-seller pair at $50 per 30 days", () => {
    rid = 0;
    const farmer = a(60), loyal = a(61);
    const transfers = [mint(farmer, 0), mint(loyal, 0)];
    const receipts: ReceiptRow[] = [];
    const disputes: DisputeRow[] = [];
    for (let i = 0; i < 4; i++) { const id = rid; receipts.push(rec(farmer, i % 2 ? HONEST : NEW, 10, T0 + i, 0)); disputes.push({ receiptId: id, status: 3, resolvedAt: T0 + DAY, refunded: false }); }
    receipts.push(rec(farmer, SELLER, 50, T0 + 10, 1));
    receipts.push(rec(loyal, SELLER, 50, T0 + 10, 5), rec(loyal, SELLER, 50, T0 + 20, 5), rec(loyal, HONEST, 5, T0, 5));
    const t = computeTrust(sellers, receipts, disputes, transfers, T0 + 2 * DAY).get(SELLER)!;
    expect(t.flaggedReceipts.find((f) => f.buyer === farmer)!.reasons).toContain("refund_farmer");
    // 忠实买家第二笔被同一对 $50 封顶吃掉；农夫的 1 星只按 0.2 计：(250+10+30)/(50+10+10)=4.14，不打折会是 3.0
    expect(t.trustScore!).toBe(4.14);
  });

  it("lets a repeat customer count, and a seller-funded sock cannot vouch for another seller", () => {
    rid = 0;
    const loyal = a(70), sock = a(71), mid = a(72);
    const transfers: Transfer[] = [mint(loyal, 0), mint(SELLER, 0), { token: a(99), from: SELLER, to: mid, value: $(60), time: T0 - 5 * DAY }, { token: a(99), from: mid, to: sock, value: $(60), time: T0 - 4 * DAY }];
    // 回头客：只在 HONEST 买，3 单相隔 ≥7 天 → 免除“只买这家”
    const receipts = [rec(loyal, HONEST, 10, T0, 5), rec(loyal, HONEST, 10, T0 + 4 * DAY, 5), rec(loyal, HONEST, 10, T0 + 8 * DAY, 5)];
    // 马甲：钱经两跳来自 SELLER，先在 HONEST 买一单，再给 SELLER 刷单
    receipts.push(rec(sock, HONEST, 5, T0 + 9 * DAY, 5), rec(sock, SELLER, 50, T0 + 9 * DAY, 5));
    const t = computeTrust(sellers, receipts, [], transfers, T0 + 10 * DAY);
    const h = t.get(HONEST)!;
    expect(h.trustedBuyers).toBe(1); // 只有回头客，马甲因为它在 SELLER 的那单是关联订单，不算跨店消费
    expect(h.flaggedReceipts.find((f) => f.buyer === sock)!.reasons).toContain("only_this_seller");
    expect(h.flaggedReceipts.some((f) => f.buyer === loyal)).toBe(false);
    // 只有 2 单或间隔不够 7 天的不算回头客
    const t2 = computeTrust(sellers, receipts.slice(0, 2), [], transfers, T0 + 10 * DAY).get(HONEST)!;
    expect(t2.trustedBuyers).toBe(0);
  });

  it("ignores out-of-order second hops, public hubs and seller-attested receipts", () => {
    rid = 0;
    const b = a(80), mid = a(81), hub = a(82);
    const transfers: Transfer[] = [mint(b, 0), mint(SELLER, 0),
      { token: a(99), from: mid, to: b, value: $(50), time: T0 - 3 * DAY }, { token: a(99), from: SELLER, to: mid, value: $(50), time: T0 - 2 * DAY }, // 第二跳早于第一跳
      { token: a(99), from: SELLER, to: hub, value: $(50), time: T0 - 2 * DAY }, { token: a(99), from: hub, to: b, value: $(50), time: T0 - DAY }];
    for (let i = 0; i < 25; i++) transfers.push({ token: a(99), from: hub, to: a(200 + i), value: 1n, time: 1 }); // hub 给很多地址打过钱
    const receipts = [rec(b, SELLER, 50, T0, 5), rec(b, HONEST, 10, T0, 5)];
    const attested = rec(a(83), NEW, 10, T0, 5); attested.source = 2; receipts.push(attested);
    const t = computeTrust(sellers, receipts, [], [...transfers, mint(a(83), 0)], T0 + DAY);
    expect(t.get(SELLER)!.flaggedReceipts.some((f) => f.reasons.some((x) => x.startsWith("funded")))).toBe(false);
    expect(t.get(NEW)!.trustedBuyers).toBe(0);
    expect(t.get(NEW)!.flaggedReceipts[0].reasons).toContain("seller_attested");
  });

  it("arranges the list: explore slot first for an eligible newcomer, newcomer slot rolls over, unsafe newcomers never promoted", () => {
    const st = (o: Partial<SellerTrust>): SellerTrust => ({ agent: ZERO, tier: 1, washSuspect: false, linkedReceipts30d: 0, unclearedLosses: 0, trustScore: null, trustedBuyers: 0, trustedTx: 0, newcomer: true, flaggedReceipts: [], ...o });
    const row = (n: number, o: Partial<SellerTrust>, pledgeHours = 48, breaches = 0): ListRow => ({ agent: a(300 + n), t: st(o), breaches, pledgeHours });
    const big = row(1, { newcomer: false, trustScore: 4.9, trustedTx: 40 }), mid = row(2, { newcomer: false, trustScore: 4.6, trustedTx: 9 });
    const n1 = row(3, {}), n2 = row(4, {}), noPledge = row(5, {}, 0), suspect = row(6, { tier: 2, washSuspect: true, newcomer: false });
    const rows = [big, mid, n1, n2, noPledge, suspect];
    // 不探索、只给 3 家：前 2 名照排，最后一位给曝光最少、还没出现的新人
    let l = arrangeList(rows, 3, new Map([[n1.agent, 1]]), false);
    expect(l.map((x) => [x.row, x.slot])).toEqual([[big, "ranked"], [mid, "ranked"], [n2, "newcomer"]]);
    // 新人已在前列时名额不重复占用
    expect(arrangeList(rows, 4, new Map(), false).map((x) => x.slot)).toEqual(["ranked", "ranked", "ranked", "ranked"]);
    // 探索：曝光最少的合格新人上第一位；没退款承诺的新人永远不会被提上来
    const exp = new Map([[n2.agent, 1]]);
    l = arrangeList(rows, 4, exp, true);
    expect(l[0]).toEqual({ row: n1, slot: "explore" });
    expect(l.some((x) => x.row === noPledge && x.slot !== "ranked")).toBe(false);
    expect(l.map((x) => x.row)).toContain(big);
    // 只有可疑卖家和老卖家时不探索
    l = arrangeList([big, suspect], 4, new Map(), true);
    expect(l.map((x) => x.slot)).toEqual(["ranked", "ranked"]);
  });
});
