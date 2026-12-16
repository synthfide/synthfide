// 不联网：用一个假 RPC 模拟主网 / 其他链，确认服务器拒绝工作。
// Offline: a fake JSON-RPC endpoint pretends to be mainnet; the server must refuse.
import { createServer as createHttp, type Server } from "node:http";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { connect } from "./helpers.js";

function fakeRpc(chainIdHex: string): Promise<{ url: string; srv: Server }> {
  return new Promise((resolve) => {
    const srv = createHttp((req, res) => {
      let body = "";
      req.on("data", (c) => (body += c));
      req.on("end", () => {
        const msg = JSON.parse(body);
        const reply = (m: any) => ({ jsonrpc: "2.0", id: m.id, result: m.method === "eth_chainId" ? chainIdHex : "0x" });
        res.setHeader("content-type", "application/json");
        res.end(JSON.stringify(Array.isArray(msg) ? msg.map(reply) : reply(msg)));
      });
    });
    srv.listen(0, "127.0.0.1", () => {
      const port = (srv.address() as any).port;
      resolve({ url: `http://127.0.0.1:${port}`, srv });
    });
  });
}

describe("network guard", () => {
  let base: { url: string; srv: Server };
  let eth: { url: string; srv: Server };
  beforeAll(async () => {
    base = await fakeRpc("0x2105"); // 8453 Base mainnet
    eth = await fakeRpc("0x1");
  });
  afterAll(() => { base.srv.close(); eth.srv.close(); });

  it("refuses Base mainnet", async () => {
    const s = await connect({ SYNTHFIDE_RPC_URL: base.url, SYNTHFIDE_REGISTRY: "0x0000000000000000000000000000000000000002" });
    const r = await s.call("get_agent", { agent: "0x0000000000000000000000000000000000000001" });
    expect(r.isError).toBe(true);
    expect(r.text).toMatch(/Refusing to run on Base mainnet/);
    await s.close();
  });

  it("refuses Ethereum mainnet even with a key, and never prints the key", async () => {
    const key = "0x" + "cd".repeat(32);
    const s = await connect({ SYNTHFIDE_RPC_URL: eth.url, SYNTHFIDE_PRIVATE_KEY: key, SYNTHFIDE_REFERRAL_KEY: "0x" + "ef".repeat(32) });
    const r = await s.call("pay_agent", { agent: "0x0000000000000000000000000000000000000001", amount: "1" });
    expect(r.isError).toBe(true);
    expect(r.text).toMatch(/Ethereum mainnet/);
    expect(r.text.toLowerCase()).not.toContain("cdcdcdcd");
    expect(r.text.toLowerCase()).not.toContain("efefefef");
    await s.close();
  });
});

describe("tool surface", () => {
  it("lists read and write tools with schemas", async () => {
    const s = await connect({});
    const { tools } = await s.client.listTools();
    const names = tools.map((t) => t.name).sort();
    expect(names).toEqual([
      "billing_summary", "commit_vote", "confirm_refund", "get_agent", "get_balances", "get_dispute", "get_dispute_votes", "get_mcp_transparency_score", "get_receipt",
      "get_test_tokens", "list_receipts", "mark_breach", "match_seller", "network_info", "open_dispute", "pay_agent", "recommend_agents", "record_seller_receipt",
      "refund_buyer", "register_agent", "resolve_dispute", "reveal_vote", "review_receipt", "set_refund_pledge", "sign_seller_receipt", "update_agent",
    ]);
    const ro = tools.filter((t) => t.annotations?.readOnlyHint).map((t) => t.name).sort();
    expect(ro).toEqual([
      "billing_summary", "get_agent", "get_balances", "get_dispute", "get_dispute_votes", "get_mcp_transparency_score", "get_receipt", "list_receipts", "match_seller", "network_info",
      "recommend_agents",
    ]);
    await s.close();
  });

  it("rejects bad arguments before touching the chain", async () => {
    const s = await connect({ SYNTHFIDE_RPC_URL: "http://127.0.0.1:9" });
    const r = await s.call("pay_agent", { agent: "not-an-address", amount: "1" });
    expect(r.isError).toBe(true);
    const r2 = await s.call("review_receipt", { receiptId: 0, score: 9 });
    expect(r2.isError).toBe(true);
    await s.close();
  });
});
