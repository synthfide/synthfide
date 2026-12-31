import { spawnSync } from "node:child_process";
import { readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { removeTemp, tempDir } from "../../tests/temp.mjs";

const root = tempDir("sf-tests-");
try {
  const args = process.argv.slice(2);
  const release = args[0] === "--release";
  if (release) args.shift();
  const dist = join(root, "dist");
  const env = {
    ...process.env,
    TMPDIR: root,
    TMP: root,
    TEMP: root,
    NODE_DISABLE_COMPILE_CACHE: "1",
    npm_config_cache: join(root, "npm-cache"),
    npm_config_logs_max: "0",
    SF_TEST_DIST: pathToFileURL(dist + "/").href,
    SF_TEST_RELEASE: release ? "1" : "0",
  };
  function run(script, ...args) {
    const result = spawnSync(process.execPath, [script, ...args], { stdio: "inherit", env });
    if (result.error) throw result.error;
    return result.status ?? 1;
  }

  // Exercise the freshly compiled commands without replacing a local build.
  const { name, version, type, bin, main, files } = JSON.parse(readFileSync("package.json", "utf8"));
  writeFileSync(join(root, "package.json"), JSON.stringify({ name, version, type, bin, main, files }));
  symlinkSync(resolve("node_modules"), join(root, "node_modules"), "junction");
  process.exitCode =
    run("node_modules/typescript/bin/tsc", "-p", "tsconfig.json", "--outDir", dist) ||
    run("node_modules/vitest/vitest.mjs", "run", "--configLoader", "native", ...args);
} finally {
  removeTemp(root);
}
