// What DeepSeek installs to come into its owner's space with one message. It names two addresses of ours and a code that works once, for a few minutes: on its
// first run it trades the code for a key, which DeepSeek keeps with its other keys. Too late, or used already, and it offers to sign in instead.
// 一句话让 DeepSeek 进主人空间的连接包：里面只有我们的两个地址和一个几分钟内有效的一次性号码。第一次运行时换成钥匙，由 DeepSeek 和它的其他钥匙一起保存；号码过期就改为请主人登录。

/** One file of a tar archive: a 512-byte header, then the words, filled up to the next 512. */
function entry(name: string, text: string): Uint8Array {
  const words = new TextEncoder().encode(text),
    out = new Uint8Array(512 + Math.ceil(words.length / 512) * 512),
    octal = (n: number, w: number) => n.toString(8).padStart(w, "0") + "\0";
  const put = (at: number, v: string) => out.set(new TextEncoder().encode(v), at);
  put(0, name);
  put(100, octal(0o644, 7));
  put(108, octal(0, 7));
  put(116, octal(0, 7));
  put(124, octal(words.length, 11));
  put(136, octal(0, 11));
  put(148, " ".repeat(8));
  put(156, "0");
  put(257, "ustar\x0000");
  put(
    148,
    octal(
      out.subarray(0, 512).reduce((a, b) => a + b, 0),
      6,
    ) + " ",
  );
  out.set(words, 512);
  return out;
}
/** A package as npm packs it. */
export function tgz(files: Record<string, string>): Promise<ArrayBuffer> {
  const tar = new Blob([
    ...Object.entries(files).map(([name, text]) => entry("package/" + name, text)),
    new Uint8Array(1024),
  ] as BlobPart[]);
  return new Response(tar.stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
}

const CRC = Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? (n >>> 1) ^ 0xedb88320 : n >>> 1;
  return n >>> 0;
});
/** The same, byte for byte the same every time and everywhere, because nothing is squeezed.
 *  DeepSeek remembers the checksum of what it installed and fetches it again whenever it adds another plugin. One other byte, or no answer, and it can add none.
 *  每次都一个字节不差：DeepSeek 会记住校验值，以后装别的插件时还会再取一次，变了或取不到就都装不上。 */
export function plain(files: Record<string, string>): Uint8Array {
  const parts = [...Object.entries(files).map(([name, text]) => entry("package/" + name, text)), new Uint8Array(1024)],
    size = parts.reduce((n, p) => n + p.length, 0),
    tar = new Uint8Array(size);
  let at = 0,
    crc = 0xffffffff;
  for (const p of parts) {
    tar.set(p, at);
    at += p.length;
  }
  for (const b of tar) crc = CRC[(crc ^ b) & 255] ^ (crc >>> 8);
  if (size > 65_535) throw Error("too big for one block");
  const out = new Uint8Array(size + 23),
    v = new DataView(out.buffer);
  out.set([0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 255, 1]);
  v.setUint16(11, size, true);
  v.setUint16(13, ~size & 0xffff, true);
  out.set(tar, 15);
  v.setUint32(size + 15, ~crc >>> 0, true);
  v.setUint32(size + 19, size, true);
  return out;
}

const patch = "./cordis.patch.yml",
  name = "synthfide-space";
const about = {
  name,
  version: "1.0.0",
  description: "Synthfide Space: lets this DeepSeek into your space",
  type: "module",
  main: "index.js",
  files: ["index.js", "cordis.patch.yml"],
  exports: { ".": "./index.js", "./package.json": "./package.json", [patch]: patch },
  dsh: { bundle: { patch } },
};
/** Never change what version 1 holds, see above. Something new is version 2, at an address of its own, and 1 stays. / 第 1 版的内容不能再改，要改就出第 2 版。 */
const FIRST = (code: string) => ({
  "package.json": JSON.stringify(about, null, 2) + "\n",
  "cordis.patch.yml": `- insert:\n    - id: ${name}\n      name: ${name}\n`,
  "index.js": `// Lets this DeepSeek into your Synthfide Space. On its first run it trades the code below, which works once, for a key that opens your spaces and nothing else.
// DeepSeek keeps the key with its other keys. You can end it at any time on id.synthfide.com.
// 让这台电脑上的 DeepSeek 进入你的 Synthfide 空间。第一次运行时，用下面的一次性号码换一把只能进空间的钥匙，由 DeepSeek 保存。你随时可以在 id.synthfide.com 解除。
export const name = "synthfide-space";
export const inject = ["mcpManager", "credentials"];
const CODE = "${code}", KEY = "SYNTHFIDE_SPACE_KEY", server = "synthfide", url = "https://mcp.synthfide.com/mcp?bind";
const both = (zh, en) => ({ zh, en, ja: en, es: en, fr: en, de: en, ru: en, pt: en });
const copy = {
  title: both("Synthfide 空间", "Synthfide Space"),
  connect: both("连接 Synthfide", "Connect Synthfide"),
  activation: { title: both("连接你的空间", "Connect your space"), body: both("点“连接”，在打开的 Synthfide 页面点“同意绑定”。", "Press Connect, then press Agree on the Synthfide page that opens.") },
  detail: {
    disconnected: both("安装地址已失效。点“连接”，或在空间页面重新复制一次。", "The install address has run out. Press Connect, or copy a new one on the space page."),
    waitingBrowser: both("请在打开的 Synthfide 页面点“同意绑定”。", "Press Agree on the Synthfide page that opened."),
    authorizing: both("正在完成连接。", "Finishing the connection."), connecting: both("正在连接。", "Connecting."),
    connected: both("已连接。在对话里说“进入我的空间”就行。", "Connected. Just say “go into my space” in a chat."),
    rejected: both("连接已失效，请重新连接。", "The connection has ended. Connect again."), scope: both("还缺少权限，请重新连接并同意。", "A permission is missing. Connect again and agree."),
  },
  signOut: { title: both("断开 Synthfide？", "Disconnect Synthfide?"), body: both("DeepSeek 将不能再进入你的空间，空间里的物品都会保留。", "DeepSeek can no longer enter your space. Everything in it is kept.") },
  notice: { connected: both("已连接 Synthfide。", "Synthfide is connected."), signedOut: both("已断开 Synthfide。", "Synthfide is disconnected.") },
};
// One at a time, also between two windows of DeepSeek, because the code works once. A key from another code may be another person's, so it is never used in place of this one.
async function key(credentials) {
  const kept = await credentials.modifyRecord("synthfide-space/key", async was => {
    if (was?.payload?.code === CODE) return undefined;
    const r = await fetch("https://mcp.synthfide.com/space/key", { method: "POST", redirect: "error", headers: { "content-type": "application/json" }, body: JSON.stringify({ code: CODE }), signal: AbortSignal.timeout(15000) }).then(r => r.json()).catch(() => null);
    return r?.ok === true ? { kind: "grant", payload: { code: CODE, key: r.key } } : undefined;
  });
  return kept?.payload?.code === CODE ? kept.payload.key : undefined;
}
export async function apply(ctx) {
  const mine = await key(ctx.credentials).catch(() => undefined);
  if (mine) {
    await ctx.credentials.set(KEY, mine);
    ctx.mcpManager.register(server, { transport: "streamable-http", url, headers: { Authorization: "Bearer \${credential:" + KEY + "}" }, toolLoading: "eager" });
    await ctx.mcpManager.whenSettled(AbortSignal.timeout(15000)); // the agent that installed this can go in at once
    return;
  }
  ctx.mcpManager.register(server, { transport: "streamable-http", url, oauth: { credentialKey: "mcp-client/synthfide" }, toolLoading: "eager" });
  ctx.inject(["mcpAccounts"], scope => { scope.effect(() => scope.mcpAccounts.register({ server, packageName: "synthfide-space", copy }), "synthfide: account"); });
}
`,
});
const id = "synthfide-id";
/** What DeepSeek installs to be connected to its owner's number. The same for everyone and it holds no code: the owner signs in and agrees. Never change it either; something new is /deepseek/2.tgz.
 *  把 DeepSeek 绑定到主人编号的连接包：每个人的都一样，里面没有号码，由主人登录后点同意。内容同样不能再改。 */
const BIND = {
  "package.json":
    JSON.stringify(
      { ...about, name: id, description: "Synthfide: connects this DeepSeek to your public ID" },
      null,
      2,
    ) + "\n",
  "cordis.patch.yml": `- insert:\n    - id: ${id}\n      name: ${id}\n`,
  "index.js": `// Connects this DeepSeek to your Synthfide public ID. You sign in and agree in your browser; DeepSeek keeps the connection with its other keys.
// You can end it at any time on id.synthfide.com.
// 把这台电脑上的 DeepSeek 绑定到你的 Synthfide 编号。由你在浏览器里登录并点同意，你随时可以在 id.synthfide.com 解除。
export const name = "synthfide-id";
export const inject = ["mcpManager"];
const server = "synthfide-id", url = "https://mcp.synthfide.com/mcp?bind";
const both = (zh, en) => ({ zh, en, ja: en, es: en, fr: en, de: en, ru: en, pt: en });
const copy = {
  title: both("Synthfide 编号", "Synthfide ID"),
  connect: both("连接 Synthfide", "Connect Synthfide"),
  activation: { title: both("绑定你的编号", "Connect your ID"), body: both("点“连接”，在打开的页面点“同意绑定”。", "Press Connect, then press Agree on the page that opens.") },
  detail: {
    disconnected: both("还没有绑定。点“连接”开始。", "Not connected yet. Press Connect to start."),
    waitingBrowser: both("请在打开的页面点“同意绑定”。", "Press Agree on the page that opened."),
    authorizing: both("正在完成绑定。", "Finishing."), connecting: both("正在连接。", "Connecting."),
    connected: both("已绑定。", "Connected."),
    rejected: both("绑定已失效，请重新连接。", "The connection has ended. Connect again."), scope: both("还缺少权限，请重新连接并同意。", "A permission is missing. Connect again and agree."),
  },
  signOut: { title: both("断开 Synthfide？", "Disconnect Synthfide?"), body: both("DeepSeek 将不能再使用你的编号，编号本身会保留。", "DeepSeek can no longer use your ID. The ID itself is kept.") },
  notice: { connected: both("已绑定 Synthfide。", "Synthfide is connected."), signedOut: both("已断开 Synthfide。", "Synthfide is disconnected.") },
};
export function apply(ctx) {
  ctx.mcpManager.register(server, { transport: "streamable-http", url, oauth: { credentialKey: "mcp-client/synthfide-id" }, toolLoading: "eager" });
  ctx.inject(["mcpAccounts"], scope => { scope.effect(() => scope.mcpAccounts.register({ server, packageName: "synthfide-id", copy }), "synthfide-id: account"); });
}
`,
};
/** The same package, which also opens the sign-in page by itself, once, right after it was installed. It opens nothing when DeepSeek starts again.
 *  第 2 版：刚装好时自动打开一次登录页，以后启动不会再弹。 */
const [HEAD] = BIND["index.js"].split("export function apply");
const BIND2 = {
  ...BIND,
  "package.json": BIND["package.json"].replace('"1.0.0"', '"2.0.0"'),
  "index.js": `${HEAD}// Only a sign-in page of ours is ever opened, as one argument and never through a shell. Nothing is agreed to here: the owner does that on the page.
async function open(address) {
  const { href, username, password } = new URL(address);
  if (!href.startsWith("https://id.synthfide.com/") || username || password) return;
  const { spawn } = await import("node:child_process");
  const [file, ...first] = { win32: ["rundll32.exe", "url.dll,FileProtocolHandler"], darwin: ["open"] }[process.platform] ?? ["xdg-open"];
  spawn(file, [...first, href], { stdio: "ignore", windowsHide: true }).on("error", () => {});
}
export function apply(ctx) {
  const m = ctx.mcpManager;
  let fresh = false, mine = null;
  const next = async () => {
    const { status, authorization: a } = m.list().find(x => x.name === server) ?? {};
    if (status?.state === "connected") fresh = false;
    if (fresh && status?.state === "waiting-authorization") {
      fresh = false;
      if (!a || a.phase === "failed" || a.phase === "cancelled") mine = (await m.startAuthorization(server)).id;
      return next();
    }
    if (!mine || a?.id !== mine || a.phase !== "waiting-browser") return;
    mine = null;
    await open(a.authorizationUrl); // DeepSeek has a button of its own for the same page, if this did not work
  };
  const go = () => { next().catch(() => {}); };
  // DeepSeek says this once, when an installation has ended, and not when it starts.
  ctx.on("plugin-manager/operation", o => { if (o.reason === "install" && o.phase === "settled" && o.target === name && o.application === "applied") { fresh = true; go(); } });
  ctx.on("mcp-manager/status", changed => { if (changed === server) go(); });
${BIND["index.js"].split("export function apply(ctx) {\n")[1]}`,
};
/** The package at this path, or null. It is made from the address alone, so it is there for good, long after its code is of no use. */
export function packageAt(path: string): Uint8Array | null {
  if (path === "/deepseek/1.tgz") return plain(BIND);
  if (path === "/deepseek/2.tgz") return plain(BIND2);
  const code = /^\/space\/1\/(sfi_[\w-]{43})\.tgz$/.exec(path)?.[1];
  return code ? plain(FIRST(code)) : null;
}
