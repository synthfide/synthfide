// 手写的精简 ABI 必须和 Foundry 编译产物一致：函数/事件的参数和返回值逐项相同，合约的每个自定义错误都能翻译。
// The hand-written ABI must match the Foundry build exactly (inputs and outputs), and cover every custom error.
import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { Abi, AbiParameter } from "viem";
import { registryAbi, tokenAbi } from "../src/abi.js";

const OUT = new URL("../../out/", import.meta.url);
const load = (f: string, n: string): Abi => JSON.parse(readFileSync(new URL(`${f}/${n}.json`, OUT), "utf8")).abi;
const t = (p: readonly AbiParameter[]): string =>
  p.map((x) => ("components" in x && x.components ? `(${t(x.components)})${x.type.slice(5)}` : x.type) + ((x as any).indexed ? " indexed" : "")).join(",");
const sig = (x: any) => `${x.type} ${x.name}(${t(x.inputs ?? [])})${x.outputs ? `->(${t(x.outputs)})` : ""}`;

describe.skipIf(!existsSync(new URL("TrustRegistry.sol/TrustRegistry.json", OUT)))("ABI matches compiled contracts", () => {
  it("TrustRegistry: every entry matches, every error is covered", () => {
    const real = load("TrustRegistry.sol", "TrustRegistry");
    const all = new Set(real.map(sig));
    for (const x of registryAbi as Abi) expect(all.has(sig(x)), sig(x)).toBe(true);
    const mine = new Set((registryAbi as Abi).filter((x) => x.type === "error").map((x) => (x as any).name));
    for (const e of real.filter((x) => x.type === "error")) expect(mine.has((e as any).name), (e as any).name).toBe(true);
  });
  it("test tokens", () => {
    for (const n of ["TestUSDC3009", "TestUSDT"]) {
      // approve 只比参数：tUSDC 返回 bool，tUSDT 像真 USDT 一样不返回，服务器两种都要能用。
      const noOut = (x: any) => sig({ ...x, outputs: x.name === "approve" ? undefined : x.outputs });
      const all = new Set(load("TestStablecoins.sol", n).map(noOut));
      for (const x of tokenAbi as Abi) expect(all.has(noOut(x)), `${n}: ${noOut(x)}`).toBe(true);
    }
  });
});
