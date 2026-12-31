import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ESLint } from "eslint";
import { compare, retired } from "./check.mjs";
import { touched } from "./duplicates.mjs";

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

test("a new use of a retired file is caught, its replacement is accepted", () => {
  const list = JSON.parse(readFileSync(here("retired.json"), "utf8"));
  const names = (line) => retired("a.html", line, list).map((p) => p.message.split(" ")[0]);
  assert.deepEqual(names('<link rel="stylesheet" href="../assets/site.css?v=1">'), ["assets/site.css"]);
  assert.deepEqual(names('ver("mcp/mcp.css") + ver("mcp/mcp.js")'), ["mcp/mcp.css", "mcp/mcp.js"]);
  assert.deepEqual(names('<script src="/assets/records.js"></script>'), ["assets/records.js"]);
  assert.deepEqual(names('open("agents/agents.css")'), ["agents/agents.css"]);
  for (const line of [
    '<link href="/assets/dawn.css"><script src="/mcp/dawn.js"></script>',
    'import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";',
    'import { recent } from "./records.js";',
    'read(".cursor/mcp.json")',
  ])
    assert.deepEqual(names(line), [], line);
});

test("a copy counts as new only when this change wrote it", () => {
  const added = new Map([["a.ts", new Set([10, 11, 12, 13, 14, 15])]]);
  const side = (name, start, end) => ({ name, start, end });
  assert.equal(touched(side("a.ts", 9, 20), added), true);
  assert.equal(touched(side("a.ts", 14, 40), added), false);
  assert.equal(touched(side("b.ts", 9, 20), added), false);
});
