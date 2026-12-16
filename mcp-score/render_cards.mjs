// Render score cards: node render_cards.mjs CARDS_DIR/jobs.json
// Each job is [html file, jpg path]. 1200x630 JPEG (quality 88, about 70 KB).
import { readFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const jobs = JSON.parse(readFileSync(process.argv[2], "utf8"));
const browser = await chromium.launch();
let next = 0, done = 0, failed = 0;
async function worker() {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  // Cards are self-contained: block every request except local files (fonts).
  await page.route("**/*", (r) => (r.request().url().startsWith("file://") ? r.continue() : r.abort()));
  while (next < jobs.length) {
    const [src, out] = jobs[next++];
    try {
      await page.goto(pathToFileURL(src).href, { waitUntil: "load" });
      await page.evaluate(() => document.fonts.ready);
      mkdirSync(dirname(out), { recursive: true });
      await page.screenshot({ path: out, type: "jpeg", quality: 88 });
      done++;
    } catch (e) {
      failed++;
      console.error("card failed:", src, e.message);
    }
  }
}
await Promise.all(Array.from({ length: 4 }, worker));
await browser.close();
console.log(`cards: ${done} rendered, ${failed} failed`);
if (failed > Math.max(5, jobs.length * 0.01)) process.exit(1);
