// The install entries that clients and skill directories read stay in step with the server they point to.
// 各客户端和技能目录读取的安装入口，与它们指向的服务器保持一致。
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, readdirSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const json = (p) => JSON.parse(read(p));
const pkg = json("mcp-server/package.json"), server = json("mcp-server/server.json");
const remote = server.remotes.find((r) => r.type === "streamable-http").url;

test("one skill text everywhere it is published", () => {
  const skill = read("skills/check-mcp-before-install/SKILL.md");
  assert.equal(read("plugins/synthfide/skills/check-mcp-before-install/SKILL.md"), skill, "copy skills/ into plugins/synthfide/skills/");
  assert.match(skill, /^---\nname: check-mcp-before-install\ndescription: .+\n---\n/);
  const all = [];
  const walk = (d) => { for (const e of readdirSync(new URL(`../${d}`, import.meta.url), { withFileTypes: true })) {
    if (e.name === ".git" || e.name === "node_modules") continue;
    const p = `${d}${e.name}`;
    if (e.isDirectory()) walk(`${p}/`); else if (e.name === "SKILL.md") all.push(p);
  } };
  walk("");
  assert.deepEqual(all.sort(), ["plugins/synthfide/skills/check-mcp-before-install/SKILL.md", "skills/check-mcp-before-install/SKILL.md"]);
});

test("Claude Code marketplace and plugin point at the live server, same version as npm", () => {
  const mk = json(".claude-plugin/marketplace.json"), plugin = json("plugins/synthfide/.claude-plugin/plugin.json");
  assert.equal(mk.plugins.length, 1);
  assert.equal(mk.plugins[0].name, plugin.name);
  assert.ok(existsSync(new URL(`../${mk.plugins[0].source}/.claude-plugin/plugin.json`, import.meta.url)));
  assert.equal(plugin.version, pkg.version);
  const mcp = json("plugins/synthfide/.mcp.json").mcpServers.synthfide;
  assert.deepEqual(mcp, { type: "http", url: remote });
  assert.deepEqual(plugin.network.hosts, [new URL(remote).host]);
  assert.ok(existsSync(new URL("../plugins/synthfide/.claude-plugin/icon.png", import.meta.url)));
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
});
