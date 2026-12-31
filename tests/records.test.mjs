import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = (path) => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const number = "did:key:z6Mk" + "b".repeat(44);
function load(pages = []) {
  const calls = [],
    clipboard = [];
  const node = () => ({
    children: [],
    value: "",
    append(n) {
      this.children.push(n);
    },
    replaceChildren() {
      this.children = [];
    },
  });
  const ui = Object.fromEntries([...read("records/index.html").matchAll(/ id="(\w+)"/g)].map((m) => [m[1], node()]));
  const document = { getElementById: (id) => ui[id], documentElement: {}, createElement: node };
  const fetch = async (url, options) => {
    calls.push({ url: new URL(url), options });
    return {
      ok: true,
      json: async () =>
        pages.shift() ?? {
          next: "Ask",
          explanation: ["Unconfirmed"],
          records: {
            total: 1,
            partners: 1,
            results: { accepted: 1 },
            largest_share: 1,
            under_30d_share: 0,
            most_in_one_week: 1,
            recent_90d: 1,
            exclusive_partners: 1,
            statements: [],
            receipts: [
              {
                message: {
                  date: "2026-12-19",
                  version: 1,
                  provider: number,
                  client: "other",
                  work: "software",
                  delivery: "delivered",
                  acceptance: "accepted",
                },
                result: "accepted",
                providerSignature: "signature",
              },
            ],
            next_offset: null,
          },
        },
    };
  };
  assert.equal(read("assets/query-fields.js"), read("mcp-server/src/query-fields.js"));
  const website = read("assets/query-fields.js").split("export function validFields")[0].split("export ")[1].trim();
  assert.ok(read("assets/search.js").includes(website));
  runInNewContext(
    read("assets/query-fields.js").replaceAll("export function", "function") +
      "\n" +
      read("assets/records-dawn.js").split("\n").slice(1).join("\n"),
    {
      document,
      fetch,
      URLSearchParams,
      location: { search: "?lang=zh&via=ignored" },
      navigator: { language: "en", clipboard: { writeText: async (t) => clipboard.push(t) } },
    },
  );
  ui.number.value = number;
  ui.action.value = "connect";
  return {
    ui,
    calls,
    clipboard,
    submit: async () => {
      ui.check.onsubmit({ preventDefault() {} });
      await new Promise((r) => setImmediate(r));
    },
  };
}
test("record page switches languages, copies only the instruction and shows both the caveat and signatures", async () => {
  const { ui, clipboard, submit } = load();
  assert.match(ui.note.textContent, /不同编号可能属于同一个人。历史不保证下一次/);
  await submit();
  assert.match(JSON.stringify(ui.results.children), /已验收.*查看签名.*providerSignature/);
  await ui.copy.onclick();
  assert.match(clipboard[0], /等我说要再做/);
  assert.ok(!clipboard[0].includes(number));
  assert.doesNotMatch(ui.prompt.textContent, /action|share_data|check_agent/);
  assert.match(ui.steps.textContent, /action.*share_data/);
  assert.match(clipboard[0], /你只准备安装和操作说明.*独立可信环境.*另存停用凭据.*同一终端/s);
  assert.match(ui.note.textContent, /三天.*无法识别网站/);
  ui.language.onclick();
  await new Promise((r) => setImmediate(r));
  assert.match(ui.note.textContent, /Different numbers/);
  assert.match(JSON.stringify(ui.results.children), /See signatures/);
  // The shared box on both home pages opens a number’s record. / 两个首页的查询框都能打开编号的记录。
  for (const f of ["index.html", "zh/index.html"]) assert.ok(read(f).includes("records/?lang="));
});
test("copied payment steps use the actual address, network and known website without copying form data", async () => {
  const { ui, clipboard } = load();
  ui.website.value = "example.com";
  ui.payee.value = "0x" + "1".repeat(40);
  ui.network.value = "eip155:1";
  for (const lang of ["zh", "en"]) {
    await ui.copy.onclick();
    const text = clipboard.at(-1);
    for (const step of ["website", "expected_payee", "network", "confirmation", "failed"]) {
      assert.ok(ui.steps.textContent.includes(step));
      assert.ok(text.includes(step));
    }
    assert.doesNotMatch(ui.prompt.textContent, /expected_payee|check_agent|有效回报票据|valid ticket/);
    assert.match(
      text,
      lang === "zh"
        ? /已知.*公开网站.*实际收款地址.*付款网络.*停下来问我/
        : /public website.*actual payment address.*payment network.*stop and ask me/,
    );
    assert.match(
      text,
      lang === "zh"
        ? /查编号的结果只告诉我.*不要为了上报再查一次/
        : /tell only me the result.*do not run another check/,
    );
    for (const value of [number, ui.website.value, ui.payee.value, ui.network.value]) assert.ok(!text.includes(value));
    ui.language.onclick();
  }
  for (const file of ["index.html", "zh/index.html", "mcp-score/daily.py"]) {
    const source = read(file);
    assert.match(source, /expected_payee.*network/);
    assert.match(source, /valid report\.ticket.*Never request a replacement|仍有效的 report\.ticket.*不再申请/);
    assert.doesNotMatch(source, /有效回报票据|valid ticket from this check/);
    assert.match(source, /另行同意.*仍允许|agree separately.*still allows/);
  }
});

test("lookup sends only check fields, clearing the old result before a new action", async () => {
  const { ui, calls, submit } = load();
  await submit();
  assert.equal(calls[0].url.search, "");
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    agent: number,
    lang: "zh",
    action: "connect",
    offset: 0,
    statement_offset: 0,
  });
  assert.equal(calls[0].options.credentials, "omit");
  assert.equal(calls[0].options.referrerPolicy, "no-referrer");
  ui.action.value = "pay";
  ui.check.oninput();
  assert.equal(ui.results.hidden, true);
  assert.equal(ui.payment.hidden, false);
  await submit();
  assert.equal(JSON.parse(calls[1].options.body).action, "pay");
  ui.website.value = "https://example.com/?secret=1";
  await submit();
  assert.equal(calls.length, 2);
});

test("rejects misplaced secrets before sending, and passes on failed confirmation", async () => {
  const { ui, submit, calls } = load();
  ui.action.value = "pay";
  for (const field of ["website", "payee", "network"]) {
    for (const value of [
      number,
      "user:pw@example.com",
      "example.com?x=1",
      "localhost",
      "https://127.0.0.1",
      "example.com/%3Ftoken",
    ]) {
      ui[field].value = value;
      await submit();
    }
    ui[field].value = "";
  }
  assert.equal(calls.length, 0);
  ui.confirmation.value = "failed";
  await submit();
  assert.equal(JSON.parse(calls[0].options.body).confirmation, "failed");
});
test("a stop on the next page replaces the previous answer and requires a restart", async () => {
  const r = { results: {}, receipts: [], statements: [], revision: 1, next_offset: 20 };
  const { ui, submit } = load([
    { next: "Ask", explanation: [], records: r },
    { next: "Stop", explanation: ["已停用"], records: { ...r, revision: 2, identity: { stopped_at: "today" } } },
  ]);
  await submit();
  await ui.results.children.at(-1).onclick();
  assert.match(ui.progress.textContent, /重新查询/);
  assert.match(JSON.stringify(ui.results.children), /Stop.*已停用/);
  assert.doesNotMatch(JSON.stringify(ui.results.children), /Ask/);
});

test("installed rules agree on action changes, consent and missing tickets", () => {
  for (const path of [
    "GEMINI.md",
    "agents/AGENTS-snippet.md",
    "integrations/agents-md/snippet.md",
    "integrations/cursor/synthfide-check.mdc",
    "integrations/claude-code/CLAUDE-snippet.md",
    "integrations/claude-code/synthfide-check/SKILL.md",
    "skills/check-mcp-before-install/SKILL.md",
    "plugins/synthfide/skills/check-mcp-before-install/SKILL.md",
    "llms.txt",
    "mcp-server/llms.txt",
  ]) {
    const s = read(path);
    for (const token of [
      "POST https://mcp.synthfide.com/agent",
      "connect",
      "share_data",
      "pay",
      "action",
      "valid ticket",
      "separate user consent",
      "另行同意",
      "不补领、不替代",
    ])
      assert.ok(s.includes(token), path + " " + token);
    for (const token of [
      "only prepare installation and use instructions",
      "set both passwords",
      "同一终端",
      "另存停用凭据",
      "独立可信环境",
    ])
      assert.ok(s.includes(token), path + " " + token);
    assert.doesNotMatch(s, /用过之后：\*\* 用|agent\?agent=<(their number|对方编号)>/);
  }
});

test("only supported public card paths and full addresses start a request", async () => {
  const { ui, submit, calls } = load();
  for (const path of [
    "/reset-password/EXAMPLE",
    "/access-token/EXAMPLE",
    "/invite/hidden",
    "/opaque.json",
    "/a/../agent.json",
    "/Team/Agent.json",
    "/agent.json/",
    "/api",
    "/sse",
    "/mcp?utm_source=public",
  ]) {
    ui.website.value = "https://example.com" + path;
    await submit();
  }
  ui.website.value = "https://example.com/.well-known/agent-card.json";
  ui.action.value = "pay";
  ui.network.value = "solana:" + "a".repeat(32);
  for (const bad of ["a".repeat(32), "z".repeat(44), "1".repeat(33), "0x" + "1".repeat(40)]) {
    ui.payee.value = bad;
    await submit();
  }
  assert.equal(calls.length, 0);
  for (const good of ["1".repeat(32), "So11111111111111111111111111111111111111112"]) {
    ui.payee.value = good;
    await submit();
  }
  assert.equal(calls.length, 2);
});

test("a different website number is never described as this number", async () => {
  const page = {
    association: "other_number",
    next: "Stop",
    explanation: [],
    records: { older_periods: true, results: {}, statements: [], receipts: [] },
  };
  const { ui, submit } = load([page, page]);
  await submit();
  const text = JSON.stringify(ui.results.children);
  assert.match(text, /网站记录中的编号与填写的不同/);
  assert.match(text, /最近 20 次/);
  assert.doesNotMatch(text, /单方声明了这个编号|网站曾列出这个编号/);
  ui.language.onclick();
  await new Promise((r) => setImmediate(r));
  assert.match(JSON.stringify(ui.results.children), /different number/);
});

test("both home instructions leave number creation and password entry to the owner", () => {
  for (const file of ["index.html", "zh/index.html", "mcp-score/daily.py"]) {
    const s = read(file);
    assert.match(s, /only prepare installation and use instructions|你只准备安装和操作说明/);
    assert.match(s, /same terminal|同一终端/);
    assert.doesNotMatch(s, /给自己建一个公开身份|create a public identity for yourself/);
  }
  assert.match(read("docs/two-clients.md"), /PowerShell 7.*UTF-8/);
});

test("a change to a partner's other work refreshes the counts even when page numbers stay the same", async () => {
  const r = { results: {}, receipts: [], statements: [], revision: 1, next_offset: 20, exclusive_partners: 1 };
  const { ui, submit } = load([
    { next: "Ask", explanation: [], records: r },
    { next: "Ask", explanation: [], records: { ...r, exclusive_partners: 0 } },
  ]);
  await submit();
  await ui.results.children.at(-1).onclick();
  assert.match(ui.progress.textContent, /重新查询/);
});

test("the latest website number also takes precedence over a stale label", async () => {
  const { ui, submit } = load([
    {
      association: "website_only",
      next: "Stop",
      explanation: [],
      records: { site: { declared: "different" }, results: {}, statements: [], receipts: [] },
    },
  ]);
  await submit();
  const text = JSON.stringify(ui.results.children);
  assert.match(text, /网站记录中的编号与填写的不同/);
  assert.doesNotMatch(text, /网站曾列出这个编号|单方声明了这个编号/);
});

test("a matching latest number and a conflicting profile never blame the current website", async () => {
  const page = {
    association: "other_number",
    next: "Stop",
    explanation: [],
    records: { site: { declared: number }, results: {}, statements: [], receipts: [] },
  };
  for (const details of [false, true]) {
    const sentences = [
      "网站记录中的编号不同。请停下来，向主人核对。",
      "The website records show different numbers. Stop and check with the owner.",
    ];
    const { ui, submit } = load(
      sentences.map((s) =>
        details ? { ...page, reasons: ["NUMBER_DISAGREEMENT", "CONFLICT"], explanation: [s] } : page,
      ),
    );
    await submit();
    for (const sentence of sentences) {
      const text = JSON.stringify(ui.results.children);
      assert.equal(text.split(sentence).length, 2);
      assert.doesNotMatch(
        text,
        /声明的是另一个编号|与填写的不同|lists a different number|record shows a different number/,
      );
      ui.language.onclick();
      await new Promise((r) => setImmediate(r));
    }
  }
});
test("a number without a website is said to be in use; a stop, a conflict, data and payments keep their warning", async () => {
  const identity = { id: number, first_at: "2026-12-24" },
    base = {
      status: "review",
      action: "connect",
      reasons: ["NO_WEBSITE", "UNCONFIRMED"],
      next: "先停下来问主人。",
      explanation: [],
      records: { identity, total: 0, partners: 0, results: {}, statements: [], receipts: [], next_offset: null },
    };
  const heading = async (data) => {
    const { ui, submit } = load([data]);
    await submit();
    return ui.results.children[0].textContent;
  };
  assert.equal(await heading(base), "这个编号正在使用。");
  for (const other of [
    { action: "pay" },
    { action: "share_data" },
    { status: "mismatch", reasons: ["NO_WEBSITE", "STOPPED"] },
    { status: "unknown", reasons: ["NO_WEBSITE", "UNAVAILABLE"] },
    { reasons: ["NO_WEBSITE", "KEY_ONLY"] },
    { reasons: ["UNLINKED", "UNCONFIRMED"] },
    { records: { ...base.records, identity: null } },
    { records: { ...base.records, identity: { ...identity, stopped_at: "2026-12-24" } } },
  ])
    assert.equal(await heading({ ...base, ...other }), base.next, JSON.stringify(other));
});
