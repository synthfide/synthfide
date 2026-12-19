import { expect, it } from "vitest";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

it("check-data reads 5, 6 and 7 fields and checks both registry and aliases", () => {
  const dir = mkdtempSync(join(tmpdir(), "sf-index-"));
  try {
    const api = join(dir, "api");
    mkdirSync(join(api, "com.acme"), { recursive: true });
    const name = "com.acme/demo";
    writeFileSync(join(api, name + ".json"), JSON.stringify({ name, score: null, passed: 1, total: 3, status: {} }));
    function run(...extra: unknown[]) {
      const fields = ["name", "title", "score", "passed", "total", "registry", "aliases"].slice(0, 5 + extra.length);
      writeFileSync(join(api, "index.json"), JSON.stringify({ fields, servers: [[name, "Demo", null, 1, 3, ...extra]] }));
      return spawnSync(process.execPath, ["scripts/check-data.mjs", dir], { encoding: "utf8" });
    }
    for (const args of [[], [true], [false, []], [true, ["demo", "acme.com"]]]) {
      const result = run(...args);
      expect(result.status, result.stdout + result.stderr).toBe(0);
    }
    for (const args of [[1], ["true", []], [true, [null]], [true, "demo"]]) {
      const result = run(...args);
      expect(result.status).toBe(1);
      expect(result.stdout).toContain(typeof args[0] === "boolean" ? "I1 aliases" : "I1 registry");
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
