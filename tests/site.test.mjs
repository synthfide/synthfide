// Site checks: run with `node --test tests/*.test.mjs` (no dependencies).
// 官网检查：`node --test tests/*.test.mjs`，不需要安装任何依赖。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const en = read("index.html"), zh = read("zh/index.html");
const pages = { en, zh };

test("no crypto, chain or discount wording on public pages", () => {
  const banned = /x402|usdc|usdt|sepolia|crypto|wallet|stablecoin|on-chain|链上|加密|稳定币|钱包|discount|折扣|founding/i;
  for (const [k, html] of Object.entries({ ...pages, "llms.txt": read("llms.txt") })) assert.doesNotMatch(html, banned, k);
});

test("EN and ZH have the same sections, nav and copy buttons", () => {
  const ids = (h) => [...h.matchAll(/<section id="([^"]+)"/g)].map((m) => m[1]);
  const nav = (h) => [...h.match(/<nav[^>]*>(.*?)<\/nav>/s)[1].matchAll(/href="([^"]+)"/g)].map((m) => m[1].replace(/^\.\.\//, "./"));
  const copies = (h) => (h.match(/class="copy"/g) ?? []).length;
  assert.deepEqual(ids(zh), ids(en));
  assert.deepEqual(nav(zh), nav(en));
  assert.equal(copies(zh), copies(en));
});

test("every in-page link points to a section that exists", () => {
  for (const [k, h] of Object.entries(pages)) {
    const ids = new Set([...h.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]));
    for (const [, a] of h.matchAll(/href="#([^"]+)"/g)) assert.ok(ids.has(a), `${k}: #${a}`);
    for (const [, a] of h.matchAll(/aria-controls="([^"]+)"/g)) assert.ok(ids.has(a), `${k}: copy target ${a}`);
  }
});

test("language switch and hreflang are correct", () => {
  assert.match(en, /<html lang="en">/); assert.match(zh, /<html lang="zh-CN">/);
  assert.match(en, /href="\.\/zh\/" hreflang="zh-CN"/); assert.match(zh, /href="\.\.\/" hreflang="en"/);
  for (const h of [en, zh]) { assert.match(h, /hreflang="en" href="https:\/\/synthfide\.com\/"/); assert.match(h, /hreflang="zh-CN" href="https:\/\/synthfide\.com\/zh\/"/); }
});

test("rules version matches across pages and the score rules", () => {
  const ver = (h) => h.match(/v(\d+\.\d+)/)[1];
  assert.equal(ver(zh), ver(en));
  const rules = ["mcp-score/README.md", "mcp-score/README.zh.md"];
  for (const p of rules) assert.match(read(p), new RegExp(`(rules|规则) v${ver(en).replace(".", "\\.")}`), p);
});

test("tiers are the same six on both pages, Diamond needs 30 days", () => {
  const ranges = (h) => [...h.matchAll(/<div class="tier t\d"><img src="[^"]+mcp\/medals\/(\w+)\.jpg"[^>]*><b>[^<]+<\/b><span>([^<]+)<\/span>/g)].map((m) => m[2]);
  const medals = (h) => [...h.matchAll(/<div class="tier t\d"><img src="[^"]+mcp\/medals\/(\w+)\.jpg"/g)].map((m) => m[1]);
  for (const h of [en, zh]) assert.deepEqual(medals(h), ["diamond", "platinum", "gold", "silver", "bronze", "starter"]);
  for (const m of medals(en)) assert.ok(existsSync(new URL(`../mcp-score/static/medals/${m}.jpg`, import.meta.url)), m);
  assert.deepEqual(ranges(en), ["100 for 30 days in a row", "98–100", "90–97", "80–89", "60–79", "0–59"]);
  assert.deepEqual(ranges(zh), ["连续 30 天 100 分", "98–100", "90–97", "80–89", "60–79", "0–59"]);
  for (const h of [en, zh]) assert.match(h, /30 (days in a row|天)/);
});

test("the home pages point to the full scoring rules instead of repeating them", () => {
  for (const h of [en, zh]) { assert.match(h, /href="[^"]*mcp\/#how"/); assert.doesNotMatch(h, /<section id="checks">/); assert.doesNotMatch(h, /README (badge|徽章)/i); }
});
// The page script, run against a strict minimal DOM: unknown selectors find nothing.
function loadPage(html, { early, clipboard = true } = {}) {
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const counterTag = html.match(/<div class="counter" data-live="([^"]*)" data-full="([^"]*)"><span class="st on">([^<]*)<\/span>/);
  const unescape = (s) => s.replace(/&quot;/g, '"').replace(/&amp;/g, "&");
  const cls = (init) => { const s = new Set(init); return { add: (x) => s.add(x), remove: (x) => s.delete(x), has: (x) => s.has(x) }; };
  const st = { textContent: counterTag[3], classList: cls(["st", "on"]) };
  const bar = { style: {} }, bw = { hidden: true, querySelector: (q) => (q === "i" ? bar : null) };
  const counter = { dataset: { live: unescape(counterTag[1]), full: unescape(counterTag[2]) }, classList: cls(["counter"]), querySelector: (q) => ({ ".st": st, ".barw": bw })[q] ?? null };
  const els = { ".steps": { hidden: false }, ".prompt.claim": { hidden: false } };
  const buttons = [...html.matchAll(/<button class="copy" type="button" aria-controls="([^"]+)" data-done="([^"]+)">([^<]+)<\/button>/g)].map((m) => {
    const handlers = []; return { textContent: m[3], dataset: { done: m[2] }, getAttribute: () => m[1], addEventListener: (_, f) => handlers.push(f), click: () => handlers.forEach((f) => f()) };
  });
  const document = {
    querySelector: (q) => (q === ".counter" ? counter : null),
    querySelectorAll: (q) => (q === ".copy" ? buttons : q.split(",").map((x) => els[x]).filter(Boolean)),
    getElementById: () => ({ innerText: "prompt" }), createRange: () => ({ selectNodeContents() {} }),
  };
  const timers = [], requests = [];
  const setTimeout = (f, ms) => timers.push({ f, ms });
  let done; const finished = new Promise((r) => (done = r));
  const fetch = async (url, init) => {
    requests.push({ url, init });
    globalThis.setTimeout(done, 10);
    if (early === null) throw new Error("offline");
    if (typeof early === "object" && early && early.status) return { ok: false, json: async () => early.body };
    return { ok: early !== 404, json: async () => early };
  };
  const navigator = { clipboard: clipboard ? { writeText: async () => {} } : undefined };
  new Function("document", "fetch", "window", "setTimeout", "navigator", "getSelection", script)(document, fetch, { fetch }, setTimeout, navigator, () => ({ removeAllRanges() {}, addRange() {} }));
  const state = () => ({ text: st.textContent, bar: bw.hidden ? null : bar.style.width, steps: els[".steps"].hidden, claim: els[".prompt.claim"].hidden, full: counter.classList.has("full"), pre: counterTag[3] });
  return { finished: finished.then(state), state, timers, requests, buttons };
}
const runCounter = (html, early) => loadPage(html, { early }).finished;
const fixture = (n) => JSON.parse(readFileSync(new URL(`../mcp-server/test/fixtures/api/${n}`, import.meta.url), "utf8"));

test("counter: reads early.json from synthfide.com without the browser cache", async () => {
  const p = loadPage(en, { early: fixture("early.json") }); await p.finished;
  assert.equal(p.requests[0].url, "https://synthfide.com/mcp/api/early.json");
  assert.equal(p.requests[0].init.cache, "no-store");
});

test("counter: before launch it keeps the 'opens at launch' text", async () => {
  for (const early of [null, 404, { limit: 500 }]) { const r = await runCounter(en, early); assert.equal(r.text, r.pre); assert.equal(r.steps, false); assert.equal(r.claim, false); }
});

test("counter: an error page is ignored even if its body looks full", async () => {
  const r = await runCounter(en, { status: 404, body: { limit: 500, awarded_total: 500, full: true } });
  assert.equal(r.text, r.pre); assert.equal(r.full, false);
});

test("counter: shows places taken from awarded_total", async () => {
  const r = await runCounter(en, fixture("early.json"));
  assert.equal(r.text, "499 of 500 places left"); assert.equal(r.bar, "99.8%"); assert.equal(r.steps, false);
  assert.equal((await runCounter(en, { limit: 200, awarded_total: 100 })).text, "100 of 200 places left");
  assert.equal((await runCounter(en, { limit: 200, awarded_total: 100 })).bar, "50%");
  assert.equal((await runCounter(en, { awarded_total: 0, taken: 12 })).text, "500 of 500 places left");
  assert.equal((await runCounter(zh, fixture("early.json"))).text, "还剩 499 / 500 席");
  assert.equal((await runCounter(en, { limit: 500, claimed: 7 })).text, "493 of 500 places left");
});

test("counter: when full it says closed and hides both the claim steps and the claim prompt, even after some claims ended", async () => {
  const full = fixture("early.full.json");
  assert.ok(full.active_total < full.awarded_total);
  for (const html of [en, zh]) { const r = await runCounter(html, full); assert.ok(r.full); assert.match(r.text, /^500\/500 · /); assert.ok(r.steps); assert.ok(r.claim); assert.equal(r.bar, null); }
});

test("counter: awarded_total reaching the limit closes it without a full flag, with the real limit", async () => {
  const r = await runCounter(en, { limit: 500, awarded_total: 500 });
  assert.ok(r.full); assert.ok(r.steps);
  const z = await runCounter(zh, { limit: 200, awarded_total: 200 });
  assert.match(z.text, /^200\/200 · /); assert.doesNotMatch(z.text, /500/);
  assert.match((await runCounter(en, { limit: 200, awarded_total: 200 })).text, /^200\/200 · /);
});

test("counter: full=true alone closes the offer; the string \"false\" does not", async () => {
  assert.ok((await runCounter(en, { full: true })).full);
  const r = await runCounter(en, { full: "false", awarded_total: 3 });
  assert.equal(r.full, false); assert.equal(r.text, "497 of 500 places left");
  assert.equal((await runCounter(en, { awarded_total: -1 })).text, (await runCounter(en, null)).text);
});

test("counter: an open page checks again every minute until the places are gone, then stops", async () => {
  const open = loadPage(en, { early: { limit: 500, awarded_total: 499 } }); await open.finished;
  await new Promise((r) => globalThis.setTimeout(r, 5));
  assert.deepEqual(open.timers.map((t) => t.ms), [60000]);
  const pre = loadPage(en, { early: 404 }); await pre.finished; await new Promise((r) => globalThis.setTimeout(r, 5));
  assert.deepEqual(pre.timers.map((t) => t.ms), [60000]);
  const full = loadPage(en, { early: { limit: 500, awarded_total: 500 } }); await full.finished; await new Promise((r) => globalThis.setTimeout(r, 5));
  assert.equal(full.timers.length, 0);
});

test("hidden elements stay hidden even when their class sets a display", () => {
  assert.match(read("assets/site.css"), /\[hidden\]\{display:none!important\}/);
});

test("copy buttons restore their own label after repeated clicks", async () => {
  for (const h of [en, zh]) {
    const p = loadPage(h, { early: 404 }); await p.finished;
    const [b] = p.buttons, label = b.textContent;
    b.click(); await new Promise((r) => globalThis.setTimeout(r, 1));
    b.click(); await new Promise((r) => globalThis.setTimeout(r, 1));
    assert.equal(b.textContent, b.dataset.done);
    for (const t of p.timers.filter((t) => t.ms < 60000)) t.f();
    assert.equal(b.textContent, label);
  }
});

test("index.html and zh/index.html are exactly what site/build.py generates", async () => {
  const { execFileSync } = await import("node:child_process");
  const { mkdtempSync, mkdirSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const out = mkdtempSync(`${tmpdir()}/site-`); mkdirSync(`${out}/zh`);
  execFileSync("python3", [fileURLToPath(new URL("../site/build.py", import.meta.url)), out]);
  assert.equal(readFileSync(`${out}/index.html`, "utf8"), en, "run python3 site/build.py");
  assert.equal(readFileSync(`${out}/zh/index.html`, "utf8"), zh, "run python3 site/build.py");
});

test("home: the Early Claim mark reads as a limit, not a number, and keeps its spacing", () => {
  for (const f of ["../index.html", "../zh/index.html"]) {
    const html = readFileSync(new URL(f, import.meta.url), "utf8");
    const mark = html.match(/<p class="emark"[^>]*>.*?<b>([^<]+)<\/b>/)[1];
    assert.ok(!/#\d/.test(mark), mark);
    assert.match(mark, /500/);
  }
  const css = readFileSync(new URL("../assets/site.css", import.meta.url), "utf8");
  assert.match(css, /\.emark\+\.lead2\{margin-top:0\}/);
});

test("home: search engines learn the brand from structured data, one organization on both languages", () => {
  const orgs = [];
  for (const [k, html] of Object.entries(pages)) {
    const blocks = [...html.matchAll(/<script type="application\/ld\+json">(.*?)<\/script>/gs)];
    assert.equal(blocks.length, 1, k);
    const g = JSON.parse(blocks[0][1])["@graph"];
    const org = g.find((x) => x["@type"] === "Organization"), site = g.find((x) => x["@type"] === "WebSite");
    assert.equal(org.name, "Synthfide");
    for (const u of ["https://github.com/synthfide/synthfide", "https://x.com/synthfide", "https://www.npmjs.com/package/synthfide-mcp"]) assert.ok(org.sameAs.includes(u), u);
    const canon = html.match(/<link rel="canonical" href="([^"]+)"/)[1];
    assert.equal(site.url, canon, k);
    assert.equal(site.publisher["@id"], org["@id"]);
    assert.equal(site.inLanguage, html.match(/<html lang="([^"]+)"/)[1]);
    assert.ok(existsSync(new URL(`..${new URL(org.logo).pathname}`, import.meta.url)), org.logo);
    orgs.push(JSON.stringify(org));
  }
  assert.equal(orgs[0], orgs[1]);
});
