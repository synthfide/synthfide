// The feedback boxes in a real browser, on the real pages. Only the answers of the service are made up.
// Run: node --test tests/browser/feedback.mjs (needs playwright or playwright-core, and Chrome)
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const need = createRequire(import.meta.url),
  { chromium } = (() => {
    try {
      return need("playwright");
    } catch {
      return need(process.env.PLAYWRIGHT ?? "playwright-core");
    }
  })();
const read = (p) => readFileSync(new URL("../../" + p, import.meta.url)),
  site = "https://synthfide.com";
const inner = read("404.html").toString();
const pages = {
  "/": read("index.html").toString(),
  "/zh/": read("zh/index.html").toString(),
  "/inner": inner,
  "/agent": inner.replace(
    "<footer",
    '<p><button type="button" data-fb-wrong-agent="example.com">Tell us</button></p><footer',
  ),
};
const browser = await chromium.launch({ channel: process.env.CHROME });
test.after(() => browser.close());

async function open(path, viewport = { width: 1100, height: 800 }, locale = path === "/zh/" ? "zh-CN" : "en-US") {
  const page = await browser.newPage({ viewport, locale }),
    sent = [],
    service = { ok: true, wait: null };
  page.setDefaultTimeout(5000);
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url()),
      file = url.pathname.slice(1);
    if (url.href === "https://mcp.synthfide.com/feedback") {
      sent.push(route.request().postDataJSON());
      await service.wait;
      return route.fulfill(
        service.ok
          ? {
              json: { ref: "r1", receipt: { en: "Received", zh: "已收到" } },
              headers: { "access-control-allow-origin": "*" },
            }
          : { status: 500, json: { error: "x" }, headers: { "access-control-allow-origin": "*" } },
      );
    }
    if (url.origin !== site) return route.abort();
    if (pages[url.pathname])
      return route.fulfill({ contentType: "text/html; charset=utf-8", body: pages[url.pathname] });
    try {
      return await route.fulfill({
        contentType: file.endsWith(".css") ? "text/css" : file.endsWith(".js") ? "text/javascript" : undefined,
        body: read(file.replace(/^mcp\/((?:mcp|dawn)\.(js|css))$/, "mcp-score/static/$1")),
      });
    } catch {
      return route.fulfill({ status: 404, body: "" });
    }
  });
  await page.goto(site + path);
  return {
    page,
    sent,
    service,
    link: page.locator(path === "/agent" ? "[data-fb-wrong-agent]" : "[data-fb-open]"),
    input: page.locator(".fbline input"),
    cancel: page.locator(".fbline .fbno"),
    send: page.locator(".fbline button:not(.fbno)"),
  };
}

for (const path of Object.keys(pages))
  test(`${path}: a feedback box can be closed without sending`, async () => {
    const { page, sent, service, link, input, cancel, send } = await open(path);
    const closed = async (how) => {
      assert.equal(await page.locator(".fbline, .fbwrap, .fblead").count(), 0, how);
      assert.ok(await link.evaluate((a) => a === document.activeElement), how + ": back on the link");
    };
    await link.click();
    assert.ok(await cancel.isVisible());
    assert.equal((await cancel.innerText()).trim(), path === "/zh/" ? "取消" : "Cancel");
    await input.fill("half a thought");
    await cancel.click();
    await closed("Cancel");
    await link.click();
    assert.equal(await input.inputValue(), "");
    await input.press("Escape");
    await closed("Esc");
    await link.click();
    await link.click();
    await closed("the link again");
    await link.click();
    await input.fill("words to keep");
    await link.click();
    assert.equal(await input.inputValue(), "words to keep", "the link again keeps typed words");
    assert.equal(sent.length, 0, "nothing was sent");

    let go;
    service.ok = false;
    service.wait = new Promise((ok) => (go = ok));
    await send.click();
    assert.ok(await cancel.isDisabled(), "a message on its way cannot be cancelled");
    await input.press("Escape");
    assert.equal(await input.count(), 1);
    go();
    await page.locator(".fberr").waitFor();
    assert.ok(await cancel.isEnabled(), "after a failure it can be closed");
    service.ok = true;
    await send.click();
    await page.locator(".fbok").waitFor();
    assert.equal(sent.length, 2);
    assert.equal(sent[1].message, "words to keep");
    assert.equal(await cancel.count(), 0);
    await link.click();
    await cancel.click();
    assert.equal(await input.count(), 0, "it opens and closes again after a send");
    await page.close();
  });

test("the box starts at the left edge, with Send and Cancel right after it on one line", async () => {
  for (const path of ["/", "/zh/", "/inner"])
    for (const width of [360, 1100, 1500]) {
      const { page, link, input, send, cancel } = await open(path, { width, height: 740 }),
        where = path + " " + width;
      await link.click();
      const [i, s, c, foot] = await Promise.all(
        [input, send, cancel, page.locator(path === "/inner" ? "footer" : "footer div:has(.fbline)")].map((x) =>
          x.boundingBox(),
        ),
      );
      assert.ok(Math.abs(i.x - foot.x) <= 1, where + ": left edge");
      for (const [a, b] of [
        [i, s],
        [s, c],
      ]) {
        assert.ok(b.x - a.x - a.width <= 8, where + ": gap");
        assert.ok(Math.abs(a.y + a.height / 2 - b.y - b.height / 2) <= 2, where + ": one line");
      }
      assert.ok(c.x + c.width <= width, where + ": inside the screen");
      await page.close();
    }
});

test("inner feedback also works with Chinese browser preferences", async () => {
  for (const width of [360, 1100, 1500]) {
    const { page, link, input, send, cancel } = await open("/inner", { width, height: 740 }, "zh-CN");
    await link.click();
    assert.equal((await cancel.innerText()).trim(), "取消");
    const [i, s, c, f] = await Promise.all([input, send, cancel, page.locator("footer")].map((x) => x.boundingBox()));
    assert.ok(Math.abs(i.x - f.x) <= 1);
    for (const [a, b] of [
      [i, s],
      [s, c],
    ]) {
      assert.ok(b.x - a.x - a.width >= 0 && b.x - a.x - a.width <= 8);
      assert.ok(Math.abs(a.y + a.height / 2 - b.y - b.height / 2) <= 2);
    }
    assert.ok(c.x + c.width <= width);
    await cancel.click();
    assert.equal(await input.count(), 0);
    await page.close();
  }
});
