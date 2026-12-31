import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ESLint } from "eslint";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const eslint = new ESLint({ overrideConfigFile: here("eslint.config.mjs"), cwd: here("../..") });
const problems = async (code) =>
  (await eslint.lintText(code, { filePath: "sample.ts" }))[0].messages.map((m) => m.ruleId.split("/")[1]);

test("an error that disappears silently is caught", async () => {
  for (const code of [
    "try { go(); } catch {}",
    "try { go(); } catch (e) { /* fine */ }",
    "go().catch(() => {});",
    "go().catch(function () {});",
    "go().then(done, () => {});",
    "try { go(); } catch { /* ignore: x */ }",
  ])
    assert.deepEqual(await problems(code), ["handled-errors"], code);
});

test("an error that is logged, thrown or explained is accepted", async () => {
  for (const code of [
    "try { go(); } catch (e) { console.error(e); }",
    "try { go(); } catch (e) { throw new Error('go', { cause: e }); }",
    "try { go(); } catch { /* ignore: the address is optional */ }",
    "go().catch(() => { // ignore: counting never breaks an answer\n});",
    "go().catch(() => null);",
  ])
    assert.deepEqual(await problems(code), [], code);
});

test("an unused import is caught, a used one is accepted", async () => {
  assert.deepEqual(await problems('import { a } from "./a.js";'), ["no-unused-vars"]);
  assert.deepEqual(await problems('import { a } from "./a.js";\na();'), []);
});

test("Python: a broad except that only passes needs a reason", () => {
  const dir = mkdtempSync(join(tmpdir(), "lint-"));
  try {
    const run = (body) => {
      const file = join(dir, "sample.py");
      writeFileSync(file, body);
      return spawnSync(process.platform === "win32" ? "python" : "python3", [here("handled_errors.py"), file]).status;
    };
    const block = (kind, end) => `for x in y:\n    try:\n        go()\n    except${kind}:\n        ${end}\n`;
    for (const kind of ["", " Exception", " BaseException", " (ValueError, Exception)"])
      for (const end of ["pass", "continue", "pass  # fine"]) assert.equal(run(block(kind, end)), 1, kind + end);
    assert.equal(run(block(" Exception", "pass  # ignore: already closed")), 0);
    assert.equal(run(block(" ValueError", "pass")), 0);
    assert.equal(run(block(" Exception as e", "print(type(e).__name__)")), 0);
  } finally {
    rmSync(dir, { recursive: true });
  }
});
