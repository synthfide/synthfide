import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../mcp-score/archive.html", import.meta.url), "utf8");

async function open(rows, allowCopy = true) {
  const elements = Object.fromEntries([...page.matchAll(/id="(\w+)"/g)].map(m => [m[1], {}]));
  const options = [];
  const day = elements.day;
  day.add = option => {
    options.push(option);
    day.value ??= option.value;
  };
  Object.defineProperty(day, "selectedOptions", { get: () => options.filter(o => o.value === day.value) });
  const document = { getElementById: id => elements[id] };
  const navigator = allowCopy ? { clipboard: { writeText: text => { elements.clip = text; } } } : {};
  const fetch = async url => {
    assert.equal(url, "chain.jsonl");
    return { text: () => rows.map(row => JSON.stringify(row)).join("\n") };
  };
  class Option {
    constructor(name, value) { this.value = value; this.dataset = {}; }
  }
  await runInNewContext(page.match(/<script>([\s\S]+?)<\/script>/)[1], { document, navigator, fetch, Option });
  return elements;
}

test("copy the selected UTC day and show only the relevant signing links", async () => {
  const e = await open([{ date: "2026-12-17" }, { date: "2026-12-18", key_sha256: "a".repeat(64) }]);
  assert.equal(e.sig.hidden, false);
  assert.equal(e.sig.href, "2026-12-18.json.sig");
  assert.equal(e.ots.href, "2026-12-18.json.ots");
  await e.copy.onclick();
  assert.equal(e.clip, "python verify_daily.py 2026-12-18");
  e.day.value = "2026-12-17";
  e.day.onchange();
  assert.equal(e.list.href, "2026-12-17.json");
  assert.ok(e.sig.hidden && e.key.hidden);
  await e.copy.onclick();
  assert.equal(e.clip, "python verify_daily.py 2026-12-17");
});

test("unavailable dates never become commands", async () => {
  for (const rows of [[], [{ date: "not a date" }]]) {
    const e = await open(rows);
    assert.match(e.cmd.textContent, /Dates unavailable.*暂时无法读取日期/);
    assert.notEqual(e.copy.disabled, false);
  }
});

test("a browser without clipboard access still shows the command", async () => {
  const e = await open([{ date: "2026-12-18" }], false);
  await e.copy.onclick();
  assert.match(e.status.textContent, /请选中/);
  assert.equal(e.cmd.textContent, "python verify_daily.py 2026-12-18");
});
