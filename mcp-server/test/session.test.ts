import { generateKeyPairSync } from "node:crypto";
import { EventEmitter } from "node:events";
import type { TLSSocket } from "node:tls";
import { expect, it, vi } from "vitest";
import { keyId } from "../src/identity.js";
import { exchange, question, respond, transferResult } from "../src/session.js";
import { transferView } from "../src/owner-view.js";

function participant() {
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  const id = keyId(publicKey.export({ format: "der", type: "spki" }).subarray(-32));
  return {
    id,
    privateKey,
    check: {
      records: { identity: { id, signing: id, recovery: id, first_at: "", stopped_at: null as string | null } },
      reasons: [] as string[],
      status: "review",
      evidence: { conflict: false, stopped: false },
    },
  };
}

function setup(send = true, receive = false) {
  const left = participant(),
    right = participant(),
    wire: string[] = [];
  const socket = Object.assign(new EventEmitter(), {
    readable: true,
    writable: true,
    pause() {},
    resume() {},
    exportKeyingMaterial: () => Buffer.alloc(32, 1),
    write(line: string, done?: () => void) {
      wire.push(line);
      done?.();
      return true;
    },
  }) as unknown as TLSSocket;
  const own = question(right.id, "example.com", "share_data", socket);
  const peer = question(left.id, "example.com", "share_data", socket);
  const reply = respond(own, right.privateKey, right.id, own.address, own.purpose, socket);
  const progress = { started: false, saved: false, confirmed: false };
  const save = vi.fn(),
    refresh = vi.fn(async () => [left.check, right.check] as [typeof left.check, typeof right.check]);
  const pending = exchange(
    socket,
    own,
    peer,
    reply,
    structuredClone(right.check.records.identity),
    send ? Buffer.from("private") : null,
    receive,
    { signing: left.id, refresh, save, progress },
  );
  const input = (m: object) => socket.emit("data", Buffer.from(JSON.stringify(m) + "\n"));
  const ready = () => input({ ready: peer.session, channel: own.channel, send: receive, receive: send });
  return { left, right, socket, own, peer, wire, save, progress, refresh, pending, input, ready };
}

for (const side of ["left", "right"] as const) {
  it.each(["stop", "rotate", "conflict", "unavailable", "error"])(
    "sends no data after " + side + " changes while waiting (%s)",
    async (change) => {
      const x = setup();
      expect(x.refresh).not.toHaveBeenCalled();
      expect(JSON.parse(x.wire[0])).toHaveProperty("ready");
      const { check } = x[side];
      if (change === "stop") check.records.identity.stopped_at = new Date().toISOString();
      if (change === "rotate") check.records.identity.signing = participant().id;
      if (change === "conflict") check.evidence.conflict = true;
      if (change === "unavailable") check.reasons.push("UNAVAILABLE");
      if (change === "error") x.refresh.mockRejectedValueOnce(Error());
      x.ready();
      await expect(x.pending).rejects.toThrow();
      expect(x.refresh).toHaveBeenCalledOnce();
      expect(x.wire).toHaveLength(1);
      expect(transferResult(x.progress)).toMatchObject({ transfer: "not_sent", transferred: false });
    },
  );
}

it.each([
  [true, false],
  [false, true],
  [true, true],
])("lost final reply after send=%s save=%s", async (send, receive) => {
  const x = setup(send, receive);
  x.ready();
  await new Promise((resolve) => setImmediate(resolve));
  expect(JSON.parse(x.wire[1]).data).toBe(send ? Buffer.from("private").toString("base64") : null);
  x.input({ session: x.peer.session, channel: x.own.channel, purpose: "share_data", data: receive ? "eA==" : null });
  await new Promise((resolve) => setImmediate(resolve));
  expect(JSON.parse(x.wire[2])).toEqual({ ack: x.peer.session });
  x.socket.emit("close");
  await expect(x.pending).rejects.toThrow();
  expect(x.save).toHaveBeenCalledTimes(receive ? 1 : 0);
  expect(transferResult(x.progress)).toEqual({
    transfer: receive ? "saved" : "sent_unconfirmed",
    transferred: null,
    started: send,
    saved: receive,
    confirmed: false,
  });
  expect(transferView(x.progress, true)).toContain("先核对已有文件和对方接收情况");
  expect(transferView(x.progress, false)).toContain("before sending again");
});
