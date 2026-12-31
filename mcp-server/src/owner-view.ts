import type { IdentityQuery, Lookup } from "./identitycheck.js";
import { checkAction } from "./agents.js";
import type { Records } from "./records.js";
import type { TransferProgress } from "./session.js";
import { receipt, resultOf } from "./identity.js";

const changes: Record<string, [string, string]> = {
  publish: ["Number published", "公开编号"],
  rotate: ["Signing key changed", "更换签名钥匙"],
  replace_stop: ["Stop file changed", "更换停用凭据"],
  stop: ["Permanently disabled", "永久停用"],
};
const outcomes = {
  accepted: "Accepted / 已验收",
  rejected: "Not accepted / 未通过验收",
  pending: "No result yet / 尚无结果",
  disagree: "Different accounts / 说法不同",
  not_delivered: "Not delivered / 未交付",
};
const work = {
  writing: "Writing / 写作",
  translation: "Translation / 翻译",
  design: "Design / 设计",
  research: "Research / 研究",
  software: "Software / 软件",
  other: "Other / 其他",
};
export function ownerView(action: string, content: object, me?: string, details = false) {
  const lines = [action];
  const m = receipt.safeParse("message" in content ? content.message : null);
  if (m.success) {
    const r = m.data,
      provider = r.provider === me;
    lines.push(
      "Other side / 对方编号  " + (provider ? r.client : r.provider),
      "Your number / 你的编号  " + me,
      provider ? "You provide the work / 你是服务方" : "You requested the work / 你是委托方",
      "Work and date / 合作内容和日期  " + work[r.work] + "  " + r.date,
      r.delivery === "delivered"
        ? "Provider says delivered / 服务方说已交付"
        : "Provider says not delivered / 服务方说未交付",
      "Client says / 委托方说  " + outcomes[r.acceptance],
      "Result / 结果  " + outcomes[resultOf(r)],
      r.scope === "public"
        ? "Either side can publish after both sign / 双方签名后，任一方可公开这张收据"
        : "This tool keeps the receipt offline / 本工具只在本机处理私密收据",
      "Version / 版本  " + r.version,
      r.previous
        ? "Updates the result. The previous version stays. / 更新结果，保留上一版。"
        : "First record of this cooperation / 本次合作的第一版",
    );
  } else {
    const x = content as Record<string, unknown>;
    lines.push("Your number / 你的编号  " + (me ?? x.id ?? "—"));
    if (x.stopFile) lines.push("Save the stop file here / 停用凭据保存位置  " + JSON.stringify(x.stopFile));
    if (x.signing) lines.push("Signing key to use / 将使用的签名钥匙  " + x.signing);
    if (x.stopKey) lines.push("Stop file number / 停用凭据编号  " + x.stopKey);
    if (x.id && me && x.id !== me) lines.push("Other side / 对方编号  " + x.id);
    if (x.card || x.address) lines.push("Destination / 对方地址  " + (x.card ?? x.address));
    if (x.send) lines.push("Send file / 发送文件  " + JSON.stringify(x.send) + " (" + x.bytes + " bytes / 字节)");
    if (x.receive) lines.push("Save incoming file / 接收文件并保存到  " + JSON.stringify(x.receive));
    if (x.oldKey)
      lines.push(
        "Previous signing key / 原签名钥匙  " + x.oldKey,
        "New signing key / 新签名钥匙  " + x.newKey,
        "Website links end. You will no longer be able to sign private receipts with this number. / 网站关联将结束。这个编号将无法继续签私密收据。",
      );
    if (x.oldStop)
      lines.push("Previous stop file / 原停用凭据  " + x.oldStop, "New stop file / 新停用凭据  " + x.newStop);
    if (x.kind === "stop")
      lines.push("Earlier records stay public. This number cannot be restored. / 旧记录继续公开，该编号无法恢复。");
    if (x.purpose)
      lines.push(
        "Action / 操作  " +
          { connect: "Connect / 连接", share_data: "Share data / 发资料", pay: "Check payment / 核对付款" }[
            String(x.purpose)
          ],
      );
    if (x.effective) lines.push("Effective from / 生效时间  " + x.effective);
    if (x.kind && x.kind !== "confirm") {
      lines.push(
        "This change will be public. / 这次变更将公开。",
        ...(x.version ? ["Version / 版本  " + x.version] : []),
      );
    } else lines.push("No public change / 本步不公开记录");
  }
  if (details) lines.push("Original details / 原始内容供核对", JSON.stringify(content, null, 2));
  return [
    ...lines,
    "Only the owner enters passwords. Never tell the agent. / 密码只由主人自己输入，不要告诉智能体。",
  ].join("\n");
}

export function localView(
  state: { id: string; signing: string; stopKey: string; pending: boolean },
  zh: boolean,
  published?: Records["identity"],
  compare = false,
) {
  const lines = [(zh ? "你的编号 " : "Your number ") + state.id];
  if (compare) {
    if (published === undefined) lines.push(zh ? "暂时无法查询公开记录。" : "Public records are unavailable.");
    else if (!published) lines.push(zh ? "还没有这个编号的公开记录。" : "No public record for this number yet.");
    else if (published.stopped_at) lines.push(zh ? "编号已永久停用。" : "Number permanently disabled.");
    else {
      lines.push(
        state.signing === published.signing
          ? zh
            ? "本机签名钥匙与公开记录一致。"
            : "The signing key matches the public record."
          : zh
            ? "本机签名钥匙与公开记录不一致。"
            : "The signing key differs from the public record.",
      );
      lines.push(
        state.stopKey === published.recovery
          ? zh
            ? "停用凭据编号与公开记录一致。"
            : "The stop file number matches the public record."
          : zh
            ? "停用凭据编号与公开记录不一致。"
            : "The stop file number differs from the public record.",
      );
    }
  }
  if (state.pending)
    lines.push(
      zh
        ? "上次变更还没核对完，请先核对公开记录再恢复本机状态。"
        : "A change is pending. Check the public record before restoring this device.",
    );
  return lines.join("\n");
}

export function lookupView(data: Awaited<ReturnType<Lookup>>, zh: boolean, q: IdentityQuery) {
  const r = data.records;
  const lines = [(zh ? "对方编号 " : "Other number ") + data.looked_up, data.next, ...data.explanation];
  if (data.association === "verified")
    lines.push(zh ? "网站和编号持有人均已确认关联。" : "The website and number holder confirmed the link.");
  if (r) {
    lines.push(
      data.empty ??
        (zh
          ? "合作次数 " + r.total + "，合作方编号数 " + r.partners
          : "Cooperations " + r.total + ", partner numbers " + r.partners),
    );
    for (const receipt of r.receipts) {
      const label = outcomes[receipt.result as keyof typeof outcomes];
      lines.push(
        [
          receipt.message.date,
          work[receipt.message.work as keyof typeof work]?.split(" / ")[+zh],
          label?.split(" / ")[+zh],
          (zh ? "版本 " : "Version ") + receipt.message.version,
        ].join(" · "),
      );
    }
    for (const statement of r.statements) {
      const m = statement.message;
      const label = changes[m.kind]?.[+zh];
      if (label) lines.push(statement.recorded_at + " · " + label);
    }
    for (const period of r.periods)
      lines.push(
        (zh ? "网站关联开始于 " : "Website link began ") +
          period.started_at +
          (period.ended_at ? (zh ? "，结束于 " : ", ended ") + period.ended_at : ""),
      );
    if (r.older_periods) lines.push(zh ? "网站关联仅列出最近 20 次。" : "Only the latest 20 website links are listed.");
    function page(label: string, offset: number, history: number) {
      if (data.action !== checkAction(q)) return;
      const args = ["synthfide-identity", "check", q.agent, data.action, "--lang", zh ? "zh" : "en"];
      if (q.website) args.push("--website", q.website);
      if (q.expected_payee) args.push("--payee", q.expected_payee);
      if (q.network) args.push("--network", q.network);
      const confirmation = data.reasons.includes("FAILED")
        ? "failed"
        : data.reasons.includes("KEY_ONLY")
          ? "key_only"
          : q.confirmation;
      if (confirmation) args.push("--confirmation", confirmation);
      if (offset) args.push("--offset", String(offset));
      if (history) args.push("--statement-offset", String(history));
      lines.push(label, args.join(" "));
    }
    if (r.next_offset != null && Number.isSafeInteger(r.next_offset) && r.next_offset > (q.offset ?? 0))
      page(
        zh ? "还有收据，运行以下命令查看下一页。" : "More receipts are available. Run this command for the next page.",
        r.next_offset,
        q.statement_offset ?? 0,
      );
    if (
      r.next_statement_offset != null &&
      Number.isSafeInteger(r.next_statement_offset) &&
      r.next_statement_offset > (q.statement_offset ?? 0)
    )
      page(
        zh
          ? "还有编号变更，运行以下命令查看下一页。"
          : "More number changes are available. Run this command for the next page.",
        q.offset ?? 0,
        r.next_statement_offset,
      );
  }
  lines.push(data.disclaimer);
  return lines.join("\n");
}

export function transferView(p: TransferProgress, zh: boolean) {
  if (p.confirmed) return zh ? "双方已确认本次收发完成。" : "Both sides confirmed this exchange.";
  const lines = [
    p.started
      ? zh
        ? "已开始发送，对方是否收到尚未确认。"
        : "Sending started. Receipt by the other side is unconfirmed."
      : zh
        ? "本机尚未发送文件。"
        : "This device has not sent a file.",
  ];
  if (p.saved) lines.push(zh ? "本机已保存收到的文件。" : "This device saved the incoming file.");
  lines.push(
    zh
      ? "未收到最终确认。请先核对已有文件和对方接收情况，避免重复发送。"
      : "Final confirmation is missing. Check existing files and ask what arrived before sending again.",
  );
  return lines.join("\n");
}
