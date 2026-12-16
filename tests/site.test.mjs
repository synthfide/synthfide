// Site checks: run with `node --test tests/*.test.mjs` (no dependencies).
// 官网检查：`node --test tests/*.test.mjs`，不需要安装任何依赖。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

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

test("rules version and tiers match across pages and the score rules", () => {
  const ver = (h) => h.match(/v(\d+\.\d+)/)[1];
  assert.equal(ver(zh), ver(en));
  const rules = ["mcp-score/README.md"].filter((p) => existsSync(new URL(`../${p}`, import.meta.url)));
  for (const p of rules) assert.match(read(p), new RegExp(`rules v${ver(en).replace(".", "\\.")}`), p);
  const ranges = (h) => [...h.matchAll(/<div class="tier t\d"><b>[^<]+<\/b><span>([^<]+)<\/span>/g)].map((m) => m[1]).slice(1);
  assert.deepEqual(ranges(en), ["98–100", "90–97", "80–89", "60–79", "0–59"]);
  assert.deepEqual(ranges(zh), ranges(en));
});

// The Early Claim counter, run against a minimal DOM.
function runCounter(html, early) {
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const counterTag = html.match(/<div class="counter" data-live="([^"]*)" data-full="([^"]*)"><span class="st on">([^<]*)<\/span>/);
  const unescape = (s) => s.replace(/&quot;/g, '"').replace(/&amp;/g, "&");
  const cls = (init) => { const s = new Set(init); return { add: (x) => s.add(x), remove: (x) => s.delete(x), has: (x) => s.has(x) }; };
  const st = { textContent: counterTag[3], classList: cls(["st", "on"]) };
  const bar = { style: {} }, bw = { hidden: true, firstChild: { nodeType: 3 }, querySelector: () => bar };
  const counter = { dataset: { live: unescape(counterTag[1]), full: unescape(counterTag[2]) }, classList: cls(["counter"]), querySelector: (q) => (q === ".st" ? st : bw) };
  const els = { ".steps": { hidden: false }, ".prompt.claim": { hidden: false } };
  const hidden = Object.values(els);
  const document = { querySelector: (q) => (q === ".counter" ? counter : null), querySelectorAll: (q) => q.split(",").map((x) => els[x.trim()]).filter(Boolean) };
  let done;
  const finished = new Promise((r) => (done = r));
  const fetch = async () => { setTimeout(done, 10); if (early === null) throw new Error("offline"); return { ok: early !== 404, json: async () => early }; };
  new Function("document", "fetch", "window", script)(document, fetch, { fetch });
  return finished.then(() => ({ text: st.textContent, bar: bw.hidden ? null : bar.style.width, stepsHidden: hidden.every((x) => x.hidden), full: counter.classList.has("full"), pre: counterTag[3] }));
}
const fixture = (n) => JSON.parse(readFileSync(new URL(`../mcp-server/test/fixtures/api/${n}`, import.meta.url), "utf8"));

test("counter: before launch it keeps the 'opens at launch' text", async () => {
  for (const early of [null, 404, { limit: 500 }]) { const r = await runCounter(en, early); assert.equal(r.text, r.pre); assert.equal(r.stepsHidden, false); }
});

test("counter: shows places taken from awarded_total", async () => {
  const r = await runCounter(en, fixture("early.json"));
  assert.equal(r.text, "1 of 500 places taken"); assert.equal(r.bar, "0.2%"); assert.equal(r.stepsHidden, false);
  assert.equal((await runCounter(en, { limit: 200, awarded_total: 100 })).text, "100 of 200 places taken");
  assert.equal((await runCounter(en, { limit: 200, awarded_total: 100 })).bar, "50%");
  assert.equal((await runCounter(en, { awarded_total: 0, taken: 12 })).text, "0 of 500 places taken");
  assert.equal((await runCounter(zh, fixture("early.json"))).text, "已领 1 / 500 席");
  assert.equal((await runCounter(en, { limit: 500, claimed: 7 })).text, "7 of 500 places taken");
});

test("counter: when full it says closed and hides the claim steps, even after some claims ended", async () => {
  const full = fixture("early.full.json");
  assert.ok(full.active_total < full.awarded_total);
  for (const html of [en, zh]) { const r = await runCounter(html, full); assert.ok(r.full); assert.match(r.text, /500\/500/); assert.ok(r.stepsHidden); }
});

test("counter: full=true alone closes the offer; the string \"false\" does not", async () => {
  assert.ok((await runCounter(en, { full: true })).full);
  const r = await runCounter(en, { full: "false", awarded_total: 3 });
  assert.equal(r.full, false); assert.equal(r.text, "3 of 500 places taken");
  assert.equal((await runCounter(en, { awarded_total: -1 })).text, (await runCounter(en, null)).text);
});

test("hidden elements stay hidden even when their class sets a display", () => {
  assert.match(read("assets/site.css"), /\[hidden\]\{display:none!important\}/);
});

test("copy buttons restore their own label after repeated clicks", () => {
  for (const h of [en, zh]) assert.match(h, /b\.dataset\.label\|\|\(b\.dataset\.label=b\.textContent\)/);
});

test("index.html and zh/index.html are exactly what site/build.py generates", async () => {
  const { execFileSync } = await import("node:child_process");
  const { mkdtempSync, mkdirSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const out = mkdtempSync(`${tmpdir()}/site-`); mkdirSync(`${out}/zh`);
  try { execFileSync("python3", [new URL("../site/build.py", import.meta.url).pathname, out]); } catch (e) { if (e.code === "ENOENT") return; throw e; }
  assert.equal(readFileSync(`${out}/index.html`, "utf8"), en, "run python3 site/build.py");
  assert.equal(readFileSync(`${out}/zh/index.html`, "utf8"), zh, "run python3 site/build.py");
});
