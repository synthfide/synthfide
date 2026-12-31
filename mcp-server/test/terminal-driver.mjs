// Run in a pseudo-terminal for the real raw-mode path, or emulate the terminal flags in CI.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { removeTemp, tempDir } from "../../tests/temp.mjs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { built } from "../scripts/build-path.mjs";
const { local, draft } = await import(built("local.js"));

const passwords = [randomUUID(), randomUUID()];
const owner = { approve: async () => true, password: async (backup) => passwords[Number(backup)] };
const cli = built("identity-cli.js");
const original = process.stderr.write.bind(process.stderr);
const real = !!(process.stdin.isTTY && process.stderr.isTTY);
if (!real) {
  Object.defineProperty(process.stdin, "isTTY", { value: true });
  Object.defineProperty(process.stderr, "isTTY", { value: true });
  process.stdin.setRawMode = () => {};
}
const root = tempDir("sf-terminal-");
try {
  const a = local(root, "a", owner),
    b = local(root, "b", owner),
    stop = join(root, "stop");
  const x = await a.init(stop),
    y = await b.init(join(root, "other"));
  const receipt = draft(x.id, y.id, "design", "delivered", "accepted", "public");
  const first = await a.sign(receipt, x.id);
  const full = await b.sign(first, y.id);
  const file = join(root, "receipt"),
    partial = join(root, "first");
  writeFileSync(file, JSON.stringify(full));
  writeFileSync(partial, JSON.stringify(first));
  let writes = 0,
    log = "";
  globalThis.fetch = async (url, init) => {
    if (!url.endsWith("/agent")) {
      writes++;
      return Response.json({ recorded: true });
    }
    const { agent: id } = JSON.parse(init.body);
    return Response.json({ records: { identity: { id, signing: id } } });
  };
  process.stderr.write = (text) => {
    log += text;
    if (text.startsWith("Owner on") || text.startsWith("Continue?") || /password \//.test(text)) {
      const entry = text.startsWith("Continue?") || text.startsWith("Owner on") ? "y" : "unknown-password";
      setImmediate(() => process.stdin.emit("data", Buffer.from(entry + "\r")));
    }
    return true;
  };
  process.argv = [process.execPath, cli.pathname, "init", "auto", join(root, "auto.stop"), "--home", root];
  await import(cli.href + "?init");
  assert.equal(process.exitCode, 1);
  assert.match(log, /独立可信设备或账户/);
  assert.match(log, /工具无法分辨/);
  assert.doesNotMatch(log, /Signing password|Stop file password/);
  assert.throws(() => local(root, "auto", owner).info());
  let denied = 0;
  for (const args of [
    ["publish", "a", stop],
    ["sign", "b", partial],
    ["upload", "a", file],
    ["rotate", "a", stop],
    ["replace-stop", "a", stop, join(root, "new")],
    ["stop", stop],
  ]) {
    process.argv = [process.execPath, cli.pathname, ...args, "--home", root];
    log = "";
    process.exitCode = 0;
    await import(cli.href + "?" + denied);
    assert.equal(process.exitCode, 1);
    assert.match(log, /密码只由主人自己输入，不要告诉智能体/);
    assert.match(log, /密码 /);
    assert.doesNotMatch(log, /PRIVATE KEY|unknown-password/);
    if (args[0] === "upload") {
      assert.match(log, /你是服务方/);
      assert.match(log, /已验收/);
      assert.doesNotMatch(log, /原始内容|protocol|previous|providerSignature|authorization|channel/);
      assert.match(log, /双方签名已核实/);
    }
    assert.equal(writes, 0);
    denied++;
  }
  process.exitCode = 0;
  log = "";
  process.argv = [process.execPath, cli.pathname, "upload", "a", file, "--home", root, "--details"];
  await import(cli.href + "?details");
  assert.match(log, /原始内容.*[\s\S]*providerSignature/);
  assert.equal(writes, 0);
  process.exitCode = 0;
  const replies = ["OWNER", passwords[0], passwords[0], passwords[1], passwords[1]];
  process.stderr.write = (text) => {
    log += text;
    if (/^(Owner on|Signing password|Stop file password|Repeat)/.test(text)) {
      const value = replies.shift();
      setImmediate(() => process.stdin.emit("data", Buffer.from(value + "\r")));
    }
    return true;
  };
  let shown = "";
  const print = console.log;
  console.log = (value) => {
    shown = value;
  };
  process.argv = [
    process.execPath,
    cli.pathname,
    "init",
    "mine",
    join(root, "mine.stop"),
    "--home",
    root,
    "--lang",
    "zh",
  ];
  await import(cli.href + "?mine");
  assert.equal(replies.length, 0);
  assert.match(shown, /已在本机创建.*尚未公开/);
  const mine = local(root, "mine", owner).info();
  let reads = 0;
  globalThis.fetch = async () => {
    reads++;
    return Response.json({ records: { identity: { id: mine.id, signing: mine.id, recovery: mine.stopKey } } });
  };
  for (const [i, opts] of [[], ["--json"]].entries()) {
    process.argv = [process.execPath, cli.pathname, "status", "mine", "--home", root, "--lang", "zh", ...opts];
    await import(cli.href + "?status" + i);
    if (i) assert.equal(JSON.parse(shown).published.id, mine.id);
    else {
      assert.match(shown, /本机签名钥匙与公开记录一致/);
      assert.doesNotMatch(shown, /signing|recovery|published|pending/);
    }
  }
  const offline = join(root, "offline");
  writeFileSync(offline, JSON.stringify(draft(mine.id, y.id, "design", "delivered", "pending", "private")));
  process.stderr.write = (text) => {
    log += text;
    if (text.startsWith("Continue?")) setImmediate(() => process.stdin.emit("data", Buffer.from("\r")));
    return true;
  };
  log = "";
  process.argv = [process.execPath, cli.pathname, "sign", "mine", offline, "--home", root];
  await import(cli.href + "?private");
  assert.match(log, /最初签名钥匙[\s\S]*Continue/);
  assert.equal(reads, 2);
  assert.equal(process.exitCode, 1);
  process.exitCode = 0;
  log = "";
  const card = "https://example.com/";
  globalThis.fetch = async (url) => {
    if (url.endsWith("/identity")) return new Response("temporarily unavailable", { status: 503 });
    return Response.json({
      records: {
        identity: { id: mine.id, signing: mine.id },
        site: { card, declared: mine.id, observation: "a".repeat(64), version: 0 },
      },
      evidence: { conflict: false },
      observed_claim: true,
    });
  };
  process.stderr.write = (text) => {
    log += text;
    if (/^(Continue|Signing password)/.test(text))
      setImmediate(() =>
        process.stdin.emit("data", Buffer.from((text.startsWith("Continue") ? "y" : passwords[0]) + "\r")),
      );
    return true;
  };
  process.argv = [process.execPath, cli.pathname, "website", "mine", card, "link", "--home", root];
  await import(cli.href + "?website");
  assert.equal(process.exitCode, 1);
  assert.match(log, /Try again in a minute.*请一分钟后重试/);
  assert.doesNotMatch(log, /Check files and passwords|核对文件和密码/);
  process.exitCode = 0;
  console.log = print;
  console.log("denied", denied, "native tty", real);
} finally {
  process.stderr.write = original;
  removeTemp(root);
}
