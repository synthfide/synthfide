import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { NotFoundError, ScoreClient, text, type ServerReport } from "./data.js";

export const SERVER_NAME = "synthfide-mcp";
export const SERVER_VERSION = "0.5.0";

export const SERVER_INSTRUCTIONS = `Synthfide MCP Transparency Score: a free, public score (0-100) with a tier (Diamond, Platinum, Gold, Silver, Bronze, Starter) for servers in the official MCP Registry, built from 12 checks of public, verifiable project information (identity and source, transparency, release and availability, maintenance). Stars, downloads and brand size do not count.
Use it before installing an MCP server: get_mcp_transparency_score to show a server's score card, search_servers to find candidates, compare_servers to compare them, get_transparency_score for one server's evidence, get_improvement_checklist when the user maintains the server.
The score measures public project information. It is not a security audit, endorsement or guarantee of reliability; say so when you present it, and let the user decide. score is null when evidence coverage is below 80%.
Server names are Registry names such as io.github.owner/server-name. All tools are read-only.`;

const LABELS: Record<string, [string, string]> = {
  namespace: ["Publisher namespace verified by the MCP Registry", "发布命名空间已通过 MCP Registry 验证"],
  source_link: ["Source or homepage link listed", "列出了源码或主页链接"],
  ownership: ["Source ownership cross-checked", "源码归属已交叉核对"],
  docs: ["Usage documentation found", "有使用文档"],
  license: ["License declared", "声明了许可证"],
  versions: ["Version history published", "公开了版本记录"],
  security: ["Security reporting channel", "有安全问题报告渠道"],
  distribution: ["Package found, or HTTPS endpoint declared", "找到了已发布的包，或声明了 HTTPS 端点"],
  version_match: ["Declared package version is published", "声明的包版本已发布"],
  setup: ["Install or connection steps documented", "写明了安装或连接步骤"],
  active: ["Listed as active, not archived", "处于活跃状态，未归档"],
  recent: ["Recent maintenance evidence", "近期有维护记录"],
};

const DISCLAIMER = "The score measures public, verifiable project information. It is not a security audit, endorsement or guarantee of reliability.";

const lang = z.enum(["en", "zh"]).default("en").describe("Language for labels and tips: en or zh (Simplified Chinese).");
const name = z.string().min(3).max(200).describe("Registry name, e.g. io.github.owner/server-name. Use search_servers if unsure.");

function ok(data: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(data, null, 2) }], structuredContent: data as Record<string, unknown> };
}
function fail(msg: string) {
  return { content: [{ type: "text" as const, text: msg }], isError: true };
}

function summarize(c: ScoreClient, r: ServerReport, l: "en" | "zh") {
  const checks = Object.entries(r.status ?? {}).map(([id, s]) => ({
    id,
    check: LABELS[id]?.[l === "zh" ? 1 : 0] ?? id,
    status: s,
    evidence: text(r.evidence?.[id], l) || undefined,
  }));
  return {
    name: r.name,
    title: r.title,
    kind: r.kind,
    version: r.version,
    score: r.score,
    tier: r.tier ?? null,
    percentile: r.percentile ?? null,
    weekly_change: r.weekly_change ?? null,
    coverage: r.coverage,
    passed: r.passed,
    total: r.total,
    checks,
    checked_at: r.checked_at,
    rules: r.rules,
    page: c.pageUrl(r.name),
    note: r.score === null ? "No score yet: evidence coverage is below 80%." : undefined,
    disclaimer: DISCLAIMER,
  };
}

async function guard<T>(fn: () => Promise<T>, who?: string) {
  try {
    return ok(await fn());
  } catch (e) {
    if (e instanceof NotFoundError) return fail(`No Synthfide transparency report found${who ? ` for "${who}"` : ""}. Check the exact Registry name with search_servers.`);
    return fail(`Could not reach Synthfide score data: ${e instanceof Error ? e.message : String(e)}`);
  }
}

export function registerTools(server: McpServer, c: ScoreClient): void {
  const ro = { readOnlyHint: true, openWorldHint: true };

  server.registerTool("search_servers", {
    title: "Search MCP servers",
    description: "Find MCP servers in the official MCP Registry by name or title words, with their Synthfide transparency score. Results are sorted by score.",
    inputSchema: { query: z.string().min(1).max(200).describe("Words to match in the server name or title, e.g. 'github' or 'postgres'."), limit: z.number().int().min(1).max(50).default(10) },
    annotations: ro,
  }, async ({ query, limit }) => guard(async () => {
    const hits = await c.search(query, limit);
    return { query, results: hits.map((h) => ({ ...h, page: c.pageUrl(h.name) })), disclaimer: DISCLAIMER };
  }));

  server.registerTool("get_transparency_score", {
    title: "Get an MCP server's transparency score",
    description: "One server's Synthfide MCP Transparency Score with every check, its status (pass, miss, na, unknown, partial:N) and the public evidence behind it.",
    inputSchema: { name, lang },
    annotations: ro,
  }, async ({ name, lang }) => guard(async () => summarize(c, await c.getReport(name), lang), name));

  server.registerTool("compare_servers", {
    title: "Compare MCP servers",
    description: "Compare 2 to 5 MCP servers side by side on their transparency score and checks, e.g. before choosing one to install.",
    inputSchema: { names: z.array(name).min(2).max(5), lang },
    annotations: ro,
  }, async ({ names, lang }) => guard(async () => {
    const rows = await Promise.all(names.map(async (n) => {
      try {
        const r = await c.getReport(n);
        const s = summarize(c, r, lang);
        return { name: s.name, title: s.title, score: s.score, tier: s.tier, coverage: s.coverage, passed: s.passed, total: s.total, checks: Object.fromEntries(s.checks.map((k) => [k.id, k.status])), page: s.page };
      } catch (e) {
        if (e instanceof NotFoundError) return { name: n, error: "No report found. Check the exact Registry name with search_servers." };
        throw e;
      }
    }));
    return { servers: rows, legend: Object.fromEntries(Object.entries(LABELS).map(([k, v]) => [k, v[lang === "zh" ? 1 : 0]])), disclaimer: DISCLAIMER };
  }));

  server.registerTool("get_improvement_checklist", {
    title: "Get the improvement checklist for an MCP server",
    description: "For maintainers: the checks a server has not passed yet, the points each one adds, and the README badge markdown. Only add facts the maintainer confirms.",
    inputSchema: { name, lang },
    annotations: ro,
  }, async ({ name, lang }) => guard(async () => {
    const r = await c.getReport(name);
    const tips = (r.tips ?? []).map((t) => ({ id: t.id, check: LABELS[t.id]?.[lang === "zh" ? 1 : 0] ?? t.id, gain: t.gain, how: lang === "zh" ? t.zh : t.en }));
    return {
      name: r.name,
      score: r.score,
      todo: tips,
      badge_markdown: c.badgeMarkdown(r.name),
      claim: r.claim ? "Claim verified through the listed source." : `To claim the page, add .github/synthfide.json with {"servers": ["${r.name}"]} to the repository listed in the official Registry entry (forks do not count; servers on their own domain can use https://<domain>/.well-known/synthfide.json). Claiming never changes the score, order or exposure.`,
      page: c.pageUrl(r.name),
      note: "Adding the badge or claiming the page does not change the score.",
    };
  }, name));
}
