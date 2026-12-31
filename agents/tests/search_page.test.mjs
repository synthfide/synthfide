// /agents/ search: a whole card address finds that card only; names and websites still match loosely.
// Run by agents/tests/test_search_page.py (the builder needs the agents requirements).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// the page comes from agents/tests/test_search_page.py, which builds it with the real builder and runs this file
const html = readFileSync(process.env.AGENTS_PAGE, "utf8");
const at = html.lastIndexOf("<script>") + 8,
  script = html.slice(at, html.indexOf("</script>", at));

function page(hash = "", search = "") {
  const rows = [...html.matchAll(/<tr><td><a href="[^"]*agents\/a\/[^"]+">([^<]*)<\/a>/g)].map((m) => ({ name: m[1] }));
  let shown = rows;
  const body = {
    replaceChildren(...items) {
      shown = items;
    },
    append(tr) {
      shown.push(tr);
    },
  };
  const fetch = async (url) => {
    assert.equal(url, "../agents/api/filter.json");
    return { ok: true, json: async () => JSON.parse(process.env.AGENTS_FILTER) };
  };
  const el = (extra = {}) => ({
    listeners: {},
    addEventListener(k, f) {
      this.listeners[k] = f;
    },
    classList: { add() {} },
    setAttribute() {},
    getAttribute: () => "",
    querySelector: () => null,
    scrollIntoView() {},
    ...extra,
  });
  const q = el({ value: "", dataset: { en: "Filter this list", zh: "在名单里筛选" } }),
    pg = el({ innerHTML: "" }),
    list = el({ querySelector: () => body, querySelectorAll: () => Array(5).fill({ innerHTML: "" }) }),
    card = {},
    who = el({ open: false, querySelector: () => card });
  const ids = { "agent-filter": q, apager: pg, alist: list, who };
  const document = {
    createElement: () => ({
      set textContent(v) {
        this.innerHTML = String(v);
      },
      append(td) {
        this.name ??= td.innerHTML.match(/<a [^>]+>([^<]+)<\/a>/)?.[1];
      },
    }),
    getElementById: (id) => ids[id],
    querySelectorAll: () => rows,
    documentElement: { getAttribute: () => "en" },
    addEventListener() {},
  };
  class MutationObserver {
    observe() {}
  }
  const location = { hash, search },
    window = el();
  new Function("document", "MutationObserver", "location", "window", "fetch", script)(
    document,
    MutationObserver,
    location,
    window,
    fetch,
  );
  return { q, visible: () => shown.map((r) => r.name), who, card, window, location };
}

test("who opens at arrival and after a hash change, filling only the card", async () => {
  const url = "https://alpha.example.org/Team/A.json";
  const p = page("#who", "?card=" + encodeURIComponent(url));
  assert.equal(p.who.open, true);
  assert.equal(p.card.value, url);
  const r = page("#how");
  assert.equal(r.who.open, false);
  r.location.hash = "#who";
  r.window.listeners.hashchange();
  assert.equal(r.who.open, true);
});

test("a pasted card address matches only that card", async () => {
  const { q, visible } = page();
  q.value = "https://ALPHA.example.org:443/.well-known/agent-card.json";
  await q.listeners.input();
  assert.deepEqual(visible(), ["Alpha"]);
  q.value = "https://alpha.example.org/missing/.well-known/agent-card.json";
  await q.listeners.input();
  assert.deepEqual(visible(), []);
  for (const bad of [
    "http://alpha.example.org/.well-known/agent-card.json",
    "https://alpha.example.org/.well-known/agent-card.json?tenant=x",
    "https://alpha.example.org/.well-known/agent-card.json#f",
    "https://u@alpha.example.org/.well-known/agent-card.json",
    "alpha.example.org/.well-known/agent-card.json",
    "//alpha.example.org/.well-known/agent-card.json",
    "alpha/.well-known/agent-card.json",
    "alpha.example.org/card.json",
    "https://alpha.example.org//",
    "http://alpha.example.org//",
  ]) {
    q.value = bad;
    await q.listeners.input();
    assert.deepEqual(visible(), [], bad);
  }
  q.value = "alpha";
  await q.listeners.input();
  assert.ok(visible().includes("Not Alpha")); // a name still matches loosely
  for (const site of ["https://alpha.example.org", "https://alpha.example.org/"]) {
    q.value = site;
    await q.listeners.input();
    assert.ok(visible().includes("Alpha B"), site); // a website, not a card: its agents are listed
  }
  q.value = "https://alpha.example.org/b";
  await q.listeners.input();
  assert.deepEqual(visible(), []); // a path that is no card
  q.value = "alpha.example.org/b";
  await q.listeners.input();
  assert.ok(visible().includes("Alpha B")); // so does an id with a path
});

test("the list filter only changes rows, never navigates or submits a search", async () => {
  const { q, visible, location, who } = page("#how");
  const filter = html.match(/<input class="list-filter"[^>]+>/)[0];
  assert.ok(filter.includes('aria-controls="alist"'));
  assert.match(html.split(filter)[1], /^\s*<table class="rules" id="alist">/);
  assert.ok(![...html.matchAll(/<form\b[\s\S]*?<\/form>/g)].some((m) => m[0].includes(filter)));
  assert.doesNotMatch(html, /id="asug"|class="asearch"/);
  assert.deepEqual(Object.keys(q.listeners), ["input"]);
  for (const [value, names] of [
    ["alpha b", ["Alpha B"]],
    ["missing", []],
    ["", ["Alpha", "Not Alpha", "Alpha B"]],
  ]) {
    q.value = value;
    await q.listeners.input();
    assert.deepEqual(visible(), names);
    assert.deepEqual(location, { hash: "#how", search: "" });
    assert.equal(who.open, false);
  }
});
