// One plain sentence for a person, and for an agent to pass on as it is: can I install this, and what is missing.
// Built only from the check's own facts (status, score, missing checks, Registry status, public vulnerability records).
// 一句大白话结论：能不能装、缺什么。人一眼看懂，智能体也能原样转述。只用这次查询本身的事实。
import type { Check, Lang } from "./data.js";

export type Level = "go" | "ok" | "look" | "stop" | "wait" | "pick" | "none";
export interface Verdict { level: Level; text: string }

/** What a missing check means, in everyday words, most important first (only the first two are named). */
export const PLAIN: [string, string, string][] = [
  ["security", "a security contact", "安全问题联系方式"],
  ["license", "a license", "许可证"],
  ["recent", "updates in the last 6 months", "最近半年的更新"],
  ["ownership", "proof the code belongs to its publisher", "代码归属证明"],
  ["namespace", "a verified publisher", "核实过的发布者身份"],
  ["source_link", "a link to its code or homepage", "源码或主页链接"],
  ["docs", "usage instructions", "使用说明"],
  ["setup", "install steps", "安装步骤"],
  ["distribution", "a published package", "正式发布的安装包"],
  ["version_match", "a published copy of the version it lists", "它所写版本的安装包"],
  ["versions", "a version history", "版本记录"],
];

const list = (xs: string[], zh: boolean, more: boolean) => zh
  ? xs.join("和") + (more ? "等" : "")
  : (xs.length === 2 ? `${xs[0]} and ${xs[1]}` : xs[0]) + (more ? ", among others" : "");

/** The public vulnerability records of the versions it installs (the highest count of any way to install it). */
function vulns(bi: Record<string, unknown>[] | undefined): number {
  let n = 0;
  for (const f of bi ?? []) {
    const c = (f?.vulnerabilities as { count?: unknown } | undefined)?.count;
    if (typeof c === "number" && Number.isFinite(c) && c > n) n = Math.floor(c);
  }
  return n;
}

export function verdict(k: Check, l: Lang): Verdict {
  const zh = l === "zh", r = k.report, reg = k.facts?.registry_status;
  const v = (level: Level, en: string, z: string): Verdict => ({ level, text: zh ? z : en });
  if (k.status === "ambiguous") return v("pick", "Several servers match. Pick one to get the answer.", "有几个都对得上，选一个就出结论。");
  if (k.status === "not_found") {
    if (k.tooLong) return v("none", "That is too long. Paste just a name, a link or an install command.", "内容太长了，只贴名字、链接或安装命令就行。");
    if (k.limited) return v("none", "Can't look this up fully right now. Please try again in a minute.", "现在查不全，请过一分钟再试。");
    return v("none", "Not in the official MCP list. Take a closer look before installing it.", "官方 MCP 名录里没有它，装之前自己多看一眼。");
  }
  if (reg === "deprecated" || reg === "deleted")
    return v("stop", "Better not to install it: its publisher has withdrawn it from the official MCP list.", "不建议装：发布者已经在官方 MCP 名录里把它停用了。");
  if (k.status === "unscored") return v("wait", "It is in the official MCP list but not checked yet, so there is no answer yet.", "它在官方 MCP 名录里，但还没查完，暂时给不出结论。");
  if (k.status === "insufficient_evidence" || !r || r.score == null)
    return v("wait", "Its public information is still being checked, so there is no answer yet.", "它的公开信息还在核对，暂时给不出结论。");
  const st = r.status ?? {};
  const n = vulns(r.before_install);
  if (n) return v("look", `Take a closer look before installing: the version it installs has ${n} public vulnerability record${n === 1 ? "" : "s"}.`,
    `装之前多看一眼：它要装的版本有 ${n} 条公开的漏洞记录。`);
  if (st.active === "miss") return v("look", "Take a closer look before installing: the project is archived and no longer updated.", "装之前多看一眼：这个项目已经归档，不再更新。");
  const missing = PLAIN.filter(([id]) => st[id] === "miss");
  const named = missing.slice(0, 2).map((m) => (zh ? m[2] : m[1])), more = missing.length > 2, gaps = list(named, zh, more);
  if (r.score >= 90) return missing.length
    ? v("go", `Good to install; it only lacks ${gaps}.`, `可以放心装，只是缺${gaps}。`)
    : v("go", "Good to install: its public record is complete.", "可以放心装，公开信息都齐了。");
  if (r.score >= 60) return missing.length
    ? v("ok", `OK to install, but it lacks ${gaps}.`, `可以装，不过缺${gaps}。`)
    : v("ok", "OK to install.", "可以装。");
  return v("look", missing.length ? `Take a closer look before installing: little about it is public; it lacks ${gaps}.` : "Take a closer look before installing: little about it is public.",
    missing.length ? `装之前多看一眼：公开信息偏少，缺${gaps}。` : "装之前多看一眼：公开信息偏少。");
}
