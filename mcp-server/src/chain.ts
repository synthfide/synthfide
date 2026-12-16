import {
  BaseError,
  ContractFunctionRevertedError,
  createPublicClient,
  createWalletClient,
  http,
  zeroAddress,
  type Abi,
  type Address,
  type Hash,
  type PublicClient,
  type TransactionReceipt,
  type WalletClient,
} from "viem";
import { privateKeyToAccount, type PrivateKeyAccount } from "viem/accounts";
import { baseSepolia } from "viem/chains";
import { registryAbi, tokenAbi } from "./abi.js";
import { BASE_SEPOLIA_CHAIN_ID, EXPLORER, KNOWN_MAINNETS, redact, type Config, type Deployment } from "./config.js";

export class UserFacingError extends Error {}

const HINTS: Record<string, string> = {
  NotRegistered: "this agent is not registered (register_agent first)",
  AlreadyRegistered: "already registered as an agent",
  PayToTaken: "that payout address already belongs to another agent",
  TokenNotAllowed: "this token is not accepted by the registry",
  BelowMinPayment: "below the minimum payment",
  SelfPayment: "an agent cannot pay itself",
  BadSignature: "signature does not match the seller",
  ReceiptAlreadyRecorded: "this seller receipt was already recorded",
  BadReferral: "the referral voucher is invalid, expired, or for another buyer/agent",
  NotBuyer: "only the buyer on this receipt can do this",
  AlreadyReviewed: "receipt already reviewed",
  BadScore: "score must be 1 to 5",
  UnverifiedReceipt: "seller-attested receipts cannot be reviewed (only on-chain payments can)",
  ReceiptDisputed: "receipt is disputed; the outcome replaces a review",
  AlreadyDisputed: "receipt already disputed",
  DisputeWindowClosed: "the dispute window has closed",
  PledgeTooLong: "refund pledge is longer than the maximum allowed",
  DisputeNotOpen: "the dispute is not open",
  VotingClosed: "the commit phase is over",
  AlreadyVoted: "already voted on this dispute",
  ConflictOfInterest: "the buyer and the seller cannot vote on their own dispute",
  NotReviewer: "this wallet is not an approved reviewer",
  NotSelected: "this reviewer was not drawn for this dispute (or the draw is not ready yet: wait one block)",
  NotRevealPhase: "not in the reveal phase",
  NotCommitted: "no sealed vote from this wallet",
  BadReveal: "vote or salt does not match the sealed vote",
  VotingStillOpen: "voting or reveal is still in progress",
  NoRefundDue: "no refund is due on this dispute (not lost, already refunded, or no pledge)",
  RefundDeadlineNotPassed: "the seller's refund deadline has not passed yet",
};

const REG = registryAbi as Abi;
const TOKEN = tokenAbi as Abi;

export class Chain {
  readonly publicClient: PublicClient;
  /** 只用来查事件日志。Only used for eth_getLogs. */
  readonly logClient: PublicClient;
  readonly account?: PrivateKeyAccount;
  readonly referralAccount?: PrivateKeyAccount;
  readonly d: Deployment;
  private readonly wallet?: WalletClient;
  private checked = false;

  constructor(private readonly config: Config) {
    this.d = config.deployment;
    // 同一时刻发起的多个读取合并成一次 Multicall3 调用，再和其他请求合并成一个 HTTP 批量请求。
    const transport = http(config.rpcUrl, { timeout: 30_000, retryCount: 2, batch: true });
    this.publicClient = createPublicClient({ chain: baseSepolia, transport, batch: { multicall: true } }) as PublicClient;
    this.logClient = config.logRpcUrl === config.rpcUrl
      ? this.publicClient
      : (createPublicClient({ chain: baseSepolia, transport: http(config.logRpcUrl, { timeout: 30_000, retryCount: 2 }) }) as PublicClient);
    if (config.privateKey) {
      this.account = privateKeyToAccount(config.privateKey);
      this.wallet = createWalletClient({ account: this.account, chain: baseSepolia, transport });
    }
    if (config.referralKey) this.referralAccount = privateKeyToAccount(config.referralKey);
  }

  get canWrite(): boolean {
    return !!this.wallet;
  }

  /** 首次使用前核对 chainId（拒绝主网）和合约代码。Verify chain id (rejects mainnet) and contract code once. */
  async ensureNetwork(): Promise<void> {
    if (this.checked) return;
    let chainId: number;
    try {
      chainId = await this.publicClient.getChainId();
    } catch (e) {
      throw new UserFacingError(`Cannot reach RPC endpoint: ${this.describe(e)}`);
    }
    if (chainId !== BASE_SEPOLIA_CHAIN_ID) {
      const name = KNOWN_MAINNETS[chainId];
      throw new UserFacingError(
        `${name ? `Refusing to run on ${name}` : `RPC is on chainId ${chainId}`} (chainId ${chainId}). This server only works on Base Sepolia testnet (chainId ${BASE_SEPOLIA_CHAIN_ID}).`,
      );
    }
    if (this.d.registry === zeroAddress) {
      throw new UserFacingError("The non-custodial TrustRegistry is not deployed yet. Set SYNTHFIDE_REGISTRY to its address.");
    }
    const code = await this.publicClient.getCode({ address: this.d.registry });
    if (!code || code === "0x") throw new UserFacingError(`No TrustRegistry contract at ${this.d.registry} on this RPC.`);
    this.checked = true;
  }

  requireWallet(): PrivateKeyAccount {
    if (!this.account) {
      throw new UserFacingError(
        "This tool sends a transaction and needs a wallet. Set SYNTHFIDE_PRIVATE_KEY in the MCP server's environment " +
          "(a throwaway Base Sepolia test key, never a key that holds real funds).",
      );
    }
    return this.account;
  }

  /** 读登记处（默认）或某个代币。Read the registry (default) or a token. */
  read<T>(fn: string, args: readonly unknown[] = [], token?: Address): Promise<T> {
    const [address, abi] = token ? [token, TOKEN] : [this.d.registry, REG];
    return this.publicClient.readContract({ address, abi, functionName: fn, args }) as Promise<T>;
  }

  /** 先模拟再发送，等待上链。每次发交易前都重新核对 chainId。
   *  pendingHint 会附在“已发出未确认”的提示里（比如密封投票的随机码，丢了就没法公开投票）。
   *  Simulate, send, wait for one confirmation; re-checks the chain id before every send. */
  async write(fn: string, args: readonly unknown[] = [], token?: Address, pendingHint = ""): Promise<{ hash: Hash; receipt: TransactionReceipt }> {
    const account = this.requireWallet();
    const [address, abi] = token ? [token, TOKEN] : [this.d.registry, REG];
    try {
      const chainId = await this.publicClient.getChainId();
      if (chainId !== BASE_SEPOLIA_CHAIN_ID) throw new UserFacingError(`RPC switched to chainId ${chainId}; refusing to send. This server only works on Base Sepolia (${BASE_SEPOLIA_CHAIN_ID}).`);
      const sim = await this.publicClient.simulateContract({ account, address, abi, functionName: fn, args });
      const hash = await this.wallet!.writeContract(sim.request as Parameters<WalletClient["writeContract"]>[0]);
      let receipt: TransactionReceipt;
      let replaced: string | undefined;
      try {
        receipt = await this.publicClient.waitForTransactionReceipt({
          hash,
          timeout: 180_000,
          onReplaced: (r) => { replaced = `${r.reason} by ${r.transaction.hash}`; },
        });
      } catch {
        // 交易已经发出但还没确认：不要让调用方以为失败而重发（可能重复付款）。
        throw new UserFacingError(`Transaction ${hash} was sent but is not confirmed yet. Do NOT resend; check ${EXPLORER}/tx/${hash} (or get_receipt / list_receipts) in a few minutes.${pendingHint}`);
      }
      // 被同一 nonce 的其他交易替换或取消时，不能当成原操作成功。A replaced/cancelled tx is not this action's success.
      if (replaced || receipt.transactionHash.toLowerCase() !== hash.toLowerCase()) {
        throw new UserFacingError(`Transaction ${hash} was replaced (${replaced ?? receipt.transactionHash}); the requested action may not have happened. Check ${EXPLORER}/tx/${hash}.`);
      }
      if (receipt.status !== "success") throw new UserFacingError(`Transaction ${hash} reverted on chain.`);
      return { hash, receipt };
    } catch (e) {
      throw e instanceof UserFacingError ? e : new UserFacingError(this.describe(e));
    }
  }

  /** 已有授权够用就不动；不够时把授权设成本次付款的金额（USDT 要求先把非零额度归零）。从不设无限授权。
   *  Existing allowance enough: leave it. Otherwise set it to this amount (zeroing a non-zero one first, as USDT requires). Never unlimited. */
  async ensureAllowance(token: Address, amount: bigint): Promise<Hash[]> {
    const current = await this.read<bigint>("allowance", [this.requireWallet().address, this.d.registry], token);
    if (current >= amount) return [];
    const hashes: Hash[] = [];
    if (current > 0n) hashes.push((await this.write("approve", [this.d.registry, 0n], token)).hash);
    hashes.push((await this.write("approve", [this.d.registry, amount], token)).hash);
    return hashes;
  }

  /** 把错误变成一句话，并抹掉私钥。One-line error text with private keys stripped. */
  describe(e: unknown): string {
    let msg = e instanceof Error ? e.message : String(e);
    if (e instanceof BaseError) {
      const revert = e.walk((x) => x instanceof ContractFunctionRevertedError);
      if (revert instanceof ContractFunctionRevertedError) {
        const name = revert.data?.errorName ?? revert.reason ?? "unknown";
        msg = `Contract reverted: ${name}${HINTS[name] ? ` (${HINTS[name]})` : ""}`;
      } else {
        msg = e.shortMessage || e.message;
      }
    }
    return redact(msg, this.config.privateKey, this.config.referralKey);
  }
}
