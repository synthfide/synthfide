#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer } from "./server.js";
import { FEEDBACK_URL, remoteSink } from "./feedback.js";
import type { ClaimApi } from "./tools.js";

/** claim_server in the npm package: the same live checks, answered by the remote endpoint. */
const CLAIM_URL = (process.env.SYNTHFIDE_CLAIM_URL || "https://mcp.synthfide.com").replace(/\/+$/, "");
const claimJson = async (r: Response) => { const b = await r.json() as any; if (!r.ok) throw new Error(b?.error || `HTTP ${r.status}`); return b; };
const remoteClaim: ClaimApi = {
  start: async (name) => claimJson(await fetch(`${CLAIM_URL}/claim/start?name=${encodeURIComponent(name)}`)),
  verify: async (name, method, gist) => claimJson(await fetch(`${CLAIM_URL}/claim/verify`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ name, method, gist, source: "mcp" }) })),
};

// stdout carries the MCP protocol; logs go to stderr only.
// --read-only (or SYNTHFIDE_READ_ONLY=1) leaves out submit_feedback and claim_server, the tools that send anything.
const readOnly = process.argv.includes("--read-only") || /^(1|true|yes)$/i.test(process.env.SYNTHFIDE_READ_ONLY ?? "");
try {
  await createServer(undefined, readOnly ? {} : { feedback: remoteSink(process.env.SYNTHFIDE_FEEDBACK_URL || FEEDBACK_URL), claim: remoteClaim }).connect(new StdioServerTransport());
  if (process.env.SYNTHFIDE_PRIVATE_KEY) {
    console.error("[synthfide-mcp] SYNTHFIDE_PRIVATE_KEY is no longer used from 0.5.0 on. Please remove it from your MCP client configuration.");
  }
  console.error(`[synthfide-mcp] ready (lookups are read-only${readOnly ? "; feedback tool off" : "; optional submit_feedback on"})`);
} catch (e) {
  console.error("[synthfide-mcp] fatal:", e instanceof Error ? e.message : String(e));
  process.exit(1);
}
