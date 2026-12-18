// /mcp/ search: pasted GitHub links, a bare GitHub address, and the placeholders that show a whole address.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../mcp-score/static/mcp.js", import.meta.url), "utf8");


test("search: a bare GitHub address asks for the whole link, never offers 'ask to add'", () => {
  assert.match(src, /if\(part===""\)\{out\.innerHTML="";qs\.innerHTML=WHOLE;return\}/);
  assert.match(src, /if\(!total&&!part&&window\.SF_fbNoMatch\)/);
});

test("search: GitHub link patterns", () => {
  const repo = new Function("return " + src.match(/function ghRepo\(s\)\{[^\n]*\}/)[0].replace("function ghRepo", "function"))();
  const part = new Function("return " + src.match(/function ghPart\(s\)\{[^\n]*\}/)[0].replace("function ghPart", "function"))();
  assert.deepEqual(repo("https://github.com/Stripe/agent-toolkit"), ["stripe", "agent-toolkit"]);
  assert.deepEqual(repo("github.com/acme/tool.git"), ["acme", "tool"]);
  assert.deepEqual(repo("https://github.com/github/github-mcp-server/tree/main"), ["github", "github-mcp-server"]);
  assert.equal(repo("https://github.com/"), null);
  assert.equal(part("https://github.com/"), "");
  assert.equal(part("github.com"), "");
  assert.equal(part("https://github.com/stripe"), "stripe");
  assert.equal(part("stripe"), null);
});

test("search: placeholders suggest names people know, not addresses", () => {
  for (const f of ["../index.html", "../zh/index.html", "../404.html"]) {
    const html = readFileSync(new URL(f, import.meta.url), "utf8");
    assert.match(html, /placeholder="[^"]*Stripe[^"]*Notion[^"]*"/, f);
    assert.doesNotMatch(html, /仓库地址/, f);
  }
});
