import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ESLint } from "eslint";
import { compare } from "./check.mjs";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const eslint = new ESLint({ overrideConfigFile: here("eslint.config.mjs"), cwd: here("../..") });
const problems = async (code) =>
  (await eslint.lintText(code, { filePath: "sample.ts" }))[0].messages.map((m) => m.ruleId.split("/")[1]);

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
    "try { go(); } catch { /* ignore: x */ }",
    "try { go(); } catch { // ignore: x          \n}",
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
    "try { go(); } catch { /* ignore: the address is optional */ }",
    "try { go(); } catch { /* ignore: 连接已关闭 */ }",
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
      for (const end of ["pass", "continue", "return", "return None", "return []", "pass  # fine", "pass  # ignore: x"])
        assert.equal(count(kind, end), 1, kind + end);
    for (const end of [
      "pass  # ignore: already closed",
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

test("a new problem never takes the room of an older one", () => {
  const known = { "a.ts": ["old1", "old1", "old2"] };
  const at = (...keys) => keys.map((key) => ({ file: "a.ts", key }));
  assert.deepEqual(compare(at("old1", "old1", "old2"), known).fresh, []);
  assert.deepEqual(compare(at("old1", "old2", "new"), known).fresh, at("new"));
  assert.deepEqual(compare(at("old1", "old1", "old1"), known).fresh, at("old1"));
  assert.deepEqual(compare([{ file: "b.ts", key: "old2" }], known).fresh.length, 1);
  assert.deepEqual(compare(at("old2"), known).still, { "a.ts": ["old2"] });
});
