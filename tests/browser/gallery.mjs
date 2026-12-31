// Serve real files over loopback so Chromium's HTTP cache (including CSS masks) stays enabled.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { createServer } from "node:http";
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
const browser = await chromium.launch({ channel: process.env.CHROME });
test.after(() => browser.close());
const asset = /\/(?:planets\/\w+-large|art\/(?:lead|b)\d+)(?:-sm)?\.webp/;

async function open(
  t,
  { mobile = false, limited = false, hold = {}, waitUntil = "load", stale = false, before = false } = {},
) {
  const requests = [];
  const server = createServer(async (req, res) => {
    const path = new URL(req.url, "http://localhost").pathname;
    if (!/^\/(?:assets\/[\w./-]+|(?:zh\/)?index.html)$/.test(path) || path.includes(".."))
      return res.writeHead(404).end();
    if (path.includes("/gallery/")) {
      requests.push(req.url);
      return res.writeHead(404).end();
    } // a version that is gone
    let body = readFileSync(new URL("../.." + path, import.meta.url));
    if (path.endsWith(".html") && stale)
      body = Buffer.from(
        String(body).replace(/assets\/((?:art|planets)\/[\w-]+\.webp)\?v=([0-9a-f]{10})/g, "assets/gallery/$2/$1"),
      );
    if (path.endsWith(".html") && before)
      body = Buffer.from(String(body).replace(/--(?:hero|scene)-sm:url\([^)]*\);?/g, ""));
    const type = { css: "text/css", html: "text/html; charset=utf-8", webp: "image/webp", woff2: "font/woff2" };
    if (asset.test(path)) {
      requests.push(req.url);
      const gate = hold[path.split("/").pop()];
      if (gate && (await gate) === "fail") return res.writeHead(503).end();
      await delay(80 + body.length / 1250); // 80 ms RTT, 10 Mbps per response
    }
    res.writeHead(200, {
      "Content-Type": type[path.split(".").pop()] || "application/octet-stream",
      "Cache-Control": "public, max-age=60",
      "Content-Security-Policy": "connect-src 'none'; img-src 'self' data:",
    });
    res.end(body);
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const page = await browser.newPage({
    viewport: mobile ? { width: 390, height: 844 } : { width: 1366, height: 768 },
    deviceScaleFactor: mobile ? 3 : 1,
    reducedMotion: "reduce",
  });
  t.after(async () => {
    await page.close();
    server.close();
  });
  await page.addInitScript((saveData) => {
    Object.defineProperty(navigator, "connection", { value: { saveData, effectiveType: "4g" } });
    window.decoded = new Set();
    window.failed = new Set();
    const decode = HTMLImageElement.prototype.decode;
    HTMLImageElement.prototype.decode = async function () {
      try {
        await decode.call(this);
        decoded.add(this.currentSrc || this.src);
      } catch (e) {
        failed.add(this.currentSrc || this.src);
        throw e;
      }
    };
  }, limited);
  await page.goto("http://127.0.0.1:" + server.address().port + (mobile ? "/zh/" : "/") + "index.html", { waitUntil });
  if (!limited) await page.locator("#getid").scrollIntoViewIfNeeded();
  return { page, requests };
}

for (const mobile of [false, true])
  test("warm gallery, " + (mobile ? "3x phone" : "desktop"), async (t) => {
    const { page, requests } = await open(t, { mobile });
    await page.waitForFunction(() => decoded.size >= 25);
    const early = await page.evaluate(() =>
      performance
        .getEntriesByType("resource")
        .filter((e) => e.startTime < performance.getEntriesByType("navigation")[0].loadEventStart)
        .map((e) => e.name),
    );
    assert.deepEqual(
      [...new Set(early.filter((url) => asset.test(url)).map((url) => url.split("/").pop().split("?")[0]))].sort(),
      ["b5", "diamond-large", "lead3"].map((name) => name + (mobile ? "-sm" : "") + ".webp"),
    );
    assert.equal(new Set(requests).size, 26);
    for (const url of requests) {
      assert.match(url, /\.webp\?v=[a-f0-9]{10}$/);
      assert.equal(url.includes("-sm.webp"), mobile);
    }
    const before = requests.length;
    const elapsed = await page.evaluate(async () => {
      const results = [];
      for (const selector of ["#switch button:last-child", ".portraits button"]) {
        // Two presses in one frame would count the first one's drawing as part of the second answer; people pause between.
        await new Promise((done) => setTimeout(done, 400));
        const start = performance.now();
        document.querySelector(selector).click();
        await new Promise(requestAnimationFrame);
        const shown = selector.startsWith("#")
          ? document.querySelector(".stage figure:not([hidden]) img")
          : document.querySelector('.take[data-id="0"]');
        if (!shown || !shown.getBoundingClientRect().width || getComputedStyle(shown).opacity !== "1")
          throw Error("Missing image on the first frame");
        if (shown.tagName === "IMG" && (!shown.currentSrc.includes("platinum") || !shown.naturalWidth))
          throw Error("Planet is still loading");
        results.push(performance.now() - start);
      }
      return results;
    });
    for (const ms of elapsed) assert.ok(ms < 100, ms + " ms");
    assert.ok(
      await page
        .locator(".stage figure:not([hidden]) img")
        .evaluate(
          (img) => img.naturalWidth > 0 && img.currentSrc.includes("platinum") && img.getBoundingClientRect().width > 0,
        ),
    );
    const take = page.locator('.take[data-id="0"]');
    assert.equal(await take.count(), 1);
    for (const [selector, name] of [
      [".world", "b0"],
      [".herofig div", "lead0"],
    ]) {
      const url = await take.locator(selector).evaluate((el) => getComputedStyle(el).backgroundImage);
      assert.ok(url.includes("/" + name + (mobile ? "-sm" : "") + ".webp"));
    }
    assert.equal(requests.length, before);
  });

function gate() {
  let release;
  const promise = new Promise((resolve) => {
    release = resolve;
  });
  return { promise, release };
}

test("cold requests keep the old frame, last choice wins and failures can retry", async (t) => {
  const first = gate(),
    second = gate(),
    scene = gate(),
    late = gate(),
    failure = gate();
  const hold = {
    "platinum-large.webp": first.promise,
    "gold-large.webp": second.promise,
    "b0.webp": scene.promise,
    "lead1.webp": late.promise,
    "silver-large.webp": failure.promise,
  };
  const { page, requests } = await open(t, { limited: true, hold });
  const next = () =>
    page
      .locator("#switch button")
      .last()
      .evaluate((b) => b.click());
  const pick = (i) =>
    page
      .locator(".portraits button")
      .nth(i)
      .evaluate((b) => b.click());
  const planet = page.locator(".stage figure:not([hidden]) img");
  const visible = () => page.locator(".take").getAttribute("data-id");
  await page.waitForFunction(() => [...decoded].some((url) => url.includes("lead4")));
  assert.ok(
    requests.every((url) => /diamond|starter|platinum|lead[234]|b[256]/.test(url)),
    requests.join(),
  );
  await next();
  await next();
  assert.match(await planet.getAttribute("src"), /diamond/);
  second.release();
  await page.waitForSelector('.stage figure:not([hidden]) img[src*="gold"]');
  first.release();
  await page.waitForFunction(() => [...decoded].some((url) => url.includes("platinum")));
  assert.match(await planet.getAttribute("src"), /gold/);
  await next();
  failure.release("fail");
  await page.waitForFunction(() => failed.size > 0);
  delete hold["silver-large.webp"];
  assert.match(await planet.getAttribute("src"), /gold/);
  await next();
  await page.waitForSelector('.stage figure:not([hidden]) img[src*="silver"]');
  await pick(0);
  await page.waitForFunction(() => [...decoded].some((url) => url.includes("lead0")));
  assert.equal(await visible(), "3");
  await pick(1);
  scene.release();
  await page.waitForFunction(() => [...decoded].some((url) => url.includes("/b0.")));
  assert.equal(await visible(), "3");
  late.release();
  await page.waitForSelector('.take[data-id="1"]');
  assert.equal(await visible(), "1");
});

test("a press while the page is still loading is answered at once", async (t) => {
  const scene = gate(); // the first scene keeps the page loading
  const { page, requests } = await open(t, {
    limited: true,
    hold: { "b5.webp": scene.promise },
    waitUntil: "domcontentloaded",
  });
  await page
    .locator("#switch button")
    .last()
    .evaluate((b) => b.click());
  await page.waitForSelector('.stage figure:not([hidden]) img[src*="platinum"]', { timeout: 5000 });
  await page
    .locator(".portraits button")
    .first()
    .evaluate((b) => b.click());
  await page.waitForSelector('.take[data-id="0"]', { timeout: 5000 });
  assert.notEqual(await page.evaluate(() => document.readyState), "complete");
  assert.equal(requests.length, 6, requests.join()); // the first planet and scene, and the two picked: nothing early
  scene.release();
});

for (const mobile of [false, true])
  test("a page left open while the pictures changed still shows them, " + (mobile ? "phone" : "desktop"), async (t) => {
    const { page } = await open(t, { mobile, stale: true });
    await page
      .locator("#switch button")
      .last()
      .evaluate((b) => b.click());
    await page.waitForFunction(() => {
      const i = document.querySelector(".stage figure:not([hidden]) img");
      return i.currentSrc.includes("platinum") && i.naturalWidth > 0;
    });
    await page
      .locator(".portraits button")
      .first()
      .evaluate((b) => b.click());
    const take = page.locator('.take[data-id="0"]');
    await take.waitFor();
    for (const [selector, name] of [
      [".world", "b0"],
      [".herofig div", "lead0"],
    ]) {
      const url = await take.locator(selector).evaluate((el) => getComputedStyle(el).backgroundImage);
      assert.match(url, new RegExp("/assets/art/" + name + (mobile ? "-sm" : "") + '\\.webp"\\)$'));
    }
    // and after the phone is turned, or the window made narrow
    await page.setViewportSize({ width: mobile ? 844 : 390, height: 700 });
    const want = "/assets/art/lead0" + (mobile ? "" : "-sm") + '.webp")';
    await page.waitForFunction(
      (want) =>
        getComputedStyle(document.querySelector('.take[data-id="0"] .herofig div')).backgroundImage.endsWith(want) &&
        getComputedStyle(document.querySelector('.take[data-id="0"] .world')).backgroundImage.includes(
          "/assets/art/b0",
        ),
      want,
      { timeout: 5000 },
    );
  });

test("the new style file still draws a page from before the small pictures on a phone", async (t) => {
  const { page } = await open(t, { mobile: true, before: true });
  for (const [selector, name] of [
    [".world", "b5"],
    [".herofig div", "lead3"],
  ])
    assert.ok(
      (
        await page
          .locator(".take")
          .locator(selector)
          .evaluate((el) => getComputedStyle(el).backgroundImage)
      ).includes("/" + name + ".webp"),
    );
  assert.ok(
    (await page.locator(".take .herofig div").evaluate((el) => getComputedStyle(el, "::after").maskImage)).includes(
      "/lead3.webp",
    ),
  );
});
