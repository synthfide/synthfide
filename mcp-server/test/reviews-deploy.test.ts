// Runs the deploy workflow's reviews block in bash against a fake Cloudflare API, deploy after deploy.
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const WF = readFileSync(new URL("../../.github/workflows/mcp-worker.yml", import.meta.url), "utf8");
const lines = WF.split("\n");
const from = lines.findIndex((l) => l.includes("# people's reviews (D1)"));
const to = lines.findIndex((l, i) => i > from && l.includes("npx --yes wrangler@4 deploy"));
const BLOCK = lines.slice(from, to).map((l) => l.replace(/^ {10}/, "")).join("\n");

// state files: db (reviews database uuid, if it exists), posts (count of database creations)
const CURL = `#!/bin/bash
S="$FAKE"; url="\${@: -1}"; method=GET
for ((i=1;i<=$#;i++)); do n=$((i+1)); [ "\${!i}" = "-X" ] && method="\${!n}"; done
case "$url" in
  *d1/database\\?name=synthfide-reviews) [ -f "$S/db" ] && echo "{\\"result\\":[{\\"name\\":\\"synthfide-reviews\\",\\"uuid\\":\\"$(cat "$S/db")\\"}]}" || echo '{"result":[]}';;
  */d1/database) [ "$method" = POST ] && { echo "uuid-$(date +%s%N)" > "$S/db"; echo x >> "$S/posts"; echo '{}'; };;
  *) exit 22;;
esac
`;

function setup() {
  const root = mkdtempSync(join(tmpdir(), "rvdeploy-"));
  const S = join(root, "state"), bin = join(root, "bin"), work = join(root, "a", "b");
  for (const d of [S, bin, work, join(root, "deploy", "cloudflare")]) mkdirSync(d, { recursive: true });
  // the workflow runs from mcp-server/worker, so ../../deploy is root/deploy here
  writeFileSync(join(root, "deploy", "cloudflare", "d1_schema.py"), "");
  writeFileSync(join(bin, "curl"), CURL); chmodSync(join(bin, "curl"), 0o755);
  return { S, bin, work };
}
// one deploy; returns whether wrangler.toml got the REVIEWS binding
function deploy(t: ReturnType<typeof setup>, opts: { paused?: boolean; make?: boolean } = {}) {
  writeFileSync(join(t.work, "wrangler.toml"), opts.paused ? '[vars]\nREVIEWS_PAUSED = "1"\n' : "[vars]\n");
  execFileSync("bash", ["-c", `set -o pipefail\n${BLOCK}`], { cwd: t.work, env: { PATH: `${t.bin}:${process.env.PATH}`, FAKE: t.S,
    MAKE_REVIEWS_DB: opts.make ? "true" : "false", CLOUDFLARE_API_TOKEN: "t", CLOUDFLARE_ACCOUNT_ID: "acc", api: "https://cf/kv", d1: "https://cf/d1/database", id: "kv1" }, stdio: "pipe" });
  return readFileSync(join(t.work, "wrangler.toml"), "utf8").includes('binding = "REVIEWS"');
}
const posts = (t: ReturnType<typeof setup>) => existsSync(join(t.S, "posts")) ? readFileSync(join(t.S, "posts"), "utf8").trim().split("\n").length : 0;
const lose = (t: ReturnType<typeof setup>) => execFileSync("rm", ["-f", join(t.S, "db")]);

const pin = (t: ReturnType<typeof setup>, v?: string) => writeFileSync(join(t.work, "reviews-db-id"), (v ?? readFileSync(join(t.S, "db"), "utf8")) + "\n");
const db = (t: ReturnType<typeof setup>) => readFileSync(join(t.S, "db"), "utf8").trim();

describe("reviews database across deploys", () => {
  it("ordinary deploys never make it; the run started by hand makes it once; later deploys reuse it", () => {
    const t = setup();
    expect(deploy(t)).toBe(false);
    expect(posts(t)).toBe(0);
    expect(deploy(t, { make: true })).toBe(true);
    expect(deploy(t)).toBe(true);
    expect(deploy(t, { make: true })).toBe(true);
    expect(posts(t)).toBe(1);
  });
  it("once its id is saved, only that database is bound, and a lost one is never made again, even when asked to", () => {
    const t = setup();
    deploy(t, { make: true }); pin(t);
    expect(deploy(t)).toBe(true);
    lose(t);
    for (let i = 0; i < 3; i++) expect(deploy(t, { make: i > 0 })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("a database with the same name but another id is never used", () => {
    const t = setup();
    deploy(t, { make: true }); pin(t); const first = db(t);
    writeFileSync(join(t.S, "db"), "someone-else");
    expect(deploy(t)).toBe(false);
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(1);
    writeFileSync(join(t.S, "db"), first);
    expect(deploy(t)).toBe(true);
  });
  it("paused, lost, then unpaused and asked to make one: still nothing made", () => {
    const t = setup();
    deploy(t, { make: true }); pin(t);
    expect(deploy(t, { paused: true, make: true })).toBe(false);
    lose(t);
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("an empty id file binds nothing and makes nothing", () => {
    const t = setup();
    pin(t, " ");
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(0);
  });
  it("turned off: no binding and nothing made", () => {
    const t = setup();
    expect(deploy(t, { paused: true, make: true })).toBe(false);
    expect(posts(t)).toBe(0);
  });
});
