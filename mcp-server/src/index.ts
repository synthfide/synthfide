#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer } from "./server.js";

// stdout carries the MCP protocol; logs go to stderr only.
try {
  await createServer().connect(new StdioServerTransport());
  if (process.env.SYNTHFIDE_PRIVATE_KEY) {
    console.error("[synthfide-mcp] SYNTHFIDE_PRIVATE_KEY is no longer used from 0.5.0 on. Please remove it from your MCP client configuration.");
  }
  console.error("[synthfide-mcp] ready (read-only MCP Transparency Score)");
} catch (e) {
  console.error("[synthfide-mcp] fatal:", e instanceof Error ? e.message : String(e));
  process.exit(1);
}
