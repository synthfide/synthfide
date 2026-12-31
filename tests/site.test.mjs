// Site checks: run with `node --test tests/*.test.mjs` (no dependencies).
// 官网检查：`node --test tests/*.test.mjs`，不需要安装任何依赖。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const en = read("index.html"),
  zh = read("zh/index.html");
const pages = { en, zh };
const SPACE = JSON.parse(read("site/space.json")).open; // the spaces are open / 空间已开放

test("no crypto, chain or discount wording on public pages", () => {
  const banned =
    /x402|usdc|usdt|sepolia|crypto|wallet|stablecoin|on-chain|链上|加密|稳定币|钱包|discount|折扣|founding/i;
  for (const [k, html] of Object.entries({ ...pages, "llms.txt": read("llms.txt") }))
    assert.doesNotMatch(html, banned, k);
});

test("EN and ZH have the same sections, nav and copy buttons", () => {
  const ids = (h) => [...h.matchAll(/<section id="([^"]+)"/g)].map((m) => m[1]);
  const nav = (h) =>
    [...h.match(/<nav[^>]*>(.*?)<\/nav>/s)[1].matchAll(/href="([^"]+)"/g)].map((m) => m[1].replace(/^\.\.\//, "./"));
  const copies = (h) => (h.match(/class="copy"/g) ?? []).length;
  assert.deepEqual(ids(zh), ids(en));
  assert.deepEqual(ids(en), ["lookup", "how", "coverage", "medals", ...(SPACE ? ["space"] : []), "daily"]);
  for (const h of [zh, en]) {
    const hero = h.split('<section id="lookup" class="hero">')[1].split("</section>")[0];
    assert.match(
      hero,
      /class="mission".*<h1>.*class="sub".*class="hsearch".*type="submit".*id="examples".*class="free"/s,
    );
    assert.doesNotMatch(hero.replace(/<[^>]+>/g, ""), /MCP|A2A|Registry|仓库地址/);
    assert.equal((h.split('<section id="coverage">')[1].split("</section>")[0].match(/<li>/g) || []).length, 8);
    assert.match(hero, /class="free".*id="claim".*id="early".*mcp\/#claim/s);
    assert.match(h, /id="claim".*id="getid"/s);
    assert.equal(h.match(/id="claim"/g)?.length, 1);
    assert.doesNotMatch(h, /class="id-jump"/);
    assert.doesNotMatch(h.match(/data-live="([^"]*)"/)[1], /MCP|A2A|Registry/);
    assert.equal(copies(h), 1);
  }
  assert.deepEqual(nav(zh), nav(en));
  assert.equal(copies(zh), copies(en));
});

test("the home page tells of the spaces once they are open, in both languages", () => {
  for (const h of [en, zh]) assert.equal(h.includes("id.synthfide.com/space/"), SPACE);
  const made = JSON.parse(
    execFileSync(
      process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"),
      [
        "-B",
        "-X",
        "utf8",
        "-c",
        'import json,sys;sys.path.insert(0,"mcp-score");from tools_nav import space_card as c;print(json.dumps([c("./",lambda e,z:e,1),c("../",lambda e,z:z,1),c("./",lambda e,z:e,0)]))',
      ],
      { cwd: fileURLToPath(new URL("..", import.meta.url)), encoding: "utf8" },
    ),
  );
  assert.match(
    made[0],
    /<section id="space">.*\.\/assets\/space\.webp.*Say it\. Build it together\..*href="https:\/\/id\.synthfide\.com\/space\/"/s,
  );
  assert.match(made[1], /说出想法，一起创造.*看看空间/s);
  assert.equal(made[2], "");
  assert.ok(existsSync(new URL("../assets/space.webp", import.meta.url)));
});

test("every in-page link points to a section that exists", () => {
  for (const [k, h] of Object.entries(pages)) {
    const ids = new Set([...h.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]));
    for (const [, a] of h.matchAll(/href="#([^"]+)"/g)) assert.ok(ids.has(a), `${k}: #${a}`);
    for (const [, a] of h.matchAll(/aria-controls="([^"]+)"/g)) assert.ok(ids.has(a), `${k}: copy target ${a}`);
  }
});

test("direct and restored home visits carry the displayed language to the next page", () => {
  for (const [html, lang, other] of [
    [en, "en", "zh-CN"],
    [zh, "zh-CN", "en"],
  ]) {
    const script = html.match(/<script data-part="home-language">([\s\S]*?)<\/script>/)[1];
    const run = new Function("document", "window", "localStorage", script);
    const events = {},
      target = {
        addEventListener(name, fn) {
          events[name] = fn;
        },
      };
    const doc = { ...target, documentElement: { lang } };
    for (const previous of [null, other]) {
      const state = { "sf-lang": previous };
      run(doc, target, {
        setItem(k, v) {
          state[k] = v;
        },
      });
      assert.equal(state["sf-lang"], lang);
      for (const name of ["pageshow", "click", "auxclick"]) {
        state["sf-lang"] = other;
        events[name]({ persisted: true, target: { closest: () => true } });
        assert.equal(state["sf-lang"], lang);
      }
    }
    assert.doesNotThrow(() =>
      run(doc, target, {
        setItem() {
          throw Error("blocked");
        },
      }),
    );
  }
});

test("language switch and hreflang are correct", () => {
  assert.match(en, /<html lang="en">/);
  assert.match(zh, /<html lang="zh-CN">/);
  assert.match(en, /href="\.\/zh\/" hreflang="zh-CN"/);
  assert.match(zh, /href="\.\.\/" hreflang="en"/);
  for (const h of [en, zh]) {
    assert.match(h, /hreflang="en" href="https:\/\/synthfide\.com\/"/);
    assert.match(h, /hreflang="zh-CN" href="https:\/\/synthfide\.com\/zh\/"/);
  }
});

test("rules version matches across pages and the score rules", () => {
  const ver = (h) => h.match(/v(\d+\.\d+)/)[1];
  assert.equal(ver(zh), ver(en));
  const rules = ["mcp-score/README.md", "mcp-score/README.zh.md"];
  for (const p of rules) assert.match(read(p), new RegExp(`(rules|规则) v${ver(en).replace(".", "\\.")}`), p);
});

test("the home pages point to the full scoring rules instead of repeating them", () => {
  for (const h of [en, zh]) {
    assert.match(h, /href="[^"]*mcp\/#how"/);
    assert.doesNotMatch(h, /<section id="checks">/);
    assert.doesNotMatch(h, /README (badge|徽章)/i);
  }
});
// The page script, run against a strict minimal DOM: unknown selectors find nothing.
function loadPage(html, { early, clipboard = true } = {}) {
  // The top bar and the way to an ID have small scripts of their own; this is the one that reads the places left.
  const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
    .map((m) => m[1])
    .find((x) => x.includes("mcp.synthfide.com/early"));
  const [, live, full, textContent] = html.match(/id="early"[^>]*data-live="([^"]*)" data-full="([^"]*)">([^<]*)/);
  const banner = { dataset: { live, full }, textContent };
  const buttons = [
    ...html.matchAll(
      /<button class="copy" type="button" aria-controls="([^"]+)" data-done="([^"]+)">([^<]+)<\/button>/g,
    ),
  ].map((m) => {
    return {
      textContent: m[3],
      dataset: { done: m[2] },
      getAttribute: () => m[1],
      addEventListener: (_, fn) => fn && (click = fn),
      click: () => click(),
    };
  });
  let click;
  const document = {
    querySelector: () => null,
    querySelectorAll: (q) => (q === ".copy" ? buttons : []),
    getElementById: (id) =>
      id === "early"
        ? banner
        : {
            textContent: html
              .split('id="' + id + '"')[1]
              .split(">")[1]
              .split("<")[0],
          },
  };
  const timers = [],
    requests = [],
    copied = [];
  const setTimeout = (f, ms) => timers.push({ f, ms });
  const fetch = async (url, init) => {
    requests.push({ url, init });
    if (early === null) throw new Error("offline");
    return { ok: !early.status, json: async () => early.body ?? early };
  };
  const navigator = { clipboard: clipboard ? { writeText: async (s) => copied.push(s) } : undefined };
  new Function("document", "fetch", "window", "setTimeout", "navigator", script)(
    document,
    fetch,
    { fetch },
    setTimeout,
    navigator,
  );
  return {
    finished: new Promise((resolve) => setImmediate(resolve)),
    banner,
    timers,
    requests,
    buttons,
    copied,
    fallback: textContent,
  };
}

test("banner: remaining and limit are live, unavailable counts fall back, full still allows claims", async () => {
  for (const h of [en, zh]) {
    for (const early of [
      null,
      { status: 503, body: { remaining: 0, limit: 200 } },
      {},
      { remaining: 201, limit: 200 },
      { remaining: "4", limit: 200 },
      { remaining: 0, limit: 200 },
      { remaining: 19, limit: 200, awarded_total: 1 },
    ]) {
      const p = loadPage(h, { early });
      await p.finished;
      assert.deepEqual(p.requests, [{ url: "https://mcp.synthfide.com/early", init: { cache: "no-store" } }]);
      assert.match(p.fallback, /eligibility|资格与名单/);
      if (early?.remaining === 0) assert.match(p.banner.textContent, /still claim|仍可认领/);
      else if (early?.remaining === 19) assert.match(p.banner.textContent, /200.+19/);
      else assert.equal(p.banner.textContent, p.fallback);
      assert.equal(
        p.timers.some((t) => t.ms === 60000),
        early?.remaining !== 0,
      );
    }
  }
});

test("previous hash links have real destinations without scripts and redirect on load and change", () => {
  for (const [lang, h] of Object.entries(pages)) {
    let change, dest;
    const location = { hash: "", replace: (url) => (dest = url) };
    const doc = { getElementById: (id) => ({ href: h.match(new RegExp('<a href="([^"]+)" id="' + id + '"'))[1] }) };
    const script = h.match(/<script data-part="anchors">([\s\S]*?)<\/script>/)[1];
    for (const [id, path] of Object.entries({
      add: "mcp/use/#install",
      score: "mcp/#how",
      tiers: "mcp/#tiers",
      developers: "mcp/#developers",
      agent: "mcp/#prepare",
    })) {
      location.hash = "#" + id;
      new Function("location", "window", "document", script)(
        location,
        { addEventListener: (_, f) => (change = f) },
        doc,
      );
      assert.equal(dest, (lang === "zh" ? "../" : "./") + path);
      dest = null;
      location.hash = "#early";
      change();
      assert.equal(dest, null);
      location.hash = "#" + id;
      change();
      assert.ok(dest.endsWith(path));
    }
  }
});

test("hidden elements stay hidden even when their class sets a display", () => {
  assert.match(read("assets/site.css"), /\[hidden\]\{display:none!important\}/);
});

test("copy buttons restore their own label after repeated clicks", async () => {
  for (const h of [en, zh]) {
    const p = loadPage(h, { early: 404 });
    await p.finished;
    const [b] = p.buttons,
      label = b.textContent;
    b.click();
    await new Promise((r) => globalThis.setTimeout(r, 1));
    b.click();
    await new Promise((r) => globalThis.setTimeout(r, 1));
    assert.match(p.copied[0], /share_data/);
    assert.match(p.copied[0], /check_delegation_statement/);
    assert.equal(b.textContent, b.dataset.done);
    for (const t of p.timers.filter((t) => t.ms < 60000)) t.f();
    assert.equal(b.textContent, label);
  }
});

test("index.html and zh/index.html are exactly what site/build.py generates", async (t) => {
  const { mkdirSync } = await import("node:fs");
  const { tempDir, removeTemp } = await import("./temp.mjs");
  const out = tempDir("site-");
  t.after(() => removeTemp(out));
  mkdirSync(out + "/zh");
  const build = () =>
    execFileSync(process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"), [
      "-B",
      "-X",
      "utf8",
      fileURLToPath(new URL("../site/build.py", import.meta.url)),
      out,
    ]);
  build();
  // The builder writes LF even when Git checks out the pages with CRLF on Windows.
  assert.equal(readFileSync(`${out}/index.html`, "utf8"), en.replace(/\r\n/g, "\n"), "run python3 site/build.py");
  assert.equal(readFileSync(`${out}/zh/index.html`, "utf8"), zh.replace(/\r\n/g, "\n"), "run python3 site/build.py");
  mkdirSync(out + "/agents/api", { recursive: true });
  writeFileSync(
    out + "/agents/api/index.json",
    JSON.stringify({
      fields: ["id", "name", "score"],
      agents: [
        ["low.test", "Low", 20],
        ["high.test/Case", "Top & Co", 97],
      ],
    }),
  );
  build();
  for (const path of ["/index.html", "/zh/index.html"]) {
    const html = readFileSync(out + path, "utf8");
    assert.ok(html.includes('agents/a/high.test/Case/">Top &amp; Co</a>'));
    assert.ok(html.includes('agents/a/high.test/Case/">high.test</a>'));
    assert.ok(!html.includes("low.test"));
  }
});

test("home: search engines learn the brand from structured data, one organization on both languages", () => {
  const orgs = [];
  for (const [k, html] of Object.entries(pages)) {
    const blocks = [...html.matchAll(/<script type="application\/ld\+json">(.*?)<\/script>/gs)];
    assert.equal(blocks.length, 1, k);
    const g = JSON.parse(blocks[0][1])["@graph"];
    const org = g.find((x) => x["@type"] === "Organization"),
      site = g.find((x) => x["@type"] === "WebSite");
    assert.equal(org.name, "Synthfide");
    for (const u of [
      "https://github.com/synthfide/synthfide",
      "https://x.com/synthfide",
      "https://www.npmjs.com/package/synthfide-mcp",
    ])
      assert.ok(org.sameAs.includes(u), u);
    const canon = html.match(/<link rel="canonical" href="([^"]+)"/)[1];
    assert.equal(site.url, canon, k);
    assert.equal(site.publisher["@id"], org["@id"]);
    assert.equal(site.inLanguage, html.match(/<html lang="([^"]+)"/)[1]);
    assert.ok(existsSync(new URL(`..${new URL(org.logo).pathname}`, import.meta.url)), org.logo);
    orgs.push(JSON.stringify(org));
  }
  assert.equal(orgs[0], orgs[1]);
});

test("home link and logo follow the initial and switched languages, including nested pages", () => {
  const src = read("mcp-score/static/mcp.js").split('  var sec=document.querySelector(".srv")')[0] + "})();";
  for (const root of ["/", "../", "../../../"]) {
    function element(attrs) {
      const handlers = [];
      return {
        getAttribute: (k) => attrs[k],
        setAttribute: (k, v) => (attrs[k] = v),
        addEventListener: (k, fn) => handlers.push(fn),
        click: () => handlers.forEach((fn) => fn()),
      };
    }
    const html = element({ "data-lang": "zh-CN" }),
      logo = element({ href: root }),
      home = element({ href: root });
    const toggles = ["en", "zh-CN"].map((l) => element({ "data-set-lang": l }));
    const document = {
      documentElement: html,
      getElementById: () => null,
      querySelector: () => null,
      querySelectorAll: (s) => (s === "[data-set-lang]" ? toggles : s.includes(".logo") ? [logo, home] : []),
    };
    new Function("document", "window", src)(document, {});
    for (const [button, suffix] of [
      [null, "zh/"],
      [toggles[0], ""],
      [toggles[1], "zh/"],
      [toggles[1], "zh/"],
    ]) {
      button?.click();
      for (const link of [logo, home]) assert.equal(link.getAttribute("href"), root + suffix);
    }
  }
  assert.match(zh, /<nav id="mainnav"[^>]*><a href="\.\/">首页<\/a>/);
});

test("home footer links to the signed daily records in both languages", () => {
  assert.match(en, /<a href="\.\/mcp\/archive\/">Signed daily records<\/a>/);
  assert.match(zh, /<a href="\.\.\/mcp\/archive\/">每日签名记录<\/a>/);
});

test("home footer links to our Glama listing in both languages", () => {
  // awesome-remote-mcp-servers only lists sites that do
  for (const h of [en, zh])
    assert.match(
      h.split("<footer")[1],
      /<a href="https:\/\/glama\.ai\/mcp\/connectors\/io\.github\.synthfide\/synthfide-mcp">Glama<\/a>/,
    );
});

test("home shows the six medals, each linked to the tier rules, in both languages", () => {
  for (const [h, names] of [
    [
      en,
      ["Diamond · Galaxy", "Platinum · Nebula", "Gold · Sun", "Silver · Moon", "Bronze · Meteor", "Starter · Stardust"],
    ],
    [zh, ["钻石 · 银河", "铂金 · 星云", "黄金 · 太阳", "白银 · 月亮", "青铜 · 陨石", "起步 · 星尘"]],
  ]) {
    const row = h.split('<div class="tierrow">')[1].split("</div>")[0];
    assert.deepEqual(
      [...row.matchAll(/<b>([^<]+)<\/b>/g)].map((m) => m[1]),
      names,
    );
    assert.equal((row.match(/mcp\/#tiers"/g) || []).length, 6);
    for (const k of ["diamond", "platinum", "gold", "silver", "bronze", "starter"])
      assert.match(row, new RegExp(`assets/planets/${k}-large\\.webp`));
  }
});

test("home explains how the score works and links the full rules and the ecosystem report", () => {
  for (const h of [en, zh]) {
    const how = h.split('<section id="how">')[1].split('<div class="duo">')[0];
    assert.equal((how.match(/class="gt"/g) || []).length, 4);
    assert.doesNotMatch(how, /howcards/);
    assert.match(how, /mcp\/#how">/);
    assert.match(how, /mcp\/report\/">/);
    assert.match(how, /<b>12<\/b>.*<b>6<\/b>/s);
  }
});

test("on the left-aligned MCP and agent pages, examples and the card-address box line up with the search box", () => {
  const site = read("assets/site.css"),
    mcp = read("mcp-score/static/mcp.css"),
    agents = read("agents/agents.css");
  const box = site.match(/\.hsearch\{max-width:(\d+)px/)[1];
  const rule = mcp.match(/([^}]*#examples[^{]*)\{margin-left:0\}/);
  assert.ok(rule && rule[1].includes(".mhero #examples"), "examples start at the search box's left edge");
  assert.equal(
    agents.match(/details#who\{max-width:(\d+)px/)[1],
    box,
    "the card-address box is as wide as the search box",
  );
});

test("every page has the tab icon made from the logo, in each size a tab uses", () => {
  const icon = readFileSync(new URL("../assets/favicon.ico", import.meta.url)),
    sizes = [];
  for (let i = 0; i < icon.readUInt16LE(4); i++) sizes.push(icon[6 + 16 * i]);
  assert.deepEqual(
    sizes.sort((a, b) => a - b),
    [16, 24, 32, 48],
  );
  for (const f of [
    "index.html",
    "zh/index.html",
    "404.html",
    "privacy/index.html",
    "terms/index.html",
    "explorers/index.html",
    "records/index.html",
    "check-first/index.html",
    "mcp-score/build.py",
  ]) {
    const links = readFileSync(new URL(`../${f}`, import.meta.url), "utf8").match(/<link rel="icon"[^>]*>/g);
    assert.equal(links?.length, 1, f);
    assert.match(links[0], /favicon\.ico/, f);
  }
});

test("every page shows the same logo, at one size, and the old one is gone", () => {
  const files = [
    "index.html",
    "zh/index.html",
    "404.html",
    "privacy/index.html",
    "terms/index.html",
    "explorers/index.html",
    "records/index.html",
    "check-first/index.html",
    "mcp-score/build.py",
  ];
  for (const f of files) {
    const s = readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
    const mark = s.match(/<img class="mark"[^>]*>/)?.[0] ?? "";
    assert.match(mark, /assets\/logo\.webp"/, f);
    assert.match(mark, /width="36" height="36"/, f);
  }
  assert.ok(existsSync(new URL("../assets/logo.webp", import.meta.url)));
  for (const f of [
    ...files,
    "mcp-score/badge.py",
    "mcp-score/card.py",
    "assets/icon.svg",
    "assets/icon-light.svg",
    "assets/lockup-light.svg",
    "assets/lockup-dark.svg",
    "assets/lockup-dark-compact.svg",
  ])
    assert.doesNotMatch(readFileSync(new URL(`../${f}`, import.meta.url), "utf8"), /M?50,\s?44/, f);
});
