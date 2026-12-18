// /agents/ search: a whole card address finds that card only; names and websites still match loosely.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

const html = execFileSync("python3", ["-c", `
import sys; sys.path[:0] = ["agents", "mcp-score"]
import agent_build as B
P = lambda i, u, n: {"id": i, "url": u, "name": n, "provider": "", "transparency": {"score": 50}, "identity": {"domain_claim": "unknown", "card_signature": "unsigned"}, "continuity": {"first_seen": None}}
print(B.index_page([P("alpha.example.org", "https://alpha.example.org/.well-known/agent-card.json", "Alpha"),
                    P("notalpha.example.org", "https://notalpha.example.org/.well-known/agent-card.json", "Not Alpha"),
                    P("alpha.example.org/b", "https://alpha.example.org/b/.well-known/agent-card.json", "Alpha B")], "../", 3))
`], { encoding: "utf8", cwd: new URL("..", import.meta.url) });
const at = html.lastIndexOf("<script>") + 8, script = html.slice(at, html.indexOf("</script>", at));

function page() {
  const rows = [...html.matchAll(/<tr data-q="([^"]*)" data-url="([^"]*)"><td><a href="([^"]*)">([^<]*)<\/a><br><code>([^<]*)<\/code>/g)].map((m) => ({
    hidden: false, attrs: { "data-q": m[1], "data-url": m[2] },
    getAttribute(k) { return this.attrs[k]; },
    querySelector(s) { return s === "a" ? { getAttribute: () => m[3], innerHTML: m[4] } : { innerHTML: m[5] }; },
  }));
  const el = (extra = {}) => ({ listeners: {}, addEventListener(k, f) { this.listeners[k] = f; }, classList: { add() {} }, setAttribute() {}, getAttribute: () => "", querySelector: () => null, scrollIntoView() {}, ...extra });
  const q = el({ value: "" }), sug = el({ hidden: true, innerHTML: "" }), pg = el({ innerHTML: "" }), list = el(), who = el({ open: false });
  const ids = { aq: q, asug: sug, apager: pg, alist: list, who };
  const document = { getElementById: (id) => ids[id], querySelectorAll: () => rows, documentElement: { getAttribute: () => "en" }, addEventListener() {} };
  class MutationObserver { observe() {} }
  new Function("document", "MutationObserver", "location", script)(document, MutationObserver, { hash: "" });
  return { q, sug };
}

test("a pasted card address matches only that card", () => {
  const { q, sug } = page();
  q.value = "https://ALPHA.example.org:443/.well-known/agent-card.json"; q.listeners.input();
  assert.match(sug.innerHTML, /Alpha<\/b>/);
  assert.doesNotMatch(sug.innerHTML, /Not Alpha|Alpha B/);
  q.value = "https://alpha.example.org/missing/.well-known/agent-card.json"; q.listeners.input();
  assert.match(sug.innerHTML, /Not on the list yet/);
  for (const bad of ["http://alpha.example.org/.well-known/agent-card.json", "https://alpha.example.org/.well-known/agent-card.json?tenant=x",
                     "https://alpha.example.org/.well-known/agent-card.json#f", "https://u@alpha.example.org/.well-known/agent-card.json",
                     "alpha.example.org/.well-known/agent-card.json", "//alpha.example.org/.well-known/agent-card.json",
                     "alpha/.well-known/agent-card.json", "alpha.example.org/card.json", "https://alpha.example.org//", "http://alpha.example.org//"]) {
    q.value = bad; q.listeners.input();
    assert.match(sug.innerHTML, /Not on the list yet/, bad); // not a valid card address, so never another card
    assert.doesNotMatch(sug.innerHTML, /Alpha<\/b>/, bad);
  }
  q.value = "alpha"; q.listeners.input();
  assert.match(sug.innerHTML, /Not Alpha/); // a name still matches loosely
  for (const site of ["https://alpha.example.org", "https://alpha.example.org/"]) {
    q.value = site; q.listeners.input();
    assert.match(sug.innerHTML, /Alpha B/, site); // a website, not a card: its agents are listed
  }
  q.value = "https://alpha.example.org/b"; q.listeners.input();
  assert.match(sug.innerHTML, /Not on the list yet/); // a path that is no card
  q.value = "alpha.example.org/b"; q.listeners.input();
  assert.match(sug.innerHTML, /Alpha B/); // so does an id with a path
});
