// Render score cards: node render_cards.mjs CARDS_DIR/jobs.json
// Each job is [card data, jpg path]. Every worker loads card3d.html once and draws cards in turn
// (WebGL through SwiftShader, so no GPU is needed). Output: 1200x630 JPEG, at most 100 KB.
// Needs the npm packages playwright and three (THREE_DIR, default: resolved from NODE_PATH).
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync, copyFileSync, readdirSync, rmSync } from "node:fs";
import { dirname, join, normalize, extname } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const HERE = dirname(fileURLToPath(import.meta.url));
const THREE_DIR = process.env.THREE_DIR || dirname(dirname(require.resolve("three")));
const FONTS = join(HERE, "..", "assets", "fonts");
const MAX_BYTES = 100_000;
const jobs = JSON.parse(readFileSync(process.argv[2], "utf8"));
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".woff2": "font/woff2" };

function local(url) {
  const p = decodeURIComponent(new URL(url).pathname);
  const pick = (root, rest) => { const f = normalize(join(root, rest)); return f.startsWith(root) && existsSync(f) && statSync(f).isFile() ? f : null; };
  if (p === "/card.html") return join(HERE, "card3d.html");
  if (p.startsWith("/fonts/")) return pick(FONTS, p.slice(7));
  if (p.startsWith("/three/")) return pick(THREE_DIR, p.slice(7));
  return null;
}

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
let next = 0, done = 0, failed = 0;
async function worker() {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  // Cards are self-contained: only the page, its fonts and three.js are served; everything else is refused.
  await page.route("**/*", (r) => {
    const u = r.request().url(), f = u.startsWith("https://card.local/") ? local(u) : null;
    return f ? r.fulfill({ body: readFileSync(f), contentType: TYPES[extname(f)] || "application/octet-stream" }) : r.abort();
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("https://card.local/card.html");
  await page.waitForFunction(() => typeof window.renderCard === "function", null, { timeout: 120000 });
  while (next < jobs.length) {
    const [data, out] = jobs[next++];
    try {
      await page.evaluate((d) => window.renderCard(d), data);
      mkdirSync(dirname(out), { recursive: true });
      let ok = false;
      for (const quality of [86, 80, 74, 68]) {
        const buf = await page.screenshot({ type: "jpeg", quality });
        if (buf.length <= MAX_BYTES || quality === 68) { writeFileSync(out, buf); ok = buf.length <= MAX_BYTES; break; }
      }
      if (!ok) console.error("card over 100 KB:", out);
      done++;
    } catch (e) {
      failed++;
      console.error("card failed:", out, e.message, errors.splice(0).join(" | "));
    }
  }
}
await Promise.all(Array.from({ length: Number(process.env.CARD_WORKERS || 4) }, worker));
await browser.close();
console.log(`cards: ${done} rendered, ${failed} failed`);
if (failed > Math.max(5, jobs.length * 0.01)) process.exit(1);

// Copy the current version of every card into the site and drop cache files no card uses any more.
const copyList = join(dirname(process.argv[2]), "copy.json");
if (existsSync(copyList)) {
  const keep = new Set();
  let copied = 0;
  for (const [cache, dst] of JSON.parse(readFileSync(copyList, "utf8"))) {
    keep.add(normalize(cache));
    if (!existsSync(cache)) continue;
    mkdirSync(dirname(dst), { recursive: true }); copyFileSync(cache, dst); copied++;
  }
  const root = join(dirname(process.argv[2]), "cache");
  const walk = (d) => existsSync(d) ? readdirSync(d, { withFileTypes: true }).forEach((e) => {
    const f = join(d, e.name); if (e.isDirectory()) walk(f); else if (!keep.has(normalize(f))) rmSync(f); }) : null;
  walk(root);
  console.log(`cards: ${copied} copied into the site`);
}
