// Exercise the generated scripts with a small DOM and controlled response order.
import { home, tick, knownQueries } from "./home-fixture.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const bundle = execFileSync(
  process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"),
  ["-B", "-X", "utf8", "-c", "import build,sys;sys.stdout.buffer.write(build.mcp_js().encode())"],
  { cwd: new URL("../mcp-score/", import.meta.url), encoding: "utf8" },
);

test("only the second meaningful character starts both downloads, once per page, outside IME composition", async () => {
  const h = home();
  assert.equal(h.calls.length, 0);
  await h.type(" - a. ");
  h.hq.emit("compositionstart");
  await h.type("zhong");
  await h.type("中文", true);
  assert.equal(h.calls.length, 0);
  h.hq.emit("compositionend");
  await h.type("中文");
  await h.type("Another name");
  await h.type("");
  assert.deepEqual(
    h.calls.map(([u]) => u),
    ["./mcp/api/index.json", "./agents/api/suggest.json"],
  );
  assert.equal(h.examples.hidden, false);
  assert.equal(h.hsug.hidden, true);
});

test("mixed names, domains and brands stay grouped with three choices per side", async () => {
  const h = home({
    servers: [0, 1, 2, 3].map((i) => ["com.acme/tool" + i, i ? "Acme " + i : "Acme", 94]),
    agents: [0, 1, 2, 3].map((i) => ["acme.com/team/" + i, "Acme " + i]),
  });
  for (const v of ["Acme", "acme.com", "https://acme.com/"]) {
    await h.type(v, true);
    assert.deepEqual(h.jumps, []);
    assert.deepEqual(
      h.hsug.children.filter((x) => x.className === "group").map((x) => x.textContent),
      ["Tools", "AI agents"],
    );
    const links = h.hsug.children.flatMap((x) => x.children.filter((a) => a.tag === "a"));
    assert.equal(links.length, 6);
    assert.match(links[0].href, /mcp\/s\/com.acme/);
    assert.equal(links[3].href, "./agents/a/acme.com/team/0/");
  }
});

test("only a unique exact result opens, never a fuzzy name, a shared host or a failed list", async () => {
  const agents = [
    ["one.example/Mixed", "Only One"],
    ["one.example/Two", "Two"],
  ];
  const h = home({ agents, servers: [["com.stripe/mcp", "Stripe", 94]] }, "zh");
  await h.type("Only", true);
  await h.type("one.example", true);
  assert.deepEqual(h.jumps, []);
  await h.type("Only One", true);
  assert.deepEqual(h.jumps, []);
  assert.equal(h.hsug.children[1].firstChild.href, "../agents/a/one.example/Mixed/");
  await h.type("Stripe", true);
  assert.deepEqual(h.jumps, ["../mcp/s/com.stripe/mcp/"]);
  const malformed = home({ agents, servers: [null] });
  await malformed.type("Only One", true);
  assert.deepEqual(malformed.jumps, []);
  const bad = home({ agents, servers: new Error("offline") });
  await bad.type("Only One", true);
  assert.deepEqual(bad.jumps, []);
  assert.match(bad.hsug.textContent, /could not load/);
});

test("late indexes cannot redirect, replace newer matches or reopen a closed list", async () => {
  for (const action of ["escape", "changed", "mixed"]) {
    let respond;
    const h = home({ servers: [["com.acme/mcp", "Acme"]], agents: new Promise((r) => (respond = r)) });
    await h.type("Acme", true);
    assert.deepEqual(h.jumps, []);
    assert.match(h.hsug.textContent, /Acme/);
    if (action === "escape") h.hq.emit("keydown", { key: "Escape" });
    if (action === "changed") await h.type("unrelated");
    respond([["acme.com", "Acme AI"]]);
    await tick();
    assert.deepEqual(h.jumps, []);
    if (action === "escape") assert.equal(h.hsug.hidden, true);
    if (action === "changed") {
      assert.doesNotMatch(h.hsug.textContent, /Acme/);
      assert.match(h.hsug.textContent, /card address/);
      assert.equal(h.examples.hidden, false);
    }
  }
});

test("a tool response keeps the verdict, evidence link and copy action", async () => {
  const page = "https://synthfide.com/mcp/s/com.example/demo/";
  const h = home({ check: { verdict_level: "go", verdict: "Complete.", page } });
  await h.type("npx -y @playwright/mcp --browser chromium", true);
  const row = h.hv.children.at(-1);
  assert.equal(row.firstChild.href, page);
  row.children[1].emit("click");
  assert.deepEqual(h.copied, ["Synthfide check: Complete. Details: " + page + "?from=share"]);
});

test("the home page shows a waiting note only for listed tools without results", async () => {
  for (const trial_note of ["", "在公开练习名单里，首次结果还没出来"]) {
    const h = home({ check: { verdict_level: "ok", verdict: "已查到公开信息。", trial: null, trial_note } }, "zh");
    await h.type("npx demo", true);
    const notes = h.hv.children.filter((c) => c.className === "vn");
    assert.deepEqual(
      notes.map((c) => c.textContent),
      trial_note ? [trial_note] : [],
    );
  }
});

test("a high score still shows the separate notice for an unconfirmed run", async () => {
  for (const lang of ["en", "zh"]) {
    const trial_note =
      lang === "zh" ? "暂时无法确认公开练习结果" : "Public exercise results could not be confirmed right now";
    const verdict = lang === "zh" ? "公开信息完整。" : "Its public information is complete.";
    const h = home({ check: { score: 100, verdict_level: "go", verdict, trial: null, trial_note } }, lang);
    await h.type("npx demo", true);
    assert.equal(h.hv.firstChild.textContent, verdict);
    assert.deepEqual(
      h.hv.children.filter((c) => c.className === "vn").map((c) => c.textContent),
      [trial_note],
    );
  }
});

for (const lang of ["en", "zh"])
  test("a missing exercise result is visible below 90 (" + lang + ")", async () => {
    const zh = lang === "zh";
    const trial = {
      latest: {
        tasks: [{ id: "learn-build" }, { id: "learn-test" }],
        results: [{ id: "learn-build", status: "passed" }],
      },
      last_7d: [],
    };
    const missing = zh ? "learn-test 未验证" : "learn-test Not verified";
    const trial_note =
      (zh ? "Synthfide 公开练习 · learn-build 通过 · " : "Synthfide public exercises · learn-build Passed · ") +
      missing;
    const verdict = zh ? "已查到公开信息。" : "Public information is available.";
    const h = home({ check: { score: 89, verdict_level: "ok", verdict, trial, trial_note } }, lang);
    await h.type("npx demo", true);
    assert.equal(h.hv.firstChild.textContent, verdict);
    assert.deepEqual(
      h.hv.children.filter((c) => c.className === "vn").map((c) => c.textContent),
      [trial_note],
    );
    assert.ok(h.hv.textContent.includes(missing));
    const high = home(
      { check: { score: 90, verdict_level: "look", verdict: verdict + missing, trial, trial_note } },
      lang,
    );
    await high.type("npx demo", true);
    assert.equal(high.hv.textContent.split(missing).length, 2);
  });

test("copy keeps the verdict and replaces only the server link source", async () => {
  const base = "https://synthfide.com/mcp/s/com.example/demo/";
  for (const [page, link] of [
    [base + "?lang=zh&from=badge&from=share#checks", base + "?lang=zh&from=share#checks"],
    [base + "?from=share", base + "?from=share"],
    ["https://synthfide.com/mcp/", "https://synthfide.com/mcp/"],
    ["https://example.org/mcp/s/demo/", ""],
    [undefined, ""],
  ]) {
    const h = home({ check: { verdict_level: "go", verdict: "已出分。", name: "Demo", page } }, "zh");
    await h.type("npx demo", true);
    const row = h.hv.children.at(-1);
    row.children.at(-1).emit("click");
    assert.deepEqual(h.copied, ["Synthfide 查询：已出分。（Demo）" + (link ? " 详情：" + link : "")]);
    if (link) assert.equal(row.firstChild.href, page);
  }
});

test("lookup codes and supported card URLs use the exact endpoint", async () => {
  const card = "https://a.example/.well-known/agent-card.json";
  for (const v of [card, "synthfide:0123456789abcdef"]) {
    const h = home({ agent: { agent: { id: "a.example/Team/Agent" } } });
    await h.type(v, true);
    assert.deepEqual(
      h.calls.map(([u]) => u),
      ["https://mcp.synthfide.com/agent?agent=" + encodeURIComponent(v) + "&lang=en"],
    );
    assert.deepEqual(h.jumps, ["./agents/a/a.example/Team/Agent/"]);
  }
  const h = home({ agent: { agent: null } });
  await h.type("synthfide:123", true);
  await h.type(card + "?bad=1", true);
  assert.equal(h.calls.length, 0);
  await h.type(card, true);
  assert.equal(h.hv.children.at(-1).href, "./agents/?card=" + encodeURIComponent(card) + "#who");
  assert.deepEqual(h.jumps, []);
});

test("a declared host can differ from the tool name and a bare package matches an alias", async () => {
  const h = home({
    servers: [["org.example/remote", "Search", 95, 10, 12, true, ["shared.test", "search-cli"]]],
    agents: [["shared.test/path", "Assistant"]],
  });
  await h.type("shared.test", true);
  assert.deepEqual(h.jumps, []);
  assert.equal(h.hsug.children.filter((x) => x.className === "group").length, 2);
  await h.type("search-cli", true);
  assert.deepEqual(h.jumps, []);
  assert.equal(h.hsug.children[1].firstChild.href, "./mcp/s/org.example/remote/");
});

test("late answers for a replaced card or tool never render or redirect", async () => {
  for (const query of ["npx example", "synthfide:0123456789abcdef"]) {
    let respond;
    const pending = new Promise((r) => (respond = r));
    const h = home({ agent: pending, check: pending });
    await h.type(query, true);
    await h.type("New query");
    respond({ agent: { id: "old.example" }, verdict: "Old answer", verdict_level: "ok" });
    await tick();
    assert.deepEqual(h.jumps, []);
    assert.equal(h.hv.hidden, true);
    assert.equal(h.hv.textContent, "");
  }
});

test("opening an old query link or switching language never starts a list download", async () => {
  const h = home({}, "en", "?q=Acme");
  assert.equal(h.hq.value, "Acme");
  assert.deepEqual(h.calls, []);
  assert.match(h.hq.placeholder, /command or ID/);
  h.switchLang("zh-CN");
  assert.deepEqual(h.calls, []);
  const other = home();
  other.switchLang("zh-CN");
  assert.equal(other.hq.placeholder, "输入名称、网址、安装命令或编号");
  assert.deepEqual(other.calls, []);
  await other.type("npx demo", true);
  assert.equal(JSON.parse(other.calls[0][1].body).lang, "zh");
});

test("a GitHub response is shown as returned and a failed check stays distinct", async () => {
  for (const check of [
    { matched_by: "search", verdict: "Pick a project", verdict_level: "pick" },
    new Error("offline"),
  ]) {
    const h = home({ check });
    await h.type("github.com/Acme/Tool.git", true);
    assert.equal(JSON.parse(h.calls[0][1].body).target, "https://github.com/Acme/Tool.git");
    assert.match(h.hv.textContent, check instanceof Error ? /Could not check/ : /Pick a project/);
    assert.deepEqual(h.jumps, []);
  }
});

test("switching language with a mixed list open preserves choices and reuses both indexes", async () => {
  const h = home({ servers: [["com.acme/tool", "Acme"]], agents: [["acme.com", "Acme AI"]] });
  await h.type("Acme");
  h.switchLang("zh-CN");
  await tick();
  assert.equal(h.hsug.hidden, false);
  assert.deepEqual(
    h.hsug.children.filter((x) => x.className === "group").map((x) => x.textContent),
    ["工具", "智能体"],
  );
  assert.equal(h.calls.length, 2);
  assert.deepEqual(h.jumps, []);
});

test("private addresses never reach requests, language transfer or fallback links", async () => {
  const vectors = JSON.parse(readFileSync(new URL("../agents/tests/reach_vectors.json", import.meta.url)));
  const urls = vectors
    .filter(([url, why]) => why === "unsafe" && /^https:\/\/[a-z0-9.-]+\//i.test(url) && !/\s/.test(url))
    .map(([url]) => url);
  for (const v of new Set([
    ...urls,
    "https://example.org/apikey/DEMO/card.json",
    "hooks.slack.com/services/T0/B0/x",
    "https://discord.com/api/webhooks/1/x",
    "npx demo https://hooks.slack.com/services/T0/B0/x",
    "docker run org/img --url=https://discord.com/api/v10/webhooks/1/x",
    "https://x.com:443/jwt/abc/card.json",
  ])) {
    const h = home({ agent: { agent: null } });
    await h.type(v, true);
    assert.deepEqual(h.calls, [], v);
    assert.deepEqual(h.writes, [], v);
    assert.deepEqual(h.jumps, [], v);
    assert.equal(h.hv.children.length, 0, v);
    assert.match(h.hsug.textContent, /Remove|Check the code/, v);
  }
});

test("an embedded second URL follows the same host and path rules as a standalone URL", async () => {
  const vectors = JSON.parse(readFileSync(new URL("../agents/tests/reach_vectors.json", import.meta.url)));
  for (const [url, reason] of vectors) {
    if (reason === "invalid" || !/^https:\/\/[a-z0-9.-]+(?::\d+)?\//i.test(url) || /\s/.test(url)) continue;
    const h = home(),
      command = "npx demo --urls=https://example.org/mcp," + url;
    await h.type(command, true);
    assert.deepEqual(h.calls, reason === "unsafe" ? [] : [checkRequest(command, "en")], url);
  }
});

test("webhook hosts are blocked alone and after argument delimiters", async () => {
  for (const lang of ["en", "zh"])
    for (const url of [
      "hooks.slack.com/services/T0/B0/x",
      "discord.com/api/webhooks/1/x",
      "canary.discord.com/api/v10/webhooks/1/x",
      "Hooks.Zapier.com",
      "team.webhook.office.com.:443/path",
    ]) {
      for (const value of [
        url,
        'npx @alice/pg --url="' + url + '"',
        "npx demo --url " + url,
        'npx @alice/pg --header "X-Webhook: ' + url + '"',
        'npx @alice/pg --header "X-Webhook:' + url + '"',
        "npx demo --url=" + url,
        "npx demo --url=\x60" + url + "\x60",
        "npx demo --urls=https://safe.example/mcp," + url,
      ]) {
        const h = home({}, lang);
        await h.type(value, true);
        assert.deepEqual(h.calls, [], value);
        assert.deepEqual(h.writes, [], value);
        assert.equal(h.hsug.textContent, credentialHint[lang], value);
      }
    }
});

for (const lang of ["en", "zh"]) {
  const first = "https://example.org/mcp",
    last = "https://example.org/abcd-efgh-ijkl-mnop-qrst";
  const repo = "https://github.com/github/github-mcp-server#readme";
  const privatePath = "https://example.org/v1.0,v2.0/apikey/DEMO/card.json";
  for (const value of [
    ...[
      first + "," + last,
      "[" + first + "," + last + "]",
      "(" + first + "," + repo + ")",
      "{[" + first + "," + last + "]}",
      last + ",HTTP://example.org/mcp",
      first + ",https://example.org/a(b)[c]{d}",
    ].map((list) => 'npx @alice/pg --urls="' + list + '"'),
    "npx @alice/pg --urls='" + JSON.stringify([first, last, repo]) + "'",
    'npx @alice/pg --url="https://example.org/v1.0,v2.0/public/card.json"',
    "docker run --name test-hooks.slack.com-mock ghcr.io/github/github-mcp-server:2.3.0",
    "npm install @alice/test_hooks.slack.com_mock",
    "@alice/test_hooks.slack.com_mock",
    "com.demo/test_hooks.slack.com_mock",
    ...["a", "9", "_", "-", ".", "/", "@"].map((prefix) => "npx demo --name=" + prefix + "hooks.slack.com/path"),
    'npx demo --name=hooks.slack.com"mock"',
    "npx demo --name=hooks.slack.com:443_mock",
    "npx demo --name=hooks.slack.com_mock",
    "npx demo --name=hooks.slack.com-mock",
    "npx demo --name=hooks.slack.com.example/path",
  ])
    test(lang + " sends public command unchanged: " + value, async () => {
      const h = home({}, lang);
      await h.type(value, true);
      assert.deepEqual(h.calls, [checkRequest(value, lang)]);
    });
  for (const value of [
    privatePath,
    'npx @alice/pg --url="' + privatePath + '"',
    'npx @alice/pg --url="' + privatePath.replace(",", "-") + '"',
    "npx demo --urls=[" + first + "," + privatePath + "]",
    "npx demo --urls=" + privatePath + "," + first,
    "npx demo --urls=" + first + "HTTPS://hooks.slack.com/path",
    "npx demo --urls=" + last + ",,https://example.org/mcp",
    "npx demo --urls=[" + first + "," + last + "u]",
    "npx demo --urls=(" + first + "," + last + "())",
    "npx demo --urls=" + JSON.stringify([first, privatePath]),
    ...[" ", ":", "=", ",", '"', "'", "\x60", "(", "[", "{"].map(
      (sep) => "npx demo --value" + sep + "hooks.slack.com:443/path",
    ),
    'npx demo --url="https://example.org/a"b/apikey/x',
    "npx demo --url=hooks.slack.com:443 --other x",
    "npx demo --url=discord.com:443/api/v10/webhooks/1/x",
  ])
    test(lang + " keeps sensitive address local: " + value, async () => {
      const h = home({}, lang);
      await h.type(value, true);
      assert.deepEqual(h.calls, []);
      assert.deepEqual(h.writes, []);
      assert.equal(h.hsug.textContent, credentialHint[lang]);
    });
}

const boundaryPath = "https://example.org/abcd-efgh-ijkl-mnop-qrst";
const publicRepo = "https://github.com/github/github-mcp-server#readme";
const apostrophePath = "https://example.org/O',x/apikey/DEMO/card.json";
for (const lang of ["en", "zh"]) {
  for (const value of [
    'npx @alice/pg --label="(" --url="' + boundaryPath + ')"',
    'npx @alice/pg --url="' + boundaryPath + ')"',
    `npx @alice/pg --name="O'Brien" --url="${apostrophePath}"`,
    `npx @alice/pg --name="OBrien" --url="${apostrophePath}"`,
    'npx demo --urls="[https://example.org/mcp,test_hooks.slack.com_mock]"',
    "//hooks.slack.com/services/T0/B0/x",
    "npx @alice/pg --url=//discord.com/api/webhooks/1/x",
    "npx @alice/pg --url=discord.com:/api/webhooks/1/x",
    "npx @alice/pg --url=hooks.zapier.com --verbose",
  ])
    test(lang + " blocks the complete URL in its own argument: " + value, async () => {
      const h = home({}, lang);
      await h.type(value);
      await h.type(value, true);
      assert.deepEqual(h.calls, []);
      assert.deepEqual(h.writes, []);
      assert.equal(h.hsug.textContent, credentialHint[lang]);
    });
  for (const value of [
    `npx @alice/pg --name="O'Brien" --url='${publicRepo}'`,
    `npx @alice/pg --name="OBrien" --url='${publicRepo}'`,
    "npx @alice/pg --name=test_hooks.slack.com_mock --verbose",
    "npm install @alice/test_hooks.slack.com_mock --verbose",
  ])
    test(lang + " leaves other argument punctuation alone: " + value, async () => {
      const h = home({}, lang);
      await h.type(value, true);
      assert.deepEqual(h.calls, [checkRequest(value, lang)]);
    });
}

test("seeded command variants keep private URLs local and POST public inputs unchanged", async () => {
  let seed = 0x51a253;
  function pick(items) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return items[Math.floor((seed / 2 ** 32) * items.length)];
  }
  const blocked = [
    apostrophePath,
    'https://example.org/a"b/apikey/demo',
    "https://example.org/v1,v2/apikey/demo",
    ...["u", "uvwx", ")", "]", "}", "'", ",", "()"].map((end) => boundaryPath + end),
  ];
  for (const scheme of ["", "//", "https://", "http://"])
    for (const port of ["", ":", ":443"]) {
      blocked.push(
        scheme + "hooks.slack.com" + port + "/services/T0/B0/x",
        scheme + "discord.com" + port + "/api/webhooks/1/x",
        scheme + "canary.discord.com" + port + "/api/v10/webhooks/1/x",
        scheme + "hooks.zapier.com" + port,
        scheme + "hooks.zapier.com" + port + "/hooks/catch/1/x",
      );
      if (scheme.startsWith("http"))
        blocked.push(
          scheme + "example.org" + port + "/apikey/demo",
          scheme + "example.org" + port + "/abcd-efgh-ijkl-mnop-qrstu",
        );
    }
  const allowed = [
    publicRepo,
    boundaryPath,
    "https://example.org/O'Brien/v1,v2/a(b)",
    "test_hooks.slack.com_mock",
    "@alice/test_hooks.slack.com_mock",
    "npm install --dev @alice/pg",
    "pip install --user bob-old",
    ...knownQueries.filter(([q]) => q.startsWith("docker run")).map(([q]) => q),
  ];
  const extras = [
    '--label="("',
    "--tag=[",
    '--end=")"',
    `--name="O'Brien"`,
    "--list=x,y",
    "--attr='a,b'",
    '--label="[,]"',
    "--id=foo'bar",
    `--text="x,y'z"`,
    "--note={",
    "--verbose",
  ];
  const wrappers = [
    (v) => v,
    (v) => "'" + v + "'",
    (v) => '"' + v + '"',
    (v) => "(" + v + ")",
    (v) => "[" + v + "]",
    (v) => "{[" + v + "]}",
    (v) => JSON.stringify([v]),
    (v) => JSON.stringify(["https://example.org/mcp", v]),
    (v) => "'" + JSON.stringify([v, publicRepo]) + "'",
    (v) => '"[' + v + ',https://example.org/mcp]"',
  ];
  const pages = { en: home(), zh: home({}, "zh") };
  for (let i = 0; i < 2048; i++) {
    const prefix =
      pick(["npx @alice/pg", "docker run org/img", "uvx demo", "npm exec demo"]) +
      " " +
      pick(extras) +
      pick([" ", "\t"]) +
      pick(["--url=", "--urls=", "--url ", ""]);
    const suffix = " " + pick(extras) + " " + pick(extras);
    const wrap = pick(wrappers);
    for (const [input, secret] of [
      [pick(blocked), true],
      [pick(allowed), false],
    ]) {
      const value = prefix + wrap(input) + suffix;
      for (const [lang, h] of Object.entries(pages)) {
        const label = lang + " case " + i + ": " + value;
        await h.type(value);
        assert.deepEqual(h.calls, [], label);
        await h.type(value, true);
        assert.deepEqual(h.calls.splice(0), secret ? [] : [checkRequest(value, lang)], label);
        if (secret) assert.equal(h.hsug.textContent, credentialHint[lang], label);
        assert.deepEqual(h.writes, [], label);
      }
    }
  }
});

test("only standalone addresses and embedded HTTP URLs apply sensitive path checks", async () => {
  for (const lang of ["en", "zh"])
    for (const url of ["example.org/apikey/DEMO/card.json", "example.org:8080/a/abc123def456"]) {
      for (const value of [
        url,
        "npx demo --url=http://" + url,
        'npx @alice/pg --header "X-Webhook:https://' + url + '"',
      ]) {
        const h = home({}, lang);
        await h.type(value, true);
        assert.deepEqual(h.calls, [], value);
        assert.deepEqual(h.writes, [], value);
        assert.equal(h.hsug.textContent, credentialHint[lang], value);
      }
    }
});

test("only matched outer delimiters are removed from a URL at the path length boundary", async () => {
  const { unsafeReason } = await import("../mcp-server/src/reach.ts");
  const base = "https://example.org/abcd-efgh-ijkl-mnop-qrst";
  assert.equal(unsafeReason(base), null);
  for (const lang of ["en", "zh"]) {
    for (const end of [")", ",", "]", "'", "\x60", "()", "(a)"]) {
      const url = base + end;
      assert.equal(unsafeReason(url), "unsafe");
      for (const arg of [url, '"' + url + '"', "(" + url + ")", "[" + url + "]"]) {
        const h = home({}, lang),
          value = "npx @alice/pg --url=" + arg;
        await h.type(value, true);
        assert.deepEqual(h.calls, [], value);
        assert.deepEqual(h.writes, [], value);
        assert.equal(h.hsug.textContent, credentialHint[lang], value);
      }
    }
    for (const arg of [
      '"' + base + '"',
      "'" + base + "'",
      "\x60" + base + "\x60",
      "(" + base + ")",
      "[" + base + "]",
      '("' + base + '")',
      "example.org/public/card.json",
      "github.com/github/github-mcp-server#readme",
    ]) {
      const h = home({}, lang),
        value = "npx @alice/pg --url=" + arg;
      await h.type(value, true);
      assert.deepEqual(h.calls, [checkRequest(value, lang)], value);
    }
  }
});

test("a wrapper already closed inside the path cannot shorten its last segment", async () => {
  const { unsafeReason } = await import("../mcp-server/src/reach.ts");
  for (const [open, close] of [
    ["(", ")"],
    ["[", "]"],
    ["'", "'"],
    ['"', '"'],
    ["\x60", "\x60"],
  ]) {
    const url = "https://example.org/a" + close + "/abcd-efgh-ijkl-mnop-qrst" + close;
    assert.equal(unsafeReason(url), "unsafe");
    for (const lang of ["en", "zh"]) {
      const h = home({}, lang);
      await h.type("npx demo --url=" + open + url, true);
      assert.deepEqual(h.calls, [], url);
      assert.deepEqual(h.writes, [], url);
      assert.equal(h.hsug.textContent, credentialHint[lang], url);
    }
  }
});

test("brand conflicts and self-declared titles, hosts and card names only suggest choices", async () => {
  const own = ["com.acme/payments", "Acme Payments", 94, 10, 12, true, []];
  const other = ["io.github.other/tool", "Acme", 30, 1, 12, true, ["acme.com"]];
  for (const servers of [[other], [other, own]]) {
    const h = home({ servers });
    for (const v of ["Acme", "acme.com"]) {
      await h.type(v, true);
      assert.deepEqual(h.jumps, [], v);
      assert.match(h.hsug.textContent, /io.github.other\/tool/);
      if (servers.length === 2) assert.match(h.hsug.children[1].firstChild.href, /com.acme\/payments/);
    }
  }
  const h = home({ agents: [["other.example", "Acme"]] });
  await h.type("Acme", true);
  assert.deepEqual(h.jumps, []);
});

test("www and bare agent hosts each open only their own exact profile", async () => {
  const agents = [
    ["demo.test", "One"],
    ["www.demo.test", "Two"],
  ];
  const h = home({ agents });
  await h.type("https://www.demo.test/", true);
  await h.type("demo.test", true);
  assert.deepEqual(h.jumps, ["./agents/a/www.demo.test/", "./agents/a/demo.test/"]);
  const bare = home({ agents: agents.slice(0, 1) });
  await bare.type("www.demo.test", true);
  assert.deepEqual(bare.jumps, []);
  assert.match(bare.hsug.textContent, /demo.test/);
});

const publicQueries = [
  ...knownQueries.map(([value]) => value),
  'npx @alice/pg --header "X-Webhook:example.org/apikey/DEMO/card.json"',
  "npx demo --url example.org:8080/a/abc123def456",
  "npx demo --url=discord.com/api/users/1",
  "npx demo --url=hooks.slack.com.example/services/T0/B0/x",
  'npx @alice/pg --url="https://example.org/abcd-efgh-ijkl-mnop-qrst"',
  ...['"', "'", "\x60"].flatMap((q) => [
    "npx @alice/pg --urls=" + q + "https://example.org/mcp,https://example.org/abcd-efgh-ijkl-mnop-qrst" + q,
    "npx @alice/pg --urls=" + q + "https://example.org/mcp,https://github.com/github/github-mcp-server#readme" + q,
    "npx @alice/pg --urls=" + q + "https://github.com/github/github-mcp-server#readme https://example.org/mcp" + q,
  ]),
  'npx @alice/pg --password=""',
  "npx demo --secret='' --passwd= --token=",
  'npx demo --urls="https://one.example/mcp,https://two.example/mcp"',
  "npx demo https://github.com/modelcontextprotocol/servers#installation",
  "https://github.com/org/repo/?tab=license-1-ov-file#license",
  "npx -y @modelcontextprotocol/server-filesystem /tmp",
  "npx @playwright/mcp",
  "npx --package=@modelcontextprotocol/server-brave-search -- mcp-server-brave-search",
  "npx @modelcontextprotocol/_server-brave-search",
  "npx --package=@modelcontextprotocol/_server-brave-search@latest -- app",
  "npx --package=@modelcontextprotocol/server-brave-search -- app",
  "npx -p @modelcontextprotocol/_server-brave-search -- app",
  "npx public-server-with-a-long-descriptive-package-name",
  "npx @org/" + "x".repeat(50),
  "npx @s/" + "a".repeat(211) + "@latest",
  "npx @org/_server-" + "a1".repeat(22),
  "uvx mcp-server-git",
  "pip install -U mcp-server-git",
  "pip install --user mcp-server-git",
  "pip3 install --user mcp-server-git",
  "npm install -g synthfide-mcp",
  "docker run --user 1000:1000 org/img",
  "docker run --rm --user 1000:1000 org/img",
  "podman run --rm -u name:group org/img",
  "docker run --rm --user=1000:1000 org/img",
  "podman run -e LANG --rm --user=name:group org/img",
  "docker container run -e LANG --user=1000:1000 org/img",
  "podman run --name my-container -u name:group org/img",
  "docker run -u " + "u".repeat(45) + ":staff org/container-with-a-long-descriptive-image-name",
  "https://github.com/modelcontextprotocol/servers",
  "ssh://git@github.com/modelcontextprotocol/servers.git",
  ...["server-sequential-thinking", "server-brave-search"].flatMap((name) => {
    const pkg = "@modelcontextprotocol/" + name;
    return [pkg, "npx " + pkg];
  }),
  "docker run -u 1000:1000 org/img",
  "docker run --user=name:group org/img",
  "docker run -p 80:80 --user name:group org/img",
  "podman run --user name:group org/img",
  "podman run -u name:group org/img",
  "podman container run --rm --user 1000:1000 org/img",
  "npx -y @playwright/mcp --browser chromium",
  "uv tool run demo",
  "npm exec foo",
  "pnpm dlx foo",
  "pipx run foo",
  "docker container run -i --rm x/y",
  "@scope/pkg",
  "mcp-server-git",
  "pkg==1.0",
  "@demo/Foo@latest",
  "github.com/github/github-mcp-server",
  "https://www.github.com/a/b.git/tree/main",
  "git@github.com:Acme/Repo.git",
  "https://example.com/mcp?utm=x",
  "http://example.com:8080/Api/",
  "com.demo/FOO",
  "io.github.abelfeed/bidnetdirect-solicitations",
  "com.demo/Tool.json",
  "https://github.com/modelcontextprotocol/servers/tree/main",
  "docker run -v /srv/db-a:/data postgres",
  "docker run --volume=/srv/store-a:/data org/img",
  "docker run -v /mnt/c:/data org/img",
  'docker run --mount "type=bind,src=/my files,dst=/data" -u 1000:1000 org/img',
  "pip install curl --user",
  "pip3 install curl --user",
  "pip install --user curl",
  "npx @org/basic test",
  "docker run curlimages/curl -dvalue=ok https://example.com",
  "docker run curlimages/curl -ooutput.txt https://example.com",
  "npx demo -- -oC:/tmp/out",
  "uvx --python=C:/Python/python.exe acme",
  "npx demo -- --folder=C:\\Users\\demo",
  "npx alias@npm:@modelcontextprotocol/server-brave-search",
  "npm install alias@npm:@modelcontextprotocol/server-sequential-thinking",
  'npx "--package=@org/demo" -- app',
  "npm install a b",
  "uvx -i other real-package",
  "npx -y  @Org/Tool\t--flag",
  "npx demo -- --monkey=blue",
  "pip3 install --user -U My.Tool==2.0",
  "docker run --env-file=.env -p 80:80 org/app",
  "npx demo --password= --token='' --api_key=\"\"",
  "npx demo --token --user person:group",
  "npx demo --token-limit 500",
  "npx demo --max-tokens 500",
  "npx demo secret garden",
  "docker run org/secret:1.2",
  "npx demo Basic dXNlcjpwYXNz",
  "npx demo Bearer short",
  "npx demo Authorization: abc",
  "npx demo Bearer 12345678901",
  "npx demo Authorization: 12345678901",
  "npx demo sk-" + "a".repeat(15),
  "npx demo ghp_" + "a".repeat(19),
  "npx demo npm_" + "a".repeat(19),
  "npx demo sk-abc ghp_demo github_pat_demo npm_test xoxb-short",
  "npx demo " + "a1".repeat(60),
];
function checkRequest(target, lang) {
  return [
    "https://mcp.synthfide.com/check",
    {
      method: "POST",
      headers: { "content-type": "text/plain" },
      body: JSON.stringify({ target, lang, intent: "verify" }),
    },
  ];
}
for (const value of publicQueries)
  test("tool POST: " + value, async () => {
    for (const lang of ["en", "zh"]) {
      const h = home({}, lang);
      await h.type("  " + value + "  ", true);
      const target = value.startsWith("github.com/") ? "https://" + value : value;
      h.followLanguageLink();
      const root = lang === "en" ? "./" : "../";
      const lists = ["fetch[cli]", "fetch>1"].includes(value)
        ? [
            [root + "mcp/api/index.json", undefined],
            [root + "agents/api/suggest.json", undefined],
          ]
        : [];
      assert.deepEqual(h.calls, [...lists, checkRequest(target, lang)]);
      assert.deepEqual(h.writes, []);
      assert.deepEqual(h.history, []);
      assert.deepEqual(h.jumps, []);
    }
  });

test("brands and ordinary authentication terms still search both lists", async () => {
  for (const value of [
    "Stripe",
    "Notion",
    "Basic Auth",
    "Basic tool",
    "Basic search",
    "token limits",
    "Basic dXNlcjpwYXNz",
  ]) {
    for (const lang of ["en", "zh"]) {
      const h = home(
        {
          servers: [
            ["com.stripe/mcp", "Stripe"],
            ["com.notion/mcp", "Notion"],
            ["com.example/tool", value],
          ],
        },
        lang,
      );
      const root = lang === "en" ? "./" : "../";
      await h.type(value, true);
      assert.deepEqual(
        h.calls.map(([url]) => url),
        [root + "mcp/api/index.json", root + "agents/api/suggest.json"],
        value,
      );
      assert.deepEqual(h.writes, []);
    }
  }
});

test("unlisted names and package requirements reach the service on submit only", async () => {
  for (const lang of ["en", "zh"])
    for (const value of [
      "postgres",
      "some-package",
      "My_Package",
      "fetch[cli]",
      "fetch>1",
      "Basic Auth",
      "Basic tool",
    ]) {
      const h = home({}, lang);
      await h.type(value);
      assert.equal(h.calls.length, 2);
      await h.type(value, true);
      assert.deepEqual(h.calls.slice(2), [checkRequest(value, lang)]);
    }
});

test("a dotted name needs an explicit submit and two complete lists with no choices", async () => {
  for (const lang of ["en", "zh"]) {
    for (const data of [
      { agents: 404 },
      { agents: new Error("offline") },
      { servers: 404 },
      { agents: [["bob.old/team", "Bob"]] },
      { servers: [["old.bob/tool", "Bob"]] },
    ]) {
      const h = home(data, lang);
      await h.type("bob.old", true);
      assert.equal(h.calls.length, 2);
      assert.ok(h.calls.every(([, init]) => !init));
    }
    let release;
    const h = home({ agents: new Promise((r) => (release = r)) }, lang);
    await h.type("Bob.Old");
    assert.equal(h.calls.length, 2);
    await h.type("Bob.Old", true);
    assert.equal(h.calls.length, 2);
    release([]);
    await tick();
    assert.deepEqual(h.calls.slice(2), [checkRequest("Bob.Old", lang)]);
  }
});

test("a short identifier still needs an explicit submission before checking", async () => {
  const h = home();
  await h.type("x_");
  assert.deepEqual(h.calls, []);
  await h.type("x_", true);
  assert.deepEqual(h.calls, [checkRequest("x_", "en")]);
});

test("a suggestion or verdict pick checks its exact Registry name, including on resubmit", async () => {
  for (const name of ["io.github.abelfeed/bidnetdirect-solicitations", "com.demo/Foo"]) {
    for (const lang of ["en", "zh"])
      for (const pick of [false, true]) {
        const h = home(
          { servers: [[name, "Demo"]], check: { verdict_level: "pick", candidates: [{ name, title: "Demo" }] } },
          lang,
        );
        await h.type(pick ? "npx demo" : "Demo", pick);
        const button = pick ? h.hv.children[1].firstChild : h.hsug.children[1].children[1];
        button.emit("click");
        await tick();
        assert.equal(h.hq.value, "Demo");
        assert.deepEqual(h.calls.at(-1), checkRequest(name, lang));
        await h.type("Demo", true);
        assert.deepEqual(h.calls.slice(-2), [checkRequest(name, lang), checkRequest(name, lang)]);
        h.switchLang(lang === "en" ? "zh-CN" : "en");
        await tick();
        assert.deepEqual(h.calls.at(-1), checkRequest(name, lang === "en" ? "zh" : "en"));
        assert.deepEqual(h.writes, []);
      }
  }
});

test("supported card paths go directly to the agent lookup and shared endpoints offer a choice", async () => {
  for (const url of [
    "https://x.com/agent.json",
    "https://example.com/agent-card",
    "https://example.com/a2a/card.json",
  ]) {
    const h = home({ agent: { agent: null } });
    await h.type(url, true);
    assert.deepEqual(
      h.calls.map(([u]) => u),
      ["https://mcp.synthfide.com/agent?agent=" + encodeURIComponent(url) + "&lang=en"],
    );
  }
  for (const path of ["/mcp"])
    for (const kind of [0, 1]) {
      const h = home({ agent: { agent: null } });
      await h.type("https://example.com" + path, true);
      assert.deepEqual(h.calls, []);
      const buttons = h.hsug.firstChild.children;
      assert.deepEqual(
        buttons.map((b) => b.textContent),
        ["Tool", "AI agent card"],
      );
      buttons[kind].emit("click");
      await tick();
      assert.match(h.calls[0][0], kind ? /\/agent\?/ : /\/check$/);
    }
});

test("missing agent suggestions leave only tool candidates, with no error, wait or redirect", async () => {
  const h = home({ agents: 404, servers: [["com.acme/mcp", "Acme", 98, 11, 12, true]] });
  for (const query of ["Acme", "absent", "Acme"]) {
    await h.type(query, true);
    assert.deepEqual(h.jumps, []);
    assert.doesNotMatch(h.hsug.textContent, /Checking|could not load|AI agents/i);
    if (query === "Acme") assert.match(h.hsug.textContent, /Tools.*Acme/);
  }
  assert.equal(h.calls.length, 2);
});

test("legacy #q with the new directory script still searches a six-column index", async () => {
  const h = home({ legacy: bundle, agents: 404, servers: [["com.acme/mcp", "Acme", 98, 11, 12, true]] });
  await h.type("Acme");
  assert.equal(h.results.children[1].firstChild.href, "../mcp/s/com.acme/mcp/");
  await h.type("npx demo", true);
  assert.equal(JSON.parse(h.calls.at(-1)[1].body).target, "npx demo");
});

test("invalid aliases release the loading state and a new input retries the broken index", async () => {
  const data = { servers: [["com.acme/tool", "Test", 87, 8, 10, true, [null]]] };
  const h = home(data);
  await h.type("acme.com", true);
  assert.match(h.hsug.textContent, /could not load/);
  assert.doesNotMatch(h.hsug.textContent, /Checking/);
  data.servers = [["com.acme/tool", "Test", 87, 8, 10, true, ["acme.com"]]];
  await h.type("acme.com");
  assert.equal(h.calls.filter(([url]) => url.includes("index.json")).length, 2);
  assert.match(h.hsug.textContent, /Tools.*Test/);
});

test("public card paths keep their original spelling with canonical HTTPS hosts", async () => {
  const { unsafeReason } = await import("../mcp-server/src/reach.ts");
  const vectors = JSON.parse(readFileSync(new URL("../agents/tests/id_vectors.json", import.meta.url)));
  const cards = vectors.filter(([url, id]) => id && !unsafeReason(url));
  assert.ok(cards.some(([url]) => url === "https://x.com:/a.json"));
  for (const [url] of cards) {
    const h = home({ agent: { agent: null } });
    await h.type(url, true);
    if (new URL(url).pathname === "/") {
      assert.deepEqual(
        h.calls,
        [["./mcp/api/index.json", undefined], ["./agents/api/suggest.json", undefined], checkRequest(url, "en")],
        url,
      );
      continue;
    }
    const expected = "https://" + new URL(url).hostname.replace(/\.$/, "") + url.slice(url.indexOf("/", 8));
    if (
      [
        "/.well-known/agent-card.json",
        "/.well-known/agent.json",
        "/card.json",
        "/agent.json",
        "/a2a/card.json",
        "/agent-card.json",
      ].includes(new URL(url).pathname)
    ) {
      assert.deepEqual(
        h.calls.map(([u]) => u),
        ["https://mcp.synthfide.com/agent?agent=" + encodeURIComponent(expected) + "&lang=en"],
        url,
      );
    } else assert.deepEqual(h.calls, [], url);
  }
  for (const url of [
    "https://x.com:444/a.json",
    "https://x.com:0/a.json",
    "https://x.com:x/a.json",
    "https://x.com:/token/a.json",
  ]) {
    const h = home();
    await h.type(url, true);
    assert.deepEqual(h.calls, [], url);
  }
});

for (const kind of ["tool", "agent"])
  test("language switch keeps the chosen " + kind + " and ignores late answers", async () => {
    const url = "https://example.com/mcp",
      tool = kind === "tool";
    for (const late of [false, true]) {
      let release;
      const en = { agent: null, verdict_level: "ok", verdict: "Complete." };
      const data = { check: en, agent: en };
      if (late) data[tool ? "check" : "agent"] = new Promise((r) => (release = r));
      const h = home(data);
      await h.type(url, true);
      h.hsug.firstChild.children[tool ? 0 : 1].emit("click");
      await tick();
      if (!late) assert.match(h.hv.textContent, tool ? /Complete.*Copy/ : /No public profile/);
      data.check = { verdict_level: "ok", verdict: "已完成。" };
      data.agent = { agent: null };
      h.switchLang("zh-CN");
      assert.equal(h.hsug.hidden, true);
      assert.doesNotMatch(h.hv.textContent, /Complete|Copy|No public/);
      await tick();
      assert.equal(h.calls.length, 2);
      if (tool) assert.deepEqual(JSON.parse(h.calls[1][1].body), { target: url, lang: "zh", intent: "verify" });
      else assert.equal(h.calls[1][0], "https://mcp.synthfide.com/agent?agent=" + encodeURIComponent(url) + "&lang=zh");
      if (late) {
        release({ ...en, agent: { id: "old.example" } });
        await tick();
      }
      assert.deepEqual(h.jumps, []);
      assert.match(h.hv.textContent, tool ? /已完成.*复制/ : /暂时没找到.*名片地址/);
      assert.equal(h.hq.value, url);
      assert.deepEqual(h.writes, []);
      await h.type("https://other.example.com/mcp", true);
      assert.match(h.hsug.textContent, /你想查什么/);
    }
  });

test("legacy keyboard hint only offers Enter in either language", async () => {
  for (const lang of ["en", "zh"]) {
    const h = home({ legacy: bundle }, lang);
    await h.type("npx example");
    assert.match(h.results.textContent, lang === "en" ? /Enter/ : /回车/);
    assert.doesNotMatch(h.results.textContent, /tap|点/);
  }
});

test("script failure unlocks the input and offers bilingual help and real example links", () => {
  for (const file of ["index.html", "zh/index.html", "404.html"]) {
    const html = readFileSync(new URL("../" + file, import.meta.url), "utf8");
    const boot = html.match(/<script data-part="search-fallback">([\s\S]*?)<\/script>/);
    assert.ok(boot, file);
    const q = { disabled: true, dataset: {} },
      help = { hidden: true },
      examples = { hidden: false };
    const listeners = {};
    const doc = {
      getElementById: (id) => ({ hq: q, "search-help": help, examples })[id],
      addEventListener: (k, fn) => (listeners[k] = fn),
    };
    new Function("document", boot[1])(doc);
    listeners.DOMContentLoaded();
    assert.equal(q.disabled, false);
    assert.equal(help.hidden, false);
    assert.equal(examples.hidden, false);
    assert.match(html, /id="search-help"[^>]*>.*example.*示例/);
    assert.match(html, /href="[^"]*mcp\/s\/com.stripe\/mcp\/"/);
  }
});

const credentialHint = {
  en: "Remove any passwords, keys or tokens before checking. Your input stayed in this browser.",
  zh: "请先删掉密码、密钥或令牌再查。输入内容未发出。",
};
const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij";
const tokens = [
  ...[
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "sk-",
    "pk-",
    "rk-",
    "sk_live_",
    "pk_test_",
    "glpat-",
    "glptt-",
    "gldt-",
    "hf_",
    "dop_v1_",
    "shpat_",
    "shpss_",
    "npm_",
    "xoxb-",
    "xoxa-",
    "xoxp-",
    "xoxr-",
    "xoxs-",
    "AIza",
  ].map((prefix) => prefix + letters),
  "AKIA" + letters.slice(0, 16),
  "eyJ" + letters + "." + letters + ".abcde",
  "0x" + "f".repeat(64),
  "sfro_" + "a".repeat(43),
  "sfk_" + letters,
  "sfn_" + letters, // Synthfide's own codes
];
const credentials = [
  ...tokens,
  'npx demo --password="unfinished',
  "npx demo --token='unfinished",
  'npx @alice/pg --password="&test"',
  'npx @alice/pg --token=" demo"',
  'docker run --env PASSWORD="&demo" org/img',
  "npx demo --passwd='&demo'",
  "npx demo --api_key=' demo & x'",
  "npx demo --apikey=' '",
  'npx demo --secret="&"',
  ...tokens.map((token) => "npx @org/tool " + token),
  ...tokens.map((token) => "https://github.com/org/" + token),
  "user:pass@example.com",
  "https://user:pass@example.com/mcp",
  "docker run -e REDIS_URL=redis://:dummy@redis.example.org/0 demo",
  "redis://:dummy@redis.example.org",
  "npx demo --db=postgres://:dummy@db.example.org/x",
  "npx demo //user:pass@example.com",
  "pip install --index-url https://u:p@example.test pkg",
  "Bearer 123456789012",
  "Authorization: 123456789012",
  "Authorization: " + letters,
  "Authorization: Basic dXNlcjpwYXNz",
  "Bearer " + letters,
  "npx demo -H 'authorization: bearer " + letters + "'",
  "npx demo --password=x",
  "PASSWD=value",
  "TOKEN=x",
  "api_key=demo",
  "apikey=123",
  "npx demo --api-key value --user person:group",
  'npx demo --password "DemoPass123"',
  "docker run example --token abc123456",
  "npx demo --api-key 'x1'",
  "npx demo --github-token  abc",
  "npx demo -token abc",
  "npx demo --api-key=x",
  "docker run -e AWS_SECRET_ACCESS_KEY=abc org/img",
  'npx demo --header "X-API-Key: abc"',
  '{"env":{"API_TOKEN":"abc"}}',
  "npx demo --secret \x60x\x60",
  '--secret="value"',
  "npx demo --pass value",
  'npx demo --password "-DemoPass123"',
  "npx demo --token '-abc123456789'",
  "npx demo --pat value",
  "npx demo --pat=value",
  "npx demo --pass=value",
  'npx demo "--password" "DemoPass123"',
  "npx demo '--pat' value",
  'npx demo "--db-pass"  value',
  "docker run -esfk_" + letters + " org/img",
  "npx demo -ksfro_" + "a".repeat(43),
  "https://github.com/Org/Repo?token=abc",
  "https://example.test/Team/card.json?token=x",
];
const sensitiveLinks = [
  'npx @alice/pg --urls="https://example.org/mcp,https://example.org/abcd-efgh-ijkl-mnop-qrstu"',
  'npx @alice/pg --urls="https://example.org/mcp,hooks.slack.com/services/T0/B0/x"',
  "npx @alice/pg --urls=https://example.org/mcp,https://hooks.slack.com/services/T0/B0/x",
  "npx @alice/pg --urls=https://example.org/mcp,https://discord.com/api/webhooks/1/x",
  "npx @alice/pg https://example.org/apikey/DEMO/card.json",
  "https://example.org/mcp,https://hooks.zapier.com/path",
  'npx demo --urls="https://one.example/mcp,https://two.example/mcp,https://example.org/secret/x"',
  "npx demo https://one.example/a/https://foo.webhook.office.com/demo",
  "npx demo https://hooks.slack.com;https://example.org/mcp",
  "npx demo https://example.org/a'b/apikey/x",
  "npx demo https://example.org/abcd-efgh-ijkl-mnop-qr'st'",
  "npx demo https://example.org/abcdefghijklmnop",
  "npx demo https://example.org/abc123def456",
  "npx demo https://example.org/x%20y",
  "npx demo https://example.org/abc?x=y",
  ...[
    "?tab=readme-ov-file&token=x",
    "?tab=readme&other=1",
    "?other=value",
    "#token=demo",
    "#ghp_" + letters,
    "?tab=ghp_" + letters,
    "/apikey/demo#readme",
  ].map((s) => "https://github.com/org/repo" + s),
  "https://github.com.example/org/repo#readme",
  "https://example.com/org/repo?tab=readme-ov-file",
];
for (const [label, values] of [
  ["explicit credentials", credentials],
  ["sensitive links", sensitiveLinks],
])
  test(label + " produce a bilingual hint with zero requests or storage writes", async () => {
    for (const value of values)
      for (const lang of ["en", "zh"]) {
        const h = home({}, lang);
        await h.type(value);
        assert.equal(h.hsug.textContent, credentialHint[lang], value);
        await h.type(value, true);
        assert.equal(h.hsug.textContent, credentialHint[lang], value);
        h.switchLang(lang === "en" ? "zh-CN" : "en");
        assert.equal(h.hsug.textContent, credentialHint[lang === "en" ? "zh" : "en"], value);
        assert.equal(h.hsug.firstChild.children.length, 0, value);
        h.followLanguageLink();
        assert.deepEqual(h.calls, [], value);
        assert.deepEqual(h.writes, [], value);
        assert.deepEqual(h.history, [], value);
        assert.deepEqual(h.jumps, [], value);
        assert.deepEqual(h.feedback, [], value);
      }
  });

test("legacy links remove q without querying, retaining only allowed input in the box", async () => {
  for (const raw of [
    "npx -y demo@latest /private/path",
    "npx demo -- --folder=C:/local",
    "com.demo/Foo",
    "password=x",
  ]) {
    const h = home({}, "en", "?lang=en&q=" + encodeURIComponent(raw) + "&q=old");
    assert.deepEqual(h.history, ["/?lang=en"]);
    assert.equal(h.hq.value, raw === "password=x" ? "" : raw);
    assert.deepEqual(h.calls, []);
    assert.deepEqual(h.writes, []);
  }
});

test("the built search has no query storage or cross-page replay", () => {
  const js = readFileSync(new URL("../assets/search.js", import.meta.url), "utf8").replace(/\r\n/g, "\n");
  assert.doesNotMatch(js, /sessionStorage|localStorage|sf-home-query/);
  assert.ok(bundle.includes(js));
  for (const file of ["index.html", "zh/index.html", "404.html"]) {
    const html = readFileSync(new URL("../" + file, import.meta.url), "utf8").replace(/\r\n/g, "\n");
    assert.ok(html.includes(js), file);
    assert.doesNotMatch(html, /sf-home-query/);
  }
});

test("the card service and fallback link share a canonical host and exact path", async () => {
  const card = "https://example.com/.well-known/agent.json";
  const h = home({ agent: { agent: null } });
  await h.type(" HTTPS://EXAMPLE.COM:443/.well-known/agent.json ", true);
  assert.deepEqual(h.calls, [
    ["https://mcp.synthfide.com/agent?agent=" + encodeURIComponent(card) + "&lang=en", undefined],
  ]);
  assert.equal(h.hv.children.at(-1).href, "./agents/?card=" + encodeURIComponent(card) + "#who");
  assert.deepEqual(h.writes, []);
});

for (const kind of ["tool", "agent"])
  test("surrounding spaces preserve the selected " + kind + " across languages", async () => {
    const url = "https://example.com/mcp",
      tool = kind === "tool";
    const data = { check: { verdict: "Complete." }, agent: { agent: null } };
    const h = home(data);
    await h.type(url, true);
    h.hsug.firstChild.children[tool ? 0 : 1].emit("click");
    await tick();
    await h.type(url + " ");
    await h.type("  " + url + " ");
    data.check = { verdict: "已完成。" };
    h.switchLang("zh-CN");
    await tick();
    assert.equal(h.calls.length, 2);
    assert.equal(h.hsug.hidden, true);
    assert.match(h.hv.textContent, tool ? /已完成.*复制/ : /暂时没找到.*名片地址/);
    assert.deepEqual(h.writes, []);
    await h.type("https://new.example.com/mcp");
    assert.equal(h.hv.hidden, true);
    assert.match(h.hsug.textContent, /你想查什么/);
  });

test("a scored tool shows its medal and tier beside the answer, in both languages", async () => {
  for (const [lang, label] of [
    ["en", "Gold · Sun · 92 points"],
    ["zh", "黄金 · 太阳 · 92 分"],
  ]) {
    const h = home(
      { check: { verdict_level: "go", verdict: "Complete.", name: "com.example/demo", tier: "gold", score: 92 } },
      lang,
    );
    await h.type("com.example/demo", true);
    const t = h.hv.children.find((c) => c.className === "vtier");
    assert.ok(t, lang);
    assert.equal(t.children[0].src, "/mcp/medals/gold.webp");
    assert.equal(t.children[1].textContent, label);
  }
  for (const check of [
    { verdict_level: "go", verdict: "x", tier: "gold", score: null },
    { verdict_level: "go", verdict: "x", tier: "<img>", score: 5 },
    { verdict_level: "go", verdict: "x", tier: "pending", score: 50 },
  ]) {
    const h = home({ check });
    await h.type("com.example/demo", true);
    assert.equal(
      h.hv.children.find((c) => c.className === "vtier"),
      undefined,
      JSON.stringify(check),
    );
  }
});

test("tool paths, registry names and public tracking parameters stay with the tool lookup", async () => {
  for (const lang of ["zh", "en"])
    for (const input of [
      "https://example.com/api",
      "https://example.com/sse/",
      "example.com/api",
      "io.github.team/demo",
      "com.demo/Tool.json",
      "https://example.com/mcp?utm_source=public&utm_medium=link",
      "https://example.com/api?utm=x",
      "example.com/sse?utm_source=public",
    ]) {
      const h = home({}, lang);
      await h.type(input, true);
      assert.deepEqual(h.calls, [checkRequest(input, lang)], input);
      assert.deepEqual(h.jumps, []);
      assert.deepEqual(h.writes, []);
    }
});

test("private paths and unsupported cards cannot switch services with tracking parameters", async () => {
  for (const lang of ["zh", "en"])
    for (const host of ["example.com", "https://example.com", "//example.com"]) {
      for (const path of [
        "/Team/Agent.json",
        "/agent.json/",
        "/reset-password/abc",
        "/invite/abc",
        "/private",
        "/api/private",
        "/sse/abc",
        "/other.json",
        "/a/../mcp",
        "/agent.json?utm=x",
        "/.well-known/agent.json?utm_source=public",
      ]) {
        for (const suffix of path.includes("?") ? [""] : ["", "?utm=x", "?utm_source=public&utm_medium=link"]) {
          const h = home({}, lang),
            input = host + path + suffix;
          await h.type(input, true);
          h.switchLang(lang === "en" ? "zh-CN" : "en");
          await tick();
          assert.deepEqual(h.calls, [], input);
          assert.deepEqual(h.jumps, [], input);
          assert.deepEqual(h.writes, [], input);
        }
      }
    }
});

test("private website paths never reach either search service", async () => {
  for (const raw of [
    "example.com\\invite\\abc?utm=x",
    "example.com:bad/invite/abc",
    "example.com%2Finvite/abc",
    "https:/example.com/invite/abc",
    "https:\\\\example.com\\invite\\abc",
  ]) {
    const h = home();
    await h.type(raw, true);
    assert.deepEqual(h.calls, [], raw);
    assert.deepEqual(h.jumps, [], raw);
  }
  for (const path of [
    "/access-token/EXAMPLE",
    "/reset-password/EXAMPLE",
    "/arbitrary/secret.json",
    "/invite/EXAMPLE",
    "/other.json",
  ]) {
    for (const host of ["example.com", "https://example.com"]) {
      const h = home();
      await h.type(host + path, true);
      assert.deepEqual(h.calls, []);
      assert.deepEqual(h.jumps, []);
    }
  }
});

test("a public agent number opens its record and is sent nowhere else", async () => {
  const id = "z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK";
  for (const lang of ["en", "zh"])
    for (const only of [undefined, "agents"])
      for (const value of ["did:key:" + id, id]) {
        const h = home({}, lang, "", only),
          page = (lang === "zh" ? "../records/?lang=zh-CN" : "./records/?lang=en") + "#did:key:" + id;
        await h.type(value);
        assert.equal(h.hsug.hidden, false);
        assert.equal(h.hsug.children[1].firstChild.href, page);
        assert.match(h.hsug.textContent, /z6MkhaXg···2doK/);
        await h.type(value, true);
        assert.deepEqual(h.jumps, [page]);
        assert.deepEqual(h.calls, []);
      }
  for (const part of ["z6MkhaXg···2doK", "did:key:z6MkhaXg…2doK", "z6MkhaXg...2doK", "did:key:" + id.slice(0, -1)]) {
    const h = home({}, "zh");
    await h.type(part, true);
    assert.equal(h.hsug.textContent, "请粘贴完整的编号，缩写查不到。", part);
    assert.deepEqual([h.calls, h.jumps], [[], []]);
  }
  for (const other of ["did:web:example.com", "did:key:z3u2" + "a".repeat(40), "did:key:" + id + " secret"]) {
    const h = home({}, "zh");
    await h.type(other, true);
    assert.match(h.hsug.textContent, /^请先删掉密码/, other);
    assert.deepEqual([h.calls, h.jumps], [[], []]);
  }
});

test("the page for checking another agent puts agents first and shows tools only when no agent matches", async () => {
  const data = { servers: [["com.demo/mcp", "Demo"]], agents: [["demo.example", "Demo"]] };
  const both = home(data, "zh", "", "agents");
  await both.type("demo");
  assert.match(both.hsug.textContent, /^智能体/);
  assert.doesNotMatch(both.hsug.textContent, /工具/);
  const tool = home({ servers: data.servers }, "zh", "", "agents");
  await tool.type("demo");
  assert.match(tool.hsug.textContent, /^工具/);
  const none = home({}, "zh", "", "agents");
  await none.type("nobody", true);
  assert.match(none.hsug.textContent, /^暂时没找到。可以试试对方的网址或完整编号。/);
  assert.equal(none.hsug.firstChild.children[0].href, "../agents/#who");
  assert.ok(none.calls.every(([u]) => u.endsWith(".json")));
  const site = home({ agent: { agent: null } }, "zh", "", "agents");
  await site.type("nobody.example.com", true);
  assert.match(site.calls.at(-1)[0], /\/agent\?agent=nobody\.example\.com&lang=zh$/);
  const card = home({ agent: { agent: null } }, "zh", "", "agents");
  await card.type("https://example.com/mcp", true);
  assert.match(card.calls[0][0], /\/agent\?/);
});

test("the page for checking another agent never looks up a website as a tool", async () => {
  for (const [typed, site] of [
    ["https://example.com/?utm_source=chat", "example.com"],
    ["example.com/?utm_source=chat", "example.com"],
    ["https://www.example.com/?utm_medium=x", "www.example.com"],
  ]) {
    const h = home({ agent: { agent: null } }, "en", "", "agents");
    await h.type(typed, true);
    assert.deepEqual(
      h.calls.map(([u]) => u).filter((u) => !u.endsWith(".json")),
      ["https://mcp.synthfide.com/agent?agent=" + site + "&lang=en"],
      typed,
    );
  }
  for (const typed of ["example.com/agent-card.json", "https://example.com/api", "例子.中国/agent-card.json"]) {
    const h = home({}, "en", "", "agents");
    await h.type(typed, true);
    assert.deepEqual(h.calls, [], typed);
    assert.match(h.hsug.textContent, /^No match yet\. Try their website/, typed);
  }
  for (const typed of ["https://github.com/acme/tool", "com.example/tool", "npx demo"]) {
    const h = home({}, "en", "", "agents");
    await h.type(typed, true);
    assert.equal(h.calls[0][0], "https://mcp.synthfide.com/check", typed);
  }
  const h = home({ agents: [["example.com", "Example"]] }, "en", "", "agents");
  await h.type("https://example.com/?utm_source=chat", true);
  assert.deepEqual(h.jumps, ["./agents/a/example.com/"]);
  // A tool that shares the website's name is not the agent there.
  for (const typed of ["https://example.com/?utm_source=chat", "example.com"]) {
    const t = home({ servers: [["com.example/tool", "Example"]], agent: { agent: null } }, "en", "", "agents");
    await t.type(typed, true);
    assert.deepEqual(t.jumps, [], typed);
    assert.match(t.calls.at(-1)[0], /\/agent\?agent=example\.com&lang=en$/, typed);
  }
});
