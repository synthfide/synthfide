// Checks the assumptions this package makes about the published score data. Exits 1 on any counterexample.
// Usage: node scripts/check-data.mjs [base URL or local folder] [--launch]   (default https://synthfide.com/mcp)
//   local folder: every server in the index is checked; URL: about 200 evenly spaced servers.
//   --launch: early.json must exist (after launch).  --partial: a local folder that holds only some reports.
// 核对本包对公开数据的全部假设；本地目录逐条检查，线上抽样约 200 条；任何反例都以退出码 1 结束。
import { readFile } from "node:fs/promises";
import { built } from "./build-path.mjs";
const { LABELS, namePath, parseIndex } = await import(built("data.js"));

const args = process.argv.slice(2),
  launch = args.includes("--launch"),
  partial = args.includes("--partial");
const base = (args.find((a) => !a.startsWith("--")) ?? "https://synthfide.com/mcp").replace(/\/+$/, "");
const local = !/^https?:/.test(base);
/** One read per file: the parsed JSON, or null when it is missing or not JSON. */
const get = async (p) => {
  try {
    if (local) return JSON.parse(await readFile(`${base}/${p}`, "utf8"));
    const r = await fetch(`${base}/${p}`);
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
};
const TIERS = {
  diamond: [100, 100],
  platinum: [98, 100],
  gold: [90, 97],
  silver: [80, 89],
  bronze: [60, 79],
  starter: [0, 59],
};
const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const nat = (x) => Number.isInteger(x) && x >= 0;
const str = (x) => typeof x === "string";
const fails = [];
const rule = (id, ok, detail) => {
  if (!ok) fails.push(`${id}: ${detail}`);
};

const idx = await get("api/index.json");
let rows;
try {
  rows = idx && parseIndex(idx).rows.map(([e]) => e);
} catch {
  rows = null;
}
if (!rows) {
  console.error(`FAIL I0 index.json is readable and well formed: ${base}/api/index.json`);
  process.exit(1);
}
const fields = ["name", "title", "score", "passed", "total", "registry", "aliases"];
if (!Array.isArray(idx)) {
  const n = idx.fields?.length;
  rule(
    "I1 index fields",
    Array.isArray(idx.fields) && n >= 5 && n <= 7 && idx.fields.every((k, i) => k === fields[i]),
    JSON.stringify(idx.fields),
  );
  for (const row of idx.servers) {
    rule("I1 row width", row.length === n, row[0]);
    if (n >= 6) rule("I1 registry is true or false", typeof row[5] === "boolean", row[0]);
    if (n === 7) rule("I1 aliases are strings", Array.isArray(row[6]) && row[6].every(str), row[0]);
  }
}
const byName = new Map();
for (const e of rows) {
  const { name: n, score: s, passed: p, total: t } = e;
  rule("I2 unique names", !byName.has(n), n);
  byName.set(n, e);
  let ok = true;
  try {
    namePath(n);
  } catch {
    ok = false;
  }
  rule("I3 name is a safe path", ok, n);
  rule("I4 score is null or an integer 0-100", s === null || (Number.isInteger(s) && s >= 0 && s <= 100), `${n} ${s}`);
  rule("I5 passed and total are whole numbers, passed <= total", nat(p) && nat(t) && p <= t, `${n} ${p}/${t}`);
}
const names = [...byName.keys()];
const sample = local ? names : names.filter((_, i) => i % Math.max(1, Math.floor(names.length / 200)) === 0);
let checked = 0;
for (const n of sample) {
  const r = await get(`api/${namePath(n)}.json`);
  if (!r && partial) continue;
  if (!r || typeof r !== "object") {
    rule("I6 every index entry has a readable JSON report", false, n);
    continue;
  }
  checked++;
  const row = byName.get(n);
  rule(
    "R0 report has name, score, passed, total and status",
    str(r.name) && own(r, "score") && nat(r.passed) && nat(r.total) && r.status && typeof r.status === "object",
    n,
  );
  rule("R1 JSON name matches", r.name === n, n);
  rule(
    "R2 index score, passed and total match the report",
    row.score === r.score && row.passed === r.passed && row.total === r.total,
    `${n} ${row.score} ${row.passed}/${row.total} vs ${r.score} ${r.passed}/${r.total}`,
  );
  rule("R3 score null <=> tier null", (r.score === null) === (r.tier == null), `${n} ${r.score} ${r.tier}`);
  rule(
    "R3b a score needs 80% coverage",
    r.score === null || (typeof r.coverage === "number" && r.coverage >= 0.8 && r.coverage <= 1),
    `${n} coverage ${r.coverage}`,
  );
  if (r.tier != null) {
    const range = own(TIERS, r.tier) ? TIERS[r.tier] : null;
    rule(
      "R4 tier is known and matches the score range",
      !!range && r.score >= range[0] && r.score <= range[1],
      `${n} ${r.score} ${r.tier}`,
    );
  }
  rule("R6 100 only with nothing pending", r.score !== 100 || !r.pending, `${n} pending ${r.pending}`);
  for (const [k, v] of Object.entries(r.status ?? {}))
    rule("R7 status ids are the 12 known checks, values are text", own(LABELS, k) && str(v), `${n} ${k}`);
  for (const [k, v] of Object.entries(r.evidence ?? {}))
    rule(
      "R8 evidence is null, text or {en,zh} text",
      v === null ||
        str(v) ||
        (v && typeof v === "object" && (str(v.en) || str(v.zh)) && Object.values(v).every((x) => x == null || str(x))),
      `${n} ${k}`,
    );
  for (const t of r.tips ?? [])
    rule(
      "R9 tips have a positive gain, en and zh",
      Number.isFinite(t.gain) && t.gain > 0 && str(t.en) && t.en && str(t.zh) && t.zh,
      n,
    );
  if (r.card)
    for (const l of ["en", "zh"]) {
      let ok = false;
      try {
        const u = new URL(r.card[l]);
        ok = u.protocol === "https:" && !!u.searchParams.get("v") && (local || u.origin === new URL(base).origin);
      } catch {}
      rule("R10 card URLs are https, same site, with a version", ok, `${n} ${l} ${r.card[l]}`);
    }
  if (r.early_claim) rule("R11 early claim implies claim", r.claim === true, n);
}
const early = await get("api/early.json");
if (early) {
  const { limit: L, awarded_total: A, active_total: act, remaining: R, full: F } = early,
    j = JSON.stringify({ L, A, act, R, F });
  rule("E0 counts are whole numbers, limit > 0", Number.isInteger(L) && L > 0 && nat(A) && nat(act) && nat(R), j);
  rule("E1 active <= awarded <= limit", act <= A && A <= L, j);
  rule("E2 full <=> awarded >= limit", F === A >= L, j);
  rule("E3 remaining = limit - awarded", R === L - A, j);
} else rule("E4 early.json exists (--launch)", !launch, `${base}/api/early.json`);
rule("C1 at least one server JSON was checked", checked > 0, `0 of ${sample.length} found`);
if (local && !partial)
  rule("C2 every indexed server was checked (local)", checked === names.length, `${checked} of ${names.length}`);
const lower = new Map();
for (const n of names) lower.set(n.toLowerCase(), (lower.get(n.toLowerCase()) ?? 0) + 1);
const caseDupes = [...lower.values()].filter((v) => v > 1).length;
console.log(
  `index: ${rows.length} servers; server JSON checked: ${checked}; early.json: ${early ? "yes" : "no"}; names that differ only by case: ${caseDupes} pairs (handled: exact spelling wins)`,
);
if (fails.length) {
  console.log(`${fails.length} counterexamples:`);
  for (const f of fails.slice(0, 50)) console.log("  " + f);
  process.exit(1);
}
console.log("all assumptions hold");
