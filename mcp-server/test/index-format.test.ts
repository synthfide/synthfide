import { describe, expect, it } from "vitest";
import { parseIndex } from "../src/data.js";

describe("score index", () => {
  it("reads the index with the registry column and keeps entries to the five standard fields", () => {
    const h = parseIndex({
      fields: ["name", "title", "score", "passed", "total", "registry"],
      servers: [
        ["io.github.a/x", "X", 80, 8, 10, true],
        ["github.com/b/y", "", 5, 1, 20, false],
      ],
    });
    expect(h.rows.map(([e]) => e)).toEqual([
      { name: "io.github.a/x", title: "X", score: 80, passed: 8, total: 10 },
      { name: "github.com/b/y", title: "", score: 5, passed: 1, total: 20 },
    ]);
  });
});
