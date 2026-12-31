import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ESLint } from "eslint";
import { loads, retired } from "./check.mjs";
import { compare } from "./compare.mjs";
import { published, tags, unused, wrong } from "./page-code.mjs";
import { LARGE, SLACK, grown, lower } from "./sizes.mjs";
import { addedLines, touched } from "./duplicates.mjs";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const eslint = new ESLint({ overrideConfigFile: here("eslint.config.mjs"), cwd: here("../..") });
const problems = async (code) =>
  (await eslint.lintText(code, { filePath: "sample.ts" }))[0].messages.map((m) => m.ruleId.split("/")[1]);

const CLEAR = [
  "已关闭",
  "连接已经关闭",
  "already closed",
  "the address is optional",
  "图片加载失败时保留默认占位图",
  "falls back to the placeholder image",
];
const UNCLEAR = [
  "",
  "x",
  "....",
  "a  b",
  "x          ",
  "无",
  "todo",
  "todo: say why",
  "待补充",
  "待补充原因",
  "待补充说明",
  "以后再处理",
  "待处理",
  "占位符",
  "placeholder",
];

test("an error that disappears silently is caught", async () => {
  for (const code of [
    "try { go(); } catch {}",
    "try { go(); } catch (e) { /* fine */ }",
    "function f() { try { go(); } catch { return; } }\nf();",
    "function f() { try { go(); } catch { return null; } }\nf();",
    "for (const x of y) { try { go(x); } catch { continue; } }",
    "go().catch(() => {});",
    'go()["catch"](() => {});',
    "go().catch(() => null);",
    "go().catch(() => undefined);",
    "go().catch(() => ({}));",
    "go().catch(function () {});",
    "go().then(done, () => {});",
    ...UNCLEAR.map((r) => `try { go(); } catch { /* ignore: ${r} */ }`),
    "go().catch(() => void 0);",
    "go().catch((e) => void e);",
    "go().catch((e) => { void e; });",
    "try { go(); } catch (e) { void e; }",
    "try { go(); } catch { /* eslint-ignore: unrelated text */ }",
    "try { /* ignore: said in the wrong place */ go(); } catch {}",
    "go().catch(() => {});\n// ignore: said on another line",
    "go().catch(() => {}); stop(); // ignore: said about something else",
  ])
    assert.deepEqual(await problems(code), ["handled-errors"], code);
});

test("an error that is logged, thrown, answered or explained is accepted", async () => {
  for (const code of [
    "try { go(); } catch (e) { console.error(e); }",
    "try { go(); } catch (e) { throw new Error('go', { cause: e }); }",
    "go().catch(() => 'unavailable');",
    ...CLEAR.map((r) => `try { go(); } catch { /* ignore: ${r} */ }`),
    "go().catch((e) => void console.error(e));",
    "go().catch((e) => void logger?.error(e));",
    "go().catch(() => { // ignore: counting never breaks an answer\n});",
    "go().catch(() => null /* ignore: 没有也能继续 */);",
    "export const leave = () => go().catch(() => {}); // ignore: nothing is left to let go",
    "try { go(); } catch {} // ignore: nothing is left to let go",
  ])
    assert.deepEqual(await problems(code), [], code);
});

test("an unused import is caught, a used one is accepted", async () => {
  assert.deepEqual(await problems('import { a } from "./a.js";'), ["no-unused-vars"]);
  assert.deepEqual(await problems('import { a } from "./a.js";\na();'), []);
});

test("Python: an except that drops the error needs a reason", () => {
  const dir = mkdtempSync(join(tmpdir(), "lint-"));
  try {
    const file = join(dir, "sample.py");
    const count = (kind, end) => {
      writeFileSync(
        file,
        `def f(y):\n    for x in y:\n        try:\n            go()\n        except${kind}:\n            ${end}\n`,
      );
      const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
      const r = spawnSync(python, [here("handled_errors.py"), file], { encoding: "utf8" });
      assert.equal(r.status, 0, r.stderr);
      return r.stdout.split("\n").filter(Boolean).length;
    };
    for (const kind of ["", " Exception", " ValueError", " (ValueError, OSError)"])
      for (const end of [
        "pass",
        "continue",
        "return",
        "return None",
        "return []",
        "pass  # fine",
        ...UNCLEAR.map((r) => "pass  # ignore: " + r),
      ])
        assert.equal(count(kind, end), 1, kind + end);
    for (const end of [
      ...CLEAR.map((r) => "pass  # ignore: " + r),
      "return None  # ignore: 连接已关闭",
      "print('failed')",
      "raise",
      "return 'unavailable'",
    ])
      assert.equal(count(" Exception", end), 0, end);
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test("the same code in another function is another place, on another line the same place", async () => {
  const key = async (code) =>
    (await eslint.lintText(code, { filePath: "sample.ts" }))[0].messages[0].message.slice(-13);
  const drop = "go().catch(() => null);";
  const [a, b, lower, method, load, save] = await Promise.all(
    [
      `export function a() { ${drop} }`,
      `export function b() { ${drop} }`,
      `\n\nexport function a() {\n  ${drop} }`,
      `export class A { a() { ${drop} } }`,
      `load.addEventListener("click", () => { ${drop} });`,
      `save.addEventListener("click", () => { ${drop} });`,
    ].map(key),
  );
  assert.equal(a, lower);
  assert.equal(new Set([a, b, method, load, save]).size, 5);
});

test("a new problem never takes the room of an older one", () => {
  const known = { "a.ts": ["old1", "old1", "old2"] };
  const at = (...keys) => keys.map((key) => ({ file: "a.ts", key }));
  assert.deepEqual(compare(at("old1", "old1", "old2"), known).fresh, []);
  assert.deepEqual(compare(at("old1", "old2", "new"), known).fresh, at("new"));
  assert.deepEqual(compare(at("old1", "old1", "old1"), known).fresh, at("old1"));
  assert.deepEqual(compare([{ file: "b.ts", key: "old2" }], known).fresh.length, 1);
  assert.deepEqual(compare(at("old2"), known).still, { "a.ts": ["old2"] });
});

test("a new use of a retired file is caught, other files are accepted", () => {
  const list = JSON.parse(readFileSync(here("retired.json"), "utf8"));
  const names = (file, line) => retired(file, line, list).map((p) => p.message.split(" ")[0]);
  for (const [file, line, ...old] of [
    ["a.html", '<link rel="stylesheet" href="../assets/site.css?v=1">', "assets/site.css"],
    ["a.html", '<link href="https://synthfide.com/assets/site.css#x">', "assets/site.css"],
    ["a.py", 'ver("mcp/mcp.css") + ver("mcp/mcp.js")', "mcp/mcp.css", "mcp/mcp.js"],
    ["a.py", 'read("mcp-score", "static", "mcp.js")', "mcp/mcp.js"],
    ["a.py", 'ROOT / "assets" / "records.js"', "assets/records.js"],
    ["a.py", '["assets/site.css", "assets/dawn.css"]', "assets/site.css"],
    ["a.py", 'os.path.join(HERE, "agents.css")', "agents/agents.css"],
    ["a.py", '<script src="../mcp.js"></script>', "mcp/mcp.js"],
    ["assets/new.js", 'import "./records.js";', "assets/records.js"],
    ["new.js", 'import "/assets/./records.js";', "assets/records.js"],
    ["site/new.js", 'import "../assets/records.js";', "assets/records.js"],
    ["agents/new.css", "@import url(agents.css);", "agents/agents.css"],
    ["src/page.tsx", '<script src="/assets/records.js" />', "assets/records.js"],
  ]) {
    assert.ok(loads(file), file);
    assert.deepEqual(names(file, line), old, `${file}: ${line}`);
  }
  for (const [file, line] of [
    ["a.html", '<link href="/assets/dawn.css"><script src="/mcp/dawn.js"></script>'],
    ["a.html", '<link href="/docs/site.css">'],
    ["a.ts", 'import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";'],
    ["mcp-server/src/a.ts", 'import { recent } from "./records.js";'],
    ["assets/new.js", 'import "/records.js";'],
    ["new.js", 'import "//assets/./records.js";'],
    ["mcp-server/src/a.ts", 'import { start } from "./mcp.js";'],
    ["a.tsx", 'import "./mcp.jsx";'],
    ["a.js", 'fetch("/assets/records.json")'],
    ["a.js", 'read(".cursor/mcp.json")'],
  ])
    assert.deepEqual(names(file, line), [], `${file}: ${line}`);
});

test("the lines a change added are found in every file, whatever its name", () => {
  const dir = mkdtempSync(join(tmpdir(), "added-"));
  const git = (...args) =>
    execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args], { cwd: dir });
  try {
    git("init", "-q");
    writeFileSync(join(dir, "a.ts"), "1\n2\n3\n");
    git("add", ".");
    git("commit", "-qm", "a");
    writeFileSync(join(dir, "a.ts"), "1\nnew\n2\n3\n");
    writeFileSync(join(dir, "测 试.ts"), "1\n2\n");
    git("add", ".");
    git("commit", "-qm", "b");
    const added = addedLines("HEAD^1", dir);
    assert.deepEqual([...added.get("a.ts")], [2]);
    assert.deepEqual([...added.get("测 试.ts")], [1, 2]);
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test("a copy counts as new only when this change wrote it", () => {
  const added = new Map([["a.ts", new Set([10, 11, 12, 13, 14, 15])]]);
  const side = (name, start, end) => ({ name, start, end });
  assert.equal(touched(side("a.ts", 9, 20), added), true);
  assert.equal(touched(side("a.ts", 14, 40), added), false);
  assert.equal(touched(side("b.ts", 9, 20), added), false);
});

test("only claim.ts makes a VerifiedOwner, and nobody casts to one", async () => {
  const rules = async (file, code) =>
    (await eslint.lintText(code, { filePath: here(`../../mcp-server/src/${file}`) }))[0].messages.map((m) => m.ruleId);
  const make =
    'import { VerifiedOwner } from "./verified-owner.js";\nexport const o = VerifiedOwner.ofDomain("a.com", "");';
  const cast =
    'import type { VerifiedOwner } from "./verified-owner.js";\nexport const o = (x: unknown) => x as VerifiedOwner;';
  const use =
    'import type { VerifiedOwner } from "./verified-owner.js";\nexport const o = (x: VerifiedOwner) => x.label;';
  assert.deepEqual(await rules("worker.ts", make), ["ts/no-restricted-imports"]);
  assert.deepEqual(await rules("claim.ts", make), []);
  assert.deepEqual(await rules("worker.ts", cast), ["no-restricted-syntax"]);
  assert.deepEqual(await rules("claim.ts", cast), ["no-restricted-syntax"]);
  assert.deepEqual(await rules("worker.ts", use), []);
});

const PAGE = "mcp-server/rooms/page/room.js";
const inPage = async (code, filePath = PAGE) => {
  const [result] = await eslint.lintText(code, { filePath });
  assert.ok(result && !result.messages.some((m) => m.fatal || !m.ruleId), `${filePath} is not checked: ${code}`);
  return result.messages.filter((m) => m.ruleId === "page/browser-only").length;
};

test("browser code cannot load or use server code", async () => {
  for (const code of [
    'import { live } from "../live.js"; live();',
    'export { live } from "../live.js";',
    'export * from "../live.js";',
    'await import("../live.js");',
    "await import(`../live.js`);",
    "await import(name);",
    'import fs from "node:fs"; fs();',
    'import { z } from "zod"; z();',
    'import "https://example.com/a.js";',
    'import "..";',
    'require("../ships.js");',
    'require("crypto");',
    "require();",
    'new Worker("../live.js");',
    "new Worker();",
    'importScripts("../ships.js");',
    'globalThis.importScripts("../ships.js");',
    'await script("../live.js");',
    'await script("../live.js?v=2");',
    "node.src = `../live.js`;",
    "node.src = `../live.js?v=${v}`;",
    'node.src = "../live.js?v=" + v;',
    'const s = document.createElement("script"); s.src = "https://example.com/sdk";',
    'const s = document.createElement("script"); s.setAttribute("src", "https://example.com/sdk");',
    'el("script", { src: "https://example.com/sdk" });',
    "const { process } = globalThis;",
    "const { Buffer: b } = window;",
    'import "/space/search.js";',
    'node.src = "/other/live.js";',
    'node.setAttribute("src", "/other/live.js?v=2");',
    'el("script", { src: "https://example.com/a.js" });',
    'import "./no-such-file.js";',
    "use(process.env.SECRET);",
    "use(globalThis.process.env.SECRET);",
    "use(Buffer.from(x));",
  ])
    for (const file of [PAGE, "mcp-server/owner/page/app.txt", "assets/records.js"])
      assert.equal(await inPage(code, file), 1, `${file}: ${code}`);
});

test("browser code can load what is next to it, and the server can use a page's rules", async () => {
  for (const code of [
    "const process = 1; use(process);",
    'el("a", { href: "https://example.com/x.js" });',
    'fetch("../help.txt");',
    'say("process, Buffer");',
    'img.src = "/v2/map1.webp";',
    'const i = document.createElement("img"); i.src = "https://example.com/picture";',
    'import "./search.js";',
    'import "/assets/search.js?v=2";',
    'node.src = "search.js";',
    'node.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";',
  ])
    assert.equal(await inPage(code, "assets/records.js"), 0, code);
  assert.equal(await inPage('import "./page/rules.js";', "mcp-server/rooms/craft.ts"), 0);
  const exists = (f) => f.replaceAll("\\", "/") === "mcp-server/owner/page/card.txt";
  const from = (ref) => wrong("mcp-server/owner/page/app.txt", ref, { packages: true, exists });
  assert.equal(from("/card.js"), null);
  for (const ref of ["/worker.js", "/other/card.js", "/../card.js/..", "./sub/../../card.js"])
    assert.ok(from(ref), ref);
});

test("a page's HTML loads only scripts next to it", () => {
  const options = { exists: (f) => /page[\\/](room\.js|intro\.txt)$/.test(f) };
  const at = (html) => tags("mcp-server/rooms/page/index.html", html, options).map((p) => p.line);
  for (const fine of [
    '<script src="room.js" defer></script><script type="module" src="/space/intro.js"></script>',
    '<!-- <script src="../live.js"></script> -->',
    '<script src="room.js" data-src="../live.js"></script>',
    '<script type="application/ld+json">{"a":1}</script>',
  ])
    assert.deepEqual(at(fine), [], fine);
  for (const bad of [
    '<script src="../live.js"></script>',
    "<script defer src=../live.js></script>",
    '<script\n src="../live.js"></script>',
    '<script src="https://example.com/a.js"></script>',
    '<script src="/other/room.js"></script>',
    "<script>use(process.env.SECRET);</script>",
    "<script><!--\\nuse(process.env.SECRET)\\n//--></script>",
    '<script type="module">import "../live.js";</script>',
  ])
    assert.deepEqual(at(`<p>\n${bad}`), [2], bad);
});

test("a server file in a published folder is caught", () => {
  const caught = (...files) => published(files).map((p) => p.file);
  const bad = ["live.ts", "worker.mjs", "schema.sql", ".env", "notes.md", "plans.json", "wrangler.toml"];
  for (const f of bad) assert.equal(caught(`mcp-server/rooms/page/${f}`).length, 1, f);
  assert.equal(caught("mcp-server/owner/pictures/keys.json").length, 1);
  assert.deepEqual(
    caught(
      "mcp-server/rooms/page/room.js",
      "mcp-server/rooms/page/package.json",
      "mcp-server/rooms/live.ts",
      "docs/page/a.ts",
    ),
    [],
  );
});

test("a script that no page loads is caught, even when the server uses it", () => {
  const texts = {
    "mcp-server/rooms/page/index.html":
      '<script src="early.js" data-files="room.css room.js"></script><!-- <script src="old.js"></script> -->',
    "mcp-server/rooms/page/early.js":
      "script('https://challenges.cloudflare.com/turnstile/v0/api.js'); script(`https://${host}/api.js`); use(api.js); say(`${v /* api.js */}`)",
    "mcp-server/rooms/page/room.js":
      "script('hull.js'); script('app(1).js'); // import './noted.js'\n/* script('noted.js') */",
    "mcp-server/rooms/page/noted.js": "",
    "mcp-server/rooms/page/api.js": "",
    "mcp-server/rooms/page/hull.js": "",
    "mcp-server/rooms/page/app(1).js": "",
    "mcp-server/rooms/page/friends.js": "",
    "mcp-server/rooms/page/old.js": "script('older.js')",
    "mcp-server/rooms/page/older.js": "script('old.js')",
    "mcp-server/rooms/page/save.js": "module.exports = (db, data) => db.put('record', data) // save.js",
    "mcp-server/rooms/craft.ts": 'import save from "./page/save.js";',
    "mcp-server/owner/space.mjs": `html.replace("</body>", '<script src="friends.js?v=2"></script></body>') // '<script src="save.js"></script>'`,
  };
  assert.deepEqual(
    unused(Object.keys(texts), (f) => texts[f]).map((p) => p.file.split("/").pop()),
    ["noted.js", "api.js", "old.js", "older.js", "save.js"],
  );
  const added = (src, quote = "'") =>
    tags("mcp-server/owner/space.mjs", `send(${quote}<script src="${src}"></script>${quote})`, {
      exists: (f) => /page.friends\.js$/.test(f),
    });
  assert.equal(added("friends.js?v=2").length + added("account.js").length, 0);
  assert.equal(added("https://example.com/a.js").length, 1);
  assert.equal(added("friends.js?v=${v}", "`").length, 0);
  assert.equal(added("../server.js?v=${v}", "`").length, 1);
  assert.equal(added("../server.js?v=${on ? `a${v}` : 'b'}", "`").length, 1);
  assert.equal(added("friends.js\">', '<script src=\"../server.js").length, 1);
});

const inHot = async (code, filePath = "sample.hot.js") =>
  (await eslint.lintText(code, { filePath }))[0].messages.filter((m) => m.ruleId === "hot/no-allocation").length;

test("code that runs for every picture takes no new memory", async () => {
  for (const line of [
    "return { x: a };",
    "return [a];",
    "return new Map();",
    "return () => a;",
    "function inner() {} inner();",
    "f(...a);",
    "const [x, y] = a; f(x, y);",
    "return `${a} px`;",
    "return a + 'px';",
    "a += 'px'; f(a);",
    "return /x/;",
    "return a.map(f);",
    "return a['slice'](1);",
    "return Object.keys(a);",
    "return Array(3);",
    "return class {};",
    "for (const [k] of a) f(k);",
  ])
    assert.ok((await inHot(`export function step(a) { ${line} }`)) > 0, line);
  assert.equal(await inHot("export function step(...all) { f(all); }"), 1);
  assert.equal(await inHot("export async function step(a) { await a; }"), 1);
  assert.equal(await inHot("class A { spot = []; }\nf(A);"), 1, "made again with every A");
  assert.equal(await inHot("export const step = (a: number) => ({ a });", "sample.hot.ts"), 1);
});

test("what is made once, or never takes memory, is let through", async () => {
  for (const code of [
    "const spot = { x: 0 }, list = [1, 2], seen = new Map();\nexport function step(a) { spot.x = a + list[0]; seen.set(a, 1); return spot; }",
    // the page's own scripts are written this way / 网页脚本就是这样写的
    "var WALK = (() => { const spot = { x: 0 }; function step(a) { spot.x += a; return spot; } return { step }; })();\nf(WALK);",
    "export function step(a) { if (a < 0) throw new Error(`no ${a}`); return a; }",
    "export function step(o) { const { x, y } = o; for (let i = 0; i < 3; i++) o.sum += x * y; for (const v of o.list) o.sum += v; }",
    "export function step(m, k) { return m.get(k) ?? Math.max(1, k); }",
  ])
    assert.equal(await inHot(code), 0, code);
  assert.equal(await inHot("export const f = () => [1];", "sample.js"), 0, "other files stay as they are");
});

test("a large file may get smaller, not larger", () => {
  const said = (bytes, was, file = "a/old.ts") =>
    grown([file], () => bytes, was ? { [file]: was } : {}).map(
      (p) => /grew|smaller|the most|why/.exec(p.message)[0],
    )[0];
  const at = (bytes, least = bytes, why) => ({ bytes, least, why });
  const big = LARGE + 100;
  assert.equal(said(LARGE), undefined);
  assert.equal(said(LARGE + 1), "the most");
  assert.equal(said(9 * LARGE, null, "a/test/big.test.ts"), undefined);
  assert.equal(said(big, at(big)), undefined);
  assert.equal(said(big + SLACK, at(big)), undefined, "a small fix");
  assert.equal(said(big + SLACK + 1, at(big)), "grew", "all small fixes together");
  assert.equal(said(big + 5 * SLACK, at(big + 5 * SLACK)), undefined);
  assert.equal(said(big + 3 * SLACK, at(big + 5 * SLACK)), "smaller", "so it cannot grow back unseen");
  assert.equal(said(big + 1, at(big + 1, big)), "why");
  assert.equal(said(big + 1, at(big + 1, big, "Fixes lost materials after a reconnect")), undefined);
});

test("the list of large files is only ever brought down by itself", () => {
  const sizes = { "a/old.ts": LARGE + 10, "a/fine.ts": LARGE };
  const after = (bytes, least, why) =>
    lower(Object.keys(sizes), (f) => sizes[f], {
      "a/old.ts": { bytes, least, why },
      "a/fine.ts": { bytes: LARGE + 5, least: LARGE + 5 },
      "a/gone.ts": { bytes: LARGE + 5, least: LARGE + 5 },
    });
  const now = { bytes: LARGE + 10, least: LARGE + 10 };
  assert.deepEqual(after(LARGE + 50, LARGE + 50), { "a/old.ts": now });
  assert.deepEqual(after(LARGE + 50, LARGE + 5, "a fix"), { "a/old.ts": { ...now, least: LARGE + 5, why: "a fix" } });
  assert.equal(after(LARGE + 1, LARGE + 1)["a/old.ts"].bytes, LARGE + 1);
});
