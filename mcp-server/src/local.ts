import { createPrivateKey, createPublicKey, generateKeyPairSync, randomUUID, sign, type KeyObject } from "node:crypto";
import { existsSync, unlinkSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { TLSSocket } from "node:tls";
import { z } from "zod";
import {
  association,
  challenge,
  did,
  keyId,
  parseJson,
  payload,
  receipt,
  receiptHash,
  registration,
  rotation,
  signedReceipt,
  stop,
  replaceRecovery,
  verifies,
  uploadPermission,
  type Message,
} from "./identity.js";
import { respond } from "./session.js";

export type Owner = {
  approve: (action: string, content: object) => Promise<boolean>;
  password: (recovery: boolean, creating: boolean) => Promise<string>;
};
type Publish = (path: "/identity" | "/receipt", content: object) => Promise<unknown>;
const keyNumber = (key: KeyObject) => keyId(createPublicKey(key).export({ type: "spki", format: "der" }).subarray(-32));
const generate = () => generateKeyPairSync("ed25519").privateKey;
const encode = (key: KeyObject, passphrase: string) =>
  key.export({ format: "pem", type: "pkcs8", cipher: "aes-256-cbc", passphrase }).toString();
const signed = (key: KeyObject, m: Message) => sign(null, payload(m), key).toString("base64url");
const fields = z.strictObject({ id: did, stopKey: did });
const credential = fields.extend({ sealed: z.string() });
const partial = signedReceipt.partial({ providerSignature: true, clientSignature: true });
export function localReceipt(value: unknown) {
  return partial.parse(receipt.safeParse(value).success ? { message: value } : value);
}
export function read(file: string) {
  const bytes = readFileSync(file);
  const text = bytes.toString(bytes[0] === 255 && bytes[1] === 254 ? "utf16le" : "utf8");
  return parseJson(text.replace(/^\uFEFF/, ""));
}
function save(path: string, value: unknown) {
  writeFileSync(path, JSON.stringify(value), { mode: 0o600, flag: "wx" });
}
export async function permission(owner: Owner, action: string, content: object) {
  if (!(await owner.approve(action, content))) throw Error();
}
const privacy = "Both numbers, their work and results will be public together. / 将一起公开双方编号、合作类型和结果。";
export const privateLimit =
  "Private receipts work only while both sides use their original signing keys. Check with each other first. This tool checks offline and cannot see later changes. / 私密收据仅适用于双方都在使用最初签名钥匙的情况。请先向对方确认。本机离线核对，看不到后来的变更。";
export const ownerSetup =
  "Owner only. Use a separate trusted device or account the agent cannot see or control. Create the number, set both passwords and save the stop file separately yourself. If the agent controls this terminal it can enter the answers and set the passwords itself. This tool cannot tell who typed them. / 由主人在智能体无法查看或控制的独立可信设备或账户上亲自创建编号、设置两个密码、另存停用凭据。智能体若控制同一终端，也能代答和设置密码。工具无法分辨是谁输入的。";

export function draft(
  provider: string,
  client: string,
  work: string,
  delivery: string,
  acceptance: string,
  scope: string,
  date = new Date().toISOString().slice(0, 10),
) {
  return receipt.parse({
    protocol: 1,
    kind: "receipt",
    cooperation: randomUUID(),
    provider,
    client,
    work,
    date,
    delivery,
    acceptance,
    version: 1,
    previous: null,
    scope,
    providerAgrees: scope === "public",
    clientAgrees: scope === "public",
  });
}
export function revise(value: unknown, delivery: string, acceptance: string) {
  const { message: m } = signedReceipt.parse(value);
  return receipt.parse({ ...m, version: m.version + 1, previous: receiptHash(m), delivery, acceptance });
}

function replace(file: string, value: unknown) {
  const pending = file + "." + randomUUID();
  save(pending, value);
  renameSync(pending, file);
}

export async function disable(file: string, owner: Owner, post: Publish) {
  const c = credential.parse(read(file)),
    message = stop.parse({ protocol: 1, kind: "stop", id: c.id });
  await permission(owner, "Permanently disable this number? / 永久停用这个编号？", message);
  const key = createPrivateKey({ key: c.sealed, passphrase: await owner.password(true, false) });
  if (keyNumber(key) !== c.stopKey) throw Error();
  return post("/identity", { message, stopSignature: signed(key, message) });
}

export function local(root: string, name: string, owner: Owner) {
  if (!/^[A-Za-z0-9_-]{1,48}$/.test(name)) throw Error();
  const dir = join(root, name),
    manifest = join(dir, "agent.json"),
    active = join(dir, "active.json");
  const pending = join(dir, "pending.json");
  const current = () => {
    if (existsSync(pending)) throw Error("sync");
    return did.parse(read(active));
  };
  const info = () => fields.parse(read(manifest));
  const path = (number: string) => join(dir, did.parse(number).slice(9) + ".json");
  async function unlock(number: string) {
    const sealed = z.string().parse(read(path(number)));
    const key = createPrivateKey({ key: sealed, passphrase: await owner.password(false, false) });
    if (keyNumber(key) !== number) throw Error();
    return key;
  }
  async function recovery(file: string) {
    const data = info(),
      c = credential.parse(read(file));
    if (data.id !== c.id || data.stopKey !== c.stopKey) throw Error();
    const key = createPrivateKey({ key: c.sealed, passphrase: await owner.password(true, false) });
    if (keyNumber(key) !== data.stopKey) throw Error();
    return key;
  }
  return {
    info,
    current,
    state() {
      return { ...info(), signing: did.parse(read(active)), pending: existsSync(pending) };
    },
    async sync(signing: string, stopKey: string) {
      const data = { ...info(), stopKey: did.parse(stopKey) };
      await permission(owner, "Use these current keys on this device? / 在本机使用这些已公开的当前钥匙？", {
        ...data,
        signing,
      });
      await unlock(signing);
      replace(active, signing);
      replace(manifest, data);
      if (existsSync(pending)) unlinkSync(pending);
      return { signing, ...data };
    },
    async replaceStop(file: string, newFile: string, post: Publish) {
      const { id, stopKey: oldStop } = info(),
        next = generate(),
        newStop = keyNumber(next);
      const message = replaceRecovery.parse({ protocol: 1, kind: "replace_stop", id, oldStop, newStop });
      await permission(
        owner,
        "Replace the stop file? The old one will lose its power. / 更换停用凭据？原凭据将失效。",
        message,
      );
      const old = await recovery(file);
      const pass = await owner.password(true, true);
      if (!pass) throw Error();
      save(newFile, { id, stopKey: newStop, sealed: encode(next, pass) });
      save(pending, message);
      const result = await post("/identity", {
        message,
        stopSignature: signed(old, message),
        replacementSignature: signed(next, message),
      });
      replace(manifest, { id, stopKey: newStop });
      unlinkSync(pending);
      return result;
    },
    async upload(value: unknown, number: string, otherKey: string, post: Publish) {
      const e = signedReceipt.parse(value),
        m = e.message,
        id = info().id;
      if (
        m.scope !== "public" ||
        ![m.provider, m.client].includes(id) ||
        current() !== number ||
        !verifies(id === m.provider ? number : otherKey, m, e.providerSignature) ||
        !verifies(id === m.client ? number : otherKey, m, e.clientSignature)
      )
        throw Error();
      const message = uploadPermission.parse({
        protocol: 1,
        kind: "upload",
        id,
        receipt: receiptHash(m),
        expires: Date.now() + 300000,
      });
      await permission(
        owner,
        "Publish the receipt now? Both signatures checked. / 现在公开收据？双方签名已核实。 " + privacy,
        { ...e, authorization: message },
      );
      const signature = signed(await unlock(number), message);
      return post("/receipt", { ...e, authorization: { message, signature } });
    },
    async allowTransfer(number: string, content: object) {
      if (current() !== number) throw Error();
      await permission(owner, "Exchange these files only on this connection? / 只在本次连接收发列出的文件？", content);
      await unlock(number);
    },
    async answer(value: unknown, number: string, address: string, purpose: string, socket?: TLSSocket) {
      const m = challenge.parse(value);
      await permission(owner, "Sign only this reply? / 仅签名答复这次提问？", m);
      return respond(m, await unlock(number), info().id, address, purpose, socket);
    },
    async init(file: string) {
      if (!file) throw Error();
      const key = generate(),
        backup = generate(),
        data = { id: keyNumber(key), stopKey: keyNumber(backup) };
      await permission(owner, ownerSetup + "\nCreate this number on this device? / 在本机创建这个编号？", {
        ...data,
        stopFile: file,
      });
      const pass = await owner.password(false, true),
        second = await owner.password(true, true);
      if (!pass || !second || pass === second) throw Error();
      mkdirSync(root, { mode: 0o700, recursive: true });
      mkdirSync(dir, { mode: 0o700 });
      save(file, { ...data, sealed: encode(backup, second) });
      save(path(data.id), encode(key, pass));
      save(manifest, data);
      save(active, data.id);
      return data;
    },
    async publish(file: string, post: Publish) {
      const message = registration.parse({ ...info(), protocol: 1, kind: "publish", public: true });
      await permission(owner, "Publish this number and its public keys? / 首次公开这个编号及其验证信息？", message);
      return post("/identity", {
        message,
        signature: signed(await unlock(message.id), message),
        stopSignature: signed(await recovery(file), message),
      });
    },
    async rotate(oldKey: string, file: string, post: Publish) {
      const next = generate(),
        newKey = keyNumber(next);
      const message = rotation.parse({ protocol: 1, kind: "rotate", id: info().id, oldKey, newKey });
      await permission(
        owner,
        "Change the signing key and keep the stop file? / 更换签名钥匙，原停用凭据继续有效？",
        message,
      );
      const old = await unlock(oldKey),
        backup = await recovery(file);
      if (current() !== oldKey) throw Error();
      save(path(newKey), encode(next, await owner.password(false, true)));
      save(pending, message);
      const response = await post("/identity", {
        message,
        signature: signed(old, message),
        newSignature: signed(next, message),
        stopSignature: signed(backup, message),
      });
      replace(active, newKey);
      unlinkSync(pending);
      return response;
    },
    async website(
      card: string,
      number: string,
      observation: string,
      version: number,
      operation: "link" | "unlink",
      post: Publish,
    ) {
      const message = association.parse({
        kind: "website",
        protocol: 1,
        id: info().id,
        card,
        observation,
        version,
        operation,
        effective: new Date().toISOString(),
      });
      await permission(
        owner,
        operation === "link"
          ? "Show this number’s records on this website’s profile? / 在该网站档案显示这个编号的记录？"
          : "End this link? Earlier records stay with this number. / 解除关联？历史记录留在原编号上。",
        message,
      );
      return post("/identity", { message, signature: signed(await unlock(number), message) });
    },
    async sign(value: unknown, number: string, otherKey?: string) {
      const e = localReceipt(value),
        m = e.message,
        id = info().id;
      const role = id === m.client ? "clientSignature" : id === m.provider ? "providerSignature" : null;
      if (!role || e[role] || current() !== number) throw Error();
      const other = role === "clientSignature" ? e.providerSignature : e.clientSignature;
      const original = id === m.client ? m.provider : m.client;
      if (m.scope === "private" && (number !== id || (otherKey && otherKey !== original))) throw Error(privateLimit);
      if (other && !verifies(otherKey ?? original, m, other)) throw Error();
      await permission(
        owner,
        (role === "clientSignature"
          ? "Sign as client? / 以委托方身份签名？ "
          : "Sign as provider? / 以服务方身份签名？ ") +
          (m.scope === "public" ? privacy : privateLimit) +
          (other
            ? " Other signature verified. / 已核实对方签名。"
            : " Other side has not signed yet. / 对方尚未签名。"),
        e,
      );
      return { ...e, [role]: signed(await unlock(number), m) };
    },
  };
}
