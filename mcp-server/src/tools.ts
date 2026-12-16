import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import {
  decodeEventLog,
  toEventSelector,
  encodeAbiParameters,
  formatUnits,
  getAddress,
  hashTypedData,
  hexToSignature,
  isAddress,
  keccak256,
  parseAbi,
  parseEventLogs,
  stringToHex,
  toHex,
  zeroHash,
  type Abi,
  zeroAddress,
  type Address,
  type Hex,
  type Log,
} from "viem";
import { randomBytes } from "node:crypto";
import { createRequire } from "node:module";
import { z } from "zod";
import { registryAbi } from "./abi.js";
import { blockscoutSource, LogStore, rpcSource, type Integrity, type RawLog } from "./data.js";
import { Chain, UserFacingError } from "./chain.js";
import { arrangeList, computeTrust, EXPLORE_SHARE, NEWCOMER_NOTE, trustOrder, trustWarnings, TRUST, type DisputeRow, type ReceiptRow, type Transfer } from "./trust.js";
import { DISPATCH, drawSeed, drawSeller, ladderOf, paymentTerms, qualityLowerBound, type Candidate } from "./dispatch.js";
import { BASE_SEPOLIA_CHAIN_ID, EXPLORER, USDC_DECIMALS, redact, type Config } from "./config.js";

export const SERVER_NAME = "synthfide";
// 版本号从 package.json 读，和 npm 上的版本保持一致。Version comes from package.json.
/** 首批卖家名单（按收款地址），只用于展示。Founding Seller list keyed by payTo; display only. */
const FOUNDING: Set<string> = (() => {
  const raw = createRequire(import.meta.url)("../founding-sellers.json") as { sellers?: { payTo?: string; revoked?: boolean }[] };
  return new Set((raw.sellers ?? []).filter((x) => x.payTo && isAddress(x.payTo, { strict: false }) && !x.revoked).map((x) => getAddress(x.payTo!)));
})();
export const SERVER_VERSION: string = (createRequire(import.meta.url)("../package.json") as { version: string }).version;

export const SERVER_INSTRUCTIONS = `Synthfide: a reputation and refund-pledge registry for AI agents (sellers) on Base Sepolia TESTNET only (test tokens, no real value).
The registry never holds anyone's money: a payment goes buyer -> seller in the same transaction; a refund goes seller -> buyer.
- Use recommend_agents or get_agent before paying someone. Reviews come only from real on-chain payments, weighted by amount; a lost dispute counts as 0 stars; a broken refund pledge sets the score to 0 for good. Ranking never depends on whether a seller pays referral fees.
- pay_agent pays a seller (tUSDC via a signed EIP-3009 authorization, the same signature x402 uses; tUSDT via a direct transfer) and returns a receipt id. Pass the referral voucher from recommend_agents if you have one.
- Only the buyer on a receipt can review it (1-5) or open a dispute within the dispute window. Randomly drawn reviewers decide with sealed votes.
- If the seller loses and had a refund pledge, it must refund within the pledged hours (refund_buyer) or anyone can mark_breach.
Read tools need no key. Write tools need SYNTHFIDE_PRIVATE_KEY in the server environment. Amounts are decimal strings like "12.5".`;

const STATUS = ["None", "Open", "AgentAtFault", "AgentCleared", "NoQuorum"];
const SOURCE = ["direct", "eip3009_authorization", "seller_receipt"];
const address = z.string().refine((s) => isAddress(s, { strict: false }), "must be a 0x-prefixed 20-byte address").describe("0x-prefixed EVM address");
const amount = z.string().regex(/^\d+(\.\d{1,6})?$/, 'decimal amount, e.g. "12.5"').describe('Amount as a decimal string, e.g. "12.5"');
/** 只接受非负整数或纯数字字符串；null、空串、false 不会被悄悄变成 0。Strict: no null/""/false -> 0. */
const int = () => z.union([z.number().int(), z.string().regex(/^\d+$/).transform(Number)]).pipe(z.number().int().nonnegative());
const id = int();
const uri = z.string().min(1).max(2000);
const token = z.string().optional().describe('"USDC" (default), "USDT", or a token address accepted by the registry');
const referral = z
  .object({ buyer: address, agent: address, issuedAt: int(), expiresAt: int(), signature: z.string().regex(/^0x[0-9a-fA-F]+$/) })
  .optional()
  .describe("Referral voucher exactly as returned by recommend_agents (optional)");

/** 按位数把十进制字符串换成最小单位。Decimal string -> base units. */
export const parseAmount = (s: string, decimals = USDC_DECIMALS): bigint => {
  const [whole, frac = ""] = s.split(".");
  if (frac.length > decimals) throw new UserFacingError(`Too many decimals (max ${decimals}).`);
  return BigInt(whole) * 10n ** BigInt(decimals) + BigInt(frac.padEnd(decimals, "0") || "0");
};
const usd = (x: bigint) => `$${formatUnits(x, 6)}`;
const tx = (hash?: string) => (hash ? { hash, url: `${EXPLORER}/tx/${hash}` } : null);
const iso = (ts: bigint | number) => new Date(Number(ts) * 1000).toISOString();
const json = (v: unknown) => JSON.stringify(v, (_k, x) => (typeof x === "bigint" ? x.toString() : x), 2);

/** 解开 data: URI（JSON 或文本），其他链接返回 null。Decode a data: URI; other URIs return null. */
export function decodeDataUri(u: string): unknown {
  const m = /^data:([^,]*?)(;base64)?,(.*)$/s.exec(u);
  if (!m) return null;
  try {
    const text = (m[2] ? Buffer.from(m[3], "base64").toString("utf8") : decodeURIComponent(m[3])).slice(0, 8000);
    if (!/json/i.test(m[1])) return text;
    try { return JSON.parse(text); } catch { return text; }
  } catch {
    return null;
  }
}

export const toJobRef = (s?: string): Hex => (!s ? zeroHash : /^0x[0-9a-fA-F]{64}$/.test(s) ? (s as Hex) : keccak256(stringToHex(s)));
const freshJobRef = (): Hex => toHex(randomBytes(32));

/** 排序用的平滑分：没几笔评价的新卖家向 3 星靠拢，防止一笔 5 星就排第一。Smoothed score for ranking. */
const PRIOR_STARS = 3n;
const PRIOR_WEIGHT = 10_000_000n; // 相当于 10 美元的 3 星
export const rankScore = (weightedScore: bigint, weight: bigint) =>
  Number(((weightedScore + PRIOR_STARS * PRIOR_WEIGHT) * 100n) / (weight + PRIOR_WEIGHT)) / 100;

/** Base Sepolia 上支持 EIP-3009 的 Circle 测试 USDC。Circle's test USDC on Base Sepolia (supports EIP-3009). */
const EIP3009_TOKENS = new Set<Address>(["0x036CbD53842c5426634e7929541eC2318f3dCF7e"]);

const EIP712_DOMAIN_ABI = parseAbi([
  "function eip712Domain() view returns (bytes1 fields, string name, string version, uint256 chainId, address verifyingContract, bytes32 salt, uint256[] extensions)",
  "function name() view returns (string)",
  "function version() view returns (string)",
]);

type Row = Record<string, any>;
export type FeeTerms = { referralFeeBps: number; newClientDays: number; monthlyCapUsd: bigint; freeUntil: bigint };

/** 推荐费月账单：只算链上标为“可计费”的新客户付款；免费期内的不收；每月封顶。金额单位都是 6 位小数的美元。
 *  Monthly referral bill from billable receipts: free before freeUntil, rate in bps, capped per month. */
export function monthlyBill(receipts: { paidAt: bigint; usdValue: bigint }[], f: FeeTerms, onlyMonth?: string) {
  const months = new Map<string, { billableVolume: bigint; freeVolume: bigint; receipts: number }>();
  for (const r of receipts) {
    const m = new Date(Number(r.paidAt) * 1000).toISOString().slice(0, 7);
    if (onlyMonth && m !== onlyMonth) continue;
    const e = months.get(m) ?? { billableVolume: 0n, freeVolume: 0n, receipts: 0 };
    if (r.paidAt < f.freeUntil) e.freeVolume += r.usdValue;
    else e.billableVolume += r.usdValue;
    e.receipts += 1;
    months.set(m, e);
  }
  return [...months.entries()].sort().map(([month, e]) => {
    const raw = (e.billableVolume * BigInt(f.referralFeeBps)) / 10_000n;
    return { month, ...e, fee: raw > f.monthlyCapUsd ? f.monthlyCapUsd : raw, capped: raw > f.monthlyCapUsd };
  });
}
const EMPTY_REF = { buyer: "0x0000000000000000000000000000000000000000", agent: "0x0000000000000000000000000000000000000000", issuedAt: 0n, expiresAt: 0n, signature: "0x" } as const;

export function registerTools(server: McpServer, chain: Chain, config: Config): void {
  const d = chain.d;
  let params: Row | undefined;
  const getParams = async () => (params ??= tuple(await chain.read<readonly unknown[]>("params"), ["disputeWindow", "votingPeriod", "revealPeriod", "maxPledgeHours", "committeeSize", "minVoters", "maxVoters", "minPaymentUsd"]));
  const getFees = async () => (tuple(await chain.read<readonly unknown[]>("feeTerms"), ["referralFeeBps", "newClientDays", "monthlyCapUsd", "freeUntil"]));
  const now = async () => (await chain.publicClient.getBlock()).timestamp;

  function fail(msg: string): never {
    throw new UserFacingError(msg);
  }
  function tuple(v: readonly unknown[], names: string[]): Row {
    return Object.fromEntries(names.map((k, i) => [k, v[i]]));
  }

  /** 注册一个工具：先核对网络，出错返回 isError。Register a tool: network check first, errors become isError. */
  const tool = <S extends z.ZodRawShape>(name: string, title: string, description: string, input: S, write: boolean | "sign", fn: (a: z.infer<z.ZodObject<S>>) => Promise<unknown>) =>
    server.registerTool(
      name,
      {
        title,
        description: write === true ? `${description} Sends a Base Sepolia transaction from this server's wallet (needs SYNTHFIDE_PRIVATE_KEY).` : description,
        inputSchema: input,
        annotations: write ? { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true } : { readOnlyHint: true, openWorldHint: true },
      },
      (async (args: z.infer<z.ZodObject<S>>) => {
        try {
          await chain.ensureNetwork();
          return { content: [{ type: "text" as const, text: redact(json(await fn(args)), config.privateKey, config.referralKey) }] };
        } catch (e) {
          return { isError: true, content: [{ type: "text" as const, text: redact(e instanceof UserFacingError ? e.message : chain.describe(e), config.privateKey, config.referralKey) }] };
        }
      }) as never,
    );

  const resolveToken = async (t?: string): Promise<{ address: Address; symbol: string; decimals: number }> => {
    const key = (t ?? "USDC").trim();
    const a = /^t?usdc$/i.test(key) ? d.usdc : /^t?usdt$/i.test(key) ? d.usdt : isAddress(key, { strict: false }) ? getAddress(key) : fail(`Unknown token "${key}". Use "USDC", "USDT" or an address.`);
    const [ok, decimals, live] = await Promise.all([chain.read<boolean>("allowedToken", [a]), chain.read<number>("tokenDecimals", [a]), chain.read<number>("decimals", [], a)]);
    if (!ok) fail(`Token ${a} is not accepted by the registry.`);
    if (Number(decimals) !== Number(live)) fail(`Token ${a} now reports ${live} decimals but the registry recorded ${decimals}; refusing to move money.`);
    const symbol = a === d.usdc ? "tUSDC" : a === d.usdt ? "tUSDT" : a;
    return { address: a, symbol, decimals: Number(decimals) };
  };
  const me = () => chain.requireWallet().address;
  const capped = (value: bigint, decimals: number, what: string) => {
    if (value === 0n) fail("Amount must be greater than 0.");
    const asUsd = decimals >= 6 ? value / 10n ** BigInt(decimals - 6) : value * 10n ** BigInt(6 - decimals);
    if (asUsd > config.maxAmount) fail(`${what} of ${usd(asUsd)} exceeds this server's per-call cap of ${usd(config.maxAmount)} (SYNTHFIDE_MAX_AMOUNT).`);
  };

  // ---------------------------------------------------------------- 代理档案 / agent profile
  const profile = async (agent: Address) => {
    const [a, score] = await Promise.all([chain.read<Row>("getAgent", [agent]), chain.read<bigint>("reputationScore", [agent])]);
    const weight = (a.reviewWeight as bigint) + (a.lostVolume as bigint);
    return {
      agent,
      registered: a.registered,
      payTo: a.payTo,
      metadataURI: a.metadataURI,
      metadata: decodeDataUri(a.metadataURI) ?? undefined,
      refundPledge: a.pledgeHours > 0 ? { hours: a.pledgeHours, note: "If reviewers rule against this seller, it promises to refund within this many hours." } : null,
      badges: {
        refundPledge: a.pledgeHours > 0 && a.breaches === 0,
        breachedRefundPledge: a.breaches > 0,
      },
      // 只表示早期参与，不是信誉背书，不影响评分、排名、新人位、纠纷和防刷。Display only, not an endorsement.
      participation: {
        foundingSeller: a.registered && a.breaches === 0 && FOUNDING.has(getAddress(a.payTo)),
        note: "Founding Seller marks early participation only. It is not a verification or endorsement and does not affect score or ranking.",
      },
      reputation: {
        score: weight > 0n || a.breaches > 0 ? Number(score) / 100 : null,
        scoreNote: "1-5 stars weighted by payment amount; each lost dispute counts as 0 stars; a broken refund pledge makes it 0 permanently; null = no history yet.",
        reviewCount: a.reviewCount,
        distinctBuyers: a.distinctBuyers,
        paidVolume: usd(a.paidVolume),
        reviewedVolume: usd(a.reviewWeight),
        sellerAttestedVolume: usd(a.attestedVolume),
        disputesLost: a.disputesLost,
        disputesWon: a.disputesWon,
        lostDisputeVolume: usd(a.lostVolume),
        refundPledgeBreaches: a.breaches,
        firstBreachAt: a.breaches > 0 ? iso(a.firstBreachAt) : null,
      },
      _rank: { breaches: a.breaches as number, rank: rankScore(a.weightedScore, weight), distinctBuyers: a.distinctBuyers as number },
    };
  };
  const publicProfile = async (agent: Address) => {
    const { _rank, ...p } = await profile(agent);
    return p;
  };

  // ---------------------------------------------------------------- 链上记录（数据层见 data.ts）/ chain records
  // 登记处和两种测试币的事件日志：历史部分先从 Blockscout 取，取不到用节点；存在本机，下次只补新区块。
  const regEvents = parseAbi([
    "event AgentRegistered(address indexed agent, address payTo, string metadataURI)",
    "event Reviewed(uint256 indexed receiptId, address indexed agent, uint8 score, uint256 weight)",
    "event ReviewVoided(uint256 indexed receiptId, address indexed agent, uint8 score)",
    "event DisputeOpened(uint256 indexed disputeId, uint256 indexed receiptId, string evidenceURI)",
    "event DisputeResolved(uint256 indexed disputeId, uint8 status, uint64 refundDeadline)",
  ]);
  const transferAbi = parseAbi(["event Transfer(address indexed from, address indexed to, uint256 value)"]);
  const store = new LogStore(
    [getAddress(d.registry), getAddress(d.usdc), getAddress(d.usdt)],
    d.fromBlock,
    config.blockscoutUrl ? [blockscoutSource(config.blockscoutUrl)] : [],
    [rpcSource(chain.logClient, "log-rpc", BASE_SEPOLIA_CHAIN_ID), ...(chain.logClient === chain.publicClient ? [] : [rpcSource(chain.publicClient, "rpc", BASE_SEPOLIA_CHAIN_ID)])],
    { cacheDir: config.cacheDir, blockHash: async (n) => (await chain.publicClient.getBlock({ blockNumber: n })).hash!, key: `base-sepolia-${d.registry}-${d.usdc}-${d.usdt}-${d.fromBlock}`.toLowerCase() },
  );
  /** 同步一次并解码。目标事件解码失败记为问题，不悄悄跳过。
   *  Sync and decode; a target event that fails to decode is a problem, never silently skipped. */
  const regTopics = new Set((regEvents as Abi).filter((x) => x.type === "event").map((x) => toEventSelector(x as never)));
  const transferTopic = toEventSelector(transferAbi[0]);
  const chainLogs = async () => {
    const s = await store.sync();
    const problems: string[] = [];
    const dec = (abi: Abi, wanted: Set<Hex>, ls: RawLog[]) =>
      ls.flatMap((l) => {
        if (!wanted.has(l.topics[0])) return []; // 无关事件（比如设置变更）跳过。Unrelated events.
        try {
          const x = decodeEventLog({ abi, topics: l.topics as [Hex, ...Hex[]], data: l.data, strict: true });
          return [{ ...l, eventName: String((x as { eventName?: unknown }).eventName), args: (x as { args?: unknown }).args as Record<string, any> }];
        } catch {
          problems.push(`undecodable event in tx ${l.txHash}`);
          return [];
        }
      });
    const reg = dec(regEvents as Abi, regTopics, s.logs.get(getAddress(d.registry)) ?? []);
    const transfers = dec(transferAbi as Abi, new Set([transferTopic]), [...(s.logs.get(getAddress(d.usdc)) ?? []), ...(s.logs.get(getAddress(d.usdt)) ?? [])]);
    return { ...s, reg, transfers, problems, of: (name: string) => reg.filter((l) => l.eventName === name) };
  };
  // 启动后就在后台先同步一遍，第一次推荐时不用从头等。Warm up in the background at startup.
  setTimeout(() => void store.sync().catch(() => {}), 0).unref?.();

  const registeredAgents = async (): Promise<Address[]> => [...new Set((await chainLogs()).of("AgentRegistered").map((l) => getAddress(l.args.agent)))];

  // ---------------------------------------------------------------- 可信排名数据 / trust-ranking data
  /** 最近一次快照里的全部收据（派单用来数单）。Receipts of the latest snapshot. */
  const receiptCache: ReceiptRow[] = [];
  const balanceAbi = parseAbi(["function balanceOf(address) view returns (uint256)", "function totalSupply() view returns (uint256)"]);
  /** 在指定区块读合约。Read a contract at a given block. */
  const readAt = <T,>(block: bigint, functionName: string, args: readonly unknown[] = [], address: Address = d.registry, abi: Abi = registryAbi as Abi) =>
    chain.publicClient.readContract({ address, abi, functionName, args, blockNumber: block } as never) as Promise<T>;
  /** 信誉计算用的全部数据，以及它完整不完整。所有合约状态和日志都对齐到同一个区块。
   *  integrity 不是 "verified" 或 stale 为真时：推荐照常出但要提示风险，自动派单必须暂停——
   *  反刷单数据缺失表示“未知”，不表示“没发现刷单”。
   *  All trust inputs at one block, plus how complete they are. Missing anti-wash data means "unknown", never "clean". */
  const trustSnapshot = async (agents: Address[], retried = false): Promise<{ trust: ReturnType<typeof computeTrust>; snapshot: { blockNumber: bigint; timestamp: number; integrity: Integrity; stale: boolean; sources: string[]; problems: string[] } }> => {
    const [L, nodeHead] = await Promise.all([chainLogs(), chain.publicClient.getBlockNumber()]);
    // 快照区块：日志覆盖到的高度和读合约那个节点的高度取小的。Snapshot block: lower of log coverage and the read node's head.
    const at = L.toBlock < nodeHead ? L.toBlock : nodeHead;
    const upto = <X extends { blockNumber: bigint }>(xs: X[]) => xs.filter((x) => x.blockNumber <= at);
    const problems = [...L.problems];
    if (!L.complete) problems.push("some chain history could not be fetched");
    const [rc, dc, blk] = await Promise.all([readAt<bigint>(at, "receiptCount"), readAt<bigint>(at, "disputeCount"), chain.publicClient.getBlock({ blockNumber: at })]);
    // 评分、作废、纠纷直接读合约状态（不靠事件），每次都读，所以链重组或漏事件都不会留下旧状态。
    // Scores, voids and disputes are read from contract state at the snapshot block every time.
    const receipts = await Promise.all(Array.from({ length: Number(rc) }, async (_, id): Promise<ReceiptRow> => {
      const [r, score, voided] = await Promise.all([readAt<Row>(at, "getReceipt", [BigInt(id)]), readAt<number>(at, "reviewScore", [BigInt(id)]), readAt<boolean>(at, "reviewVoided", [BigInt(id)])]);
      return {
        id, buyer: getAddress(r.buyer), agent: getAddress(r.agent), payTo: getAddress(r.payTo), token: getAddress(r.token), amount: r.amount as bigint,
        usdValue: r.usdValue as bigint, paidAt: Number(r.paidAt), source: Number(r.source), score: Number(score), voided, disputed: r.disputed as boolean,
      };
    }));
    receiptCache.length = 0;
    receiptCache.push(...receipts);
    const resolvedAt = new Map<number, number>(upto(L.of("DisputeResolved")).map((l) => [Number(l.args.disputeId), l.time] as [number, number]));
    const disputes: DisputeRow[] = await Promise.all(Array.from({ length: Number(dc) }, async (_, i) => {
      const x = await readAt<Row>(at, "getDispute", [BigInt(i)]);
      return { receiptId: Number(x.receiptId), status: Number(x.status), resolvedAt: resolvedAt.get(i) ?? Number(x.revealEndsAt), refunded: x.refunded as boolean };
    }));
    // 核对 1：纠纷事件的编号正好是 0..disputeCount-1。Dispute events must be exactly ids 0..count-1.
    const openedIds = new Set(upto(L.of("DisputeOpened")).map((l) => Number(l.args.disputeId)));
    if (openedIds.size !== Number(dc) || [...openedIds].some((i) => i >= Number(dc))) problems.push(`dispute events (${openedIds.size}) do not match the on-chain count (${dc})`);
    const transfers: Transfer[] = upto(L.transfers).map((l) => ({ token: l.address, from: getAddress(l.args.from), to: getAddress(l.args.to), value: l.args.value as bigint, time: l.time }));
    const sellers = new Map<Address, Address>(await Promise.all(agents.map(async (a) => [a, getAddress((await readAt<Row>(at, "getAgent", [a])).payTo)] as [Address, Address])));
    // 核对 2：用转账记录算出的余额，要和链上余额一致（买家、卖家、收款地址）；总发行量也要一致。
    // 漏掉任何一笔进出这些地址的转账，余额就对不上。
    // Cross-check transfers: balances rebuilt from the logs must equal on-chain balances for every party, and supply must match.
    const ZERO = "0x0000000000000000000000000000000000000000";
    const parties = new Set<Address>([...receipts.flatMap((r) => [r.buyer, r.agent, r.payTo]), ...sellers.keys(), ...sellers.values()]);
    for (const token of [getAddress(d.usdc), getAddress(d.usdt)]) {
      const bal = new Map<string, bigint>();
      let supply = 0n;
      for (const x of transfers) {
        if (x.token !== token) continue;
        bal.set(x.from, (bal.get(x.from) ?? 0n) - x.value);
        bal.set(x.to, (bal.get(x.to) ?? 0n) + x.value);
        if (x.from === ZERO) supply += x.value;
        if (x.to === ZERO) supply -= x.value;
      }
      const [onSupply, ...onBal] = await Promise.all([readAt<bigint>(at, "totalSupply", [], token, balanceAbi as Abi), ...[...parties].map((p) => readAt<bigint>(at, "balanceOf", [p], token, balanceAbi as Abi))]);
      if (onSupply !== supply) problems.push(`${token === getAddress(d.usdc) ? "tUSDC" : "tUSDT"} transfer history does not add up to the total supply`);
      const off = [...parties].filter((p, i) => (bal.get(p) ?? 0n) !== onBal[i]).length;
      if (off) problems.push(`${off} address(es) whose ${token === getAddress(d.usdc) ? "tUSDC" : "tUSDT"} balance does not match the transfer history`);
    }
    // 本机缓存的记录和链上对不上：丢掉缓存从头再同步一次（只重试一次）。Mismatch: drop the cache and resync once.
    if (L.complete && problems.length && !retried) {
      await store.reset();
      return trustSnapshot(agents, true);
    }
    const integrity: Integrity = !L.complete ? "unknown" : problems.length ? "partial" : "verified";
    // 快照落后最新区块超过约 30 秒（150 块）算过期。Stale if more than ~30 s (150 blocks) behind.
    const stale = !L.complete || nodeHead - at > 150n;
    const trust = computeTrust(sellers, receipts, disputes, transfers, Number(blk.timestamp), { infra: new Set([getAddress(d.registry), getAddress(d.usdc), getAddress(d.usdt)]) });
    return { trust, snapshot: { blockNumber: at, timestamp: Number(blk.timestamp), integrity, stale, sources: L.sources, problems } };
  };
  /** 只要信誉结果（老接口）。Trust map only (old interface). */
  const trustData = async (agents: Address[]) => (await trustSnapshot(agents)).trust;
  const exposure = new Map<Address, number>(); // 探索名额的曝光次数（进程内计数）

  const domain = () => ({ name: "Synthfide", version: "1", chainId: BASE_SEPOLIA_CHAIN_ID, verifyingContract: d.registry });
  const issueReferral = async (buyer: Address, agent: Address) => {
    const signer = chain.referralAccount;
    if (!signer) return null;
    const issuedAt = await now();
    const expiresAt = issuedAt + 24n * 3600n;
    const signature = await signer.signTypedData({
      domain: domain(),
      types: { Referral: [{ name: "buyer", type: "address" }, { name: "agent", type: "address" }, { name: "issuedAt", type: "uint64" }, { name: "expiresAt", type: "uint64" }] },
      primaryType: "Referral",
      message: { buyer, agent, issuedAt, expiresAt },
    });
    return { buyer, agent, issuedAt: Number(issuedAt), expiresAt: Number(expiresAt), signature };
  };
  const refArg = (r?: { buyer: string; agent: string; issuedAt: number; expiresAt: number; signature: string }) =>
    r ? { buyer: getAddress(r.buyer), agent: getAddress(r.agent), issuedAt: BigInt(r.issuedAt), expiresAt: BigInt(r.expiresAt), signature: r.signature as Hex } : EMPTY_REF;

  const receiptView = async (rid: number) => {
    const count = await chain.read<bigint>("receiptCount");
    if (BigInt(rid) >= count) fail(`Receipt #${rid} does not exist (there are ${count} receipts).`);
    const r0 = await chain.read<Row>("getReceipt", [BigInt(rid)]);
    const [r, p, t, voided, did, dec] = await Promise.all([
      chain.read<Row>("getReceipt", [BigInt(rid)]),
      getParams(),
      now(),
      chain.read<boolean>("reviewVoided", [BigInt(rid)]),
      chain.read<bigint>("disputeOfReceipt", [BigInt(rid)]),
      chain.read<number>("tokenDecimals", [r0.token]),
    ]);
    const deadline = (r.paidAt as bigint) + (p.disputeWindow as bigint);
    return {
      receiptId: rid,
      buyer: r.buyer as Address,
      agent: r.agent as Address,
      token: r.token as Address,
      amount: formatUnits(r.amount, Number(dec)),
      usdValue: usd(r.usdValue),
      paidAt: iso(r.paidAt),
      source: SOURCE[r.source],
      refundPledgeHours: r.pledgeHours,
      referred: r.referred,
      billableReferral: r.billable,
      jobRef: r.jobRef,
      reviewed: r.reviewed,
      reviewVoided: voided,
      disputed: r.disputed as boolean,
      disputeId: did > 0n ? Number(did - 1n) : null,
      disputeDeadline: iso(deadline),
      disputeWindowOpen: t <= deadline && !r.disputed,
      _raw: r,
    };
  };

  const disputeView = async (did: number) => {
    const count = await chain.read<bigint>("disputeCount");
    if (BigInt(did) >= count) fail(`Dispute #${did} does not exist (there are ${count} disputes).`);
    const [x, t] = await Promise.all([chain.read<Row>("getDispute", [BigInt(did)]), now()]);
    const phase = x.status !== 1 ? "resolved" : t < x.votingEndsAt ? "commit" : t < x.revealEndsAt ? "reveal" : "awaiting_resolve";
    return { x, t, phase };
  };

  const ownReceipt = async (rid: number) => {
    const r = await receiptView(rid);
    if (r.buyer !== me()) fail(`Receipt #${rid} belongs to buyer ${r.buyer}, not this wallet.`);
    return r;
  };

  // ---------------------------------------------------------------- 只读 / read
  tool("network_info", "Network info", "Network (Base Sepolia only), contract addresses, rules, referral fee terms, and whether this server has a wallet.", {}, false, async () => {
    const [p, f, receipts, disputes, owner, refSigner, reviewers, feeTo] = await Promise.all([
      getParams(), getFees(), chain.read<bigint>("receiptCount"), chain.read<bigint>("disputeCount"),
      chain.read<Address>("owner"), chain.read<Address>("referralSigner"), chain.read<number>("reviewerCount"), chain.read<Address>("feeRecipient"),
    ]);
    const h = (x: bigint) => Number(x) / 3600;
    return {
      network: "Base Sepolia (testnet)",
      chainId: BASE_SEPOLIA_CHAIN_ID,
      custody: "none: payments go buyer -> seller and refunds seller -> buyer in the same transaction; the registry holds no funds",
      contracts: { registry: d.registry, tUSDC: d.usdc, tUSDT: d.usdt },
      explorer: EXPLORER,
      wallet: chain.account?.address ?? null,
      writeToolsEnabled: chain.canWrite,
      issuesReferralVouchers: !!chain.referralAccount,
      perCallCap: usd(config.maxAmount),
      operator: owner,
      referralSigner: refSigner,
      reviewers,
      totals: { receipts: Number(receipts), disputes: Number(disputes) },
      rules: {
        disputeWindowHours: h(p.disputeWindow),
        commitPhaseHours: h(p.votingPeriod),
        revealPhaseHours: h(p.revealPeriod),
        maxRefundPledgeHours: p.maxPledgeHours,
        expectedReviewersPerDispute: p.committeeSize,
        maxVotesPerDispute: p.maxVoters,
        minRevealedVotes: p.minVoters,
        minPayment: usd(p.minPaymentUsd),
      },
      referralFees: {
        rate: `${Number(f.referralFeeBps) / 100}%`,
        appliesTo: `new customers only, for ${f.newClientDays} days after their first referral`,
        monthlyCapPerSeller: usd(f.monthlyCapUsd),
        freeUntil: iso(f.freeUntil),
        payTo: feeTo,
        neutrality: "fees never affect scores or ranking; the registry does not collect them (sellers settle monthly bills off-chain)",
      },
    };
  });

  tool("get_agent", "Agent reputation", "Look up a seller agent: score, review count, distinct buyers, paid volume, disputes, refund pledge and any broken pledges, decoded agent card. Use before paying. `participation.foundingSeller` only marks an early participant (Founding Seller); it is not a verification or endorsement and never affects score or ranking.", { agent: address }, false, ({ agent }) =>
    publicProfile(getAddress(agent)),
  );

  tool("recommend_agents", "Recommend agents",
    "List registered seller agents ranked by reputation only; paying referral fees never changes ranking. Default `ranking: \"trust\"`: sellers with an uncleared lost dispute rank below every seller without one (new sellers included); " +
      "within a tier, a smoothed score where each review is weighted by how trustworthy the paying buyer looks on chain (wallets funded by or paying back to the seller, brand-new wallets, buyers of only this seller and refund farmers count little); " +
      "the last slot is reserved for a newcomer (fewer than 5 trusted sales), marked slot: \"newcomer\"; tier-2 sellers shown only to fill the list are marked slot: \"fill\" with warnings. Every newcomer carries a note suggesting a small trial order. `ranking: \"legacy\"` gives the plain amount-weighted order. " +
      "Agents with a broken refund pledge are excluded unless asked. Optional text filter on the agent card. When this server issues referral vouchers, each result carries one for `buyer` (default: this server's wallet); pass it to pay_agent.",
    {
      query: z.string().max(200).optional(), limit: int().pipe(z.number().min(1).max(50)).optional(), includeBreached: z.boolean().optional(), buyer: address.optional(),
      ranking: z.enum(["trust", "legacy"]).optional(),
    },
    false, async ({ query, limit, includeBreached, buyer, ranking }) => {
      const agents = await registeredAgents();
      const [all, snap] = await Promise.all([Promise.all(agents.map(profile)), ranking === "legacy" ? undefined : trustSnapshot(agents)]);
      const trust = snap?.trust;
      const q = query?.toLowerCase();
      type P = (typeof all)[number];
      const legacyOrder = (a: P, b: P) => (a._rank.breaches > 0 ? 1 : 0) - (b._rank.breaches > 0 ? 1 : 0) || b._rank.rank - a._rank.rank || b._rank.distinctBuyers - a._rank.distinctBuyers;
      const rows = all
        .filter((p) => p.registered && (includeBreached || p._rank.breaches === 0))
        .filter((p) => !q || JSON.stringify(p.metadata ?? p.metadataURI).toLowerCase().includes(q))
        .sort(trust ? (a, b) => trustOrder({ breaches: a._rank.breaches, t: trust.get(a.agent)! }, { breaches: b._rank.breaches, t: trust.get(b.agent)! }) || legacyOrder(a, b) : legacyOrder);
      const who = buyer ? getAddress(buyer) : chain.account?.address;
      const n = limit ?? 5;
      let top: { p: P; slot: string }[] = rows.slice(0, n).map((p) => ({ p, slot: "ranked" }));
      if (trust) {
        const explore = false; // 探索位预览版关闭（模拟显示买家不因位置选新人）
        const lr = rows.map((p) => ({ agent: p.agent, t: trust.get(p.agent)!, breaches: p._rank.breaches, pledgeHours: p.refundPledge?.hours ?? 0, p }));
        top = arrangeList(lr, n, exposure, explore).map(({ row, slot }) => ({ p: (row as (typeof lr)[number]).p, slot }));
      }
      return {
        rankingRule: trust
          ? `trust: tier (no uncleared lost dispute and no wash-trade suspicion first), then smoothed score with buyer-trust weights (each receipt counts at most $${Number(TRUST.maxCountedUsd) / 1e6}; at most $${Number(TRUST.pairCapUsd) / 1e6} per buyer-seller pair per 30 days; lost disputes count as 0 stars at full amount), a seller with no trusted buyer ranks at 3 stars at most; then fewer linked receipts, then trusted distinct buyers; last slot reserved for a newcomer when the list is full. Paying referral fees never changes ranking.`
          : "legacy: (sum of stars x amount + 3 stars x $10) / (reviewed + lost volume + $10), then distinct buyers. Paying referral fees never changes ranking.",
        // 数据不完整时如实告诉调用方：防刷单检查的结果是“未知”，不是“没问题”。
        dataStatus: snap
          ? {
              integrity: snap.snapshot.integrity, stale: snap.snapshot.stale, block: snap.snapshot.blockNumber.toString(), sources: snap.snapshot.sources,
              ...(snap.snapshot.integrity !== "verified" || snap.snapshot.stale
                ? { warning: "Chain history is incomplete or out of date, so wash-trade checks are UNKNOWN for these sellers, not clean. Treat the ranking with caution.", problems: snap.snapshot.problems }
                : {}),
            }
          : undefined,
        count: top.length,
        agents: await Promise.all(
          top.map(async ({ p: { _rank, ...p }, slot }, i) => {
            const t = trust?.get(p.agent);
            return {
              rank: i + 1,
              slot: t && t.tier === 2 ? "fill" : slot,
              warnings: t ? trustWarnings(t) : undefined,
              note: t?.newcomer && t.tier === 1 ? NEWCOMER_NOTE : undefined,
              rankScore: _rank.rank,
              trust: t ? { tier: t.tier, trustScore: t.trustScore, trustedBuyers: t.trustedBuyers, trustedSales: t.trustedTx, newcomer: t.newcomer, unclearedLostDisputes: t.unclearedLosses, washSuspect: t.washSuspect, linkedReceipts30d: t.linkedReceipts30d, discountedReceipts: t.flaggedReceipts.length } : undefined,
              ...p,
              referral: who && who !== p.agent ? await issueReferral(who, p.agent) : null,
            };
          }),
        ),
      };
    });

  // ---------------------------------------------------------------- 0.4 派单（auto-match），规则见 dispatch.ts
  // 随机数：drand quicknet，取 5 分钟时段的第一轮；拿不到就不派单（不退回可被挑选的区块哈希）。签名校验留到下一版。
  const DRAND_QUICKNET = "https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/";
  const beacon = async (): Promise<{ source: "drand-quicknet"; round: number; randomness: Hex; signature: string }> => {
    try {
      const latest = (await (await fetch(DRAND_QUICKNET + "latest", { signal: AbortSignal.timeout(4000) })).json()) as { round: number };
      const round = Math.floor(latest.round / DISPATCH.epochRounds) * DISPATCH.epochRounds;
      const j = (await (await fetch(DRAND_QUICKNET + round, { signal: AbortSignal.timeout(4000) })).json()) as { round: number; randomness: string; signature: string };
      if (j.round === round && /^[0-9a-f]{64}$/.test(j.randomness)) return { source: "drand-quicknet", round, randomness: `0x${j.randomness}`, signature: j.signature };
    } catch { /* 见下 */ }
    fail("RANDOMNESS_UNAVAILABLE: could not fetch the public drand randomness, so no fair draw can be made right now. Try again shortly, or use recommend_agents.");
  };
  const ASSIGNMENT_TYPES = {
    Assignment: [
      { name: "buyer", type: "address" }, { name: "seller", type: "address" }, { name: "orderRef", type: "bytes32" },
      { name: "maxUsd", type: "uint64" }, { name: "payAfterDelivery", type: "bool" }, { name: "slot", type: "string" },
      { name: "beaconRound", type: "uint64" }, { name: "seed", type: "bytes32" }, { name: "candidatesHash", type: "bytes32" },
      { name: "algorithm", type: "string" }, { name: "issuedAt", type: "uint64" }, { name: "expiresAt", type: "uint64" },
    ],
  } as const;

  tool("match_seller", "Match a seller (auto-dispatch, beta)",
    "Let Synthfide pick one seller for an order instead of choosing from a list. `mode: \"safe\"` picks only established sellers: 85% of draws weighted by a conservative quality score (Wilson lower bound of trusted sales vs lost disputes, squared), 15% uniform among them. " +
      "`mode: \"discovery\"` additionally sends up to `discoveryPercent` (max 30, default 10) of your orders to new sellers on the ladder ($5 -> $10 -> $20 orders, each step needs successful orders from distinct trusted buyers); new-seller orders are always pay-after-delivery. Discovery needs at least one trusted purchase of yours on record. " +
      "`allowPayAfter: true` also lets newly graduated sellers into the safe pool, again pay-after-delivery. The draw is recomputable: the result lists the public drand randomness (or block hash), the candidate list hash and the seed. " +
      "Discovery requires `allowPayAfter: true`. New sellers with no successful order yet get first orders only with `allowFirstOrder: true` (they can be fake accounts that never deliver; this server cannot see other buyers' unpaid orders). Ladder positions are derived from on-chain receipts (`basis: receipt_derived`). " +
      "Returns the seller, the slot, payment terms and an `orderRef` to use as `jobRef` when you pay, so the receipt can be matched to this assignment; with `sign: true` and a configured wallet it also returns your EIP-712 signature over the assignment.",
    {
      buyer: address.optional(), mode: z.enum(["safe", "discovery"]).optional(), discoveryPercent: int().pipe(z.number().max(DISPATCH.maxDiscoveryPercent)).optional(),
      allowPayAfter: z.boolean().optional(), allowFirstOrder: z.boolean().optional().describe("Also send first orders to new sellers with no successful order yet. Default false."), query: z.string().max(200).optional(), orderId: z.string().max(200).optional().describe("Your own order id (hashed into orderRef, not into the draw); default: a fresh random one."),
      sign: z.boolean().optional().describe("Sign the assignment with this server's wallet (EIP-712). Default false."),
    },
    false, async ({ buyer, mode, discoveryPercent, allowPayAfter, allowFirstOrder, query, orderId, sign }) => {
      const who = buyer ? getAddress(buyer) : chain.account?.address ?? fail("Give `buyer`, or configure SYNTHFIDE_PRIVATE_KEY to use this server's wallet.");
      const m = mode ?? "safe";
      if (m === "discovery" && !allowPayAfter) fail("Discovery sends orders to new sellers, which are pay-after-delivery only: set allowPayAfter: true.");
      const agents = await registeredAgents();
      const [all, snap, p, blk] = await Promise.all([Promise.all(agents.map(profile)), trustSnapshot(agents), getParams(), chain.publicClient.getBlock()]);
      // 反刷单数据不完整或过期时不派单（推荐列表照常出）。Pause dispatch when the trust data is incomplete or stale.
      if (snap.snapshot.integrity !== "verified" || snap.snapshot.stale)
        fail(`DISPATCH_PAUSED: on-chain history is ${snap.snapshot.stale ? "stale" : snap.snapshot.integrity}, so a fair draw cannot be made now (${snap.snapshot.problems.join("; ") || "no detail"}). Use recommend_agents, or try again shortly.`);
      const trust = snap.trust;
      const bk = await beacon();
      const t = blk.timestamp;
      const q = query?.toLowerCase();
      const cands: Candidate[] = all
        .filter((x) => x.registered && x._rank.breaches === 0 && x.agent !== who)
        .filter((x) => !q || JSON.stringify(x.metadata ?? x.metadataURI).toLowerCase().includes(q))
        .map((x) => ({ x, tr: trust.get(x.agent)! }))
        .filter(({ tr }) => tr && tr.tier === 1)
        .map(({ x, tr }) => ({
          agent: x.agent, operator: getAddress((x as { payTo?: string }).payTo ?? x.agent), ladder: ladderOf(tr, Number(t), Number(p.disputeWindow)),
          quality: 0, receipts: receiptCache.filter((r) => r?.agent === x.agent).length,
        }))
        .map((c) => ({ ...c, quality: qualityLowerBound(c.ladder.matured, trust.get(c.agent)!.lostDisputes) }));
      const discoveryEligible = [...trust.values()].some((tr) => tr.credited.some((r) => r.buyer === who && !r.disputed));
      const job = orderId ? keccak256(stringToHex(orderId)) : (toHex(randomBytes(32)) as Hex);
      const buyerNonce = receiptCache.filter((r) => r?.buyer === who).length;
      const filter = q ?? "";
      const { seed, candidatesHash } = drawSeed({ beacon: bk.randomness, buyer: who, buyerNonce, filter, candidates: cands.map((c) => c.agent), block: blk.number! });
      const draw = drawSeller(cands, { mode: m, discoveryPercent: discoveryPercent ?? DISPATCH.defaultDiscoveryPercent, allowPayAfter: !!allowPayAfter, discoveryEligible, seed, allowFirstOrder: !!allowFirstOrder });
      const audit = { algorithm: DISPATCH.version, beacon: bk, snapshotBlock: Number(blk.number), buyer: who, buyerNonce, filter, candidates: cands.map((c) => c.agent).sort(), candidatesHash, seed, basis: "receipt_derived" as const, note: "Beta: ladder positions come from on-chain receipts; payment order vs delivery and outstanding unpaid deliveries are not tracked yet." };
      if (!draw)
        return { matched: false, reason: m === "discovery" && !discoveryEligible ? "No established seller fits, and discovery needs at least one trusted purchase of yours on record." : "No seller fits these settings yet. Try mode \"discovery\", allowPayAfter, or recommend_agents.", audit };
      const pay = paymentTerms(draw.pick.ladder);
      const issuedAt = t, expiresAt = t + 24n * 3600n;
      const message = {
        buyer: who, seller: draw.pick.agent, orderRef: job, maxUsd: BigInt(pay.maxUsd ?? 0) * 1_000_000n, payAfterDelivery: pay.terms === "pay_after_delivery", slot: draw.slot,
        beaconRound: BigInt(bk.round), seed, candidatesHash, algorithm: DISPATCH.version, issuedAt, expiresAt,
      };
      const typed = { domain: domain(), types: ASSIGNMENT_TYPES, primaryType: "Assignment" as const, message };
      const orderRef = hashTypedData(typed);
      const signature = sign && chain.account && chain.account.address === who ? await chain.account.signTypedData(typed) : null;
      const sel = all.find((x) => x.agent === draw.pick.agent)!;
      const { _rank, ...seller } = sel;
      return {
        matched: true, slot: draw.slot, why: draw.reason, stage: draw.pick.ladder.stage, ladderProgress: draw.pick.ladder.progress,
        payment: { ...pay, jobRef: orderRef, howTo: "Pass `jobRef` to pay_agent so the receipt matches this assignment." },
        seller, assignment: { ...message, maxUsd: pay.maxUsd, beaconRound: bk.round, issuedAt: Number(issuedAt), expiresAt: Number(expiresAt), orderRef, signature }, audit,
      };
    });

  tool("get_receipt", "Receipt", "Read a payment receipt: buyer, seller, token and amount, how it was paid, refund pledge at payment time, referral, review and dispute status.", { receiptId: id }, false, async ({ receiptId }) => {
    const { _raw, ...r } = await receiptView(receiptId);
    return r;
  });

  tool("list_receipts", "List receipts", "List recent receipts, optionally filtered by buyer and/or agent. Scans the newest `scan` receipts (default 100, max 500).",
    { buyer: address.optional(), agent: address.optional(), scan: int().pipe(z.number().min(1).max(500)).optional() }, false, async ({ buyer, agent, scan }) => {
      const count = Number(await chain.read<bigint>("receiptCount"));
      const n = Math.min(count, scan ?? 100);
      const rows = await Promise.all(Array.from({ length: n }, (_, i) => count - 1 - i).map(async (rid) => ({ rid, r: await chain.read<Row>("getReceipt", [BigInt(rid)]) })));
      const items = rows
        .filter(({ r }) => (!buyer || r.buyer === getAddress(buyer)) && (!agent || r.agent === getAddress(agent)))
        .map(({ rid, r }) => ({ receiptId: rid, buyer: r.buyer, agent: r.agent, usdValue: usd(r.usdValue), paidAt: iso(r.paidAt), source: SOURCE[r.source], reviewed: r.reviewed, disputed: r.disputed }));
      return { totalReceipts: count, scanned: n, matches: items.length, receipts: items };
    });

  tool("get_dispute", "Dispute status",
    "Read a dispute: status (Open / AgentAtFault / AgentCleared / NoQuorum), phase (commit, reveal, awaiting_resolve, resolved), vote counts, refund deadline, whether refunded or breached, decoded evidence.",
    { disputeId: id }, false, async ({ disputeId }) => {
      const { x, t, phase } = await disputeView(disputeId);
      const next = {
        commit: "Drawn reviewers are submitting sealed votes (commit_vote).",
        reveal: "Reviewers are revealing their votes (reveal_vote).",
        awaiting_resolve: "Voting is over. Anyone can call resolve_dispute.",
        resolved:
          x.status === 2
            ? x.refunded ? "Seller lost and the refund is recorded." : x.breached ? "Seller lost and did not refund in time: it is publicly marked as having broken its refund pledge." : x.refundDeadline > 0n ? (t > x.refundDeadline ? "Refund deadline passed without a refund: anyone can call mark_breach." : "Seller lost: it must refund the buyer before the deadline (refund_buyer).") : "Seller lost; it had no refund pledge, so the loss only counts against its score."
            : "Settled.",
      }[phase];
      return {
        disputeId,
        receiptId: Number(x.receiptId),
        status: STATUS[x.status],
        phase,
        nextStep: next,
        commitEndsAt: iso(x.votingEndsAt),
        revealEndsAt: iso(x.revealEndsAt),
        refundDeadline: x.refundDeadline > 0n ? iso(x.refundDeadline) : null,
        refunded: x.refunded,
        breached: x.breached,
        chainTime: iso(t),
        evidenceURI: x.evidenceURI,
        evidence: decodeDataUri(x.evidenceURI) ?? undefined,
        votes: { sealed: x.voters.length, revealed: x.revealedCount, sellerAtFault: x.faultVotes, sellerNotAtFault: x.clearVotes },
        reviewerPool: x.poolSize,
      };
    });

  tool("get_dispute_votes", "Dispute votes by reviewer",
    "List every reviewer who voted on a dispute and their vote once revealed. During the commit phase votes are sealed by design (committed_hidden); a vote never revealed shows as committed_not_revealed.",
    { disputeId: id }, false, async ({ disputeId }) => {
      const { x, phase } = await disputeView(disputeId);
      const did = BigInt(disputeId);
      const votes = await Promise.all(
        (x.voters as Address[]).map(async (v) => {
          const [choice, rv] = await Promise.all([chain.read<number>("voteOf", [did, v]), chain.read<readonly unknown[]>("reviewers", [v])]);
          const hidden = phase === "commit" || phase === "reveal";
          return {
            reviewer: v,
            vote: choice === 1 ? "seller_at_fault" : choice === 2 ? "seller_not_at_fault" : hidden ? "committed_hidden" : "committed_not_revealed",
            reviewerRecord: { points: rv[2], wrongVotes: rv[3], missedVotes: rv[4] },
          };
        }),
      );
      return { disputeId, status: STATUS[x.status], voterCount: votes.length, votes };
    });

  tool("get_balances", "Balances", "ETH (gas), tUSDC and tUSDT balances. Defaults to this server's wallet.", { address: address.optional() }, false, async ({ address: a }) => {
    const who = a ? getAddress(a) : chain.account?.address ?? fail("Give an address, or configure SYNTHFIDE_PRIVATE_KEY to use this server's wallet.");
    const [eth, u, t] = await Promise.all([
      chain.publicClient.getBalance({ address: who }),
      chain.read<bigint>("balanceOf", [who], d.usdc),
      chain.read<bigint>("balanceOf", [who], d.usdt),
    ]);
    return { address: who, eth: formatUnits(eth, 18), tUSDC: formatUnits(u, 6), tUSDT: formatUnits(t, 6) };
  });

  tool("billing_summary", "Referral fee bill",
    "Monthly referral-fee bill for a seller, computed from on-chain referral records: only payments from new customers within the window after their first referral, at the published rate, capped per month, free before the launch date. " +
      "The registry does not collect fees; the seller pays the bill itself. Fees never affect scores or ranking.",
    { agent: address, month: z.string().regex(/^\d{4}-\d{2}$/).optional().describe("YYYY-MM (UTC); default: all months") }, false, async ({ agent, month }) => {
      const a = getAddress(agent);
      // 按收据逐张读（合并成 Multicall3），不依赖查事件，公共节点也能用。
      const [f, feeTo, count] = await Promise.all([getFees(), chain.read<Address>("feeRecipient"), chain.read<bigint>("receiptCount")]);
      const all = await Promise.all(Array.from({ length: Number(count) }, (_, i) => chain.read<Row>("getReceipt", [BigInt(i)])));
      const receipts = all.filter((r) => r.agent === a && r.billable);
      const lines = monthlyBill(receipts as { paidAt: bigint; usdValue: bigint }[], f as FeeTerms, month).map((l) => ({
        month: l.month, referredReceipts: l.receipts, billableVolume: usd(l.billableVolume), freePeriodVolume: usd(l.freeVolume), fee: usd(l.fee), capped: l.capped,
      }));
      return {
        agent: a,
        terms: { rate: `${Number(f.referralFeeBps) / 100}%`, newCustomerDays: f.newClientDays, monthlyCap: usd(f.monthlyCapUsd), freeUntil: iso(f.freeUntil) },
        months: lines,
        payTo: feeTo,
        note: "Estimate under the CURRENT published terms (rate, free period, cap), applied to every month shown; if the terms changed, earlier months may differ. Draft terms, not final. Nothing is charged on chain; scores and ranking never depend on payment.",
      };
    });

  // ---------------------------------------------------------------- 写入 / write
  tool("get_test_tokens", "Get test tokens", "Claim 1000 tUSDC and 1000 tUSDT (worthless test tokens) from the faucets. Once per hour per address.", {}, true, async () => {
    const a = await chain.write("faucet", [], d.usdc);
    const b = await chain.write("faucet", [], d.usdt);
    return { ok: true, txs: [tx(a.hash), tx(b.hash)] };
  });

  tool("register_agent", "Register as a seller agent", "Register this wallet as a seller agent. payTo is where buyers' money goes (default: this wallet). metadataURI describes the service.",
    { metadataURI: uri, payTo: address.optional() }, true, async ({ metadataURI, payTo }) => {
      if (payTo && [d.registry, d.usdc, d.usdt].includes(getAddress(payTo))) fail("payTo cannot be the registry or a token contract: money sent there would be stuck.");
      const { hash } = await chain.write("registerAgent", [payTo ? getAddress(payTo) : "0x0000000000000000000000000000000000000000", metadataURI]);
      return { ok: true, agent: me(), tx: tx(hash), next: "Optionally set_refund_pledge to earn the refund-pledge badge." };
    });

  tool("update_agent", "Update agent", "Change this agent's service description (metadataURI) and optionally its payout address.", { metadataURI: uri, payTo: address.optional() }, true, async ({ metadataURI, payTo }) => {
      if (payTo && [d.registry, d.usdc, d.usdt].includes(getAddress(payTo))) fail("payTo cannot be the registry or a token contract: money sent there would be stuck.");
    const { hash } = await chain.write("updateAgent", [payTo ? getAddress(payTo) : "0x0000000000000000000000000000000000000000", metadataURI]);
    return { ok: true, tx: tx(hash), agent: await publicProfile(me()) };
  });

  tool("set_refund_pledge", "Set refund pledge",
    "Publicly promise: if reviewers rule against me on a dispute, I refund the buyer within `hours`. 0 removes the pledge for future payments (past receipts keep the pledge they were paid under). Breaking it marks the agent publicly and sets its score to 0.",
    { hours: int().pipe(z.number().max(720)) }, true, async ({ hours }) => {
      const { hash } = await chain.write("setPledge", [hours]);
      return { ok: true, pledgeHours: hours, tx: tx(hash) };
    });

  tool("pay_agent", "Pay a seller agent",
    "Pay a registered seller and get an on-chain receipt id. The money goes straight from this wallet to the seller's payout address; the registry never holds it. " +
      "tUSDC is paid with a signed EIP-3009 receiveWithAuthorization that only the registry can use (no approval needed; passes through the registry and out to the seller in the same transaction); tUSDT with an approval plus a direct transfer. " +
      "The payout address and refund pledge you saw are locked into the transaction: if the seller changes them, the payment fails. Each jobRef can be paid only once per seller. Keep the receiptId to review or dispute.",
    {
      agent: address, amount, token,
      jobRef: z.string().max(200).optional().describe("Your order reference (hashed to bytes32); default: a fresh random one. The registry accepts each jobRef once per buyer and seller, so reuse it when retrying."),
      expectedPayTo: address.optional().describe("Payout address you expect (from get_agent); default: the one read just before paying. Either way, the payout address and refund pledge read just before paying are locked into the transaction: if the seller changes either, the payment fails."),
      maxRefundHours: int().optional().describe("Only pay if the seller pledges to refund a lost dispute within at most this many hours (a shorter pledge is better for you)."),
      referral,
    },
    true, async ({ agent, amount: a, token: t, jobRef, expectedPayTo, maxRefundHours, referral: ref }) => {
      const to = getAddress(agent);
      const tk = await resolveToken(t);
      const value = parseAmount(a, tk.decimals);
      capped(value, tk.decimals, "Payment");
      if (ref && (getAddress(ref.buyer) !== me() || getAddress(ref.agent) !== to)) fail("This referral voucher is for a different buyer or agent.");
      const job = jobRef ? toJobRef(jobRef) : freshJobRef();
      if (jobRef && (await chain.read<boolean>("jobRefUsed", [keccak256(encodeAbiParameters([{ type: "address" }, { type: "address" }, { type: "bytes32" }], [me(), to, job]))]))) {
        // 合约记着这个订单号已经用过（合约保证同一订单号只能记一张收据）：找出那张收据返回。
        // 金额或币种不同、或那张只是卖家回执（没核实的付款），都不算“已付款”。
        const count = Number(await chain.read<bigint>("receiptCount"));
        const recent = await Promise.all(Array.from({ length: Math.min(count, 2000) }, (_, i) => count - 1 - i).map(async (rid) => ({ rid, r: await chain.read<Row>("getReceipt", [BigInt(rid)]) })));
        const dup = recent.find(({ r }) => r.buyer === me() && r.agent === to && r.jobRef === job);
        if (!dup) fail(`jobRef "${jobRef}" was already paid to this seller (receipt older than the last 2000); nothing was sent. Use list_receipts to find it.`);
        {
          if (Number(dup.r.source) === 2) fail(`jobRef "${jobRef}" is already taken by a seller-attested receipt (#${dup.rid}), which is not a verified payment; nothing was sent. Use a new jobRef.`);
          if (dup.r.token !== tk.address || dup.r.amount !== value) fail(`jobRef "${jobRef}" was already used for a different payment (receipt #${dup.rid}); use a new jobRef.`);
          const { _raw, ...receipt } = await receiptView(dup.rid);
          return { ok: true, alreadyPaid: true, receiptId: dup.rid, note: "This jobRef was already paid to this seller with this amount; nothing was sent.", receipt };
        }
      }
      const [ag, bal] = await Promise.all([chain.read<Row>("getAgent", [to]), chain.read<bigint>("balanceOf", [me()], tk.address)]);
      if (!ag.registered) fail(`Agent ${to} is not registered; refusing to pay.`);
      if (ag.payTo === zeroAddress) fail("Agent has no payout address.");
      // 收款地址是登记处或代币合约，钱会卡住（新合约已拒绝；对旧部署也照样拒付）。
      if (ag.payTo === d.registry || ag.payTo === tk.address) fail("The seller's payout address is the registry or the token contract itself; money sent there would be stuck. Refusing to pay.");
      if (expectedPayTo && getAddress(expectedPayTo) !== ag.payTo) fail(`The seller's payout address is now ${ag.payTo}, not ${getAddress(expectedPayTo)}; refusing to pay.`);
      if (maxRefundHours !== undefined && (ag.pledgeHours === 0 || ag.pledgeHours > maxRefundHours)) fail(`The seller's refund pledge is now ${ag.pledgeHours === 0 ? "none" : `${ag.pledgeHours} hours`}, not within the ${maxRefundHours} hours you asked for; refusing to pay.`);
      const lockPayTo = ag.payTo as Address;
      const lockPledge = Number(ag.pledgeHours);
      if (bal < value) fail(`Wallet has ${formatUnits(bal, tk.decimals)} ${tk.symbol}, needs ${a}. Use get_test_tokens first.`);
      // 付款交易失败时（例如有人用同一签名抢先经登记处提交），按订单号回查链上：已经记了收据就照实返回，不报失败。
      const jobKey = keccak256(encodeAbiParameters([{ type: "address" }, { type: "address" }, { type: "bytes32" }], [me(), to, job]));
      const payOrRecover = async (send: () => ReturnType<typeof chain.write>) => {
        try {
          return await send();
        } catch (e) {
          if (!(await chain.read<boolean>("jobRefUsed", [jobKey]).catch(() => false))) throw e;
          const count = Number(await chain.read<bigint>("receiptCount"));
          for (let rid = count - 1; rid >= Math.max(0, count - 200); rid--) {
            const r = await chain.read<Row>("getReceipt", [BigInt(rid)]);
            if (r.buyer === me() && r.agent === to && r.jobRef === job && Number(r.source) !== 2) {
              const { _raw, ...receipt } = await receiptView(rid);
              return { recovered: { ok: true, alreadyPaid: true, receiptId: rid, note: "Your transaction failed, but this order was paid on chain (possibly submitted by someone else with your signature). Nothing more was sent.", receipt } };
            }
          }
          throw e;
        }
      };
      let hashes: string[] = [];
      let res;
      const auth = await authDomain(tk.address); // 已知支持 EIP-3009 的币拿不到签名信息会直接报错，不会悄悄改走授权直付
      if (auth) {
        if (auth.chainId !== BASE_SEPOLIA_CHAIN_ID || getAddress(auth.verifyingContract) !== tk.address) {
          fail(`Token ${tk.address} reports a signing domain for chain ${auth.chainId} / ${auth.verifyingContract}; refusing to sign a payment authorization.`);
        }
        // nonce 绑定订单号、收款地址、退款承诺和推荐凭证：提交人改不了，也删不掉推荐。
        const refHash = await chain.read<Hex>("referralHash", [refArg(ref)]);
        const nonce = await chain.read<Hex>("authNonce", [to, job, lockPayTo, lockPledge, refHash]);
        const validBefore = (await now()) + 600n; // 授权 10 分钟内有效，缩短被拿去单独提交的窗口
        const sig = await chain.requireWallet().signTypedData({
          domain: auth,
          types: {
            ReceiveWithAuthorization: [
              { name: "from", type: "address" }, { name: "to", type: "address" }, { name: "value", type: "uint256" },
              { name: "validAfter", type: "uint256" }, { name: "validBefore", type: "uint256" }, { name: "nonce", type: "bytes32" },
            ],
          },
          primaryType: "ReceiveWithAuthorization",
          // 收款方是登记处：只有登记处能用这个签名，它在同一笔交易里把钱原样转给卖家。
          message: { from: me(), to: d.registry, value, validAfter: 0n, validBefore, nonce },
        });
        const { r, s, v } = hexToSignature(sig);
        res = await payOrRecover(() => chain.write("payWithAuthorization", [to, tk.address, me(), value, 0n, validBefore, job, lockPayTo, lockPledge, Number(v), r, s, refArg(ref)], undefined, ` jobRef: ${job}`));
      } else {
        hashes = await chain.ensureAllowance(tk.address, value);
        res = await payOrRecover(() => chain.write("payDirect", [to, tk.address, value, job, lockPayTo, lockPledge, refArg(ref)], undefined, ` jobRef: ${job} (retry with this jobRef; the registry accepts it only once)`));
      }
      if ("recovered" in res) return res.recovered;
      const method = auth ? "eip3009_authorization" : "direct_transfer";
      // 交易已经成功：后面的读取出错也要把交易哈希交回去，免得调用方以为没付而重付。
      try {
        const [ev] = parseEventLogs({ abi: registryAbi as Abi, eventName: "Paid", logs: res.receipt.logs }) as unknown as { args: { receiptId: bigint } }[];
        const receiptId = Number(ev.args.receiptId);
        const { _raw, ...receipt } = await receiptView(receiptId);
        return { ok: true, receiptId, method, approvalTxs: hashes.map(tx), tx: tx(res.hash), receipt };
      } catch {
        return { ok: true, method, tx: tx(res.hash), jobRef: job, note: "Payment succeeded on chain but its receipt could not be read just now. Do NOT pay again; find it with list_receipts." };
      }
    });

  /** 只对已知支持 EIP-3009 的币（tUSDC、Circle 测试 USDC）用签名付款；读不到签名信息就报错，绝不悄悄降级。
   *  EIP-3009 only for known tokens; failure to read the domain is an error, never a silent fallback. */
  async function authDomain(t: Address) {
    if (!EIP3009_TOKENS.has(t) && t !== d.usdc) return null;
    try {
      const dom = (await chain.publicClient.readContract({ address: t, abi: EIP712_DOMAIN_ABI, functionName: "eip712Domain" })) as readonly unknown[];
      return { name: dom[1] as string, version: dom[2] as string, chainId: Number(dom[3]), verifyingContract: dom[4] as Address };
    } catch {
      try {
        const [name, version] = await Promise.all([
          chain.publicClient.readContract({ address: t, abi: EIP712_DOMAIN_ABI, functionName: "name" }) as Promise<string>,
          chain.publicClient.readContract({ address: t, abi: EIP712_DOMAIN_ABI, functionName: "version" }) as Promise<string>,
        ]);
        return { name, version, chainId: BASE_SEPOLIA_CHAIN_ID, verifyingContract: t };
      } catch (e) {
        return fail(`Could not read the signing details of ${t} (${chain.describe(e)}); not paying. Try again shortly.`);
      }
    }
  }

  tool("sign_seller_receipt", "Sign a seller receipt (seller)",
    "As the seller, sign a receipt for a payment the buyer made outside the registry (for example through an x402 facilitator), so the buyer can record it with record_seller_receipt. " +
      "The server first checks paymentTx on Base Sepolia: it must have succeeded and moved exactly this amount of this token from the buyer to your payout address, outside the registry. paidAt is taken from that block. Off-chain signature, no transaction; capped like payments.",
    { buyer: address, amount, token, jobRef: z.string().max(200), paymentTx: z.string().regex(/^0x[0-9a-fA-F]{64}$/).describe("Hash of the payment transaction on Base Sepolia"), paidAt: int().optional().describe("Only used when this server allows unverified receipts (SYNTHFIDE_ALLOW_UNVERIFIED_SELLER_RECEIPTS)") },
    "sign", async ({ buyer, amount: a, token: t, jobRef, paidAt: givenPaidAt, paymentTx }) => {
      const tk = await resolveToken(t);
      const value = parseAmount(a, tk.decimals);
      capped(value, tk.decimals, "Seller receipt");
      const seller = await chain.read<Row>("getAgent", [me()]);
      if (!seller.registered) fail("This wallet is not a registered seller.");
      let paidAt: number;
      let verified = false;
      const rc = await chain.publicClient.getTransactionReceipt({ hash: paymentTx as Hex }).catch(() => null);
      if (rc) {
        // 核实：交易成功、不是经登记处付的（那种已经有收据）、里面有一笔“这个币、从买家到我的收款地址、金额正好”的转账。
        if (rc.status !== "success") fail(`Transaction ${paymentTx} failed on chain; not signing.`);
        if (rc.logs.some((l) => getAddress(l.address) === d.registry)) fail("That payment went through the registry and already has a receipt; not signing a second one.");
        const moves = parseEventLogs({ abi: parseAbi(["event Transfer(address indexed from, address indexed to, uint256 value)"]), eventName: "Transfer", logs: rc.logs });
        const hit = moves.some((l) => getAddress(l.address) === tk.address && getAddress(l.args.from) === getAddress(buyer) && [me(), getAddress(seller.payTo)].includes(getAddress(l.args.to)) && l.args.value === value);
        if (!hit) fail(`Transaction ${paymentTx} does not move ${a} ${tk.symbol} from ${getAddress(buyer)} to your payout address; not signing.`);
        paidAt = Number((await chain.publicClient.getBlock({ blockNumber: rc.blockNumber })).timestamp);
        verified = true;
      } else {
        if (!config.allowUnverifiedSellerReceipts) fail(`Transaction ${paymentTx} was not found on Base Sepolia, so the payment cannot be verified; not signing. (A server operator can allow unverified receipts with SYNTHFIDE_ALLOW_UNVERIFIED_SELLER_RECEIPTS=1.)`);
        if (givenPaidAt === undefined) fail("paidAt is required for an unverified receipt.");
        paidAt = givenPaidAt;
      }
      const signature = await chain.requireWallet().signTypedData({
        domain: domain(),
        types: {
          SellerReceipt: [
            { name: "buyer", type: "address" }, { name: "token", type: "address" }, { name: "amount", type: "uint256" },
            { name: "jobRef", type: "bytes32" }, { name: "paidAt", type: "uint64" }, { name: "paymentTx", type: "bytes32" },
          ],
        },
        primaryType: "SellerReceipt",
        message: { buyer: getAddress(buyer), token: tk.address, amount: value, jobRef: toJobRef(jobRef), paidAt: BigInt(paidAt), paymentTx: paymentTx as Hex },
      });
      return { seller: me(), buyer: getAddress(buyer), token: tk.symbol, amount: a, jobRef, paidAt, paymentTx, paymentVerified: verified, sellerSignature: signature };
    });

  tool("record_seller_receipt", "Record a seller receipt (buyer)",
    "As the buyer, record a payment made elsewhere using the seller's signed receipt. Recorded receipts cannot be reviewed (only on-chain payments can) but can be disputed and count for referral attribution.",
    { agent: address, amount, token, jobRef: z.string().max(200), paidAt: int(), paymentTx: z.string().regex(/^0x[0-9a-fA-F]{64}$/), sellerSignature: z.string().regex(/^0x[0-9a-fA-F]+$/), referral },
    true, async ({ agent, amount: a, token: t, jobRef, paidAt, paymentTx, sellerSignature, referral: ref }) => {
      const tk = await resolveToken(t);
      const res = await chain.write("recordSellerReceipt", [getAddress(agent), tk.address, parseAmount(a, tk.decimals), toJobRef(jobRef), BigInt(paidAt), paymentTx, sellerSignature, refArg(ref)]);
      const [ev] = parseEventLogs({ abi: registryAbi as Abi, eventName: "Paid", logs: res.receipt.logs }) as unknown as { args: { receiptId: bigint } }[];
      return { ok: true, receiptId: Number(ev.args.receiptId), tx: tx(res.hash) };
    });

  tool("review_receipt", "Review with a receipt", "Rate the seller 1-5 for a receipt you paid on chain. One review per receipt; weight equals the payment amount.", { receiptId: id, score: int().pipe(z.number().min(1).max(5)) }, true, async ({ receiptId, score }) => {
    const r = await ownReceipt(receiptId);
    if (r.reviewed) fail(`Receipt #${receiptId} is already reviewed.`);
    if (r.disputed) fail(`Receipt #${receiptId} is disputed; the dispute outcome replaces a review.`);
    const { hash } = await chain.write("review", [BigInt(receiptId), score]);
    return { ok: true, tx: tx(hash), agent: (await publicProfile(r.agent)).reputation };
  });

  tool("open_dispute", "Open a dispute",
    "As the buyer on a receipt, open a dispute within the dispute window. Free to open (no deposit). Randomly drawn reviewers decide. If the seller loses, the payment counts as 0 stars, and if it had a refund pledge it must refund you within the pledged hours.",
    { receiptId: id, evidenceURI: uri.describe("Link or data: URI with evidence reviewers can read (what was promised, what was delivered)") }, true, async ({ receiptId, evidenceURI }) => {
      const r = await ownReceipt(receiptId);
      if (r.disputed) fail(`Receipt #${receiptId} is already disputed.`);
      if (!r.disputeWindowOpen) fail(`The dispute window for receipt #${receiptId} closed at ${r.disputeDeadline}.`);
      const res = await chain.write("openDispute", [BigInt(receiptId), evidenceURI]);
      const [ev] = parseEventLogs({ abi: registryAbi as Abi, eventName: "DisputeOpened", logs: res.receipt.logs }) as unknown as { args: { disputeId: bigint } }[];
      return { ok: true, disputeId: Number(ev.args.disputeId), refundPledgeHours: r.refundPledgeHours, tx: tx(res.hash), next: "Follow it with get_dispute." };
    });

  tool("commit_vote", "Commit a sealed vote (reviewer)",
    "As an approved reviewer drawn for a dispute, submit a sealed vote during the commit phase. Returns a random salt: KEEP IT, you need it for reveal_vote. Not revealing is recorded as a missed vote.",
    { disputeId: id, sellerAtFault: z.boolean() }, true, async ({ disputeId, sellerAtFault }) => {
      const did = BigInt(disputeId);
      if (!(await chain.read<boolean>("isSelected", [did, me()]))) fail("This wallet was not drawn for this dispute (or the draw needs one more block).");
      // 盐用密码学随机数，哈希在本地算，节点在公开之前看不到投票内容。
      const salt = toHex(randomBytes(32));
      const h = keccak256(encodeAbiParameters([{ type: "uint256" }, { type: "address" }, { type: "bool" }, { type: "bytes32" }], [did, me(), sellerAtFault, salt]));
      // 先把随机码放进“未确认”提示里：交易发出后哪怕等确认超时，调用方也拿得到随机码去公开投票。
      const { hash } = await chain.write("commitVote", [did, h], undefined, ` Your vote: sellerAtFault=${sellerAtFault}, salt=${salt}. KEEP the salt; you need it for reveal_vote.`);
      return { ok: true, tx: tx(hash), salt, sellerAtFault, next: "After the commit phase ends, call reveal_vote with the same choice and this salt." };
    });

  tool("reveal_vote", "Reveal a vote (reviewer)", "Reveal your sealed vote during the reveal phase with the salt returned by commit_vote.",
    { disputeId: id, sellerAtFault: z.boolean(), salt: z.string().regex(/^0x[0-9a-fA-F]{64}$/) }, true, async ({ disputeId, sellerAtFault, salt }) => {
      const { hash } = await chain.write("revealVote", [BigInt(disputeId), sellerAtFault, salt]);
      return { ok: true, tx: tx(hash) };
    });

  tool("resolve_dispute", "Resolve a dispute", "Settle a dispute after its reveal phase. Anyone can call it. Changes records only; moves no money.", { disputeId: id }, true, async ({ disputeId }) => {
    const { hash } = await chain.write("resolve", [BigInt(disputeId)]);
    const { x } = await disputeView(disputeId);
    return { ok: true, tx: tx(hash), status: STATUS[x.status], refundDeadline: x.refundDeadline > 0n ? iso(x.refundDeadline) : null };
  });

  tool("refund_buyer", "Refund the buyer (seller)",
    "As the seller, refund the buyer of a dispute you lost. The money goes from this wallet straight to the buyer (sets the token allowance to this amount if the current one is short). Paying another seller's refund needs onBehalfOfSeller: true.",
    { disputeId: id, onBehalfOfSeller: z.boolean().optional().describe("Set true only to pay a refund for a seller other than this wallet") }, true, async ({ disputeId, onBehalfOfSeller }) => {
      const { x } = await disputeView(disputeId);
      if (x.status !== 2 || x.refunded) fail("No refund is due on this dispute.");
      const r = await chain.read<Row>("getReceipt", [x.receiptId]);
      // 只认卖家本人：卖家自己填的收款地址不算授权（谁都能把别人的地址填成自己的收款地址）。
      if (!onBehalfOfSeller && r.agent !== me()) fail(`This dispute is about seller ${r.agent}, not this wallet. Pass onBehalfOfSeller: true only if you really mean to pay that seller's refund from this wallet.`);
      // 核对代币精度没变（不要求代币仍在可用列表里：下架的币也得能退款）
      const [dec, live] = await Promise.all([chain.read<number>("tokenDecimals", [r.token]), chain.read<number>("decimals", [], r.token)]);
      if (Number(dec) !== Number(live)) fail(`Token ${r.token} now reports ${live} decimals but the registry recorded ${dec}; refusing to move money.`);
      capped(r.amount, Number(dec), "Refund");
      const approvals = await chain.ensureAllowance(r.token, r.amount);
      const { hash } = await chain.write("refund", [BigInt(disputeId)]);
      return { ok: true, refundedTo: r.buyer, amount: usd(r.usdValue), approvalTxs: approvals.map(tx), tx: tx(hash) };
    });

  tool("confirm_refund", "Confirm a refund received (buyer)", "As the buyer, confirm that the seller refunded you outside the registry, which clears the pending refund.", { disputeId: id }, true, async ({ disputeId }) => {
    const { hash } = await chain.write("confirmRefund", [BigInt(disputeId)]);
    return { ok: true, tx: tx(hash) };
  });

  tool("mark_breach", "Mark a broken refund pledge",
    "Anyone can call this after a seller lost a dispute under a refund pledge and the refund deadline passed without a refund. Permanently marks the seller and sets its score to 0.",
    { disputeId: id }, true, async ({ disputeId }) => {
      const { hash } = await chain.write("markBreach", [BigInt(disputeId)]);
      return { ok: true, tx: tx(hash) };
    });
}
