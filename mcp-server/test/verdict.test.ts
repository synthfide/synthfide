import { describe, expect, it } from "vitest";
import { PLAIN, verdict } from "../src/verdict.js";
import { LABELS, type Check, type Report } from "../src/data.js";

const ALL = Object.keys(LABELS);
const report = (score: number | null, miss: string[] = [], more: Partial<Report> = {}): Report =>
  ({ name: "x/y", score, status: Object.fromEntries(ALL.map((id) => [id, miss.includes(id) ? "miss" : "pass"])), ...more });
const scored = (score: number | null, miss: string[] = [], more: Partial<Report> = {}, reg = "active"): Check =>
  ({ status: score == null ? "insufficient_evidence" : "scored", query: "x/y", report: report(score, miss, more), candidates: [],
     facts: { name: "x/y", title: "", score, scored: true, kind: "", registry_status: reg, stars: null, description: "" } });
const both = (k: Check) => [verdict(k, "en"), verdict(k, "zh")];

describe("verdict: one plain sentence", () => {
  it("says the user's own example word for word", () => {
    expect(verdict(scored(94, ["security"]), "zh")).toEqual({ level: "go", text: "可以放心装，只是缺安全问题联系方式。" });
    expect(verdict(scored(94, ["security"]), "en")).toEqual({ level: "go", text: "Good to install; it only lacks a security contact." });
  });

  it("every check has everyday words, in both languages, with no check id left over", () => {
    expect(PLAIN.map((p) => p[0]).sort()).toEqual(ALL.filter((id) => id !== "active").sort());
    for (const [, en, zh] of PLAIN) { expect(en).toMatch(/^[a-z]/); expect(zh).toMatch(/[\u4e00-\u9fff]/); }
  });

  it("names the two most important gaps, and says there are more", () => {
    const [en, zh] = both(scored(70, ["versions", "license", "security", "docs"]));
    expect(zh).toEqual({ level: "ok", text: "可以装，不过缺安全问题联系方式和许可证等。" });
    expect(en.text).toBe("OK to install, but it lacks a security contact and a license, among others.");
  });

  it("goes by score: 90 and up, 60 and up, below 60", () => {
    expect(verdict(scored(100), "zh").text).toBe("可以放心装，公开信息都齐了。");
    expect(verdict(scored(90, ["versions"]), "zh").level).toBe("go");
    expect(verdict(scored(89, ["versions"]), "zh").level).toBe("ok");
    expect(verdict(scored(60), "en").text).toBe("OK to install.");
    expect(verdict(scored(59, ["docs"]), "zh")).toEqual({ level: "look", text: "装之前多看一眼：公开信息偏少，缺使用说明。" });
  });

  it("public vulnerability records and archived projects come before the score", () => {
    const bi = [{ via: { type: "npm" }, vulnerabilities: { count: 0 } }, { via: { type: "pypi" }, vulnerabilities: { count: 3 } }];
    expect(verdict(scored(100, [], { before_install: bi }), "zh")).toEqual({ level: "look", text: "装之前多看一眼：它要装的版本有 3 条公开的漏洞记录。" });
    expect(verdict(scored(100, [], { before_install: [{ vulnerabilities: { count: 1 } }] }), "en").text).toContain("1 public vulnerability record.");
    expect(verdict(scored(100, [], { before_install: [{ vulnerabilities: { count: "9" } }, { vulnerabilities: null }] as never }), "zh").level).toBe("go"); // unreadable counts are not counted
    expect(verdict(scored(95, ["active"]), "zh").text).toBe("装之前多看一眼：这个项目已经归档，不再更新。");
  });

  it("a withdrawn server is never 'good to install', whatever its score", () => {
    for (const reg of ["deprecated", "deleted"]) for (const v of both(scored(100, [], {}, reg))) expect(v.level).toBe("stop");
  });

  it("no score, several matches or no match: says so plainly, never a yes", () => {
    for (const v of both(scored(null))) expect(v.level).toBe("wait");
    const base = { query: "q", candidates: [] };
    for (const v of both({ ...base, status: "unscored", facts: scored(1).facts })) expect(v.level).toBe("wait");
    for (const v of both({ ...base, status: "ambiguous" })) expect(v.level).toBe("pick");
    expect(verdict({ ...base, status: "not_found" }, "zh").text).toBe("官方 MCP 名录里没有它，装之前自己多看一眼。");
    expect(verdict({ ...base, status: "not_found", tooLong: true }, "zh").text).toContain("太长");
    expect(verdict({ ...base, status: "not_found", limited: true }, "en").text).toContain("try again");
  });

  it("never uses a scoring term a first-time reader would not know", () => {
    const cases: Check[] = [scored(100), scored(94, ["security"]), scored(70, ["ownership", "namespace", "version_match"]), scored(40, ["distribution", "setup"]),
      scored(null), scored(95, ["active"]), scored(100, [], {}, "deprecated")];
    for (const k of cases) for (const v of both(k)) expect(v.text).not.toMatch(/Registry|namespace|OSV|tier|score|transparency|命名空间|透明度|分/);
  });
});
