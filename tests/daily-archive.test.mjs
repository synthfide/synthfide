import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../mcp-score/archive.html", import.meta.url), "utf8");

async function open(rows, { allowCopy = true, copies = [], proofs = {} } = {}) {
  const elements = Object.fromEntries(
    [...page.matchAll(/id="(\w+)"/g)].map((m) => [
      m[1],
      {
        removeAttribute(name) {
          delete this[name];
        },
      },
    ]),
  );
  const options = [];
  const day = elements.day;
  day.add = (option) => {
    options.push(option);
    day.value ??= option.value;
  };
  Object.defineProperty(day, "selectedOptions", { get: () => options.filter((o) => o.value === day.value) });
  const document = { getElementById: (id) => elements[id] };
  const navigator = allowCopy
    ? {
        clipboard: {
          writeText: (text) => {
            elements.clip = text;
          },
        },
      }
    : {};
  const fetch = async (url, opts) => {
    if (opts?.method === "HEAD") {
      const status = proofs[url] ?? 404;
      return { ok: status === 200, status };
    }
    if (url === "https://raw.githubusercontent.com/synthfide/synthfide/mcp-data/archive/mirrors.jsonl") {
      if (!copies) throw Error();
      return { text: () => copies.map((row) => JSON.stringify(row)).join("\n") };
    }
    assert.equal(url, "editions.json");
    return {
      json: () =>
        rows.map((row, i) => ({
          version: String(i + 1).padStart(64, "0"),
          signed: Boolean(row.key_sha256),
          ...row,
        })),
    };
  };
  class Option {
    constructor(name, value) {
      this.value = value;
      this.dataset = {};
    }
  }
  await runInNewContext(page.match(/<script>([\s\S]+?)<\/script>/)[1], { document, navigator, fetch, Option });
  return elements;
}

test("show only confirmed Wayback files for the selected day and offer a command for a complete set", async () => {
  const date = "2026-12-18",
    older = "2026-12-17";
  const prefix = "https://web.archive.org/web/20261218122011/https://synthfide.com/mcp/archive/";
  const files = [date + ".json", date + ".json.sig", "chain.jsonl", "ed25519.pub"];
  const rows = [older, date].map((date) => ({ date, key_sha256: "a".repeat(64) }));
  const copies = files.map((file) => ({ date, file, url: prefix + file }));
  const mirrorRows = [
    { date, file: files[0], error: "timeout" },
    ...copies,
    { date: older, file: older + ".json", url: prefix + older + ".json" },
    { date: older, file: "chain.jsonl", url: "javascript:alert(1)" },
    { date: older, file: "ed25519.pub", url: prefix + "chain.jsonl" },
  ];
  const proofs = { [date + ".json.rekor"]: 200, [older + ".json.ots"]: 200 };
  const e = await open(rows, { copies: mirrorRows, proofs });
  assert.match(page, /Third-party copies \/ 第三方副本/);
  assert.equal(e.mirrors.hidden, false);
  assert.deepEqual(
    [e.mList, e.mSig, e.mChain, e.mKey].map((a) => a.href),
    copies.map((c) => c.url),
  );
  assert.equal(
    e.mirrorCmd.textContent,
    "python verify_daily.py " + date + " --mirror " + copies.map((c) => c.url).join(" "),
  );
  assert.ok(!e.rekor.hidden && e.ots.hidden);
  e.day.value = "1".padStart(64, "0");
  await e.day.onchange();
  assert.ok(e.rekor.hidden && !e.ots.hidden);
  assert.equal(e.mList.href, prefix + older + ".json");
  assert.ok(e.mChain.hidden && e.mKey.hidden && e.mSig.hidden && e.mirrorCheck.hidden);
  assert.equal(e.mSig.href, undefined);
  assert.equal(e.mirrorCmd.textContent, "");
  for (const log of [null, [{ date, file: files[0], error: "timeout" }]]) {
    const missing = await open(rows, { copies: log });
    assert.ok(missing.mirrors.hidden);
    assert.equal(missing.cmd.textContent, "python verify_daily.py " + date);
  }
});

test("unversioned copies belong only to the earliest edition of the day", async () => {
  const date = "2026-12-18",
    first = "a".repeat(64),
    current = "b".repeat(64);
  const files = [date + ".json", date + ".json.sig", "chain.jsonl", "ed25519.pub"];
  const copies = files.map((file, i) => ({
    date,
    file,
    ...(i ? { version: first } : {}),
    url: "https://web.archive.org/web/20261218122011/https://synthfide.com/mcp/archive/" + file,
  }));
  const initial = await open([{ date, version: first, signed: true }], { copies });
  assert.equal(initial.mirrorCheck.hidden, false);
  const later = await open(
    [
      { date, version: current, signed: true },
      { date, version: first, signed: true, earlier: true },
    ],
    { copies },
  );
  assert.ok(later.mirrors.hidden);
  later.day.value = first;
  await later.day.onchange();
  assert.equal(later.mirrorCheck.hidden, false);
  assert.ok(later.mirrorCmd.textContent.includes("--version " + first));
});

test("each capture time changes the command for the four saved copies", async () => {
  const date = "2026-12-18";
  const files = [date + ".json", date + ".json.sig", "chain.jsonl", "ed25519.pub"];
  const copies = files.map((file, i) => ({
    date,
    file,
    url: `https://web.archive.org/web/202612181200${i * 11 + 10}/https://synthfide.com/mcp/archive/${file}`,
  }));
  const command = async (log) =>
    (await open([{ date, key_sha256: "a".repeat(64) }], { copies: log })).mirrorCmd.textContent;
  const first = await command(copies);
  for (const copy of copies) {
    const changed = { ...copy, url: copy.url.replace(/\d{14}/, "20261218131459") };
    assert.ok(first.includes(copy.url));
    assert.equal(await command([...copies, changed]), first.replace(copy.url, changed.url));
  }
});

test("copy the selected UTC day and show only the relevant signing links", async () => {
  const e = await open([{ date: "2026-12-17" }, { date: "2026-12-18", key_sha256: "a".repeat(64) }]);
  assert.equal(e.sig.hidden, false);
  assert.equal(e.sig.href, "2026-12-18.json.sig");
  assert.equal(e.ots.href, "2026-12-18.json.ots");
  await e.copy.onclick();
  assert.equal(e.clip, "python verify_daily.py 2026-12-18");
  e.day.value = "1".padStart(64, "0");
  await e.day.onchange();
  assert.equal(e.list.href, "2026-12-17.json");
  assert.ok(e.sig.hidden && e.key.hidden);
  await e.copy.onclick();
  assert.equal(e.clip, "python verify_daily.py 2026-12-17");
});

test("unavailable dates never become commands", async () => {
  for (const rows of [[], [{ date: "not a date" }]]) {
    const e = await open(rows);
    assert.match(e.cmd.textContent, /Dates unavailable.*暂时无法读取日期/);
    assert.notEqual(e.copy.disabled, false);
  }
});

test("a browser without clipboard access still shows the command", async () => {
  const e = await open([{ date: "2026-12-18" }], { allowCopy: false });
  await e.copy.onclick();
  assert.match(e.status.textContent, /请选中/);
  assert.equal(e.cmd.textContent, "python verify_daily.py 2026-12-18");
});

test("proof links follow the selected date and distinguish missing files from errors", async () => {
  const e = await open([{ date: "2026-12-17" }, { date: "2026-12-18" }], {
    proofs: {
      "2026-12-18.json.tsr": 200,
      "2026-12-18.json.tsa.pem": 200,
      "2026-12-18.json.rekor": 200,
      "2026-12-17.json.ots": 200,
      "2026-12-17.json.tsr": 503,
    },
  });
  assert.ok(!e.tsr.hidden && !e.certs.hidden && !e.rekor.hidden && e.ots.hidden);
  assert.equal(e.proofs.textContent, "");
  e.day.value = "1".padStart(64, "0");
  await e.day.onchange();
  assert.ok(e.tsr.hidden && e.certs.hidden && e.rekor.hidden && !e.ots.hidden);
  assert.match(e.proofs.textContent, /暂时无法查询/);
  const empty = await open([{ date: "2026-12-19" }]);
  assert.match(empty.proofs.textContent, /暂无证明文件/);
});
