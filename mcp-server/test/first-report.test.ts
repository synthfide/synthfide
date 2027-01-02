import { expect, it } from "vitest";
import { report, STEPS, VERSION, type Counts } from "../src/first-report.js";

it("only six versioned steps are open", () => {
  expect(VERSION).toBe(1);
  expect(STEPS.map((s) => s[2])).toEqual(["坐上木筏", "种下金树", "选主修", "第一件装备", "2 级", "3 级"]);
});

it("a small audience and a forced small cell have the same answer", () => {
  const few = report({ total: 19, stop0: 19 });
  expect(few.total).toBeNull();
  expect(report({ total: 30, two0: 17, three0: 14, stop0: 10, stop5: 10, stop6: 10 })).toEqual(few);
});
it("how many reached a step is the sum of the two parts shown, so it says nothing more about either", () => {
  const r = report({ total: 40, stop0: 29, stop1: 11, raft0: 8, raftA: 3 });
  expect(r.steps?.[0]).toMatchObject({ reached: 15, own: 10, agent: 5 });
});
it("each stop stands alone and only the two middle time bands are shown", () => {
  const r = report({ total: 23, stop0: 8, stop1: 15, raft0: 5, raft2: 5, raftA: 5, back: 8 });
  expect(r).toMatchObject({ total: 25, stopped: [10, 15, 0, 0, 0, 0, 0, 0], back: 40 });
  expect(r.steps?.[0]).toEqual({ reached: 15, own: 10, agent: 5, time: ["0–5", "10–20"] });
});

it("rounds each count alone and withholds time below ten and returns below five on either side", () => {
  const c = { total: 20, stop0: 10, stop1: 10, raft0: 9, raftA: 1, room0: 2, room1: 3, room2: 7 };
  const r = report({ ...c, back: 4 });
  expect(r.rooms).toEqual([0, 5, 5]);
  expect(r.back).toBeNull();
  expect(r.steps?.[0]).toEqual({ reached: 10, own: 10, agent: 0, time: null });
  expect(report({ ...c, back: 16 }).back).toBeNull();
  expect(report({ ...c, back: 5 }).back).toBe(30);
  expect(report({ ...c, raft0: 0, raft6: 10, raftA: 0 }).steps?.[0].time).toEqual(["160+"]);
});

it("nobody can have passed a step that the number of those who passed none leaves no room for", () => {
  const few = report({});
  expect(report({ total: 21, stop0: 18, stop1: 3, raft0: 3 })).toEqual(few);
  const even = Object.fromEntries(STEPS.map(([k]) => [k + "0", 18]));
  expect(report({ total: 22, room2: 11, ...even, stop1: 5, stop2: 5, stop3: 5, stop6: 5, stop7: 2 })).toEqual(few);
  expect(report({ total: 21, stop0: 11, stop1: 10, raft0: 10 })).not.toEqual(few);
});
it("rank differences, stop sums and room capacity constrain the whole table", () => {
  const few = report({});
  expect(report({ total: 30, two0: 17, three0: 14, stop0: 10, stop5: 10, stop6: 10 })).toEqual(few);
  expect(report({ total: 20, stop0: 5 })).toEqual(few);
  expect(report({ total: 20, stop0: 20, room2: 15 })).toEqual(few);
  expect(report({ total: 100, stop0: 100, room0: 50, room2: 10 })).toEqual(few);
});

/** A cohort that loses people on the way, skips and is helped. / 一路有人停下、跳步、有智能体帮忙的一批人。 */
function cohort(total: number, pick: (n: number) => number) {
  const c: Counts = { total };
  const inc = (k: string) => (c[k] = (c[k] ?? 0) + 1);
  for (let i = 0; i < total; i++) {
    let last = 0,
      done = 0;
    for (const [j, [step]] of STEPS.entries()) {
      if (pick(100) < 22) break;
      if (j < 4 && pick(100) < 5) continue;
      inc(step + (pick(100) < 15 ? "A" : Math.min(6, j + pick(3))));
      last = j + 1;
      done++;
    }
    inc("stop" + (done === STEPS.length ? last + 1 : last));
  }
  return c;
}
// Every table of whole numbers that rounds to the same figures, one by one. / 把约数相同的每一张整数表逐张列出来比对。
it("the check before publishing agrees with listing every table that looks the same", () => {
  let seed = 424242,
    shown = 0;
  const pick = (n: number) => (seed = (seed * 48271) % 2147483647) % n;
  const near = (n: number) => 5 * Math.round(n / 5),
    alike = (n: number) => [-2, -1, 0, 1, 2].map((d) => near(n) + d).filter((v) => v >= 0),
    fine = (n: number) => n === 0 || n >= 5;
  for (let trial = 0; trial < 40; trial++) {
    const c = trial % 2 ? cohort(20 + pick(8), pick) : { total: 20 + pick(5), stop0: 0, stop1: 0, raft0: 0, raftA: 0 };
    if (!(trial % 2)) {
      c.stop1 = pick(c.total + 1);
      c.stop0 = c.total - c.stop1;
      c.raftA = pick(c.stop1 + 1);
      c.raft0 = c.stop1 - c.raftA;
    }
    const n = (k: string) => (c as Counts)[k] ?? 0;
    const own = STEPS.map(([k]) => [0, 1, 2, 3, 4, 5, 6].map((i) => n(k + i)));
    const mine = own.map((l) => l.reduce((x, y) => x + y, 0));
    const even = own.map((l, i) => l.some((_, j) => 2 * l.slice(0, j + 1).reduce((x, y) => x + y, 0) === mine[i]));
    const ok = new Set<string>(),
      stops = Array.from({ length: 8 }, (_, i) => alike(n("stop" + i)));
    for (const total of alike(c.total)) {
      if (total < 20) continue;
      const parts = STEPS.map(([k], i) =>
        alike(mine[i]).flatMap((a) =>
          a >= 10 === mine[i] >= 10 && !(mine[i] >= 10 && even[i] && a % 2) ? alike(n(k + "A")).map((b) => [a, b]) : [],
        ),
      );
      const walk = (chosen: number[], left: number) => {
        if (chosen.length < 8) {
          for (const s of stops[chosen.length]) if (s <= left) walk([...chosen, s], left - s);
          return;
        }
        if (left) return;
        const fits = parts.map((l, i) =>
          l.filter(([a, b]) => a + b <= total - chosen[0] && a + b >= chosen[i + 1] + chosen[7]),
        );
        const two = fits[4].filter(([a, b]) => fits[5].some(([d, e]) => a + b - d - e >= chosen[5])),
          three = fits[5].filter(([d, e]) => fits[4].some(([a, b]) => a + b - d - e >= chosen[5]));
        const rows = [...fits.slice(0, 4), two, three];
        if (rows.some((l) => !l.length)) return;
        // Each who came on missed one of these five steps, unless they passed all. / 没全过的人，这五步里至少差一步
        const passes = [0, 1, 2, 3, 5].map((i) => Math.min(...rows[i].map(([a, b]) => a + b)));
        const spare = 4 * (total - chosen[0]) + chosen[7] - passes.reduce((x, y) => x + y, 0);
        if (spare < 0) return;
        chosen.forEach((s, i) => fine(s) && ok.add("s" + i));
        const room = (i: number, [a, b]: number[]) =>
          i === 4
            ? rows[5].some(([d, e]) => a + b - d - e >= chosen[5] && d + e - passes[4] <= spare)
            : a + b - passes[Math.min(i, 4)] <= spare;
        rows.forEach((l, i) =>
          l
            .filter((r) => room(i, r))
            .forEach(([a, b]) => [a, b, a + b, total - a - b].forEach((v, j) => fine(v) && ok.add(i + "," + j))),
        );
      };
      walk([], total);
    }
    const safe = ok.size === 8 + 6 * 4;
    if (safe) shown++;
    expect(report(c).total !== null, JSON.stringify(c)).toBe(safe);
  }
  expect(shown).toBeGreaterThan(5);
  expect(shown).toBeLessThan(40);
});

it("measures withholding across 500 seeded cohorts with attrition, skips and help", () => {
  let seed = 7654321,
    withheld = 0;
  const pick = (n: number) => (seed = (seed * 48271) % 2147483647) % n;
  for (let trial = 0; trial < 500; trial++) {
    const total = 20 + pick(81);
    const room2 = Math.max(total - 50, Math.floor((total * (30 + pick(21))) / 100));
    const room1 = total - 2 * room2;
    const c: Counts = { total, room1, room2, room0: pick(51 - room1 - room2) };
    Object.assign(c, cohort(total, pick));
    c.back = Array.from({ length: total }, () => pick(100) < 40).filter(Boolean).length;
    if (report(c).total === null) withheld++;
  }
  expect(withheld).toBeLessThan(40);
});

it("every rounded room combination matches exhaustive capacity and participation bounds", () => {
  const groups = new Map<string, { c: Counts; ok: boolean[] }>();
  for (let total = 20; total <= 22; total++)
    for (let a = 0; a <= 50; a++)
      for (let b = 0; b <= total; b++)
        for (let d = 0; b + 2 * d <= total && a + b + d <= 50; d++) {
          const cells = [a, b, d];
          const key = cells.map((n) => Math.floor((n + 2) / 5)).join(",");
          const c = { total, stop0: total, room0: a, room1: b, room2: d };
          const group = groups.get(key) ?? { c, ok: cells.map(() => false) };
          cells.forEach((n, i) => (group.ok[i] ||= n === 0 || n >= 5));
          groups.set(key, group);
        }
  for (const [key, { c, ok }] of groups) expect(report(c).total !== null, key).toBe(ok.every(Boolean));
});
