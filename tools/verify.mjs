// One command that runs the checks a pull request has to pass, apart from the ones in a real browser.
// 一条命令，跑完合并请求要过的检查（真实浏览器里的除外）。
//
//   node tools/verify.mjs                # this repository / 本仓库
//   node tools/verify.mjs lint types     # only these / 只跑这几项
//   node tools/verify.mjs --space DIR    # the space repository checked out in DIR / DIR 里的空间仓库
//
// The first run installs what the checks need: node_modules here, and Python packages in a folder of their own in the
// home folder. Python 3.12 is used; name another one with PYTHON. / 第一次运行会装好需要的东西。
import { execFileSync, spawn } from "node:child_process";
import { copyFileSync, existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { delimiter, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const windows = process.platform === "win32";
const HERE = resolve(fileURLToPath(new URL("..", import.meta.url)));
const VENV = join(homedir(), ".cache", "synthfide-verify");
const PYTHON = join(VENV, windows ? "Scripts/python.exe" : "bin/python");
const PACKAGES = ["ruff==0.17.8", "mypy==2.5.0", "-r", "agents/requirements.txt"];
const FOR_SCORES = "pillow fonttools brotli numpy rfc8785==0.1.4 jsonschema[format-nongpl]==4.26.0 cryptography==50.*";
const PRETTIER = "prettier@3.10.3";

const node = (...args) => [process.execPath, ...args];
const python = (...args) => [PYTHON, ...args];
/** npm and npx are scripts on Windows, which only a shell can start; node runs them the same way everywhere. */
const npm = (tool, ...args) =>
  windows ? node(join(dirname(process.execPath), "node_modules/npm/bin", `${tool}-cli.js`), ...args) : [tool, ...args];
const unittest = (folder, ...args) => python("-m", "unittest", "discover", "-s", folder, ...args);

const format = [[npm("npx", "--yes", PRETTIER, "--check", ".")], [python("-m", "ruff", "format", "--check", ".")]];
/** What each check runs, one after another: a command, and the folder it runs in. */
const CHECKS = {
  format,
  lint: [
    [node("--test", "tools/lint/*.test.mjs")],
    [node("tools/lint/check.mjs")],
    [python("-m", "ruff", "check", ".")],
  ],
  types: [[node("tools/lint/types.mjs")]],
  privacy: [[python("mcp-server/scripts/check_privacy.py")], [unittest("deploy/cloudflare")]],
  server: [[npm("npm", "test"), "mcp-server"]],
  site: [[node("--test", "tests/*.test.mjs")]],
  agents: [[unittest("tests"), "agents"]],
  scores: [[unittest("tests"), "mcp-score"]],
};
const SPACE = {
  format,
  lint: [[node("tools/lint/check.mjs")], [python("-m", "ruff", "check", "mcp-server")]],
  types: [[node("tools/lint/types.mjs")]],
  server: [
    [npm("npm", "test"), "mcp-server"],
    [unittest("keys", "-p", "test_*.py"), "mcp-server"],
  ],
  site: [[node("--test", "tests/owner-site.test.mjs")]],
};
/** These read the code and run side by side. Tests run one after another, because some of them measure time. */
const READING = ["format", "lint", "types", "privacy"];
/** Long ones, left out when nothing in the folder differs from main. */
const FOLDERS = { agents: "agents", scores: "mcp-score" };

const ENV = { ...process.env, PYTHON, PYTHONDONTWRITEBYTECODE: "1", PYTHONUTF8: "1" }; // old compiled files hide changes
// The scripts under test call bash and python3 by name. Windows has others under these names, so ours come first.
const git = windows && resolve(execFileSync("git", ["--exec-path"], { encoding: "utf8" }).trim(), "../../..");
const PATH = Object.keys(ENV).find((name) => name.toUpperCase() === "PATH") ?? "PATH";
ENV[PATH] = [dirname(PYTHON), git && join(git, "bin"), ENV[PATH], git && join(git, "usr/bin")]
  .filter(Boolean)
  .join(delimiter);
for (const name of Object.keys(ENV)) if (/^GIT_(DIR|WORK_TREE|INDEX_FILE|PREFIX)$/.test(name)) delete ENV[name];

const run = ([command, ...args], cwd) =>
  new Promise((done) => {
    const child = spawn(command, args, { cwd, env: ENV, stdio: ["ignore", "pipe", "pipe"] });
    const said = ["", ""]; // errors last: that is where Python's tests say what failed
    for (const [i, stream] of [child.stdout, child.stderr].entries())
      stream.setEncoding("utf8").on("data", (text) => (said[i] += text));
    child.on("error", (e) => done({ ok: false, out: e.message }));
    child.on("close", (code) => done({ ok: code === 0, out: said.join("") }));
  });
/** Something the checks need: without it nothing can be said about the code. */
const must = async (command, cwd) => {
  const { ok, out } = await run(command, cwd);
  if (!ok) throw new Error(`${command.join(" ")}\n${out}`);
  return out;
};

/** Runs one check and says how it went. What was printed is shown when it failed; new type hints are always shown. */
async function check(name, steps, root) {
  const began = Date.now();
  for (const [command, folder = "."] of steps) {
    const { ok, out } = await run(command, join(root, folder));
    if (!ok || (name === "types" && !/types: 0 new/.test(out)))
      console.log(`\n--- ${command.join(" ")}\n${out.trim().split("\n").slice(-60).join("\n")}\n`);
    if (!ok) {
      console.log(`✗ ${name}`);
      return false;
    }
  }
  console.log(`✓ ${name} (${Math.round((Date.now() - began) / 1000)} s)`);
  return true;
}

const install = (root, folder) =>
  must(npm("npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"), join(root, folder));

async function prepare(root, names) {
  if (!existsSync(PYTHON) || !existsSync(join(root, "mcp-server/node_modules")))
    console.log("Installing what the checks need. The first time takes a while / 正在安装需要的东西，第一次会久一点");
  if (!existsSync(PYTHON))
    await must([process.env.PYTHON || (windows ? "python" : "python3"), "-m", "venv", VENV], root);
  if (windows) copyFileSync(PYTHON, join(dirname(PYTHON), "python3.exe"));
  const packages = names.includes("scores") ? [...PACKAGES, ...FOR_SCORES.split(" ")] : PACKAGES;
  // All have ended before one that failed is reported, so nothing still writes when the folder is removed.
  const installs = await Promise.allSettled([
    must(python("-m", "pip", "install", "-q", ...packages), root),
    ...["mcp-server", "tools/lint"]
      .filter((folder) => !existsSync(join(root, folder, "node_modules")))
      .map((folder) => install(root, folder)),
  ]);
  for (const { reason } of installs) if (reason) throw reason;
}

/** Fills `root` with this repository's last commit and the files of the space repository in `from`. */
async function lay(from, root) {
  const loose = (await must(["git", "ls-files", "-o", "--exclude-standard"], from)).trim();
  if (loose) throw new Error(`Only files git knows are checked. git add these first / 请先 git add：\n${loose}`);
  await must(["git", "clone", "-q", HERE, "."], root);
  await must(["bash", "deploy/space.sh", "lay", from.replaceAll("\\", "/")], root);
  await must(["git", "add", "-f", "mcp-server", "tests"], root);
}

/** The space's tests may need server code that is not on main here yet; its test.yml names the commit. */
async function base(from, root) {
  const test = readFileSync(join(from, ".github/workflows/test.yml"), "utf8");
  const ref = /repository: synthfide\/synthfide\s+ref: ["']?([\w./-]+)/.exec(test)?.[1];
  if (!ref) return;
  await must(["git", "fetch", "-q", "https://github.com/synthfide/synthfide.git", ref], root);
  const list = async (...args) => (await must(["git", ...args], root)).split("\0").filter(Boolean);
  const laid = new Set(await list("diff", "--cached", "--name-only", "--diff-filter=A", "-z", "HEAD"));
  const both = (await list("ls-tree", "-r", "-z", "--name-only", "FETCH_HEAD")).filter((f) => laid.has(f));
  if (both.length) throw new Error(`In both repositories / 两个仓库里都有：${both.join(", ")}`);
  await must(["git", "checkout", "-q", "FETCH_HEAD", "--", "mcp-server", "tests"], root);
  await install(root, "mcp-server");
}

/** Whether a folder differs from main, new files included. When git cannot say, it does. */
async function changed(folder) {
  const [differs, fresh] = await Promise.all([
    run(["git", "diff", "--quiet", "origin/main", "--", folder], HERE),
    run(["git", "ls-files", "-o", "--exclude-standard", "--", folder], HERE),
  ]);
  return !differs.ok || !fresh.ok || fresh.out.trim() !== "";
}

async function verify(checks, asked, space, root) {
  const [names, skipped] = [[], []];
  for (const name of asked.length ? asked : Object.keys(checks))
    (asked.length || !FOLDERS[name] || (await changed(FOLDERS[name])) ? names : skipped).push(name);
  if (space) await lay(space, root);
  await prepare(root, names);
  const reading = names.filter((name) => READING.includes(name));
  const results = await Promise.all(reading.map((name) => check(name, checks[name], root)));
  const tests = names.filter((name) => !reading.includes(name));
  if (space && tests.length) await base(space, root);
  for (const name of tests) results.push(await check(name, checks[name], root));
  for (const name of skipped)
    console.log(`- ${name}: not run, ${FOLDERS[name]}/ is the same as main / 没跑，和 main 一样`);
  return results.every(Boolean);
}

const args = process.argv.slice(2);
const at = args.indexOf("--space");
const [, folder] = at >= 0 ? args.splice(at, 2) : [];
const space = folder && resolve(folder);
if (at >= 0 && !(space && existsSync(join(space, "mcp-server/rooms"))))
  throw new Error("--space needs the folder of the space repository / --space 后面要写空间仓库的文件夹");
const checks = space ? SPACE : CHECKS;
for (const name of args)
  if (!checks[name]) throw new Error(`No check "${name}". There are: ${Object.keys(checks).join(", ")}`);

const root = space ? mkdtempSync(join(tmpdir(), "verify-")) : HERE;
let passed = false;
try {
  passed = await verify(checks, args, space, root);
} finally {
  if (space) rmSync(root, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
console.log(passed ? "Everything that ran passed / 跑过的全部通过" : "Not ready / 还没通过");
if (!passed) process.exitCode = 1;
