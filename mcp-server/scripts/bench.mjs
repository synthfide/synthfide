// Benchmark with a simulated network (latency per request) and a large index. No real network.
// 用模拟网络（每个请求固定延迟）和大索引做基准，不联网。
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { createServer } from "../dist/server.js";
import { ScoreClient } from "../dist/data.js";

const LAT = Number(process.env.LAT ?? 150),
  N = Number(process.env.N ?? 50000),
  BASE = "https://synthfide.com/mcp";
const servers = Array.from({ length: N }, (_, i) => [
  `io.github.owner${i}/server-${i}`,
  `Server ${i} ${i % 7 ? "tools" : "weather"}`,
  i % 10 ? 50 + (i % 50) : null,
  8,
  12,
]);
const report = (name) => ({
  name,
  title: "T",
  score: 88,
  tier: "silver",
  passed: 9,
  total: 11,
  status: { namespace: "pass", security: "miss" },
  evidence: {},
  tips: [{ id: "security", gain: 5, en: "Add SECURITY.md", zh: "添加 SECURITY.md" }],
  card: { en: `${BASE}/card/${name}.jpg?v=1`, zh: `${BASE}/card/${name}.zh.jpg?v=1` },
});
const indexBody = JSON.stringify({ fields: ["name", "title", "score", "passed", "total"], servers });
let requests = 0;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
globalThis.fetch = async (url) => {
  requests++;
  await sleep(LAT);
  const u = String(url);
  if (u.endsWith("/api/index.json"))
    return new Response(indexBody, { headers: { "content-type": "application/json" } });
  const m = u.match(/\/api\/(.+)\.json$/);
  if (m)
    return new Response(JSON.stringify(report(decodeURIComponent(m[1]))), {
      headers: { "content-type": "application/json" },
    });
  if (u.includes("/card/")) return new Response(new Uint8Array(40000), { headers: { "content-type": "image/jpeg" } });
  return new Response("", { status: 404 });
};
const server = createServer(new ScoreClient(BASE));
const [a, b] = InMemoryTransport.createLinkedPair();
const c = new Client({ name: "bench", version: "0" });
await Promise.all([server.connect(a), c.connect(b)]);
const tools = (await c.listTools()).tools.map((t) => t.name);
const card = tools.includes("get_mcp_transparency_score") ? "get_mcp_transparency_score" : null;
async function time(label, n, fn) {
  const r0 = requests,
    t0 = performance.now();
  for (let i = 0; i < n; i++) await fn(i);
  const ms = (performance.now() - t0) / n;
  console.log(
    `${label.padEnd(34)} ${ms.toFixed(2).padStart(9)} ms/call  ${((requests - r0) / n).toFixed(2)} requests/call`,
  );
  return ms;
}
console.log(`latency ${LAT} ms, index ${N} servers (${(indexBody.length / 1e6).toFixed(1)} MB)`);
await time("search_servers (first call)", 1, () =>
  c.callTool({ name: "search_servers", arguments: { query: "weather" } }),
);
await time("search_servers common word (20x)", 20, () =>
  c.callTool({ name: "search_servers", arguments: { query: "weather" } }),
);
await time("search_servers rare word (20x)", 20, (i) =>
  c.callTool({ name: "search_servers", arguments: { query: `server-${i}1` } }),
);
if (card) {
  await time("score card, exact name (20 servers)", 20, (i) =>
    c.callTool({ name: card, arguments: { server: `io.github.owner${i}/server-${i}` } }),
  );
  await time("score card, same server again (20x)", 20, () =>
    c.callTool({ name: card, arguments: { server: "io.github.owner1/server-1" } }),
  );
  await time("score card, search word (20x)", 20, (i) =>
    c.callTool({ name: card, arguments: { server: `server-4999${i % 10}` } }),
  );
}
await time("compare 3 servers (repeat, 10x)", 10, () =>
  c.callTool({
    name: "compare_servers",
    arguments: { names: ["io.github.owner1/server-1", "io.github.owner2/server-2", "io.github.owner3/server-3"] },
  }),
);
process.exit(0);
