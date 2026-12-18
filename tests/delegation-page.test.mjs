// The delegation page script: only the latest query may draw its answer, and the answer names the action it was for.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../mcp-score/static/mcp.js", import.meta.url), "utf8");
const block = src.slice(src.indexOf("// Delegation statements (synthfide.com/agents/delegation/)"));

test("a slower earlier answer never replaces the latest one", async () => {
  const out = { innerHTML: "" }, form = { principal: { value: "acme.com" }, agent: { value: "https://a.com/card" }, action: { value: "" }, listeners: {} };
  form.addEventListener = (k, fn) => (form.listeners[k] = fn);
  const pending = [];
  const fetch = (url, init) => new Promise((resolve, reject) => {
    pending.push({ url, answer: (body) => resolve({ json: async () => body }) });
    init?.signal?.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
  });
  const window = { SF_esc: (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`) };
  const document = { getElementById: (id) => (id === "delegform" ? form : id === "delegout" ? out : null) };
  new Function("window", "document", "fetch", "AbortController", block)(window, document, fetch, AbortController);
  const ans = (action, status) => ({ status, reason: "x", explanation: { en: status, zh: status }, principal: "acme.com", agent_card_url: "https://a.com/card", action, evidence: "https://acme.com/.well-known/synthfide.json", note: { en: "n", zh: "n" } });
  form.action.value = "purchase"; form.listeners.submit({ preventDefault() {} });
  form.action.value = "refund"; form.listeners.submit({ preventDefault() {} });
  pending[1].answer(ans("refund", "not_declared"));
  await new Promise((r) => setTimeout(r, 0));
  pending[0].answer(ans("purchase", "declared")); // aborted, and too late in any case
  await new Promise((r) => setTimeout(r, 0));
  assert.match(out.innerHTML, /not_declared/);
  assert.match(out.innerHTML, /refund/);
  assert.doesNotMatch(out.innerHTML, /purchase/);
});
