import type { Address, Hex } from "viem";
import { cacheDirFrom } from "./data.js";

/** Base Sepolia 是唯一允许的网络。Base Sepolia is the only network this server will talk to. */
export const BASE_SEPOLIA_CHAIN_ID = 84532;
export const DEFAULT_RPC_URL = "https://sepolia.base.org";
export const EXPLORER = "https://sepolia.basescan.org";

/** 已知主网 chainId，命中时给出明确的拒绝信息。Known mainnets, rejected with an explicit message. */
export const KNOWN_MAINNETS: Record<number, string> = {
  1: "Ethereum mainnet",
  8453: "Base mainnet",
  10: "OP mainnet",
  42161: "Arbitrum One",
  137: "Polygon PoS",
  56: "BNB Smart Chain",
};

/** 不托管资金版 TrustRegistry 的部署地址，见 ../DEPLOYED-base-sepolia.md。可用环境变量覆盖（本地测试用）。
 *  Non-custodial TrustRegistry deployment; overridable with env vars (used by local tests). */
export interface Deployment {
  registry: Address;
  usdc: Address; // tUSDC，带 EIP-3009
  usdt: Address; // tUSDT，模仿真 USDT
  fromBlock: bigint; // 部署所在区块，查事件从这里开始
}

// 2026-12-15 部署（Synthfide 不托管资金版），见 ../DEPLOYED-base-sepolia.md
export const DEFAULT_DEPLOYMENT: Deployment = {
  registry: "0x39E0ea2517bd1405a69fdCEf6aba24f35d909F91",
  usdc: "0x287046F831771d9cF2dCF241B475C215FAE5d794",
  usdt: "0x39D55C9b487B4Ea8Dd171E96A3c494840862262c",
  fromBlock: 72345642n,
};

export const USDC_DECIMALS = 6;
/** 查日志的默认节点：一次最多 50,000 个区块。Default log RPC: up to 50,000 blocks per query. */
/** 历史日志默认来源。Default history log source. */
export const DEFAULT_BLOCKSCOUT_URL = "https://base-sepolia.blockscout.com";
export const DEFAULT_LOG_RPC_URL = "https://base-sepolia-rpc.publicnode.com";

export interface Config {
  rpcUrl: string;
  /** 查事件日志用的节点（sepolia.base.org 每次只能查 200 个区块，太慢）。RPC used for eth_getLogs. */
  logRpcUrl: string;
  /** 历史日志首选来源（Blockscout），undefined 表示不用。History log source; undefined = disabled. */
  blockscoutUrl?: string;
  /** 本机缓存目录，undefined 表示不缓存。Local cache dir; undefined = no cache. */
  cacheDir?: string;
  deployment: Deployment;
  /** 推荐凭证签名私钥（只有官方服务器有）。只在内存中保存，绝不输出。Referral signer key; never printed. */
  referralKey?: Hex;
  /** 只在内存中保存，绝不输出。Kept in memory only; never printed. */
  privateKey?: Hex;
  /** 单笔付款 / 保证金上限（tUSDC 最小单位）。Per-call spending cap in base units. */
  maxAmount: bigint;
  /** 允许卖家为无法在本链核实的付款签回执（默认不允许）。Allow signing seller receipts for payments this server cannot verify on chain. */
  allowUnverifiedSellerReceipts?: boolean;
}

export class ConfigError extends Error {}

const PK_RE = /^0x[0-9a-fA-F]{64}$/;

export function loadConfig(input: NodeJS.ProcessEnv = process.env): Config {
  // 旧名字 AGENT_TRUST_* 仍然认（项目改名为 Synthfide 之前的写法）。Legacy AGENT_TRUST_* names still work.
  const env: NodeJS.ProcessEnv = { ...input };
  for (const [k, v] of Object.entries(input)) if (k.startsWith("AGENT_TRUST_") && env[`SYNTHFIDE_${k.slice(12)}`] === undefined) env[`SYNTHFIDE_${k.slice(12)}`] = v;
  const rpcUrl = (env.SYNTHFIDE_RPC_URL || DEFAULT_RPC_URL).trim();
  if (!/^https?:\/\//.test(rpcUrl)) {
    throw new ConfigError("SYNTHFIDE_RPC_URL must start with http:// or https://");
  }

  const privateKey = readKey(env, "SYNTHFIDE_PRIVATE_KEY");
  const referralKey = readKey(env, "SYNTHFIDE_REFERRAL_KEY");
  const addr = (name: string, fallback: Address): Address => {
    const v = env[name]?.trim();
    if (!v) return fallback;
    if (!/^0x[0-9a-fA-F]{40}$/.test(v)) throw new ConfigError(`${name} must be a 0x address`);
    return v as Address;
  };
  const deployment: Deployment = {
    registry: addr("SYNTHFIDE_REGISTRY", DEFAULT_DEPLOYMENT.registry),
    usdc: addr("SYNTHFIDE_USDC", DEFAULT_DEPLOYMENT.usdc),
    usdt: addr("SYNTHFIDE_USDT", DEFAULT_DEPLOYMENT.usdt),
    fromBlock: env.SYNTHFIDE_FROM_BLOCK ? BigInt(env.SYNTHFIDE_FROM_BLOCK) : DEFAULT_DEPLOYMENT.fromBlock,
  };

  const capText = (env.SYNTHFIDE_MAX_AMOUNT || "1000").trim();
  if (!/^\d+(\.\d{1,6})?$/.test(capText)) {
    throw new ConfigError("SYNTHFIDE_MAX_AMOUNT must be a decimal tUSDC amount, e.g. 1000");
  }
  const [whole, frac = ""] = capText.split(".");
  const maxAmount = BigInt(whole) * 10n ** 6n + BigInt(frac.padEnd(6, "0") || "0");

  const allowUnverifiedSellerReceipts = /^(1|true|yes)$/i.test((env.SYNTHFIDE_ALLOW_UNVERIFIED_SELLER_RECEIPTS || "").trim());
  // 查日志默认用允许大跨度查询的公共节点；自己设了 SYNTHFIDE_RPC_URL 的就沿用它（除非另设 SYNTHFIDE_LOG_RPC_URL）。
  const logRpcUrl = (env.SYNTHFIDE_LOG_RPC_URL || (env.SYNTHFIDE_RPC_URL ? rpcUrl : DEFAULT_LOG_RPC_URL)).trim();
  if (!/^https?:\/\//.test(logRpcUrl)) throw new ConfigError("SYNTHFIDE_LOG_RPC_URL must be an http(s) URL");
  const bs = (env.SYNTHFIDE_BLOCKSCOUT_URL ?? DEFAULT_BLOCKSCOUT_URL).trim();
  const blockscoutUrl = /^(off|none|0|false|)$/i.test(bs) ? undefined : bs;
  if (blockscoutUrl && !/^https?:\/\//.test(blockscoutUrl)) throw new ConfigError("SYNTHFIDE_BLOCKSCOUT_URL must be an http(s) URL or \"off\"");
  const cacheDir = cacheDirFrom(env);
  return { rpcUrl, logRpcUrl, blockscoutUrl, cacheDir, deployment, privateKey, referralKey, maxAmount, allowUnverifiedSellerReceipts };
}

function readKey(env: NodeJS.ProcessEnv, name: string): Hex | undefined {
  const raw = env[name]?.trim();
  if (!raw) return undefined;
  const withPrefix = raw.startsWith("0x") ? raw : `0x${raw}`;
  // 错误信息里绝不带上传入的值。Never echo the value in the error.
  if (!PK_RE.test(withPrefix)) throw new ConfigError(`${name} is not a 32-byte hex private key (value not shown)`);
  return withPrefix as Hex;
}

/** 把任何文本里出现的私钥抹掉。Strip private keys from any text before it leaves the process. */
export function redact(text: string, ...keys: (Hex | undefined)[]): string {
  for (const k of keys) {
    if (!k) continue;
    text = text.replace(new RegExp(`(0x)?${k.slice(2)}`, "gi"), "[REDACTED]");
  }
  return text;
}
