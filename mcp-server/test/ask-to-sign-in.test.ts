import { expect, it } from "vitest";
import { handle } from "../src/worker.js";

it("tells an app that only asks with a GET to sign in at the address for binding, and nowhere else", async () => {
  // Codex decides by this answer whether to open the sign-in page. A 200 here meant that nobody could connect it.
  const keys = { allowed: async (token: string) => (token === "good" ? "ok" : "not_connected") };
  for (const HOSTED of [undefined, "1"]) {
    const env = { HOSTED, HOSTED_KEYS: keys, OUTCOMES: {} } as never;
    const get = async (at: string, more = {}) => {
      const r = await handle(
        new Request("https://mcp.synthfide.com/mcp" + at, { headers: { accept: "text/event-stream", ...more } }),
        env,
      );
      await r.body?.cancel();
      return r;
    };
    for (const more of [{}, { authorization: "Bearer old" }]) {
      const r = await get("?bind", more);
      expect(r.status).toBe(401);
      expect(r.headers.get("access-control-allow-origin")).toBe("*");
      const where = /resource_metadata="([^"]+)"/.exec(r.headers.get("www-authenticate") ?? "")![1];
      expect(await (await handle(new Request(where), env)).json()).toMatchObject({
        resource: "https://mcp.synthfide.com/mcp?bind",
        authorization_servers: ["https://id.synthfide.com"],
      });
    }
    expect((await get("?bind", { authorization: "Bearer good" })).status).toBe(200);
    const open = await get("");
    expect(open.status).toBe(200);
    expect(open.headers.get("www-authenticate")).toBeNull(); // the usual address needs no sign-in
  }
});
