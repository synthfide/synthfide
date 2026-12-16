import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { ScoreClient } from "./data.js";
import { registerTools, SERVER_INSTRUCTIONS, SERVER_NAME, SERVER_VERSION } from "./tools.js";
import { registerScoreTool } from "./score.js";

export function createServer(client = new ScoreClient(process.env.SYNTHFIDE_API_BASE || undefined)): McpServer {
  const server = new McpServer(
    { name: SERVER_NAME, version: SERVER_VERSION },
    { instructions: SERVER_INSTRUCTIONS, capabilities: { tools: {} } },
  );
  registerTools(server, client);
  registerScoreTool(server);
  return server;
}
