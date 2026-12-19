// Home box: paste a name, link or install command and get one plain sentence in place (site/parts/home.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (f) => readFileSync(new URL("../" + f, import.meta.url), "utf8");
const js = read("site/parts/home.js");
const pages = { en: read("index.html"), zh: read("zh/index.html") };

test("home: both languages have the answer box and the built script, with no placeholder left", () => {
  for (const [k, html] of Object.entries(pages)) {
    assert.match(html, /<div class="verdict" id="hv" role="status" aria-live="polite" hidden><\/div>/, k);
    assert.doesNotMatch(html, /__(ROOT|LANG|WORDS)__/, k);
    assert.match(html, new RegExp(`var tm,root=${k === "en" ? '"\\./"' : '"\\.\\./"'},lang="${k}"`), k);
  }
  assert.match(pages.zh, /能不能装？贴上它的名字、链接或安装命令/);
  assert.match(pages.en, /Can I install it\? Paste its name, link or install command/);
});

test("home: the examples show a name, an install command and a link, each one tap away", () => {
  for (const [k, html] of Object.entries(pages)) {
    const ex = [...html.matchAll(/<a href="[^"]*" data-n="([^"]+)">/g)].map((m) => m[1]);
    assert.ok(ex.includes("com.stripe/mcp"), k);
    assert.ok(ex.some((n) => n.startsWith("npx ")), k);
    assert.ok(ex.some((n) => n.startsWith("https://github.com/")), k);
  }
});

test("home: the answer is set as text only, from the check service, and only synthfide.com pages are linked", () => {
  assert.doesNotMatch(js, /innerHTML|insertAdjacentHTML|outerHTML|document\.write/);
  assert.match(js, /fetch\('https:\/\/mcp\.synthfide\.com\/check\?target='\+encodeURIComponent\(t\)/);
  assert.match(js, /\/\^https:\\\/\\\/synthfide\\\.com\\\/\/\.test\(d\.page\)/);
  assert.match(js, /LEVELS=\/\^\(go\|ok\|look\|stop\|wait\|pick\|none\)\$\//); // an unknown level never becomes a class name
});

test("home: a late answer never replaces a newer one", () => {
  assert.match(js, /var my=\+\+seq/);
  assert.match(js, /if\(my===seq\)render/);
});

test("home: a bare github.com link is read as a link", () => {
  const target = new Function("pick", js.match(/function target\(v\)\{[^\n]*?\}(?=\n|\s+function)/)[0] + ";return target")(null);
  assert.equal(target("github.com/github/github-mcp-server"), "https://github.com/github/github-mcp-server");
  assert.equal(target("www.github.com/a/b"), "https://www.github.com/a/b");
  assert.equal(target("npx @playwright/mcp"), "npx @playwright/mcp");
});

test("home: keys, tokens and link sign-ins are removed before anything is sent, as the service itself removes them", () => {
  const src = js.slice(js.indexOf("  var VAL = String.raw"), js.indexOf("function target(v)"));
  // the rules are the service's own, line for line
  const ts = readFileSync(new URL("../mcp-server/src/lookup.ts", import.meta.url), "utf8");
  const rules = (t) => t.split("\n").filter((l) => /^\s*\.replace\(/.test(l)).map((l) => l.trim());
  assert.deepEqual(rules(src), rules(ts.slice(ts.indexOf("export function redact"), ts.indexOf(".slice(0, 300)"))));
  const redact = new Function(src + ";return redact")();
  // the same answers as redact() in mcp-server/src/lookup.ts gives for these inputs
  const cases = [["npx example --token TEST_ONLY", "npx example --token …"], ["docker run -e GITHUB_TOKEN=ghp_abc -i ghcr.io/x/y", "docker run -e GITHUB_TOKEN=… -i ghcr.io/x/y"],
    ['API_KEY="a b" npx pkg', "API_KEY=… npx pkg"], ["https://user:pw@mcp.example.com/sse?key=abc", "https://mcp.example.com/sse"], ["uvx pkg --api-key=xyz", "uvx pkg --api-key=…"],
    ["npx -y @playwright/mcp@latest", "npx -y @playwright/mcp@latest"], ["com.stripe/mcp", "com.stripe/mcp"], ["pip==1.0", "pip==1.0"],
    ["npx example --api_key TEST_ONLY", "npx example --api_key …"], ["npx example --access_token=TEST_ONLY", "npx example --access_token=…"],
    ['npx example --header "Authorization: Bearer TEST_ONLY"', "npx example --header …"], ["mcp.example.com/sse?key=TEST_ONLY", "mcp.example.com/sse"],
    ["https://one.example?email=test@two.example", "https://one.example"], ["npx token-tool", "npx token-tool"],
    ["mcp.example.com?key=TEST_ONLY", "mcp.example.com"], ['npx example -H"X-Api-Key: TEST_ONLY"', "npx example -H…"], ["npx example --auth Bearer TEST_ONLY", "npx example --auth …"],
    ['Bearer "TEST_ONLY"', "Bearer …"], ["docker run --name token ghcr.io/github/github-mcp-server", "docker run --name token ghcr.io/github/github-mcp-server"], ["Basic Memory", "Basic Memory"]];
  for (const [c, want] of cases) { assert.equal(redact(c), want, c); assert.doesNotMatch(redact(c), /TEST_ONLY/, c); }
  assert.match(js, /t=redact\(t\)/);
});

test("home: changing the text clears the answer; a copy that fails is never called copied", () => {
  assert.match(js, /if\(asked!==null&&q\.value\.trim\(\)!==asked\)\{seq\+\+;asked=null;out\.hidden=true/);
  assert.match(js, /ok=document\.execCommand\('copy'\)\}catch\(e\)\{\}t\.remove\(\);if\(my!==seq\)return;if\(ok\)\{done\(\);return\}/);
  assert.match(js, /if\(mine!==sug\|\|q\.value\.trim\(\)!==v\)return/);
});

test("home: a name with spaces still gets candidates; commands and links go straight to the answer", () => {
  const looksTyped = new Function(js.match(/function looksTyped\(v\)\{[^\n]*?\}(?=  \/\/)/)[0] + ";return looksTyped")();
  assert.equal(looksTyped("GitHub MCP"), false);
  assert.equal(looksTyped("Docker Hub"), false);
  assert.equal(looksTyped("uv tool run mcp-x"), true);
  for (const t of ["npx -y @playwright/mcp", "uvx mcp-server-git", "docker run -i x/y", "docker container run x/y", "npm exec foo", "pnpm dlx foo", "pipx run foo", "https://example.com/mcp", "github.com/a/b"]) assert.equal(looksTyped(t), true, t);
});

test("home: the typed text is never sent as it is, even without scripts; closing the list stops a late one", () => {
  for (const [k, html] of Object.entries(pages)) assert.match(html, /<input id="hq" type="search"/, k);
  assert.match(js, /function hide\(\)\{clearTimeout\(tm\);sug\+\+;/);
  assert.match(js, /if\(e\.key==='Escape'\)hide\(\)/);
  assert.match(js, /function copy\(s,b\)\{var my=seq;/);
  assert.match(js, /function old\(\)\{if\(my!==seq\)return;/); // nothing is copied for an answer that was replaced
  assert.match(js, /function\(\)\{if\(mine===sug&&q\.value\.trim\(\)===v\)\{ul\.hidden=true;ul\.textContent=''\}\}\)/); // a failed old list leaves a newer one alone
});
