// Which contact addresses may be shown: the same answer as agents/reach.py on every shared case.
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { unsafeReason } from "../src/reach.js";

describe("contact addresses", () => {
  const vectors: [string, string | null][] = JSON.parse(readFileSync(new URL("../../agents/tests/reach_vectors.json", import.meta.url), "utf8"));
  it("matches the site build on every shared case", () => {
    expect(vectors.length).toBeGreaterThan(2000);
    for (const [url, want] of vectors) expect(unsafeReason(url), url).toBe(want);
  });
});
