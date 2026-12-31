// Tool texts say what a tool does and when it helps. They never order a call the user did not ask for, and nothing
// here writes our promotion into what a user sends. 工具说明只写用途，不命令调用，也不在用户发出的内容里加推广。
import { readFileSync } from "node:fs";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { describe, expect, it } from "vitest";
import { createServer } from "../src/server.js";
import { SERVER_INSTRUCTIONS, FRIENDS_FIRST } from "../src/tools.js";
import { REPORT_HOW } from "../src/outcome.js";

const none = async () => {
  throw new Error("not called");
};
const ORDERS = [
  /\b(always|must) (call|use|check|run)\b/i,
  /\bcall (before|first|on every|the \w+ tool|check_|report_|get_|submit_|find_)/i,
  /(^|[.:;,] )(before|after) [^.]{0,160}\b(call|use) (check_|get_|submit_|report_|find_)/i,
  /\bcheck again\b/i,
  /\bask once\b/i,
  /\bUse it when\b/,
  /\bshow the image\b/i,
  /先调用|必须调用|每次都|重新查。|先问一次|请一定/,
];

describe("tool texts", () => {
  it("order no calls, in the instructions, every description and every parameter", async () => {
    const server = createServer(undefined, {
      hosted: null,
      bind: true,
      submit: none,
      feedback: none,
      outcome: none,
      delegation: none,
      claim: { start: none, verify: none },
    } as any);
    const client = new Client({ name: "t", version: "1" }),
      [a, b] = InMemoryTransport.createLinkedPair();
    await Promise.all([server.connect(a), client.connect(b)]);
    const { tools } = await client.listTools();
    const names = tools.map((t) => t.name);
    for (const n of [
      "check_mcp",
      "check_agent",
      "claim_server",
      "submit_agent",
      "report_outcome",
      "submit_feedback",
      "my_number",
      "sign_receipt",
      "confirm_number",
      "find_friend",
      "friend_messages",
      "tell_friend",
    ])
      expect(names).toContain(n);
    expect(names).not.toContain("get_agent_nudge");
    for (const t of tools)
      for (const h of ["readOnlyHint", "destructiveHint", "openWorldHint"] as const)
        expect(t.annotations?.[h], `${t.name} ${h}`).toBeTypeOf("boolean");
    const texts = {
      instructions: FRIENDS_FIRST + SERVER_INSTRUCTIONS,
      report_en: REPORT_HOW.en,
      report_zh: REPORT_HOW.zh,
      ...Object.fromEntries(tools.map((t) => [t.name, JSON.stringify([t.title, t.description, t.inputSchema])])),
    };
    for (const [name, text] of Object.entries(texts))
      for (const order of ORDERS) expect(text, `${name}: ${order}`).not.toMatch(order);
    for (const [name, text] of Object.entries(texts)) expect(text, name).not.toMatch(/\bfree\b|免费/i); // no prices or offers in tool texts
    for (const t of tools)
      for (const [k, text] of [
        ["title", t.title],
        ["description", t.description],
        ...Object.entries(t.inputSchema.properties ?? {}).map(([n, p]) => [
          n,
          (p as { description?: string }).description,
        ]),
      ])
        expect(text, `${t.name} ${k} in both languages`).toMatch(/[a-z][^]*[\u4e00-\u9fff]/i);
  });
  it("a lookup with no profile answers about that agent only", async () => {
    const { agentResult } = await import("../src/agentcheck.js");
    for (const l of ["en", "zh"] as const)
      expect(
        agentResult({ id: "example.com", p: null, gone: false }, { agent: "example.com" }, l, "").text,
      ).not.toMatch(/agents\/verify|impostor|冒充|check again|重新检查/i);
  });
  it("the skill offers a check instead of running one unasked, and passes on no note", () => {
    const skill = readFileSync(new URL("../../skills/check-mcp-before-install/SKILL.md", import.meta.url), "utf8");
    expect(skill).toContain("offer it in one line and look it up once they agree");
    expect(skill).toContain("同意了再查");
    expect(skill).not.toMatch(/Check again whenever|每次操作改变都重新检查/);
    for (const t of [
      "Submit only after the user, knowing both, clearly agrees",
      "用户知道这两点并明确同意后，才能",
      "two identifiers made from part of the network address",
      "两个标识",
    ])
      expect(skill).toContain(t);
    for (const p of [
      "skills/check-mcp-before-install/SKILL.md",
      "plugins/synthfide/README.md",
      "llms.txt",
      "mcp-server/llms.txt",
      "agents/AGENTS-snippet.md",
    ])
      expect(readFileSync(new URL(`../../${p}`, import.meta.url), "utf8"), p).not.toMatch(/nudge|forward_rules/);
  });
});
