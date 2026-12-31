import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const js = readFileSync(new URL("../mcp-score/static/mcp.js", import.meta.url), "utf8");
const site = "https://synthfide.com",
  name = "io.github.demo/Team/tool",
  page = site + "/mcp/s/" + name + "/";
const share = page + "?from=share";

// Run the clipboard and server scripts, stopping before the live claim service.
async function render(overrides = {}, rules = {}) {
  const side = {},
    checks = {},
    copied = [],
    images = [],
    buttons = {};
  const html = {
    lang: "en",
    getAttribute() {
      return this.lang;
    },
  };
  const panel = {
    querySelector(selector) {
      assert.ok(side.innerHTML.includes(selector.slice(1, -1)), selector);
      return {
        addEventListener(event, fn) {
          buttons[selector] = fn;
        },
        dataset: {},
      };
    },
    appendChild(img) {
      images.push(img);
    },
  };
  const doc = {
    documentElement: html,
    getElementById: (id) => ({ side, checks })[id],
    querySelectorAll: () => [],
    querySelector(s) {
      if (s === ".srv") return { getAttribute: () => "" };
      if (s === "#side .share" && side.innerHTML.includes('class="card share"')) return panel;
      return null;
    },
    createElement(tag) {
      return {
        tag,
        after(a) {
          this.link = a;
        },
        remove() {
          this.removed = true;
        },
      };
    },
  };
  const win = { SF_RULES: { site, groups: [], checks: [], ...rules } };
  const fetch = async () => ({
    ok: true,
    json: async () => ({ name, score: 0, claim: false, tips: [], ...overrides }),
  });
  const nav = { clipboard: { writeText: async (t) => copied.push(t) } };
  new Function("document", "window", "fetch", "navigator", "setTimeout", js.slice(0, js.indexOf("// Claim:")))(
    doc,
    win,
    fetch,
    nav,
    () => {},
  );
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(side.innerHTML);
  return { html, side, checks, buttons, copied, images, doc, nav, win };
}

test("missing checks use the gap wording only for unmet checks", async () => {
  const rules = {
    groups: [["g", "Docs", "文档"]],
    checks: [
      [
        "versions",
        "g",
        5,
        "Version history published",
        "已公开版本记录",
        "No public version history found",
        "没找到公开的版本记录",
      ],
    ],
  };
  for (const versions of ["miss", "pass"]) {
    const { checks } = await render({ status: { versions }, evidence: {} }, rules);
    assert.equal(checks.innerHTML.includes("No public version history found"), versions === "miss");
    assert.equal(checks.innerHTML.includes("没找到公开的版本记录"), versions === "miss");
    assert.equal(checks.innerHTML.includes("已公开版本记录"), versions === "pass");
  }
});

test("failed copies leave the full text selected for manual copying", async () => {
  const { html, doc, nav, win } = await render();
  const btn = {
    dataset: {},
    innerHTML: "Copy",
    closest() {
      return null;
    },
    after(node) {
      this.nextElementSibling = node;
    },
  };
  let temp,
    focused,
    selected,
    attempts = 0;
  doc.body = {
    appendChild(node) {
      temp = node;
    },
  };
  doc.createElement = (tag) => ({
    tag,
    appendChild(child) {
      this.child = child;
    },
    focus() {
      focused = this;
    },
    select() {
      selected = this;
    },
    remove() {
      if (temp === this) temp = null;
      if (btn.nextElementSibling === this) btn.nextElementSibling = null;
    },
  });
  nav.clipboard.writeText = async () => {
    throw Error("denied");
  };
  for (const [lang, hint] of [
    ["en", "Copy this text manually"],
    ["zh-CN", "请手动复制这段文字"],
  ]) {
    html.lang = lang;
    doc.execCommand = () => {
      attempts++;
      if (lang === "zh-CN") throw Error("denied");
      return false;
    };
    const value = lang + "\n<example> & " + share;
    await win.SF_copy(value, btn);
    const label = btn.nextElementSibling;
    assert.ok(label);
    assert.equal(label.tag, "label");
    assert.equal(label.textContent, hint);
    assert.equal(label.child.tag, "textarea");
    assert.equal(label.child.value, value);
    assert.equal(label.child.readOnly, true);
    assert.equal(focused, label.child);
    assert.equal(selected, label.child);
    assert.equal(temp, null);
    assert.notEqual(btn.textContent, lang === "en" ? "Copied" : "已复制");
  }
  assert.equal(attempts, 2);
  doc.execCommand = () => true;
  await win.SF_copy(share, btn);
  assert.equal(btn.textContent, "已复制");
  assert.equal(btn.nextElementSibling, null);
  assert.equal(temp, null);
});

test("any visitor can copy a localized README badge and score, including zero", async () => {
  for (const claim of [false, true]) {
    const { html, buttons, copied, images, side } = await render({ claim });
    assert.equal(images.length, 0);
    assert.match(side.innerHTML, /Copy README badge.*复制 README 徽章/);
    assert.match(side.innerHTML, /Copy share text.*复制分享文字/);
    assert.equal(side.innerHTML.split(encodeURIComponent(share)).length - 1, 2);
    buttons["[data-share-copy]"]();
    for (const lang of ["en", "zh-CN"]) {
      html.lang = lang;
      buttons["[data-share-badge]"]();
      buttons["[data-share-text]"]();
    }
    assert.deepEqual(copied, [
      share,
      "[![Synthfide MCP Transparency Score](" + site + "/mcp/badge/" + name + ".svg)](" + page + "?from=badge)",
      name + " scored 0/100 for MCP transparency on Synthfide.\n" + share,
      "[![Synthfide MCP 透明度分](" + site + "/mcp/badge/zh/" + name + ".svg)](" + page + "?from=badge)",
      name + " 在 Synthfide 的 MCP 透明度评分为 0/100。\n" + share,
    ]);
  }
  const pending = await render({ score: null });
  assert.doesNotMatch(pending.side.innerHTML, /data-share-/);
});

test("a published score uses the current value and one server link", async () => {
  const { buttons, copied } = await render({ score: 87 });
  buttons["[data-share-text]"]();
  assert.deepEqual(copied, [name + " scored 87/100 for MCP transparency on Synthfide.\n" + share]);
  assert.equal(copied[0].match(/https:\/\//g).length, 1);
});

test("only loaded cards get a download in their own language", async () => {
  const card = { en: site + "/mcp/card/en/" + name + ".jpg?v=1", zh: site + "/mcp/card/zh/" + name + ".jpg?v=1" };
  const { images } = await render({ card });
  assert.equal(images.length, 2);
  for (const img of images) {
    assert.equal(img.link, undefined);
    img.onload();
    const zh = img.lang === "zh-CN";
    assert.equal(img.link.tag, "a");
    assert.equal(img.link.lang, img.lang);
    assert.equal(img.link.href, zh ? card.zh : card.en);
    assert.ok(img.link.download);
    assert.equal(img.link.textContent, zh ? "下载卡片图" : "Download score card");
  }
  const partial = await render({ card: { zh: card.zh } });
  assert.equal(partial.images.length, 1);
  const [img] = partial.images;
  img.onerror();
  assert.ok(img.removed);
  assert.equal(img.link, undefined);
});
