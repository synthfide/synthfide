// Points out code this change copied from somewhere else in the repository. It only warns.
// 指出这次改动从仓库别处复制来的代码，只提醒，不拦。
//
//   node tools/lint/duplicates.mjs [BASE]    # BASE: the commit to compare with, HEAD^1 by default / 和哪个版本比，默认 HEAD^1
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const ROOT = here("../..");
const ENOUGH = 5; // lines of a copy written by this change

export const touched = ({ name, start, end }, added) => {
  let n = 0;
  for (let line = start; line <= end; line++) if (added.get(name)?.has(line)) n++;
  return n >= ENOUGH;
};

/** {file: the numbers of the lines this change added} */
export function addedLines(base, cwd = ROOT) {
  const plain = ["-c", "core.quotePath=false", "diff", "-U0", "--no-ext-diff", "--no-color", "--dst-prefix=b/"];
  const diff = execFileSync("git", [...plain, base], {
    cwd,
    encoding: "utf8",
    maxBuffer: 1e9,
  });
  const added = new Map();
  let file;
  for (const line of diff.split("\n")) {
    if (line.startsWith("+++ ")) file = line.slice(6).replace(/\t$/, "");
    const at = /^@@ -\S+ \+(\d+)(?:,(\d+))? @@/.exec(line);
    if (!at) continue;
    if (!added.has(file)) added.set(file, new Set());
    for (let i = 0; i < Number(at[2] ?? 1); i++) added.get(file).add(Number(at[1]) + i);
  }
  return added;
}

function copies() {
  const out = mkdtempSync(join(tmpdir(), "copies-"));
  try {
    const bin = here("node_modules/jscpd/bin/jscpd");
    const args = [bin, "--config", here("jscpd.json"), "--reporters", "json", "--output", out, "--silent", "."];
    execFileSync(process.execPath, args, { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] });
    return JSON.parse(readFileSync(join(out, "jscpd-report.json"), "utf8")).duplicates;
  } finally {
    rmSync(out, { recursive: true });
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const added = addedLines(process.argv[2] ?? "HEAD^1");
  const side = (f) => ({ name: relative(ROOT, join(ROOT, f.name)).replaceAll("\\", "/"), start: f.start, end: f.end });
  let found = 0;
  for (const copy of copies()) {
    const [a, b] = [side(copy.firstFile), side(copy.secondFile)];
    const [mine, other] = touched(a, added) ? [a, b] : [b, a];
    if (!touched(mine, added)) continue;
    found++;
    const text = `${copy.lines} lines are the same as ${other.name}:${other.start}. Use that one instead of a copy: move it to a shared place and import it. / 有 ${copy.lines} 行和 ${other.name}:${other.start} 相同，请把它放到共用的地方再引用，不要再复制一份。`;
    console.log(
      process.env.GITHUB_ACTIONS
        ? `::warning file=${mine.name},line=${mine.start},endLine=${mine.end}::${text}`
        : `${mine.name}:${mine.start}: ${text}`,
    );
  }
  console.log(`${found} new copies / 新增重复 ${found} 处`);
}
