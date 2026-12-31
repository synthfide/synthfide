import { built } from "../scripts/build-path.mjs";
import { fileURLToPath } from "node:url";
import { spawn, execFileSync } from "node:child_process";
import { once } from "node:events";
import { readFileSync, writeFileSync } from "node:fs";
import { testDir } from "./temp.js";
import { join } from "node:path";
import { connect, createServer, type TLSSocket } from "node:tls";
import { expect, it } from "vitest";
import { disable, draft, local, permission, type Owner } from "../src/local.js";
import { confirm, exchange, question, readMessage } from "../src/session.js";
import { handle } from "../src/worker.js";
import { sqlite } from "./sqlite.js";

it("two local agents complete one cooperation / 两个本机智能体完成一次合作", async () => {
  const dir = testDir("sf-demo-"),
    env = { OUTCOMES: sqlite() };
  const owner: Owner = {
    approve: async () => true,
    password: async (recovery) => (recovery ? "demo recovery only" : "demo signing only"),
  };
  const call = async (path: string, body?: object) => {
    const r = await handle(
      new Request("https://local.example" + path, body ? { method: "POST", body: JSON.stringify(body) } : {}),
      env,
    );
    expect(r.ok).toBe(true);
    return (await r.json()) as any;
  };
  const check = (id: string) => call("/agent", { agent: id, lang: "zh" });
  const client = local(dir, "client", owner),
    provider = local(dir, "provider", owner);
  const backup = join(dir, "provider.stop"),
    second = join(dir, "client.stop");
  const sockets: TLSSocket[] = [];
  const pem = execFileSync(
    "openssl",
    [
      "req",
      "-x509",
      "-newkey",
      "ec",
      "-pkeyopt",
      "ec_paramgen_curve:P-256",
      "-nodes",
      "-days",
      "1",
      "-subj",
      "/CN=localhost",
      "-addext",
      "subjectAltName=IP:127.0.0.1",
      "-keyout",
      "-",
      "-out",
      "-",
    ],
    { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
  );
  const cert = pem.slice(pem.indexOf("-----BEGIN CERTIFICATE"));
  const server = createServer({ key: pem, cert, minVersion: "TLSv1.3" });
  async function pair() {
    const accepted = once(server, "secureConnection");
    const client = connect({
      host: "127.0.0.1",
      port: (server.address() as any).port,
      ca: cert,
      minVersion: "TLSv1.3",
    });
    await once(client, "secureConnect");
    const [remote] = await accepted;
    sockets.push(client, remote);
    return [client, remote] as TLSSocket[];
  }
  try {
    const a = await client.init(second),
      b = await provider.init(backup);
    await client.publish(second, call);
    await provider.publish(backup, call);
    const before = await check(b.id),
      otherSide = await check(a.id);
    expect(before.status).toBe("review");
    expect(otherSide.status).toBe("review");
    expect(before.records.total).toBe(0);
    await permission(owner, "Continue? / 继续合作？", before);
    await permission(owner, "Continue? / 继续合作？", otherSide);
    console.log("1. Two new numbers. Simulated both owners agreeing. / 两个新编号，模拟双方主人同意继续。");
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    const [outgoing, incoming] = await pair(),
      [relay, other] = await pair();
    const address = "127.0.0.1:" + outgoing.remotePort;
    const m = question(b.id, address, "connect", outgoing);
    outgoing.write(JSON.stringify(m) + "\n");
    const received = await readMessage(incoming);
    await expect(provider.answer(received, b.id, address, "connect", other)).rejects.toThrow();
    await expect(provider.answer(received, b.id, address, "pay", incoming)).rejects.toThrow();
    const reply = await provider.answer(received, b.id, address, "connect", incoming);
    incoming.write(JSON.stringify(reply) + "\n");
    const closed = once(outgoing, "close");
    const receivedReply = await readMessage(outgoing);
    expect(confirm(m, receivedReply, before.records.identity, outgoing)).toBe("confirmed");
    expect(confirm(m, reply, before.records.identity, relay)).toBe("key_only");
    incoming.end();
    await closed;
    expect(confirm(m, reply, before.records.identity, outgoing)).toBe("key_only");
    const [sender, receiver] = await pair();
    const send = question(b.id, address, "share_data", sender),
      receive = question(a.id, address, "share_data", receiver);
    const proof = await provider.answer(send, b.id, address, "share_data", receiver);
    const reverse = await client.answer(receive, a.id, address, "share_data", sender);
    const transfer = (me: any, them: any) => ({
      signing: me.records.identity.signing,
      progress: { started: false, saved: false, confirmed: false },
      refresh: async (): Promise<[any, any]> => Promise.all([check(me.looked_up), check(them.looked_up)]),
    });
    const file = Buffer.from("original channel still controlled by impostor");
    await expect(
      exchange(relay, send, receive, proof, before.records.identity, file, false, transfer(otherSide, before)),
    ).rejects.toThrow();
    expect(other.readableLength).toBe(0);
    const [empty, receivedFile] = await Promise.all([
      exchange(sender, send, receive, proof, before.records.identity, file, false, transfer(otherSide, before)),
      exchange(receiver, receive, send, reverse, otherSide.records.identity, null, true, transfer(before, otherSide)),
    ]);
    expect(receivedFile).toEqual(file);
    expect(empty).toBeNull();
    await expect(
      exchange(sender, send, receive, proof, before.records.identity, file, false, transfer(otherSide, before)),
    ).rejects.toThrow();
    console.log("2. Confirmed on this connection. Forwarding failed. / 本次连接确认成功，转发失败。");
    const work = draft(b.id, a.id, "translation", "delivered", "accepted", "public");
    const first = await local(dir, "provider", owner).sign(work, b.id);
    const both = await client.sign(first, a.id);
    expect(
      (await handle(new Request("https://local.example/receipt", { method: "POST", body: JSON.stringify(both) }), env))
        .status,
    ).toBe(409);
    await client.upload(both, a.id, b.id, call);
    const after = await check(b.id);
    expect(after.records.results.accepted).toBe(1);
    expect(after.status).toBe("review");
    console.log("3. Both signed. One accepted record. Ask again next time. / 双方已签名，已验收一次，下次仍先问。");
    await provider.rotate(b.id, backup, call);
    const rotated = await check(b.id);
    expect(rotated.records.identity.signing).not.toBe(b.id);
    expect(local(dir, "provider", owner).current()).toBe(rotated.records.identity.signing);
    expect(confirm(m, reply, rotated.records.identity, outgoing)).toBe("failed");
    const next = question(b.id, address, "connect", relay);
    const nextReply = await provider.answer(next, rotated.records.identity.signing, address, "connect", other);
    expect(confirm(next, nextReply, rotated.records.identity, relay)).toBe("confirmed");
    await disable(backup, owner, call);
    expect((await check(b.id)).status).toBe("mismatch");
  } finally {
    for (const s of sockets) s.destroy();
    server.close();
    env.OUTCOMES.raw.close();
  }
});

it.each(["success", "bad answer", "lost acknowledgements", "stopped while waiting"])(
  "two CLI processes on one live connection / %s",
  async (scenario) => {
    const dir = testDir("sf-cli-pair-"),
      env = { OUTCOMES: sqlite() };
    const owner: Owner = {
      approve: async () => true,
      password: async (stop) => (stop ? "separate stop file" : "test signing password"),
    };
    const left = join(dir, "sender"),
      right = join(dir, "receiver");
    const client = local(left, "me", owner),
      provider = local(right, "me", owner);
    const post = async (path: string, body: object) => {
      const res = await handle(
        new Request("https://test.example" + path, { method: "POST", body: JSON.stringify(body) }),
        env,
      );
      expect(res.ok).toBe(true);
    };
    try {
      const a = await client.init(join(dir, "a.stop")),
        b = await provider.init(join(dir, "b.stop"));
      await client.publish(join(dir, "a.stop"), post);
      await provider.publish(join(dir, "b.stop"), post);
      const sample: Record<string, unknown> = {};
      for (const agent of [a.id, b.id])
        sample[agent] = await (
          await handle(
            new Request("https://test.example/agent", {
              method: "POST",
              body: JSON.stringify({ agent, action: "share_data", lang: "zh" }),
            }),
            env,
          )
        ).json();
      const key = join(dir, "server.key"),
        cert = join(dir, "server.crt");
      execFileSync(
        "openssl",
        [
          "req",
          "-x509",
          "-newkey",
          "ec",
          "-pkeyopt",
          "ec_paramgen_curve:P-256",
          "-nodes",
          "-days",
          "1",
          "-subj",
          "/CN=localhost",
          "-addext",
          "subjectAltName=IP:127.0.0.1",
          "-keyout",
          key,
          "-out",
          cert,
        ],
        { stdio: "ignore" },
      );
      const tmp = createServer();
      tmp.listen(0, "127.0.0.1");
      await once(tmp, "listening");
      const addr = "127.0.0.1:" + (tmp.address() as any).port;
      await new Promise<void>((resolve) => tmp.close(() => resolve()));
      const bootstrap = `
      import {TLSSocket} from "node:tls";
      const scenario=${JSON.stringify(scenario)};
      let waiting=false;
      const emit=TLSSocket.prototype.emit;
      TLSSocket.prototype.emit=function(name,...args) {
        if(name==="data" && args[0].includes('"ready"')) waiting=true;
        return emit.call(this,name,...args);
      };
      const original=TLSSocket.prototype.write;
      TLSSocket.prototype.write=function(line,...args){
        if (typeof line==="string") {
          const msg=JSON.parse(line);
          if(scenario==="bad answer" && msg.signature) line="{\\n";
          if(scenario==="lost acknowledgements" && msg.ack) {
            this.end();
            args.at(-1)();
            return true;
          }
        }
        return original.call(this,line,...args);
      };
      const sample=${JSON.stringify(sample)};
      globalThis.fetch=async(url,init)=>{
        if (!url.endsWith("/agent")) throw Error();
        const info=sample[JSON.parse(init.body).agent];
        if (waiting && scenario==="stopped while waiting" && info.looked_up===${JSON.stringify(b.id)}) {
          info.records.identity.stopped_at=new Date().toISOString();
          info.evidence.stopped=true;
          info.status="mismatch";
          info.reasons=["STOPPED"];
        }
        return Response.json(info);
      };
      for (const stream of [process.stdin,process.stderr]) Object.defineProperty(stream,"isTTY",{value:true});
      process.stdin.setRawMode=()=>{};
      const print=process.stderr.write.bind(process.stderr);
      process.stderr.write=text=>{
        if(text.startsWith("Continue?") || text.startsWith("Signing password"))
          setImmediate(()=>process.stdin.emit("data",Buffer.from((text.startsWith("Continue?")?"y":"test signing password")+"\\r")));
        return print(text);
      };
    `;
      let ready: () => void;
      const listening = new Promise<void>((resolve) => {
        ready = resolve;
      });
      function run(home: string, ...args: string[]) {
        const proc = spawn(
          process.execPath,
          [
            "--import",
            "data:text/javascript," + encodeURIComponent(bootstrap),
            fileURLToPath(built("identity-cli.js")),
            "--home",
            home,
            "--lang",
            "zh",
            "--json",
            ...args,
          ],
          { timeout: 10000, cwd: home },
        );
        let output = "",
          messages = "";
        proc.stdout.on("data", (b) => (output += b));
        proc.stderr.on("data", (b) => {
          messages += b;
          if (messages.includes("Waiting for the other side")) ready();
        });
        return once(proc, "close").then(([code]) => {
          if (scenario !== "success") {
            expect(code, messages).toBe(1);
            const result = JSON.parse(output);
            if (scenario === "lost acknowledgements") {
              expect(result).toMatchObject({
                confirmed: false,
                started: home === left,
                saved: home === right,
                transferred: null,
              });
              expect(result.message).toContain("请先核对已有文件");
            } else {
              expect(result, messages).toMatchObject({ transfer: "not_sent", transferred: false, status: "mismatch" });
              expect(result.reasons).toContain("FAILED");
            }
            return;
          }
          expect(code, messages).toBe(0);
          expect(messages).toContain("已在这条连接核实对方");
          expect(JSON.parse(output)).toMatchObject({
            closed: true,
            transfer: "confirmed",
            confirmed: true,
            started: home === left,
            saved: home === right,
            transferred: true,
            status: "review",
            reasons: ["NO_WEBSITE", "UNCONFIRMED"],
          });
        });
      }
      const bytes = Buffer.alloc(150000, 0xff);
      writeFileSync(join(left, "out.bin"), bytes);
      const receiver = run(right, "listen", "me", a.id, addr, "share_data", cert, key, "--receive", "in.bin");
      await Promise.race([listening, receiver]);
      const results = await Promise.allSettled([
        receiver,
        run(left, "confirm", "me", b.id, addr, "share_data", "--ca", cert, "--send", "out.bin"),
      ]);
      for (const r of results) if (r.status === "rejected") throw r.reason;
      if (scenario === "success" || scenario === "lost acknowledgements")
        expect(readFileSync(join(right, "in.bin")).equals(bytes)).toBe(true);
      else expect(() => readFileSync(join(right, "in.bin"))).toThrow();
    } finally {
      env.OUTCOMES.raw.close();
    }
  },
);
