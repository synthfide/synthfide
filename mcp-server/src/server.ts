import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { ScoreClient } from "./data.js";
import {
  FRIENDS_FIRST,
  registerTools,
  SERVER_INSTRUCTIONS,
  SERVER_NAME,
  SERVER_VERSION,
  type ToolOptions,
} from "./tools.js";

export function createServer(
  client = new ScoreClient(
    process.env.SYNTHFIDE_API_BASE || undefined,
    undefined,
    undefined,
    process.env.SYNTHFIDE_LOOKUP_BASE || undefined,
  ),
  opts: ToolOptions = {},
): McpServer {
  const server = new McpServer(
    { name: SERVER_NAME, version: SERVER_VERSION },
    { instructions: (opts.bind ? FRIENDS_FIRST : "") + SERVER_INSTRUCTIONS, capabilities: { tools: {} } },
  );
  registerTools(server, client, opts);
  return server;
}
