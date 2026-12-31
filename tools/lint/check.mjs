// The Lint check: every problem that is not one of the older places in known.json fails.
// An older place is known by its own code, so a new problem never takes its room, and once it is changed it has to be
// put right. / Lint 检查：除 known.json 里的旧位置外，有问题就不通过。旧位置按代码内容识别，新问题不能顶替；改到它时要一起改好。
//
//   node tools/lint/check.mjs           # check / 检查
//   node tools/lint/check.mjs --write   # drop places that are gone; never adds one / 去掉已不存在的旧位置，不会新增
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { posix, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { ESLint } from "eslint";
import { compare } from "./compare.mjs";
import { map } from "./map.mjs";
import { addsTags, isFile, published, tags, unused } from "./page-code.mjs";
import { grown, lower } from "./sizes.mjs";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const ROOT = here("../..");
const KNOWN = [here("known.json")];
// Files laid into this repository for a test bring a list of their own. / 测试时放进来的文件自带一份清单。
const LAID = here("../../mcp-server/known-lint.json");
if (existsSync(LAID)) KNOWN.push(LAID);
const SIZES = [here("large-files.json"), here("../../mcp-server/large-files.json")].filter(
  (f, i) => !i || existsSync(f),
);
const size = (f) => statSync(ROOT + f).size;
const tracked = () =>
  execFileSync("git", ["ls-files", "-z"], { cwd: ROOT, encoding: "utf8", maxBuffer: 1e8 })
    .split("\0")
    .filter((f) => f && isFile(ROOT + f)); // a deleted file is still listed until it is staged
const read = (f) => JSON.parse(readFileSync(f, "utf8"));
const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

/** Files that can load a style or script. */
export const loads = (file) => /\.(html|css|[cm]?[jt]s|[jt]sx|py|ya?ml)$/.test(file) && !file.startsWith("tools/lint/");

/**
 * Lines that load a file kept only for pages opened before the new look (retired.json). A path counts from the file that
 * names it ("./records.js" in assets/) or by its folder and name ("../../assets/site.css" in a page template). A name
 * alone counts when quoted, unless other files share it ("shared"). In scripts "./x.js" is only the file next to it.
 */
export function retired(file, text, list) {
  const script = /\.([cm]?[jt]s|[jt]sx)$/.test(file);
  return text.split("\n").flatMap((line, i) => {
    const joined = line.replace(/(?<!\.\w+)(["'`])\s*[,/]\s*["'`]/g, "/"); // join("assets", "site.css"), ROOT / "assets" / "site.css"
    const refs = [...joined.matchAll(/(.?)((?:[\w@.~-]*\/)*[\w@-][\w@.-]*\.(?:css|js))(?![\w-]|\.\w)/g)];
    const names = ([, before, ref], { paths, shared }) => {
      const rest = ref.replace(/^(\.{1,2}\/)+/, "");
      const path = ref.startsWith("/") ? posix.normalize(ref).slice(1) : posix.join(posix.dirname(file), ref);
      if (!ref.startsWith("//") && paths.includes(path)) return true; // "//" starts with a host
      if (rest.includes("/")) return paths.some((p) => `/${rest}`.endsWith(`/${p}`));
      return (
        !shared && /["'`=(]/.test(before) && !(script && ref !== rest) && paths.some((p) => p.endsWith(`/${rest}`))
      );
    };
    return list
      .filter((old) => refs.some((ref) => names(ref, old)))
      .map((old) => ({
        file,
        line: i + 1,
        key: createHash("sha256").update(`${old.name} ${line.trim()}`).digest("hex").slice(0, 12),
        message: `${old.name} is retired and kept only for pages opened earlier. Use ${old.use}. / 这个文件已作废，只为早先打开的页面保留，请改用 ${old.use}。`,
      }));
  });
}

async function find() {
  const problems = [];
  const list = JSON.parse(readFileSync(here("retired.json"), "utf8"));
  const files = tracked();
  for (const file of files) if (loads(file)) problems.push(...retired(file, readFileSync(ROOT + file, "utf8"), list));
  problems.push(...published(files), ...unused(files, (f) => readFileSync(ROOT + f, "utf8")));
  for (const file of files)
    if (addsTags(file) || /^mcp-server\/(rooms|owner)\/page\/.*\.html$/.test(file))
      problems.push(...tags(file, readFileSync(ROOT + file, "utf8"), { exists: (f) => isFile(ROOT + f) }));
  problems.push(...grown(files, size, Object.assign({}, ...SIZES.map(read))));
  const maps = ["docs/map.md", "mcp-server/map.md"].filter((f, i) => !i || files.includes(f));
  problems.push(...map(Object.fromEntries(maps.map((f) => [f, readFileSync(ROOT + f, "utf8")])), files));
  const eslint = new ESLint({ overrideConfigFile: here("eslint.config.mjs"), cwd: ROOT });
  for (const { filePath, messages, source } of await eslint.lintFiles(["."])) {
    const file = relative(ROOT, filePath).replaceAll("\\", "/");
    const lines = messages.length ? (source ?? readFileSync(filePath, "utf8")).split("\n") : [];
    for (const m of messages) {
      const text = `${m.message} ${lines[m.line - 1]?.trim()}`;
      const key =
        / \[([0-9a-f]{12})\]$/.exec(m.message)?.[1] ?? createHash("sha256").update(text).digest("hex").slice(0, 12);
      problems.push({ file, line: m.line, key, message: m.message });
    }
  }
  const out = execFileSync(python, [here("handled_errors.py")], { cwd: ROOT, encoding: "utf8" });
  for (const line of out.split("\n").filter(Boolean))
    problems.push({
      ...JSON.parse(line),
      message:
        "This error disappears silently. Log it (without personal data), raise it, or say why it is safe: # ignore: reason",
    });
  return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const lists = KNOWN.map(read);
  const { fresh, still } = compare(await find(), Object.assign({}, ...lists));
  for (const p of fresh) console.log(`${p.file}:${p.line}: ${p.message}`);
  if (process.argv.includes("--write")) {
    for (const f of SIZES) writeFileSync(f, JSON.stringify(lower(tracked(), size, read(f)), null, 1) + "\n");
    KNOWN.forEach((f, i) => {
      const left = Object.fromEntries(Object.entries(still).filter(([file]) => file in lists[i]));
      writeFileSync(f, JSON.stringify(left, null, 1) + "\n");
    });
  }
  const older = Object.values(still).flat().length;
  console.log(`${fresh.length} new, ${older} older places / 新增 ${fresh.length} 处，旧的 ${older} 处`);
  process.exitCode = fresh.length ? 1 : 0;
}
