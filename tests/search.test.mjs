// Shared search hints and brand ranking.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../assets/search.js", import.meta.url), "utf8");

test("search: placeholders suggest names people know, not addresses", () => {
  for (const f of ["../index.html", "../zh/index.html", "../404.html"]) {
    const html = readFileSync(new URL(f, import.meta.url), "utf8");
    assert.match(html, /placeholder="[^"]*(command or ID|安装命令或编号)"[\s\S]*>Stripe<.*>Notion</, f);
    assert.doesNotMatch(html, /仓库地址/, f);
  }
});

test("search: a brand's own server comes first; spaces and case do not matter", () => {
  const blk = src.slice(src.indexOf("/*rank:start*/"), src.indexOf("/*rank:end*/"));
  const { SF_rank, SF_short } = new Function(blk + ";return {SF_rank,SF_short}")();
  const data = [
    ["app.universalmcp/stripe", "Stripe (Universal MCP)", 100],
    ["com.stripe/mcp", "com.stripe/mcp", 94],
    ["io.usefulapi/sentry", "Sentry MCP by usefulapi", 100],
    ["io.github.getsentry/sentry-mcp", "Sentry", 100],
    ["ai.collinearity/collinearity", "Collinearity", 99],
    ["app.linear/linear", "Linear", 100],
    ["lc.context/context", "Context", 100],
    ["io.github.upstash/context7", "Context7", 100],
  ];
  const top = (q) =>
    data
      .map((r) => [SF_rank(r, q), r])
      .filter((x) => x[0] >= 0)
      .sort((a, b) => a[0] - b[0] || b[1][2] - a[1][2])[0][1][0];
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
  const data = [
    ["io.github.stripeabc/mcp", "", 100],
    ["com.stripe/mcp", "com.stripe/mcp", 94],
  ];
  const top = data
    .map((r) => [SF_rank(r, "Stripe"), r])
    .filter((x) => x[0] >= 0)
    .sort((a, b) => a[0] - b[0] || b[1][2] - a[1][2]);
  assert.equal(top[0][1][0], "com.stripe/mcp");
  assert.ok(SF_rank(data[0], "stripe") > SF_rank(data[1], "stripe"));
  // every server of the exact brand ranks above a look-alike account, whatever its project name
  assert.ok(SF_rank(["com.stripe/payments", "", 50], "Stripe") < SF_rank(data[0], "Stripe"));
  // short brands too
  assert.ok(SF_rank(["com.hp/payments", "", 50], "HP") < SF_rank(["io.github.hpabc/hp", "", 100], "HP"));
  assert.ok(
    SF_rank(["io.github.my-brand/payments", "", 50], "my-brand") <
      SF_rank(["io.github.other/my-brand", "", 100], "my-brand"),
  );
});
