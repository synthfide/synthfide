// Behind a key made for one run (../rescue.py): makes a second copy with the live code, and says how many accounts its database has.
// 用线上同一份代码存备份，并回答数据库里有多少个账号。钥匙每次演练新做。
import { save } from "../../../mcp-server/keys/save.ts";

export default {
  async fetch(request, env) {
    if (!env.KEY || request.headers.get("x-key") !== env.KEY) return new Response("not found", { status: 404 });
    if (new URL(request.url).pathname === "/save")
      return Response.json(await save(env.KEYS, env.BACKUP, Date.parse(env.DAY)));
    return Response.json(await env.KEYS.prepare("SELECT count(*) n FROM owners").first());
  },
};
