import assert from "node:assert/strict";
import { test } from "node:test";
import { map } from "./map.mjs";

const text = "## Agents: `agents/`\n\n| Look up | `a.py` `b.py` |\n\n## Rest\n\n| Site | `site/` `x/y.py` |\n";
const files = ["agents/a.py", "agents/b.py", "agents/deep/c.py", "agents/data.json", "site/index.html", "x/y.py"];
const keys = (list, maps = { "map.md": text }) => map(maps, list).map((p) => `${p.file}:${p.line} ${p.key}`);

test("a map that names every code file of its folders is accepted, whatever its line endings", () => {
  assert.deepEqual(keys(files), []);
  assert.deepEqual(keys(files, { "map.md": text.replaceAll("\n", "\r\n") }), []);
});

test("a new file that is not on the map is named", () => {
  assert.deepEqual(keys([...files, "agents/new.py"]), ["map.md:1 agents/new.py"]);
});

test("a name whose file is gone is named", () => {
  assert.deepEqual(keys(files.slice(1)), ["map.md:3 agents/a.py"]);
  assert.deepEqual(keys(files.slice(0, -1)), ["map.md:7 x/y.py"]);
});

test("a section taken off the map leaves its files missing", () => {
  assert.deepEqual(keys(files, { "map.md": "## Rest\n" }), ["map.md:1 agents/a.py", "map.md:1 agents/b.py"]);
});

test("a file is on either map, in a table, and is asked for once", () => {
  const list = [...files, "agents/new.py"];
  const other = (words) => ({ "map.md": text, "laid.md": `## Keys: \`agents/\`\n\n${words}\n` });
  assert.deepEqual(keys(list, other("| Keys | `new.py` |")), []);
  assert.deepEqual(keys(list, other("See `new.py`.")), ["laid.md:1 agents/new.py"]);
});
