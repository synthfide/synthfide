// 速度基准：经真实 stdio MCP 客户端调用只读工具，统计耗时和发往节点的 HTTP 请求数。
// 中间放一个计数代理转发到 Base Sepolia，所以测到的是真实网络延迟。
// Benchmark: calls read-only tools through a real stdio MCP client; a counting proxy in front of
// the Base Sepolia RPC records how many HTTP requests each call makes.
// Usage: node scripts/bench.mjs [rounds=5]
import { createServer } from "node:http";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const UPSTREAM = process.env.FORK_RPC_URL || process.env.SYNTHFIDE_RPC_URL || "https://sepolia.base.org";
const ROUNDS = Number(process.argv[2] || 5);
let requests = 0;

const proxy = createServer(async (req, res) => {
  let body = "";
  for await (const c of req) body += c;
  requests++;
  const r = await fetch(UPSTREAM, { method: "POST", headers: { "content-type": "application/json" }, body });
  res.setHeader("content-type", "application/json");
  res.end(await r.text());
});
await new Promise((r) => proxy.listen(0, "127.0.0.1", r));
const rpc = `http://127.0.0.1:${proxy.address().port}`;

const transport = new StdioClientTransport({
  command: process.execPath,
  args: [new URL("../dist/index.js", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")],
  env: { ...process.env, SYNTHFIDE_RPC_URL: rpc, SYNTHFIDE_PRIVATE_KEY: "" },
});
const client = new Client({ name: "bench", version: "0" });
await client.connect(transport);

const AGENT = process.env.BENCH_AGENT || "0x0000000000000000000000000000000000000001";
const cases = [
  ["network_info", {}],
  ["get_agent", { agent: AGENT }],
  ["get_receipt", { receiptId: 0 }],
  ["get_dispute", { disputeId: 0 }],
  ["get_dispute_votes", { disputeId: 0 }],
  ["get_balances", { address: AGENT }],
  ["list_receipts", { scan: 100 }],
  ["recommend_agents", { limit: 10 }],
  ["billing_summary", { agent: AGENT }],
];

await client.callTool({ name: "network_info", arguments: {} }); // 预热：网络核对、参数缓存
const rows = [];
for (const [name, args] of cases) {
  let ms = 0;
  const r0 = requests;
  for (let i = 0; i < ROUNDS; i++) {
    const t = performance.now();
    const res = await client.callTool({ name, arguments: args });
    ms += performance.now() - t;
    if (res.isError) throw new Error(`${name}: ${res.content[0].text}`);
  }
  rows.push({ tool: name, avgMs: Math.round(ms / ROUNDS), httpRequestsPerCall: (requests - r0) / ROUNDS });
}
await client.close();
proxy.close();
console.table(rows);
console.log(JSON.stringify(rows));
