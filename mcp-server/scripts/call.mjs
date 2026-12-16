// 用官方 MCP 客户端（stdio）依次调用工具：node scripts/call.mjs tool '{"arg":1}' tool2 '{}' ...
// Calls tools in order through a real stdio MCP client. The server reads its key from the environment.
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const transport = new StdioClientTransport({
  command: process.execPath,
  args: [new URL("../dist/index.js", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")],
  env: { ...process.env },
  stderr: "inherit",
});
const client = new Client({ name: "call", version: "0" });
await client.connect(transport);
const argv = process.argv.slice(2);
// 打印参数前把任何像私钥的 32 字节十六进制串抹掉（以防有人误把私钥当参数传进来）。
const scrub = (t) => t.replace(/(0x)?[0-9a-fA-F]{64}/g, (m) => (/^0x/.test(m) ? "0x" : "") + "[64-hex hidden]");
let failed = false;
for (let i = 0; i < argv.length; i += 2) {
  const name = argv[i];
  const args = JSON.parse(argv[i + 1] || "{}");
  const r = await client.callTool({ name, arguments: args });
  failed ||= !!r.isError;
  console.log(`\n== ${name} ${scrub(JSON.stringify(args))}${r.isError ? " (ERROR)" : ""}\n${r.content[0].text}`);
}
await client.close();
process.exit(failed ? 1 : 0);
