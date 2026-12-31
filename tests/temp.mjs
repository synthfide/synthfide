import { mkdtempSync, realpathSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { isAbsolute, join, relative, sep } from "node:path";

const workspace = realpathSync(new URL("../", import.meta.url));

export function tempDir(prefix) {
  const fallback = process.platform === "win32" ? join(homedir(), "AppData", "Local", "Temp") : "/tmp";
  for (const base of [tmpdir(), fallback]) {
    let path;
    try {
      path = realpathSync(base);
    } catch {
      continue;
    }
    const rel = relative(workspace, path);
    if (isAbsolute(rel) || rel === ".." || rel.startsWith(".." + sep)) return mkdtempSync(join(path, prefix));
  }
  throw Error("Choose a temporary folder outside the project. / 请将临时目录设在项目外。");
}

export function removeTemp(dir) {
  rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
}
