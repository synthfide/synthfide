import { z } from "zod";
import { randomBytes, sign, type KeyObject } from "node:crypto";
import type { TLSSocket } from "node:tls";
import { answer, challenge, parseJson, payload, verifies, type Challenge } from "./identity.js";
import type { Records } from "./records.js";

const random = () => randomBytes(32).toString("hex");
function binding(socket?: TLSSocket) {
  if (
    !socket ||
    socket.destroyed ||
    socket.readableEnded ||
    socket.writableEnded ||
    !socket.readable ||
    !socket.writable
  )
    return null;
  try {
    return socket.exportKeyingMaterial(32, "EXPORTER-Synthfide-confirm-v1", Buffer.alloc(0)).toString("hex");
  } catch {
    return null;
  }
}
const lifetime = 120_000;
function live(m: Challenge, now: number) {
  return m.expires > now && m.expires <= now + lifetime;
}

export function question(id: string, address: string, purpose: string, socket?: TLSSocket) {
  if (socket && !binding(socket)) throw Error();
  return challenge.parse({
    protocol: 1,
    kind: "confirm",
    id,
    address,
    purpose,
    session: random(),
    nonce: random(),
    expires: Date.now() + lifetime,
    channel: binding(socket),
  });
}

// Each end derives its own binding. A copied question on a different connection cannot be answered.
export function respond(
  value: unknown,
  key: KeyObject,
  id: string,
  address: string,
  purpose: string,
  socket?: TLSSocket,
) {
  const m = challenge.parse(value);
  if (
    (socket && !binding(socket)) ||
    !live(m, Date.now()) ||
    m.id !== id ||
    m.address !== address ||
    m.purpose !== purpose ||
    m.channel !== binding(socket)
  )
    throw Error();
  return { message: m, signature: sign(null, payload(m), key).toString("base64url") };
}

export function confirm(expected: Challenge, value: unknown, row: Records["identity"], socket?: TLSSocket) {
  const r = answer.safeParse(value);
  if (
    !r.success ||
    !row ||
    row.id !== expected.id ||
    row.stopped_at ||
    !live(expected, Date.now()) ||
    !payload(expected).equals(payload(r.data.message)) ||
    !verifies(row.signing, expected, r.data.signature)
  )
    return "failed";
  if (!socket || !expected.channel || !binding(socket)) return "key_only";
  return expected.channel === binding(socket) ? "confirmed" : "key_only";
}

const remainder = new WeakMap<TLSSocket, Buffer>();
export function readMessage(socket: TLSSocket, limit = 4096): Promise<unknown> {
  return new Promise((resolve, reject) => {
    let chunks: Buffer[] = [];
    let size = 0;
    const buffered = remainder.get(socket);
    remainder.delete(socket);
    const timer = setTimeout(fail, 120_000);
    function done() {
      clearTimeout(timer);
      socket.pause();
      socket.off("data", receive).off("end", fail).off("close", fail).off("error", fail);
    }
    function fail() {
      done();
      reject(Error());
    }
    function receive(chunk: Buffer) {
      const n = chunk.indexOf(10);
      size += n < 0 ? chunk.length : n;
      if (size > limit) return fail();
      chunks.push(n < 0 ? chunk : chunk.subarray(0, n));
      if (n < 0) return;
      done();
      remainder.set(socket, chunk.subarray(n + 1));
      try {
        resolve(parseJson(Buffer.concat(chunks).toString("utf8")));
      } catch {
        reject(Error());
      }
    }
    if (!binding(socket)) return fail();
    socket.on("data", receive).once("end", fail).once("close", fail).once("error", fail);
    if (buffered?.length) receive(buffered);
    if (socket.listenerCount("data")) socket.resume();
  });
}

const frame = z.strictObject({
  session: z.string(),
  channel: z.string(),
  purpose: z.literal("share_data"),
  data: z.string().max(1400000).nullable(),
});
export type TransferProgress = { started: boolean; saved: boolean; confirmed: boolean };
type CheckResult = {
  records: Pick<Records, "identity"> | null;
  status: string;
  evidence: { conflict: boolean; stopped: boolean };
  reasons: string[];
};
export type Transfer = {
  signing: string;
  refresh: () => Promise<[CheckResult, CheckResult]>;
  progress: TransferProgress;
  save?: (content: Buffer) => void;
};
export class ConfirmationFailed extends Error {}

export function transferResult(p: TransferProgress) {
  const state = p.confirmed ? "confirmed" : p.saved ? "saved" : p.started ? "sent_unconfirmed" : "not_sent";
  return {
    transfer: state,
    started: p.started,
    saved: p.saved,
    confirmed: p.confirmed,
    transferred: p.confirmed ? true : p.started || p.saved ? null : false,
  };
}

function current(check: CheckResult, id: string, signing: string) {
  const row = check.records?.identity;
  if (!row || check.reasons.includes("UNAVAILABLE") || check.status === "unknown") throw Error();
  if (
    check.status === "mismatch" ||
    check.reasons.includes("FAILED") ||
    check.evidence.conflict ||
    check.evidence.stopped ||
    row.stopped_at ||
    row.id !== id ||
    row.signing !== signing
  )
    throw new ConfirmationFailed();
  if (
    !["review", "no_known_issue"].includes(check.status) ||
    row.stopped_at !== null ||
    check.evidence.conflict !== false ||
    check.evidence.stopped !== false
  )
    throw Error();
  return row;
}

const used = new WeakSet<TLSSocket>();
// One file in either direction. No transferable permission survives the call.
export async function exchange(
  socket: TLSSocket,
  own: Challenge,
  peer: Challenge,
  reply: unknown,
  row: Records["identity"],
  data: Buffer | null,
  receive: boolean,
  transfer: Transfer,
) {
  function check() {
    if (
      own.purpose !== "share_data" ||
      peer.purpose !== own.purpose ||
      peer.channel !== binding(socket) ||
      !live(peer, Date.now()) ||
      confirm(own, reply, row, socket) !== "confirmed"
    )
      throw new ConfirmationFailed();
  }
  check();
  if (used.has(socket) || (data && data.length > 1_000_000)) throw Error();
  used.add(socket);
  socket.write(JSON.stringify({ ready: own.session, channel: own.channel, send: data !== null, receive }) + "\n");
  z.strictObject({
    ready: z.literal(peer.session),
    channel: z.literal(own.channel),
    send: z.literal(receive),
    receive: z.literal(data !== null),
  }).parse(await readMessage(socket));
  const outgoing =
    JSON.stringify({
      session: own.session,
      channel: own.channel,
      purpose: own.purpose,
      data: data?.toString("base64") ?? null,
    }) + "\n";
  const [local, remote] = await transfer.refresh();
  current(local, peer.id, transfer.signing);
  row = current(remote, own.id, row!.signing);
  check();
  socket.write(outgoing);
  transfer.progress.started = data !== null;
  const incoming = frame.parse(await readMessage(socket, 1401000));
  check();
  if (incoming.channel !== binding(socket) || incoming.session !== peer.session || receive !== (incoming.data !== null))
    throw Error();
  const result = incoming.data === null ? null : Buffer.from(incoming.data, "base64");
  if (result && (result.length > 1_000_000 || result.toString("base64") !== incoming.data)) throw Error();
  if (result && transfer.save) {
    transfer.save(result);
    transfer.progress.saved = true;
  }
  // A peer can acknowledge first. Flush our acknowledgement before letting the caller close.
  const flushed = new Promise<void>((resolve, reject) => {
    socket.write(JSON.stringify({ ack: peer.session }) + "\n", (err) => (err ? reject(err) : resolve()));
  });
  const [ack] = await Promise.all([readMessage(socket), flushed]);
  z.strictObject({ ack: z.literal(own.session) }).parse(ack);
  transfer.progress.confirmed = true;
  return result;
}
