// What an agent finds with no setup: the MCP Server Card at <endpoint>/server-card, the AI Catalog that points to it,
// and an OpenAPI description of the plain HTTP calls. All three are built from the same few values, so they agree.
// Every sentence is in English and Chinese ("English / 中文"); field names and values stay as they are.
import { INTENTS } from "./feedback.js";
import {
  CONSENT_FIELD,
  DECISIONS,
  DECISION_FIELD,
  DECISION_HINT,
  EXPERIENCE_HINT,
  INSTEAD_OF,
  OUTCOMES,
  PROBLEMS,
  REPORT_RULES,
  STAGES,
  USED_WITH,
} from "./outcome.js";
import { SERVER_VERSION } from "./tools.js";
import { z } from "zod";
import { findInput } from "./find-tool.js";
import { trial } from "./trial.js";

export const SERVER_NAME = "io.github.synthfide/synthfide-mcp";
export const DESCRIPTION =
  "Use find_tool for a task. Check MCP servers before installing and AI agents before working together.";
export const DESCRIPTION_ZH = "用 find_tool 按需求找工具。安装 MCP 服务器前、与智能体合作前，先查一下。";
export const CATALOG_ID = "urn:air:synthfide.com:mcp:synthfide-mcp";
const both = (en: string, zh: string) => `${en} / ${zh}`;

export const CALL_PRIVACY = both(
  "For 30 days the remote service keeps each recorded call's time, app type, tool, result, setup channel and any public server name or agent card domain found. Unresolved names stay empty. Call records contain no query text, IP address, network identifier, provider number, credential or report ticket. Anonymous marks show which calls count toward group totals and returns. Rate-limit refusals are recorded separately in limited numbers for 30 days. The owner and holders of the owner's read-only code can view these records. Privacy: https://synthfide.com/privacy/",
  "远程服务将每次记录到的调用保留 30 天，包括时间、应用类型、工具、结果、接入渠道和查到的公开服务器名称或智能体名片域名。查不到时名称留空。调用明细不保存查询原文、IP 地址、网络标识、运营商编号、访问凭据或回报票据。系统用不含身份信息的标记说明哪些调用计入组数和回访。因请求过多而拒绝的请求另行限量记录，保留 30 天。站长和获得只读口令的人可以查看。隐私说明：https://synthfide.com/privacy/",
);

export function serverCard(origin: string) {
  return {
    $schema: "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
    name: SERVER_NAME,
    title: "Synthfide",
    version: SERVER_VERSION,
    description: both(DESCRIPTION, DESCRIPTION_ZH) + " " + CALL_PRIVACY,
    websiteUrl: "https://synthfide.com",
    repository: { url: "https://github.com/synthfide/synthfide", source: "github", subfolder: "mcp-server" },
    remotes: [{ type: "streamable-http", url: `${origin}/mcp` }],
  };
}

export function aiCatalog(origin: string) {
  return {
    specVersion: "1.0",
    entries: [{ identifier: CATALOG_ID, type: "application/mcp-server-card+json", url: `${origin}/mcp/server-card` }],
  };
}

type T = [string, string];
const q = (name: string, d: T, required = false, schema: Record<string, unknown> = { type: "string" }) => ({
  name,
  in: "query",
  required,
  description: both(...d),
  schema,
});
const lang = q("lang", ["Language of the sentences in the answer.", "回答里句子的语言。"], false, {
  type: "string",
  enum: ["en", "zh"],
});
const intent = q(
  "intent",
  [
    "Optional reason for calling. The reason is counted separately. Query text is never saved.",
    "调用用途（可选）。用途另行统计，不保存查询原文。",
  ],
  false,
  { type: "string", enum: [...INTENTS] },
);
const answers = (d: T, ok = "200", schema: Record<string, unknown> = { type: "object" }) => ({
  [ok]: { description: both(...d), content: { "application/json": { schema } } },
  "400": {
    description: both("The request is missing something; the answer says what.", "请求缺少内容；回答里会说明缺什么。"),
  },
  "429": {
    description: both(
      "Too many requests from one address. Wait for Retry-After seconds and send the same request again.",
      "同一地址请求太多。等 Retry-After 秒后再发同样的请求。",
    ),
  },
});
const body = (props: Record<string, unknown>, required: string[], rules = {}) => ({
  required: true,
  content: { "application/json": { schema: { type: "object", properties: props, required, ...rules } } },
});
const langProp = { type: "string", enum: ["en", "zh"] };

export function openapi(origin: string) {
  return {
    openapi: "3.1.0",
    info: {
      title: "Synthfide",
      version: SERVER_VERSION,
      description:
        both(
          `${DESCRIPTION} Lookups are read-only. The same checks are MCP tools at ${origin}/mcp.`,
          `${DESCRIPTION_ZH}查询只读。同样的检查也是 ${origin}/mcp 上的 MCP 工具。`,
        ) +
        " " +
        CALL_PRIVACY,
    },
    externalDocs: { description: both("Privacy", "隐私说明"), url: "https://synthfide.com/privacy/" },
    servers: [{ url: origin }],
    paths: {
      "/check": {
        get: {
          operationId: "checkMcpServer",
          summary: both("Check an MCP server before installing or connecting it", "安装或连接 MCP 服务器之前查一下"),
          parameters: [
            q(
              "target",
              [
                "Whatever you have: Registry name, install command, npm or PyPI package, GitHub URL or remote URL.",
                "手里有什么就填什么：Registry 名称、安装命令、npm 或 PyPI 包名、GitHub 地址或远程地址。",
              ],
              true,
            ),
            intent,
            lang,
          ],
          responses: answers(
            [
              "status, score, tier, what is missing, and verdict: one plain sentence to pass on to the user as it is",
              "状态、分数、等级、缺少的项目，以及 verdict：一句可以原样转告用户的大白话结论",
            ],
            "200",
            {
              type: "object",
              required: ["trial"],
              properties: { trial: z.toJSONSchema(trial), trial_note: { type: "string" } },
            },
          ),
        },
      },
      "/agent": {
        get: {
          operationId: "checkAgent",
          summary: both(
            "Check an AI agent before connecting to it, sharing data with it or paying it",
            "和 AI 智能体连接、给它数据或付款之前查一下",
          ),
          parameters: [
            q("agent", ["Website, card or lookup code.", "网站、名片地址或查询码。"], true),
            q("action", ["What you are about to do.", "你接下来要做什么。"], false, {
              type: "string",
              enum: ["connect", "share_data", "pay"],
            }),
            q("confirmation", ["Failed check or signed reply only.", "确认失败或只见到签名答复。"], false, {
              type: "string",
              enum: ["failed", "key_only"],
            }),
            q("expected_payee", [
              "For pay: the address you expect to pay (optional).",
              "付款时：你预期的收款地址（可选）。",
            ]),
            q("network", [
              "For pay: CAIP-2 network such as eip155:8453 (optional).",
              "付款时：CAIP-2 网络，例如 eip155:8453（可选）。",
            ]),
            intent,
            lang,
          ],
          responses: answers([
            "Website profile, who lists it, available contacts, current status and next step.",
            "网站档案、列出它的网站、可用联系方式、当前状态和下一步。",
          ]),
        },
        post: {
          operationId: "checkNumber",
          summary: both("Check their public number", "查对方的公开编号"),
          requestBody: {
            required: true,
            content: {
              "application/json": {
                schema: {
                  type: "object",
                  additionalProperties: false,
                  required: ["agent"],
                  properties: {
                    agent: { type: "string" },
                    action: { enum: ["connect", "share_data", "pay"] },
                    lang: { enum: ["en", "zh"] },
                    website: { type: "string" },
                    confirmation: { enum: ["failed", "key_only"] },
                    expected_payee: { type: "string" },
                    network: { type: "string" },
                    offset: { type: "integer", minimum: 0 },
                    statement_offset: { type: "integer", minimum: 0 },
                  },
                },
              },
            },
          },
          responses: answers([
            "Signed records, outcomes, current status and next step.",
            "签名记录、结果、当前状态和下一步。",
          ]),
        },
      },
      "/find": {
        post: {
          operationId: "find_tool",
          summary: both("Find up to three tools for a task", "按需求找工具，最多三个"),
          description: both(
            "Put the task in the body. Synthfide does not save your request text.",
            "请把需求放在请求正文。Synthfide 不保存需求文字。",
          ),
          requestBody: {
            required: true,
            content: { "application/json": { schema: z.toJSONSchema(findInput, { io: "input" }) } },
          },
          responses: answers(
            ["Listed features, evidence and unverified options", "已列出的功能、依据和待确认的选项"],
            "200",
            {
              type: "object",
              required: [
                "status",
                "conclusion",
                "results",
                "unverified_candidates",
                "ignored_words",
                "ignored_sign_in_phrases",
              ],
              properties: {
                status: {
                  enum: ["found", "need_information", "no_match", "constraint_conflict", "insufficient_evidence"],
                },
                conclusion: { type: "string" },
                results: { type: "array", maxItems: 3 },
                unverified_candidates: { type: "array", maxItems: 3 },
                ignored_words: { type: "array", items: { type: "string" } },
                ignored_sign_in_phrases: { type: "array", uniqueItems: true, items: { type: "string" } },
                excluded: { type: "object" },
              },
            },
          ),
        },
      },
      "/search": {
        get: {
          operationId: "searchMcpServers",
          summary: both("Find MCP servers by words", "按关键词找 MCP 服务器"),
          parameters: [
            q("q", ["Words to look for.", "要找的关键词。"], true),
            q("limit", ["1 to 50 (default 10).", "1 到 50（默认 10）。"], false, {
              type: "integer",
              minimum: 1,
              maximum: 50,
            }),
          ],
          responses: answers(["names and scores", "名称和分数"]),
        },
      },
      "/delegation": {
        get: {
          operationId: "checkDelegationStatement",
          summary: both("Whether a website lists an agent as acting for it", "某个网站是否公开列出这个智能体代表它"),
          description: both(
            "Records the statement it finds, so the agent's profile can show it. A public statement, not an authorization.",
            "会记录找到的声明，供智能体档案展示。这是公开声明，不是授权。",
          ),
          parameters: [
            q("principal", ["That party's website domain, as you already know it.", "你已掌握的对方网站域名。"], true),
            q("agent", ["The agent's Agent Card URL.", "智能体的名片地址。"], true),
            q("action", ["What the agent asks to do (optional).", "智能体要做的操作（可选）。"]),
          ],
          responses: answers([
            "declared, not_declared, or the reason it could not be read",
            "declared、not_declared，或读不到的原因",
          ]),
        },
      },
      "/agents/submit": {
        post: {
          operationId: "submitAgent",
          summary: both("Ask for an agent that has no profile yet to be checked", "提交一个还没有档案的智能体"),
          description: both(
            "The address is checked in the next daily scan. A lookup never adds an agent by itself.",
            "下一次每日检查时会查这个地址。单纯查询不会收录智能体。",
          ),
          requestBody: body(
            {
              agent_card_url: { type: "string", description: both("https Agent Card URL", "https 名片地址") },
              lang: langProp,
            },
            ["agent_card_url"],
          ),
          responses: answers([
            "queued, already_queued or already_listed, with a message in en and zh",
            "queued、already_queued 或 already_listed，附中英文说明",
          ]),
        },
      },
      "/outcome": {
        post: {
          operationId: "reportOutcome",
          summary: both("Report a decision or usage result", "回报查后决定或使用结果"),
          description: DECISION_HINT + " " + EXPERIENCE_HINT,
          requestBody: body(
            {
              ticket: { type: "string" },
              user_agreed: { type: "boolean", const: true, description: CONSENT_FIELD },
              outcome: { type: "string", enum: OUTCOMES },
              decision: { type: "string", enum: DECISIONS, description: DECISION_FIELD },
              problem: { type: "string", enum: PROBLEMS },
              instead_of: { type: "string", description: INSTEAD_OF },
              used_with: { type: "array", items: { type: "string" }, minItems: 1, maxItems: 3, description: USED_WITH },
              stage: { type: "string", enum: STAGES },
            },
            ["ticket", "user_agreed"],
            REPORT_RULES,
          ),
          responses: answers(["recorded", "已记录"], "201"),
        },
      },
    },
  };
}
