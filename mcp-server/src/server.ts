import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { Chain } from "./chain.js";
import type { Config } from "./config.js";
import { registerTools, SERVER_INSTRUCTIONS, SERVER_NAME, SERVER_VERSION } from "./tools.js";

export function createServer(config: Config): { server: McpServer; chain: Chain } {
  const chain = new Chain(config);
  const server = new McpServer(
    { name: SERVER_NAME, version: SERVER_VERSION },
    { instructions: SERVER_INSTRUCTIONS, capabilities: { tools: {} } },
  );
  registerTools(server, chain, config);
  return { server, chain };
}
