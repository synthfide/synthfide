// One plain sentence for a person, and for an agent to pass on as it is: can I install this, and what is missing.
// Built only from the check's own facts (status, score, missing checks, Registry status, public vulnerability records).
// 一句大白话结论：能不能装、缺什么。人一眼看懂，智能体也能原样转述。只用这次查询本身的事实。
import type { Check, Lang, Report } from "./data.js";
import { trialClause, trialFor } from "./trial.js";

export type Level = "go" | "ok" | "look" | "stop" | "wait" | "pick" | "none";
export interface Verdict {
  level: Level;
  text: string;
}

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
  ["versions", "a version history", "版本记录"],
];

const list = (xs: string[], zh: boolean, more: boolean) =>
  zh
    ? xs.join("和") + (more ? "等" : "")
    : (xs.length === 2 ? `${xs[0]} and ${xs[1]}` : xs[0]) + (more ? ", among others" : "");

/** The public vulnerability records of the versions listed in the official MCP list: [highest count, ways to install]. */
function vulns(bi: Record<string, unknown>[] | undefined): [number, number] {
  let n = 0;
  for (const f of bi ?? []) {
    const c = (f?.vulnerabilities as { count?: unknown } | undefined)?.count;
    if (typeof c === "number" && Number.isFinite(c) && c >= 0) {
      if (c > n) n = Math.floor(c);
    }
  }
  return [n, (bi ?? []).length];
}

/** Every check that applies has passed and nothing is still being checked: only then is the record called complete. */
export function complete(r: Report | undefined): boolean {
  const st = r?.status ?? {};
  return (
    !!r &&
    Object.keys(st).length > 0 &&
    Object.values(st).every((x) => x === "pass" || x === "na") &&
    !(Number(r.pending) > 0)
  );
}

const SOURCES = new Set(["npm", "pypi", "oci", "package", "registry", "remotes", "repository", "owner"]);

function latestChange(r?: Report): string {
  let latest = "";
  for (const { field, from, to, date } of r?.changes ?? []) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date <= latest) continue;
    if (field !== "parameters") {
      if (!SOURCES.has(field) || !from || !to) continue;
      if (
        Array.isArray(from) &&
        Array.isArray(to) &&
        (!from.some((x) => !to.includes(x)) || !to.some((x) => !from.includes(x)))
      )
        continue;
    }
    latest = date;
  }
  return latest;
}

export function verdict(
  k: Check,
  l: Lang,
  exercises = trialFor(k.facts?.name ?? k.report?.name, k.report?.trial, k.report?.trial_status),
): Verdict {
  const answer = withChanges(k, l);
  const clause = trialClause(exercises, l === "zh", k.report?.score);
  if (!clause) return answer;
  return { ...answer, text: answer.text.replace(/[.。]/, (end) => clause + end) };
}

function withChanges(k: Check, l: Lang): Verdict {
  const base = installVerdict(k, l);
  if (base.level === "pick" || base.level === "none") return base;
  const date = latestChange(k.report);
  if (!date) return base;
  const note =
    l === "zh"
      ? `最近有变化，建议重新确认（发现于 ${date}）。`
      : `Recent changes detected on ${date}. Please check again before installing.`;
  if (base.level === "go" || base.level === "ok") {
    return { level: "look", text: complete(k.report) ? note : note + " " + base.text };
  }
  return { level: base.level, text: base.text + " " + note };
}

function installVerdict(k: Check, l: Lang): Verdict {
  const zh = l === "zh",
    r = k.report,
    reg = k.facts?.registry_status || (r as { registry_status?: unknown } | undefined)?.registry_status;
  const v = (level: Level, en: string, z: string): Verdict => ({ level, text: zh ? z : en });
  if (k.status === "ambiguous") {
    if (k.targetLimit)
      return v(
        "pick",
        `Please check up to ${k.targetLimit} packages at a time.`,
        `请一次最多查 ${k.targetLimit} 个包。`,
      );
    const one = k.candidates.length === 1;
    if (k.partial)
      return one
        ? v(
            "pick",
            "No exact match. It may be the one below: tap it to get the answer.",
            "没有完全对上的，可能是下面这个，点一下就出结论。",
          )
        : v(
            "pick",
            "No exact match. It may be one of these: pick one to get the answer.",
            "没有完全对上的，可能是下面几个之一，选一个就出结论。",
          );
    return v("pick", "Several servers match. Pick one to get the answer.", "有几个都对得上，选一个就出结论。");
  }
  if (k.status === "not_found") {
    if (k.npmAlias) return v("none", "Paste just the package name or a public link.", "请只粘贴包名或公开链接。");
    if (k.tooLong)
      return v(
        "none",
        "That is too long. Paste just a name, a link or an install command.",
        "内容太长了，只贴名字、链接或安装命令就行。",
      );
    if (k.limited)
      return v(
        "none",
        "Can't look this up fully right now. Please try again in a minute.",
        "现在查不全，请过一分钟再试。",
      );
    return v(
      "none",
      "Nothing found this time. Try its full name or link, and take a closer look before installing.",
      "这次没查到它，可以换成完整名字或链接再试；装之前自己多看一眼。",
    );
  }
  // facts that are known for sure come first, with or without a score
  if (reg === "deleted")
    return v(
      "stop",
      "Better not to install it: it has been taken off the official MCP list.",
      "不建议装：它已经从官方 MCP 名录撤下。",
    );
  if (reg === "deprecated")
    return v(
      "stop",
      "Better not to install it: the official MCP list marks it as no longer recommended.",
      "不建议装：官方 MCP 名录已把它标为不再推荐。",
    );
  const st = r?.status ?? {};
  const [n, ways] = vulns(r?.before_install);
  if (n)
    return ways > 1
      ? v(
          "look",
          `Take a closer look before installing: one way to install it has ${n} public vulnerability record${n === 1 ? "" : "s"} for the version it lists.`,
          `装之前多看一眼：它的一种安装方式所写的版本有 ${n} 条公开的漏洞记录。`,
        )
      : v(
          "look",
          `Take a closer look before installing: the version it lists has ${n} public vulnerability record${n === 1 ? "" : "s"}.`,
          `装之前多看一眼：它所写的版本有 ${n} 条公开的漏洞记录。`,
        );
  if (st.active === "miss")
    return v(
      "look",
      "Take a closer look before installing: it is marked as no longer maintained.",
      "装之前多看一眼：它已被标为不再维护。",
    );
  if (st.distribution === "miss")
    return v(
      "look",
      "Take a closer look before installing: a published package or a secure web address for it could not be confirmed.",
      "装之前多看一眼：没能核实它有正式发布的安装包或安全的网址。",
    );
  if (st.version_match === "miss")
    return v(
      "look",
      "Take a closer look before installing: it could not be confirmed that the version it lists is published.",
      "装之前多看一眼：没能核实它所写的版本已经正式发布。",
    );
  if (k.status === "unscored")
    return v(
      "wait",
      "It is in the official MCP list but not checked yet, so there is no answer yet.",
      "它在官方 MCP 名录里，但还没查完，暂时给不出结论。",
    );
  if (k.status === "insufficient_evidence" || !r || r.score == null)
    return v(
      "wait",
      "Its public information is still being checked, so there is no answer yet.",
      "它的公开信息还在核对，暂时给不出结论。",
    );
  const missing = PLAIN.filter(([id]) => st[id] === "miss" || String(st[id]).startsWith("partial:")); // partial: some points lost (recent: no update in the last 6 months)
  const done = complete(r),
    pend = Object.values(st).some((x) => x === "unknown" || x === "pending") || Number(r.pending) > 0;
  const named = missing.slice(0, 2).map((m) => (zh ? m[2] : m[1])),
    more = missing.length > 2,
    gaps = list(named, zh, more);
  const [pe, pz] = pend ? ["; a few items are still being checked", "，还有几项在核对"] : ["", ""]; // never "only" while something is unchecked
  if (r.score >= 60) {
    const level = r.score >= 90 ? "go" : "ok";
    if (missing.length) return v(level, `Public information is missing ${gaps}${pe}.`, `公开信息缺少${gaps}${pz}。`);
    if (level === "go" && done) return v(level, "Its public information is complete.", "公开信息完整。");
    return pend
      ? v(level, "Some checks are still in progress.", "还有几项在核对。")
      : v(level, "Public information is available. See the checks for details.", "已查到公开信息，详情见各项检查。");
  }
  return v(
    "look",
    missing.length
      ? `Take a closer look before installing: little about it is public; it lacks ${gaps}${pe}.`
      : `Take a closer look before installing: little about it is public${pe}.`,
    missing.length ? `装之前多看一眼：公开信息偏少，缺${gaps}${pz}。` : `装之前多看一眼：公开信息偏少${pz}。`,
  );
}
