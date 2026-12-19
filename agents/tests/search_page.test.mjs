// /agents/ search: a whole card address finds that card only; names and websites still match loosely.
// Run by agents/tests/test_search_page.py (the builder needs the agents requirements).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// the page comes from agents/tests/test_search_page.py, which builds it with the real builder and runs this file
const html = readFileSync(process.env.AGENTS_PAGE, "utf8");
const at = html.lastIndexOf("<script>") + 8, script = html.slice(at, html.indexOf("</script>", at));

function page(hash = "", search = "") {
  const rows = [...html.matchAll(/<tr data-q="([^"]*)" data-url="([^"]*)"><td><a href="([^"]*)">([^<]*)<\/a><br><code>([^<]*)<\/code>/g)].map((m) => ({
    name: m[4], hidden: false, attrs: { "data-q": m[1], "data-url": m[2] },
    getAttribute(k) { return this.attrs[k]; },
    querySelector(s) { return s === "a" ? { getAttribute: () => m[3], innerHTML: m[4] } : { innerHTML: m[5] }; },
  }));
  const el = (extra = {}) => ({ listeners: {}, addEventListener(k, f) { this.listeners[k] = f; }, classList: { add() {} }, setAttribute() {}, getAttribute: () => "", querySelector: () => null, scrollIntoView() {}, ...extra });
  const q = el({ value: "", dataset: { en: "Filter this list", zh: "在名单里筛选" } }), pg = el({ innerHTML: "" }), list = el(), card = {}, who = el({ open: false, querySelector: () => card });
  const ids = { "agent-filter": q, apager: pg, alist: list, who };
  const document = { getElementById: (id) => ids[id], querySelectorAll: () => rows, documentElement: { getAttribute: () => "en" }, addEventListener() {} };
  class MutationObserver { observe() {} }
  const location = { hash, search }, window = el();
  new Function("document", "MutationObserver", "location", "window", script)(document, MutationObserver, location, window);
  return { q, visible: () => rows.filter(r => !r.hidden).map(r => r.name), who, card, window, location };
}

test("who opens at arrival and after a hash change, filling only the card", () => {
  const url = "https://alpha.example.org/Team/A.json";
  const p = page("#who", "?card="+encodeURIComponent(url));
  assert.equal(p.who.open, true);
  assert.equal(p.card.value, url);
  const r = page("#how");
  assert.equal(r.who.open, false);
  r.location.hash="#who";
  r.window.listeners.hashchange();
  assert.equal(r.who.open,true);
});

test("a pasted card address matches only that card", () => {
  const { q, visible } = page();
  q.value = "https://ALPHA.example.org:443/.well-known/agent-card.json"; q.listeners.input();
  assert.deepEqual(visible(), ["Alpha"]);
  q.value = "https://alpha.example.org/missing/.well-known/agent-card.json"; q.listeners.input();
  assert.deepEqual(visible(), []);
  for (const bad of ["http://alpha.example.org/.well-known/agent-card.json", "https://alpha.example.org/.well-known/agent-card.json?tenant=x",
                     "https://alpha.example.org/.well-known/agent-card.json#f", "https://u@alpha.example.org/.well-known/agent-card.json",
                     "alpha.example.org/.well-known/agent-card.json", "//alpha.example.org/.well-known/agent-card.json",
                     "alpha/.well-known/agent-card.json", "alpha.example.org/card.json", "https://alpha.example.org//", "http://alpha.example.org//"]) {
    q.value = bad; q.listeners.input();
    assert.deepEqual(visible(), [], bad);
  }
  q.value = "alpha"; q.listeners.input();
  assert.ok(visible().includes("Not Alpha")); // a name still matches loosely
  for (const site of ["https://alpha.example.org", "https://alpha.example.org/"]) {
    q.value = site; q.listeners.input();
    assert.ok(visible().includes("Alpha B"), site); // a website, not a card: its agents are listed
  }
  q.value = "https://alpha.example.org/b"; q.listeners.input();
  assert.deepEqual(visible(), []); // a path that is no card
  q.value = "alpha.example.org/b"; q.listeners.input();
  assert.ok(visible().includes("Alpha B")); // so does an id with a path
});

test("the list filter only changes rows, never navigates or submits a search", () => {
  const { q, visible, location, who } = page("#how");
  const filter = html.match(/<input class="list-filter"[^>]+>/)[0];
  assert.ok(filter.includes('aria-controls="alist"'));
  assert.match(html.split(filter)[1], /^\s*<table class="rules" id="alist">/);
  assert.ok(![...html.matchAll(/<form\b[\s\S]*?<\/form>/g)].some(m => m[0].includes(filter)));
  assert.doesNotMatch(html, /id="asug"|class="asearch"/);
  assert.deepEqual(Object.keys(q.listeners), ["input"]);
  for (const [value, names] of [["alpha b", ["Alpha B"]], ["missing", []], ["", ["Alpha", "Not Alpha", "Alpha B"]]]) {
    q.value = value;
    q.listeners.input();
    assert.deepEqual(visible(), names);
    assert.deepEqual(location, {hash:"#how", search:""});
    assert.equal(who.open, false);
  }
});
