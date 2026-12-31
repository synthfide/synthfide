// The install entries that clients and skill directories read stay in step with the server they point to.
// 各客户端和技能目录读取的安装入口，与它们指向的服务器保持一致。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, readdirSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8").replace(/\r\n/g, "\n"); // a Windows checkout may use CRLF
const json = (p) => JSON.parse(read(p));
const pkg = json("mcp-server/package.json"),
  server = json("mcp-server/server.json");
const remote = server.remotes.find((r) => r.type === "streamable-http").url;

test("Python test instructions agree in both languages and the three test jobs meet the minimum", () => {
  for (const folder of ["", "mcp-score/"]) {
    assert.match(read(folder + "README.md"), /tests.*Python 3\.11 or later|Python 3\.11 or later.*tests/i);
    assert.match(read(folder + "README.zh.md"), /测试.*Python 3\.11 或更高版本/);
  }
  for (const job of ["test", "mcp-score-tests", "site-cloudflare"]) {
    const version = read(`.github/workflows/${job}.yml`).match(/python-version:\s*["']?3\.(\d+)/);
    assert.ok(version && Number(version[1]) >= 11, job);
  }
});

test("agent instructions distinguish published exercises from user reports", () => {
  for (const path of [
    "llms.txt",
    "mcp-server/llms.txt",
    "agents/AGENTS-snippet.md",
    "skills/check-mcp-before-install/SKILL.md",
  ]) {
    for (const term of [
      "trial",
      "latest",
      "last_7d",
      "listed",
      "connected",
      "attempted",
      "stopped_at",
      "reason",
      "trial_note",
      "first results are not out yet",
      "首次结果还没出来",
      "Not verified",
      "未验证",
      "contains_all",
      "usage_30d",
      "公开练习",
      "/mcp/try/",
      "Could not confirm whether the tool is listed",
      "没能确认工具是否在清单里",
      "Public exercise results could not be confirmed right now",
      "暂时无法确认公开练习结果",
      "wrong_answer",
      "did not include all the required phrases",
      "回答没包含全部指定原文",
    ])
      assert.ok(read(path).includes(term), path + " " + term);
  }
});

test("task lookup examples, privacy and exercise rules reach both languages", () => {
  for (const file of [
    "llms.txt",
    "mcp-server/llms.txt",
    "agents/AGENTS-snippet.md",
    "skills/check-mcp-before-install/SKILL.md",
    "integrations/agents-md/snippet.md",
    "integrations/claude-code/synthfide-check/SKILL.md",
  ]) {
    for (const text of [
      "find_tool",
      "https://mcp.synthfide.com/find",
      "read the text of a web page",
      "读取网页正文",
      "Synthfide does not save your request text.",
      "Synthfide 不保存需求文字。",
    ])
      assert.ok(read(file).includes(text), file);
  }
  for (const folder of ["", "mcp-server/", "mcp-score/"]) {
    assert.match(
      read(folder + "README.md"),
      /transparency scores, tiers and transparency rankings unchanged.*exercise results as one source of evidence/,
    );
    assert.match(
      read(folder + (folder === "mcp-server/" ? "README.zh-CN.md" : "README.zh.md")),
      /练习不影响透明度分数、等级和透明度排名。“按需求找工具”会把练习结果作为证据之一。/,
    );
  }
});

test("one skill text everywhere it is published", () => {
  const skill = read("skills/check-mcp-before-install/SKILL.md");
  assert.equal(
    read("plugins/synthfide/skills/check-mcp-before-install/SKILL.md"),
    skill,
    "copy skills/ into plugins/synthfide/skills/",
  );
  assert.match(skill, /^---\nname: check-mcp-before-install\ndescription: .+\n---\n/);
  const all = [];
  const walk = (d) => {
    for (const e of readdirSync(new URL(`../${d}`, import.meta.url), { withFileTypes: true })) {
      if (e.name === ".git" || e.name === "node_modules") continue;
      const p = `${d}${e.name}`;
      if (e.isDirectory()) walk(`${p}/`);
      else if (e.name === "SKILL.md") all.push(p);
    }
  };
  walk("");
  const template = "integrations/claude-code/synthfide-check/SKILL.md";
  assert.match(read(template), /^---\nname: synthfide-check\ndescription: .+\n---\n/);
  assert.deepEqual(all.sort(), [
    template,
    "plugins/synthfide/skills/check-mcp-before-install/SKILL.md",
    "skills/check-mcp-before-install/SKILL.md",
  ]);
});

test("Claude Code marketplace and plugin point at the live server, same version as npm", () => {
  const mk = json(".claude-plugin/marketplace.json"),
    plugin = json("plugins/synthfide/.claude-plugin/plugin.json");
  assert.equal(mk.plugins.length, 1);
  assert.equal(mk.plugins[0].name, plugin.name);
  assert.ok(existsSync(new URL(`../${mk.plugins[0].source}/.claude-plugin/plugin.json`, import.meta.url)));
  assert.equal(plugin.version, pkg.version);
  const mcp = json("plugins/synthfide/.mcp.json").mcpServers.synthfide;
  assert.deepEqual(mcp, { type: "http", url: remote });
  assert.equal(plugin.network, undefined, "the directory accepts network only from Verified organizations");
  assert.equal(plugin.privacyPolicyUrl, "https://synthfide.com/privacy/");
  assert.equal(plugin.supportUrl, "https://github.com/synthfide/synthfide/issues");
  assert.equal(plugin.documentationUrl, "https://github.com/synthfide/synthfide/blob/main/plugins/synthfide/README.md");
  assert.ok(existsSync(new URL("../plugins/synthfide/.claude-plugin/icon.png", import.meta.url)));
});

test("Cursor (Grok Build) marketplace and plugin match the Claude Code plugin", () => {
  const mk = json(".cursor-plugin/marketplace.json"),
    cur = json("plugins/synthfide/.cursor-plugin/plugin.json");
  const claude = json("plugins/synthfide/.claude-plugin/plugin.json");
  assert.deepEqual(
    mk.plugins.map((p) => [p.name, p.source]),
    [[cur.name, "plugins/synthfide"]],
  );
  for (const k of ["name", "version", "description", "homepage", "repository", "license"])
    assert.equal(cur[k], claude[k], k);
  assert.ok(existsSync(new URL(`../plugins/synthfide/${cur.logo}`, import.meta.url)));
  assert.deepEqual(json("plugins/synthfide/mcp.json"), { mcpServers: { synthfide: { url: remote } } });
});

test("the plugin folder has the README a directory listing shows", () => {
  const md = read("plugins/synthfide/README.md").replace(/```.*?```/gs, "");
  assert.ok(md.split(/\s+/).filter((w) => /[A-Za-z]/.test(w)).length >= 40);
  assert.match(md, /## 中文|（中文）/);
  assert.ok(md.includes(remote) && md.includes("https://synthfide.com/privacy/"));
});

test("Gemini CLI extension sits at the repository root and points at the live server", () => {
  const g = json("gemini-extension.json");
  assert.equal(g.name, "synthfide");
  assert.equal(g.version, pkg.version);
  assert.deepEqual(g.mcpServers, { synthfide: { httpUrl: remote } });
  assert.ok(existsSync(new URL(`../${g.contextFileName}`, import.meta.url)));
  assert.match(read(g.contextFileName), /check_mcp/);
});

test("Cline install guide uses the live server and a transport Cline reads as Streamable HTTP", () => {
  const md = read("mcp-server/llms-install.md");
  const blocks = [...md.matchAll(/```json\n(.*?)```/gs)].map((m) => JSON.parse(m[1]).mcpServers.synthfide);
  assert.deepEqual(blocks[0], { type: "streamableHttp", url: remote });
  assert.deepEqual(blocks[1], { command: "npx", args: ["-y", pkg.name] });
  assert.match(md, /## 中文/);
  assert.match(
    md,
    /raw\.githubusercontent\.com\/synthfide\/synthfide\/main\/skills\/check-mcp-before-install\/SKILL\.md/,
  );
  assert.ok(existsSync(new URL("../skills/check-mcp-before-install/SKILL.md", import.meta.url)));
});

test("every description a directory shows is in English and Chinese", () => {
  const han = /[\u4e00-\u9fff]/,
    latin = /[A-Za-z]{4}/;
  const mk = json(".claude-plugin/marketplace.json");
  const texts = {
    marketplace: mk.description,
    entry: mk.plugins[0].description,
    plugin: json("plugins/synthfide/.claude-plugin/plugin.json").description,
    gemini: json("gemini-extension.json").description,
    skill: read("skills/check-mcp-before-install/SKILL.md").match(/^description: (.+)$/m)[1],
  };
  for (const [k, t] of Object.entries(texts)) {
    assert.match(t, han, k);
    assert.match(t, latin, k);
  }
});

test("the agent instructions never send URL secrets and promise no response time", () => {
  for (const p of ["skills/check-mcp-before-install/SKILL.md", "GEMINI.md", "agents/AGENTS-snippet.md"]) {
    const t = read(p);
    assert.match(t, /`#`/, p);
    assert.match(t, /password/, p);
    assert.match(t, /密码/, p);
    assert.doesNotMatch(t, /within a second|一秒/, p);
  }
});
