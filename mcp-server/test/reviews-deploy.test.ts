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

// state files: db (reviews database uuid, if it exists), mark (KV value), bound ("yes" if the live Worker has REVIEWS),
// kvdown (KV answers 500), posts (count of database creations)
const CURL = `#!/bin/bash
S="$FAKE"; url="\${@: -1}"; method=GET; out=""; code=0
for ((i=1;i<=$#;i++)); do a="\${!i}"; n=$((i+1))
  [ "$a" = "-X" ] && method="\${!n}"; [ "$a" = "-w" ] && code=1; done
say() { if [ $code = 1 ]; then printf '%s' "$1"; else printf '%s' "$2"; fi; }
case "$url" in
  *d1/database\\?name=synthfide-reviews) [ -f "$S/db" ] && echo "{\\"result\\":[{\\"name\\":\\"synthfide-reviews\\",\\"uuid\\":\\"$(cat "$S/db")\\"}]}" || echo '{"result":[]}';;
  */d1/database) [ "$method" = POST ] && { echo "uuid-$(date +%s%N)" > "$S/db"; echo x >> "$S/posts"; echo '{}'; };;
  */workers/scripts/synthfide-mcp/settings) [ -f "$S/nobindings" ] && { echo '{"success":true,"result":{}}'; exit 0; }; [ "$(cat "$S/bound" 2>/dev/null)" = yes ] && echo '{"success":true,"result":{"bindings":[{"name":"REVIEWS"}]}}' || echo '{"success":true,"result":{"bindings":[]}}';;
  */values/reviews-db)
    if [ -f "$S/kvdown" ]; then say 500 ""; [ $code = 1 ] || exit 22; exit 0; fi
    if [ "$method" = PUT ]; then echo stored > "$S/mark"; exit 0; fi
    if [ -f "$S/mark" ]; then say 200 "x"; else say 404 ""; [ $code = 1 ] || exit 22; fi;;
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
// one deploy; returns whether wrangler.toml got the REVIEWS binding, and makes the live Worker match it
function deploy(t: ReturnType<typeof setup>, opts: { paused?: boolean; make?: boolean } = {}) {
  writeFileSync(join(t.work, "wrangler.toml"), opts.paused ? '[vars]\nREVIEWS_PAUSED = "1"\n' : "[vars]\n");
  execFileSync("bash", ["-c", `set -o pipefail\n${BLOCK}`], { cwd: t.work, env: { PATH: `${t.bin}:${process.env.PATH}`, FAKE: t.S,
    MAKE_REVIEWS_DB: opts.make ? "true" : "false", CLOUDFLARE_API_TOKEN: "t", CLOUDFLARE_ACCOUNT_ID: "acc", api: "https://cf/kv", d1: "https://cf/d1/database", id: "kv1" }, stdio: "pipe" });
  const bound = readFileSync(join(t.work, "wrangler.toml"), "utf8").includes('binding = "REVIEWS"');
  writeFileSync(join(t.S, "bound"), bound ? "yes" : "no");
  return bound;
}
const posts = (t: ReturnType<typeof setup>) => existsSync(join(t.S, "posts")) ? readFileSync(join(t.S, "posts"), "utf8").trim().split("\n").length : 0;
const lose = (t: ReturnType<typeof setup>) => execFileSync("rm", ["-f", join(t.S, "db")]);

const flag = (t: ReturnType<typeof setup>, f: string) => writeFileSync(join(t.S, f), "");
const clear = (t: ReturnType<typeof setup>, f: string) => execFileSync("rm", ["-f", join(t.S, f)]);

describe("reviews database across deploys", () => {
  it("ordinary deploys never make it; the run started by hand makes it once and marks it; later deploys reuse it", () => {
    const t = setup();
    expect(deploy(t)).toBe(false);
    expect(posts(t)).toBe(0);
    expect(deploy(t, { make: true })).toBe(true);
    expect(deploy(t)).toBe(true);
    expect(deploy(t, { make: true })).toBe(true);
    expect(posts(t)).toBe(1);
    expect(existsSync(join(t.S, "mark"))).toBe(true);
  });
  it("once lost, deploy after deploy stays off and never makes a new one, even when asked to", () => {
    const t = setup();
    deploy(t, { make: true }); lose(t);
    for (let i = 0; i < 3; i++) expect(deploy(t)).toBe(false);
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("lost while the Worker's binding is already gone (paused first) still never makes a new one", () => {
    const t = setup();
    deploy(t, { make: true }); deploy(t, { paused: true }); lose(t);
    for (let i = 0; i < 3; i++) expect(deploy(t, { make: i === 2 })).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("a Worker bound to a lost database with no mark yet: the binding is remembered, nothing is made", () => {
    const t = setup();
    writeFileSync(join(t.S, "bound"), "yes");
    for (let i = 0; i < 3; i++) expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(0);
    expect(existsSync(join(t.S, "mark"))).toBe(true);
  });
  it("the database and the KV store both lost: ordinary deploys stay off", () => {
    const t = setup();
    deploy(t, { make: true }); lose(t); clear(t, "mark");
    for (let i = 0; i < 3; i++) expect(deploy(t)).toBe(false);
    expect(posts(t)).toBe(1);
  });
  it("if the mark can't be read or saved, no database is made and none is bound", () => {
    const t = setup();
    flag(t, "kvdown");
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(0);
    const u = setup();
    deploy(u, { make: true }); flag(u, "kvdown");
    expect(deploy(u)).toBe(false);
    clear(u, "kvdown");
    expect(deploy(u)).toBe(true);
  });
  it("Worker settings without a bindings list count as unknown: nothing is made", () => {
    const t = setup();
    flag(t, "nobindings");
    expect(deploy(t, { make: true })).toBe(false);
    expect(posts(t)).toBe(0);
  });
  it("turned off: no binding and nothing made", () => {
    const t = setup();
    expect(deploy(t, { paused: true, make: true })).toBe(false);
    expect(posts(t)).toBe(0);
  });
});
