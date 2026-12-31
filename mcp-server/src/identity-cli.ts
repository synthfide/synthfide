#!/usr/bin/env node
import { ownerView, lookupView, localView, transferView } from "./owner-view.js";
import { once } from "node:events";
import { readFileSync, writeFileSync } from "node:fs";
import { isIP } from "node:net";
import { homedir } from "node:os";
import { join } from "node:path";
import { emitKeypressEvents, type Key } from "node:readline";
import { connect, createServer, type TLSSocket } from "node:tls";
import { answer as signedAnswer, canLink, cardHash, challenge, did, storedCard } from "./identity.js";
import type { activeLink } from "./records.js";
import { conclusion, remoteLookup, type IdentityQuery } from "./identitycheck.js";
import { validFields } from "./query-fields.js";
import { ownerSetup, privateLimit, disable, draft, local, localReceipt, read, revise, type Owner } from "./local.js";
import { ConfirmationFailed, transferResult, confirm, exchange, question, readMessage } from "./session.js";

const help = `synthfide-identity
--json                              Print a file or program result / 输出程序或交换文件所需的完整内容
--details                           Show original content before approval / 确认前查看原始内容
--home DIR --lang zh|en             Separate local folder and language / 独立目录和语言
--send FILE --receive FILE          One file each way on this connection only, share_data only / 仅本次发资料连接，各收发一份文件
--website SITE --payee ADDRESS --network NETWORK --ca CERT    Peer website, payment or trusted certificate / 对方网站、收款信息或可信证书
--confirmation failed|key_only --offset N --statement-offset N   Check result and pages / 确认情况及页码起点
init NAME STOP_FILE                 Create locally, store the stop file separately / 本机创建，停用凭据另存
show NAME                           Show number / 查看编号
publish NAME STOP_FILE              Make number public / 公开编号
check ID ACTION [WEBSITE [PAYEE NETWORK]]    Check the other side / 查对方
listen NAME PEER_ID HOST:PORT ACTION CERT TLS_KEY   Check each other / 双方连接核对
confirm NAME PEER_ID HOST:PORT ACTION    Check this connection / 核对本次连接
ask ID ADDRESS ACTION               Make a question for another channel / 生成问题
answer NAME QUESTION ADDRESS ACTION Sign an answer / 签名答复
verify QUESTION ANSWER              Check a forwarded answer, then ask first / 核对转发的答复，先问主人
draft PROVIDER CLIENT WORK DELIVERY ACCEPTANCE public|private [YYYY-MM-DD]
revise RECEIPT DELIVERY ACCEPTANCE  Prepare the next version / 准备下一版
sign NAME FILE                      Sign as one party / 一方签收据
upload NAME RECEIPT                      Publish both signatures / 公开双方签名
website NAME CARD link|unlink       Confirm or end a link / 确认或解除网站关联
                                    To end an older link, use its exact original address. / 解除旧关联时，请照原样填写当时的完整地址。
replace-stop NAME OLD_FILE NEW_FILE Change the stop file / 更换停用凭据
status NAME                         Compare local and published keys / 核对当前钥匙
sync NAME                           Recover after a lost reply / 未收到回复时恢复本机状态
rotate NAME STOP_FILE               Change signing key / 更换签名钥匙
stop STOP_FILE                      Disable permanently / 永久停用
ACTION connect|share_data|pay       Connect, share data or pay / 连接、发资料或付款
WORK writing|translation|design|research|software|other   写作、翻译、设计、研究、软件、其他
DELIVERY delivered|not_delivered    Delivered or not / 已交付或未交付
ACCEPTANCE accepted|rejected|pending   Accepted, rejected or pending / 已验收、未通过或还没给结果
Use --json > FILE for drafts and signatures (UTF-8). / 用 --json > 文件名 保存草稿或签名（UTF-8）。
${ownerSetup}
${privateLimit}`;

const { stdin, stderr } = process;
async function hidden(prompt: string) {
  if (!stdin.isTTY || !stderr.isTTY) throw Error();
  stderr.write(prompt + " ");
  stdin.setRawMode(true);
  stdin.resume();
  let value = "";
  try {
    return await new Promise<string>((resolve, reject) => {
      const input = (ch: string, k: Key) => {
        if (k.ctrl || k.name === "return" || k.name === "enter") {
          stdin.off("keypress", input);
          if (k.ctrl) reject(Error());
          else resolve(value);
        } else if (k.name === "backspace") value = value.slice(0, -1);
        else if (ch && !k.meta && ch >= " ") value += ch;
      };
      stdin.on("keypress", input);
    });
  } finally {
    stdin.setRawMode(false);
    stdin.pause();
    stderr.write("\n");
  }
}
const owner: Owner = {
  async approve(action, content) {
    stderr.write("\n" + ownerView(action, content, myNumber, details) + "\n");
    if ("stopFile" in content) {
      const reply = await hidden(
        "Owner on an independent device or account? Type OWNER or press Enter to cancel / 主人已在独立设备或账户操作？请输入 OWNER，回车取消",
      );
      return reply === "OWNER";
    }
    return (await hidden("Continue? y or Enter to cancel / 继续请输入 y，直接回车取消")).toLowerCase() === "y";
  },
  async password(recovery, creating) {
    if (creating)
      stderr.write("Use a separate password with at least 12 characters. / 请设置单独的密码，至少 12 位。\n");
    const pass = await hidden(recovery ? "Stop file password / 停用凭据密码" : "Signing password / 签名密码");
    if (
      !pass ||
      (creating && (pass.length < 12 || pass !== (await hidden("Repeat (12+ characters) / 再输一次（至少 12 位）"))))
    )
      throw Error();
    return pass;
  },
};
const retryWebsite = Error("Try again in a minute. / 请一分钟后重试。");
async function post(path: string, body: object) {
  const r = await fetch("https://mcp.synthfide.com" + path, {
    method: "POST",
    body: JSON.stringify(body),
    redirect: "error",
    headers: { "content-type": "application/json" },
  });
  if (r.status === 503 && args[0] === "website") throw retryWebsite;
  if (!r.ok) throw Error();
  return r.json();
}

const args = process.argv.slice(2);
async function findLink(id: string, card: string) {
  const result = (await post("/identity/links", { id, hash: cardHash(card) })) as Awaited<
    ReturnType<typeof activeLink>
  >;
  if (!result?.link) throw Error();
  return result.link;
}
function option(name: string) {
  const index = args.indexOf("--" + name);
  if (index < 0) return undefined;
  const value = args.splice(index, 2)[1];
  if (!value || value.startsWith("--")) throw Error();
  return value;
}
function flag(name: string) {
  const i = args.indexOf("--" + name);
  if (i < 0) return false;
  args.splice(i, 1);
  return true;
}
const json = flag("json"),
  details = flag("details");
let myNumber: string | undefined;
let reportedFailure = false;
let language: "en" | "zh" = "en";
async function run() {
  const root = option("home") ?? join(homedir(), ".synthfide");
  const lang = option("lang") ?? (Intl.DateTimeFormat().resolvedOptions().locale.startsWith("zh") ? "zh" : "en");
  if (lang !== "en" && lang !== "zh") throw Error();
  language = lang;
  const zh = lang === "zh";
  const display = <T>(value: T, text: string) => (json ? value : text);
  const fileOutput = <T>(value: T, en: string, cn: string) => (json || !process.stdout.isTTY ? value : zh ? cn : en);
  const website = option("website"),
    expected_payee = option("payee"),
    network = option("network");
  const send = option("send"),
    receive = option("receive"),
    ca = option("ca");
  const confirmation = option("confirmation"),
    offset = option("offset"),
    history = option("statement-offset");
  if (confirmation !== undefined && confirmation !== "failed" && confirmation !== "key_only") throw Error();
  const [command, a, b, c, d, e, f, g] = args;
  reportedFailure = confirmation === "failed" && ["check", "verify", "confirm", "listen"].includes(command);
  if (!command || command === "--help") return help;
  if (args.some((x) => x.startsWith("--"))) throw Error();
  function query(agent: string, action: string, site = website, payee = expected_payee, net = network): IdentityQuery {
    if (action !== "connect" && action !== "share_data" && action !== "pay") throw Error();
    return {
      agent: did.parse(agent),
      action,
      website: site,
      expected_payee: payee,
      network: net,
      confirmation: confirmation as IdentityQuery["confirmation"],
      offset: offset === undefined ? undefined : Number(offset),
      statement_offset: history === undefined ? undefined : Number(history),
    };
  }
  const lookup = async (q: IdentityQuery) => {
    const result = await remoteLookup(q, lang);
    if (result.reasons?.includes("FAILED")) reportedFailure = true;
    if (!reportedFailure) return result;
    process.exitCode = 1;
    return { ...result, ...conclusion(result.evidence, "failed", result.reasons, lang) };
  };
  async function change(value: Promise<unknown>, en: string, cn: string) {
    return display(await value, zh ? cn : en);
  }
  if (website || expected_payee || network) {
    if (!["check", "verify", "confirm", "listen"].includes(command)) throw Error();
  }
  async function active(id: string) {
    const found = await lookup({ agent: id });
    if (found.status === "mismatch" || found.reasons?.includes("FAILED")) throw Error();
    const row = found.records?.identity;
    if (!row || row.id !== id || row.stopped_at) throw Error();
    return row;
  }
  switch (command) {
    case "draft":
      if (f === "private") stderr.write(privateLimit + "\n");
      return fileOutput(
        draft(a, b, c, d, e, f, g),
        "Draft ready. Use --json > FILE to save a draft.",
        "草稿已准备好。需要保存时请用 --json > 文件名。",
      );
    case "revise": {
      const next = revise(read(a), b, c);
      if (next.scope === "private") stderr.write(privateLimit + "\n");
      return fileOutput(
        next,
        "Updated draft ready. Use --json > FILE to save it.",
        "新版草稿已准备好。需要保存时请用 --json > 文件名。",
      );
    }
    case "stop":
      return change(disable(a, owner, post), "Number permanently disabled.", "编号已永久停用。");
    case "ask":
      return fileOutput(
        question(a, b, c),
        "Question ready. Use --json > FILE to save a question.",
        "问题已准备好。需要保存时请用 --json > 文件名。",
      );
    case "verify": {
      let m, reply;
      try {
        m = challenge.parse(read(a));
      } catch {
        throw new ConfirmationFailed();
      }
      try {
        reply = signedAnswer.parse(read(b));
      } catch {
        reportedFailure = true;
      }
      const q = query(m.id, m.purpose);
      const result = await lookup(q);
      let proof: "failed" | "key_only" | undefined = reportedFailure ? "failed" : undefined;
      if (!proof && result.records?.identity && !result.evidence.stopped)
        proof = confirm(m, reply, result.records.identity) === "failed" ? "failed" : "key_only";
      const checked = { ...result, proof, ...conclusion(result.evidence, proof, result.reasons, lang) };
      if (checked.status === "mismatch") process.exitCode = 1;
      return display(checked, lookupView(checked, zh, q));
    }
    case "check": {
      const q = query(a, b, c, d, e);
      const result = await lookup(q);
      return display(result, lookupView(result, zh, q));
    }
  }
  const agent = local(root, a, owner);
  if (command === "init") {
    const info = await agent.init(b);
    return display(
      info,
      (zh
        ? "已在本机创建并另存停用凭据。尚未公开。编号 "
        : "Created locally and saved the separate stop file. Still private. Number ") + info.id,
    );
  }
  const { id } = agent.info();
  myNumber = id;
  if (command === "show" || command === "status") {
    const state = agent.state();
    if (command === "show") return display(state, localView(state, zh));
    const published = (await lookup({ agent: id })).records?.identity;
    return display({ local: state, published }, localView(state, zh, published, true));
  }
  if (command === "publish") return change(agent.publish(b, post), "Number published. " + id, "已公开编号 " + id);
  if (command === "replace-stop")
    return change(
      agent.replaceStop(b, c, post),
      "Stop file replaced. The old file no longer works.",
      "停用凭据已更换。原凭据已失效。",
    );
  const receipt = command === "sign" || command === "upload" ? localReceipt(read(b)) : null;
  if (receipt?.message.scope === "private") {
    stderr.write(privateLimit + "\n");
    if (command !== "sign") throw Error();
    return fileOutput(
      await agent.sign(receipt, agent.current()),
      "Signed offline. No file saved.",
      "已离线签名。尚未保存文件。",
    );
  }
  const connection = command === "listen" || command === "confirm";
  if (connection && !validFields(query(b, d))) throw Error();
  if (command === "website") {
    if (c !== "link" && c !== "unlink") throw Error();
    storedCard.parse(b);
    if (c === "link" && !canLink(b)) throw Error();
  }
  if (connection && reportedFailure) {
    const q = query(b, d);
    const stopped = await lookup(q);
    return display(
      { ...stopped, ...transferResult({ started: false, saved: false, confirmed: false }) },
      lookupView(stopped, zh, q),
    );
  }
  const row = await active(id);
  if (command === "sync")
    return change(
      agent.sync(row.signing, row.recovery),
      "Local signing and stop keys now match the public record.",
      "本机签名钥匙和停用凭据编号已与公开记录同步。",
    );
  if (command === "rotate")
    return change(
      agent.rotate(row.signing, b, post),
      "Signing key changed. Confirm website links again.",
      "签名钥匙已更换。网站关联需要重新确认。",
    );
  if (command === "website") {
    if (c === "unlink") {
      const site = await findLink(id, b);
      return change(
        agent.website(b, row.signing, site.observation, site.version + 1, "unlink", post),
        "Website link ended.",
        "网站关联已解除。",
      );
    }
    const result = await lookup({ agent: id, website: b });
    const site = result.records?.site;
    if (!site || site.card !== b || site.declared !== id || result.evidence.conflict || !result.observed_claim)
      throw Error();
    return change(
      agent.website(b, row.signing, site.observation, site.version + 1, "link", post),
      "Website link signed.",
      "已签名确认网站关联。",
    );
  }
  if (receipt) {
    const other = await active(id === receipt.message.client ? receipt.message.provider : receipt.message.client);
    return command === "upload"
      ? change(agent.upload(receipt, row.signing, other.signing, post), "Receipt published.", "收据已公开。")
      : fileOutput(
          await agent.sign(receipt, row.signing, other.signing),
          "Signed. No file saved or published.",
          "已签名。尚未保存或公开文件。",
        );
  }
  if (command === "answer")
    return fileOutput(
      await agent.answer(read(b), row.signing, c, d),
      "Reply signed. No file saved.",
      "答复已签名。尚未保存文件。",
    );
  if (!connection) throw Error();
  const q = query(b, d);
  if (id === b || ((send || receive) && d !== "share_data")) throw Error();
  const progress = { started: false, saved: false, confirmed: false };
  const before = await lookup(q);
  if (!before.records?.identity || before.status === "mismatch" || before.status === "unknown") {
    process.exitCode = 1;
    return display({ ...before, ...transferResult(progress) }, lookupView(before, zh, q));
  }
  const [host, port] = c.split(":");
  if (!/^[a-zA-Z0-9.-]+:\d{1,5}$/.test(c)) throw Error();
  const outbound = send ? readFileSync(send) : null;
  const server =
    command === "listen" ? createServer({ cert: readFileSync(e), key: readFileSync(f), minVersion: "TLSv1.3" }) : null;
  let socket: TLSSocket | undefined;
  let result = before;
  let failed = false,
    unavailable = false;
  async function readProof() {
    try {
      return await readMessage(socket!);
    } catch {
      throw new ConfirmationFailed();
    }
  }
  try {
    if (server) {
      server.maxConnections = 1;
      const incoming = once(server, "secureConnection", { signal: AbortSignal.timeout(120000) });
      server.listen(Number(port), host, () => stderr.write("Waiting for the other side / 等待对方连接\n"));
      socket = (await incoming)[0] as TLSSocket;
    } else {
      socket = connect({
        host,
        port: Number(port),
        servername: isIP(host) ? undefined : host,
        ca: ca ? readFileSync(ca) : undefined,
        minVersion: "TLSv1.3",
        rejectUnauthorized: true,
      });
      socket.setTimeout(120000, () => socket?.destroy());
      await once(socket, "secureConnect", { signal: AbortSignal.timeout(120000) });
    }
    socket.on("error", () => socket?.destroy());
    socket.setTimeout(120000, () => socket?.destroy());
    const own = question(b, c, d, socket);
    socket.write(JSON.stringify(own) + "\n");
    const challengeResult = challenge.safeParse(await readProof());
    if (!challengeResult.success) throw new ConfirmationFailed();
    const peer = challengeResult.data;
    if (peer.id !== id || peer.address !== c || peer.purpose !== d || peer.channel !== own.channel) {
      failed = true;
      throw Error();
    }
    stderr.write("Expected peer / 要核对的对方编号  " + b + "\n");
    const answer = await agent.answer(peer, row.signing, c, d, socket);
    socket.write(JSON.stringify(answer) + "\n");
    const parsed = signedAnswer.safeParse(await readProof());
    if (!parsed.success) throw new ConfirmationFailed();
    const reply = parsed.data;
    try {
      result = await lookup(q);
    } catch {
      unavailable = true;
      throw Error();
    }
    const proof = result.records?.identity ? confirm(own, reply, result.records.identity, socket) : undefined;
    failed = proof === "failed" || result.reasons.includes("FAILED");
    if (failed || result.status === "mismatch" || result.status === "unknown" || proof !== "confirmed")
      process.exitCode = 1;
    const live = conclusion(result.evidence, proof, result.reasons, lang);
    if (proof === "confirmed" && live.status !== "mismatch" && live.status !== "unknown") {
      stderr.write("Peer confirmed on this connection only. / 已在这条连接核实对方，仅本次有效。\n");
      stderr.write([live.next, ...live.explanation].join("\n") + "\n");
      if (send || receive) {
        await agent.allowTransfer(row.signing, {
          id: b,
          address: c,
          purpose: d,
          send,
          receive,
          bytes: outbound?.length,
        });
        await exchange(socket, own, peer, reply, result.records!.identity, outbound, !!receive, {
          progress,
          signing: row.signing,
          async refresh() {
            try {
              const [mine, theirs] = await Promise.all([lookup({ agent: id }), lookup(q)]);
              result = theirs;
              if (agent.current() !== row.signing) throw new ConfirmationFailed();
              if (
                !mine.records?.identity ||
                !theirs.records?.identity ||
                [mine, theirs].some((x) => x.status === "unknown" || x.reasons.includes("UNAVAILABLE"))
              )
                unavailable = true;
              return [mine, theirs];
            } catch (error) {
              unavailable = !(error instanceof ConfirmationFailed);
              throw error;
            }
          },
          save: receive ? (bytes) => writeFileSync(receive, bytes, { flag: "wx", mode: 0o600 }) : undefined,
        });
      }
    }
  } catch (error) {
    if (error instanceof ConfirmationFailed) failed = true;
    process.exitCode = 1;
  } finally {
    if (progress.confirmed) socket?.end();
    else socket?.destroy();
    server?.close();
  }
  if ((send || receive) && !progress.confirmed) process.exitCode = 1;
  const facts = new Set(result.reasons);
  if (unavailable) facts.add("UNAVAILABLE");
  const decision = conclusion(result.evidence, failed || reportedFailure ? "failed" : undefined, [...facts], lang);
  const message = send || receive ? transferView(progress, zh) : "";
  return display(
    { action: d, ...transferResult(progress), message, closed: true, ...decision },
    [message, decision.next, ...decision.explanation].filter(Boolean).join("\n"),
  );
}

emitKeypressEvents(stdin);
try {
  const result = await run();
  console.log(typeof result === "string" ? result : JSON.stringify(result, null, 2));
} catch (error) {
  if (error === retryWebsite) console.error(retryWebsite.message);
  else if (reportedFailure || error instanceof ConfirmationFailed) {
    const result = conclusion(
      { base: "unknown", linked: false, conflict: false, stopped: false, payeeMissing: false },
      "failed",
      [],
      language,
    );
    console.log(
      json ? JSON.stringify({ ...result, proof: "failed" }) : [result.next, ...result.explanation].join("\n"),
    );
  } else
    console.error(
      "Stopped. Ask your owner. Check files and passwords. After a missing reply use status and sync. / 已停止，先问主人。请核对文件和密码。未收到回复时用 status 核对、sync 恢复。",
    );
  process.exitCode = 1;
}
