// The rate limits the Worker relies on must be in wrangler.toml with values Cloudflare accepts; a missing binding makes
// the Worker skip that limit silently, so this check runs in CI before every deploy.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const toml = readFileSync(new URL("../worker/wrangler.toml", import.meta.url), "utf8").replace(/\r\n/g, "\n");
/** The [[ratelimits]] blocks: name, namespace_id, limit, period. */
const limits = toml
  .split(/^\[\[ratelimits\]\]$/m)
  .slice(1)
  .map((b) => {
    const block = b.split(/^\[(?!ratelimits\.simple\])/m)[0];
    const get = (k: string) => new RegExp(`^\\s*${k}\\s*=\\s*"?([^"\\n#]+?)"?\\s*(#.*)?$`, "m").exec(block)?.[1];
    return {
      name: get("name") as string,
      namespace: get("namespace_id") as string,
      limit: Number(get("limit")),
      period: Number(get("period")),
    };
  });
const EXPECTED: Record<string, [number, number]> = {
  LIMITER: [120, 60],
  BURST_LIMITER: [40, 10],
  FEEDBACK_LIMITER: [10, 60],
  OUTCOME_LIMITER: [20, 60],
  CLAIM_LIMITER: [10, 60],
  DELEGATION_LIMITER: [10, 60],
  REVIEW_LIMITER: [10, 60],
};

describe("wrangler.toml rate limits", () => {
  it("has every limit the Worker uses, with the expected values", () => {
    expect(Object.fromEntries(limits.map((l) => [l.name, [l.limit, l.period]]))).toEqual(EXPECTED);
  });
  it("uses only values Cloudflare accepts and a separate namespace for each", () => {
    for (const l of limits) {
      expect([10, 60]).toContain(l.period);
      expect(Number.isInteger(l.limit) && l.limit > 0).toBe(true);
      expect(l.namespace).toMatch(/^\d+$/);
    }
    expect(new Set(limits.map((l) => l.namespace)).size).toBe(limits.length);
  });
  it("every limiter the Worker reads is declared", () => {
    const src =
      readFileSync(new URL("../src/worker.ts", import.meta.url), "utf8") +
      readFileSync(new URL("../src/claimhttp.ts", import.meta.url), "utf8") +
      readFileSync(new URL("../src/reviewhttp.ts", import.meta.url), "utf8");
    const used = new Set([...src.matchAll(/env\.([A-Z_]*LIMITER)\b/g)].map((m) => m[1]));
    for (const u of used) expect(Object.keys(EXPECTED)).toContain(u);
  });
});
