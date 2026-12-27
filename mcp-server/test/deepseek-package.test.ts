// The package that connects DeepSeek to its owner's number. / 把 DeepSeek 绑定到主人编号的连接包。
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { expect, it } from "vitest";
import { handle } from "../src/worker.js";

const ask = (path: string, method = "GET") => handle(new Request("https://mcp.synthfide.com" + path, { method }), {} as never);

it("is the same to the last byte for good, because DeepSeek fetches it again whenever it adds another plugin", async () => {
  const r = await ask("/deepseek/1.tgz"); expect(r.status).toBe(200); expect(r.headers.get("content-type")).toBe("application/gzip");
  expect(createHash("sha256").update(Buffer.from(await r.arrayBuffer())).digest("hex")).toBe("ed668869b3dc20c5dd94b148bcd027052eb806ac3fbed28515a49857ebc9aef0"); // if this fails, make /deepseek/2.tgz and leave 1 alone
  expect((await ask("/deepseek/1.tgz", "HEAD")).status).toBe(200);
  for (const p of ["/deepseek/2.tgz", "/deepseek/1", "/deepseek/", "/deepseek/1.tgz/x"]) expect((await ask(p)).status, p).toBe(404);
});

it("only names our address and leaves the sign-in to the owner, under a name the space package does not use", async () => {
  const dir = mkdtempSync(join(tmpdir(), "pack-"));
  try {
    writeFileSync(join(dir, "it.tgz"), Buffer.from(await (await ask("/deepseek/1.tgz")).arrayBuffer()));
    execFileSync("tar", ["xzf", "it.tgz"], { cwd: dir });
    const at = (f: string) => join(dir, "package", f), about = JSON.parse(readFileSync(at("package.json"), "utf8")), source = readFileSync(at("index.js"), "utf8");
    expect(about.name).toBe("synthfide-id"); expect(about.dsh.bundle.patch).toBe("./cordis.patch.yml"); expect(readFileSync(at("cordis.patch.yml"), "utf8")).toContain(`name: ${about.name}\n`);
    expect(source.match(/https?:\/\/[^"]+/g)).toEqual(["https://mcp.synthfide.com/mcp?bind"]); expect(source).not.toMatch(/fetch\(|process\.|import |require\(/);
    const said: any[] = [], m = await import(/* @vite-ignore */ pathToFileURL(at("index.js")).href);
    m.apply({ mcpManager: { register: (...a: unknown[]) => said.push(...a) }, inject: (_: string[], f: (s: object) => void) => f({ effect: (g: () => void) => g(), mcpAccounts: { register: (o: object) => said.push(o) } }) });
    expect(said).toEqual(["synthfide-id", { transport: "streamable-http", url: "https://mcp.synthfide.com/mcp?bind", oauth: { credentialKey: "mcp-client/synthfide-id" }, toolLoading: "eager" }, expect.objectContaining({ server: "synthfide-id", packageName: "synthfide-id" })]);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
