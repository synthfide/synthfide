import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";
import { dispatch } from "./dispatch.mjs";

const at = Date.parse("2026-12-20T03:17:00Z");
test("one daily dispatch, only main and full, both API response formats", async () => {
  const calls = [];
  const send = async (url, init) => {
    calls.push(url);
    const daily = url.endsWith("/synthfide/synthfide/actions/workflows/mcp-score.yml/dispatches");
    assert.ok(daily || url.endsWith("/synthfide/synthfide/actions/workflows/cloudflare-usage.yml/dispatches"));
    assert.equal(init.method, "POST");
    assert.deepEqual(JSON.parse(init.body), { ref: "main", inputs: daily ? { deploy: true } : {} });
    return new Response(null, {status: calls.length === 1 ? 204 : 200});
  };
  for (const minute of [0, 5, 10, 1440, 1445]) {
    const t = at + minute * 60000;
    await dispatch(t, "token", send, t);
  }
  assert.equal(calls.filter(u => u.includes("mcp-score")).length, 2);
  assert.equal(calls.filter(u => u.includes("cloudflare-usage")).length, 2);
});
test("the allowances are looked at every hour, also when the daily run is refused", async () => {
  let looked = 0, daily = 0;
  const send = async url => { url.includes("usage") ? looked++ : daily++; return new Response(null, {status: url.includes("usage") ? 204 : 500}); };
  for (let h = 0; h < 24; h++) {
    const t = at + h * 3600000;
    if (h) await dispatch(t, "key", send, t); else await assert.rejects(dispatch(t, "key", send, t), /500/);
  }
  assert.deepEqual([looked, daily], [24, 1]);
});
test("stale, missing key and rate limit", async () => {
  const never = () => assert.fail("unexpected request");
  await dispatch(at, "key", never, at + 360000);
  await dispatch(at - 60000, "key", never, at);
  await assert.rejects(dispatch(at, "", never, at), /key/);
  await assert.rejects(dispatch(at, "key", async () => new Response(null,
    {status: 429, headers: {"retry-after": "600"}}), at), /429/);
  await dispatch(at + 300000, "key", never, at + 300000);
  await dispatch(at, "key", never, at - 1);
});

test("scheduled entrypoint dispatches the daily run", async t => {
  t.mock.method(Date, "now", () => at);
  const send = t.mock.method(globalThis, "fetch", async () => new Response(null, {status: 204}));
  await worker.scheduled({ scheduledTime: at }, { DISPATCH_TOKEN: "fixture" });
  assert.equal(send.mock.callCount(), 2);
  const [url, init] = send.mock.calls[1].arguments;
  assert.ok(url.endsWith("/mcp-score.yml/dispatches"));
  assert.equal(init.headers.Authorization, "Bearer fixture");
  assert.equal(init.redirect, "error");
  assert.equal(worker.fetch, undefined);
});
