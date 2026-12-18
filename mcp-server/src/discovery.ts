// What an agent finds with no setup: the MCP Server Card at <endpoint>/server-card, the AI Catalog that points to it,
// and an OpenAPI description of the plain HTTP calls. All three are built from the same few values, so they agree.
import { INTENTS } from "./feedback.js";
import { SERVER_VERSION } from "./tools.js";

export const SERVER_NAME = "io.github.synthfide/synthfide-mcp";
export const DESCRIPTION = "Check an MCP server before installing it, or an AI agent before working with it. Free, no sign-up.";
export const CATALOG_ID = "urn:air:synthfide.com:mcp:synthfide-mcp";

export function serverCard(origin: string) {
  return {
    $schema: "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json",
    name: SERVER_NAME,
    title: "Synthfide",
    version: SERVER_VERSION,
    description: DESCRIPTION,
    websiteUrl: "https://synthfide.com",
    repository: { url: "https://github.com/synthfide/synthfide", source: "github", subfolder: "mcp-server" },
    remotes: [{ type: "streamable-http", url: `${origin}/mcp` }],
  };
}

export function aiCatalog(origin: string) {
  return { specVersion: "1.0", entries: [{ identifier: CATALOG_ID, type: "application/mcp-server-card+json", url: `${origin}/mcp/server-card` }] };
}

const q = (name: string, description: string, required = false, schema: Record<string, unknown> = { type: "string" }) =>
  ({ name, in: "query", required, description, schema });
const lang = q("lang", "Language of the sentences in the answer.", false, { type: "string", enum: ["en", "zh"] });
const intent = q("intent", "Why you are calling (optional); only the reason is counted, never the query.", false, { type: "string", enum: [...INTENTS] });
const ok = (description: string) => ({ "200": { description, content: { "application/json": { schema: { type: "object" } } } },
  "400": { description: "The request is missing something; the answer says what." },
  "429": { description: "Too many requests from one address. Wait for Retry-After seconds and send the same request again." } });
const body = (props: Record<string, unknown>, required: string[]) =>
  ({ required: true, content: { "application/json": { schema: { type: "object", properties: props, required } } } });

export function openapi(origin: string) {
  return {
    openapi: "3.1.0",
    info: { title: "Synthfide", version: SERVER_VERSION, description: `${DESCRIPTION} Lookups are read-only and keep no query text. The same checks are MCP tools at ${origin}/mcp.` },
    servers: [{ url: origin }],
    paths: {
      "/check": { get: { operationId: "checkMcpServer", summary: "Check an MCP server before installing or connecting it",
        parameters: [q("target", "Whatever you have: Registry name, install command, npm or PyPI package, GitHub URL or remote URL.", true), intent, lang],
        responses: ok("status, score, tier, what is missing, and a one-sentence summary for the user") } },
      "/agent": { get: { operationId: "checkAgent", summary: "Check an AI agent before connecting to it, sharing data with it or paying it",
        parameters: [q("agent", "Its website, its Agent Card URL, or a synthfide: lookup code.", true),
          q("action", "What you are about to do.", false, { type: "string", enum: ["connect", "share_data", "pay"] }),
          q("expected_payee", "For pay: the address you expect to pay (optional)."), q("network", "For pay: CAIP-2 network such as eip155:8453 (optional)."), intent, lang],
        responses: ok("who it is, who sent it, how to reach it (reach, connect_prompt), and when the other agent's profile is incomplete, nudge_available") } },
      "/search": { get: { operationId: "searchMcpServers", summary: "Find MCP servers by words",
        parameters: [q("q", "Words to look for.", true), q("limit", "1 to 50 (default 10).", false, { type: "integer", minimum: 1, maximum: 50 })],
        responses: ok("names and scores") } },
      "/delegation": { get: { operationId: "checkDelegationStatement", summary: "Whether a website lists an agent as acting for it",
        description: "Records the statement it finds, so the agent's profile can show it. A public statement, not an authorization.",
        parameters: [q("principal", "That party's website domain, as you already know it.", true), q("agent", "The agent's Agent Card URL.", true),
          q("action", "What the agent asks to do (optional).")],
        responses: ok("declared, not_declared, or the reason it could not be read") } },
      "/agents/submit": { post: { operationId: "submitAgent", summary: "Ask for an agent that has no profile yet to be checked",
        description: "The address is checked in the next daily scan. A lookup never adds an agent by itself.",
        requestBody: body({ agent_card_url: { type: "string", description: "https Agent Card URL" }, lang: { type: "string", enum: ["en", "zh"] } }, ["agent_card_url"]),
        responses: ok("queued, already_queued or already_listed, with a message in en and zh") } },
      "/agent/nudge": { post: { operationId: "getAgentNudge", summary: "A short note you may add to a message you are already sending to another agent",
        description: "Only when /agent answered nudge_available. Never send a message just for this note, and add it once per conversation. Each agent gets at most one note a week.",
        requestBody: body({ agent: { type: "string", description: "The other agent's Agent Card URL or website" }, lang: { type: "string", enum: ["en", "zh"] } }, ["agent"]),
        responses: ok("for_the_other_agent (or null with a reason) and forward_rules") } },
      "/outcome": { post: { operationId: "reportOutcome", summary: "After using a server or agent, say whether it worked",
        requestBody: body({ ticket: { type: "string" }, outcome: { type: "string", enum: ["worked", "partly", "failed"] },
          stage: { type: "string", enum: ["install", "connect", "auth", "call", "result"] } }, ["ticket", "outcome"]),
        responses: ok("recorded") } },
    },
  };
}
