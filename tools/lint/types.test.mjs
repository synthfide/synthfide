import { test } from "node:test";
import assert from "node:assert/strict";
import { parse, run } from "./types.mjs";
import { compare } from "./compare.mjs";

const code = "one\ntwo\nthree";
const source = () => code;

test("both checkers' answers are read, with the file seen from the repository", () => {
  const [a] = parse("site/a.js(2,5): error TS2345: Wrong.", ".", source);
  assert.deepEqual([a.file, a.line, a.message], ["site/a.js", 2, "TS2345: Wrong."]);
  const [b] = parse('lib/b.py:3: error: "int" is wrong  [arg-type]\nlib/b.py:3: note: more', "mcp-score", source);
  assert.deepEqual([b.file, b.line, b.message], ["mcp-score/lib/b.py", 3, '"int" is wrong  [arg-type] more']);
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

test("the lines under a finding are part of it, so another cause is another place", () => {
  const says = (type) =>
    `a.js(1,1): error TS2769: No overload matches this call.\n  Argument of type '${type}' is not assignable.\n`;
  const known = { "a.js": parse(says("string"), ".", source).map((p) => p.key) };
  assert.equal(compare(parse(says("string"), ".", source), known).fresh.length, 0);
  const [p] = compare(parse(says("boolean"), ".", source), known).fresh;
  assert.match(p.message, /No overload.*'boolean'/);
  const notes = (type) => `b.py:1: error: Wrong protocol  [arg-type]\r\nb.py:1: note:     x: expected "${type}"\r\n`;
  const older = { "b.py": parse(notes("str"), ".", source).map((n) => n.key) };
  assert.equal(compare(parse(notes("str"), ".", source), older).fresh.length, 0);
  assert.equal(compare(parse(notes("bytes"), ".", source), older).fresh.length, 1);
});

test("a checker that did not check everything is an error, not an empty answer", async () => {
  assert.throws(() => parse("error TS6053: File 'site/a.js' not found.", ".", source), /TS6053/);
  assert.throws(() => parse("mypy: can't read file 'a.py'", ".", source), /can't read/);
  const ends = (how) => run(process.execPath, ["-e", `console.log("a.js(1,1): error TS1: x"); ${how}`], ".", [1]);
  assert.match(await ends("process.exitCode = 1"), /TS1/);
  await assert.rejects(ends("process.exitCode = 2"), /: 2/);
  // Windows has no signals: a process that was stopped ends there like any other. / Windows 没有信号。
  if (process.platform !== "win32")
    await assert.rejects(ends('process.kill(process.pid, "SIGKILL"); setInterval(() => {}, 99)'), /SIGKILL/);
});
