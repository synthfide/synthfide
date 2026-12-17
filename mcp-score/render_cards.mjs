// Render the 3D scene pictures for score cards: node render_cards.mjs CARDS_DIR/scenes.json
// Each job is [scene data, png path]. A scene depends only on the tier and which check groups are
// complete, so there are at most 7 x 16 of them; card.py then draws each card's text on its scene.
// WebGL runs through SwiftShader, so no GPU is needed. Needs the npm packages playwright and three.
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync } from "node:fs";
import { dirname, join, normalize, extname } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const HERE = dirname(fileURLToPath(import.meta.url));
const THREE_DIR = process.env.THREE_DIR || dirname(dirname(require.resolve("three")));
const TYPES = { ".html": "text/html", ".js": "text/javascript" };
const jobs = JSON.parse(readFileSync(process.argv[2], "utf8"));

function local(url) {
  const p = decodeURIComponent(new URL(url).pathname);
  const pick = (root, rest) => { const f = normalize(join(root, rest)); return f.startsWith(root) && existsSync(f) && statSync(f).isFile() ? f : null; };
  if (p === "/card.html") return join(HERE, "card3d.html");
  if (p.startsWith("/three/")) return pick(THREE_DIR, p.slice(7));
  return null;
}

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
// Only the page and three.js are served; every other request is refused.
await page.route("**/*", (r) => {
  const u = r.request().url(), f = u.startsWith("https://card.local/") ? local(u) : null;
  return f ? r.fulfill({ body: readFileSync(f), contentType: TYPES[extname(f)] || "application/octet-stream" }) : r.abort();
});
await page.goto("https://card.local/card.html");
await page.waitForFunction(() => typeof window.renderCard === "function", null, { timeout: 120000 });
for (const [data, out] of jobs) {
  await page.evaluate((d) => window.renderCard(d), data);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, await page.screenshot({ type: "png" }));
}
await browser.close();
console.log(`scenes: ${jobs.length} rendered`);
