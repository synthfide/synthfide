// CHROME=msedge node --test tests/browser/checks.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const need = createRequire(import.meta.url);
const { chromium } = (() => {
  try {
    return need("playwright");
  } catch {
    return need(process.env.PLAYWRIGHT ?? "playwright-core");
  }
})();

const fixture = JSON.parse(
  execFileSync(process.env.PYTHON || "python", [
    "-X",
    "utf8",
    "-c",
    `
import sys, json
sys.path[:0] = ["mcp-score/tests", "mcp-score"]
from test_server_page import BD, server
from unittest.mock import patch
r = server(name="io.github.example/demo373", score=74, passed=8, tier="gold",
           tips=[dict(id="docs", en="Add docs", zh="添加文档", gain=5)],
           evidence=dict(docs="https://example.org/docs", active=dict(en="Archived", zh="已归档"), recent="2026-05-01"))
r["status"].update(active="miss", recent="partial:4", docs="miss", setup="na")
with patch.object(BD.check_sample, "shard", return_value=None):
    shell = BD.server_page(r, "../../../../")
print(json.dumps(dict(page=BD.server_page(r,"../../../../"), shell=shell, js=BD.dawn_js(), data=r)))
`,
  ]),
);
const shell = { ...fixture, page: fixture.shell };
const browser = await chromium.launch({ channel: process.env.CHROME });
test.after(() => browser.close());

async function open(f, width, locale, fail = false) {
  const page = await browser.newPage({ viewport: { width, height: 850 }, hasTouch: width === 390, locale });
  page.setDefaultTimeout(5000);
  const origin = "https://synthfide.com";
  await page.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.href === "https://mcp.synthfide.com/feedback")
      return route.fulfill({
        headers: { "access-control-allow-origin": "*" },
        json: { ref: "r1", receipt: { en: "Received", zh: "已收到" } },
      });
    if (u.origin !== origin) return route.abort();
    if (u.pathname.startsWith("/mcp/s/"))
      return route.fulfill({ contentType: "text/html; charset=utf-8", body: f.page });
    if (u.pathname === "/mcp/dawn.js") return route.fulfill({ contentType: "text/javascript", body: f.js });
    if (u.pathname.startsWith("/mcp/api/")) return fail ? route.abort() : route.fulfill({ json: f.data });
    const file = u.pathname.replace("/mcp/dawn.css", "/mcp-score/static/dawn.css");
    try {
      return await route.fulfill({
        body: readFileSync(new URL("../.." + file, import.meta.url)),
        contentType: file.endsWith(".css") ? "text/css" : file.endsWith(".woff2") ? "font/woff2" : "image/webp",
      });
    } catch {
      return route.abort();
    }
  });
  await page.goto(origin + "/mcp/s/" + f.data.name + "/");
  await page.waitForSelector("#checks .fbx", { state: "attached" });
  if (!fail) await page.waitForSelector("#side .tips", { state: "attached" });
  await page.waitForSelector("#claimbox > *", { state: "attached" });
  await page.evaluate(() => document.fonts.ready.then(() => true));
  assert.equal(await page.locator("#checks li").count(), 12);
  assert.equal(await page.locator("#checks .fbx").count(), 12);
  assert.equal(await page.locator("html").getAttribute("lang"), locale.slice(0, 2) === "zh" ? "zh-CN" : "en");
  return page;
}

for (const width of [1280, 390])
  for (const locale of ["en-US", "zh-CN"]) {
    test("checks match after fetch " + width + " " + locale, async () => {
      const shots = [];
      for (const f of [shell, fixture]) {
        const page = await open(f, width, locale);
        // Wait for a stable paint on cold browser startup, then compare without tolerance.
        const capture = () => page.screenshot({ fullPage: true, animations: "disabled" });
        let shot = await capture();
        for (let attempt = 0; attempt < 5; attempt++) {
          const next = await capture();
          if (shot.equals(next)) break;
          assert.ok(attempt < 4, "page never settled");
          shot = next;
        }
        shots.push(shot);
        await page.close();
      }
      assert.ok(shots[0].equals(shots[1]), "different screenshots");
    });
  }
test("failed API keeps checks and feedback", async () => {
  const page = await open(fixture, 390, "zh-CN", true);
  assert.equal(await page.locator(".loadfail").count(), 0);
  await page.locator("#checks .fbx").first().click();
  await page.waitForSelector("#checks .fbdone");
  await page.close();
});
test("checks survive without scripts", async () => {
  const page = await browser.newPage({ javaScriptEnabled: false });
  await page.route("**/*", (route) => route.abort());
  await page.setContent(fixture.page);
  assert.equal(await page.locator("#checks li").count(), 12);
  assert.equal(await page.locator("#checks .fbx:visible").count(), 0);
  await page.close();
});
