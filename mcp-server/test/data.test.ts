import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { LogStore, type LogSource, type RawLog } from "../src/data.js";

const A = "0x00000000000000000000000000000000000000aa" as const;
const log = (b: number, i = 0): RawLog => ({ address: A, topics: [], data: "0x", blockNumber: BigInt(b), logIndex: i, txHash: `0x${b.toString(16).padStart(64, "0")}`, time: b });
/** 假数据源：区块 1..head 里每 1000 个块一条日志。Fake source with one log per 1000 blocks. */
function fake(name: string, head: bigint, opts: { fail?: boolean } = {}) {
  const calls: [bigint, bigint][] = [];
  const s: LogSource = {
    name,
    head: async () => head,
    logs: async (_a, from, to) => {
      calls.push([from, to]);
      if (opts.fail) throw new Error("down");
      const out: RawLog[] = [];
      for (let b = ((from + 999n) / 1000n) * 1000n; b <= to; b += 1000n) out.push(log(Number(b)));
      return out;
    },
  };
  return { s, calls };
}
const dirs: string[] = [];
afterEach(() => dirs.splice(0).forEach((d) => rmSync(d, { recursive: true, force: true })));

describe("LogStore", () => {
  it("uses the history source for a big gap and the node for the rest, with no gaps or duplicates", async () => {
    const h = fake("history", 1_000_000n), n = fake("node", 1_000_000n);
    const st = new LogStore([A], 1n, [h.s], [n.s], { key: "k", historyMinGap: 10_000n });
    const r = await st.sync();
    expect(r.complete).toBe(true);
    expect(r.toBlock).toBe(1_000_000n);
    expect(r.logs.get(A)!.map((l) => Number(l.blockNumber))).toEqual(Array.from({ length: 1000 }, (_, i) => (i + 1) * 1000));
    expect(h.calls.length).toBe(1);
    expect(r.sources).toContain("history");
  });

  it("falls back to the node when the history source fails", async () => {
    const h = fake("history", 1_000_000n, { fail: true }), n = fake("node", 1_000_000n);
    const r = await new LogStore([A], 1n, [h.s], [n.s], { key: "k", historyMinGap: 10_000n }).sync();
    expect(r.complete).toBe(true);
    expect(r.logs.get(A)!.length).toBe(1000);
    expect(r.sources).not.toContain("history");
  });

  it("works with no history source at all", async () => {
    const n = fake("node", 50_000n);
    const r = await new LogStore([A], 1n, [], [n.s], { key: "k" }).sync();
    expect(r.complete).toBe(true);
    expect(r.logs.get(A)!.length).toBe(50);
  });

  it("reports incomplete data (never silently empty) when every source fails", async () => {
    const n = fake("node", 50_000n, { fail: true });
    const r = await new LogStore([A], 1n, [], [n.s], { key: "k" }).sync();
    expect(r.complete).toBe(false);
  });

  it("persists confirmed blocks and only fetches new ones after a restart", async () => {
    const dir = mkdtempSync(join(tmpdir(), "sf-")); dirs.push(dir);
    await new LogStore([A], 1n, [], [fake("node", 50_000n).s], { key: "k", cacheDir: dir }).sync();
    const n2 = fake("node", 60_000n);
    const r = await new LogStore([A], 1n, [], [n2.s], { key: "k", cacheDir: dir }).sync();
    expect(r.logs.get(A)!.length).toBe(60);
    expect(n2.calls.every(([from]) => from > 49_000n)).toBe(true);
    // 换了部署（key 不同）就不用旧缓存。A different key ignores the old cache.
    const n3 = fake("node", 60_000n);
    await new LogStore([A], 1n, [], [n3.s], { key: "other", cacheDir: dir }).sync();
    expect(n3.calls[0][0]).toBe(1n);
  });

  it("throws away a cache with a missing address or a bad row instead of trusting it", async () => {
    const dir = mkdtempSync(join(tmpdir(), "sf-")); dirs.push(dir);
    await new LogStore([A], 1n, [], [fake("node", 50_000n).s], { key: "k", cacheDir: dir }).sync();
    const file = join(dir, readdirSync(dir)[0]);
    const c = JSON.parse(readFileSync(file, "utf8"));
    c.logs[A][0][5] = "0xnothex";
    writeFileSync(file, JSON.stringify(c));
    const n = fake("node", 50_000n);
    const r = await new LogStore([A], 1n, [], [n.s], { key: "k", cacheDir: dir }).sync();
    expect(n.calls[0][0]).toBe(1n);
    expect(r.logs.get(A)!.length).toBe(50);
  });

  it("rolls back and refetches when the checkpoint block hash changes (reorg)", async () => {
    const dir = mkdtempSync(join(tmpdir(), "sf-")); dirs.push(dir);
    let h: `0x${string}` = `0x${"1".repeat(64)}`;
    const blockHash = async () => h;
    await new LogStore([A], 1n, [], [fake("node", 50_000n).s], { key: "k", cacheDir: dir, blockHash }).sync();
    h = `0x${"2".repeat(64)}`;
    const n = fake("node", 50_000n);
    const r = await new LogStore([A], 1n, [], [n.s], { key: "k", cacheDir: dir, blockHash }).sync();
    expect(n.calls[0][0]).toBeLessThan(49_970n);
    expect(r.logs.get(A)!.length).toBe(50);
    expect(r.complete).toBe(true);
  });
});
