// Runs the deploy workflow's reviews block in bash against a fake Cloudflare API, deploy after deploy.
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { testDir } from "./temp.js";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const WF = readFileSync(new URL("../../.github/workflows/mcp-worker.yml", import.meta.url), "utf8");
const lines = WF.split("\n");
const from = lines.findIndex((l) => l.includes("# people's reviews (D1)"));
const to = lines.findIndex(
  (l, i) => i > from && l.includes('"$GITHUB_WORKSPACE/deploy/cloudflare/clock/node_modules/.bin/wrangler" deploy'),
);
if (from < 0 || to <= from) throw Error("Expected the reviews block before deploy");
const BLOCK = lines
  .slice(from, to)
  .map((l) => l.replace(/^ {10}/, ""))
  .join("\n");

// state files: db (reviews database uuid, if it exists), posts (count of database creations),
// tip (main's latest commit), pinnedonmain (main's history has reviews-db-id), ghdown (GitHub API fails)
const CURL = `#!/bin/bash
S="$FAKE"; url="\${@: -1}"; method=GET
for ((i=1;i<=$#;i++)); do n=$((i+1)); [ "\${!i}" = "-X" ] && method="\${!n}"; done
case "$url" in
  *d1/database\\?name=synthfide-reviews) [ -f "$S/cfdown" ] && exit 22; [ -f "$S/db" ] && echo "{\\"result\\":[{\\"name\\":\\"synthfide-reviews\\",\\"uuid\\":\\"$(cat "$S/db")\\"}]}" || echo '{"result":[]}';;
  */d1/database) [ "$method" = POST ] && { echo "uuid-$(date +%s%N)" > "$S/db"; echo x >> "$S/posts"; echo '{}'; };;
  https://api.github.com/repos/o/r/commits/main) [ -f "$S/ghdown" ] && exit 22; echo "{\\"sha\\":\\"$(cat "$S/tip")\\"}";;
  https://api.github.com/repos/o/r/commits\\?sha=main*) [ -f "$S/ghdown" ] && exit 22; [ -f "$S/pinnedonmain" ] && echo '[{"sha":"a"}]' || echo '[]';;
  *) exit 22;;
esac
`;

function setup() {
  const root = testDir("rvdeploy-");
  const S = join(root, "state"),
    bin = join(root, "bin"),
    work = join(root, "a", "b");
  for (const d of [S, bin, work, join(root, "deploy", "cloudflare")]) mkdirSync(d, { recursive: true });
  // the workflow runs from mcp-server/worker, so ../../deploy is root/deploy here
  writeFileSync(join(root, "deploy", "cloudflare", "d1_schema.py"), "");
  writeFileSync(join(S, "tip"), "tip1");
  writeFileSync(join(bin, "curl"), CURL);
  chmodSync(join(bin, "curl"), 0o755);
  return { S, bin, work };
}
// one deploy; returns whether wrangler.toml got the REVIEWS binding
function deploy(t: ReturnType<typeof setup>, opts: { paused?: boolean; make?: boolean; sha?: string } = {}) {
  writeFileSync(join(t.work, "wrangler.toml"), opts.paused ? '[vars]\nREVIEWS_PAUSED = "1"\n' : "[vars]\n");
  execFileSync("bash", ["-eo", "pipefail", "-c", BLOCK], {
    cwd: t.work,
    env: {
      PATH: `${t.bin}:${process.env.PATH}`,
      FAKE: t.S,
      MAKE_REVIEWS_DB: opts.make ? "true" : "false",
      GITHUB_TOKEN: "g",
      GITHUB_REPOSITORY: "o/r",
      GITHUB_SHA: opts.sha ?? "tip1",
      CLOUDFLARE_API_TOKEN: "t",
      CLOUDFLARE_ACCOUNT_ID: "acc",
      api: "https://cf/kv",
      d1: "https://cf/d1/database",
      id: "kv1",
    },
    stdio: "pipe",
  });
  return readFileSync(join(t.work, "wrangler.toml"), "utf8").includes('binding = "REVIEWS"');
}
const posts = (t: ReturnType<typeof setup>) =>
  existsSync(join(t.S, "posts")) ? readFileSync(join(t.S, "posts"), "utf8").trim().split("\n").length : 0;
const lose = (t: ReturnType<typeof setup>) => execFileSync("rm", ["-f", join(t.S, "db")]);

// saving the id: the file in this checkout, and main's history now has it
const pin = (t: ReturnType<typeof setup>, v?: string) => {
  writeFileSync(join(t.work, "reviews-db-id"), (v ?? readFileSync(join(t.S, "db"), "utf8")) + "\n");
  writeFileSync(join(t.S, "pinnedonmain"), "");
  writeFileSync(join(t.S, "tip"), "tip2");
};
const unpin = (t: ReturnType<typeof setup>) => execFileSync("rm", ["-f", join(t.work, "reviews-db-id")]);
const db = (t: ReturnType<typeof setup>) => readFileSync(join(t.S, "db"), "utf8").trim();
const flag = (t: ReturnType<typeof setup>, f: string) => writeFileSync(join(t.S, f), "");

// The deploy step runs on ubuntu-latest only, so it is run here on Linux and macOS (the ubuntu "test" job runs it).
describe.runIf(process.platform !== "win32")("reviews database across deploys", () => {
  it("ordinary deploys never make it; the run started by hand makes it once and binds nothing; saving its id opens reviews", () => {
    const t = setup();
    expect(deploy(t)).toBe(false);
    expect(posts(t)).toBe(0);
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(1);
    expect(deploy(t)).toBe(false); // made but not saved: still closed
    expect(deploy(t, { make: true })).toBe(false); // one exists: not made again
    pin(t);
    expect(deploy(t, { sha: "tip2" })).toBe(true);
    expect(deploy(t, { sha: "tip2", make: true })).toBe(true);
    expect(posts(t)).toBe(1);
  });
  it("made, lost before its id was saved: asking again makes a new one, which is still closed until saved", () => {
    const t = setup();
    deploy(t, { make: true });
    lose(t);
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(2);
  });
  it("once its id is saved, only that database is bound, and a lost one is never made again, even when asked to", () => {
    const t = setup();
    deploy(t, { make: true });
    pin(t);
    expect(deploy(t, { sha: "tip2" })).toBe(true);
    lose(t);
    for (let i = 0; i < 3; i++) expect(deploy(t, { sha: "tip2", make: i > 0 })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("re-running an old run from before the id was saved never makes one", () => {
    const t = setup();
    deploy(t, { make: true });
    pin(t);
    lose(t);
    unpin(t); // the old commit's checkout has no reviews-db-id
    expect(deploy(t, { sha: "tip1", make: true })).toBe(false);
    writeFileSync(join(t.S, "tip"), "tip1"); // even if main's latest commit were that one, its history has the file
    expect(deploy(t, { sha: "tip1", make: true })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("if GitHub or the database list can't be read, nothing is made", () => {
    for (const f of ["ghdown", "cfdown"]) {
      const t = setup();
      flag(t, f);
      expect(deploy(t, { make: true })).toBe(false);
      expect(posts(t)).toBe(0);
    }
  });
  it("a database with the same name but another id is never used", () => {
    const t = setup();
    deploy(t, { make: true });
    pin(t);
    const first = db(t);
    writeFileSync(join(t.S, "db"), "someone-else");
    expect(deploy(t, { sha: "tip2" })).toBe(false);
    expect(deploy(t, { sha: "tip2", make: true })).toBe(false);
    expect(posts(t)).toBe(1);
    writeFileSync(join(t.S, "db"), first);
    expect(deploy(t, { sha: "tip2" })).toBe(true);
  });
  it("paused: nothing bound; paused, lost, unpaused and asked to make one: nothing made", () => {
    const t = setup();
    deploy(t, { make: true });
    pin(t);
    expect(deploy(t, { sha: "tip2", paused: true })).toBe(false);
    lose(t);
    expect(deploy(t, { sha: "tip2", make: true })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("an empty id file binds nothing", () => {
    const t = setup();
    deploy(t, { make: true });
    pin(t, " ");
    expect(deploy(t, { sha: "tip2" })).toBe(false);
  });
});
