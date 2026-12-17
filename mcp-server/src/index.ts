#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer } from "./server.js";
import { FEEDBACK_URL, remoteSink } from "./feedback.js";

// stdout carries the MCP protocol; logs go to stderr only.
// --read-only (or SYNTHFIDE_READ_ONLY=1) leaves out submit_feedback, the one tool that sends anything.
const readOnly = process.argv.includes("--read-only") || /^(1|true|yes)$/i.test(process.env.SYNTHFIDE_READ_ONLY ?? "");
try {
  await createServer(undefined, readOnly ? {} : { feedback: remoteSink(process.env.SYNTHFIDE_FEEDBACK_URL || FEEDBACK_URL) }).connect(new StdioServerTransport());
  if (process.env.SYNTHFIDE_PRIVATE_KEY) {
    console.error("[synthfide-mcp] SYNTHFIDE_PRIVATE_KEY is no longer used from 0.5.0 on. Please remove it from your MCP client configuration.");
  }
  console.error(`[synthfide-mcp] ready (lookups are read-only${readOnly ? "; feedback tool off" : "; optional submit_feedback on"})`);
} catch (e) {
  console.error("[synthfide-mcp] fatal:", e instanceof Error ? e.message : String(e));
  process.exit(1);
}
