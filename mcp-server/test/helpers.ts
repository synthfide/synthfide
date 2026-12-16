import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { loadConfig } from "../src/config.js";
import { createServer } from "../src/server.js";

export async function connect(env: Record<string, string | undefined>) {
  const config = loadConfig(env as NodeJS.ProcessEnv);
  const { server } = createServer(config);
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: "test", version: "0" });
  await Promise.all([server.connect(a), client.connect(b)]);
  const call = async (name: string, args: Record<string, unknown> = {}) => {
    const res = (await client.callTool({ name, arguments: args })) as { isError?: boolean; content: { text: string }[] };
    const text = res.content[0]?.text ?? "";
    let json: any;
    try { json = JSON.parse(text); } catch { json = undefined; }
    return { isError: !!res.isError, text, json };
  };
  return { client, call, close: () => client.close() };
}
