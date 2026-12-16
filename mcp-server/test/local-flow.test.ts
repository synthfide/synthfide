// 在本地 anvil（chainId 设成 84532，冒充 Base Sepolia）上部署不托管资金版，经 MCP 工具跑完整流程：
// 注册、退款承诺、按信誉推荐 + 推荐凭证、x402 同款签名付款（tUSDC）、直接付款（tUSDT）、评价、
// 纠纷（抽签、密封投票、公开、结案）、卖方退款、违约标记、推荐费账单。每一步都核对合约里没有钱。
// Full flow on a local anvil (chain id 84532) through the MCP tools. Needs anvil and the Foundry build in ../out.
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createPublicClient, createWalletClient, http, parseAbi, type Abi, type Address, type Hex } from "viem";
import { generatePrivateKey, privateKeyToAccount } from "viem/accounts";
import { baseSepolia } from "viem/chains";
import { connect } from "./helpers.js";

const ANVIL = process.env.ANVIL_BIN || "anvil";
const OUT = new URL("../../out/RegistryDeployer.sol/RegistryDeployer.json", import.meta.url);
const ready = spawnSync(ANVIL, ["--version"]).status === 0 && existsSync(OUT);
const PORT = 18546;
const RPC = `http://127.0.0.1:${PORT}`;

async function rpc(method: string, params: unknown[] = []) {
  const r = await fetch(RPC, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
  const j = (await r.json()) as { result?: unknown; error?: { message: string } };
  if (j.error) throw new Error(j.error.message);
  return j.result;
}
const warp = async (seconds: number) => { await rpc("evm_increaseTime", [seconds]); await rpc("evm_mine"); };

describe.skipIf(!ready)("local chain: non-custodial registry through MCP", { timeout: 120_000 }, () => {
  let anvil: ChildProcess;
  // 每次运行随机生成一次性私钥，不在仓库里保存任何私钥。
  const keys = Object.fromEntries(["deployer", "ops", "ref", "treasury", "good", "shady", "b1", "b2", "b3", "v1", "v2", "v3"].map((k) => [k, generatePrivateKey()])) as Record<string, Hex>;
  const addr = (k: string) => privateKeyToAccount(keys[k]).address;
  const env: Record<string, string> = {};
  const S: Record<string, Awaited<ReturnType<typeof connect>>> = {};
  const transcript: string[] = [];
  let usdc: Address, usdt: Address, registry: Address;

  const ok = async (who: string, name: string, args: Record<string, unknown> = {}) => {
    const r = await S[who].call(name, args);
    transcript.push(r.text);
    if (r.isError) throw new Error(`${who} ${name} failed: ${r.text}`);
    return r.json;
  };
  const bad = async (who: string, name: string, args: Record<string, unknown> = {}) => {
    const r = await S[who].call(name, args);
    transcript.push(r.text);
    expect(r.isError, `${name} should fail`).toBe(true);
    return r.text;
  };
  const registryHolds = async () => {
    const b = await ok("reader", "get_balances", { address: registry });
    return [b.tUSDC, b.tUSDT];
  };

  beforeAll(async () => {
    anvil = spawn(ANVIL, ["--chain-id", "84532", "--port", String(PORT), "--base-fee", "1000000", "--silent"], { stdio: "ignore" });
    for (let i = 0; i < 120; i++) {
      try { await rpc("eth_chainId"); break; } catch { await new Promise((r) => setTimeout(r, 250)); }
    }
    for (const k of Object.keys(keys)) await rpc("anvil_setBalance", [addr(k), "0x16345785D8A0000"]);
    // 服务器把并发读取合并成 Multicall3 调用；本地链上没有，从 Base Sepolia 复制它的公开代码过来。
    const mc = "0xcA11bde05977b3631167028862bE2a173976CA11";
    let code: { result: string } | undefined;
    for (let i = 0; i < 5 && !code; i++) {
      try {
        code = (await (await fetch(process.env.FORK_RPC_URL || "https://sepolia.base.org", {
          method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getCode", params: [mc, "latest"] }),
        })).json()) as { result: string };
      } catch { await new Promise((r) => setTimeout(r, 2000)); }
    }
    if (!code) throw new Error("could not fetch Multicall3 code from Base Sepolia");
    await rpc("anvil_setCode", [mc, code.result]);
    const art = JSON.parse(readFileSync(OUT, "utf8"));
    const pub = createPublicClient({ chain: baseSepolia, transport: http(RPC) });
    const wallet = createWalletClient({ account: privateKeyToAccount(keys.deployer), chain: baseSepolia, transport: http(RPC) });
    const hash = await wallet.deployContract({ abi: art.abi as Abi, bytecode: art.bytecode.object, args: [addr("ops"), addr("ref"), addr("treasury"), [addr("v1"), addr("v2"), addr("v3")]] });
    const rc = await pub.waitForTransactionReceipt({ hash });
    const read = (fn: string) => pub.readContract({ address: rc.contractAddress!, abi: art.abi, functionName: fn }) as Promise<Address>;
    [registry, usdc, usdt] = await Promise.all([read("registry"), read("usdc"), read("usdt")]);
    Object.assign(env, { SYNTHFIDE_RPC_URL: RPC, SYNTHFIDE_REGISTRY: registry, SYNTHFIDE_USDC: usdc, SYNTHFIDE_USDT: usdt, SYNTHFIDE_FROM_BLOCK: String(rc.blockNumber) });
    S.reader = await connect(env);
    S.official = await connect({ ...env, SYNTHFIDE_REFERRAL_KEY: keys.ref }); // 官方推荐服务：只有凭证签名钥匙，没有钱包
    for (const k of ["good", "shady", "b1", "b2", "b3", "v1", "v2", "v3"]) S[k] = await connect({ ...env, SYNTHFIDE_PRIVATE_KEY: keys[k] });
    await warp(10); // 评审员必须在纠纷之前就在名单里
  });
  afterAll(async () => {
    await Promise.all(Object.values(S).map((s) => s.close()));
    anvil?.kill();
  });

  const card = (o: unknown) => "data:application/json;base64," + Buffer.from(JSON.stringify(o)).toString("base64");
  const decide = async (disputeId: number, fault: boolean[]) => {
    await rpc("evm_mine"); // 抽签种子是开纠纷后下一个区块的哈希
    const salts: string[] = [];
    for (const [i, f] of fault.entries()) salts.push((await ok(`v${i + 1}`, "commit_vote", { disputeId, sellerAtFault: f })).salt);
    expect((await ok("reader", "get_dispute_votes", { disputeId })).votes.every((v: any) => v.vote === "committed_hidden")).toBe(true);
    const d = await ok("reader", "get_dispute", { disputeId });
    await warp(Math.ceil((Date.parse(d.commitEndsAt) - Date.parse(d.chainTime)) / 1000) + 1);
    for (const [i, f] of fault.entries()) await ok(`v${i + 1}`, "reveal_vote", { disputeId, sellerAtFault: f, salt: salts[i] });
    await warp(3601);
    return ok("b2", "resolve_dispute", { disputeId });
  };

  it("runs the whole market and never holds money", async () => {
    const info = await ok("reader", "network_info");
    expect(info.chainId).toBe(84532);
    expect(info.referralFees).toMatchObject({ rate: "1%", monthlyCapPerSeller: "$99" });
    expect(info.reviewers).toBe(3);
    expect(info.referralFees.payTo).toBe(addr("treasury")); // 收款地址和运营方分开
    expect(info.operator).toBe(addr("ops"));

    // 卖方注册：一个守信，一个不守信；两个都公开承诺退款
    await ok("good", "register_agent", { metadataURI: card({ name: "Good translator", skills: ["translate"] }) });
    await ok("good", "set_refund_pledge", { hours: 48 });
    await ok("shady", "register_agent", { metadataURI: card({ name: "Shady translator", skills: ["translate"] }) });
    await ok("shady", "set_refund_pledge", { hours: 24 });
    for (const b of ["b1", "b2", "b3", "good", "shady"]) await ok(b, "get_test_tokens");

    // 官方推荐：按信誉排序，附带给 b1 的推荐凭证
    const rec = await ok("official", "recommend_agents", { query: "translat", buyer: addr("b1") });
    expect(rec.count).toBe(2);
    const refGood = rec.agents.find((a: any) => a.agent === addr("good")).referral;
    const refShady = rec.agents.find((a: any) => a.agent === addr("shady")).referral;
    expect(refGood.buyer).toBe(addr("b1"));
    expect((await ok("reader", "recommend_agents", { query: "translat" })).agents[0].referral).toBeNull(); // 没有签名钥匙就不发凭证

    // b1 用 tUSDC 签名付款（和 x402 同一种签名），钱直接到卖方
    const before = await ok("reader", "get_balances", { address: addr("good") });
    const p1 = await ok("b1", "pay_agent", { agent: addr("good"), amount: "10", token: "USDC", jobRef: "order-1", referral: refGood });
    expect(p1.method).toBe("eip3009_authorization");
    expect(p1.receipt).toMatchObject({ source: "eip3009_authorization", referred: true, billableReferral: true, refundPledgeHours: 48 });
    expect(Number((await ok("reader", "get_balances", { address: addr("good") })).tUSDC) - Number(before.tUSDC)).toBe(10);
    expect(await registryHolds()).toEqual(["0", "0"]);
    // 同一个订单号重试不会重复付款；收款地址对不上就拒付；null 不会被当成 0 号收据
    const again = await ok("b1", "pay_agent", { agent: addr("good"), amount: "10", token: "USDC", jobRef: "order-1" });
    expect(again).toMatchObject({ alreadyPaid: true, receiptId: p1.receiptId });
    expect(await bad("b1", "pay_agent", { agent: addr("good"), amount: "11", token: "tUSDC", jobRef: "order-1" })).toMatch(/already used for a different payment/);
    expect(await bad("shady", "update_agent", { metadataURI: "data:,x", payTo: registry })).toMatch(/cannot be the registry/);
    expect(await bad("b1", "pay_agent", { agent: addr("good"), amount: "1", expectedPayTo: addr("shady") })).toMatch(/payout address is now/);
    expect(await bad("b1", "pay_agent", { agent: addr("good"), amount: "1", maxRefundHours: 24 })).toMatch(/refund pledge is now 48 hours/);
    expect(await bad("b1", "review_receipt", { receiptId: null, score: 5 })).not.toMatch(/already/);
    await ok("b1", "review_receipt", { receiptId: p1.receiptId, score: 5 });
    expect(await bad("b1", "review_receipt", { receiptId: p1.receiptId, score: 1 })).toMatch(/already reviewed/);

    // b2 用 tUSDT（不返回 bool 的那种）付款：精确授权后直接转账
    const p2 = await ok("b2", "pay_agent", { agent: addr("good"), amount: "20", token: "USDT" });
    expect(p2.method).toBe("direct_transfer");
    expect(p2.approvalTxs.length).toBe(1);
    await ok("b2", "review_receipt", { receiptId: p2.receiptId, score: 4 });
    expect(await bad("b3", "review_receipt", { receiptId: p2.receiptId, score: 1 })).toMatch(/belongs to buyer/);
    const g1 = await ok("reader", "get_agent", { agent: addr("good") });
    expect(g1.reputation).toMatchObject({ reviewCount: 2, distinctBuyers: 2, paidVolume: "$30" });
    expect(g1.reputation.score).toBeCloseTo((5 * 10 + 4 * 20) / 30, 1);

    // b1 经推荐向 shady 付 30 tUSDT，不满意，发起纠纷，三名评审员都判卖方有错
    const p3 = await ok("b1", "pay_agent", { agent: addr("shady"), amount: "30", token: "USDT", referral: refShady });
    const d0 = await ok("b1", "open_dispute", { receiptId: p3.receiptId, evidenceURI: "data:text/plain,translation%20never%20delivered" });
    expect(d0.refundPledgeHours).toBe(24);
    const r0 = await decide(d0.disputeId, [true, true, true]);
    expect(r0.status).toBe("AgentAtFault");
    expect(r0.refundDeadline).not.toBeNull();
    // shady 把 b3 的地址填成自己的收款地址，b3 也不会被当成“卖家本人”去替它退款
    await ok("shady", "update_agent", { metadataURI: card({ name: "Shady translator", skills: ["translate"] }), payTo: addr("b3") });
    expect(await bad("b3", "refund_buyer", { disputeId: d0.disputeId })).toMatch(/onBehalfOfSeller/);
    await ok("shady", "update_agent", { metadataURI: card({ name: "Shady translator", skills: ["translate"] }), payTo: addr("shady") });
    // shady 不退款；过了期限，任何人都可以标记违约
    expect(await bad("b2", "mark_breach", { disputeId: d0.disputeId })).toMatch(/deadline has not passed/);
    await warp(24 * 3600 + 5);
    await ok("b2", "mark_breach", { disputeId: d0.disputeId });
    const s1 = await ok("reader", "get_agent", { agent: addr("shady") });
    expect(s1.reputation.score).toBe(0);
    expect(s1.badges).toEqual({ refundPledge: false, breachedRefundPledge: true });
    expect((await ok("reader", "get_dispute", { disputeId: d0.disputeId })).breached).toBe(true);

    // b2 向 good 付 5 tUSDC 后起纠纷，2 比 1 判 good 有错，good 主动退款（钱从 good 直接到 b2）
    const p4 = await ok("b2", "pay_agent", { agent: addr("good"), amount: "5" });
    const d1 = await ok("b2", "open_dispute", { receiptId: p4.receiptId, evidenceURI: "data:text/plain,wrong%20language" });
    expect((await decide(d1.disputeId, [true, true, false])).status).toBe("AgentAtFault");
    const votes = await ok("reader", "get_dispute_votes", { disputeId: d1.disputeId });
    expect(votes.votes.map((v: any) => v.vote).sort()).toEqual(["seller_at_fault", "seller_at_fault", "seller_not_at_fault"]);
    // 别的钱包默认不能替 good 退款（防止花错钱）
    expect(await bad("shady", "refund_buyer", { disputeId: d1.disputeId })).toMatch(/onBehalfOfSeller/);
    const b2Before = Number((await ok("reader", "get_balances", { address: addr("b2") })).tUSDC);
    await ok("good", "refund_buyer", { disputeId: d1.disputeId });
    expect(Number((await ok("reader", "get_balances", { address: addr("b2") })).tUSDC) - b2Before).toBe(5);
    expect(await bad("b2", "mark_breach", { disputeId: d1.disputeId })).toMatch(/no refund is due/i);
    const g2 = await ok("reader", "get_agent", { agent: addr("good") });
    expect(g2.reputation).toMatchObject({ disputesLost: 1, refundPledgeBreaches: 0, lostDisputeVolume: "$5" });
    expect(g2.reputation.score).toBeCloseTo(130 / 35, 1);
    expect(await registryHolds()).toEqual(["0", "0"]);

    // 推荐：违约的 shady 默认不出现；要求包含时排在后面，分数 0
    const rec2 = await ok("official", "recommend_agents", { query: "translat" });
    expect(rec2.agents.map((a: any) => a.agent)).toEqual([addr("good")]);
    const rec3 = await ok("reader", "recommend_agents", { includeBreached: true });
    expect(rec3.agents.map((a: any) => a.agent)).toEqual([addr("good"), addr("shady")]);

    // 卖家签回执受单次上限约束
    expect(await bad("good", "sign_seller_receipt", { buyer: addr("b3"), amount: "5000", jobRef: "x", paidAt: 1, paymentTx: "0x" + "ab".repeat(32) })).toMatch(/per-call cap/);
    // 没有真实付款交易就不签；b2 在登记处之外直接转 3 tUSDT 给 good 之后才签
    expect(await bad("good", "sign_seller_receipt", { buyer: addr("b2"), amount: "3", jobRef: "elsewhere-1", paymentTx: "0x" + "cd".repeat(32) })).toMatch(/cannot be verified/);
    const b2wallet = createWalletClient({ account: privateKeyToAccount(keys.b2), chain: baseSepolia, transport: http(RPC) });
    const outside = await b2wallet.writeContract({ address: usdt, abi: parseAbi(["function transfer(address to, uint256 value)"]), functionName: "transfer", args: [addr("good"), 3_000_000n] });
    await createPublicClient({ chain: baseSepolia, transport: http(RPC) }).waitForTransactionReceipt({ hash: outside });
    expect(await bad("good", "sign_seller_receipt", { buyer: addr("b2"), amount: "4", token: "USDT", jobRef: "elsewhere-1", paymentTx: outside })).toMatch(/does not move/);
    const sig = await ok("good", "sign_seller_receipt", { buyer: addr("b2"), amount: "3", token: "USDT", jobRef: "elsewhere-1", paymentTx: outside });
    expect(sig.paymentVerified).toBe(true);
    const rec4 = await ok("b2", "record_seller_receipt", { agent: addr("good"), amount: "3", token: "USDT", jobRef: "elsewhere-1", paidAt: sig.paidAt, paymentTx: sig.paymentTx, sellerSignature: sig.sellerSignature });
    expect((await ok("reader", "get_receipt", { receiptId: rec4.receiptId })).source).toBe("seller_receipt");
    expect(await bad("b2", "review_receipt", { receiptId: rec4.receiptId, score: 5 })).toMatch(/cannot be reviewed/);

    // 推荐费账单：免费期内 0；91 天后的新客户按 1% 计
    const bill0 = await ok("reader", "billing_summary", { agent: addr("good") });
    expect(bill0.months.every((m: any) => m.fee === "$0")).toBe(true);
    expect(bill0.months.reduce((n: number, m: any) => n + m.referredReceipts, 0)).toBe(1);
    await warp(91 * 86400);
    const refB3 = (await ok("official", "recommend_agents", { buyer: addr("b3") })).agents[0].referral;
    await ok("b3", "get_test_tokens");
    await ok("b3", "pay_agent", { agent: addr("good"), amount: "200", referral: refB3 });
    const bill1 = await ok("reader", "billing_summary", { agent: addr("good") });
    const last = bill1.months[bill1.months.length - 1];
    expect(last).toMatchObject({ referredReceipts: 1, billableVolume: "$200", fee: "$2", capped: false });
    expect(bill1.payTo).toBe(addr("treasury"));
    // 老客户 b1 过了 30 天再经推荐付款，不计费
    const refB1 = (await ok("official", "recommend_agents", { buyer: addr("b1") })).agents[0].referral;
    await ok("b1", "get_test_tokens");
    const p6 = await ok("b1", "pay_agent", { agent: addr("good"), amount: "50", referral: refB1 });
    expect(p6.receipt.billableReferral).toBe(false);

    const list = await ok("reader", "list_receipts", { agent: addr("good") });
    expect(list.matches).toBe(6);
    expect(await registryHolds()).toEqual(["0", "0"]);

    // 输出里不能出现任何私钥
    const all = transcript.join("\n").toLowerCase();
    for (const k of Object.values(keys)) expect(all).not.toContain(k.slice(2).toLowerCase());
  });
});
