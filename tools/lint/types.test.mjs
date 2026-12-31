import { test } from "node:test";
import assert from "node:assert/strict";
import { parse } from "./types.mjs";
import { compare } from "./compare.mjs";

const code = "one\ntwo\nthree";
const source = () => code;

test("both checkers' answers are read, with the file seen from the repository", () => {
  const [a] = parse("site/a.js(2,5): error TS2345: Wrong.", ".", source);
  assert.deepEqual([a.file, a.line, a.message], ["site/a.js", 2, "TS2345: Wrong."]);
  const [b] = parse('lib/b.py:3: error: "int" is wrong  [arg-type]\nlib/b.py:3: note: more', "mcp-score", source);
  assert.deepEqual([b.file, b.line, b.message], ["mcp-score/lib/b.py", 3, '"int" is wrong  [arg-type]']);
});

test("an element found on the page may be of any kind, our own objects may not", () => {
  const says = (type) => `a.js(1,1): error TS2339: Property 'value' does not exist on type '${type}'.`;
  for (const type of ["Element", "HTMLElement", "Element | {}", "EventTarget"])
    assert.equal(parse(says(type), ".", source).length, 0, type);
  assert.equal(parse(says("{ score: number; }"), ".", source).length, 1);
});

test("a known place that only moved is not new, the same mistake on another line is", () => {
  const at = (line, text) => parse(`a.js(${line},1): error TS1: Wrong.`, ".", () => text);
  const known = { "a.js": at(2, "one\ntwo").map((p) => p.key) };
  assert.equal(compare(at(3, "zero\none\n  two"), known).fresh.length, 0);
  assert.equal(compare(at(1, "one\ntwo"), known).fresh.length, 1);
});
