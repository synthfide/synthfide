import test from "node:test";
import assert from "node:assert/strict";
import { comment, findings, main, MARK, recent } from "./check-changes.mjs";

const change = (filename, patch, more = {}) => ({
  filename,
  patch,
  status: "modified",
  additions: 1,
  deletions: 1,
  ...more,
});
const said = (...files) =>
  findings(files)
    .map((f) => f.what)
    .join("\n");

test("an ordinary change says nothing", () => {
  assert.deepEqual(
    findings([change("mcp-server/src/reach.ts", "+const a = 1;"), change("README.md", "+eslint-disable")]),
    [],
  );
  assert.deepEqual(findings([change("tests/a.test.mjs", '+test("more", () => {});', { deletions: 0 })]), []);
});

test("rules, older places, formatting and workflows are named", () => {
  assert.match(said(change("tools/lint/eslint.config.mjs", "+x")), /检查规则/);
  assert.match(said(change("tools/lint/known-types.json", "+x")), /旧清单/);
  assert.match(said(change("mcp-server/known-lint.json", "+x")), /旧清单/);
  assert.match(said(change("mcp-server/large-files.json", "+x")), /旧清单/);
  assert.match(said(change(".prettierignore", "+x")), /格式/);
  assert.match(said(change(".github/workflows/test.yml", "+x")), /检查流程/);
  assert.match(said(change("mcp-server/tsconfig.json", "+x")), /设置/);
  assert.match(said(change("mcp-server/scripts/check_privacy.py", "+x")), /设置/);
});

test("a workflow moved out of its folder is still named", () => {
  const moved = { status: "renamed", previous_filename: ".github/workflows/lint.yml", additions: 0, deletions: 0 };
  assert.match(said(change("old/lint.yml", undefined, moved)), /检查流程/);
});

test("fewer tests, a removed file and a skipped test are named", () => {
  assert.match(
    said(
      change("agents/tests/test_a.py", "-    def test_one(self):\n-    def test_two(self):\n+    def test_two(self):"),
    ),
    /少了 1 条/,
  );
  assert.match(said(change("tests/a.test.mjs", "-x", { status: "removed" })), /删掉了测试文件/);
  for (const line of [
    'it.skip("a", f);',
    'test("a", { skip: true }, f);',
    "@unittest.skip('later')",
    "self.skipTest('x')",
    'it.skipIf(x)("a", f);',
  ])
    assert.match(said(change("mcp-server/test/a.test.ts", `+${line}`)), /跳过测试/, line);
});

test("a changed expectation, its data and the test command are named", () => {
  const softer = "-  assert.ok(score >= 90);\n+  assert.ok(score >= 10);";
  assert.match(said(change("tests/a.test.mjs", softer)), /原有的 1 行/);
  assert.match(said(change("mcp-score/tests/golden/a.json", '-{"score": 90}\n+{"score": 10}')), /原有的 1 行/);
  assert.match(said(change("mcp-server/package.json", '-    "test": "vitest run"\n+    "test": "exit 0"')), /测试命令/);
  const inside = "   assert.ok(\n-    score >= 90,\n+    score >= 10,\n   );"; // only a line inside the call / 只改了中间一行
  assert.match(said(change("tests/a.test.mjs", inside)), /原有的 1 行/);
  assert.match(said(change("tests/expected.yml", "-score: 90\n+score: 10")), /原有的 1 行/);
  assert.match(
    said(change("package.json", '-{"scripts":{"test":"vitest run"}}\n+{"scripts":{"test":"exit 0"}}')),
    /测试命令/,
  );
  assert.match(said(change("package.json", '   "test":\n-    "vitest run"\n+    "exit 0"')), /测试命令/);
  assert.match(said(change("package.json", '-  "ci": "1.0.0 || npm test"\n+  "ci": "1.0.0 || exit 0"')), /测试命令/);
  assert.deepEqual(findings([change("mcp-server/package.json", '-    "zod": "4.0.0"\n+    "zod": "4.0.1"')]), []);
});

test("rules and lists come before the rest", () => {
  const many = Array.from({ length: 60 }, (_, i) => change(`tests/${i}.test.mjs`, "+it.skip()"));
  assert.match(comment(findings([...many, change("tools/lint/known.json", "+x")])), /known\.json.*旧清单/);
});

test("a rule switched off and a failure let through are named", () => {
  for (const line of [
    "// eslint-disable-next-line",
    "import os  # noqa: F401",
    "x = 1  # type: ignore",
    "// @ts-expect-error",
    "// prettier-ignore",
  ])
    assert.match(said(change("mcp-server/src/a.ts", `+${line}`)), /关掉了规则/, line);
  assert.match(said(change(".github/workflows/a.yml", "+        continue-on-error: true")), /失败也放行/);
  assert.match(said(change("deploy/a.sh", "+npm test || true")), /失败也放行/);
});

test("a change too large to read is not passed over", () => {
  assert.match(said(change("mcp-server/src/a.ts", undefined, { additions: 9000 })), /读不到/);
});

test("the comment keeps a file name as text and stays short", () => {
  const text = comment([{ file: "a`|<b>\n@x.ts", what: "w" }]);
  assert.ok(text.startsWith(MARK));
  assert.ok(text.includes("| `a???b??@x.ts` | w |"));
  assert.match(comment(Array(50).fill({ file: "a", what: "w" })), /另有 10 处/);
  assert.match(comment([]), /没有改动检查本身/);
});

test("open pull requests and those merged within the hour are looked at", () => {
  const now = Date.parse("2026-01-02T12:00:00Z");
  const closed = [
    { number: 3, merged_at: "2026-01-02T11:30:00Z" },
    { number: 2, merged_at: "2026-01-02T10:30:00Z" },
    { number: 1, merged_at: null },
  ];
  assert.deepEqual(recent([{ number: 4 }], closed, now), [4, 3]);
});

test("a merge on the second page is looked at, and older pages are not read", async (t) => {
  const at = (minutes) => new Date(Date.now() - minutes * 60_000).toISOString();
  const page = (from, minutes) =>
    Array.from({ length: 100 }, (_, i) => ({ number: from + i, updated_at: at(minutes) }));
  const second = [{ number: 7, updated_at: at(5), merged_at: at(5) }, ...page(300, 90).slice(1)];
  const read = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    const path = String(url).split("/repos/a/b/")[1];
    read.push(path);
    const closed = path.startsWith("pulls?state=closed");
    return Response.json(closed ? [page(100, 1), second][Number(path.at(-1)) - 1] : []);
  });
  t.mock.method(console, "log", () => {});
  Object.assign(process.env, { GITHUB_REPOSITORY: "a/b", GITHUB_TOKEN: "x" });
  await main();
  assert.ok(read.some((p) => p.startsWith("pulls/7/files")));
  assert.equal(read.filter((p) => p.startsWith("pulls?state=closed")).length, 2);
});
