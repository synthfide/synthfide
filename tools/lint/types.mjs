// Types of the page scripts and the Python code. It only reports: places already there are listed in known-types.json,
// a new one is pointed out next to the change. / 页面脚本和 Python 的类型检查，只报告：已有的列在 known-types.json，新增的标在改动旁边。
//
//   node tools/lint/types.mjs           # what is new / 看新增的
//   node tools/lint/types.mjs --write   # list what is there now, after reading what is new / 看过新增的之后，更新清单
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { posix } from "node:path";
import { compare } from "./compare.mjs";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const ROOT = here("../../");
const KNOWN = [here("known-types.json")];
// Files laid into this repository for a test bring a list of their own. / 测试时放进来的文件自带一份清单。
const LAID = here("../../mcp-server/known-types.json");
const laid = existsSync(LAID);
if (laid) KNOWN.push(LAID);

// Page scripts, one list for each set that shares one page's global names.
const SCRIPTS = [
  ["site/gallery.js", "site/planets.js", "site/portraits.js"],
  ["mcp-score/static/dawn.js"],
  ["assets/search.js"],
  ["assets/instant.v1.js"],
  ["assets/records-dawn.js"],
];
// Python folders, each run from inside, the way its scripts import each other.
const PYTHON = ["mcp-score", "agents", "deploy/cloudflare", "mcp-server/scripts", "site", "tools/lint"];
if (laid) PYTHON.push("mcp-server/keys");
// The laid server code, as strict as mcp-server/src. It needs npm ci in mcp-server. / 放进来的服务器代码，和 mcp-server/src 一样严格。
const SERVER =
  "--noEmit --strict --skipLibCheck --allowJs --esModuleInterop --target ES2022 --module NodeNext --moduleResolution NodeNext --types node --pretty false";

const TSC =
  "--noEmit --allowJs --checkJs --strict false --skipLibCheck --target ES2022 --lib ES2023,DOM,DOM.Iterable --module ESNext --moduleResolution bundler --moduleDetection legacy --pretty false";
const MYPY =
  "--check-untyped-defs --explicit-package-bases --namespace-packages --no-site-packages --ignore-missing-imports --python-version 3.12 --platform linux --disable-error-code var-annotated --exclude (^|/)(tests/|test_) --cache-dir /dev/null --no-error-summary --no-pretty --hide-error-context";

// A page script finds its elements with querySelector, whose result is any Element: not a mistake in the script.
const ELEMENT =
  /does not exist on type '(HTML)?Element( \| \{\})?'|does not exist on type '(EventTarget|Event|Node|ParentNode)'/;

/** One place per finding, with its indented lines and notes, which say what exactly is wrong. A line that names no place (a missing
 *  file, a setting that is refused) means the checker did not check everything, so it is an error here. */
export function parse(out, folder, source) {
  const found = [];
  for (const line of out.split(/\r?\n/).filter((l) => l.trim())) {
    if (/^\s/.test(line) && found.length) {
      found.at(-1).message += ` ${line.trim()}`;
      continue;
    }
    const at = /^(.+?)(?:\((\d+),\d+\)|:(\d+)): (error|note):? (.+)$/.exec(line);
    if (!at) throw new Error(`${folder}: ${line}`);
    if (at[4] === "error")
      found.push({
        file: posix.join(folder, at[1].replaceAll("\\", "/")),
        line: Number(at[2] ?? at[3]),
        message: at[5],
      });
    else if (found.length) found.at(-1).message += ` ${at[5]}`;
  }
  return found
    .filter((p) => !ELEMENT.test(p.message))
    .map((p) => {
      const text = `${p.message} ${source(p.file).split("\n")[p.line - 1]?.trim()}`;
      return { ...p, key: createHash("sha256").update(text).digest("hex").slice(0, 12) };
    });
}

/** Runs one checker. "found" are the exit codes that mean it checked and found something; any other end is an error. */
export const run = (command, args, folder, found) =>
  new Promise((done, fail) => {
    const child = spawn(command, args, { cwd: ROOT + folder, stdio: ["ignore", "pipe", "pipe"] });
    let [out, err] = ["", ""];
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (err += d));
    child.on("error", fail);
    child.on("close", (code, signal) =>
      code === 0 || (found.includes(code) && out.trim() && !err.trim())
        ? done(out)
        : fail(new Error(`${command} ${folder}: ${signal ?? code}\n${err || out}`)),
    );
  });

/** The .ts files in the laid folders, seen from mcp-server/. */
const serverFiles = () =>
  ["keys", "rooms"].flatMap((folder) =>
    readdirSync(`${ROOT}mcp-server/${folder}`, { recursive: true })
      .filter((f) => f.endsWith(".ts"))
      .map((f) => `${folder}/${f}`),
  );

async function find() {
  const read = new Map();
  const source = (file) => read.get(file) ?? read.set(file, readFileSync(ROOT + file, "utf8")).get(file);
  const tsc = here("node_modules/typescript/bin/tsc");
  const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
  const runs = [
    ...SCRIPTS.map((files) => [
      process.execPath,
      [tsc, ...TSC.split(" "), "tools/lint/web.d.ts", ...files],
      ".",
      [1, 2],
    ]),
    ...(laid ? [[process.execPath, [tsc, ...SERVER.split(" "), ...serverFiles()], "mcp-server", [1, 2]]] : []),
    ...PYTHON.map((folder) => [python, ["-m", "mypy", ...MYPY.split(" "), "."], folder, [1]]),
  ];
  return (await Promise.all(runs.map(async (r) => parse(await run(...r), r[2], source)))).flat();
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const problems = await find();
  const { fresh, still } = compare(
    problems,
    Object.assign({}, ...KNOWN.map((f) => JSON.parse(readFileSync(f, "utf8")))),
  );
  for (const p of fresh)
    console.log(
      process.env.GITHUB_ACTIONS
        ? `::warning file=${p.file},line=${p.line}::${p.message}`
        : `${p.file}:${p.line}: ${p.message}`,
    );
  if (process.argv.includes("--write")) {
    const all = {};
    for (const p of problems) (all[p.file] ??= []).push(p.key);
    const ours = (file) => !/^mcp-server\/(keys|rooms)\//.test(file);
    for (const f of KNOWN) {
      const list = Object.fromEntries(Object.entries(all).filter(([file]) => ours(file) === (f !== LAID)));
      writeFileSync(f, JSON.stringify(list, null, 1) + "\n");
    }
  }
  console.log(
    `types: ${fresh.length} new, ${Object.values(still).flat().length} older / 类型：新增 ${fresh.length} 处，旧的 ${Object.values(still).flat().length} 处`,
  );
}
