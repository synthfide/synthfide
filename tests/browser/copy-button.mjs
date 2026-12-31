// A copy button keeps its distance from the text it copies, with the styles the pages really use.
// Run: node --test tests/browser/copy-button.mjs (needs playwright or playwright-core, and Chrome)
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
const styles = {
  legacy: ["assets/site.css", "mcp-score/static/mcp.css", "agents/agents.css"],
  dawn: ["assets/dawn.css", "mcp-score/static/dawn.css", "agents/dawn.css"],
};
const css = (files) => files.map((p) => readFileSync(new URL("../../" + p, import.meta.url), "utf8")).join("\n");
const text =
    '<pre lang="en">{ "agents": ["https://your-domain/.well-known/agent-card.json"] }</pre><pre lang="zh-CN">把这段话发给你的智能体</pre>',
  button = '<button class="copy" type="button">Copy</button>';
// The places where a script puts the button below the text, and the box with the button on top.
const places = {
  plain: text + button,
  aside: `<aside>${text}${button}</aside>`,
  fixes: `<div class="fixes"><details open><summary>x</summary>${text}${button}</details></div>`,
  box: `<div class="prompt code"><div class="bar"><b>synthfide.json</b>${button}</div><pre class="codeblk">{ "agents": [] }</pre></div>`,
};
const browser = await chromium.launch({ channel: process.env.CHROME });
test.after(() => browser.close());

for (const [theme, files] of Object.entries(styles))
  for (const lang of ["en", "zh-CN"])
    for (const width of [390, 1100])
      test(`${theme}, ${lang}, ${width} wide: every copy button is at least 8 pixels from its text`, async () => {
        const page = await browser.newPage({ viewport: { width, height: 800 } });
        for (const [name, html] of Object.entries(places)) {
          await page.setContent(
            `<!doctype html><html lang="${lang}"><style>${css(files)}</style><body>${html}</body></html>`,
          );
          const gap = await page.evaluate(() => {
            const b = document.querySelector(".copy").getBoundingClientRect(),
              all = [...document.querySelectorAll("pre")].map((p) => p.getBoundingClientRect()).filter((r) => r.height);
            return Math.min(...all.map((r) => Math.max(b.top - r.bottom, r.top - b.bottom)));
          });
          assert.ok(gap >= 8, `${name}: ${gap}`);
        }
        await page.close();
      });
