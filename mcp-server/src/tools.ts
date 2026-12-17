import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { LABELS, NotFound, text, type Lang, type Report, type ScoreClient } from "./data.js";
import { assess, lookupId, payeeKey, REASON_TEXT, safeName, sameCard } from "./agents.js";

export const SERVER_NAME = "synthfide-mcp";
export const SERVER_VERSION = "0.6.0";
export const SERVER_INSTRUCTIONS = `Synthfide MCP Transparency Score: a free, public 0-100 score and tier (Diamond, Platinum, Gold, Silver, Bronze, Starter) for servers in the official MCP Registry, from 12 checks of public, verifiable project information. Stars, downloads and brand size do not count.
Before installing an MCP server: search_servers to find candidates, compare_servers to compare them, get_mcp_transparency_score to show one server's score card, evidence and what its maintainer can improve.
The score measures public project information. It is not a security audit, endorsement or guarantee of reliability; say so when you present it and let the user decide. score and tier are null until 80% of the checks are complete.
Before connecting to, sharing data with, or paying another AI agent: check_agent with its Agent Card URL or domain (for a payment also action "pay", the payee address and network you were given). It returns no_known_issue, review, mismatch or unknown with reasons and a profile link; on anything but no_known_issue, ask the user before going on. It reports public facts, not a guarantee.
Server names are Registry names such as io.github.owner/server-name. All tools are read-only.`;

const DISCLAIMER: Record<Lang, string> = {
  en: "The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.",
  zh: "该分数衡量可公开核验的项目信息，不是安全审计、背书或可靠性保证。",
};
const TIER: Record<string, [string, string]> = { diamond: ["Diamond", "钻石"], platinum: ["Platinum", "铂金"], gold: ["Gold", "黄金"], silver: ["Silver", "白银"], bronze: ["Bronze", "青铜"], starter: ["Starter", "起步"] };
const lang = z.enum(["en", "zh"]).default("en").describe("en or zh (Simplified Chinese)");
const ro = { readOnlyHint: true, openWorldHint: true };
type Content = { type: "text"; text: string } | { type: "image"; data: string; mimeType: string };

const reply = (content: Content[], data: Record<string, unknown>) => ({ content, structuredContent: data });
const json = (data: Record<string, unknown>) => reply([{ type: "text", text: JSON.stringify(data, null, 2) }], data);
const say = (t: string, isError = false) => ({ content: [{ type: "text" as const, text: t }], ...(isError ? { isError } : {}) });

async function guard(l: Lang, fn: () => Promise<ReturnType<typeof reply> | ReturnType<typeof say>>) {
  try { return await fn(); } catch (e) {
    return say(e instanceof NotFound
      ? (l === "zh" ? "没有找到这个服务器。请用官方 MCP Registry 的完整名称，或先用 search_servers 搜索。" : "No such server. Use its full official MCP Registry name, or find it with search_servers first.")
      : (l === "zh" ? "暂时无法读取透明度分：" : "Could not read the Transparency Score right now: ") + (e as Error).message, true);
  }
}

/** Points a tip can still add: never more than 100 - score. Text and structured data use the same numbers. */
const room = (r: Report) => (r.score == null ? 0 : Math.max(0, 100 - r.score));
const tipGain = (r: Report, g: number) => Math.min(Math.max(0, g || 0), room(r));

/** Short human summary. Points still available are capped so score + gain never exceeds 100. */
export function summary(c: ScoreClient, r: Report, l: Lang): string {
  const zh = l === "zh", tier = r.tier ? TIER[r.tier]?.[zh ? 1 : 0] ?? r.tier : null;
  const gain = Math.min(room(r), (r.tips ?? []).reduce((a, t) => a + tipGain(r, t.gain), 0));
  const out = [r.score == null
    ? (zh ? `${r.name}：分数待定（完成 80% 的检查后公布）。` : `${r.name}: score pending (published once 80% of the checks are complete).`)
    : (zh ? `${r.name}：MCP 透明度分 ${r.score}/100${tier ? `，${tier}` : ""}，通过 ${r.passed}/${r.total} 项检查。` : `${r.name}: MCP Transparency Score ${r.score}/100${tier ? `, ${tier}` : ""}, ${r.passed} of ${r.total} checks passed.`)];
  if (gain) out.push((zh ? `最多还能提升 ${gain} 分（每条建议单独计算）：` : `Up to ${gain} more points (each tip counted on its own): `) + (r.tips ?? []).slice(0, 3).map((t) => `${zh ? t.zh : t.en} (+${tipGain(r, t.gain)})`).join(zh ? "；" : "; "));
  if (r.pending) out.push(zh ? `另有 ${r.pending} 分待检查。` : `${r.pending} more points are still being checked.`);
  if (r.early_claim) out.push(zh ? "已获得早期认领标识。" : "Early Claim label: yes.");
  out.push((zh ? "完整页面：" : "Full page: ") + c.page(r.name), DISCLAIMER[l]);
  return out.join("\n");
}

function details(c: ScoreClient, r: Report, l: Lang) {
  const i = l === "zh" ? 1 : 0;
  return {
    name: r.name, title: r.title, score: r.score, tier: r.tier ?? null, percentile: r.percentile ?? null, weekly_change: r.weekly_change ?? null,
    passed: r.passed, total: r.total, pending: r.pending ?? 0, coverage: r.coverage, checked_at: r.checked_at, rules: r.rules,
    checks: Object.entries(r.status ?? {}).map(([id, status]) => ({ id, check: LABELS[id]?.[i] ?? id, status, evidence: text(r.evidence?.[id], l) || undefined })),
    improve: (r.tips ?? []).map((t) => ({ id: t.id, check: t.id ? LABELS[t.id]?.[i] : undefined, gain: tipGain(r, t.gain), how: l === "zh" ? t.zh : t.en })),
    badge_markdown: c.badge(r.name),
    claim: r.claim ? "verified" : `Add .github/synthfide.json with {"servers": ["${r.name}"]} to the repository listed in the official Registry entry (not a fork), or https://<domain>/.well-known/synthfide.json. Claiming never changes the score.`,
    early_claim: !!r.early_claim, card: c.cardUrl(r.card?.[l]), page: c.page(r.name),
  };
}

export function registerTools(server: McpServer, c: ScoreClient): void {
  server.registerTool("get_mcp_transparency_score", {
    title: "MCP Transparency Score card",
    description: "Show an MCP server's Synthfide Transparency Score as a score card image with a short summary, plus every check with its public evidence, what the maintainer can improve, the README badge and how to claim the page. `server` is the official Registry name (e.g. io.github.github/github-mcp-server) or a search word. Show the image to the person.",
    inputSchema: { server: z.string().trim().min(2).max(200).describe("Registry name or a search word"), lang },
    annotations: ro,
  }, async ({ server: q, lang: l }) => guard(l, async () => {
    const { report: r, matches } = await c.resolve(q);
    if (!r) return say(matches.length ? (l === "zh" ? `找到多个可能的服务器，请指定一个：\n` : `Several servers match. Pick one:\n`) + matches.join("\n") : (l === "zh" ? `没有找到 "${q}"。` : `No server found for "${q}".`));
    const content: Content[] = [];
    const url = c.cardUrl(r.card?.[l]); // a card from another site is neither fetched nor linked
    if (url) { try { const img = await c.card(url); content.push({ type: "image", data: img.bytes.toString("base64"), mimeType: img.type }); } catch { /* summary below carries the link */ } }
    const hint = !content.length && url ? (l === "zh" ? `\n分数卡片：![分数卡片](${url})` : `\nScore card: ![Score card](${url})`) : "";
    content.push({ type: "text", text: summary(c, r, l) + hint });
    return reply(content, details(c, r, l));
  }));

  server.registerTool("search_servers", {
    title: "Search MCP servers",
    description: "Find servers in the official MCP Registry by words in their name or title, with their Synthfide Transparency Score, best first.",
    inputSchema: { query: z.string().trim().min(1).max(200).describe("e.g. 'github' or 'postgres'"), limit: z.number().int().min(1).max(50).default(10) },
    annotations: ro,
  }, async ({ query, limit }) => guard("en", async () => {
    const results = (await c.search(query, limit)).map((e) => ({ ...e, page: c.page(e.name) }));
    return json({ query, results, disclaimer: DISCLAIMER.en });
  }));

  server.registerTool("compare_servers", {
    title: "Compare MCP servers",
    description: "Compare 2 to 5 MCP servers side by side on score, tier and each check, e.g. before choosing one to install.",
    inputSchema: { names: z.array(z.string().min(3).max(200)).min(2).max(5).describe("Registry names"), lang },
    annotations: ro,
  }, async ({ names, lang: l }) => guard(l, async () => {
    const servers = await Promise.all(names.map((n) => c.report(n).then(
      (r) => ({ name: r.name, title: r.title, score: r.score, tier: r.tier ?? null, passed: r.passed, total: r.total, checks: r.status ?? {}, page: c.page(r.name) }),
      (e) => { if (e instanceof NotFound) return { name: n, error: "not found" }; throw e; })));
    return json({ servers, legend: Object.fromEntries(Object.entries(LABELS).map(([k, v]) => [k, v[l === "zh" ? 1 : 0]])), disclaimer: DISCLAIMER[l] });
  }));

  server.registerTool("check_agent", {
    title: "Check an AI agent before acting",
    description: "Before you connect to, share data with, or pay another AI agent, look up its public Synthfide profile: whether its card is linked to its domain, whether its A2A Agent Card signature verifies, what the daily checks found changed (payout addresses, keys, endpoints) and whether the payee you were given is one its domain declares. For a payment, give the payee address and its CAIP-2 network. Returns status no_known_issue, review, mismatch or unknown, with reasons. On anything but no_known_issue, ask the user before going on.",
    inputSchema: {
      agent: z.string().trim().min(3).max(500).describe("Agent Card URL or domain, e.g. https://example.com/.well-known/agent-card.json or example.com"),
      action: z.enum(["connect", "share_data", "pay"]).default("connect").describe("What you are about to do"),
      expected_payee: z.string().trim().min(3).max(128).optional().describe("The payout address you were asked to pay"),
      network: z.string().trim().min(2).max(64).optional().describe("CAIP-2 network of that address, e.g. eip155:8453 (needed to compare a payee)"),
      lang,
    },
    annotations: ro,
  }, async ({ agent, action, expected_payee, network, lang: l }) => {
    const id = lookupId(agent);
    if (!id) return say(l === "zh" ? "请提供域名，或不带查询参数的 https 卡片地址（端口 443）。" : "Give a domain, or an https Agent Card URL on port 443 without a query.", true);
    if (expected_payee && network && !payeeKey(network, expected_payee))
      return say(l === "zh" ? "收款地址或网络格式无效：网络用 CAIP-2（如 eip155:8453），EVM 地址为 0x 加 40 位十六进制。" : "Invalid payee or network: use a CAIP-2 network (e.g. eip155:8453); EVM addresses are 0x and 40 hex digits.", true);
    let p;
    try { p = await c.agent(id); } catch (e) {
      return say((l === "zh" ? "暂时无法读取智能体档案：" : "Could not read the agent profile right now: ") + (e as Error).message, true);
    }
    if (p && !sameCard(agent, p.url)) p = null; // a profile for another card URL with the same id is never used
    const r = assess(p, { action, expected_payee, network });
    const i = l === "zh" ? 1 : 0;
    const why = r.reasons.map((k) => REASON_TEXT[k]?.[i] ?? k);
    const head = `status: ${r.status}`, who = (l === "zh" ? "智能体：" : "Agent: ") + (safeName(p?.name) || id);
    const page = p?.page ?? (l === "zh" ? "验证你的智能体：https://synthfide.com/agents/verify/" : "Verify an agent: https://synthfide.com/agents/verify/");
    const data = {
      status: r.status, reasons: r.reasons, facts: r.facts, agent: p ? {
        id: p.id, name: p.name ?? null, card: p.url, provider: p.provider ?? null, checked_at: p.checked_at ?? null,
        transparency_score: p.transparency?.score ?? null, identity: p.identity ?? null, continuity: p.continuity ?? null,
        reliability: p.reliability ?? null, reputation: p.reputation ?? null, domain_payees: p.payees ?? null,
      } : null, profile: p?.page ?? null, looked_up: id, disclaimer: AGENT_DISCLAIMER[l],
    };
    return reply([{ type: "text", text: [head, who, ...why.map((w) => "- " + w), page, AGENT_DISCLAIMER[l]].join("\n") }], data);
  });
}

const AGENT_DISCLAIMER: Record<Lang, string> = {
  en: "Public, verifiable facts only. A payee match means the agent's domain declares that address; it does not prove who controls the account. Not a security audit or a guarantee; the decision stays with the user.",
  zh: "只包含可公开核验的事实。收款地址匹配表示该智能体的域名声明了这个地址，不证明账户由谁控制。不是安全审计或保证；最终由用户决定。",
};
