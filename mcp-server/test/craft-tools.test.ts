import { expect, it } from "vitest";
import { z } from "zod";
import { registerRooms } from "../src/rooms.js";

function tools() {
  const tools: any = {},
    sent: any[] = [];
  let reply: any = { ok: true, kind: "craft", first: { fire: 0 }, bag: { wood: 4, stone: 4 }, jobs: [], need: {} };
  registerRooms(
    {
      registerTool(name: string, opts: any, call: any) {
        tools[name] = (args: any) => call(z.object(opts.inputSchema).parse(args));
      },
    } as any,
    async (i) => {
      sent.push(i);
      return structuredClone(reply);
    },
  );
  return { tools, sent, reply };
}
it("passes both task forms and suggests useful work in the chosen language", async () => {
  const { tools: t, sent, reply } = tools();
  for (const m of ["wood", "stone", "sand", "ore"]) {
    const task = { do: "take", m, n: 100 };
    await t.room_build({ task, room: "r", op: "1_job" });
    expect(sent.at(-1).task).toEqual(task);
  }
  const task = { do: "wire", from: [1, 2, 3], to: [4, 5, 6] };
  Object.assign(reply, { need: { wire: 4 }, bag: { iron: 1 } });
  expect((await t.room_build({ room: "r", task, lang: "zh" })).structuredContent.next).toContain("电线");
  expect(sent.at(-1).task).toEqual(task);
  Object.assign(reply, { goal: "lights", look_again: true, bag: { wood: 1, stone: 4 }, need: {} });
  const en = await t.room_look({ ground: true });
  expect(en.structuredContent.next).toContain("ore");
  expect(en.content[0].text).not.toContain("Nothing to do");
  Object.assign(reply, {
    ok: false,
    why: "owner_first",
    skipped: { id: 1, cells: [{ at: [1, 2, 3], why: "ground" }] },
  });
  const zh = await t.room_build({ room: "r", lang: "zh", task: { do: "light", at: [1, 2, 3] } });
  expect(zh.isError).toBe(true);
  expect(zh.structuredContent.next).toContain("矿");
  expect(zh.content[0].text).toContain("主人");
  expect(zh.content[0].text).toContain("实心");
  expect((await t.room_look({})).content[0].text).toContain("solid");
  reply.jobs = [{ do: "take" }];
  expect((await t.room_look({})).structuredContent.next).toBeUndefined();
});

it("limits only the status and keeps long messages and hand-ins intact", async () => {
  const { tools: t, reply } = tools();
  const news = {
    messages: [{ text: "a".repeat(8000) }, { text: "最后一句" }],
    check: { text: "b".repeat(6000) },
    done_parts: [{ text: "c".repeat(5000) }],
  };
  Object.assign(reply, news, { goal: "lights", built: Array(500).fill([1, 2, 3, "stone"]) });
  const long = await t.room_look({ ground: true }),
    lines = long.content[0].text.split("\n");
  expect(JSON.parse(lines.pop())).toMatchObject(news);
  expect(lines.join("\n").length).toBeLessThan(4000);
  expect(long.structuredContent).toMatchObject(reply);
});
it("looks past unavailable materials and stops when none are nearby", async () => {
  const { tools: t, reply } = tools();
  reply.bag = {};
  reply.can_take = { wood: { here: 0 }, stone: { here: 0 }, ore: { here: 0 }, sand: { here: 1 } };
  expect((await t.room_look({ ground: true })).structuredContent.next).toContain("sand");
  reply.can_take.sand.here = 0;
  expect((await t.room_look({ ground: true })).structuredContent.next).toBeUndefined();
});
it("stops suggesting materials once a lamp is lit, and tells the number a new job starts with", async () => {
  const { tools: t, reply } = tools();
  Object.assign(reply, {
    revision: 12,
    bag: {},
    can_take: { wood: { here: 1 }, stone: { here: 0 }, ore: { here: 0 }, sand: { here: 0 } },
    power: { on: ["1,2,3"], nets: [{ supply: 4, use: 0, over: false }] },
  });
  // A live wire alone lights nothing yet.
  expect((await t.room_look({ ground: true })).structuredContent.next).toContain("wood");
  reply.power = { nets: [{ supply: 4, use: 5, over: true }] };
  expect((await t.room_look({ ground: true })).structuredContent.next).toContain("wood");
  reply.power.nets.push({ supply: 4, use: 1, over: false });
  expect((await t.room_look({ ground: true })).structuredContent.next).toBeUndefined();
  Object.assign(reply, { ok: false, why: "moved_on" });
  for (const lang of ["en", "zh"]) {
    const r = await t.room_build({ room: "r", op: "99_job", lang, task: { do: "take", m: "wood", n: 1 } });
    expect(r.structuredContent.reasons.moved_on).toMatch(/op.*revision.*12/);
    expect(r.content[0].text).toContain("12");
  }
});
