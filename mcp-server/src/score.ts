// MCP Transparency Score lookup: returns the score card image (so the person sees it in the chat), a short
// text summary and links. Public data only, no wallet, no chain.
// MCP 透明度分查询：返回分数卡片图片（用户在对话里直接看到）、简短文字和链接。只读公开数据。
import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";

export const SCORE_SITE = process.env.SYNTHFIDE_SCORE_SITE ?? "https://synthfide.com";
const NAME = /^[A-Za-z0-9.-]+\/[A-Za-z0-9._\/-]+$/;

type Tip = { gain: number; en: string; zh: string };
type Result = {
  name: string; title?: string; score: number | null; passed: number; total: number; pending?: number;
  tips?: Tip[]; card?: { en: string; zh: string }; early_claim?: boolean; claim?: boolean; checked_at?: string;
};

async function getJson<T>(url: string, f: typeof fetch): Promise<T | null> {
  const r = await f(url, { headers: { accept: "application/json" }, signal: AbortSignal.timeout(15000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`);
  return (await r.json()) as T;
}

/** Find a server by exact Registry name, or by a search word over the public index. */
async function find(query: string, f: typeof fetch): Promise<{ result?: Result; matches?: string[] }> {
  const q = query.trim();
  if (NAME.test(q) && !q.includes("..")) {
    const r = await getJson<Result>(`${SCORE_SITE}/mcp/api/${q}.json`, f);
    if (r) return { result: r };
  }
  const idx = await getJson<{ servers: [string, string, number | null][] }>(`${SCORE_SITE}/mcp/api/index.json`, f);
  const low = q.toLowerCase();
  const hits = (idx?.servers ?? []).filter(([n, t]) => n.toLowerCase().includes(low) || (t ?? "").toLowerCase().includes(low)).map(([n]) => n);
  if (hits.length === 1) {
    const r = await getJson<Result>(`${SCORE_SITE}/mcp/api/${hits[0]}.json`, f);
    if (r) return { result: r };
  }
  return { matches: hits.slice(0, 10) };
}

export function summary(r: Result, zh: boolean): string {
  const page = `${SCORE_SITE}/mcp/s/${r.name}/`;
  const gain = r.score == null ? 0 : Math.max(0, Math.min(100 - r.score, (r.tips ?? []).reduce((a, t) => a + (t.gain || 0), 0)));
  const lines: string[] = [];
  if (zh) {
    lines.push(r.score == null ? `${r.name}：分数待定（完成 80% 的检查后公布）。` : `${r.name}：MCP 透明度分 ${r.score}/100，通过 ${r.passed}/${r.total} 项检查。`);
    if (r.score === 100) lines.push("所有适用检查均已核实。");
    else if (gain) lines.push(`还有 ${gain} 分提升空间：` + (r.tips ?? []).slice(0, 3).map((t) => `${t.zh}（+${t.gain}）`).join("；"));
    if (r.pending) lines.push(`另有 ${r.pending} 分待检查。`);
    if (r.early_claim) lines.push("已获得早期认领标识。");
    lines.push(`完整页面：${page}`);
    if (r.card) lines.push(`分数卡片：${r.card.zh}`);
    lines.push("该分数衡量可公开核验的项目信息，不是安全审计。");
  } else {
    lines.push(r.score == null ? `${r.name}: score pending (published once 80% of the checks are complete).` : `${r.name}: MCP Transparency Score ${r.score}/100, ${r.passed} of ${r.total} checks passed.`);
    if (r.score === 100) lines.push("Every applicable check is verified.");
    else if (gain) lines.push(`${gain} points available: ` + (r.tips ?? []).slice(0, 3).map((t) => `${t.en} (+${t.gain})`).join("; "));
    if (r.pending) lines.push(`${r.pending} more points are still being checked.`);
    if (r.early_claim) lines.push("Early Claim label: yes.");
    lines.push(`Full page: ${page}`);
    if (r.card) lines.push(`Score card: ${r.card.en}`);
    lines.push("The score measures public, verifiable project information. It is not a security audit.");
  }
  return lines.join("\n");
}

export function registerScoreTool(server: McpServer, f: typeof fetch = fetch): void {
  server.registerTool(
    "get_mcp_transparency_score",
    {
      title: "MCP Transparency Score card",
      description:
        "Show the Synthfide MCP Transparency Score of an MCP server as a score card image, with a short summary and what to improve. " +
        "Use it when someone asks for the score of their MCP server or one they plan to install. `server` is the official MCP Registry name " +
        "(for example io.github.github/github-mcp-server) or a search word. Free, public data, no sign-up. Show the image to the person.",
      inputSchema: {
        server: z.string().min(2).max(200).describe("Official MCP Registry name, e.g. io.github.you/your-server, or a search word"),
        lang: z.enum(["en", "zh"]).optional().describe("Card language: en (default) or zh"),
      },
      annotations: { readOnlyHint: true, openWorldHint: true },
    },
    (async ({ server: q, lang }: { server: string; lang?: "en" | "zh" }) => {
      const zh = lang === "zh";
      try {
        const { result, matches } = await find(q, f);
        if (!result) {
          const text = matches && matches.length
            ? (zh ? `找到多个可能的服务器，请指定一个：\n${matches.join("\n")}` : `Several servers match. Pick one:\n${matches.join("\n")}`)
            : (zh ? `没有找到 "${q}"。请使用官方 MCP Registry 中的完整名称，或在 ${SCORE_SITE}/mcp/ 搜索。` : `No server found for "${q}". Use its full official MCP Registry name, or search at ${SCORE_SITE}/mcp/.`);
          return { content: [{ type: "text" as const, text }] };
        }
        const content: ({ type: "image"; data: string; mimeType: string } | { type: "text"; text: string })[] = [];
        const url = result.card?.[zh ? "zh" : "en"];
        if (url) {
          try {
            const r = await f(url, { signal: AbortSignal.timeout(15000) });
            if (r.ok && (r.headers.get("content-type") ?? "").startsWith("image/")) {
              const buf = Buffer.from(await r.arrayBuffer());
              if (buf.length <= 2_000_000) content.push({ type: "image", data: buf.toString("base64"), mimeType: "image/jpeg" });
            }
          } catch { /* the text below still carries the score and the card link */ }
        }
        const shown = content.length > 0;
        const hint = shown ? "" : url ? (zh ? `\n（如果上面没有显示图片，请展示 ![分数卡片](${url})）` : `\n(If no image is shown above, show ![Score card](${url}))`) : "";
        content.push({ type: "text", text: summary(result, zh) + hint });
        return { content };
      } catch (e) {
        return { isError: true, content: [{ type: "text" as const, text: (zh ? "暂时无法读取透明度分：" : "Could not read the Transparency Score right now: ") + (e as Error).message }] };
      }
    }) as never,
  );
}
