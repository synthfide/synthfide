// Home box: paste a name, link or install command and get one plain sentence in place (assets/search.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (f) => readFileSync(new URL("../" + f, import.meta.url), "utf8");
const js = read("assets/search.js").replace(/\r\n/g, "\n");
const pages = { en: read("index.html"), zh: read("zh/index.html") };

test("home: both languages have the answer box and the built script, with no placeholder left", () => {
  for (const [k, html] of Object.entries(pages)) {
    assert.match(html, /<div class="verdict" id="hv" role="status" aria-live="polite" hidden><\/div>/, k);
    assert.doesNotMatch(html, /__(ROOT|LANG|WORDS)__/, k);
    assert.doesNotMatch(html, /<script[^>]*src="[^"]*(?:mcp|search)\.js/);
    assert.equal(html.match(/<script data-part="search">([\s\S]*?)<\/script>/)[1].replace(/\r\n/g, "\n"), js);
    assert.ok(html.includes('data-root="' + (k === "en" ? "./" : "../") + '"'));
  }
  assert.match(pages.zh, /输入名称、网址、安装命令或编号/);
  assert.match(pages.en, /Enter a name, URL, install command or ID/);
});

test("home: the examples show tool names, an install command and agent profiles, each one tap away", () => {
  for (const [k, html] of Object.entries(pages)) {
    const ex = [...html.matchAll(/<a href="[^"]*" data-n="([^"]+)">/g)].map((m) => m[1]);
    assert.ok(ex.includes("com.stripe/mcp"), k);
    assert.ok(
      ex.some((n) => n.startsWith("npx ")),
      k,
    );
    const agents = [
      ...html
        .split('id="examples"')[1]
        .split("</div>")[0]
        .matchAll(/agents\/a\/[^"]+">([^<]+)</g),
    ].map((m) => m[1].toLowerCase());
    assert.ok(agents.length, k);
    assert.equal(new Set(agents).size, agents.length, k); // the same words never show twice
  }
});

test("home: the answer is set as text only, from the check service, and only synthfide.com pages are linked", () => {
  assert.doesNotMatch(js, /innerHTML|insertAdjacentHTML|outerHTML|document\.write/);
  assert.match(js, /\/\^https:\\\/\\\/synthfide\\\.com\\\/\/\.test\(d\.page\)/);
  assert.match(js, /LEVELS=\/\^\(go\|ok\|look\|stop\|wait\|pick\|none\)\$\//); // an unknown level never becomes a class name
});

test("home: a late answer never replaces a newer one", () => {
  assert.match(js, /var my=\+\+seq/);
  assert.match(js, /if\(my===seq\)render/);
});

test("home: what is typed goes in the request body, never in an address", () => {
  assert.match(
    js,
    /fetch\('https:\/\/mcp\.synthfide\.com\/check',\{method:'POST',headers:\{'content-type':'text\/plain'\},body:JSON\.stringify\(\{target:t,lang:lang,intent:'verify'\}\)\}\)/,
  );
  assert.doesNotMatch(js, /check\?target=/);
});

test("home: changing the text clears the answer; a copy that fails is never called copied", () => {
  assert.match(js, /if\(asked!==null\)\{seq\+\+;asked=null;out\.hidden=true/);
  assert.match(
    js,
    /ok=document\.execCommand\('copy'\)\}catch\(e\)\{\}t\.remove\(\);if\(my!==seq\)return;if\(ok\)\{done\(\);return\}/,
  );
  assert.match(js, /if\(mine!==sug\|\|q\.value\.trim\(\)!==v\)return/);
});

test("home: the form has no query parameter without scripts; closing the list stops a late one", () => {
  for (const [k, html] of Object.entries(pages)) {
    assert.match(html, /<input id="hq" type="search"/, k);
    assert.doesNotMatch(html, /<input id="hq"[^>]*\sname=/, k);
  }
  assert.match(js, /function hide\(\)\{clearTimeout\(tm\);sug\+\+;/);
  assert.match(js, /if\(e\.key==='Escape'\)hide\(\)/);
  assert.match(js, /function copy\(s,b\)\{var my=seq;/);
  assert.match(js, /function old\(\)\{if\(my!==seq\)return;/); // nothing is copied for an answer that was replaced
});
