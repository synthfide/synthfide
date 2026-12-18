// /mcp/ search: pasted GitHub links, a bare GitHub address, and the placeholders that show a whole address.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../mcp-score/static/mcp.js", import.meta.url), "utf8");


test("search: a bare GitHub address asks for the whole link, never offers 'ask to add'", () => {
  assert.match(src, /if\(part===""\|\|\(isGh&&!gh&&part===null\)\)\{out\.innerHTML="";qs\.innerHTML=WHOLE;return\}/);
  assert.match(src, /if\(!total&&!part&&!isGh&&window\.SF_fbNoMatch\)/);
});

test("search: GitHub link patterns", () => {
  const url = src.match(/function ghURL\(s\)\{[^\n]*?\}catch\(e\)\{return null\}\}/)[0];
  const repo = new Function(url + ";return " + src.match(/function ghRepo\(s\)\{[^\n]*\}/)[0].replace("function ghRepo", "function"))();
  const part = new Function(url + ";return " + src.match(/function ghPart\(s\)\{[^\n]*\}/)[0].replace("function ghPart", "function"))();
  assert.deepEqual(repo("https://github.com:443/acme/tool"), ["acme", "tool"]);
  assert.deepEqual(repo("https://user:secret@github.com/acme/tool?token=x#f"), ["acme", "tool"]);
  // an encoded host is still GitHub, so such input is read as a link and never reaches the "ask to add" form
  assert.deepEqual(repo("https://user:secret@github%2Ecom/acme/tool?token=x#f"), ["acme", "tool"]);
  assert.match(src, /isGh=ghURL\(raw\)!==null\|\|\/github\\\.com\/i\.test\(raw\)/);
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

test("search: a brand's own server comes first; spaces and case do not matter", () => {
  const blk = src.slice(src.indexOf("/*rank:start*/"), src.indexOf("/*rank:end*/"));
  const { SF_rank, SF_short } = new Function(blk + ";return {SF_rank,SF_short}")();
  const data = [["app.universalmcp/stripe", "Stripe (Universal MCP)", 100], ["com.stripe/mcp", "com.stripe/mcp", 94],
    ["io.usefulapi/sentry", "Sentry MCP by usefulapi", 100], ["io.github.getsentry/sentry-mcp", "Sentry", 100],
    ["ai.collinearity/collinearity", "Collinearity", 99], ["app.linear/linear", "Linear", 100],
    ["lc.context/context", "Context", 100], ["io.github.upstash/context7", "Context7", 100]];
  const top = (q) => data.map((r) => [SF_rank(r, q), r]).filter((x) => x[0] >= 0).sort((a, b) => a[0] - b[0] || b[1][2] - a[1][2])[0][1][0];
  assert.equal(top("stripe"), "com.stripe/mcp");
  assert.equal(top("STRIPE "), "com.stripe/mcp");
  assert.equal(top("sentry"), "io.github.getsentry/sentry-mcp");
  assert.equal(top("linear"), "app.linear/linear");
  assert.equal(top("context 7"), "io.github.upstash/context7");
  assert.equal(SF_short(["com.cloudflare.mcp/mcp", "com.cloudflare.mcp/mcp"]), "Cloudflare");
  assert.equal(SF_short(["io.github.github/github-mcp-server", "GitHub"]), "GitHub");
});

test("search: a look-alike account never ranks level with the brand's own server", () => {
  const blk = src.slice(src.indexOf("/*rank:start*/"), src.indexOf("/*rank:end*/"));
  const { SF_rank } = new Function(blk + ";return {SF_rank}")();
  const data = [["io.github.stripeabc/mcp", "", 100], ["com.stripe/mcp", "com.stripe/mcp", 94]];
  const top = data.map((r) => [SF_rank(r, "Stripe"), r]).filter((x) => x[0] >= 0).sort((a, b) => a[0] - b[0] || b[1][2] - a[1][2]);
  assert.equal(top[0][1][0], "com.stripe/mcp");
  assert.ok(SF_rank(data[0], "stripe") > SF_rank(data[1], "stripe"));
  // every server of the exact brand ranks above a look-alike account, whatever its project name
  assert.ok(SF_rank(["com.stripe/payments", "", 50], "Stripe") < SF_rank(data[0], "Stripe"));
  // short brands too
  assert.ok(SF_rank(["com.hp/payments", "", 50], "HP") < SF_rank(["io.github.hpabc/hp", "", 100], "HP"));
  assert.ok(SF_rank(["io.github.my-brand/payments", "", 50], "my-brand") < SF_rank(["io.github.other/my-brand", "", 100], "my-brand"));
});

test("search: a pasted link matches only that account, and a stale answer is dropped", () => {
  assert.doesNotMatch(src, /n\.split\("\/"\)\.pop\(\)===gh\[1\]\)k=2\.5/);
  // a full link is always resolved by the repository field; names that look alike never stand in for it
  assert.match(src, /if\(gh\)break;/);
  assert.match(src, /return gh\?byRepo\(gh,d\):hits/);
  assert.match(src, /x\.status!==200\)throw/);
  // a pasted link never goes to the "ask to add" form with whatever else was pasted
  assert.match(src, /if\(!total&&!part&&!isGh&&window\.SF_fbNoMatch\)/);
  // only the rebuilt github.com/<account>/<project> leaves the page: no query string, no fragment, no token
  assert.match(src, /\/check\?target="\+encodeURIComponent\("https:\/\/github\.com\/"\+gh\[0\]\+"\/"\+gh\[1\]\)/);
  assert.match(src, /c\.matched_by!=="GitHub repository"\)return \[\]/);
  // a lookup that does not answer goes to the failure message, never to "no match"
  assert.doesNotMatch(src, /return out\}\),function\(\)\{return \[\]\}/);
  assert.match(src, /if\(my!==seq\)return;/);
});
