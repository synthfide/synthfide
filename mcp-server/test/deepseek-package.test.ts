// The package that connects DeepSeek to its owner's number. / 把 DeepSeek 绑定到主人编号的连接包。
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { expect, it } from "vitest";
import { handle } from "../src/worker.js";

const ask = (path: string, method = "GET") =>
  handle(new Request("https://mcp.synthfide.com" + path, { method }), {} as never);

it("is the same to the last byte for good, because DeepSeek fetches it again whenever it adds another plugin", async () => {
  const r = await ask("/deepseek/1.tgz");
  expect(r.status).toBe(200);
  expect(r.headers.get("content-type")).toBe("application/gzip");
  expect(
    createHash("sha256")
      .update(Buffer.from(await r.arrayBuffer()))
      .digest("hex"),
  ).toBe("ed668869b3dc20c5dd94b148bcd027052eb806ac3fbed28515a49857ebc9aef0"); // if this fails, make /deepseek/2.tgz and leave 1 alone
  expect((await ask("/deepseek/1.tgz", "HEAD")).status).toBe(200);
  expect(
    createHash("sha256")
      .update(Buffer.from(await (await ask("/deepseek/2.tgz")).arrayBuffer()))
      .digest("hex"),
  ).toBe("49ecc1e024824573b710b1dcce434a0512b2aba26ea92ec50f6a9de6f57fcb6e"); // and here /deepseek/3.tgz
  for (const p of ["/deepseek/3.tgz", "/deepseek/1", "/deepseek/", "/deepseek/1.tgz/x"])
    expect((await ask(p)).status, p).toBe(404);
});

it("only names our address and leaves the sign-in to the owner, under a name the space package does not use", async () => {
  const dir = mkdtempSync(join(tmpdir(), "pack-"));
  try {
    writeFileSync(join(dir, "it.tgz"), Buffer.from(await (await ask("/deepseek/1.tgz")).arrayBuffer()));
    execFileSync("tar", ["xzf", "it.tgz"], { cwd: dir });
    const at = (f: string) => join(dir, "package", f),
      about = JSON.parse(readFileSync(at("package.json"), "utf8")),
      source = readFileSync(at("index.js"), "utf8");
    expect(about.name).toBe("synthfide-id");
    expect(about.dsh.bundle.patch).toBe("./cordis.patch.yml");
    expect(readFileSync(at("cordis.patch.yml"), "utf8")).toContain(`name: ${about.name}\n`);
    expect(source.match(/https?:\/\/[^"]+/g)).toEqual(["https://mcp.synthfide.com/mcp?bind"]);
    expect(source).not.toMatch(/fetch\(|process\.|import |require\(/);
    const said: any[] = [],
      m = await import(/* @vite-ignore */ pathToFileURL(at("index.js")).href);
    m.apply({
      mcpManager: { register: (...a: unknown[]) => said.push(...a) },
      inject: (_: string[], f: (s: object) => void) =>
        f({ effect: (g: () => void) => g(), mcpAccounts: { register: (o: object) => said.push(o) } }),
    });
    expect(said).toEqual([
      "synthfide-id",
      {
        transport: "streamable-http",
        url: "https://mcp.synthfide.com/mcp?bind",
        oauth: { credentialKey: "mcp-client/synthfide-id" },
        toolLoading: "eager",
      },
      expect.objectContaining({ server: "synthfide-id", packageName: "synthfide-id" }),
    ]);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

it("opens the sign-in page once after it was installed, never when DeepSeek starts, and only at our own address", async () => {
  const dir = mkdtempSync(join(tmpdir(), "pack-"));
  try {
    writeFileSync(join(dir, "it.tgz"), Buffer.from(await (await ask("/deepseek/2.tgz")).arrayBuffer()));
    execFileSync("tar", ["xzf", "it.tgz"], { cwd: dir });
    const at = (f: string) => join(dir, "package", f),
      source = readFileSync(at("index.js"), "utf8");
    expect(JSON.parse(readFileSync(at("package.json"), "utf8"))).toMatchObject({
      name: "synthfide-id",
      version: "2.0.0",
    });
    expect(source.match(/https?:\/\/[^"]+/g)).toEqual([
      "https://mcp.synthfide.com/mcp?bind",
      "https://id.synthfide.com/",
    ]);
    expect(source).not.toMatch(/fetch\(|shell: true|exec\(|require\(/);
    // The system's opener is replaced by a list, so nothing opens here.
    writeFileSync(
      join(dir, "opener.mjs"),
      'export const opened = []; export const how = { fails: false }; export function spawn(file, args) { opened.push(args.at(-1)); const o = { on(e, f) { if (how.fails && e === "error") queueMicrotask(f); return o; } }; return o; }',
    );
    writeFileSync(at("index.js"), source.replace("node:child_process", pathToFileURL(join(dir, "opener.mjs")).href));
    const { opened, how } = await import(/* @vite-ignore */ pathToFileURL(join(dir, "opener.mjs")).href),
      m = await import(/* @vite-ignore */ pathToFileURL(at("index.js")).href);
    const settle = () => new Promise((ok) => setTimeout(ok, 10)),
      done = { reason: "install", phase: "settled", target: "synthfide-id", application: "applied" };
    const start = (address = "https://id.synthfide.com/authorize?a=1") => {
      const on: Record<string, (x: unknown) => void> = {},
        one: any = { name: "synthfide-id", status: { state: "waiting-authorization" } },
        did: string[] = [];
      const tell = () => on["mcp-manager/status"]("synthfide-id");
      m.apply({
        on: (e: string, f: (x: unknown) => void) => {
          on[e] = f;
        },
        inject: () => {},
        mcpManager: {
          register: () => {},
          list: () => [one],
          startAuthorization: async () => {
            did.push("start");
            one.authorization = { id: "a1", phase: "starting" };
            tell();
            setTimeout(() => {
              one.authorization = { id: "a1", phase: "waiting-browser", authorizationUrl: address };
              tell();
              tell();
            }, 1);
            return { id: "a1" };
          },
        },
      });
      return { on, one, did, tell };
    };
    const a = start();
    a.tell();
    a.tell();
    await settle();
    expect(a.did).toEqual([]); // DeepSeek starts, nobody signed in
    for (const o of [
      { ...done, target: "other" },
      { ...done, reason: "remove" },
      { ...done, phase: "started" },
      { ...done, application: "failed" },
    ])
      a.on["plugin-manager/operation"](o);
    a.tell();
    await settle();
    expect(a.did).toEqual([]);
    a.on["plugin-manager/operation"](done);
    await settle();
    a.tell();
    await settle();
    expect(a.did).toEqual(["start"]);
    expect(opened.splice(0)).toEqual(["https://id.synthfide.com/authorize?a=1"]);
    const b = start();
    b.one.status.state = "connected";
    b.on["plugin-manager/operation"](done);
    await settle();
    b.one.status.state = "waiting-authorization";
    b.tell();
    await settle();
    expect(b.did).toEqual([]); // connected already, and signed out later
    const c = start();
    c.one.authorization = { id: "own", phase: "waiting-browser", authorizationUrl: "https://id.synthfide.com/x" };
    c.on["plugin-manager/operation"](done);
    await settle();
    expect(c.did).toEqual([]); // the owner pressed the button first
    for (const bad of [
      "https://id.synthfide.com.evil.example/",
      "http://id.synthfide.com/",
      "blob:https://id.synthfide.com/1",
      "https://a:b@id.synthfide.com/",
      "https://evil.example/?https://id.synthfide.com",
      "file:///c:/x.exe",
      "no address",
    ]) {
      const d = start(bad);
      d.on["plugin-manager/operation"](done);
      await settle();
      expect(d.did, bad).toEqual(["start"]);
    }
    expect(opened).toEqual([]);
    how.fails = true;
    const e = start();
    e.on["plugin-manager/operation"](done);
    await settle();
    expect(e.did).toEqual(["start"]); // no browser: nothing breaks, and DeepSeek shows its own button
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
