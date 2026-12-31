#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer } from "./server.js";
import { FEEDBACK_URL, remoteSink } from "./feedback.js";
import type { ClaimApi, ToolOptions } from "./tools.js";
import type { SubmitResult } from "./agent-queue.js";

/** claim_server in the npm package: the same live checks, answered by the remote endpoint. */
const CLAIM_URL = (process.env.SYNTHFIDE_CLAIM_URL || "https://mcp.synthfide.com").replace(/\/+$/, "");
const claimJson = async (r: Response) => {
  const b = (await r.json()) as any;
  if (!r.ok) throw new Error(b?.error || `HTTP ${r.status}`);
  return b;
};
const remoteClaim: ClaimApi = {
  start: async (name) => claimJson(await fetch(`${CLAIM_URL}/claim/start?name=${encodeURIComponent(name)}`)),
  verify: async (name, method, gist) =>
    claimJson(
      await fetch(`${CLAIM_URL}/claim/verify`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ name, method, gist, source: "mcp" }),
      }),
    ),
};

/** The tools that write go to the remote endpoint, which holds the records and the limits. */
const post = async (path: string, body: unknown) =>
  (
    await fetch(`${CLAIM_URL}${path}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    })
  ).json() as Promise<any>;
const remoteWrites: ToolOptions = {
  submit: async (url) => {
    const b = await post("/agents/submit", { agent_card_url: url });
    const message = b?.messages ?? {
      en: String(b?.message ?? b?.error ?? ""),
      zh: String(b?.message ?? b?.error ?? ""),
    };
    return (
      b?.error ? { error: b.error, message } : { status: b.status, agent_id: b.agent_id, message, profile: b.profile }
    ) as SubmitResult;
  },
  delegation: async (principal, agent, action) => {
    const q = new URLSearchParams({ principal, agent, ...(action ? { action } : {}) });
    const b = (await (await fetch(`${CLAIM_URL}/delegation?${q}`)).json()) as any;
    if (b?.error && !b?.status) throw new Error(b.error); // the tool turns the code into the caller's language
    return b;
  },
};

// stdout carries the MCP protocol; logs go to stderr only.
// --read-only (or SYNTHFIDE_READ_ONLY=1) leaves out every tool that sends or records anything: submit_feedback,
// claim_server, submit_agent and check_delegation_statement (which records the domain's statement).
const readOnly = process.argv.includes("--read-only") || /^(1|true|yes)$/i.test(process.env.SYNTHFIDE_READ_ONLY ?? "");
try {
  await createServer(
    undefined,
    readOnly
      ? {}
      : {
          feedback: remoteSink(process.env.SYNTHFIDE_FEEDBACK_URL || FEEDBACK_URL),
          claim: remoteClaim,
          ...remoteWrites,
        },
  ).connect(new StdioServerTransport());
  if (process.env.SYNTHFIDE_PRIVATE_KEY) {
    console.error(
      "[synthfide-mcp] SYNTHFIDE_PRIVATE_KEY is no longer used from 0.5.0 on. Please remove it from your MCP client configuration.",
    );
  }
  console.error(
    `[synthfide-mcp] ready (lookups are read-only${readOnly ? "; feedback tool off" : "; optional submit_feedback on"})`,
  );
} catch (e) {
  console.error("[synthfide-mcp] Could not start. / 启动失败。");
  process.exit(1);
}
