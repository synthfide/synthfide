// Keep the browser HTTP cache enabled. Playwright routing would disable it.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { createServer } from "node:http";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";

const need = createRequire(import.meta.url);
const { chromium } = (() => {
  try {
    return need("playwright");
  } catch {
    return need(process.env.PLAYWRIGHT ?? "playwright-core");
  }
})();
const browser = await chromium.launch({
  channel: process.env.CHROME,
  ignoreDefaultArgs: ["--disable-back-forward-cache"],
  args: ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
});
test.after(() => browser.close());
const dawn = execFileSync(process.env.PYTHON || "python", [
  "-X",
  "utf8",
  "-c",
  "import sys;sys.path.insert(0,'mcp-score');import build;print(build.dawn_js())",
]);

async function open(t, mode) {
  const seen = [];
  const server = createServer(async (req, res) => {
    const path = new URL(req.url, "http://localhost").pathname;
    seen.push(req.url);
    let file = path;
    if (["/", "/zh/", "/privacy/"].includes(path)) file += "index.html";
    else if (path === "/mcp/dawn.css") file = "/mcp-score/static/dawn.css";
    else if (!/^\/(assets|agents)\/[\w./-]+$/.test(path)) file = "";
    const type = { html: "text/html; charset=utf-8", css: "text/css", js: "text/javascript", webp: "image/webp" };
    let body = "";
    if (file) {
      try {
        body = readFileSync(new URL("../.." + file, import.meta.url));
      } catch {
        return res.writeHead(404).end();
      }
    }
    if (path === "/mcp/dawn.js") body = dawn;
    if (path === "/privacy/" || path.endsWith(".css") || path === "/mcp/dawn.js") await delay(150);
    if (path === "/privacy/") body += '<script>fetch("/side-effect")</script>';
    res.writeHead(200, {
      "Content-Type": type[file.split(".").pop()] || (path.endsWith("/") ? "text/html" : "application/octet-stream"),
      "Cache-Control": "public, max-age=600",
    });
    res.end(body);
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  t.after(async () => {
    await page.close();
    server.close();
  });
  await page.addInitScript((mode) => {
    Object.defineProperty(navigator, "connection", {
      value: { saveData: mode === "save", effectiveType: mode === "slow" ? "3g" : "4g" },
    });
    if (mode === "fallback") HTMLScriptElement.supports = () => false;
    addEventListener("pageshow", (e) => (window.restored = e.persisted));
    document.addEventListener("click", (e) => (sessionStorage.click = performance.timeOrigin + e.timeStamp), true);
  }, mode);
  await page.goto("http://127.0.0.1:" + server.address().port + "/zh/");
  await page.waitForFunction(() => performance.getEntriesByType("resource").some((r) => r.name.includes("/instant.")));
  return { page, seen };
}

for (const mode of ["save", "slow", "native", "fallback"])
  test(mode, async (t) => {
    const { page, seen } = await open(t, mode);
    const enabled = ["native", "fallback"].includes(mode);
    const link = page.locator('a[href*="/privacy/"]').first();
    await link.hover();
    await delay(650);
    assert.equal(seen.includes("/privacy/?lang=zh-CN"), enabled);
    assert.equal(seen.includes("/mcp/"), enabled);
    assert.equal(seen.includes("/side-effect"), false);
    assert.equal(
      seen.some((p) => p.startsWith("/mcp/dawn.js")),
      false,
    );
    assert.equal(await page.evaluate(() => localStorage["sf-lang"]), "zh-CN");
    if (mode === "slow") return;
    const before = seen.length;
    await link.click();
    await page.waitForFunction(() => performance.getEntriesByName("first-contentful-paint").length);
    const ms = await page.evaluate(
      () =>
        performance.timeOrigin +
        performance.getEntriesByName("first-contentful-paint")[0].startTime -
        sessionStorage.click,
    );
    t.diagnostic("click to first contentful paint: " + Math.round(ms) + " ms");
    await page.waitForLoadState();
    await page.waitForFunction(() =>
      performance.getEntriesByType("resource").some((r) => r.name.endsWith("/side-effect")),
    );
    assert.ok(seen.includes("/side-effect"));
    assert.equal(await page.locator("html").getAttribute("lang"), "zh-CN");
    if (enabled)
      assert.deepEqual(
        seen.slice(before).filter((p) => /^\/privacy\/|\.css/.test(p)),
        [],
      );
    await page.goBack({ waitUntil: "commit" });
    await page.waitForFunction(() => window.restored);
    assert.equal(new URL(page.url()).pathname, "/zh/");
    await page.goForward({ waitUntil: "commit" });
    assert.equal(new URL(page.url()).pathname, "/privacy/");
  });

test("directory, exclusions and touch", async (t) => {
  const { page, seen } = await open(t, "native");
  await page.evaluate(() => {
    for (let i = 0; i < 200; i++)
      document.body.append(Object.assign(document.createElement("a"), { href: "/mcp/s/" + i + "/" }));
    for (const href of [
      "/mcp/api/a/",
      "/mcp/api/a.json",
      "/mcp/login/",
      "/agents/claim/",
      "/mcp/logout/",
      "/mcp/?q=x",
      "#local",
      "https://id.synthfide.com/",
      "/terms/",
      "/explorers/",
      "/records/",
      "/mcp/early/",
    ]) {
      const a = document.createElement("a");
      a.href = href;
      if (href === "/terms/") a.target = "_blank";
      if (href === "/records/") a.rel = "nofollow";
      if (href === "/explorers/") a.download = "";
      document.body.append(a);
      a.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, pointerType: "touch" }));
    }
  });
  // The menu's pages are named once the browser is idle, which takes longer on a busy machine.
  await page.waitForFunction(() => document.querySelectorAll("script[type=speculationrules]").length >= 3);
  await delay(500);
  assert.equal(await page.locator("script[type=speculationrules]").count(), 3);
  assert.deepEqual(seen.filter((p) => p.endsWith("/") && p != "/zh/").sort(), ["/agents/", "/mcp/", "/mcp/use/"]);
  assert.ok(!seen.some((p) => p.includes("/api/") || p.includes("?q=")));
  await page.locator('a[href="/mcp/s/1/"]').dispatchEvent("pointerdown", { pointerType: "touch" });
  await delay(300);
  assert.ok(seen.includes("/mcp/s/1/"));
});
