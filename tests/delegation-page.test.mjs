// The delegation page script: only the latest query may draw its answer, and the answer names the action it was for.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../mcp-score/static/mcp.js", import.meta.url), "utf8");
const block = src.slice(src.indexOf("// Delegation statements (synthfide.com/agents/delegation/)"));

test("a slower earlier answer never replaces the latest one", async () => {
  const out = { innerHTML: "" },
    form = {
      principal: { value: "acme.com" },
      agent: { value: "https://a.com/card" },
      action: { value: "" },
      listeners: {},
    };
  form.addEventListener = (k, fn) => (form.listeners[k] = fn);
  const pending = [];
  const fetch = (url, init) =>
    new Promise((resolve, reject) => {
      pending.push({ url, answer: (body) => resolve({ json: async () => body }) });
      init?.signal?.addEventListener("abort", () =>
        reject(Object.assign(new Error("aborted"), { name: "AbortError" })),
      );
    });
  const window = { SF_esc: (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`) };
  const document = { getElementById: (id) => (id === "delegform" ? form : id === "delegout" ? out : null) };
  new Function("window", "document", "fetch", "AbortController", block)(window, document, fetch, AbortController);
  const ans = (action, status) => ({
    status,
    reason: "x",
    explanation: { en: status, zh: status },
    principal: "acme.com",
    agent_card_url: "https://a.com/card",
    action,
    evidence: "https://acme.com/.well-known/synthfide.json",
    note: { en: "n", zh: "n" },
  });
  form.action.value = "purchase";
  form.listeners.submit({ preventDefault() {} });
  form.action.value = "refund";
  form.listeners.submit({ preventDefault() {} });
  pending[1].answer(ans("refund", "not_declared"));
  await new Promise((r) => setTimeout(r, 0));
  pending[0].answer(ans("purchase", "declared")); // aborted, and too late in any case
  await new Promise((r) => setTimeout(r, 0));
  assert.match(out.innerHTML, /not_declared/);
  assert.match(out.innerHTML, /refund/);
  assert.doesNotMatch(out.innerHTML, /purchase/);
});

test("the heading follows the reason: a listed agent is never shown as not listed", async () => {
  const out = { innerHTML: "" },
    form = {
      principal: { value: "acme.com" },
      agent: { value: "https://a.com/card" },
      action: { value: "refund" },
      listeners: {},
    };
  form.addEventListener = (k, fn) => (form.listeners[k] = fn);
  let answer;
  const fetch = () => Promise.resolve({ json: async () => answer });
  const window = { SF_esc: (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`) };
  const document = { getElementById: (id) => (id === "delegform" ? form : id === "delegout" ? out : null) };
  new Function("window", "document", "fetch", "AbortController", block)(window, document, fetch, AbortController);
  const base = {
    explanation: { en: "x", zh: "x" },
    principal: "acme.com",
    agent_card_url: "https://a.com/card",
    action: "refund",
    evidence: "https://acme.com/.well-known/synthfide.json",
    note: { en: "n", zh: "n" },
  };
  for (const [status, reason, want] of [
    ["not_declared", "action_not_listed", "lists it, but not this action"],
    ["not_declared", "expired", "has ended"],
    ["not_declared", "agent_not_listed", "does not list it"],
    ["unknown", "fetch_failed", "Could not check"],
  ]) {
    answer = { ...base, status, reason, declared_actions: ["quote"], expires_at: null };
    form.listeners.submit({ preventDefault() {} });
    await new Promise((r) => setTimeout(r, 0));
    assert.match(out.innerHTML, new RegExp(want), reason);
    assert.doesNotMatch(out.innerHTML, /Actions the website lists/, reason); // only a declared answer shows what is listed
  }
});
