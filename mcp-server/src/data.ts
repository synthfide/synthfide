// 链上记录的数据层：从可替换的数据源取事件日志，存在本机，下次只补新增区块。
// 推荐和派单共用这里的同一份数据；数据不全时如实报告，不当作“没有问题”。
// Chain-data layer: event logs from swappable sources, persisted locally, synced incrementally.
// Recommendation and dispatch share one snapshot; incomplete data is reported, never treated as "clean".
import { mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { getAddress, type Address, type Hex, type PublicClient } from "viem";

/** 一条原始事件日志（带区块时间）。A raw log with its block time. */
export interface RawLog {
  address: Address;
  topics: Hex[];
  data: Hex;
  blockNumber: bigint;
  logIndex: number;
  txHash: Hex;
  time: number;
}

/** 数据源：给定合约和区块范围，返回其中全部日志。A source returns every log of one contract in a block range. */
export interface LogSource {
  name: string;
  /** 这个数据源已经索引到的最新区块。Latest block this source has indexed. */
  head(): Promise<bigint>;
  logs(address: Address, from: bigint, to: bigint): Promise<RawLog[]>;
}

/** 快照的完整程度。How complete a snapshot is. */
export type Integrity = "verified" | "partial" | "unknown";

const HEX32 = /^0x[0-9a-fA-F]{64}$/;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** 有限并发 + 指数退避重试。Limited concurrency plus exponential-backoff retries. */
function limiter(max: number) {
  let active = 0;
  const waiters: (() => void)[] = [];
  return async <T>(fn: () => Promise<T>): Promise<T> => {
    if (active >= max) await new Promise<void>((r) => waiters.push(r));
    active++;
    try {
      return await fn();
    } finally {
      active--;
      waiters.shift()?.();
    }
  };
}
/** 被限流（429）时不重试，直接换下一个数据源。Rate limits are not retried: the caller moves to the next source. */
class RateLimited extends Error {}
async function retry<T>(fn: () => Promise<T>, tries = 3): Promise<T> {
  for (let i = 0; ; i++) {
    try {
      return await fn();
    } catch (e) {
      if (e instanceof RateLimited || i >= tries - 1) throw e;
      await sleep(500 * 2 ** i);
    }
  }
}

// ------------------------------------------------------------------ Blockscout（Etherscan 兼容接口）
/** Blockscout 的 getLogs 一次最多返回 1000 条；满了就把区块范围对半分再查，保证不截断。
 *  Blockscout getLogs returns at most 1000 logs; a full page is split in half so nothing is cut off. */
export function blockscoutSource(baseUrl: string): LogSource {
  const run = limiter(3);
  const api = async (params: Record<string, string>) =>
    retry(() =>
      run(async () => {
        const url = `${baseUrl.replace(/\/$/, "")}/api?${new URLSearchParams(params)}`;
        const res = await fetch(url, { signal: AbortSignal.timeout(30_000) });
        if (res.status === 429) throw new RateLimited("Blockscout rate limit");
        if (!res.ok) throw new Error(`Blockscout HTTP ${res.status}`);
        const j = (await res.json()) as { status?: string; message?: string; result: unknown };
        if (/too many requests|rate limit/i.test(String(j.message))) throw new RateLimited("Blockscout rate limit");
        return j;
      }),
    );
  const fetchRange = async (address: Address, from: bigint, to: bigint): Promise<RawLog[]> => {
    const j = await api({ module: "logs", action: "getLogs", address, fromBlock: String(from), toBlock: String(to) });
    // 只认两种回答：成功的数组，或明确的“没有记录”。Accept only a successful array or an explicit "no records".
    if (j.status === "0" && /no (records|logs) found/i.test(String(j.message)) && (j.result == null || (Array.isArray(j.result) && !j.result.length))) return [];
    if (j.status !== "1" || !Array.isArray(j.result)) throw new Error(`Blockscout getLogs: ${String(j.message ?? j.result).slice(0, 120)}`);
    const rows = j.result as { address: string; topics: (string | null)[]; data: string; blockNumber: string; logIndex: string; transactionHash: string; timeStamp: string }[];
    if (rows.length >= 1000) {
      if (from === to) throw new Error(`Blockscout returned 1000+ logs for block ${from}; cannot page safely`);
      const mid = (from + to) / 2n;
      return [...(await fetchRange(address, from, mid)), ...(await fetchRange(address, mid + 1n, to))];
    }
    return rows.map((r) => {
      // 格式不对就整段作废、换节点查。Any malformed row rejects the whole range.
      const topics = [...r.topics];
      while (topics.length && topics[topics.length - 1] == null) topics.pop(); // 只去掉末尾的空 topic
      const bad = (why: string) => new Error(`Blockscout returned a malformed log (${why})`);
      if (getAddress(r.address) !== getAddress(address)) throw bad("address");
      if (topics.some((t) => !t || !HEX32.test(t))) throw bad("topics");
      if (!HEX32.test(r.transactionHash) || !/^0x[0-9a-fA-F]*$/.test(r.data ?? "") || !r.logIndex || !r.timeStamp) throw bad("fields");
      const bn = BigInt(r.blockNumber);
      if (bn < from || bn > to) throw bad("block out of range");
      return { address: getAddress(r.address), topics: topics as Hex[], data: r.data as Hex, blockNumber: bn, logIndex: Number(BigInt(r.logIndex)), txHash: r.transactionHash as Hex, time: Number(BigInt(r.timeStamp)) };
    });
  };
  return {
    name: "blockscout",
    head: async () => {
      const j = await api({ module: "block", action: "eth_block_number" });
      return BigInt(j.result as string);
    },
    logs: fetchRange,
  };
}

// ------------------------------------------------------------------ 节点 eth_getLogs（兜底）
/** 用节点 eth_getLogs 分段查；节点报出跨度上限就按上限切。RPC fallback, splitting by the node's range limit. */
export function rpcSource(client: PublicClient, name = "rpc", chainId?: number): LogSource {
  const run0 = limiter(4);
  let checked = chainId === undefined;
  // 第一次用之前确认节点是对的链。Check the node's chain before first use.
  const run = async <T>(fn: () => Promise<T>): Promise<T> => {
    if (!checked) {
      if ((await run0(() => client.getChainId())) !== chainId) throw new Error(`${name}: wrong chain`);
      checked = true;
    }
    return run0(fn);
  };
  let span = 50_000n;
  // 同一区块只查一次时间；只留最近的 5000 个。One lookup per block, bounded.
  const blockTime = new Map<bigint, Promise<number>>();
  const timeOf = (b: bigint) => {
    let p = blockTime.get(b);
    if (!p) {
      p = run(() => client.getBlock({ blockNumber: b })).then((x) => Number(x.timestamp));
      p.catch(() => blockTime.delete(b));
      blockTime.set(b, p);
      if (blockTime.size > 5000) blockTime.delete(blockTime.keys().next().value!);
    }
    return p;
  };
  const range = async (address: Address, from: bigint, to: bigint, attempt = 0): Promise<RawLog[]> => {
    try {
      const logs = await run(() => client.getLogs({ address, fromBlock: from, toBlock: to }));
      return Promise.all(
        logs.map(async (l) => ({
          address: getAddress(l.address),
          topics: l.topics as Hex[],
          data: l.data,
          blockNumber: l.blockNumber!,
          logIndex: l.logIndex!,
          txHash: l.transactionHash!,
          time: await timeOf(l.blockNumber!),
        })),
      );
    } catch (e) {
      const text = `${(e as { details?: string }).details ?? ""} ${e instanceof Error ? e.message : String(e)}`;
      const m = /limited to (?:a )?(\d+)/i.exec(text) ?? /maximum block range:? ?(\d+)/i.exec(text) ?? /(?:block range|range).{0,40}?(\d{2,})/i.exec(text);
      const limit = m ? BigInt(m[1]) : 0n;
      if (limit && limit < to - from + 1n) {
        span = limit;
        const parts: [bigint, bigint][] = [];
        for (let a = from; a <= to; a += span) parts.push([a, a + span - 1n > to ? to : a + span - 1n]);
        return (await Promise.all(parts.map(([x, y]) => range(address, x, y)))).flat();
      }
      if (attempt >= 4) throw e;
      await sleep(500 * 2 ** attempt);
      return range(address, from, to, attempt + 1);
    }
  };
  return {
    name,
    head: () => run(() => client.getBlockNumber()),
    logs: async (address, from, to) => {
      const parts: [bigint, bigint][] = [];
      for (let a = from; a <= to; a += span) parts.push([a, a + span - 1n > to ? to : a + span - 1n]);
      return (await Promise.all(parts.map(([x, y]) => range(address, x, y)))).flat();
    },
  };
}

// ------------------------------------------------------------------ 本机缓存 + 增量同步
export interface SyncResult {
  /** 所有地址的日志，按区块、序号排好。All logs, ordered. */
  logs: Map<Address, RawLog[]>;
  /** 数据覆盖到的区块。Block the data covers up to. */
  toBlock: bigint;
  /** 每段用了哪个数据源。Sources used. */
  sources: string[];
  /** 有没有哪段没取到（用了旧缓存或干脆缺失）。Whether any range could not be fetched. */
  complete: boolean;
}

interface CacheFile {
  v: 1;
  key: string;
  syncedTo: string;
  /** syncedTo 那个区块的哈希，用来发现链重组。Hash of block syncedTo, to detect reorgs. */
  hash?: Hex;
  logs: Record<string, [string, Hex[], Hex, string, number, Hex, number][]>;
}

/** 已确认的区块才写进本机缓存（Base 上 30 个块约 6 秒），之后的尾部每次现查。
 *  Only blocks 30 behind the head are persisted; the tail is fetched fresh each time. */
const CONFIRMATIONS = 30n;
/** 缺口超过这么多区块（约一天）才用历史数据源。Gap (about a day) above which the history source is used. */
const HISTORY_MIN_GAP = 400_000n;
/** 历史数据源可能落后几分钟，最后这段交给节点。The history source may lag; the node covers the last blocks. */
const HISTORY_LAG = 3_000n;

export class LogStore {
  private synced: bigint;
  private logs = new Map<Address, RawLog[]>();
  private running: Promise<SyncResult> | null = null;
  private readonly file?: string;
  private readonly key: string;
  private readonly minGap: bigint;
  private readonly blockHash?: (n: bigint) => Promise<Hex>;
  private checkpoint?: Hex;

  constructor(
    private readonly addresses: Address[],
    private readonly fromBlock: bigint,
    private readonly history: LogSource[],
    private readonly tail: LogSource[],
    opts: { cacheDir?: string; key: string; historyMinGap?: bigint; blockHash?: (n: bigint) => Promise<Hex> },
  ) {
    this.key = opts.key;
    this.minGap = opts.historyMinGap ?? HISTORY_MIN_GAP;
    this.blockHash = opts.blockHash;
    this.synced = fromBlock - 1n;
    for (const a of addresses) this.logs.set(a, []);
    if (opts.cacheDir) {
      this.file = join(opts.cacheDir, `${opts.key.replace(/[^a-zA-Z0-9_-]/g, "_")}.json`);
      const c = this.readCache();
      if (c) {
        this.synced = c.synced;
        this.checkpoint = c.hash;
        this.logs = c.logs;
      }
    }
  }

  /** 读缓存并逐条校验；任何一处不对就整个不用（从头同步）。
   *  Reads and validates the whole cache; anything wrong discards all of it. */
  private readCache(): { synced: bigint; hash?: Hex; logs: Map<Address, RawLog[]> } | null {
    try {
      const c = JSON.parse(readFileSync(this.file!, "utf8")) as CacheFile;
      if (c.v !== 1 || c.key !== this.key || !/^\d+$/.test(c.syncedTo)) return null;
      const synced = BigInt(c.syncedTo);
      if (synced < this.fromBlock || (c.hash !== undefined && !HEX32.test(c.hash))) return null;
      const logs = new Map<Address, RawLog[]>();
      for (const a of this.addresses) {
        const rows = c.logs[a];
        if (!Array.isArray(rows)) return null; // 每个地址都必须在。Every address must be present.
        const ls = rows.map(([ad, topics, data, bn, li, tx, time]) => {
          const l = { address: getAddress(ad), topics, data, blockNumber: BigInt(bn), logIndex: li, txHash: tx, time };
          if (l.address.toLowerCase() !== a.toLowerCase() || !Array.isArray(topics) || topics.some((t) => !HEX32.test(t)) || !/^0x[0-9a-fA-F]*$/.test(data) || !HEX32.test(tx)) throw new Error("bad row");
          if (l.blockNumber < this.fromBlock || l.blockNumber > synced || !Number.isInteger(li) || li < 0 || !Number.isInteger(time)) throw new Error("bad row");
          return l;
        });
        logs.set(a, dedupe(ls));
      }
      return { synced, hash: c.hash, logs };
    } catch {
      return null; // 没有缓存或缓存坏了。No or broken cache.
    }
  }

  private save() {
    if (!this.file) return;
    // 别的进程已经存了更新的缓存，就不覆盖。Don't overwrite a newer cache written by another process.
    const other = this.readCache();
    if (other && other.synced > this.synced) return;
    const c: CacheFile = { v: 1, key: this.key, syncedTo: this.synced.toString(), hash: this.checkpoint, logs: {} };
    for (const [a, ls] of this.logs) c.logs[a] = ls.map((l) => [l.address, l.topics, l.data, l.blockNumber.toString(), l.logIndex, l.txHash, l.time]);
    try {
      mkdirSync(join(this.file, ".."), { recursive: true });
      const tmp = `${this.file}.${process.pid}.tmp`;
      writeFileSync(tmp, JSON.stringify(c));
      renameSync(tmp, this.file); // 原子替换，写一半断电也不会坏。Atomic replace.
    } catch {
      // 写不了缓存不影响功能。Cache write failures are not fatal.
    }
  }

  /** 按顺序尝试数据源，返回第一个成功的。Try sources in order. */
  private async fetch(sources: LogSource[], address: Address, from: bigint, to: bigint): Promise<{ logs: RawLog[]; source: string } | null> {
    for (const s of sources) {
      try {
        return { logs: await s.logs(address, from, to), source: s.name };
      } catch {
        // 换下一个数据源。Try the next one.
      }
    }
    return null;
  }

  /** 丢掉本机缓存，下次从头同步（核对发现数据对不上时用）。Drop the cache; the next sync starts over. */
  async reset(): Promise<void> {
    await this.running?.catch(() => {});
    this.synced = this.fromBlock - 1n;
    this.checkpoint = undefined;
    for (const a of this.addresses) this.logs.set(a, []);
    if (this.file) {
      try {
        rmSync(this.file, { force: true });
      } catch {
        // 删不掉就算了，下次存会覆盖。
      }
    }
  }

  sync(): Promise<SyncResult> {
    return (this.running ??= this.doSync().finally(() => {
      this.running = null;
    }));
  }

  private async doSync(): Promise<SyncResult> {
    const sources = new Set<string>();
    let complete = true;
    let head: bigint | null = null;
    for (const s of this.tail) {
      try {
        head = await s.head();
        break;
      } catch {
        // 下一个。Next.
      }
    }
    if (head === null) return { logs: this.logs, toBlock: this.synced, sources: ["cache"], complete: false };
    const safe = head - CONFIRMATIONS;

    // 0) 缓存里最后一个区块的哈希变了（链重组）或节点落后于缓存：退回 2000 个块重查。
    //    Reorg or a node behind our cache: roll back 2000 blocks and refetch.
    if (this.synced >= this.fromBlock) {
      let rollback = head < this.synced;
      if (!rollback && this.blockHash && this.checkpoint) {
        try {
          rollback = (await this.blockHash(this.synced)) !== this.checkpoint;
        } catch {
          return { logs: this.logs, toBlock: this.synced, sources: ["cache"], complete: false };
        }
      }
      if (rollback) {
        const back = this.synced - 2000n < this.fromBlock - 1n ? this.fromBlock - 1n : this.synced - 2000n;
        for (const [a, ls] of this.logs) this.logs.set(a, ls.filter((l) => l.blockNumber <= back));
        this.synced = back;
        this.checkpoint = undefined;
        if (head < back) return { logs: this.logs, toBlock: this.synced, sources: ["cache"], complete: false };
      }
    }

    // 1) 已确认的部分：缺得多（超过约一天）才找历史数据源（Blockscout，免费接口会限流），
    //    它只查到“最新减 HISTORY_LAG”，剩下的用节点补；然后写进缓存。
    //    Use the history source only for big gaps; it covers up to head - HISTORY_LAG, the node does the rest.
    if (safe > this.synced) {
      let indexed = this.synced;
      if (this.history.length && safe - this.synced > this.minGap) indexed = safe - HISTORY_LAG;
      const plan: [LogSource[], bigint, bigint][] = [];
      if (this.history.length && indexed > this.synced) plan.push([[...this.history, ...this.tail], this.synced + 1n, indexed]);
      const nodeFrom = (indexed > this.synced ? indexed : this.synced) + 1n;
      if (nodeFrom <= safe) plan.push([this.tail, nodeFrom, safe]);
      const fresh = new Map<Address, RawLog[]>();
      let ok = true;
      for (const [srcs, a, b] of plan) {
        const got = await Promise.all(this.addresses.map((addr) => this.fetch(srcs, addr, a, b)));
        if (got.some((g) => !g)) {
          ok = false;
          break;
        }
        got.forEach((g, i) => {
          sources.add(g!.source);
          fresh.set(this.addresses[i], [...(fresh.get(this.addresses[i]) ?? []), ...g!.logs]);
        });
      }
      if (ok) {
        for (const a of this.addresses) this.logs.set(a, dedupe([...(this.logs.get(a) ?? []), ...(fresh.get(a) ?? [])]));
        this.synced = safe;
        this.checkpoint = undefined;
        if (this.blockHash) {
          try {
            this.checkpoint = await this.blockHash(safe);
          } catch {
            // 拿不到哈希就不存检查点，下次照常同步。No checkpoint this time.
          }
        }
        this.save();
      } else {
        complete = false;
      }
    }

    // 2) 尾部（还没确认的最新几十个块）：每次现查，不写缓存。
    const out = new Map<Address, RawLog[]>();
    let toBlock = this.synced;
    if (complete && head > this.synced) {
      const got = await Promise.all(this.addresses.map((addr) => this.fetch(this.tail, addr, this.synced + 1n, head!)));
      if (got.every((g) => g)) {
        got.forEach((g, i) => {
          sources.add(g!.source);
          out.set(this.addresses[i], dedupe([...(this.logs.get(this.addresses[i]) ?? []), ...g!.logs]));
        });
        toBlock = head;
      } else {
        complete = false;
      }
    }
    for (const a of this.addresses) if (!out.has(a)) out.set(a, this.logs.get(a) ?? []);
    if (!sources.size) sources.add("cache");
    return { logs: out, toBlock, sources: [...sources], complete };
  }
}

function dedupe(ls: RawLog[]): RawLog[] {
  const seen = new Set<string>();
  const out: RawLog[] = [];
  for (const l of ls) {
    const k = `${l.txHash}:${l.logIndex}`;
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(l);
  }
  return out.sort((a, b) => (a.blockNumber === b.blockNumber ? a.logIndex - b.logIndex : a.blockNumber < b.blockNumber ? -1 : 1));
}

/** 缓存目录：SYNTHFIDE_CACHE_DIR，"off" 表示不缓存；默认 ~/.synthfide/cache。Cache dir; "off" disables it. */
export function cacheDirFrom(env: NodeJS.ProcessEnv): string | undefined {
  const v = env.SYNTHFIDE_CACHE_DIR?.trim();
  if (v && /^(off|none|0|false)$/i.test(v)) return undefined;
  return v || join(homedir(), ".synthfide", "cache");
}

// ------------------------------------------------------------------ 派单记录（预留）/ dispatch assignments (reserved)
/** 派单记录（EIP-712 Assignment，domain 同 Referral）。付款时 jobRef = 这条记录的 hashTypedData。
 *  派单本身在链下，链上看不到；以后存到合约事件或我们的服务器后，由这里读出来。
 *  An off-chain dispatch assignment; payments use its EIP-712 hash as jobRef. */
export interface AssignmentRecord {
  buyer: Address;
  seller: Address;
  orderRef: Hex;
  maxUsd: bigint;
  payAfterDelivery: boolean;
  slot: string;
  beaconRound: bigint;
  seed: Hex;
  candidatesHash: Hex;
  algorithm: string;
  issuedAt: bigint;
  expiresAt: bigint;
}
/** 目前没有任何地方保存派单记录，所以总是空的。No store yet: always empty. */
export async function assignments(): Promise<AssignmentRecord[]> {
  return [];
}
