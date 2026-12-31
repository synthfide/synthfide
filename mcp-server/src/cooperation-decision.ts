import { REASON_TEXT, type Status } from "./agents.js";
import type { Lang } from "./data.js";

const reasons: Record<string, [string, string]> = {
  STOPPED: ["This number has been disabled.", "这个编号已停用。"],
  NO_IDENTITY: ["This number has no verified public statement yet.", "暂时查不到这个编号的公开声明。"],
  NO_WEBSITE: ["No website was given to check against this number.", "没有提供网站，无法核对编号归属。"],
  UNLINKED: ["The website and agent have yet to confirm the same number.", "还无法确认网站和智能体都认可这个编号。"],
  CONFLICT: ["Some details do not agree.", "有些信息对不上。"],
  INVALID_WEBSITE_NUMBER: [
    "We could not read the number on the website. Stop and check it with the owner.",
    "无法识别网站上的编号。请停下来，向主人核对编号。",
  ],
  CITATION_MISMATCH: [
    "The card links to a different profile. Stop and check the link with the owner.",
    "名片链接指向了另一份档案。请停下来，向主人核对链接。",
  ],
  REACHABILITY_UNKNOWN: ["We could not confirm whether the card was available.", "还无法确认名片是否可以打开。"],
  CARD_UNREACHABLE: ["The card could not be opened at the last check.", "上次检查时无法打开名片。"],
  DOMAIN_NOT_VERIFIED: ["The website has not confirmed this card.", "网站尚未确认这张名片。"],
  CARD_SCHEMA_INVALID: ["The card could not be read in the expected format.", "名片格式有误。"],
  NOT_ALL_HTTPS: ["Some listed addresses lack an encrypted connection.", "部分服务地址未使用加密连接。"],
  CHECKS_INCOMPLETE: ["The card and connection checks are incomplete.", "名片和连接还没核对完。"],
  OTHER_NUMBER: [
    "The website record shows a different number. Stop and check with the owner.",
    "网站记录中的编号与填写的不同。请停下来，向主人核对。",
  ],
  NUMBER_DISAGREEMENT: [
    "The website records show different numbers. Stop and check with the owner.",
    "网站记录中的编号不同。请停下来，向主人核对。",
  ],
  FAILED: ["Confirmation failed. Stop this operation.", "本次确认失败，请停止操作。"],
  KEY_ONLY: ["The key signed, but the reply could have been forwarded.", "这把钥匙参与了签名，回复可能来自转发。"],
  UNCONFIRMED: ["Who is responding now is still unconfirmed.", "尚未确认当前回复的是它。"],
  PAYEE_UNCONFIRMED: ["The payment address is unconfirmed. Stop before paying.", "收款地址尚未核实，付款前先停下来。"],
  PAYEE_NETWORK_NOT_GIVEN: ["The payment network is missing.", "还缺少付款网络。"],
  UNAVAILABLE: ["Records could not be checked right now.", "暂时无法查询合作记录。"],
};
type Confirmation = "failed" | "key_only" | "confirmed" | undefined;
export type Evidence = { base: Status; linked: boolean; conflict: boolean; stopped: boolean; payeeMissing: boolean };
// This rule has no history input. Only the local channel verifier can supply "confirmed".
export function decide(e: Evidence, confirmation: Confirmation): Status {
  if (e.stopped || e.conflict || confirmation === "failed" || e.base === "mismatch") return "mismatch";
  if (!e.linked) return "review";
  if (e.base === "unknown") return "unknown";
  if (confirmation !== "confirmed" || e.payeeMissing) return "review";
  return e.base;
}

export function conclusion(e: Evidence, proof: Confirmation, facts: string[], lang: Lang) {
  const zh = lang === "zh";
  if (facts.includes("FAILED")) proof = "failed";
  const codes = facts.filter((k) => !["FAILED", "KEY_ONLY", "UNCONFIRMED"].includes(k));
  if (proof === "failed" || (!e.stopped && proof !== "confirmed"))
    codes.push(proof === "failed" ? "FAILED" : proof === "key_only" ? "KEY_ONLY" : "UNCONFIRMED");
  const verdict = decide(e, proof);
  const status = codes.includes("UNAVAILABLE") && verdict !== "mismatch" ? "unknown" : verdict;
  const next = e.stopped
    ? ["This number is disabled. Stop here.", "编号已停用，停止合作。"]
    : status === "mismatch"
      ? ["The details disagree. Stop here.", "信息对不上，先停下来。"]
      : e.payeeMissing
        ? ["Payment address unverified. Do not pay. Ask your owner.", "收款地址无法核实，先停下来问主人，暂不付款。"]
        : status === "no_known_issue"
          ? ["This result covers only this connection and this action.", "结果只适用于这条连接和这次操作。"]
          : [
              "Stop and ask your owner first. This result covers only this action.",
              "先停下来问主人。结果只适用于这次操作。",
            ];
  const specific = codes.some((k) =>
    ["CITATION_MISMATCH", "INVALID_WEBSITE_NUMBER", "OTHER_NUMBER", "NUMBER_DISAGREEMENT"].includes(k),
  );
  const explanation = codes
    .filter((k) => k !== "CONFLICT" || !specific)
    .map((k) => (reasons[k] ?? REASON_TEXT[k] ?? [k, k])[zh ? 1 : 0]);
  return { status, reasons: codes, explanation, next: next[zh ? 1 : 0] };
}
