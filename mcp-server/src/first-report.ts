// The only figures kept after closing. / 收尾后只留下这些约数。
export const VERSION = 1;
export const STEPS = [
  ["raft", "Boarded a raft", "坐上木筏"],
  ["tree", "Planted the golden tree", "种下金树"],
  ["way", "Chose a path", "选主修"],
  ["gear", "First equipment", "第一件装备"],
  ["two", "Level 2", "2 级"],
  ["three", "Level 3", "3 级"],
] as const;
export type Step = (typeof STEPS)[number][0];
export const MINUTES = [0, 5, 10, 20, 40, 80, 160];
export type Counts = Record<string, number>;
const MIN = 5,
  SHARE = 20,
  TIMED = 10,
  SPACES = 50;
const round = (n: number) => MIN * Math.round(n / MIN);
const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
const safe = (n: number) => n === 0 || n >= MIN;
const possible = (n: number) => [n - 2, n - 1, n, n + 1, n + 2].filter((v) => v >= 0);
const rate = (back: number, total: number) =>
  Math.min(back, total - back) >= MIN ? Math.round((10 * round(back)) / round(total)) * 10 : null;

function median(bins: number[], own: number) {
  if (own < TIMED) return null;
  let before = 0;
  const bands: string[] = [];
  for (const [i, n] of bins.entries()) {
    if (n && before <= own / 2 && before + n > (own - 1) / 2)
      bands.push(MINUTES[i] + (i + 1 === bins.length ? "+" : "–" + MINUTES[i + 1]));
    before += n;
  }
  return bands;
}

function rounded(c: Counts) {
  // "reached" adds up the two rounded parts: rounded by itself it would say more about them. / 做到的人数由两个约数相加，单独取约数会多透露一点。
  const steps = STEPS.map(([key]) => {
    const bins = MINUTES.map((_, i) => c[key + i] ?? 0);
    const agent = c[key + "A"] ?? 0,
      own = sum(bins);
    return { reached: round(own) + round(agent), own: round(own), agent: round(agent), time: median(bins, own) };
  });
  return {
    version: VERSION,
    total: round(c.total),
    back: rate(c.back ?? 0, c.total),
    rooms: [0, 1, 2].map((i) => round(c["room" + i] ?? 0)),
    steps,
    stopped: Array.from({ length: STEPS.length + 2 }, (_, i) => round(c["stop" + i] ?? 0)),
  };
}
type Table = ReturnType<typeof rounded>;

function splits(row: Table["steps"][number], total: number) {
  const choices: number[][] = [];
  for (const own of possible(row.own)) {
    if (own >= TIMED !== !!row.time || (row.time?.length === 2 && own % 2)) continue;
    for (const agent of possible(row.agent)) {
      const reached = own + agent;
      if (reached <= total) choices.push([reached, own, agent, total - reached]);
    }
  }
  return choices;
}

function spaces(rooms: number[], total: number) {
  const choices: number[][] = [];
  const [empty, single, both] = rooms.map(possible);
  for (const a of empty)
    for (const b of single)
      for (const c of both) if (a + b + c <= SPACES && b + 2 * c <= total) choices.push([a, b, c]);
  return choices;
}

type Option = { stop: number; passed: number; cells: boolean[] };
/** One step: who passed it, and who stopped there. Whoever stopped there or passed everything did pass it. / 停在这一步的和全部过了的，都算过了这一步。 */
function step(row: number[][], band: number[], everything: number, below: (reached: number, stop: number) => boolean) {
  const options = new Map<string, Option>();
  for (const cells of row)
    for (const stop of band)
      if (stop + everything <= cells[0] && below(cells[0], stop)) {
        const ok = [...cells, stop].map(safe);
        const key = stop + ok.join();
        // The fewest who passed it: fewer leave more room for the rest. / 同样的情况只留过的人最少的，给其他步留的余地最大
        if (!(options.get(key)!?.passed <= cells[0])) options.set(key, { stop, passed: cells[0], cells: ok });
      }
  return [...options.values()];
}

// Level 3 comes after level 2, so these two are looked at together. / 先到 2 级才有 3 级，两步要一起看。
const level = STEPS.findIndex(([key]) => key === "two");
function levels(rows: number[][][], bands: number[][], everything: number) {
  const options = new Map<string, Option>();
  for (const reached of new Set(rows[level + 1].map((r) => r[0]))) {
    const three = step(
      rows[level + 1].filter((r) => r[0] === reached),
      bands[level + 2],
      everything,
      () => true,
    );
    const two = step(rows[level], bands[level + 1], everything, (n, stop) => n - reached >= stop);
    for (const a of two)
      for (const b of three) {
        const cells = [...a.cells, ...b.cells];
        const key = a.stop + b.stop + cells.join();
        if (!(options.get(key)!?.passed <= reached))
          options.set(key, { stop: a.stop + b.stop, passed: reached, cells });
      }
  }
  return [...options.values()];
}

/** For each number of people who stopped in these steps, the fewest passes that go with it. / 这几步一共停下多少人时，过关人次最少是多少 */
function fewest(groups: Option[][]) {
  let sums = new Map([[0, 0]]);
  for (const g of groups) {
    const next = new Map<number, number>();
    for (const [n, passes] of sums)
      for (const { stop, passed } of g) next.set(n + stop, Math.min(next.get(n + stop) ?? Infinity, passes + passed));
    sums = next;
  }
  return sums;
}

// Fix what the steps share: everyone, those who passed none and those who passed all. Each cell may use a different compatible table.
// 先固定各步共用的三个数：总人数、一步没过的、全部过了的。每一格可以用不同的相容整表。
function publishable(table: Table) {
  const witnessed: boolean[] = [];
  const bands = table.stopped.map(possible);
  for (const total of possible(table.total)) {
    if (total < SHARE || total > 2 * SPACES) continue;
    const returns = Array.from({ length: total + 1 }, (_, i) => i);
    if (!returns.some((n) => rate(n, total) === table.back)) continue;
    const places = spaces(table.rooms, total).map((a) => a.map(safe));
    if (!places.length) continue;
    const splitted = table.steps.map((row) => splits(row, total));
    for (const none of bands[0])
      for (const everything of bands[STEPS.length + 1]) {
        const rows = splitted.map((row) => row.filter(([reached]) => reached <= total - none));
        const groups = rows.slice(0, level).map((row, i) => step(row, bands[i + 1], everything, () => true));
        groups.push(levels(rows, bands, everything));
        if (groups.some((g) => !g.length)) continue;
        // Those who stopped add up, and whoever came on missed a step unless they passed all of them.
        // 各步停下的人要加得上；往前走的人，不是全部过了，就至少差一步。
        const came = total - none,
          most = (groups.length - 1) * came + everything;
        const fit = groups.map((g, i) => {
          const others = fewest(groups.filter((_, j) => j !== i));
          return g.filter(({ stop, passed }) => passed + (others.get(came - everything - stop) ?? Infinity) <= most);
        });
        if (fit.some((g) => !g.length)) continue;
        const all = [places, [[safe(none), safe(everything)]], ...fit.map((g) => g.map((o) => o.cells))];
        all.flatMap((g) => g[0].map((_, i) => g.some((cells) => cells[i]))).forEach((ok, i) => (witnessed[i] ||= ok));
        if (witnessed.every(Boolean)) return true;
      }
  }
  return false;
}

const few = { version: VERSION, total: null, back: null, rooms: null, steps: null, stopped: null };
export function report(c: Counts) {
  if (!(c.total >= SHARE)) return few;
  const table = rounded(c);
  return publishable(table) ? table : few;
}
export type FirstReport = ReturnType<typeof report> | { due: string };
