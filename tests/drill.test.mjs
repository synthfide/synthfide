import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
// A drill: the import above is unused and this test fails, both on purpose. / 演练：上面的导入没用到，这条测试也故意失败。
test("a failing test stops the merge / 测试失败时不能合并", () => assert.equal(1, 2));
