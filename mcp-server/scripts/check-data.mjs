// Checks the assumptions this package makes about the published score data.
// Usage: node scripts/check-data.mjs [base URL or local folder]   (default https://synthfide.com/mcp)
// 核对本包对公开数据的全部假设；可以指向线上地址或本地构建目录。
import { readFile } from "node:fs/promises";
import { LABELS, namePath } from "../dist/data.js";

const base = (process.argv[2] ?? "https://synthfide.com/mcp").replace(/\/+$/, "");
const local = !/^https?:/.test(base);
const get = async (p) => local ? JSON.parse(await readFile(`${base}/${p}`, "utf8")).valueOf() : (await fetch(`${base}/${p}`)).json().catch(() => null);
const exists = async (p) => { try { return local ? !!(await readFile(`${base}/${p}`)) : (await fetch(`${base}/${p}`, { method: "HEAD" })).ok; } catch { return false; } };
const TIERS = { platinum: [98, 100], gold: [90, 97], silver: [80, 89], bronze: [60, 79], starter: [0, 59], diamond: [100, 100] };
const fails = [];
const rule = (id, ok, detail) => { if (!ok) fails.push(`${id}: ${detail}`); };

let idx;
try { idx = await get("api/index.json"); } catch (e) { idx = null; }
if (!idx || !(Array.isArray(idx) || Array.isArray(idx.servers))) {
  console.error(`index: cannot read ${base}/api/index.json`);
  console.error("FAIL I0 index.json is readable");
  process.exit(1);
}
const rows = Array.isArray(idx) ? idx.map((e) => [e.name, e.title, e.score, e.passed, e.total]) : idx.servers;
rule("I1 index fields", Array.isArray(idx) || JSON.stringify(idx.fields) === JSON.stringify(["name", "title", "score", "passed", "total"]), JSON.stringify(idx.fields));
const names = new Set();
const byName = new Map(rows.map((x) => [x[0], x]));
for (const [n, , s, p, t] of rows) {
  rule("I2 unique names", !names.has(n), n); names.add(n);
  let ok = true; try { namePath(n); } catch { ok = false; } rule("I3 name is a safe path", ok, n);
  rule("I4 score is null or 0-100 integer", s === null || (Number.isInteger(s) && s >= 0 && s <= 100), `${n} ${s}`);
  rule("I5 passed <= total", p <= t, `${n} ${p}/${t}`);
}
const sample = local ? [...names].filter((n) => true) : [...names].filter((_, i) => i % Math.max(1, Math.floor(names.size / 200)) === 0);
let checked = 0;
for (const n of sample) {
  if (!(await exists(`api/${n}.json`))) { if (!local) rule("I6 every index entry has a JSON file", false, n); continue; }
  const r = await get(`api/${n}.json`); checked++;
  const row = byName.get(n);
  rule("R1 JSON name matches", r.name === n, n);
  rule("R2 index score matches JSON", row[2] === r.score, `${n} ${row[2]} vs ${r.score}`);
  rule("R3 score null <=> tier null", (r.score === null) === (r.tier == null), `${n} ${r.score} ${r.tier}`);
  if (r.tier) rule("R4 tier matches score range", r.score >= TIERS[r.tier][0] && r.score <= TIERS[r.tier][1], `${n} ${r.score} ${r.tier}`);
  rule("R5 diamond only at 100", r.tier !== "diamond" || r.score === 100, n);
  rule("R6 100 only with nothing pending", r.score !== 100 || !r.pending, `${n} pending ${r.pending}`);
  for (const k of Object.keys(r.status ?? {})) rule("R7 status ids are the 12 known checks", k in LABELS, `${n} ${k}`);
  for (const [k, v] of Object.entries(r.evidence ?? {})) rule("R8 evidence is null, string or {en,zh}", v === null || typeof v === "string" || (typeof v === "object" && ("en" in v || "zh" in v)), `${n} ${k}`);
  for (const t of r.tips ?? []) rule("R9 tips have gain, en and zh", Number.isFinite(t.gain) && t.en && t.zh, n);
  if (r.card) { rule("R10 card has en and zh with a version", /\?v=/.test(r.card.en) && /\?v=/.test(r.card.zh), n); }
  if (r.early_claim) rule("R11 early claim implies claim", r.claim === true, n);
}
const early = await get("api/early.json").catch(() => null);
if (early) {
  rule("E1 awarded >= active", early.awarded_total >= early.active_total, JSON.stringify(early));
  rule("E2 full <=> awarded >= limit", early.full === early.awarded_total >= early.limit, JSON.stringify(early));
  rule("E3 remaining = limit - awarded", early.remaining === early.limit - early.awarded_total, JSON.stringify(early));
}
rule("C1 at least one server JSON was checked", checked > 0, `0 of ${sample.length} found`);
const lower = new Map(); for (const n of names) lower.set(n.toLowerCase(), (lower.get(n.toLowerCase()) ?? 0) + 1);
const caseDupes = [...lower.values()].filter((v) => v > 1).length;
console.log(`index: ${rows.length} servers; server JSON checked: ${checked}; early.json: ${early ? "yes" : "no"}; names that differ only by case: ${caseDupes} pairs (handled: exact spelling wins)`);
if (fails.length) { console.log(`${fails.length} counterexamples:`); for (const f of fails.slice(0, 50)) console.log("  " + f); process.exit(1); }
console.log("all assumptions hold");
