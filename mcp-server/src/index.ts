#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { ConfigError, loadConfig, redact, type Config } from "./config.js";
import { createServer } from "./server.js";

// stdout 留给 MCP 协议，日志只写 stderr，且绝不含私钥。
// stdout carries the MCP protocol; logs go to stderr only and never contain the key.
let config: Config;
try {
  config = loadConfig();
} catch (e) {
  console.error(`[synthfide-mcp] ${e instanceof ConfigError ? e.message : "invalid configuration"}`);
  process.exit(1);
}

try {
  const { server, chain } = createServer(config);
  await server.connect(new StdioServerTransport());
  console.error(
    `[synthfide-mcp] ready, Base Sepolia only; ${chain.account ? `wallet ${chain.account.address} (write tools enabled)` : "read-only (no SYNTHFIDE_PRIVATE_KEY)"}`,
  );
} catch (e) {
  console.error("[synthfide-mcp] fatal:", redact(e instanceof Error ? e.message : String(e), config.privateKey, config.referralKey));
  process.exit(1);
}
