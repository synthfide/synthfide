// Types of the page scripts and the Python code. It only reports: places already there are listed in known-types.json,
// a new one is pointed out next to the change. / 页面脚本和 Python 的类型检查，只报告：已有的列在 known-types.json，新增的标在改动旁边。
//
//   node tools/lint/types.mjs           # what is new / 看新增的
//   node tools/lint/types.mjs --write   # list what is there now, after reading what is new / 看过新增的之后，更新清单
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { posix } from "node:path";
import { compare } from "./compare.mjs";

const here = (f) => fileURLToPath(new URL(f, import.meta.url));
const ROOT = here("../../");
const KNOWN = here("known-types.json");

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

const TSC =
  "--noEmit --allowJs --checkJs --strict false --skipLibCheck --target ES2022 --lib ES2023,DOM,DOM.Iterable --module ESNext --moduleResolution bundler --moduleDetection legacy --pretty false";
const MYPY =
  "--check-untyped-defs --explicit-package-bases --namespace-packages --no-site-packages --ignore-missing-imports --python-version 3.12 --platform linux --disable-error-code var-annotated --exclude (^|/)(tests/|test_) --cache-dir /dev/null --no-error-summary --no-pretty --hide-error-context";

// A page script finds its elements with querySelector, whose result is any Element: not a mistake in the script.
const ELEMENT =
  /does not exist on type '(HTML)?Element( \| \{\})?'|does not exist on type '(EventTarget|Event|Node|ParentNode)'/;

export function parse(out, folder, source) {
  const found = [];
  for (const line of out.split("\n")) {
    const at = /^(.+?)(?:\((\d+),\d+\)|:(\d+)): error:? (.+)$/.exec(line);
    if (!at || ELEMENT.test(at[4])) continue;
    const file = posix.join(folder, at[1].replaceAll("\\", "/"));
    const number = Number(at[2] ?? at[3]);
    const text = `${at[4]} ${source(file).split("\n")[number - 1]?.trim()}`;
    found.push({
      file,
      line: number,
      key: createHash("sha256").update(text).digest("hex").slice(0, 12),
      message: at[4],
    });
  }
  return found;
}

/** Runs one checker. 0 and 1 are its answers; anything else means it did not check. */
const run = (command, args, folder) =>
  new Promise((done, fail) => {
    const child = spawn(command, args, { cwd: ROOT + folder, stdio: ["ignore", "pipe", "pipe"] });
    let [out, err] = ["", ""];
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (err += d));
    child.on("error", fail);
    child.on("close", (code) =>
      code === 0 || (out.includes(": error") && code <= 2 && !err.trim())
        ? done(out)
        : fail(new Error(`${command} ${folder}: ${code}\n${err || out}`)),
    );
  });

async function find() {
  const read = new Map();
  const source = (file) => read.get(file) ?? read.set(file, readFileSync(ROOT + file, "utf8")).get(file);
  const tsc = here("node_modules/typescript/bin/tsc");
  const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
  const runs = [
    ...SCRIPTS.map((files) => [process.execPath, [tsc, ...TSC.split(" "), "tools/lint/web.d.ts", ...files], "."]),
    ...PYTHON.map((folder) => [python, ["-m", "mypy", ...MYPY.split(" "), "."], folder]),
  ];
  return (await Promise.all(runs.map(async (r) => parse(await run(...r), r[2], source)))).flat();
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const problems = await find();
  const { fresh, still } = compare(problems, JSON.parse(readFileSync(KNOWN, "utf8")));
  for (const p of fresh)
    console.log(
      process.env.GITHUB_ACTIONS
        ? `::warning file=${p.file},line=${p.line}::${p.message}`
        : `${p.file}:${p.line}: ${p.message}`,
    );
  if (process.argv.includes("--write")) {
    const all = {};
    for (const p of problems) (all[p.file] ??= []).push(p.key);
    writeFileSync(KNOWN, JSON.stringify(all, null, 1) + "\n");
  }
  console.log(
    `types: ${fresh.length} new, ${Object.values(still).flat().length} older / 类型：新增 ${fresh.length} 处，旧的 ${Object.values(still).flat().length} 处`,
  );
}
