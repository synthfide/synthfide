// Only these fixed, purpose-specific messages can be signed. All fields are ASCII and integers are safe.
import { createHash } from "node:crypto";
import { Buffer } from "node:buffer";
import { ed25519 } from "@noble/curves/ed25519";
import { base58 } from "@scure/base";
import { z } from "zod";
import { publicSite } from "./query-fields.js";
import { agentOf, noDuplicateKeys } from "./delegation.js";

export function parseJson(text: string): unknown {
  noDuplicateKeys(text);
  return JSON.parse(text);
}

export function keyId(raw: Uint8Array): string {
  return "did:key:z" + base58.encode(Uint8Array.of(0xed, 1, ...raw));
}
function rawKey(id: string) {
  const bytes = base58.decode(id.slice(9));
  if (bytes.length !== 34 || bytes[0] !== 0xed || bytes[1] !== 1) throw Error();
  return bytes.slice(2);
}
export const did = z
  .string()
  .regex(/^did:key:z6Mk[1-9A-HJ-NP-Za-km-z]{44}$/)
  .refine((id) => {
    try {
      const raw = rawKey(id),
        point = ed25519.Point.fromHex(raw, false);
      return !point.isSmallOrder() && point.isTorsionFree() && keyId(raw) === id;
    } catch {
      return false;
    }
  });
const signature = z.string().regex(/^[A-Za-z0-9_-]{86}$/);
const hash = z.string().regex(/^[0-9a-f]{64}$/);
const protocol = z.literal(1);
const common = { protocol, id: did };
export const registration = z
  .strictObject({ ...common, kind: z.literal("publish"), stopKey: did, public: z.literal(true) })
  .refine((m) => m.id !== m.stopKey);
export const rotation = z
  .strictObject({ ...common, kind: z.literal("rotate"), oldKey: did, newKey: did })
  .refine((m) => m.oldKey !== m.newKey);
export const replaceRecovery = z
  .strictObject({ ...common, kind: z.literal("replace_stop"), oldStop: did, newStop: did })
  .refine((m) => m.oldStop !== m.newStop);
export const stop = z.strictObject({ ...common, kind: z.literal("stop") });
// An older address is only matched against an existing link. It is never fetched.
export const storedCard = z
  .string()
  .max(500)
  .regex(/^https:\/\/[a-z0-9.-]+\/[^?#\s]*$/)
  .regex(/^[!-~]+$/)
  .refine((s) => URL.canParse(s) && new URL(s).href === s);
export const canLink = (card: string) => publicSite(card) && agentOf(card) === card;
export const cardHash = (card: string) => createHash("sha256").update(card).digest("hex");
export const association = z
  .strictObject({
    ...common,
    kind: z.literal("website"),
    operation: z.enum(["link", "unlink"]),
    version: z.int().positive(),
    effective: z.iso.datetime(),
    observation: hash,
    card: storedCard,
  })
  .refine((m) => m.operation === "unlink" || canLink(m.card));
export const challenge = z.strictObject({
  ...common,
  kind: z.literal("confirm"),
  session: hash,
  nonce: hash,
  address: z
    .string()
    .max(500)
    .regex(/^[a-zA-Z0-9_.:@/-]+$/),
  purpose: z.enum(["connect", "share_data", "pay"]),
  expires: z.int().positive(),
  channel: hash.nullable(),
});
export type Challenge = z.infer<typeof challenge>;
export const answer = z.strictObject({ message: challenge, signature });
export const types = ["writing", "translation", "design", "research", "software", "other"] as const;
export const receipt = z
  .strictObject({
    protocol,
    kind: z.literal("receipt"),
    cooperation: z.uuidv4().lowercase(),
    provider: did,
    client: did,
    work: z.enum(types),
    date: z.iso.date(),
    delivery: z.enum(["delivered", "not_delivered"]),
    acceptance: z.enum(["accepted", "rejected", "pending"]),
    scope: z.enum(["public", "private"]),
    providerAgrees: z.boolean(),
    clientAgrees: z.boolean(),
    version: z.int().positive(),
    previous: hash.nullable(),
  })
  .refine(
    (m) =>
      m.provider !== m.client &&
      (m.version === 1) === (m.previous === null) &&
      m.providerAgrees === (m.scope === "public") &&
      m.clientAgrees === (m.scope === "public"),
  );
export type Receipt = z.infer<typeof receipt>;
export const signedReceipt = z.strictObject({
  message: receipt,
  providerSignature: signature,
  clientSignature: signature,
});
export const uploadPermission = z.strictObject({
  ...common,
  kind: z.literal("upload"),
  receipt: hash,
  expires: z.int().positive(),
});
export const authorizedReceipt = signedReceipt.extend({
  authorization: z.strictObject({ message: uploadPermission, signature }),
});
export const signedStatement = z.union([
  z.strictObject({ message: registration, signature, stopSignature: signature }),
  z.strictObject({ message: rotation, signature, newSignature: signature, stopSignature: signature }),
  z.strictObject({ message: stop, stopSignature: signature }),
  z.strictObject({ message: replaceRecovery, stopSignature: signature, replacementSignature: signature }),
  z.strictObject({ message: association, signature }),
]);
export type Message =
  | z.infer<typeof uploadPermission>
  | Receipt
  | Challenge
  | z.infer<typeof signedStatement>["message"]
  | z.infer<typeof association>;

export function payload(m: Message) {
  return Buffer.from("Synthfide/1/" + m.kind + "\n" + JSON.stringify(m, Object.keys(m).sort()), "utf8");
}
export const receiptHash = (m: Receipt) => createHash("sha256").update(payload(m)).digest("hex");
export function verifies(id: string, m: Message, sig: string) {
  try {
    const bytes = Buffer.from(sig, "base64url");
    return bytes.toString("base64url") === sig && ed25519.verify(bytes, payload(m), rawKey(id), { zip215: false });
  } catch {
    return false;
  }
}
export function resultOf(m: Receipt) {
  if (m.delivery === "delivered") return m.acceptance;
  return m.acceptance === "accepted" ? "disagree" : "not_delivered";
}
